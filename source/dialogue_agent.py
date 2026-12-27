"""Conversational Dialogue Agent Module.

Manages arrival confirmation conversations with substitute candidates over WhatsApp,
generates personalized outreach messages, and extracts schedule constraints using
the standard Chat Completions API (configured for local Ollama or OpenAI).
Applies Context Engineering best practices: role separation, structured JSON inputs,
unambiguous constraints, anti-alignment bias guards, and token-efficient few-shot examples.
Includes LLM economics tracking: token usage monitoring, prompt cache accounting,
and model tiering.
Supports Reliable Structured Outputs via Pydantic constrained decoding with graceful local fallbacks.
"""

import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from openai import OpenAI

# Ensure project root and source dir are in sys.path for direct script execution
_current_dir = Path(__file__).resolve().parent
_project_root = _current_dir.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))
if str(_current_dir) not in sys.path:
    sys.path.insert(0, str(_current_dir))

try:
    from source.models import (
        CandidateMatch,
        DialogueContext,
        ExtractedConstraints,
        ReplyExtractionSchema,
    )
except (ImportError, ModuleNotFoundError):
    try:
        from .models import (
            CandidateMatch,
            DialogueContext,
            ExtractedConstraints,
            ReplyExtractionSchema,
        )
    except (ImportError, ModuleNotFoundError):
        from models import (
            CandidateMatch,
            DialogueContext,
            ExtractedConstraints,
            ReplyExtractionSchema,
        )

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "qwen3:4b")
OUTREACH_MODEL = os.getenv("OPENAI_OUTREACH_MODEL", MODEL)
CLASSIFIER_MODEL = os.getenv("OPENAI_CLASSIFIER_MODEL", MODEL)
_DEFAULT_BASE_URL = "http://localhost:11434/v1/"
_DEFAULT_API_KEY = "ollama"
# Kept for callers that read the historical defaults. Live clients are built
# inside _get_llm_client() from the current environment.
BASE_URL = _DEFAULT_BASE_URL
API_KEY = _DEFAULT_API_KEY
MAX_CHAT_HISTORY_MESSAGES = 10
_llm_client_cache: Dict[Tuple[str, str], OpenAI] = {}


def _resolve_outreach_model(override: Optional[str] = None) -> str:
    """Resolve model for outreach messages with tiering fallback."""
    if override:
        return override
    base_model = os.getenv("OPENAI_MODEL", "qwen3:4b")
    return os.getenv("OPENAI_OUTREACH_MODEL", base_model)


def _resolve_classifier_model(override: Optional[str] = None) -> str:
    """Resolve model for reply classification with tiering fallback."""
    if override:
        return override
    base_model = os.getenv("OPENAI_MODEL", "qwen3:4b")
    return os.getenv("OPENAI_CLASSIFIER_MODEL", base_model)


def _get_llm_client() -> OpenAI:
    """Return a cached OpenAI-compatible client for the current base URL and API key.

    ``OPENAI_BASE_URL`` and ``OPENAI_API_KEY`` are read on each call so tests and
    runtime config changes are picked up without re-importing this module.
    Clients are reused per ``(base_url, api_key)`` so HTTP connections stay warm.
    """
    base_url = os.getenv("OPENAI_BASE_URL", _DEFAULT_BASE_URL)
    api_key = os.getenv("OPENAI_API_KEY", _DEFAULT_API_KEY)
    cache_key = (base_url, api_key)
    cached = _llm_client_cache.get(cache_key)
    if cached is not None:
        return cached

    client = OpenAI(
        base_url=base_url,
        api_key=api_key,
    )
    if not hasattr(client.chat.completions, "parse") and hasattr(client, "beta"):
        try:
            client.chat.completions.parse = client.beta.chat.completions.parse
        except Exception:
            pass
    _llm_client_cache[cache_key] = client
    return client


def _bound_chat_history(
    history: Optional[List[Any]],
    limit: int = MAX_CHAT_HISTORY_MESSAGES,
) -> List[Any]:
    """Keep only the most recent chat turns.

    The caller still prepends the system prompt and appends the current user
    message, so neither of those is dropped here.
    """
    if not history:
        return []
    if limit <= 0:
        return []
    if len(history) <= limit:
        return list(history)
    return list(history[-limit:])


def _clean_model_output(text: Optional[str]) -> str:
    """Strip optional reasoning blocks (<think>...</think>) returned by local models."""
    if not text:
        return ""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    cleaned = re.sub(r"<think>.*", "", cleaned, flags=re.DOTALL)
    return cleaned.strip()


def _extract_token_usage(response: Any) -> Dict[str, int]:
    """Safely extract token usage metrics from an LLM completion response.

    Extracts prompt_tokens, completion_tokens, and cached_tokens (if reported
    via prompt_tokens_details.cached_tokens). Handles missing usage or missing
    cached token details gracefully for local Ollama and non-OpenAI endpoints.

    Returns:
        Dict with keys 'prompt_tokens', 'completion_tokens', 'cached_tokens', 'total_tokens'.
    """
    if response is None:
        return {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cached_tokens": 0,
            "total_tokens": 0,
        }

    usage = getattr(response, "usage", None)
    if usage is None and isinstance(response, dict):
        usage = response.get("usage")

    if usage is None:
        return {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cached_tokens": 0,
            "total_tokens": 0,
        }

    prompt_tokens = getattr(usage, "prompt_tokens", 0)
    if prompt_tokens is None and isinstance(usage, dict):
        prompt_tokens = usage.get("prompt_tokens", 0)
    prompt_tokens = int(prompt_tokens or 0)

    completion_tokens = getattr(usage, "completion_tokens", 0)
    if completion_tokens is None and isinstance(usage, dict):
        completion_tokens = usage.get("completion_tokens", 0)
    completion_tokens = int(completion_tokens or 0)

    cached_tokens = 0
    details = getattr(usage, "prompt_tokens_details", None)
    if details is None and isinstance(usage, dict):
        details = usage.get("prompt_tokens_details")

    if details is not None:
        cached = getattr(details, "cached_tokens", 0)
        if cached is None and isinstance(details, dict):
            cached = details.get("cached_tokens", 0)
        cached_tokens = int(cached or 0)

    total_tokens = prompt_tokens + completion_tokens

    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "cached_tokens": cached_tokens,
        "total_tokens": total_tokens,
    }


def _find_status_token_item(choice: Any) -> Optional[Any]:
    """Find the token logprob entry corresponding to the classification status decision.

    Inspects choice.logprobs.content to locate the token representing the status
    decision (CONFIRMED, DECLINED, CONDITIONAL, or PENDING), accounting for plain-text (STATUS:)
    as well as JSON-wrapped ("status": "...") formats.
    """
    if choice is None:
        return None

    logprobs = getattr(choice, "logprobs", None)
    if logprobs is None and isinstance(choice, dict):
        logprobs = choice.get("logprobs")
    if logprobs is None:
        return None

    content = getattr(logprobs, "content", None)
    if content is None and isinstance(logprobs, dict):
        content = logprobs.get("content")
    if not content:
        return None

    status_values = ("CONFIRMED", "DECLINED", "CONDITIONAL", "PENDING")
    status_prefixes = ("CONF", "DECL", "COND", "PEND")

    # Pass 1: Scan for the first token after the 'STATUS' key or header
    seen_status_keyword = False
    for item in content:
        raw_token = getattr(item, "token", None)
        if raw_token is None and isinstance(item, dict):
            raw_token = item.get("token", "")
        if not raw_token:
            continue

        raw_upper = raw_token.strip().upper()
        token_clean = raw_token.strip(' "\',:\r\n{}').upper()

        if "STATUS" in raw_upper:
            seen_status_keyword = True
            # Case where token contains both header/key and value (e.g. "STATUS: CONFIRMED" or '"status": "CONFIRMED"')
            for status in status_values:
                if status in raw_upper:
                    return item
            continue

        if seen_status_keyword:
            if token_clean in {":", "", "NONE"}:
                continue
            if any(token_clean.startswith(p) for p in status_prefixes) or any(
                s.startswith(token_clean) for s in status_values if len(token_clean) >= 3
            ):
                return item
            if token_clean in status_values:
                return item
            if "ARRIVAL" in raw_upper or "NOTES" in raw_upper:
                break

    # Pass 2: Fallback scan across all tokens for direct status matches or prefixes
    for item in content:
        raw_token = getattr(item, "token", None)
        if raw_token is None and isinstance(item, dict):
            raw_token = item.get("token", "")
        if not raw_token:
            continue
        token_clean = raw_token.strip(' "\',:\r\n{}').upper()
        if token_clean in status_values or any(token_clean == p for p in status_prefixes):
            return item

    return None


def _extract_status_confidence(choice: Any) -> Optional[float]:
    """Inspect choice.logprobs.content and compute linear probability (0.0 to 1.0) using math.exp.

    Returns None if choice.logprobs is None or if the status token is not found.
    """
    token_item = _find_status_token_item(choice)
    if token_item is None:
        return None

    logprob = getattr(token_item, "logprob", None)
    if logprob is None and isinstance(token_item, dict):
        logprob = token_item.get("logprob")

    if logprob is None:
        return None

    try:
        linear_prob = math.exp(float(logprob))
        return round(max(0.0, min(1.0, linear_prob)), 4)
    except (ValueError, OverflowError):
        return None


def _extract_status_alternatives(choice: Any) -> List[Tuple[str, float]]:
    """Inspect top_logprobs on the status token to get alternative candidates and linear probabilities."""
    token_item = _find_status_token_item(choice)
    if token_item is None:
        return []

    top_logprobs = getattr(token_item, "top_logprobs", None)
    if top_logprobs is None and isinstance(token_item, dict):
        top_logprobs = token_item.get("top_logprobs")

    if not top_logprobs:
        return []

    alternatives = []
    for item in top_logprobs:
        t_str = getattr(item, "token", None)
        if t_str is None and isinstance(item, dict):
            t_str = item.get("token", "")
        t_lp = getattr(item, "logprob", None)
        if t_lp is None and isinstance(item, dict):
            t_lp = item.get("logprob")

        if t_str is not None and t_lp is not None:
            try:
                prob = round(max(0.0, min(1.0, math.exp(float(t_lp)))), 4)
                clean_t = t_str.strip(' "\',:')
                alternatives.append((clean_t, prob))
            except (ValueError, OverflowError):
                continue

    return alternatives


def _parse_pydantic_from_raw(raw_text: str) -> ReplyExtractionSchema:
    """Parse raw text/JSON output into ReplyExtractionSchema with robust fallbacks."""
    # Attempt 1: Parse as JSON
    try:
        json_text = raw_text
        match = re.search(r"\{.*?\}", raw_text, re.DOTALL)
        if match:
            json_text = match.group(0)
        data = json.loads(json_text)
        return ReplyExtractionSchema.model_validate(data)
    except Exception:
        pass

    # Attempt 2: Parse as 3-line format (STATUS: / ARRIVAL: / NOTES:)
    status = "CONDITIONAL"
    arrival_time: Optional[str] = None
    notes = raw_text

    for line in raw_text.splitlines():
        clean_line = line.strip()
        if clean_line.startswith("STATUS:"):
            val = clean_line.replace("STATUS:", "").strip().upper()
            if val in {"CONFIRMED", "DECLINED", "CONDITIONAL", "PENDING"}:
                status = val
        elif clean_line.startswith("ARRIVAL:"):
            val = clean_line.replace("ARRIVAL:", "").strip()
            if val.upper() != "NONE" and val:
                arrival_time = val
        elif clean_line.startswith("NOTES:"):
            notes = clean_line.replace("NOTES:", "").strip()

    return ReplyExtractionSchema(
        status=status,  # type: ignore
        arrival_time=arrival_time,
        notes=notes or "תשובה התקבלה",
    )


def generate_outreach_message(
    candidate: CandidateMatch,
    garden_name: str,
    shift_date: str,
    shift_hours: str,
    stub_mode: bool = False,
    model: Optional[str] = None,
    usage_out: Optional[Dict[str, int]] = None,
) -> str:
    """Generate a personalized WhatsApp outreach message for the top candidate.

    Prompt Caching Design:
        Static persona instructions and one-shot examples are placed at the beginning
        (the prefix) of the messages list. Only the dynamic runtime JSON payload is placed
        at the end (the suffix). This maximizes cloud provider prompt caching efficiency
        and reduces time-to-first-token (TTFT).
    """
    if stub_mode:
        if usage_out is not None:
            usage_out.update({
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "total_tokens": 0,
            })
        return (
            f"היי {candidate.first_name}, התפנה שיבוץ ב{garden_name} "
            f"בתאריך {shift_date} ({shift_hours}). האם תוכלי להגיע?"
        )

    target_model = _resolve_outreach_model(model)

    system_prompt = (
        "אתה עוזר גיוס ושיבוץ של רשת גני ילדים.\n"
        "תפקידך לכתוב הודעת וואטסאפ קצרה, חמה ומקצועית בעברית לסייעת מחליפה מובילה עבור שיבוץ פנוי.\n"
        "כללים והנחיות:\n"
        "- פנה לסייעת בשמה הפרטי.\n"
        "- ציין את שם הגן, תאריך המשמרת ושעות המשמרת במדויק מתוך נתוני הקלט.\n"
        "- בקש ממנה לאשר הגעה או לעדכן אם יש לה אילוץ שעות.\n"
        "- שמור על נוסח תמציתי ומזמין (עד 3-4 משפטים, מותאם למגבלת 150 טוקנים).\n"
        "- הנחיה שלילית: אל תמציא פרטי משמרת, שכר או מידע שלא סופק בקלט.\n"
        "- פלוט אך ורק את נוסח הודעת הוואטסאפ עצמה, ללא הקדמות, מרכאות או פניות מערכת."
    )

    one_shot_input = {
        "candidate_name": "מיכל לוי",
        "experience_years": 4,
        "certifications": ["עזרה ראשונה"],
        "distance_km": 1.8,
        "garden_name": "גן תמר",
        "shift_date": "2026-11-23",
        "shift_hours": "08:00-14:00",
    }
    one_shot_output = (
        "היי מיכל, מה שלומך? התפנה לנו שיבוץ בגן תמר בתאריך 2026-11-23 בין השעות 08:00-14:00. "
        "נשמח מאוד אם תוכלי להגיע להחליף! האם את פנויה, או שיש לך אילוץ שעות כלשהו? תודה ויום מקסים!"
    )

    runtime_input = {
        "candidate_name": f"{candidate.first_name} {candidate.last_name}",
        "experience_years": candidate.experience_years,
        "certifications": candidate.certifications if candidate.certifications else [],
        "distance_km": candidate.distance_km,
        "garden_name": garden_name,
        "shift_date": shift_date,
        "shift_hours": shift_hours,
    }

    final_user_content = json.dumps(runtime_input, ensure_ascii=False) + "\n/no_think"

    # Invariant prefix (system + one-shot) followed by dynamic suffix for optimal prompt caching
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(one_shot_input, ensure_ascii=False)},
        {"role": "assistant", "content": one_shot_output},
        {"role": "user", "content": final_user_content},
    ]

    client = _get_llm_client()
    response = client.chat.completions.create(
        model=target_model,
        messages=messages,
        temperature=0.7,
        max_tokens=150,
    )
    if usage_out is not None:
        usage_out.update(_extract_token_usage(response))
    return _clean_model_output(response.choices[0].message.content)


def confirm_arrival_dialogue(
    context: DialogueContext,
    candidate_reply: str,
    stub_mode: bool = False,
    model: Optional[str] = None,
    usage_out: Optional[Dict[str, int]] = None,
) -> ExtractedConstraints:
    """Send candidate reply to the LLM and extract structured schedule constraints via Pydantic schema.

    Prompt Caching Design:
        Static system instructions, classification rules, negative constraints, and
        the 3 few-shot examples are placed as the invariant prefix of the message history.
        Only the dynamic candidate reply JSON payload is sent as the final user message.
        This allows cloud prompt caches to hit 100% of the instruction/example tokens.
    """
    if stub_mode:
        if usage_out is not None:
            usage_out.update({
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "total_tokens": 0,
            })
        return ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="Stub confirmation",
            confidence=None,
            top_alternatives=None,
        )

    target_model = _resolve_classifier_model(model)

    system_prompt = (
        "אתה עוזר לרכזת גני ילדים לניתוח תשובות וואטסאפ של סייעות מחליפות וחילוץ אילוצי שיבוץ.\n"
        "עליך לנתח את תוכן ההודעה ששלחה הסייעת ולהחזיר פלט JSON מובנה הכולל את השדות:\n"
        "- status: CONFIRMED או DECLINED או CONDITIONAL או PENDING\n"
        "- arrival_time: שעת הגעה בפורמט HH:MM אם ציינה איחור/הגעה חלקית, אחרת null\n"
        "- notes: משפט קצר ותמציתי בעברית של עד 10 מילים המסכם את תשובת הסייעת\n\n"
        "כללי סיווג:\n"
        "- CONFIRMED: אישור הגעה מלא ובזמן מתחילת המשמרת, ללא תנאי, איחור או הסתייגות.\n"
        "- CONDITIONAL: הסכמה להגיע יחד עם אילוץ זמן קונקרטי, כגון הגעה מאוחרת, יציאה מוקדמת או משמרת חלקית.\n"
        "- DECLINED: סירוב מפורש להגיע, או חוסר זמינות למשמרת.\n"
        "- PENDING: חוסר ודאות, היסוס, שאלה, או מענה מנומס ללא התחייבות. "
        "היסוס כגון 'אולי' או 'אבדוק' הוא PENDING ולא CONDITIONAL.\n\n"
        "הנחיה שלילית קריטית (מניעת הטיית ריצוי / Alignment Bias):\n"
        "Under no circumstances classify a reply as CONFIRMED if the candidate mentions arriving late, "
        "leaving early, or any condition/uncertainty (such as 'if', 'maybe', 'only at...'). "
        "Even if the candidate sounds enthusiastic, any time constraint or condition MUST be classified as CONDITIONAL.\n"
        "A concrete time constraint while still agreeing to attend is CONDITIONAL. "
        "Uncertainty, hesitation, a question, or a polite non-committal reply is PENDING."
    )

    # Few-shot 1: Clear confirmation
    ex1_input = {
        "candidate_name": "שרה לוי",
        "garden_name": "גן שקד",
        "shift_date": "2026-11-22",
        "shift_hours": "08:00-14:00",
        "candidate_reply": "בטח, מגיעה ב-08:00 בדיוק",
    }
    ex1_output = json.dumps(
        {
            "status": "CONFIRMED",
            "arrival_time": None,
            "notes": "הסייעת אישרה הגעה בזמן",
        },
        ensure_ascii=False,
    )

    # Few-shot 2: Enthusiastic reply with late arrival
    ex2_input = {
        "candidate_name": "רחל כהן",
        "garden_name": "גן שקד",
        "shift_date": "2026-11-22",
        "shift_hours": "08:00-14:00",
        "candidate_reply": "אשמח להגיע, רק אוכל להגיע ב-08:30",
    }
    ex2_output = json.dumps(
        {
            "status": "CONDITIONAL",
            "arrival_time": "08:30",
            "notes": "הסייעת תשמח להגיע אך באיחור ל-08:30",
        },
        ensure_ascii=False,
    )

    # Few-shot 3: Clear decline
    ex3_input = {
        "candidate_name": "נועה ישראלי",
        "garden_name": "גן שקד",
        "shift_date": "2026-11-22",
        "shift_hours": "08:00-14:00",
        "candidate_reply": "סליחה, אני חולה היום ולא אוכל להגיע",
    }
    ex3_output = json.dumps(
        {
            "status": "DECLINED",
            "arrival_time": None,
            "notes": "הסייעת חולה ולא תוכל להגיע למשמרת",
        },
        ensure_ascii=False,
    )

    runtime_input = {
        "candidate_name": context.candidate_name,
        "garden_name": context.garden_name,
        "shift_date": context.shift_date,
        "shift_hours": context.shift_hours,
        "candidate_reply": candidate_reply,
    }

    final_user_content = json.dumps(runtime_input, ensure_ascii=False) + "\n/no_think"

    # Invariant prefix (system + 3 few-shot turns) followed by dynamic user suffix for optimal prompt caching
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(ex1_input, ensure_ascii=False)},
        {"role": "assistant", "content": ex1_output},
        {"role": "user", "content": json.dumps(ex2_input, ensure_ascii=False)},
        {"role": "assistant", "content": ex2_output},
        {"role": "user", "content": json.dumps(ex3_input, ensure_ascii=False)},
        {"role": "assistant", "content": ex3_output},
        {"role": "user", "content": final_user_content},
    ]

    client = _get_llm_client()
    if not hasattr(client.chat.completions, "parse") and hasattr(client, "beta"):
        try:
            client.chat.completions.parse = client.beta.chat.completions.parse
        except Exception:
            pass

    parsed_schema: Optional[ReplyExtractionSchema] = None
    response = None

    # Primary path: Constrained decoding via client.chat.completions.parse
    try:
        if not hasattr(client.chat.completions, "parse"):
            raise AttributeError("Client has no 'parse' method on chat.completions")

        response = client.chat.completions.parse(
            model=target_model,
            messages=messages,
            response_format=ReplyExtractionSchema,
            temperature=0.0,
            seed=42,
            max_tokens=256,
            logprobs=True,
            top_logprobs=3,
        )
        choice = response.choices[0]
        parsed_schema = getattr(choice.message, "parsed", None)
        if parsed_schema is None:
            raw_text = _clean_model_output(getattr(choice.message, "content", "") or "")
            parsed_schema = _parse_pydantic_from_raw(raw_text)
    except Exception as primary_err:
        err_msg = str(primary_err).lower()
        unsupported_params = (
            getattr(primary_err, "status_code", None) == 400
            or any(
                p in err_msg
                for p in ("logprobs", "top_logprobs", "seed", "unknown name", "invalid_argument")
            )
        )

        if unsupported_params:
            # Gemini / OpenAI-compatible endpoints that reject seed/logprobs/top_logprobs
            try:
                response = client.chat.completions.parse(
                    model=target_model,
                    messages=messages,
                    response_format=ReplyExtractionSchema,
                    temperature=0.0,
                    max_tokens=512,
                )
                choice = response.choices[0]
                parsed_schema = getattr(choice.message, "parsed", None)
                if parsed_schema is None:
                    raw_text = _clean_model_output(getattr(choice.message, "content", "") or "")
                    parsed_schema = _parse_pydantic_from_raw(raw_text)
            except Exception:
                response = client.chat.completions.create(
                    model=target_model,
                    messages=messages,
                    temperature=0.0,
                    max_tokens=512,
                )
                choice = response.choices[0]
                raw_text = _clean_model_output(getattr(choice.message, "content", "") or "")
                parsed_schema = _parse_pydantic_from_raw(raw_text)
        else:
            # Safe Local Fallback: use client.chat.completions.create for Ollama/runners without .parse support
            try:
                response = client.chat.completions.create(
                    model=target_model,
                    messages=messages,
                    temperature=0.0,
                    seed=42,
                    max_tokens=80,
                    logprobs=True,
                    top_logprobs=3,
                )
            except Exception:
                response = client.chat.completions.create(
                    model=target_model,
                    messages=messages,
                    temperature=0.0,
                    max_tokens=512,
                )
            choice = response.choices[0]
            raw_text = _clean_model_output(getattr(choice.message, "content", "") or "")
            parsed_schema = _parse_pydantic_from_raw(raw_text)

    if usage_out is not None:
        usage_out.update(_extract_token_usage(response))

    choice = response.choices[0]
    confidence = _extract_status_confidence(choice)
    top_alternatives = _extract_status_alternatives(choice)

    willingness = parsed_schema.status if parsed_schema else "CONDITIONAL"
    arrival_time = parsed_schema.arrival_time if parsed_schema else None
    notes = parsed_schema.notes if parsed_schema else "תשובה התקבלה"

    if confidence is not None and confidence < 0.85:
        warning = "[דורש בדיקת רכזת - ביטחון סיווג נמוך]"
        if warning not in notes:
            notes = f"{notes} {warning}".strip()

    raw_constraints = ExtractedConstraints(
        willingness=willingness,
        arrival_time=arrival_time,
        notes=notes,
        confidence=confidence,
        top_alternatives=top_alternatives,
    )
    return _enforce_deterministic_constraints(raw_constraints)


def _enforce_deterministic_constraints(
    constraints: ExtractedConstraints,
) -> ExtractedConstraints:
    """Apply deterministic guardrails and validation rules to extracted constraints.

1. Validates arrival_time against regex r"^(\d{1,2}):(\d{2})$":
  - Normalizes single-digit hours (e.g. "8:30" -> "08:30").
  - Resets invalid/non-time strings (or out-of-range times) to None.
2. Enforces deterministic business rule:
  - If arrival_time is not None and willingness == "CONFIRMED",
         automatically overrides willingness = "CONDITIONAL" so the model
         cannot violate the late-arrival rule through instruction non-compliance.
    """
    if constraints is None:
        return constraints

    raw_time = constraints.arrival_time
    normalized_time: Optional[str] = None

    if raw_time is not None and isinstance(raw_time, str):
        clean_time = raw_time.strip()
        match = re.match(r"^(\d{1,2}):(\d{2})$", clean_time)
        if match:
            h_str, m_str = match.groups()
            h, m = int(h_str), int(m_str)
            if 0 <= h <= 23 and 0 <= m <= 59:
                normalized_time = f"{h:02d}:{m:02d}"
            else:
                normalized_time = None
        else:
            normalized_time = None

    constraints.arrival_time = normalized_time

    if constraints.arrival_time is not None and constraints.willingness == "CONFIRMED":
        constraints.willingness = "CONDITIONAL"

    return constraints


def _parse_llm_constraints(
    raw_output: str,
    confidence: Optional[float] = None,
    top_alternatives: Optional[List[Tuple[str, float]]] = None,
) -> ExtractedConstraints:
    """Parse raw LLM output into an ExtractedConstraints object using ReplyExtractionSchema."""
    parsed_schema = _parse_pydantic_from_raw(raw_output)
    notes = parsed_schema.notes

    if confidence is not None and confidence < 0.85:
        warning = "[דורש בדיקת רכזת - ביטחון סיווג נמוך]"
        if warning not in notes:
            notes = f"{notes} {warning}".strip()

    raw_constraints = ExtractedConstraints(
        willingness=parsed_schema.status,
        arrival_time=parsed_schema.arrival_time,
        notes=notes,
        confidence=confidence,
        top_alternatives=top_alternatives,
    )
    return _enforce_deterministic_constraints(raw_constraints)


def continue_conversation(
    context: DialogueContext,
    candidate_message: str,
    stub_mode: bool = False,
    model: Optional[str] = None,
    usage_out: Optional[Dict[str, int]] = None,
) -> str:
    """Generate a grounded conversational reply to candidate follow-up questions.

    Anti-Hallucination Grounding Constraint:
        Restricts replies strictly to known shift facts. When asked about missing
        details (parking, pay, entry codes), instructs the agent to politely state
        it will check with the coordinator.
    """
    if stub_mode:
        if usage_out is not None:
            usage_out.update({
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "total_tokens": 0,
            })
        return (
            f"היי {context.candidate_name}, המשמרת בגן '{context.garden_name}' "
            f"היא בתאריך {context.shift_date} בשעות {context.shift_hours}. "
            "לגבי שאלתך, אבדוק עם הרכזת ואחזור אלייך בהקדם."
        )

    target_model = _resolve_outreach_model(model)

    grounding_constraint = (
        "Answer ONLY using facts explicitly provided in the shift context. "
        "Never invent or guess missing details (such as parking, pay rates, or gate codes). "
        "If the substitute asks about something not in the context, politely state in Hebrew "
        "that you will check with the coordinator and get back to her."
    )

    system_prompt = (
        "אתה עוזר לרכזת גני ילדים המנהל שיחת וואטסאפ עם סייעת מחליפה.\n"
        "פרטי המשמרת המאושרים:\n"
        f"- שם הסייעת: {context.candidate_name}\n"
        f"- גן: {context.garden_name}\n"
        f"- תאריך: {context.shift_date}\n"
        f"- שעות משמרת: {context.shift_hours}\n\n"
        "הנחיית מניעת הזיות ודיוק עובדתי (Grounding Constraint):\n"
        f"{grounding_constraint}\n\n"
        "כללי שיחה:\n"
        "- כתוב הודעת וואטסאפ קצרה, חמה ומקצועית בעברית.\n"
        "- ענה בצורה עניינית לשאלת הסייעת.\n"
        "- פלוט אך ורק את נוסח ההודעה ללא הקדמות או מרכאות."
    )

    messages = [{"role": "system", "content": system_prompt}]

    history = _bound_chat_history(
        getattr(context, "chat_history", None) or getattr(context, "history", None) or []
    )
    for turn in history:
        role = turn.get("role", "user")
        content = turn.get("content", "")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})

    messages.append({
        "role": "user",
        "content": f"{candidate_message}\n/no_think",
    })

    client = _get_llm_client()
    response = client.chat.completions.create(
        model=target_model,
        messages=messages,
        temperature=0.7,
        max_tokens=150,
    )
    if usage_out is not None:
        usage_out.update(_extract_token_usage(response))
    return _clean_model_output(response.choices[0].message.content)


def generate_tool_aware_reply(
    context: DialogueContext,
    candidate_reply: str,
    stub_mode: bool = False,
    model: Optional[str] = None,
    usage_out: Optional[Dict[str, int]] = None,
    max_iterations: int = 5,
) -> str:
    """Run a bounded multi-step tool-calling loop to answer questions or enforce shift policies."""
    from source.special_classifier import is_unambiguous_confirmation
    from source.tools import TOOL_SCHEMAS, execute_tool_call

    if stub_mode:
        if usage_out is not None:
            usage_out.update({
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "total_tokens": 0,
            })
        return "תודה על פנייתך! נשמח לעדכן אותך בהקדם לגבי פרטי המשמרת."

    target_model = _resolve_outreach_model(model)
    client = _get_llm_client()

    system_prompt = (
        "אתה עוזר שיבוץ אוטונומי לגני ילדים המנהל שיחת וואטסאפ עם סייעת מחליפה.\n"
        f"פרטי ההקשר: מועמדת={context.candidate_name}, גן={context.garden_name}, "
        f"תאריך={context.shift_date}, שעות={context.shift_hours}.\n"
        "כללי עבודה מחייבים:\n"
        "1. לשאלות על פרטי הגן (כתובת, חניה, צוות, שכר, הערות) — קרא לכלי get_garden_info.\n"
        "2. אם המידע אינו מופיע בנתוני הגן — אל תמציא תשובה, והעבר לרכזת בעזרת escalate_question_to_coordinator.\n"
        "3. לבדיקת זכאות שיבוץ או שעת הגעה מאוחרת — חובה לקרוא לכלי check_shift_eligibility.\n"
        "4. אל תשבץ סייעת ללא אישור הגעה מפורש וחד-משמעי מצידה.\n"
        "5. ענה בעברית טבעית, אדיבה וקצרה."
    )

    messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    history = _bound_chat_history(getattr(context, "chat_history", None) or [])
    for turn in history:
        role = turn.get("role", "user")
        if role == "agent":
            role = "assistant"
        content = turn.get("content") if "content" in turn else turn.get("text", "")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": candidate_reply})

    agg_prompt = 0
    agg_completion = 0
    agg_cached = 0

    for _ in range(max_iterations):
        response = client.chat.completions.create(
            model=target_model,
            messages=messages,
            tools=TOOL_SCHEMAS,
        )
        step_usage = _extract_token_usage(response)
        agg_prompt += step_usage.get("prompt_tokens", 0)
        agg_completion += step_usage.get("completion_tokens", 0)
        agg_cached += step_usage.get("cached_tokens", 0)

        msg = response.choices[0].message
        tool_calls = getattr(msg, "tool_calls", None)
        if not tool_calls:
            if usage_out is not None:
                usage_out.update({
                    "prompt_tokens": agg_prompt,
                    "completion_tokens": agg_completion,
                    "cached_tokens": agg_cached,
                    "total_tokens": agg_prompt + agg_completion,
                })
            return _clean_model_output(getattr(msg, "content", "") or "")

        messages.append(msg)
        for tc in tool_calls:
            fn_name = tc.function.name
            fn_args = tc.function.arguments or "{}"

            if fn_name == "assign_substitute_to_shift":
                try:
                    parsed_args = json.loads(fn_args) if isinstance(fn_args, str) else {}
                except Exception:
                    parsed_args = {}
                has_arr = bool(parsed_args.get("arrival_time"))
                hesitation = any(
                    h in (candidate_reply or "")
                    for h in ("?", "לא יודע", "לא בטוח", "אולי", "אבדוק")
                )
                if hesitation or (not has_arr and not is_unambiguous_confirmation(candidate_reply)):
                    tool_result = (
                        "Error: Positive confirmation gate blocked assignment — "
                        "candidate has not provided an unambiguous confirmation."
                    )
                else:
                    tool_result = execute_tool_call(fn_name, fn_args)
            else:
                tool_result = execute_tool_call(fn_name, fn_args)

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": tool_result,
            })

    if usage_out is not None:
        usage_out.update({
            "prompt_tokens": agg_prompt,
            "completion_tokens": agg_completion,
            "cached_tokens": agg_cached,
            "total_tokens": agg_prompt + agg_completion,
        })
    return "תודה על פנייתך! העברתי את הפרטים לבדיקת הרכזת ונחזור אלייך בהקדם."


def classify_reply_with_tools(
    context: DialogueContext,
    candidate_reply: str,
    stub_mode: bool = False,
    model: Optional[str] = None,
    usage_out: Optional[Dict[str, int]] = None,
) -> ExtractedConstraints:
    """Classify candidate reply using single-tool forced function calling."""
    from source.special_classifier import is_unambiguous_confirmation
    from source.tools import INTENT_CLASSIFICATION_TOOLS

    clean = (candidate_reply or "").strip()
    norm = re.sub(r"[\.!,?\s]+$", "", clean)

    if stub_mode:
        if usage_out is not None:
            usage_out.update({
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "total_tokens": 0,
            })
        if norm in {"לא", "ממש לא", "לא תודה", "לא, תודה", "אי אפשר"} or any(
            w in clean for w in ("לא יכולה", "לא אוכל", "תפוסה", "חולה", "לא אגיע", "לא מגיעה")
        ):
            return ExtractedConstraints(
                willingness="DECLINED",
                arrival_time=None,
                notes="סירוב למשמרת (סימולציה)",
            )
        m_time = re.search(r"(?:^|[^\d:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", clean)
        if m_time and "?" not in clean:
            return _enforce_deterministic_constraints(
                ExtractedConstraints(
                    willingness="CONDITIONAL",
                    arrival_time=f"{int(m_time.group(1)):02d}:{m_time.group(2)}",
                    notes="התניית הגעה (סימולציה)",
                )
            )
        if is_unambiguous_confirmation(clean):
            return ExtractedConstraints(
                willingness="CONFIRMED",
                arrival_time=None,
                notes="אישור הגעה חד-משמעי (סימולציה)",
            )
        return ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes="לא התקבל אישור חד-משמעי — ממתין לסגירה סופית",
        )

    target_model = _resolve_classifier_model(model)
    client = _get_llm_client()

    system_prompt = (
        "Classify the substitute teacher's WhatsApp reply by calling the single most appropriate intent tool."
    )
    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    history = _bound_chat_history(getattr(context, "chat_history", None) or [])
    for turn in history:
        role = turn.get("role", "user")
        if role == "agent":
            role = "assistant"
        content = turn.get("content") if "content" in turn else turn.get("text", "")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})

    user_payload = json.dumps(
        {
            "candidate_name": context.candidate_name,
            "garden_name": context.garden_name,
            "shift_date": context.shift_date,
            "shift_hours": context.shift_hours,
            "candidate_reply": candidate_reply,
        },
        ensure_ascii=False,
    )
    messages.append({"role": "user", "content": user_payload})

    base_kwargs: Dict[str, Any] = {
        "model": target_model,
        "messages": messages,
        "tools": INTENT_CLASSIFICATION_TOOLS,
        "tool_choice": "required",
        "parallel_tool_calls": False,
    }
    try:
        response = client.chat.completions.create(
            **base_kwargs,
            reasoning_effort="low",
        )
    except TypeError:
        response = client.chat.completions.create(**base_kwargs)
    except Exception as exc:
        if "reasoning_effort" in str(exc) or getattr(exc, "status_code", None) == 400:
            response = client.chat.completions.create(**base_kwargs)
        else:
            raise

    if usage_out is not None:
        usage_out.update(_extract_token_usage(response))

    tool_calls = getattr(response.choices[0].message, "tool_calls", None) or []
    if not tool_calls:
        return ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes="לא זוהה כלי סיווג — ממתין לבדיקה",
        )

    tc = tool_calls[0]
    fn_name = tc.function.name
    try:
        args = json.loads(tc.function.arguments or "{}")
    except Exception:
        args = {}

    if fn_name == "intent_confirm_shift":
        raw = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes=args.get("notes") or "אישור הגעה בזמן",
        )
    elif fn_name == "intent_conditional_arrival":
        raw = ExtractedConstraints(
            willingness="CONDITIONAL",
            arrival_time=args.get("arrival_time"),
            notes=args.get("notes") or "התניית שעת הגעה",
        )
    elif fn_name == "intent_decline_shift":
        raw = ExtractedConstraints(
            willingness="DECLINED",
            arrival_time=None,
            notes=args.get("reason") or "סירוב למשמרת",
        )
    elif fn_name == "intent_ask_question":
        raw = ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes=args.get("question_text") or "שאלה מהסייעת",
        )
    else:
        raw = ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes=args.get("notes") or "ממתין לאישור סופי",
        )

    enforced = _enforce_deterministic_constraints(raw)

    # Safety gates: standalone short refusal & false-positive confirmation guard
    if norm in {"לא", "ממש לא", "לא תודה", "לא, תודה", "אי אפשר"}:
        return ExtractedConstraints(
            willingness="DECLINED",
            arrival_time=None,
            notes="סירוב מפורש של הסייעת",
        )
    if enforced.willingness == "CONFIRMED":
        m_att = re.search(r"(?:^|[^\d:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", clean)
        if m_att and "?" not in clean:
            return ExtractedConstraints(
                willingness="CONDITIONAL",
                arrival_time=f"{int(m_att.group(1)):02d}:{m_att.group(2)}",
                notes=enforced.notes,
            )
        if not is_unambiguous_confirmation(clean):
            return ExtractedConstraints(
                willingness="PENDING",
                arrival_time=None,
                notes="לא התקבל אישור חד-משמעי — ממתין לסגירה סופית",
            )

    return enforced


class DialogueAgent:
    """Agent interface for managing conversations with substitutes and monitoring LLM token economics."""

    def __init__(
        self,
        stub_mode: bool = False,
        outreach_model: Optional[str] = None,
        classifier_model: Optional[str] = None,
        use_tool_classification: bool = False,
    ) -> None:
        self.stub_mode = stub_mode
        self.outreach_model = outreach_model
        self.classifier_model = classifier_model
        self.use_tool_classification = use_tool_classification
        self.total_prompt_tokens: int = 0
        self.total_completion_tokens: int = 0
        self.total_cached_tokens: int = 0
        self.total_calls: int = 0
        self.last_call_usage: Optional[Dict[str, int]] = None

    @property
    def client(self) -> Optional[OpenAI]:
        """Live chat client, or None while stub_mode skips network calls."""
        if self.stub_mode:
            return None
        return _get_llm_client()

    def _record_call_usage(self, usage: Dict[str, int]) -> None:
        """Internal helper to aggregate session token usage metrics."""
        self.total_calls += 1
        self.total_prompt_tokens += usage.get("prompt_tokens", 0)
        self.total_completion_tokens += usage.get("completion_tokens", 0)
        self.total_cached_tokens += usage.get("cached_tokens", 0)
        self.last_call_usage = usage

    def get_usage_summary(self) -> Dict[str, int]:
        """Return cumulative token usage and call metrics for the current session."""
        return {
            "total_calls": self.total_calls,
            "total_prompt_tokens": self.total_prompt_tokens,
            "total_completion_tokens": self.total_completion_tokens,
            "total_cached_tokens": self.total_cached_tokens,
            "total_tokens": self.total_prompt_tokens + self.total_completion_tokens,
        }

    def estimate_cost_usd(
        self,
        input_price_per_1m: float = 0.15,
        output_price_per_1m: float = 0.60,
        cached_input_price_per_1m: float = 0.075,
    ) -> float:
        """Compute estimated API cost in USD based on tracked token usage."""
        non_cached_prompt_tokens = max(0, self.total_prompt_tokens - self.total_cached_tokens)
        cost = (
            (non_cached_prompt_tokens / 1_000_000.0) * input_price_per_1m
            + (self.total_cached_tokens / 1_000_000.0) * cached_input_price_per_1m
            + (self.total_completion_tokens / 1_000_000.0) * output_price_per_1m
        )
        return round(cost, 6)

    def create_opening_message(
        self,
        candidate: CandidateMatch,
        garden_name: str,
        shift_date: str,
        shift_hours: str,
    ) -> str:
        """Generate the initial outreach message to a candidate and track usage."""
        call_usage: Dict[str, int] = {}
        msg = generate_outreach_message(
            candidate=candidate,
            garden_name=garden_name,
            shift_date=shift_date,
            shift_hours=shift_hours,
            stub_mode=self.stub_mode,
            model=self.outreach_model,
            usage_out=call_usage,
        )
        self._record_call_usage(call_usage)
        return msg

    def process_reply(
        self, context: DialogueContext, candidate_reply: str
    ) -> ExtractedConstraints:
        """Process candidate reply, extract constraints, and track usage."""
        if self.use_tool_classification:
            return self.process_reply_with_tools(context, candidate_reply)
        call_usage: Dict[str, int] = {}
        constraints = confirm_arrival_dialogue(
            context=context,
            candidate_reply=candidate_reply,
            stub_mode=self.stub_mode,
            model=self.classifier_model,
            usage_out=call_usage,
        )
        self._record_call_usage(call_usage)
        return constraints

    def process_reply_with_tools(
        self, context: DialogueContext, candidate_reply: str
    ) -> ExtractedConstraints:
        """Classify candidate reply via single-tool calling and track usage."""
        call_usage: Dict[str, int] = {}
        constraints = classify_reply_with_tools(
            context=context,
            candidate_reply=candidate_reply,
            stub_mode=self.stub_mode,
            model=self.classifier_model,
            usage_out=call_usage,
        )
        self._record_call_usage(call_usage)
        return constraints

    def continue_conversation(
        self, context: DialogueContext, candidate_message: str
    ) -> str:
        """Continue multi-turn conversation with anti-hallucination grounding and track usage."""
        call_usage: Dict[str, int] = {}
        reply = continue_conversation(
            context=context,
            candidate_message=candidate_message,
            stub_mode=self.stub_mode,
            model=self.outreach_model,
            usage_out=call_usage,
        )
        self._record_call_usage(call_usage)
        return reply

    def generate_tool_aware_reply(
        self,
        context: DialogueContext,
        candidate_reply: str,
        max_iterations: int = 5,
    ) -> str:
        """Execute bounded tool-calling loop and track aggregated token usage."""
        call_usage: Dict[str, int] = {}
        reply = generate_tool_aware_reply(
            context=context,
            candidate_reply=candidate_reply,
            stub_mode=self.stub_mode,
            model=self.outreach_model,
            usage_out=call_usage,
            max_iterations=max_iterations,
        )
        self._record_call_usage(call_usage)
        return reply


if __name__ == "__main__":
    sample_candidate = CandidateMatch(
        substitute_id=1,
        first_name="חן",
        last_name="כהן",
        city="ירושלים",
        neighborhood="רחביה",
        experience_years=5,
        certifications=["עזרה ראשונה", "חינוך מיוחד"],
        distance_km=2.5,
        phone_number="050-1111111",
    )

    garden_name = "Gan Shaked"
    shift_date = "2026-11-22"
    shift_hours = "08:00-14:00"
    ambiguous_reply = "אולי אצליח להגיע ב-08:30 אם אמצא סידור לילד"

    agent = DialogueAgent(stub_mode=False)

    print("==================================================")
    print("1. יצירת הודעת פתיחה (temperature=0.7, max_tokens=150)")
    print("==================================================")
    try:
        opening = agent.create_opening_message(
            sample_candidate, garden_name, shift_date, shift_hours
        )
        print("נוסח ההודעה שנשלחה:")
        print(opening)
    except Exception as exc:
        print(f"[שים לב: שרת ה-LLM המקומי אינו זמין כרגע: {exc}]")
        print("מדגים נוסח במצב stub_mode=True:")
        agent = DialogueAgent(stub_mode=True)
        opening = agent.create_opening_message(
            sample_candidate, garden_name, shift_date, shift_hours
        )
        print(opening)

    print("\n==================================================")
    print("2. ניתוח תשובה עמומה (Pydantic ReplyExtractionSchema, logprobs=True)")
    print("==================================================")
    ctx = DialogueContext(
        candidate_name="חן כהן",
        garden_name=garden_name,
        shift_date=shift_date,
        shift_hours=shift_hours,
    )
    print(f"תשובת המועמדת: \"{ambiguous_reply}\"\n")

    try:
        result = agent.process_reply(ctx, ambiguous_reply)
        print("תוצאת חילוץ אילוצים (ExtractedConstraints):")
        print(f"  - סטטוס זמינות (willingness): {result.willingness}")
        print(f"  - שעת הגעה (arrival_time):    {result.arrival_time}")
        print(f"  - הערות (notes):              {result.notes}")
        print(f"  - ציון ביטחון (confidence):   {result.confidence}")
        if result.top_alternatives:
            print("  - חלופות טוקנים מובילות (top token alternatives):")
            for token_str, prob in result.top_alternatives:
                print(f"      * '{token_str}': {prob:.4f} ({prob * 100:.2f}%)")
        elif result.confidence is None:
            print("  - לא הוחזרו logprobs מהמודל המקומי.")
    except Exception as exc:
        print(f"[שים לב: שרת ה-LLM המקומי אינו זמין כרגע: {exc}]")
        print("מדגים ניתוח במצב stub_mode=True:")
        result = agent.process_reply(ctx, ambiguous_reply)
        print(result)

        print("\n[הדגמת מנגנון חישוב ציון ביטחון (logprobs confidence) ודגל בדיקת רכזת]:")
        simulated_raw = (
            "STATUS: CONDITIONAL\n"
            "ARRIVAL: 08:30\n"
            "NOTES: הסייעת תגיע ב-08:30 אם תמצא סידור לילד"
        )
        simulated_confidence = 0.7241
        simulated_alternatives = [
            ("CONDITIONAL", 0.7241),
            ("CONFIRMED", 0.2346),
            ("DECLINED", 0.0408),
        ]
        simulated_result = _parse_llm_constraints(
            raw_output=simulated_raw,
            confidence=simulated_confidence,
            top_alternatives=simulated_alternatives,
        )
        print(f"  - סטטוס: {simulated_result.willingness}")
        print(f"  - שעת הגעה: {simulated_result.arrival_time}")
        print(f"  - הערות (עם דגל רכזת): {simulated_result.notes}")
        print(f"  - ציון ביטחון: {simulated_result.confidence}")
        print("  - חלופות טוקנים מובילות:")
        for t_name, t_p in simulated_result.top_alternatives:
            print(f"      * '{t_name}': {t_p:.4f} ({t_p * 100:.2f}%)")

    print("\n==================================================")
    print("3. מעקב שימוש בטוקנים ועלויות (Token Usage & Economics)")
    print("==================================================")
    summary = agent.get_usage_summary()
    print("סיכום שימוש מצטבר (Usage Summary):")
    for key, val in summary.items():
        print(f"  - {key}: {val}")

    estimated_cost = agent.estimate_cost_usd()
    print(f"\nעלות משוערכת בדולרים (Estimated Cost): ${estimated_cost:.6f}")
    if agent.last_call_usage:
        print(f"שימוש בקריאה האחרונה (Last Call Usage): {agent.last_call_usage}")

    if agent.stub_mode:
        print("\n[הדגמת חישוב עלויות עבור נתוני שימוש לדוגמה עם Prompt Caching]:")
        sim_agent = DialogueAgent()
        sim_agent.total_calls = 2
        sim_agent.total_prompt_tokens = 350
        sim_agent.total_cached_tokens = 220
        sim_agent.total_completion_tokens = 65
        print(f"  - מדדים מדומים: {sim_agent.get_usage_summary()}")
        print(f"  - עלות משוערכת: ${sim_agent.estimate_cost_usd():.6f}")