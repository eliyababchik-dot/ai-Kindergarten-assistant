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


def dispatch_absence_pipeline(
    garden_name: str,
    shift_date: str,
    start_time: str,
    end_time: str,
    absent_staff_member: str = "",
    notes: str = "",
    requirements: Optional[List[str]] = None,
    top_k: int = TOP_K_OUTREACH,
) -> Dict[str, Any]:
    """Execute the full automated pipeline upon coordinator absence reporting."""
    store = data_store.get_default_store()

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


def _classify_hebrew_reply(reply_text: str) -> Tuple[str, Optional[str]]:
    """Classify a candidate's Hebrew WhatsApp reply into (intent, arrival_time).

    Returns one of:
    - ('DECLINED', None)
    - ('QUESTION', None)
    - ('CONDITIONAL', 'HH:MM')
    - ('CONFIRMED', None)
    - ('PENDING', None)
    """
    text = (reply_text or "").strip()
    lower = text.lower()

    decline_markers = (
        "לא יכולה",
        "לא אוכל",
        "לא פנויה",
        "לא מתאים",
        "לא מסתדר",
        "לצערי לא",
        "מוותרת",
        "תפוסה",
        "חולה",
        "לא מגיעה",
        "לא רלוונטי",
    )
    if any(m in lower for m in decline_markers) or lower in ("לא", "לא.", "לא!"):
        return "DECLINED", None

    # Check if asking a question before confirming
    question_markers = ("?", "איפה", "חניה", "חנייה", "כתובת", "שכר", "תעריף", "מי הגננת", "איזה גן", "כמה משלמים")
    if any(q in text for q in question_markers):
        return "QUESTION", None

    # Check for conditional arrival time (e.g., "אגיע ב-08:15", "יכולה ב 8:20", "איחור עד 08:30")
    time_match = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", text)
    if time_match:
        hh_mm = f"{int(time_match.group(1)):02d}:{time_match.group(2)}"
        return "CONDITIONAL", hh_mm

    # Check for positive confirmation
    confirm_markers = (
        "מאשרת",
        "מגיעה",
        "אגיע",
        "כן",
        "בטח",
        "בשמחה",
        "סגור",
        "מתאים לי",
        "אני פנויה",
        "לוקחת",
        "אין בעיה",
        "מעולה",
    )
    if any(c in lower for c in confirm_markers):
        return "CONFIRMED", None

    return "PENDING", None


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
) -> Dict[str, Any]:
    """Process an incoming WhatsApp reply from one of the contacted substitutes."""
    store = data_store.get_default_store()
    thread = store.get_outreach_thread(thread_id)
    if thread is None:
        raise ValueError(f"שרשור שיחה '{thread_id}' לא נמצא במערכת.")

    clean_reply = (reply_text or "").strip()
    if not clean_reply:
        raise ValueError("יש להזין תוכן הודעה מהסייעת.")

    candidate_name = thread["candidate_name"]
    first_name = candidate_name.split()[0]
    garden_name = thread["garden_name"]
    shift_date = thread["shift_date"]
    absence_code = thread["absence_code"]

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

    intent, arrival_time = _classify_hebrew_reply(clean_reply)

    # 1. Candidate declines
    if intent == "DECLINED":
        decline_reply = f"תודה שעדכנת אותנו {first_name}! 🙏 נמשיך מול המועמדות הבאות, יום טוב."
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=decline_reply,
            new_status="DECLINED",
        )
        return {
            "action": "DECLINED",
            "thread": updated_thread,
            "bot_reply": decline_reply,
        }

    # 2. Candidate asks an operational question before deciding
    if intent == "QUESTION":
        garden_details = get_garden_info(garden_name)
        lower_q = clean_reply.lower()
        if any(k in lower_q for k in ("חניה", "חנייה", "כתובת", "איפה", "שכר", "תעריף", "גננת", "פרטים")):
            q_reply = (
                f"בשמחה {first_name}! הנה הפרטים הרלוונטיים:\n{garden_details}\n\n"
                f"האם תרצי לאשר הגעה למשמרת?"
            )
            updated_thread = store.append_outreach_message(
                thread_id=thread_id,
                sender="bot",
                text=q_reply,
                new_status="QUESTION_ANSWERED",
            )
            return {
                "action": "QUESTION_ANSWERED",
                "thread": updated_thread,
                "bot_reply": q_reply,
            }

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
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=esc_reply,
            new_status="ESCALATED",
        )
        return {
            "action": "ESCALATED",
            "thread": updated_thread,
            "bot_reply": esc_reply,
        }

    # 3. Positive confirmation (either full on-time or conditional arrival time)
    if intent in ("CONFIRMED", "CONDITIONAL"):
        eligibility = check_shift_eligibility(
            candidate_name=candidate_name,
            garden_name=garden_name,
            shift_date=shift_date,
            arrival_time=arrival_time,
        )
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

    # 4. Hesitation / unclear response
    pending_reply = (
        f"הבנתי {first_name} 👍 קחי בחשבון שההצעה נשלחה ל-3 סייעות במקביל והראשונה שתאשר תשובץ. "
        f"אם תוכלי להגיע, כתבי לי 'כן אני מאשרת' (או צייני שעת הגעה)."
    )
    updated_thread = store.append_outreach_message(
        thread_id=thread_id,
        sender="bot",
        text=pending_reply,
        new_status="PENDING",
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