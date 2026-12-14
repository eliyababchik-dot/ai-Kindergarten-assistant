"""End-to-End Orchestrator connecting Absence Report -> Auto Stage 3 Ranking -> Top-3 WhatsApp Outreach -> First-to-Confirm Auto-Assignment.

Pipeline flow:
1. Coordinator reports an absence -> ``dispatch_absence_pipeline`` immediately:
   a. Opens the absence request in LiveDataStore.
   b. Automatically runs Stage 3 SQL filtering + heuristic scoring & ranking.
   c. Selects the Top 3 ranked candidates and dispatches personalized WhatsApp
      confirmation messages to all 3 simultaneously.
2. When any candidate replies via ``process_candidate_whatsapp_reply``:
   a. Evaluates the reply (via OpenAI tool-calling when configured, or deterministic
      Hebrew NLU fallback).
   b. The FIRST candidate to give a valid positive confirmation (on-time or
      conditional arrival <= 30 min delay) is immediately assigned via
      ``assign_substitute_to_shift`` (with atomic double-booking lock).
   c. The other 2 contacted candidates automatically receive a polite message that
      the shift has already been filled, closing their threads.
   d. The absence status becomes FILLED and a coordinator alert banner is emitted.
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


def _fallback_classify_reply(reply_text: str) -> ExtractedConstraints:
    """Deterministic Hebrew NLU fallback supporting negations, hesitations, and spoken times."""
    clean = (reply_text or "").strip()
    norm = re.sub(r"[\.!,\?\s]+$", "", clean)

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
    if norm in exact_declines or any(m in clean for m in decline_markers) or negation_before_time:
        return ExtractedConstraints(
            willingness="DECLINED",
            arrival_time=None,
            notes="סירוב מפורש של הסייעת",
            confidence=0.97,
        )

    hesitation_markers = (
        "?",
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
    if not any(h in clean for h in hesitation_markers):
        time_match = re.search(r"(?:^|[^\d:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", clean)
        if time_match:
            hh_mm = f"{int(time_match.group(1)):02d}:{time_match.group(2)}"
            return ExtractedConstraints(
                willingness="CONDITIONAL",
                arrival_time=hh_mm,
                notes=f"התניית הגעה בשעה {hh_mm}",
                confidence=0.95,
            )

        spoken_times = (
            ("בשמונה וחצי", "08:30"),
            ("ברבע לתשע", "08:45"),
            ("בתשע וחצי", "09:30"),
            ("בשמונה", "08:00"),
            ("בתשע", "09:00"),
            ("בעשר", "10:00"),
            ("באחת עשרה", "11:00"),
            ("בשתיים עשרה", "12:00"),
            ("באחת", "13:00"),
            ("בשתיים", "14:00"),
            ("בשלוש", "15:00"),
            ("בארבע", "16:00"),
        )
        for phrase, mapped_hhmm in spoken_times:
            if phrase in clean:
                return ExtractedConstraints(
                    willingness="CONDITIONAL",
                    arrival_time=mapped_hhmm,
                    notes=f"התניית הגעה בשעה {mapped_hhmm}",
                    confidence=0.92,
                )

    if is_unambiguous_confirmation(clean):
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
    for thread in store.list_outreach_threads(absence_code=absence_code):
        if thread["thread_id"] == winning_thread_id:
            continue
        if thread["status"] in ("SENT", "PENDING", "QUESTION_ANSWERED"):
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
    absence_code = thread["absence_code"]

    ctx = _build_dialogue_context(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        shift_hours=thread.get("shift_hours", ""),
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

    if llm_enabled:
        try:
            constraints = classify_substitute_reply(
                ctx,
                clean_reply,
                stub_mode=False,
                use_special_classifier=True,
            )
        except DialogueServiceError:
            constraints = _fallback_classify_reply(clean_reply)
    else:
        constraints = _fallback_classify_reply(clean_reply)
        
    from source.special_classifier import is_unambiguous_confirmation

    if constraints.willingness == "CONDITIONAL" and not constraints.arrival_time:
        constraints.willingness = "PENDING"
    elif constraints.willingness == "CONFIRMED" and not is_unambiguous_confirmation(clean_reply):
        constraints.willingness = "PENDING"
    elif constraints.willingness == "CONDITIONAL" and "?" in clean_reply:
        elig_preview = check_shift_eligibility(
            candidate_name=candidate_name,
            garden_name=garden_name,
            shift_date=shift_date,
            arrival_time=constraints.arrival_time,
        )
        if not elig_preview.get("requires_coordinator_approval"):
            constraints.willingness = "PENDING"
    ext_payload = _constraints_payload(constraints)

    # Safety gate: low classification confidence escalates to coordinator instead of auto-assigning
    if constraints.confidence is not None and constraints.confidence < 0.85:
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

    # 2. Positive confirmation (either full on-time or conditional arrival time)
    if intent in ("CONFIRMED", "CONDITIONAL"):
        eligibility = check_shift_eligibility(
            candidate_name=candidate_name,
            garden_name=garden_name,
            shift_date=shift_date,
            arrival_time=arrival_time,
        )
        delay_minutes = int(eligibility.get("delay_minutes") or 0)
        ext_payload = _constraints_payload(constraints, delay_minutes=delay_minutes)

        if not eligibility["eligible"]:
            if eligibility.get("requires_coordinator_approval"):
                escalate_question_to_coordinator(
                    candidate_name=candidate_name,
                    garden_name=garden_name,
                    shift_date=shift_date,
                    question=f"בקשה להגיע באיחור בשעה {arrival_time} ({eligibility['reason']})",
                )
                wait_reply = (
                    f"תודה {first_name}! מאחר ושעת ההגעה ({arrival_time}) כוללת איחור מעל 30 דקות, "
                    f"העברתי את הבקשה לאישור רכזת השיבוץ."
                )
                updated_thread = store.append_outreach_message(
                    thread_id=thread_id,
                    sender="bot",
                    text=wait_reply,
                    new_status="ESCALATED",
                    extracted_constraints=ext_payload,
                )
                return {
                    "action": "REQUIRES_COORDINATOR_APPROVAL",
                    "thread": updated_thread,
                    "bot_reply": wait_reply,
                }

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

        # Assign the first confirming substitute & emit coordinator notification!
        assign_result = assign_substitute_to_shift(
            candidate_name=candidate_name,
            garden_name=garden_name,
            shift_date=shift_date,
            arrival_time=arrival_time,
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
        arr_note = f" (שעת הגעה מעודכנת: {arrival_time})" if arrival_time else ""
        confirm_reply = (
            f"איזה יופי {first_name}, שובצת בהצלחה למשמרת ב{garden_name} "
            f"בתאריך {shift_date} ({thread['shift_hours']}){arr_note}! 🎉\n"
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
        f"הבנתי {first_name} 👍 קחי בחשבון שההצעה נשלחה ל-3 סייעות במקביל והראשונה שתאשר תשובץ. "
        f"אם תוכלי להגיע, כתבי לי 'כן אני מאשרת' (או צייני שעת הגעה)."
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
    "TOP_K_OUTREACH",
    "compose_initial_outreach_message",
    "dispatch_absence_pipeline",
    "process_candidate_whatsapp_reply",
]