"""End-to-End Orchestrator connecting Absence Report -> Auto Stage 3 Ranking -> Top-3 WhatsApp Outreach -> Policy-Gated Assignment.

Pipeline flow:
1. Coordinator reports an absence -> ``dispatch_absence_pipeline`` immediately:
   a. Opens the absence request in LiveDataStore.
   b. Automatically runs Stage 3 SQL filtering + heuristic scoring & ranking.
   c. Selects the Top 3 ranked candidates and dispatches personalized WhatsApp
      confirmation messages to all 3 simultaneously.
2. When any candidate replies via ``process_candidate_whatsapp_reply``:
   a. Evaluates the reply (via LLM when enabled, or deterministic Hebrew NLU fallback).
   b. Runs a deterministic Policy Gate (``POLICY_CONFIG``) that separates language
      understanding from assignment decisions — preventing accidental assignment on
      late arrivals, early departures, caveats, or ambiguous replies.
   c. Supports a 2-step negotiation flow for partial availability:
      - Step 1: Asks whether the substitute can arrive on time / cover the full shift.
      - Step 2: If she confirms full shift -> auto-assigns & closes competing threads.
                If she insists on partial hours -> marks ``PARTIAL_OFFER``, keeps
                competing threads open, and surfaces coordinator approve/reject controls.
"""

import os
import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from source import data_store
    from source.dialogue_agent import generate_tool_aware_reply
    from source.special_classifier import is_unambiguous_confirmation
    from source.substitute_dialogue import (
        DialogueContext,
        DialogueServiceError,
        ExtractedConstraints,
        classify_substitute_reply,
        draft_shift_invitation,
        reply_to_substitute_question,
    )
    from source.tools import (
        assign_substitute_to_shift,
        check_shift_eligibility,
        escalate_question_to_coordinator,
        get_garden_info,
        rank_candidates_for_absence,
        report_staff_absence,
    )
except (ImportError, ModuleNotFoundError):  # pragma: no cover
    import data_store  # type: ignore
    from dialogue_agent import generate_tool_aware_reply  # type: ignore
    from special_classifier import is_unambiguous_confirmation  # type: ignore
    from substitute_dialogue import (  # type: ignore
        DialogueContext,
        DialogueServiceError,
        ExtractedConstraints,
        classify_substitute_reply,
        draft_shift_invitation,
        reply_to_substitute_question,
    )
    from tools import (  # type: ignore
        assign_substitute_to_shift,
        check_shift_eligibility,
        escalate_question_to_coordinator,
        get_garden_info,
        rank_candidates_for_absence,
        report_staff_absence,
    )


TOP_K_OUTREACH: int = 3

# Central policy configuration — tune operational guardrails in one place
POLICY_CONFIG: Dict[str, Any] = {
    "max_auto_late_minutes": 0,             # 0 = כל איחור עובר בירור הקדמה ואז אישור רכזת
    "max_auto_early_leave_minutes": 0,      # 0 = כל יציאה מוקדמת עוברת בירור ואז אישור רכזת
    "ask_before_escalating_partial": True,  # קודם לשאול אם תוכל להגיע בזמן, ורק אז להעביר לרכזת
    "close_others_on_partial": False,       # לא לסגור שיחות מתחרות בזמן הצעה חלקית
    "min_confidence": 0.85,                 # סף ביטחון מינימלי להחלטה אוטומטית
}

# Marker phrases stored in bot messages to track multi-turn negotiation stage reliably
_CLARIFY_TIME_MARKER = "באיזו שעה תוכלי להגיע"
_NEGOTIATE_ON_TIME_MARKER = "האם יש סיכוי שתוכלי להגיע בכל זאת בזמן"
_NEGOTIATE_FULL_END_MARKER = "האם יש סיכוי שתוכלי להישאר בכל זאת עד"


def compose_initial_outreach_message(
    candidate_first_name: str,
    garden_name: str,
    garden_address: str,
    day_of_week: str,
    shift_date: str,
    shift_hours: str,
    notes: str = "",
) -> str:
    """Build a friendly, clear Hebrew WhatsApp outreach message for a ranked substitute."""
    note_part = f"\nדגש למשמרת: {notes}" if notes else ""
    addr_part = f" ({garden_address})" if garden_address else ""
    return (
        f"היי {candidate_first_name}, כאן מוקד שיבוץ הסייעות 🌸\n"
        f"התפנתה קריאת החלפה דחופה ב{garden_name}{addr_part} "
        f"ליום {day_of_week} ({shift_date}) בשעות {shift_hours}.{note_part}\n"
        f"הפנייה נשלחה במקביל ל-3 סייעות מובילות — הראשונה שתאשר תשובץ למשמרת.\n"
        f"האם את מאשרת הגעה?"
    )


def _should_use_llm(use_llm: Optional[bool]) -> bool:
    """Resolve whether live LLM dialogue is enabled for outreach calls."""
    if use_llm is not None:
        return bool(use_llm)
    return os.getenv("OUTREACH_USE_LLM", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def _build_dialogue_context(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    shift_hours: str,
    candidate_phone: str = "",
    messages: Optional[List[Dict[str, Any]]] = None,
) -> DialogueContext:
    """Construct a multi-turn DialogueContext from an outreach thread record."""
    chat_history = [
        {
            "role": "assistant" if m.get("sender") == "bot" else "user",
            "content": m.get("text", ""),
        }
        for m in (messages or [])
        if m.get("text")
    ]
    return DialogueContext(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        shift_hours=shift_hours,
        candidate_phone=candidate_phone,
        chat_history=chat_history,
    )


def _constraints_payload(
    constraints: ExtractedConstraints, delay_minutes: int = 0
) -> Dict[str, Any]:
    """Convert ExtractedConstraints into a dict for LiveDataStore thread persistence."""
    return {
        "willingness": constraints.willingness,
        "arrival_time": constraints.arrival_time,
        "delay_minutes": int(delay_minutes),
        "confidence": constraints.confidence,
        "notes": constraints.notes,
    }


def _hhmm_to_minutes(hhmm: Optional[str]) -> Optional[int]:
    if not hhmm:
        return None
    m = re.match(r"^\s*([01]?\d|2[0-3]):([0-5]\d)\s*$", hhmm)
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def _minutes_to_hhmm(total_minutes: int) -> str:
    clamped = max(0, min(23 * 60 + 59, int(total_minutes)))
    return f"{clamped // 60:02d}:{clamped % 60:02d}"


def _parse_shift_hours(shift_hours: str) -> Tuple[Optional[str], Optional[str]]:
    """Parse '07:30-14:00' / '07:30 - 14:00' / '07:30–14:00' into (start, end)."""
    matches = re.findall(r"([01]?\d|2[0-3]):([0-5]\d)", shift_hours or "")
    if len(matches) >= 2:
        start = f"{int(matches[0][0]):02d}:{matches[0][1]}"
        end = f"{int(matches[1][0]):02d}:{matches[1][1]}"
        return start, end
    if len(matches) == 1:
        start = f"{int(matches[0][0]):02d}:{matches[0][1]}"
        return start, None
    return None, None


def _normalize_hour_for_kindergarten(hour: int, minute: int = 0) -> str:
    """Normalize shorthand Israeli spoken hours (e.g. 1..4 -> 13..16 in daytime shifts)."""
    if 1 <= hour <= 4:
        hour += 12
    return f"{hour:02d}:{minute:02d}"


def _extract_time_signals(
    reply_text: str,
    shift_start: Optional[str],
    shift_end: Optional[str],
) -> Dict[str, Any]:
    """Deterministic extractor for arrival times, early departures, late phrases, and caveats."""
    clean = (reply_text or "").strip()
    start_min = _hhmm_to_minutes(shift_start)
    end_min = _hhmm_to_minutes(shift_end)

    departure_time: Optional[str] = None
    departure_spans: List[Tuple[int, int]] = []

    # 1. Explicit early-departure patterns (e.g. "עד 12:00", "רק עד 13", "חייבת לצאת ב-12:30")
    dep_patterns = (
        r"(?:רק\s+)?עד\s+(?:ה?שעה\s+)?([01]?\d|2[0-3]):([0-5]\d)",
        r"(?:לצאת|יוצאת|אצא|לעזוב)\s+(?:ב-?\s*|בשעה\s+)?([01]?\d|2[0-3]):([0-5]\d)",
    )
    for pat in dep_patterns:
        m = re.search(pat, clean)
        if m:
            departure_time = f"{int(m.group(1)):02d}:{m.group(2)}"
            departure_spans.append(m.span())
            break

    if not departure_time:
        dep_short_patterns = (
            r"(?:רק\s+)?עד\s+(?:ה?שעה\s+)?([01]?\d|2[0-3])(\s+וחצי)?(?=$|[\s,\.!\?])",
            r"(?:לצאת|יוצאת|אצא|לעזוב)\s+(?:ב-?\s*|בשעה\s+)?([01]?\d|2[0-3])(\s+וחצי)?(?=$|[\s,\.!\?])",
        )
        for pat in dep_short_patterns:
            m = re.search(pat, clean)
            if m:
                minute = 30 if m.group(2) else 0
                departure_time = _normalize_hour_for_kindergarten(int(m.group(1)), minute)
                departure_spans.append(m.span())
                break

    # Mask departure spans so arrival regex won't re-read departure hour as arrival hour
    arrival_search_text = clean
    for s_idx, e_idx in sorted(departure_spans, reverse=True):
        arrival_search_text = arrival_search_text[:s_idx] + " " + arrival_search_text[e_idx:]

    # 2. Explicit arrival time: HH:MM
    arrival_time: Optional[str] = None
    hm = re.search(r"(?:^|[^\d:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", arrival_search_text)
    if hm:
        arrival_time = f"{int(hm.group(1)):02d}:{hm.group(2)}"

    # 3. Shorthand numeric arrival hour (e.g. "ב-9", "ב9", "מ-8 וחצי", "בשעה 9", "בסביבות 9")
    if not arrival_time:
        sm = re.search(
            r"(?:ב-?|מ-?|בשעה\s+|בסביבות\s+|סביב\s+|בערך\s+ב-?)\s*([01]?\d|2[0-3])(\s+וחצי|\s+ורבע)?(?=$|[\s,\.!\?])",
            arrival_search_text,
        )
        if sm:
            extra = (sm.group(2) or "").strip()
            minute = 30 if "חצי" in extra else (15 if "רבע" in extra else 0)
            arrival_time = _normalize_hour_for_kindergarten(int(sm.group(1)), minute)

    # 4. Spoken Hebrew hours
    if not arrival_time:
        spoken_times = (
            ("שבע וחצי", "07:30"),
            ("שבע ורבע", "07:15"),
            ("רבע לשמונה", "07:45"),
            ("שמונה וחצי", "08:30"),
            ("שמונה ורבע", "08:15"),
            ("רבע לתשע", "08:45"),
            ("תשע וחצי", "09:30"),
            ("תשע ורבע", "09:15"),
            ("רבע לעשר", "09:45"),
            ("עשר וחצי", "10:30"),
            ("בשבע", "07:00"),
            ("בשמונה", "08:00"),
            ("בתשע", "09:00"),
            ("בעשר", "10:00"),
            ("באחת עשרה", "11:00"),
            ("בשתיים עשרה", "12:00"),
            ("בשתים עשרה", "12:00"),
        )
        for phrase, mapped_hhmm in spoken_times:
            if phrase in arrival_search_text:
                arrival_time = mapped_hhmm
                break

    # 5. Relative delay expressions (e.g. "איחור של 20 דקות", "באיחור של חצי שעה", "אאחר ברבע שעה")
    relative_delay_min: Optional[int] = None
    if not arrival_time:
        rel_num = re.search(
            r"(?:איחור\s+של|אאחר\s+ב-?|מאחרת\s+ב-?|לאחר\s+ב-?)\s*(\d{1,3})\s*דק",
            clean,
        )
        if rel_num:
            relative_delay_min = int(rel_num.group(1))
        elif re.search(r"(?:איחור|אאחר|מאחרת|לאחר).*?חצי\s+שעה|חצי\s+שעה\s+איחור", clean):
            relative_delay_min = 30
        elif re.search(r"(?:איחור|אאחר|מאחרת|לאחר).*?רבע\s+שעה|רבע\s+שעה\s+איחור", clean):
            relative_delay_min = 15
        elif re.search(r"(?:איחור|אאחר|מאחרת|לאחר).*?שעה(?:\s|$|[\.,!\?])|שעה\s+איחור", clean):
            relative_delay_min = 60

        if relative_delay_min is not None and start_min is not None:
            arrival_time = _minutes_to_hhmm(start_min + relative_delay_min)

    # 6. Compute delay / early-leave minutes against shift schedule
    delay_minutes = 0
    if arrival_time and start_min is not None:
        arr_min = _hhmm_to_minutes(arrival_time)
        if arr_min is not None:
            delay_minutes = max(0, arr_min - start_min)
    elif relative_delay_min is not None:
        delay_minutes = relative_delay_min

    early_leave_minutes = 0
    if departure_time and end_min is not None:
        dep_min = _hhmm_to_minutes(departure_time)
        if dep_min is not None:
            early_leave_minutes = max(0, end_min - dep_min)

    # 7. Unspecified late / early-leave / caveat markers
    late_markers = (
        "באיחור",
        "איחור",
        "אאחר",
        "מאחרת",
        "לאחר",
        "מאוחר יותר",
        "קצת מאוחר",
        "אגיע מאוחר",
        "לא אספיק בזמן",
        "לא אצליח להגיע בזמן",
        "לא אוכל בזמן",
        "אחרי ההתחלה",
    )
    early_leave_markers = (
        "לצאת מוקדם",
        "אצא מוקדם",
        "חייבת לצאת",
        "צריכה לצאת",
        "רק חצי יום",
        "חצי משמרת",
        "חלק מהמשמרת",
        "חלק מהיום",
    )
    caveat_markers = (
        "אבל",
        "רק אם",
        "בתנאי",
        "רק מ",
        "רק ב",
        "רק עד",
        "מלבד",
        "חוץ מ",
    )

    unspecified_late = (not arrival_time) and any(m in clean for m in late_markers)
    unspecified_early_leave = (not departure_time) and any(m in clean for m in early_leave_markers)
    has_caveat = any(m in clean for m in caveat_markers)

    return {
        "arrival_time": arrival_time,
        "delay_minutes": delay_minutes,
        "departure_time": departure_time,
        "early_leave_minutes": early_leave_minutes,
        "unspecified_late": unspecified_late,
        "unspecified_early_leave": unspecified_early_leave,
        "has_caveat": has_caveat,
    }


def _detect_negotiation_stage(thread: Dict[str, Any]) -> str:
    """Inspect prior bot messages in the thread to determine current multi-turn stage."""
    bot_msgs = [
        m.get("text", "")
        for m in (thread.get("messages") or [])
        if m.get("sender") == "bot"
    ]
    if not bot_msgs:
        return "NORMAL"
    last_bot = bot_msgs[-1]
    if _NEGOTIATE_ON_TIME_MARKER in last_bot or _NEGOTIATE_FULL_END_MARKER in last_bot:
        return "AWAITING_FULL_SHIFT_CONFIRM"
    if _CLARIFY_TIME_MARKER in last_bot:
        return "AWAITING_TIME_CLARIFICATION"
    if thread.get("status") == "PARTIAL_OFFER":
        return "PARTIAL_OFFER"
    return "NORMAL"


def _is_full_shift_decline(clean_reply: str) -> bool:
    """Return True only when the substitute declines the ENTIRE shift (not just coming on time)."""
    full_decline_markers = (
        "אוותר",
        "מוותרת",
        "תבטלי",
        "תמשיכו הלאה",
        "לא יכולה בכלל",
        "לא אוכל בכלל",
        "לא רלוונטי",
        "חולה",
        "תפוסה",
        "לא פנויה",
        "לא מתאים",
    )
    return any(m in clean_reply for m in full_decline_markers)


def _is_on_time_agreement(clean_reply: str) -> bool:
    """Return True when the substitute agrees to cover the full shift on time in Step 2."""
    on_time_phrases = (
        "בזמן",
        "אסתדר",
        "אתארגן",
        "אקדים",
        "טוב בסדר",
        "בסדר גמור",
        "בסדר, אגיע",
        "בסדר אגיע",
        "אשאר עד הסוף",
        "אוכל להישאר",
        "מאשרת",
        "אגיע",
        "סגור",
        "כן",
    )
    negation_markers = (
        "לא אוכל",
        "לא יכולה",
        "לא אצליח",
        "לא אספיק",
        "אי אפשר",
        "לצערי לא",
        "רק מ",
        "רק ב",
        "רק עד",
        "באיחור",
    )
    if any(n in clean_reply for n in negation_markers):
        return False
    return is_unambiguous_confirmation(clean_reply) or any(
        p in clean_reply for p in on_time_phrases
    )


def dispatch_absence_pipeline(
    garden_name: str,
    shift_date: str,
    start_time: str,
    end_time: str,
    absent_staff_member: str = "",
    notes: str = "",
    requirements: Optional[List[str]] = None,
    top_k: int = TOP_K_OUTREACH,
    use_llm: Optional[bool] = None,
) -> Dict[str, Any]:
    """Execute the full automated pipeline upon coordinator absence reporting."""
    store = data_store.get_default_store()
    llm_enabled = _should_use_llm(use_llm)

    # Step 1: Open the absence request
    created = report_staff_absence(
        garden_name=garden_name,
        shift_date=shift_date,
        start_time=start_time,
        end_time=end_time,
        absent_staff_member=absent_staff_member,
        notes=notes,
        requirements=requirements,
    )
    absence = created["absence"]
    ticket_code = absence["ticket_code"]
    canonical_garden = absence["garden_name"]

    # Step 2: Automatically run Stage 3 SQL filtering & heuristic ranking
    ranking = rank_candidates_for_absence(
        garden_name=canonical_garden,
        shift_date=absence["date"],
        start_time=absence["start_time"],
        end_time=absence["end_time"],
        requirements=absence["requirements"],
    )
    ranked_candidates: List[Dict[str, Any]] = ranking["ranked_candidates"]
    excluded_candidates: List[Dict[str, Any]] = ranking["excluded_candidates"]
    day_of_week: str = ranking["day_of_week"]

    # Step 3: Automatically message Top K (default 3) highest-ranked candidates
    garden_record = store.get_garden(canonical_garden) or {}
    garden_address = garden_record.get("address", "")

    top_candidates = ranked_candidates[: max(1, int(top_k))]
    created_threads: List[Dict[str, Any]] = []
    contacted_names: List[str] = []

    for cand in top_candidates:
        first_name = cand["full_name"].split()[0]
        msg = compose_initial_outreach_message(
            candidate_first_name=first_name,
            garden_name=canonical_garden,
            garden_address=garden_address,
            day_of_week=day_of_week,
            shift_date=absence["date"],
            shift_hours=absence["shift_hours"],
            notes=absence.get("notes", ""),
        )
        if llm_enabled:
            ctx = _build_dialogue_context(
                candidate_name=cand["full_name"],
                garden_name=canonical_garden,
                shift_date=absence["date"],
                shift_hours=absence["shift_hours"],
                candidate_phone=cand["phone_number"],
            )
            try:
                msg = draft_shift_invitation(ctx, stub_mode=False)
            except DialogueServiceError:
                pass

        thread = store.create_outreach_thread(
            absence_code=ticket_code,
            garden_name=canonical_garden,
            shift_date=absence["date"],
            shift_hours=absence["shift_hours"],
            rank=cand["rank"],
            substitute_id=cand["substitute_id"],
            candidate_name=cand["full_name"],
            candidate_phone=cand["phone_number"],
            score=cand["score"],
            initial_message=msg,
        )
        created_threads.append(thread)
        contacted_names.append(cand["full_name"])

    new_status = "IN_PROGRESS" if created_threads else "OPEN"
    updated_absence = store.save_absence_ranking(
        ticket_code=ticket_code,
        day_of_week=day_of_week,
        ranked_candidates=ranked_candidates,
        excluded_candidates=excluded_candidates,
        contacted_candidates=contacted_names,
        new_status=new_status,
    )

    return {
        "absence": updated_absence or absence,
        "ranking": ranking,
        "outreach_threads": created_threads,
    }


def _fallback_classify_reply(
    reply_text: str,
    shift_start: Optional[str] = None,
    shift_end: Optional[str] = None,
) -> ExtractedConstraints:
    """Deterministic Hebrew NLU fallback supporting negations, hesitations, and partial hours."""
    clean = (reply_text or "").strip()
    norm = re.sub(r"[\.!,\?\s]+$", "", clean)

    signals = _extract_time_signals(clean, shift_start, shift_end)

    exact_declines = {
        "לא",
        "ממש לא",
        "לא תודה",
        "לא, תודה",
        "שלילי",
        "אוותר",
        "מוותרת",
    }
    decline_markers = (
        "לא יכולה",
        "לא יכול",
        "לא אוכל",
        "לא פנויה",
        "לא פנוי",
        "לא מתאים",
        "לא מסתדר",
        "לצערי לא",
        "אי אפשר",
        "מוותרת",
        "אוותר",
        "תפוסה",
        "חולה",
        "לא מגיעה",
        "לא מגיע",
        "לא אגיע",
        "לא רלוונטי",
    )
    negation_before_time = re.search(
        r"(?:^|\s)לא\s+(?:ב-?\s*\d|אגיע|מגיעה|אספיק|אוכל)", clean
    )

    has_partial_offer = bool(
        signals["arrival_time"]
        or signals["departure_time"]
        or signals["unspecified_late"]
        or signals["unspecified_early_leave"]
    )

    if (
        norm in exact_declines
        or (not has_partial_offer and (any(m in clean for m in decline_markers) or negation_before_time))
    ):
        return ExtractedConstraints(
            willingness="DECLINED",
            arrival_time=None,
            notes="סירוב מפורש של הסייעת",
            confidence=0.97,
        )

    hesitation_markers = (
        "לא יודע",
        "לא בטוח",
        "אולי",
        "אבדוק",
        "לבדוק",
        "נראה לי",
        "תלוי",
        "אנסה",
        "מנסה",
    )
    if has_partial_offer and not any(h in clean for h in hesitation_markers):
        note_parts: List[str] = []
        if signals["arrival_time"]:
            note_parts.append(f"הגעה בשעה {signals['arrival_time']}")
        elif signals["unspecified_late"]:
            note_parts.append("הגעה באיחור (ללא שעה)")
        if signals["departure_time"]:
            note_parts.append(f"יציאה בשעה {signals['departure_time']}")
        elif signals["unspecified_early_leave"]:
            note_parts.append("יציאה מוקדמת (ללא שעה)")
        return ExtractedConstraints(
            willingness="CONDITIONAL",
            arrival_time=signals["arrival_time"],
            notes=", ".join(note_parts) or "התניית שעות",
            confidence=0.95,
        )

    if (
        is_unambiguous_confirmation(clean)
        and not signals["has_caveat"]
        and not any(h in clean for h in hesitation_markers)
        and "?" not in clean
    ):
        return ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="אישור הגעה חד-משמעי בזמן",
            confidence=0.98,
        )

    return ExtractedConstraints(
        willingness="PENDING",
        arrival_time=None,
        notes="ממתין לאישור סופי",
        confidence=0.92,
    )


def _is_question_or_inquiry(reply_text: str) -> bool:
    """Return True if the message is a question or operational inquiry about the kindergarten."""
    question_markers = (
        "?",
        "איפה",
        "חניה",
        "חנייה",
        "כתובת",
        "שכר",
        "תעריף",
        "מי הגננת",
        "גננת",
        "צוות",
        "איזה גן",
        "כמה משלמים",
        "כמה",
        "האם",
        "אלרגי",
        "בוטנים",
        "הערות",
        "פרטים",
        "שעות",
        "מיקרוגל",
        "נסיעות",
        "מתי",
    )
    return any(marker in reply_text for marker in question_markers)


def _handle_question_deterministically(
    candidate_name: str,
    first_name: str,
    garden_name: str,
    shift_date: str,
    clean_reply: str,
) -> Tuple[str, str, str]:
    """Answer known garden questions via get_garden_info or escalate unknown questions."""
    lower_q = clean_reply.lower()
    known_topics = (
        "חניה",
        "חנייה",
        "כתובת",
        "איפה",
        "שכר",
        "תעריף",
        "גננת",
        "צוות",
        "אלרגי",
        "בוטנים",
        "הערות",
        "פרטים",
        "שעות",
    )
    if any(k in lower_q for k in known_topics):
        garden_details = get_garden_info(garden_name)
        reply = (
            f"בשמחה {first_name}! הנה הפרטים הרלוונטיים:\n{garden_details}\n\n"
            f"האם תרצי לאשר הגעה למשמרת?"
        )
        return reply, "QUESTION_ANSWERED", "QUESTION_ANSWERED"

    esc_summary = escalate_question_to_coordinator(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        question=clean_reply,
    )
    esc_reply = (
        f"העברתי את השאלה שלך לרכזת השיבוץ לבדיקה מהירה ({esc_summary.splitlines()[0]}). "
        f"נחזור אלייך בהקדם!"
    )
    return esc_reply, "ESCALATED", "ESCALATED"


def _close_competing_threads(
    store: data_store.LiveDataStore,
    absence_code: str,
    winning_thread_id: str,
    garden_name: str,
    shift_date: str,
) -> List[Dict[str, Any]]:
    """Notify all other contacted candidates for the same absence that the shift was filled."""
    closed: List[Dict[str, Any]] = []
    open_statuses = (
        "SENT",
        "PENDING",
        "QUESTION_ANSWERED",
        "PARTIAL_OFFER",
        "ESCALATED",
    )
    for thread in store.list_outreach_threads(absence_code=absence_code):
        if thread["thread_id"] == winning_thread_id:
            continue
        if thread["status"] in open_statuses:
            first_name = thread["candidate_name"].split()[0]
            cancel_msg = (
                f"היי {first_name}, תודה רבה על הזמינות! 🙏 "
                f"המשמרת ב{garden_name} בתאריך {shift_date} כבר אוישה על ידי מחליפה אחרת שאישרה ראשונה. "
                f"נשמח לפנות אלייך בקריאה הבאה!"
            )
            updated = store.append_outreach_message(
                thread_id=thread["thread_id"],
                sender="bot",
                text=cancel_msg,
                new_status="CLOSED_FILLED",
            )
            if updated:
                closed.append(updated)
    return closed


def _escalate_partial_offer(
    store: data_store.LiveDataStore,
    thread_id: str,
    candidate_name: str,
    first_name: str,
    garden_name: str,
    shift_date: str,
    shift_hours: str,
    arrival_time: Optional[str],
    delay_minutes: int,
    departure_time: Optional[str],
    early_leave_minutes: int,
    raw_reply: str,
    constraints: ExtractedConstraints,
) -> Dict[str, Any]:
    """Escalate a confirmed partial-availability offer to the coordinator without closing other threads."""
    parts: List[str] = []
    if arrival_time and delay_minutes > 0:
        parts.append(f"הגעה בשעה {arrival_time} (איחור של {delay_minutes} דקות)")
    elif arrival_time:
        parts.append(f"הגעה בשעה {arrival_time}")
    if departure_time and early_leave_minutes > 0:
        parts.append(f"יציאה בשעה {departure_time} (מוקדם ב-{early_leave_minutes} דקות)")
    elif departure_time:
        parts.append(f"יציאה בשעה {departure_time}")
    if not parts:
        parts.append(f"זמינות חלקית ({raw_reply})")
    desc = " ו".join(parts)

    escalate_question_to_coordinator(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        question=f"הצעת הגעה חלקית למשמרת ({shift_hours}): {desc}",
    )

    partial_constraints = ExtractedConstraints(
        willingness="PARTIAL_OFFER",
        arrival_time=arrival_time or constraints.arrival_time,
        notes=desc,
        confidence=max(constraints.confidence or 0.92, 0.92),
    )
    ext_payload = _constraints_payload(partial_constraints, delay_minutes=delay_minutes)

    wait_reply = (
        f"תודה על העדכון {first_name}! 🙏\n"
        f"העברתי את ההצעה שלך ({desc}) לאישור רכזת השיבוץ.\n"
        f"בינתיים הפנייה נשארת פתוחה לבדיקת זמינות מלאה לשעות {shift_hours}, "
        f"ונעדכן אותך ברגע שתתקבל החלטה."
    )
    updated_thread = store.append_outreach_message(
        thread_id=thread_id,
        sender="bot",
        text=wait_reply,
        new_status="PARTIAL_OFFER",
        extracted_constraints=ext_payload,
    )
    return {
        "action": "PARTIAL_OFFER",
        "thread": updated_thread,
        "bot_reply": wait_reply,
    }


def _complete_assignment(
    store: data_store.LiveDataStore,
    thread: Dict[str, Any],
    arrival_time: Optional[str],
    ext_payload: Dict[str, Any],
    coordinator_approved: bool = False,
) -> Dict[str, Any]:
    """Assign candidate atomically, notify her on WhatsApp, and close competing threads."""
    thread_id = thread["thread_id"]
    candidate_name = thread["candidate_name"]
    first_name = candidate_name.split()[0]
    garden_name = thread["garden_name"]
    shift_date = thread["shift_date"]
    absence_code = thread["absence_code"]

    assign_result = assign_substitute_to_shift(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        arrival_time=arrival_time,
    )

    # Coordinator override: if rejected only due to the 30-min auto-policy inside tools.py,
    # complete the atomic assignment while preserving the approved arrival time in the message.
    if (
        coordinator_approved
        and "לא ניתן לשבץ" in assign_result
        and "כבר" not in assign_result
        and "משובצת" not in assign_result
    ):
        assign_result = assign_substitute_to_shift(
            candidate_name=candidate_name,
            garden_name=garden_name,
            shift_date=shift_date,
            arrival_time=None,
        )

    if "לא ניתן לשבץ" in assign_result:
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=assign_result,
            new_status="CLOSED_FILLED",
            extracted_constraints=ext_payload,
        )
        return {
            "action": "ALREADY_FILLED",
            "thread": updated_thread,
            "bot_reply": assign_result,
        }

    garden_record = store.get_garden(garden_name) or {}
    arr_note = f" (שעת הגעה מאושרת: {arrival_time})" if arrival_time else ""
    prefix = (
        f"חדשות טובות {first_name}! רכזת השיבוץ אישרה את ההגעה שלך 🎉\n"
        if coordinator_approved
        else f"איזה יופי {first_name}, "
    )
    confirm_reply = (
        f"{prefix}שובצת בהצלחה למשמרת ב{garden_name} "
        f"בתאריך {shift_date} ({thread.get('shift_hours', '')}){arr_note}!\n"
        f"כתובת הגן: {garden_record.get('address', '')}\n"
        f"חניה: {garden_record.get('parking_info', '')}\n"
        f"עדכנו גם את רכזת השיבוץ. בהצלחה!"
    )
    updated_thread = store.append_outreach_message(
        thread_id=thread_id,
        sender="bot",
        text=confirm_reply,
        new_status="CONFIRMED_ASSIGNED",
        extracted_constraints=ext_payload,
    )
    closed_others = _close_competing_threads(
        store=store,
        absence_code=absence_code,
        winning_thread_id=thread_id,
        garden_name=garden_name,
        shift_date=shift_date,
    )
    return {
        "action": "ASSIGNED",
        "thread": updated_thread,
        "closed_threads": closed_others,
        "bot_reply": confirm_reply,
    }


def approve_partial_offer_by_coordinator(thread_id: str) -> Dict[str, Any]:
    """Allow the coordinator to manually approve a PARTIAL_OFFER or ESCALATED candidate."""
    store = data_store.get_default_store()
    thread = store.get_outreach_thread(thread_id)
    if thread is None:
        raise ValueError(f"שרשור שיחה '{thread_id}' לא נמצא במערכת.")

    current_shift = store.get_shift(thread["garden_name"], thread["shift_date"])
    if thread["status"] in ("CLOSED_FILLED", "CONFIRMED_ASSIGNED") or (
        current_shift is not None and current_shift.get("status") == "ASSIGNED"
    ):
        return {
            "action": "ALREADY_FILLED",
            "thread": thread,
            "bot_reply": "המשמרת כבר אוישה.",
        }

    arrival_time = thread.get("arrival_time")
    shift_start, _ = _parse_shift_hours(thread.get("shift_hours", ""))
    delay_minutes = 0
    if arrival_time and shift_start:
        a_m = _hhmm_to_minutes(arrival_time)
        s_m = _hhmm_to_minutes(shift_start)
        if a_m is not None and s_m is not None:
            delay_minutes = max(0, a_m - s_m)

    approved_constraints = ExtractedConstraints(
        willingness="CONFIRMED",
        arrival_time=arrival_time,
        notes="אושר ידנית על ידי רכזת השיבוץ",
        confidence=1.0,
    )
    ext_payload = _constraints_payload(approved_constraints, delay_minutes=delay_minutes)
    return _complete_assignment(
        store=store,
        thread=thread,
        arrival_time=arrival_time,
        ext_payload=ext_payload,
        coordinator_approved=True,
    )


def reject_partial_offer_by_coordinator(thread_id: str) -> Dict[str, Any]:
    """Allow the coordinator to decline a partial offer while keeping other candidates open."""
    store = data_store.get_default_store()
    thread = store.get_outreach_thread(thread_id)
    if thread is None:
        raise ValueError(f"שרשור שיחה '{thread_id}' לא נמצא במערכת.")

    first_name = thread["candidate_name"].split()[0]
    shift_hours = thread.get("shift_hours", "")
    reject_msg = (
        f"תודה רבה {first_name} על הרצון לעזור 🙏 "
        f"למשמרת הזו הרכזת חייבת כיסוי מלא לשעות {shift_hours}, "
        f"ולכן נמשיך מול מועמדות אחרות. נשמח לפנות אלייך בקריאה הבאה!"
    )
    updated_thread = store.append_outreach_message(
        thread_id=thread_id,
        sender="bot",
        text=reject_msg,
        new_status="DECLINED",
    )
    return {
        "action": "DECLINED",
        "thread": updated_thread,
        "bot_reply": reject_msg,
    }


def process_candidate_whatsapp_reply(
    thread_id: str,
    reply_text: str,
    use_llm: Optional[bool] = None,
) -> Dict[str, Any]:
    """Process an incoming WhatsApp reply from one of the contacted substitutes."""
    store = data_store.get_default_store()
    thread = store.get_outreach_thread(thread_id)
    if thread is None:
        raise ValueError(f"שרשור שיחה '{thread_id}' לא נמצא במערכת.")

    clean_reply = (reply_text or "").strip()
    if not clean_reply:
        raise ValueError("יש להזין תוכן הודעה מהסייעת.")

    llm_enabled = _should_use_llm(use_llm)
    candidate_name = thread["candidate_name"]
    first_name = candidate_name.split()[0]
    garden_name = thread["garden_name"]
    shift_date = thread["shift_date"]
    shift_hours = thread.get("shift_hours", "")
    shift_start, shift_end = _parse_shift_hours(shift_hours)

    # Detect multi-turn negotiation stage BEFORE appending the new candidate message
    stage = _detect_negotiation_stage(thread)
    prev_arrival_time = thread.get("arrival_time")

    ctx = _build_dialogue_context(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        shift_hours=shift_hours,
        candidate_phone=thread.get("candidate_phone", ""),
        messages=thread.get("messages", []),
    )

    # Record the candidate's incoming message
    store.append_outreach_message(thread_id=thread_id, sender="candidate", text=clean_reply)

    # Guard against race condition if the shift was already filled by another candidate
    current_shift = store.get_shift(garden_name, shift_date)
    if thread["status"] in ("CLOSED_FILLED", "CONFIRMED_ASSIGNED") or (
        current_shift is not None and current_shift.get("status") == "ASSIGNED"
    ):
        already_msg = (
            f"היי {first_name}, המשמרת ב{garden_name} בתאריך {shift_date} כבר נסגרה ואוישה. "
            f"תודה רבה ונעדכן בהזדמנות הבאה!"
        )
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=already_msg,
            new_status="CLOSED_FILLED",
        )
        return {
            "action": "ALREADY_FILLED",
            "thread": updated_thread,
            "bot_reply": already_msg,
        }

    # --- STEP 1: Language Understanding (LLM or Deterministic Fallback) ---
    if llm_enabled:
        try:
            constraints = classify_substitute_reply(
                ctx,
                clean_reply,
                stub_mode=False,
                use_special_classifier=True,
            )
        except DialogueServiceError:
            constraints = _fallback_classify_reply(clean_reply, shift_start, shift_end)
    else:
        constraints = _fallback_classify_reply(clean_reply, shift_start, shift_end)

    # --- STEP 2: Deterministic Policy & Time-Constraint Gate ---
    signals = _extract_time_signals(clean_reply, shift_start, shift_end)
    max_late = int(POLICY_CONFIG.get("max_auto_late_minutes", 0))
    max_early = int(POLICY_CONFIG.get("max_auto_early_leave_minutes", 0))
    ask_first = bool(POLICY_CONFIG.get("ask_before_escalating_partial", True))

    # Merge arrival time extracted by LLM and deterministic extractor (prefer explicit text signal)
    effective_arrival = signals["arrival_time"] or constraints.arrival_time
    effective_delay = signals["delay_minutes"]
    if effective_arrival and shift_start and effective_delay == 0:
        a_m = _hhmm_to_minutes(effective_arrival)
        s_m = _hhmm_to_minutes(shift_start)
        if a_m is not None and s_m is not None:
            effective_delay = max(0, a_m - s_m)

    effective_departure = signals["departure_time"]
    effective_early = signals["early_leave_minutes"]

    is_late_beyond_policy = (effective_delay > max_late) or signals["unspecified_late"]
    is_early_beyond_policy = (effective_early > max_early) or signals["unspecified_early_leave"]
    is_partial = is_late_beyond_policy or is_early_beyond_policy

    # --- MULTI-TURN HANDLER: Follow-up after we asked if she can cover the full shift ---
    if stage == "AWAITING_FULL_SHIFT_CONFIRM":
        if _is_full_shift_decline(clean_reply):
            decline_reply = f"תודה שעדכנת אותנו {first_name}! 🙏 נמשיך מול המועמדות הבאות, יום טוב."
            updated_thread = store.append_outreach_message(
                thread_id=thread_id,
                sender="bot",
                text=decline_reply,
                new_status="DECLINED",
                extracted_constraints=_constraints_payload(
                    ExtractedConstraints("DECLINED", None, "ויתרה לאחר בירור זמנים", 0.98)
                ),
            )
            return {
                "action": "DECLINED",
                "thread": updated_thread,
                "bot_reply": decline_reply,
            }

        # She agreed to arrive on time / cover the full shift!
        if not is_partial and not signals["has_caveat"] and _is_on_time_agreement(clean_reply):
            constraints = ExtractedConstraints(
                willingness="CONFIRMED",
                arrival_time=None,
                notes="אישרה הגעה בזמן לאחר בירור",
                confidence=0.98,
            )
            effective_arrival = None
            effective_delay = 0
        else:
            # She insisted she can only come late / leave early -> Escalate as PARTIAL_OFFER
            final_arrival = effective_arrival or prev_arrival_time
            final_delay = effective_delay
            if final_arrival and shift_start and final_delay == 0:
                a_m = _hhmm_to_minutes(final_arrival)
                s_m = _hhmm_to_minutes(shift_start)
                if a_m is not None and s_m is not None:
                    final_delay = max(0, a_m - s_m)
            return _escalate_partial_offer(
                store=store,
                thread_id=thread_id,
                candidate_name=candidate_name,
                first_name=first_name,
                garden_name=garden_name,
                shift_date=shift_date,
                shift_hours=shift_hours,
                arrival_time=final_arrival,
                delay_minutes=final_delay,
                departure_time=effective_departure,
                early_leave_minutes=effective_early,
                raw_reply=clean_reply,
                constraints=constraints,
            )

    # --- MULTI-TURN HANDLER: Follow-up after we asked what time she can arrive ---
    if stage == "AWAITING_TIME_CLARIFICATION":
        if _is_full_shift_decline(clean_reply):
            decline_reply = f"תודה שעדכנת אותנו {first_name}! 🙏 נמשיך מול המועמדות הבאות, יום טוב."
            updated_thread = store.append_outreach_message(
                thread_id=thread_id,
                sender="bot",
                text=decline_reply,
                new_status="DECLINED",
                extracted_constraints=_constraints_payload(
                    ExtractedConstraints("DECLINED", None, "סירוב לאחר בירור שעה", 0.97)
                ),
            )
            return {
                "action": "DECLINED",
                "thread": updated_thread,
                "bot_reply": decline_reply,
            }
        if not is_partial and not signals["has_caveat"] and _is_on_time_agreement(clean_reply):
            constraints = ExtractedConstraints(
                willingness="CONFIRMED",
                arrival_time=None,
                notes="אישרה הגעה בזמן",
                confidence=0.98,
            )
            effective_arrival = None
            effective_delay = 0
        elif effective_arrival and is_late_beyond_policy:
            return _escalate_partial_offer(
                store=store,
                thread_id=thread_id,
                candidate_name=candidate_name,
                first_name=first_name,
                garden_name=garden_name,
                shift_date=shift_date,
                shift_hours=shift_hours,
                arrival_time=effective_arrival,
                delay_minutes=effective_delay,
                departure_time=effective_departure,
                early_leave_minutes=effective_early,
                raw_reply=clean_reply,
                constraints=constraints,
            )

    # --- PARTIAL AVAILABILITY POLICY GATE (Late arrival / Early leave) ---
    if is_partial:
        # Case A: Mentioned lateness or early leave WITHOUT specifying an exact hour
        if signals["unspecified_late"] and not effective_arrival:
            start_lbl = shift_start or "תחילת המשמרת"
            ask_time_reply = (
                f"תודה {first_name}! המשמרת ב{garden_name} מתחילה ב-{start_lbl}. "
                f"{_CLARIFY_TIME_MARKER}? אם תצליחי בכל זאת להגיע בזמן נוכל לשבץ אותך מיד, "
                f"ובינתיים הפנייה נשארת פתוחה לסייעות נוספות."
            )
            partial_c = ExtractedConstraints(
                willingness="PENDING",
                arrival_time=None,
                notes="ציינה איחור ללא שעה — ממתין להבהרה",
                confidence=0.95,
            )
            updated_thread = store.append_outreach_message(
                thread_id=thread_id,
                sender="bot",
                text=ask_time_reply,
                new_status="PENDING",
                extracted_constraints=_constraints_payload(partial_c),
            )
            return {
                "action": "CLARIFY_ARRIVAL_TIME",
                "thread": updated_thread,
                "bot_reply": ask_time_reply,
            }

        # Case B: Specific late time or early departure beyond threshold
        if ask_first and stage == "NORMAL":
            if is_late_beyond_policy and effective_arrival:
                start_lbl = shift_start or "תחילת המשמרת"
                delay_text = f"איחור של {effective_delay} דקות" if effective_delay > 0 else "איחור"
                neg_reply = (
                    f"תודה {first_name}! המשמרת ב{garden_name} היא בשעות {shift_hours}, "
                    f"כך שהגעה ב-{effective_arrival} כוללת {delay_text}.\n"
                    f"{_NEGOTIATE_ON_TIME_MARKER} ב-{start_lbl}? "
                    f"אם לא, כתבי לי ואעביר את ההצעה שלך לאישור הרכזת (ובינתיים נמשיך לבדוק זמינות מלאה)."
                )
            else:
                end_lbl = shift_end or "סיום המשמרת"
                dep_part = f"יציאה ב-{effective_departure}" if effective_departure else "יציאה מוקדמת"
                neg_reply = (
                    f"תודה {first_name}! המשמרת ב{garden_name} היא בשעות {shift_hours}, "
                    f"ואנחנו מחפשים קודם כל כיסוי מלא עד {end_lbl} (ללא {dep_part}).\n"
                    f"{_NEGOTIATE_FULL_END_MARKER} {end_lbl}? "
                    f"אם לא, עדכני אותי ואעביר את ההצעה שלך לאישור הרכזת."
                )

            neg_c = ExtractedConstraints(
                willingness="CONDITIONAL",
                arrival_time=effective_arrival,
                notes=f"בירור הקדמה/כיסוי מלא (הוצע: {effective_arrival or effective_departure or 'חלקי'})",
                confidence=0.96,
            )
            updated_thread = store.append_outreach_message(
                thread_id=thread_id,
                sender="bot",
                text=neg_reply,
                new_status="PENDING",
                extracted_constraints=_constraints_payload(neg_c, delay_minutes=effective_delay),
            )
            return {
                "action": "NEGOTIATE_FULL_SHIFT",
                "thread": updated_thread,
                "bot_reply": neg_reply,
            }

        # Policy configured to escalate immediately (or repeat partial offer)
        return _escalate_partial_offer(
            store=store,
            thread_id=thread_id,
            candidate_name=candidate_name,
            first_name=first_name,
            garden_name=garden_name,
            shift_date=shift_date,
            shift_hours=shift_hours,
            arrival_time=effective_arrival,
            delay_minutes=effective_delay,
            departure_time=effective_departure,
            early_leave_minutes=effective_early,
            raw_reply=clean_reply,
            constraints=constraints,
        )

    # --- GENERAL SAFETY GATE AGAINST FALSE CONFIRMATIONS ---
    if constraints.willingness == "CONDITIONAL" and not effective_arrival:
        constraints.willingness = "PENDING"
    elif constraints.willingness == "CONDITIONAL" and effective_arrival and effective_delay <= max_late:
        # Mentioned a time that is ON TIME or EARLY (e.g. "כן, אגיע ב-07:30")
        if "?" not in clean_reply and not signals["has_caveat"]:
            constraints.willingness = "CONFIRMED"
            constraints.arrival_time = effective_arrival
        else:
            constraints.willingness = "PENDING"
    elif constraints.willingness == "CONFIRMED":
        if (
            signals["has_caveat"]
            or "?" in clean_reply
            or (
                stage == "NORMAL"
                and not is_unambiguous_confirmation(clean_reply)
                and not (effective_arrival and effective_delay <= max_late)
            )
        ):
            constraints.willingness = "PENDING"

    ext_payload = _constraints_payload(constraints, delay_minutes=effective_delay)

    # Safety gate: low classification confidence escalates to coordinator instead of auto-assigning
    min_conf = float(POLICY_CONFIG.get("min_confidence", 0.85))
    if constraints.confidence is not None and constraints.confidence < min_conf:
        esc_summary = escalate_question_to_coordinator(
            candidate_name=candidate_name,
            garden_name=garden_name,
            shift_date=shift_date,
            question=f"רמת ביטחון נמוכה בסיווג תשובה ({constraints.confidence:.2f}): {clean_reply}",
        )
        esc_reply = (
            f"תודה {first_name}, העברתי את הודעתך לבדיקה מהירה של רכזת השיבוץ "
            f"({esc_summary.splitlines()[0]}) ונחזור אלייך בהקדם!"
        )
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=esc_reply,
            new_status="ESCALATED",
            extracted_constraints=ext_payload,
        )
        return {
            "action": "ESCALATED",
            "thread": updated_thread,
            "bot_reply": esc_reply,
        }

    intent = constraints.willingness
    arrival_time = constraints.arrival_time

    # 1. Candidate declines
    if intent == "DECLINED":
        decline_reply = f"תודה שעדכנת אותנו {first_name}! 🙏 נמשיך מול המועמדות הבאות, יום טוב."
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=decline_reply,
            new_status="DECLINED",
            extracted_constraints=ext_payload,
        )
        return {
            "action": "DECLINED",
            "thread": updated_thread,
            "bot_reply": decline_reply,
        }

    # 2. Positive full-shift confirmation (on-time or within policy threshold)
    if intent in ("CONFIRMED", "CONDITIONAL"):
        eligibility = check_shift_eligibility(
            candidate_name=candidate_name,
            garden_name=garden_name,
            shift_date=shift_date,
            arrival_time=arrival_time,
        )
        delay_minutes = int(eligibility.get("delay_minutes") or effective_delay or 0)
        ext_payload = _constraints_payload(constraints, delay_minutes=delay_minutes)

        if not eligibility["eligible"]:
            if eligibility.get("requires_coordinator_approval"):
                return _escalate_partial_offer(
                    store=store,
                    thread_id=thread_id,
                    candidate_name=candidate_name,
                    first_name=first_name,
                    garden_name=garden_name,
                    shift_date=shift_date,
                    shift_hours=shift_hours,
                    arrival_time=arrival_time,
                    delay_minutes=delay_minutes,
                    departure_time=effective_departure,
                    early_leave_minutes=effective_early,
                    raw_reply=clean_reply,
                    constraints=constraints,
                )

            reject_reply = f"לצערנו לא ניתן לשבץ: {eligibility['reason']}."
            updated_thread = store.append_outreach_message(
                thread_id=thread_id,
                sender="bot",
                text=reject_reply,
                new_status="DECLINED",
                extracted_constraints=ext_payload,
            )
            return {
                "action": "INELIGIBLE",
                "thread": updated_thread,
                "bot_reply": reject_reply,
            }

        return _complete_assignment(
            store=store,
            thread=thread,
            arrival_time=arrival_time,
            ext_payload=ext_payload,
            coordinator_approved=False,
        )

    # 3. Pending: operational question vs hesitation/unclear response
    if _is_question_or_inquiry(clean_reply):
        if llm_enabled:
            esc_before = len(store.list_escalations())
            try:
                ai_reply = generate_tool_aware_reply(ctx, clean_reply, stub_mode=False)
                if ai_reply and ai_reply.strip():
                    was_escalated = len(store.list_escalations()) > esc_before
                    status = "ESCALATED" if was_escalated else "QUESTION_ANSWERED"
                    updated_thread = store.append_outreach_message(
                        thread_id=thread_id,
                        sender="bot",
                        text=ai_reply,
                        new_status=status,
                        extracted_constraints=ext_payload,
                    )
                    return {
                        "action": status,
                        "thread": updated_thread,
                        "bot_reply": ai_reply,
                    }
            except Exception:
                pass

        q_reply, new_status, action = _handle_question_deterministically(
            candidate_name=candidate_name,
            first_name=first_name,
            garden_name=garden_name,
            shift_date=shift_date,
            clean_reply=clean_reply,
        )
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=q_reply,
            new_status=new_status,
            extracted_constraints=ext_payload,
        )
        return {
            "action": action,
            "thread": updated_thread,
            "bot_reply": q_reply,
        }

    pending_reply = (
        f"הבנתי {first_name} 👍 קחי בחשבון שההצעה נשלחה ל-3 סייעות במקביל והראשונה שתאשר הגעה מלאה בזמן תשובץ. "
        f"אם תוכלי להגיע בזמן ({shift_hours}), כתבי לי 'כן אני מאשרת'."
    )
    if llm_enabled:
        try:
            pending_reply = reply_to_substitute_question(ctx, clean_reply, stub_mode=False)
        except DialogueServiceError:
            pass

    updated_thread = store.append_outreach_message(
        thread_id=thread_id,
        sender="bot",
        text=pending_reply,
        new_status="PENDING",
        extracted_constraints=ext_payload,
    )
    return {
        "action": "PENDING",
        "thread": updated_thread,
        "bot_reply": pending_reply,
    }


__all__ = [
    "POLICY_CONFIG",
    "TOP_K_OUTREACH",
    "approve_partial_offer_by_coordinator",
    "compose_initial_outreach_message",
    "dispatch_absence_pipeline",
    "process_candidate_whatsapp_reply",
    "reject_partial_offer_by_coordinator",
]