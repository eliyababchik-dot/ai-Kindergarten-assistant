"""Special-purpose Hugging Face NLI pre-classifier for fast reply routing.

Provides an optional, zero-prompt fast path using a lightweight multilingual
NLI model (via ``huggingface_hub.InferenceClient``) to classify unambiguous
Hebrew confirmations and declines without invoking the general-purpose LLM.
Includes a deterministic hybrid safety guard so replies containing times,
digits, or conditional markers always route to the general-purpose LLM.
"""

import os
import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None  # type: ignore

try:
    from huggingface_hub import InferenceClient
except ImportError:  # pragma: no cover
    InferenceClient = None  # type: ignore

try:
    from source.models import ExtractedConstraints
except (ImportError, ModuleNotFoundError):  # pragma: no cover
    from models import ExtractedConstraints  # type: ignore


if load_dotenv is not None:
    load_dotenv()

DEFAULT_HF_CLASSIFIER_MODEL = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
CANDIDATE_LABELS: List[str] = [
    "confirmed availability",
    "declined availability",
]
_CONDITIONAL_HEBREW_MARKERS: Tuple[str, ...] = (
    "אבל",
    "רק",
    "אולי",
    "באיחור",
    "מוקדם",
)
_TIME_OR_DIGIT_PATTERN = re.compile(r"[:0-9]")


def _has_hybrid_safety_trigger(reply_text: str) -> bool:
    """Return True unless reply contains an explicit arrival/decline stem without questions or conditions."""
    if "?" in reply_text or _TIME_OR_DIGIT_PATTERN.search(reply_text):
        return True
    if any(marker in reply_text for marker in _CONDITIONAL_HEBREW_MARKERS):
        return True
    explicit_stems = ("מאשר", "מגיע", "אגיע", "יכול", "אוכל", "פנוי", "בטח", "בשמחה", "מסרב", "תפוס", "חולה", "לצערי לא")
    return not any(stem in reply_text for stem in explicit_stems)


def _extract_top_label_and_score(raw_result: Any) -> Optional[Tuple[str, float]]:
    """Normalize InferenceClient zero_shot_classification output into (label, score)."""
    if raw_result is None:
        return None

    pairs: List[Tuple[str, float]] = []

    # Shape 1: object with .labels and .scores
    labels_attr = getattr(raw_result, "labels", None)
    scores_attr = getattr(raw_result, "scores", None)
    if labels_attr is not None and scores_attr is not None:
        for lbl, scr in zip(labels_attr, scores_attr):
            pairs.append((str(lbl), float(scr)))

    # Shape 2: dict with "labels"/"scores" or single {"label": ..., "score": ...}
    elif isinstance(raw_result, dict):
        if "labels" in raw_result and "scores" in raw_result:
            for lbl, scr in zip(raw_result["labels"], raw_result["scores"]):
                pairs.append((str(lbl), float(scr)))
        elif "label" in raw_result and "score" in raw_result:
            pairs.append((str(raw_result["label"]), float(raw_result["score"])))

    # Shape 3: sequence of elements with .label/.score or dict{"label", "score"}
    elif isinstance(raw_result, (list, tuple)):
        for item in raw_result:
            if isinstance(item, dict) and "label" in item and "score" in item:
                pairs.append((str(item["label"]), float(item["score"])))
            else:
                lbl = getattr(item, "label", None)
                scr = getattr(item, "score", None)
                if lbl is not None and scr is not None:
                    pairs.append((str(lbl), float(scr)))

    # Shape 4: single object with .label and .score
    else:
        lbl = getattr(raw_result, "label", None)
        scr = getattr(raw_result, "score", None)
        if lbl is not None and scr is not None:
            pairs.append((str(lbl), float(scr)))

    if not pairs:
        return None

    top_label, top_score = max(pairs, key=lambda pair: pair[1])
    return top_label, top_score


class SpecialPurposeReplyClassifier:
    """Optional NLI pre-classifier for unambiguous substitute WhatsApp replies."""

    def __init__(
        self,
        model: Optional[str] = None,
        confidence_threshold: float = 0.90,
        client: Optional[Any] = None,
    ) -> None:
        """Initialize the special-purpose classifier.

        Args:
            model: Optional Hugging Face model ID override. Defaults to
                ``HF_CLASSIFIER_MODEL`` or ``MoritzLaurer/mDeBERTa-v3-base-mnli-xnli``.
            confidence_threshold: Minimum score required to accept fast-path classification.
            client: Optional pre-configured inference client (useful for testing).
        """
        env_model = (os.getenv("HF_CLASSIFIER_MODEL") or "").strip()
        self.model: str = model or env_model or DEFAULT_HF_CLASSIFIER_MODEL
        self.confidence_threshold: float = confidence_threshold

        if client is not None:
            self.client: Optional[Any] = client
        else:
            hf_token = (os.getenv("HF_TOKEN") or "").strip()
            if hf_token and InferenceClient is not None:
                try:
                    self.client = InferenceClient(token=hf_token)
                except Exception:
                    self.client = None
            else:
                self.client = None

    def try_fast_classify(self, reply_text: str) -> Optional[ExtractedConstraints]:
        """Attempt fast NLI classification for unambiguous confirmations or declines.

        Returns ``None`` when disabled, when the hybrid safety guard triggers on
        times/digits/conditional markers, when confidence is below threshold, or on
        any inference/API error so callers fall back cleanly to the general LLM.
        """
        if self.client is None or not isinstance(reply_text, str):
            return None

        cleaned = reply_text.strip()
        if not cleaned:
            return None

        if _has_hybrid_safety_trigger(cleaned):
            return None

        try:
            raw_result = self.client.zero_shot_classification(
                cleaned,
                candidate_labels=list(CANDIDATE_LABELS),
                model=self.model,
            )
            top = _extract_top_label_and_score(raw_result)
        except Exception:
            return None

        if top is None:
            return None

        top_label, top_score = top
        if top_score < self.confidence_threshold:
            return None

        label_map: Dict[str, str] = {
            "confirmed availability": "CONFIRMED",
            "declined availability": "DECLINED",
        }
        willingness = label_map.get(top_label.strip().lower())
        if willingness is None:
            return None

        return ExtractedConstraints(
            willingness=willingness,
            arrival_time=None,
            notes="סווג אוטומטית (מודל ייעודי)",
            confidence=round(float(top_score), 4),
        )


__all__ = [
    "DEFAULT_HF_CLASSIFIER_MODEL",
    "SpecialPurposeReplyClassifier",
]



def is_unambiguous_confirmation(reply_text: str, awaiting_coordinator: bool = False) -> bool:
    """Return True ONLY if reply is an explicit, unambiguous commitment with zero doubt/negation/questions."""
    clean = (reply_text or "").strip()
    if not clean or "?" in clean:
        return False
    if re.search(r"(?:^|[^\d:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", clean):
        return False

    # Block negation (allowing "אין בעיה")
    if re.search(r"(?:^|[\s,!\.\-\u05d5])\u05dc\u05d0(?:$|[\s,!\.\-])", clean):
        return False
    without_no_problem = clean.replace("\u05d0\u05d9\u05df \u05d1\u05e2\u05d9\u05d4", "")
    if re.search(r"(?:^|[\s,!\.\-\u05d5])\u05d0\u05d9\u05df(?:$|[\s,!\.\-])", without_no_problem):
        return False

    # Block any uncertainty, condition, hesitation, or inquiry markers
    doubt_markers = (
        "\u05d0\u05d5\u05dc\u05d9", "\u05d0\u05d1\u05d3\u05d5\u05e7", "\u05dc\u05d1\u05d3\u05d5\u05e7",
        "\u05ea\u05dc\u05d5\u05d9", "\u05e0\u05e8\u05d0\u05d4 \u05dc\u05d9", "\u05d0\u05e0\u05e1\u05d4",
        "\u05de\u05e0\u05e1\u05d4", "\u05de\u05e7\u05d5\u05d5\u05d4", "\u05d7\u05d5\u05e9\u05d1\u05ea",
        "\u05d7\u05d5\u05e9\u05d1", "\u05d0\u05d1\u05dc", "\u05e8\u05e7 \u05d0\u05dd",
        "\u05d1\u05ea\u05e0\u05d0\u05d9", "\u05dc\u05d3\u05e2\u05ea", "\u05dc\u05e9\u05d0\u05d5\u05dc",
        "\u05dc\u05d1\u05e8\u05e8", "\u05d4\u05d0\u05dd", "\u05de\u05ea\u05d9",
        "\u05d0\u05d9\u05e4\u05d4", "\u05db\u05de\u05d4", "\u05dc\u05de\u05d4",
        "\u05d0\u05d9\u05da", "\u05d0\u05e4\u05e9\u05e8", "\u05d9\u05db\u05d5\u05dc \u05dc\u05d4\u05d9\u05d5\u05ea",
        "\u05db\u05e8\u05d2\u05e2", "\u05e2\u05d3\u05d9\u05d9\u05df", "\u05d1\u05d4\u05de\u05e9\u05da",
        "\u05d0\u05e2\u05d3\u05db\u05df", "\u05d0\u05dd", "\u05d1\u05d8\u05d5\u05d7",
        "\u05d9\u05d5\u05d3\u05e2", "\u05d0\u05d9\u05d7\u05d5\u05e8", "\u05de\u05d5\u05e7\u05d3\u05dd",
    )
    if any(marker in clean for marker in doubt_markers):
        return False

    # Explicit commitment verbs (including standalone "יכולה" / "יכול" when zero doubt/negation exists)
    explicit_commitment = re.search(
        r"(?:^|[\s,!\.\-])(?:\u05d0\u05e0\u05d9\s+)?\u05e9?(\u05d1\u05d0\u05d4|\u05de\u05d2\u05d9\u05e2\u05d4|\u05de\u05d2\u05d9\u05e2|\u05d0\u05d2\u05d9\u05e2|\u05de\u05d0\u05e9\u05e8\u05ea|\u05de\u05d0\u05e9\u05e8|\u05d0\u05d1\u05d5\u05d0|\u05e4\u05e0\u05d5\u05d9\u05d4|\u05e4\u05e0\u05d5\u05d9|\u05de\u05d5\u05db\u05e0\u05d4|\u05de\u05d5\u05db\u05df|\u05de\u05e1\u05db\u05d9\u05de\u05d4|\u05de\u05e1\u05db\u05d9\u05dd|\u05dc\u05d5\u05e7\u05d7\u05ea|\u05dc\u05d5\u05e7\u05d7|\u05d9\u05db\u05d5\u05dc\u05d4|\u05d9\u05db\u05d5\u05dc)(?:$|[\s,!\.\-])",
        clean,
    )
    if explicit_commitment:
        return True

    if awaiting_coordinator:
        return False

    # Emoji-only affirmation. Fillers such as "תודה" or "סבבה" still fail above.
    if "👍" in clean and re.fullmatch(r"(?:👍|[!！.。\s])+", clean):
        return True

    # Short standalone affirmative replies ("כן", "בטח", "בוודאי", "בשמחה", "סגור", "מתאים", etc.)
    standalone_yes = re.match(
        r"^(\u05db\u05df|\u05d1\u05d8\u05d7|\u05d1\u05d5\u05d5\u05d3\u05d0\u05d9|\u05d1\u05e9\u05de\u05d7\u05d4|\u05e1\u05d2\u05d5\u05e8|\u05de\u05ea\u05d0\u05d9\u05dd|\u05d1\u05e8\u05d5\u05e8|\u05d1\u05db\u05d9\u05e3|\u05d1\u05e1\u05d3\u05e8 \u05d2\u05de\u05d5\u05e8)(?:\s+(?:\u05d0\u05e0\u05d9\s+)?(?:\u05de\u05d2\u05d9\u05e2\u05d4|\u05de\u05d2\u05d9\u05e2|\u05d0\u05d2\u05d9\u05e2|\u05de\u05d0\u05e9\u05e8\u05ea|\u05de\u05d0\u05e9\u05e8|\u05d0\u05d1\u05d5\u05d0|\u05e4\u05e0\u05d5\u05d9\u05d4|\u05e4\u05e0\u05d5\u05d9|\u05d1\u05e9\u05de\u05d7\u05d4|\u05d1\u05d8\u05d7|\u05d1\u05d5\u05d5\u05d3\u05d0\u05d9|\u05e1\u05d2\u05d5\u05e8|\u05de\u05ea\u05d0\u05d9\u05dd|\u05ea\u05d5\u05d3\u05d4|\u05e8\u05d1\u05d4))?[!\.\s]*$",
        clean,
    )
    return bool(standalone_yes)
