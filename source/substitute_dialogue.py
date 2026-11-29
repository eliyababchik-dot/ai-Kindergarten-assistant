"""Black-box domain facade for substitute scheduling dialogue operations.

Provides a clean, domain-centric API for drafting shift invitations, answering
substitute follow-up questions, and classifying substitute replies into
structured scheduling constraints. All LLM implementation details (such as
``DialogueAgent``, prompt templates, few-shot examples, model names, ``openai``
clients, and token tracking) are encapsulated behind this boundary, and all
provider or transport failures are translated into domain exceptions.
"""

import os as _os

try:
    from source import dialogue_agent as _dialogue_agent
    from source import special_classifier as _special_classifier
    from source.exceptions import (
        DialogueAuthenticationError,
        DialogueConnectionError,
        DialogueRateLimitError,
        DialogueResponseError,
        DialogueServiceError,
        translate_provider_error as _translate_provider_error,
    )
    from source.models import (
        CandidateMatch as _CandidateMatch,
        DialogueContext,
        ExtractedConstraints,
    )
except (ImportError, ModuleNotFoundError):  # pragma: no cover
    import dialogue_agent as _dialogue_agent  # type: ignore
    import special_classifier as _special_classifier  # type: ignore
    from exceptions import (  # type: ignore
        DialogueAuthenticationError,
        DialogueConnectionError,
        DialogueRateLimitError,
        DialogueResponseError,
        DialogueServiceError,
        translate_provider_error as _translate_provider_error,
    )
    from models import (  # type: ignore
        CandidateMatch as _CandidateMatch,
        DialogueContext,
        ExtractedConstraints,
    )


def _context_to_candidate_match(shift: DialogueContext) -> _CandidateMatch:
    """Adapt a DialogueContext into a CandidateMatch for opening outreach."""
    full_name = (shift.candidate_name or "").strip()
    parts = full_name.split(None, 1)
    first_name = parts[0] if parts else ""
    last_name = parts[1] if len(parts) > 1 else ""
    return _CandidateMatch(
        substitute_id=0,
        first_name=first_name,
        last_name=last_name,
        city="",
        neighborhood="",
        experience_years=0,
        certifications=[],
        distance_km=0.0,
        phone_number=shift.candidate_phone or "",
    )


def draft_shift_invitation(
    shift: DialogueContext,
    *,
    stub_mode: bool = False,
) -> str:
    """Draft a Hebrew WhatsApp shift invitation message for a substitute.

    Args:
        shift: Domain context describing the candidate and shift details.
        stub_mode: When True, returns a deterministic offline message without
            calling an external LLM server.

    Returns:
        The formatted invitation message text.

    Raises:
        DialogueServiceError: If generating the invitation fails or returns empty output.
    """
    try:
        agent = _dialogue_agent.DialogueAgent(stub_mode=stub_mode)
        candidate = _context_to_candidate_match(shift)
        message = agent.create_opening_message(
            candidate=candidate,
            garden_name=shift.garden_name,
            shift_date=shift.shift_date,
            shift_hours=shift.shift_hours,
        )
        if not isinstance(message, str) or not message.strip():
            raise DialogueResponseError(
                "התקבלה הודעת הזמנה ריקה משירות הבינה המלאכותית."
            )
        return message
    except Exception as exc:
        translated = _translate_provider_error(exc)
        if translated is exc:
            raise
        raise translated from exc


def reply_to_substitute_question(
    shift: DialogueContext,
    message_text: str,
    *,
    stub_mode: bool = False,
) -> str:
    """Generate a grounded Hebrew reply to a substitute's follow-up question.

    Args:
        shift: Domain context including shift details and conversation history.
        message_text: The substitute's incoming question or message.
        stub_mode: When True, returns a deterministic offline reply without
            calling an external LLM server.

    Returns:
        The generated reply text.

    Raises:
        DialogueServiceError: If generating the reply fails or returns empty output.
    """
    try:
        agent = _dialogue_agent.DialogueAgent(stub_mode=stub_mode)
        reply = agent.continue_conversation(
            context=shift,
            candidate_message=message_text,
        )
        if not isinstance(reply, str) or not reply.strip():
            raise DialogueResponseError(
                "התקבלה תשובה ריקה משירות הבינה המלאכותית."
            )
        return reply
    except Exception as exc:
        translated = _translate_provider_error(exc)
        if translated is exc:
            raise
        raise translated from exc


def classify_substitute_reply(
    shift: DialogueContext,
    reply_text: str,
    *,
    stub_mode: bool = False,
    use_special_classifier: bool = False,
) -> ExtractedConstraints:
    """Classify a substitute's reply and extract scheduling constraints.

    Args:
        shift: Domain context describing the candidate and shift details.
        reply_text: The substitute's WhatsApp reply text.
        stub_mode: When True, returns deterministic stub constraints without
            calling an external LLM server.
        use_special_classifier: When True (or when ``USE_HF_PRECLASSIFIER=true``
            is set in the environment), tries the fast special-purpose NLI
            pre-classifier before falling back to the general-purpose LLM.

    Returns:
        An ExtractedConstraints instance with availability status and constraints.

    Raises:
        DialogueServiceError: If classification fails or returns invalid output.
    """
    try:
        env_enabled = _os.getenv("USE_HF_PRECLASSIFIER", "").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        if (use_special_classifier or env_enabled) and not stub_mode:
            fast_result = _special_classifier.SpecialPurposeReplyClassifier().try_fast_classify(
                reply_text
            )
            if isinstance(fast_result, ExtractedConstraints):
                return fast_result

        agent = _dialogue_agent.DialogueAgent(stub_mode=stub_mode)
        constraints = agent.process_reply(
            context=shift,
            candidate_reply=reply_text,
        )
        if constraints is None:
            raise DialogueResponseError(
                "התקבלה תוצאה ריקה בעת סיווג תשובת הסייעת."
            )
        return constraints
    except Exception as exc:
        translated = _translate_provider_error(exc)
        if translated is exc:
            raise
        raise translated from exc


__all__ = [
    # Domain types
    "DialogueContext",
    "ExtractedConstraints",
    # Domain exceptions
    "DialogueServiceError",
    "DialogueConnectionError",
    "DialogueAuthenticationError",
    "DialogueRateLimitError",
    "DialogueResponseError",
    # Black-box domain functions
    "draft_shift_invitation",
    "reply_to_substitute_question",
    "classify_substitute_reply",
]
