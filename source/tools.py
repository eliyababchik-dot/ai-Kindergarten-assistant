"""Deterministic application-layer tools and OpenAI tool-calling schemas (Module 4).

Provides pure Python read and action functions backed by ``source.data_store``
with full Python 3.8-compatible type hints, OpenAI-compatible strict JSON
schemas (``TOOL_SCHEMAS``), dictionary dispatch (``NAME_TO_FUNC``), and safe
tool execution (``execute_tool_call``).
"""

import datetime
import json
import re
from typing import Any, Callable, Dict, List, Optional

try:
    from source import data_store
    from source.models import AbsenceRequest
except (ImportError, ModuleNotFoundError):  # pragma: no cover
    import data_store  # type: ignore
    from models import AbsenceRequest  # type: ignore


_TIME_PATTERN = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")

MAX_AUTO_APPROVE_DELAY_MINUTES: int = 30


def _format_rate(rate: float) -> str:
    """Format an hourly rate without unnecessary trailing decimal zeros."""
    if float(rate).is_integer():
        return str(int(rate))
    return f"{rate:.2f}".rstrip("0").rstrip(".")


def _normalize_arrival_time(arrival_time: Optional[str]) -> Optional[str]:
    """Validate and normalize an optional HH:MM arrival time string."""
    if arrival_time is None:
        return None
    cleaned = arrival_time.strip()
    if not cleaned:
        return None
    match = _TIME_PATTERN.match(cleaned)
    if not match:
        raise ValueError(
            f"פורמט שעת ההגעה '{cleaned}' אינו תקין. יש להזין שעה בפורמט HH:MM (למשל 08:30)."
        )
    hour = int(match.group(1))
    minute = int(match.group(2))
    return f"{hour:02d}:{minute:02d}"


def report_staff_absence(
    garden_name: str,
    shift_date: str,
    start_time: str,
    end_time: str,
    absent_staff_member: str = "",
    notes: str = "",
    requirements: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Open a sudden-absence call for a kindergarten coordinator (MVP Stage 2).

    Registers the absence request as OPEN awaiting Stage 3 candidate ranking.
    """
    store = data_store.get_default_store()
    record = store.create_absence_request(
        garden_name=garden_name,
        shift_date=shift_date,
        start_time=start_time,
        end_time=end_time,
        absent_staff_member=absent_staff_member,
        notes=notes,
        requirements=requirements,
    )
    domain_obj = AbsenceRequest(
        garden_name=record["garden_name"],
        date=record["date"],
        start_time=record["start_time"],
        end_time=record["end_time"],
        absence_id=record["absence_id"],
        status=record["status"],
        requirements=record["requirements"],
        absent_staff_member=record["absent_staff_member"],
        notes=record["notes"],
        created_at=record["created_at"],
    )
    return {
        "absence": record,
        "model": domain_obj,
    }


def get_garden_info(garden_name: str) -> str:
    """Fetch kindergarten operational details from the live data store."""
    clean_name = (garden_name or "").strip()
    if not clean_name:
        return "נא לציין את שם הגן כדי לקבל פרטים."

    store = data_store.get_default_store()
    garden = store.get_garden(clean_name)
    if garden is None:
        return f"לא נמצא מידע עבור הגן '{clean_name}' במערכת."

    staff_list = ", ".join(garden.get("staff_members", [])) or "לא צוין"
    rate_str = _format_rate(float(garden["hourly_rate"]))
    notes = garden.get("special_notes") or "אין הערות מיוחדות"

    return (
        f"פרטי {garden['garden_name']}:\n"
        f"- כתובת: {garden['address']}\n"
        f"- חניה: {garden['parking_info']}\n"
        f"- צוות קבוע: {staff_list}\n"
        f"- תעריף שעתי: {rate_str} ש\"ח לשעה\n"
        f"- הערות מיוחדות: {notes}"
    )


def get_shift_status(garden_name: str, shift_date: str) -> str:
    """Check whether a kindergarten shift on a given date is open or assigned."""
    clean_garden = (garden_name or "").strip()
    clean_date = (shift_date or "").strip()
    if not clean_garden or not clean_date:
        return "נא לציין שם גן ותאריך משמרת כדי לבדוק סטטוס."

    store = data_store.get_default_store()
    garden = store.get_garden(clean_garden)
    if garden is None:
        return f"לא נמצא גן בשם '{clean_garden}' במערכת."

    canonical_garden = garden["garden_name"]
    shift = store.get_shift(canonical_garden, clean_date)
    if shift is None:
        return f"לא נמצאה משמרת רשומה עבור {canonical_garden} בתאריך {clean_date}."

    hours = shift["shift_hours"]
    if shift["status"] == "OPEN":
        return (
            f"סטטוס משמרת ב{canonical_garden} בתאריך {clean_date} "
            f"(שעות {hours}): פתוחה ופנויה לשיבוץ (OPEN)."
        )

    candidate = shift.get("assigned_candidate") or "מועמדת משובצת"
    arrival = shift.get("arrival_time")
    arrival_note = f", שעת הגעה מתוכננת: {arrival}" if arrival else ""
    return (
        f"סטטוס משמרת ב{canonical_garden} בתאריך {clean_date} "
        f"(שעות {hours}): כבר מאוישת (ASSIGNED) על ידי {candidate}{arrival_note}."
    )


def check_shift_eligibility(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    arrival_time: Optional[str] = None,
) -> Dict[str, Any]:
    """Evaluate deterministic business policies for assigning a candidate to a shift."""
    clean_candidate = (candidate_name or "").strip()
    clean_garden = (garden_name or "").strip()
    clean_date = (shift_date or "").strip()

    if not clean_candidate or not clean_garden or not clean_date:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": "חסרים שם מועמדת, שם גן או תאריך משמרת",
        }

    try:
        normalized_arrival = _normalize_arrival_time(arrival_time)
    except ValueError as exc:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": str(exc),
        }

    store = data_store.get_default_store()
    garden = store.get_garden(clean_garden)
    if garden is None:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": f"הגן '{clean_garden}' לא נמצא במערכת",
        }

    canonical_garden = garden["garden_name"]
    shift = store.get_shift(canonical_garden, clean_date)
    if shift is None:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": f"לא נמצאה משמרת עבור {canonical_garden} בתאריך {clean_date}",
        }

    # 1. Shift Availability
    if shift["status"] != "OPEN":
        holder = shift.get("assigned_candidate") or "מועמדת אחרת"
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": (
                f"המשמרת ב{canonical_garden} בתאריך {clean_date} "
                f"כבר מאוישת על ידי {holder}"
            ),
        }

    # 2. Cross-Garden Conflict Check
    for other_shift in store.list_shifts():
        if (
            other_shift.get("shift_date") == clean_date
            and other_shift.get("status") == "ASSIGNED"
            and (other_shift.get("assigned_candidate") or "").strip() == clean_candidate
            and other_shift.get("garden_name") != canonical_garden
        ):
            return {
                "eligible": False,
                "requires_coordinator_approval": False,
                "delay_minutes": None,
                "reason": (
                    f"{clean_candidate} כבר משובצת בתאריך {clean_date} "
                    f"ב{other_shift['garden_name']} (מניעת כפל שיבוץ בין גנים)"
                ),
            }

    # 3. Arrival Delay Policy
    if normalized_arrival is None:
        return {
            "eligible": True,
            "requires_coordinator_approval": False,
            "delay_minutes": 0,
            "reason": "המועמדת זמינה להגעה בזמן בתחילת המשמרת",
        }

    try:
        date_obj = datetime.date.fromisoformat(clean_date)
        start_str, end_str = [part.strip() for part in shift["shift_hours"].split("-", 1)]
        shift_start = datetime.datetime.combine(
            date_obj, datetime.datetime.strptime(start_str, "%H:%M").time()
        )
        shift_end = datetime.datetime.combine(
            date_obj, datetime.datetime.strptime(end_str, "%H:%M").time()
        )
        arrival_dt = datetime.datetime.combine(
            date_obj, datetime.datetime.strptime(normalized_arrival, "%H:%M").time()
        )
    except ValueError:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": "לא ניתן לפענח את תאריך או שעות המשמרת",
        }

    if arrival_dt < shift_start or arrival_dt >= shift_end:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": "שעת ההגעה המבוקשת אינה בטווח שעות המשמרת",
        }

    delay_minutes = int((arrival_dt - shift_start).total_seconds() // 60)
    if delay_minutes <= MAX_AUTO_APPROVE_DELAY_MINUTES:
        return {
            "eligible": True,
            "requires_coordinator_approval": False,
            "delay_minutes": delay_minutes,
            "reason": "האיחור עומד במדיניות המאושרת אוטומטית",
        }

    return {
        "eligible": False,
        "requires_coordinator_approval": True,
        "delay_minutes": delay_minutes,
        "reason": f"איחור של {delay_minutes} דקות חורג מהמותר ומחייב אישור רכזת",
    }


def assign_substitute_to_shift(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    arrival_time: Optional[str] = None,
) -> str:
    """Assign a substitute candidate to an open shift and close any matching absence request."""
    clean_candidate = (candidate_name or "").strip()
    clean_garden = (garden_name or "").strip()
    clean_date = (shift_date or "").strip()

    if not clean_candidate or not clean_garden or not clean_date:
        return "לא ניתן לבצע שיבוץ: חסרים שם מועמדת, שם גן או תאריך משמרת."

    try:
        normalized_arrival = _normalize_arrival_time(arrival_time)
    except ValueError as exc:
        return str(exc)

    store = data_store.get_default_store()
    garden = store.get_garden(clean_garden)
    if garden is None:
        return f"לא ניתן לבצע שיבוץ: הגן '{clean_garden}' לא נמצא במערכת."

    canonical_garden = garden["garden_name"]
    existing_shift = store.get_shift(canonical_garden, clean_date)
    if existing_shift is None:
        return (
            f"לא ניתן לבצע שיבוץ: לא נמצאה משמרת עבור {canonical_garden} "
            f"בתאריך {clean_date}."
        )

    if (
        existing_shift["status"] == "ASSIGNED"
        and existing_shift.get("assigned_candidate") == clean_candidate
    ):
        existing_arrival = existing_shift.get("arrival_time")
        arrival_suffix = (
            f" (שעת הגעה רשומה: {existing_arrival})" if existing_arrival else ""
        )
        return (
            f"{clean_candidate} כבר משובצת למשמרת ב{canonical_garden} "
            f"בתאריך {clean_date} ({existing_shift['shift_hours']}){arrival_suffix}."
        )

    eligibility = check_shift_eligibility(
        candidate_name=clean_candidate,
        garden_name=canonical_garden,
        shift_date=clean_date,
        arrival_time=normalized_arrival,
    )
    if not eligibility["eligible"]:
        return f"לא ניתן לשבץ את {clean_candidate}: {eligibility['reason']}."

    assigned, updated_shift = store.assign_shift(
        garden_name=canonical_garden,
        shift_date=clean_date,
        candidate_name=clean_candidate,
        arrival_time=normalized_arrival,
    )

    hours = updated_shift["shift_hours"]
    if not assigned:
        current_holder = updated_shift.get("assigned_candidate") or "מועמדת אחרת"
        return (
            f"לא ניתן לשבץ את {clean_candidate} (מניעת כפל שיבוץ): "
            f"המשמרת ב{canonical_garden} בתאריך {clean_date} ({hours}) "
            f"כבר מאוישת על ידי {current_holder}."
        )

    if hasattr(store, "update_absence_status"):
        store.update_absence_status(
            garden_name=canonical_garden,
            shift_date=clean_date,
            status="FILLED",
            assigned_candidate=clean_candidate,
            arrival_time=normalized_arrival,
        )

    arrival_summary = (
        f"שעת הגעה מעודכנת: {normalized_arrival}"
        if normalized_arrival
        else "הגעה בתחילת המשמרת"
    )
    return (
        f"השיבוץ אושר ונרשם במערכת:\n"
        f"- מועמדת: {clean_candidate}\n"
        f"- גן: {canonical_garden}\n"
        f"- תאריך: {clean_date}\n"
        f"- שעות משמרת: {hours}\n"
        f"- סטטוס: ASSIGNED\n"
        f"- הגעה: {arrival_summary}"
    )


def escalate_question_to_coordinator(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    question: str,
) -> str:
    """Log an open inquiry for the kindergarten coordinator and return a ticket ID."""
    clean_candidate = (candidate_name or "").strip()
    clean_question = (question or "").strip()
    if not clean_candidate or not clean_question:
        return "לא ניתן לפתוח פנייה לרכזת ללא שם מועמדת ותוכן השאלה."

    clean_garden = (garden_name or "").strip() or "לא צוין"
    clean_date = (shift_date or "").strip() or "לא צוין"

    store = data_store.get_default_store()
    ticket = store.create_escalation(
        candidate_name=clean_candidate,
        garden_name=clean_garden,
        shift_date=clean_date,
        question=clean_question,
    )

    return (
        f"הפנייה הועברה לרכזת לבדיקה. מספר פנייה: {ticket['ticket_id']}\n"
        f"- מועמדת: {ticket['candidate_name']}\n"
        f"- גן: {ticket['garden_name']}\n"
        f"- תאריך: {ticket['shift_date']}\n"
        f"- שאלה: {ticket['question']}"
    )


TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_garden_info",
            "description": (
                "Fetch operational details for a kindergarten from the live data store, "
                "including address, parking instructions, permanent staff, hourly pay rate, "
                "and special notes."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "garden_name": {
                        "type": "string",
                        "description": "Name of the kindergarten (e.g., 'גן שקד').",
                    },
                },
                "required": ["garden_name"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_shift_status",
            "description": (
                "Check whether a shift at a kindergarten on a specific date is OPEN or "
                "already ASSIGNED, returning shift hours and current assignment details."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "garden_name": {
                        "type": "string",
                        "description": "Name of the kindergarten (e.g., 'גן שקד').",
                    },
                    "shift_date": {
                        "type": "string",
                        "description": "Shift date in YYYY-MM-DD format.",
                    },
                },
                "required": ["garden_name", "shift_date"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_shift_eligibility",
            "description": (
                "Evaluate deterministic business policies for assigning a substitute "
                "candidate to a shift, including shift availability, cross-garden "
                "conflict detection on the same date, and arrival delay approval rules."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "candidate_name": {
                        "type": "string",
                        "description": "Full name of the substitute candidate.",
                    },
                    "garden_name": {
                        "type": "string",
                        "description": "Name of the target kindergarten (e.g., 'גן שקד').",
                    },
                    "shift_date": {
                        "type": "string",
                        "description": "Shift date in YYYY-MM-DD format.",
                    },
                    "arrival_time": {
                        "type": ["string", "null"],
                        "description": (
                            "Optional expected arrival time in HH:MM format, or null if "
                            "arriving on time at shift start."
                        ),
                    },
                },
                "required": [
                    "candidate_name",
                    "garden_name",
                    "shift_date",
                    "arrival_time",
                ],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "assign_substitute_to_shift",
            "description": (
                "Assign a substitute candidate to an open shift in the live data store "
                "and prevent double-booking. ONLY call this tool after the candidate has "
                "given an explicit, unambiguous confirmation."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "candidate_name": {
                        "type": "string",
                        "description": "Full name of the substitute candidate.",
                    },
                    "garden_name": {
                        "type": "string",
                        "description": "Name of the kindergarten for the shift.",
                    },
                    "shift_date": {
                        "type": "string",
                        "description": "Shift date in YYYY-MM-DD format.",
                    },
                    "arrival_time": {
                        "type": ["string", "null"],
                        "description": (
                            "Optional expected arrival time in HH:MM format, or null if "
                            "arriving on time at shift start."
                        ),
                    },
                },
                "required": [
                    "candidate_name",
                    "garden_name",
                    "shift_date",
                    "arrival_time",
                ],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_question_to_coordinator",
            "description": (
                "Log an open inquiry for the human coordinator and return a unique ticket ID. "
                "Use ONLY when the candidate asks a question that cannot be answered from "
                "the live data store."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "candidate_name": {
                        "type": "string",
                        "description": "Full name of the substitute raising the question.",
                    },
                    "garden_name": {
                        "type": "string",
                        "description": "Name of the relevant kindergarten.",
                    },
                    "shift_date": {
                        "type": "string",
                        "description": "Relevant shift date in YYYY-MM-DD format.",
                    },
                    "question": {
                        "type": "string",
                        "description": "The unanswered question or request to forward to the coordinator.",
                    },
                },
                "required": [
                    "candidate_name",
                    "garden_name",
                    "shift_date",
                    "question",
                ],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
]


NAME_TO_FUNC: Dict[str, Callable[..., Any]] = {
    "get_garden_info": get_garden_info,
    "get_shift_status": get_shift_status,
    "check_shift_eligibility": check_shift_eligibility,
    "assign_substitute_to_shift": assign_substitute_to_shift,
    "escalate_question_to_coordinator": escalate_question_to_coordinator,
}


def execute_tool_call(tool_name: str, raw_arguments: str) -> str:
    """Parse JSON arguments, dispatch a tool by name, and serialize the output."""
    try:
        if tool_name not in NAME_TO_FUNC:
            raise KeyError(f"Unknown tool '{tool_name}'.")

        parsed_args = json.loads(raw_arguments)
        if not isinstance(parsed_args, dict):
            raise TypeError(
                f"Tool arguments for '{tool_name}' must decode to a JSON object."
            )

        func = NAME_TO_FUNC[tool_name]
        result = func(**parsed_args)
    except (ValueError, KeyError, TypeError) as exc:
        return f"Error: {exc}"

    if isinstance(result, (dict, list)):
        return json.dumps(result, ensure_ascii=False)
    return str(result)


INTENT_CLASSIFICATION_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "intent_confirm_shift",
            "description": (
                "Candidate explicitly and unambiguously confirms full on-time attendance "
                "for the shift with no conditions, questions, or hesitation."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "notes": {
                        "type": "string",
                        "description": "Concise Hebrew summary of the confirmation.",
                    },
                },
                "required": ["notes"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "intent_conditional_arrival",
            "description": (
                "Candidate agrees to attend the shift with a time constraint or slight "
                "delay (for example, arriving late at 08:30 or leaving early)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "arrival_time": {
                        "type": "string",
                        "description": "Expected arrival time in HH:MM 24-hour format.",
                    },
                    "notes": {
                        "type": "string",
                        "description": "Concise Hebrew summary of the time constraint.",
                    },
                },
                "required": ["arrival_time", "notes"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "intent_decline_shift",
            "description": (
                "Candidate explicitly declines or states they are unavailable to take the shift."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {
                        "type": "string",
                        "description": "Concise Hebrew summary of the candidate's reason for declining.",
                    },
                },
                "required": ["reason"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "intent_ask_question",
            "description": (
                "Candidate asks a question about the kindergarten or shift (e.g., parking, "
                "address, permanent staff, pay rate, hours) before deciding."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "question_text": {
                        "type": "string",
                        "description": "The question asked by the candidate.",
                    },
                },
                "required": ["question_text"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "intent_pending_or_polite",
            "description": (
                "Candidate hesitates, needs time to check, or sends a polite acknowledgment "
                "(such as 'תודה', 'סבבה', 'אוקיי') without committing to the shift yet."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "notes": {
                        "type": "string",
                        "description": "Concise Hebrew summary of why confirmation is still pending.",
                    },
                },
                "required": ["notes"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
]


__all__ = [
    "MAX_AUTO_APPROVE_DELAY_MINUTES",
    "report_staff_absence",
    "get_garden_info",
    "get_shift_status",
    "check_shift_eligibility",
    "assign_substitute_to_shift",
    "escalate_question_to_coordinator",
    "TOOL_SCHEMAS",
    "INTENT_CLASSIFICATION_TOOLS",
    "NAME_TO_FUNC",
    "execute_tool_call",
]