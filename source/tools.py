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
    from source.database import DatabaseGateway
    from source.models import AbsenceRequest, CandidateConstraint, CandidateMatch
    from source.ranking_engine import HeuristicRankingEngine
except (ImportError, ModuleNotFoundError):  # pragma: no cover
    import data_store  # type: ignore
    from database import DatabaseGateway  # type: ignore
    from models import AbsenceRequest, CandidateConstraint, CandidateMatch  # type: ignore
    from ranking_engine import HeuristicRankingEngine  # type: ignore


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
    store.reload_if_changed()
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


def _sync_store_availability_to_db(store: Any) -> None:
    """Ensure store.db reflects current working days and hours in LiveDataStore."""
    if not hasattr(store, "db"):
        return
    for sub in store.list_substitutes():
        sub_id = sub.get("substitute_id")
        if sub_id is None:
            continue
        store.db.update_substitute_schedule(
            substitute_id=int(sub_id),
            available_days=list(sub.get("available_days", [])),
            available_start=sub.get("available_start") or "07:30",
            available_end=sub.get("available_end") or "15:00",
        )


def _explain_exclusion_reason(
    sub: Dict[str, Any],
    canonical_garden: str,
    clean_date: str,
    day_of_week: str,
    norm_start: str,
    norm_end: str,
    assigned_on_date: Dict[str, str],
    subs_with_distance: set,
) -> str:
    """Return a clear Hebrew reason explaining why a substitute was filtered out."""
    sub_id = int(sub["substitute_id"])
    full_name = (
        sub.get("full_name")
        or f"{sub.get('first_name', '')} {sub.get('last_name', '')}".strip()
    )
    if full_name in assigned_on_date:
        return f"כבר משובצת ביום זה ב{assigned_on_date[full_name]}"

    avail_days = sub.get("available_days") or []
    if day_of_week not in avail_days:
        return f"אינה עובדת ביום {day_of_week}"

    avail_start = (sub.get("available_start") or "07:30").strip()
    avail_end = (sub.get("available_end") or "15:00").strip()
    if avail_start > norm_start or avail_end < norm_end:
        return (
            f"שעות המשמרת ({norm_start}-{norm_end}) חורגות משעות הזמינות "
            f"({avail_start}-{avail_end})"
        )

    if sub_id not in subs_with_distance:
        return f"אין נתוני מרחק עבור {canonical_garden}"

    return f"אינה זמינה בתאריך {clean_date}"


def rank_candidates_for_absence(
    garden_name: str,
    shift_date: str,
    start_time: str = "08:00",
    end_time: str = "14:00",
    requirements: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Run Stage 3 SQL availability filtering and heuristic ranking for an absence."""
    store = data_store.get_default_store()
    store.reload_if_changed()

    canonical_garden = store.resolve_garden_name(garden_name)
    if not canonical_garden or store.get_garden(canonical_garden) is None:
        raise ValueError(f"הגן '{garden_name}' לא נמצא במערכת.")

    clean_date = (shift_date or "").strip()
    try:
        parsed_date = datetime.date.fromisoformat(clean_date)
    except ValueError as exc:
        raise ValueError(
            "פורמט תאריך לא תקין. יש להזין תאריך בפורמט YYYY-MM-DD."
        ) from exc

    day_of_week = DatabaseGateway.HEBREW_WEEKDAYS[parsed_date.weekday()]

    norm_start = _normalize_arrival_time(start_time)
    norm_end = _normalize_arrival_time(end_time)
    if not norm_start or not norm_end:
        raise ValueError("יש להזין שעת התחלה ושעת סיום בפורמט HH:MM.")
    if norm_start >= norm_end:
        raise ValueError("שעת הסיום חייבת להיות מאוחרת משעת ההתחלה.")

    _sync_store_availability_to_db(store)

    assigned_on_date: Dict[str, str] = {}
    for shift in store.list_shifts():
        if (
            shift.get("shift_date") == clean_date
            and shift.get("status") == "ASSIGNED"
            and shift.get("assigned_candidate")
        ):
            assigned_on_date[str(shift["assigned_candidate"]).strip()] = str(
                shift.get("garden_name", "")
            )

    sql_candidates = store.db.get_candidates_for_garden(
        canonical_garden,
        clean_date,
        start_time=norm_start,
        end_time=norm_end,
    )
    eligible_matches = [
        cand
        for cand in sql_candidates
        if f"{cand.first_name} {cand.last_name}".strip() not in assigned_on_date
    ]
    eligible_ids = {cand.substitute_id for cand in eligible_matches}

    garden_aliases = set(
        DatabaseGateway.GARDEN_ALIASES.get(
            canonical_garden.strip().lower(), [canonical_garden]
        )
    )
    subs_with_distance = {
        int(dist["substitute_id"])
        for dist in store.list_garden_distances()
        if dist.get("garden_name") in garden_aliases
    }

    excluded_candidates: List[Dict[str, Any]] = []
    for sub in store.list_substitutes():
        sub_id = sub.get("substitute_id")
        if sub_id is None or int(sub_id) in eligible_ids:
            continue
        full_name = (
            sub.get("full_name")
            or f"{sub.get('first_name', '')} {sub.get('last_name', '')}".strip()
        )
        reason = _explain_exclusion_reason(
            sub=sub,
            canonical_garden=canonical_garden,
            clean_date=clean_date,
            day_of_week=day_of_week,
            norm_start=norm_start,
            norm_end=norm_end,
            assigned_on_date=assigned_on_date,
            subs_with_distance=subs_with_distance,
        )
        excluded_candidates.append(
            {"candidate_name": full_name, "reason": reason}
        )

    req_list = [r.strip() for r in (requirements or []) if r and r.strip()]
    absence_req = AbsenceRequest(
        garden_name=canonical_garden,
        date=clean_date,
        start_time=norm_start,
        end_time=norm_end,
        requirements=req_list,
    )
    ranked_objs = HeuristicRankingEngine().rank_candidates(
        eligible_matches, absence_req
    )

    ranked_candidates: List[Dict[str, Any]] = []
    for ranked in ranked_objs:
        cand = ranked.candidate
        full_name = f"{cand.first_name} {cand.last_name}".strip()
        exp_score = round(float(ranked.breakdown.get("experience_points", 0.0)), 2)
        dist_pen = round(float(ranked.breakdown.get("distance_penalty", 0.0)), 2)
        cert_bonus = round(float(ranked.breakdown.get("certification_bonus", 0.0)), 2)
        ranked_candidates.append(
            {
                "rank": ranked.rank,
                "substitute_id": cand.substitute_id,
                "full_name": full_name,
                "phone_number": cand.phone_number,
                "neighborhood": cand.neighborhood,
                "distance_km": round(float(cand.distance_km), 2),
                "experience_years": cand.experience_years,
                "certifications": list(cand.certifications),
                "score": round(float(ranked.score), 2),
                "breakdown": {
                    "experience_score": exp_score,
                    "distance_penalty": -dist_pen if dist_pen > 0 else 0.0,
                    "certification_bonus": cert_bonus,
                },
            }
        )

    return {
        "garden_name": canonical_garden,
        "shift_date": clean_date,
        "shift_hours": f"{norm_start}-{norm_end}",
        "day_of_week": day_of_week,
        "requirements": req_list,
        "ranked_candidates": ranked_candidates,
        "excluded_candidates": excluded_candidates,
    }


def rerank_confirmed_candidates(absence_code: str) -> Dict[str, Any]:
    """Re-rank confirmed/conditional candidates for an absence accounting for delay penalties (MVP Stage 5)."""
    clean_code = (absence_code or "").strip()
    if not clean_code:
        raise ValueError("נא לציין קוד קריאת היעדרות (absence_code).")

    store = data_store.get_default_store()
    store.reload_if_changed()

    absence = next(
        (
            a
            for a in store.list_absence_requests()
            if str(a.get("ticket_code", "")).strip() == clean_code
        ),
        None,
    )
    if absence is None:
        raise ValueError(f"קריאת היעדרות '{clean_code}' לא נמצאה במערכת.")

    canonical_garden = store.resolve_garden_name(absence["garden_name"])
    threads = store.list_outreach_threads(absence_code=clean_code)

    subs_by_id: Dict[int, Dict[str, Any]] = {
        int(sub["substitute_id"]): sub
        for sub in store.list_substitutes()
        if sub.get("substitute_id") is not None
    }
    garden_aliases = set(
        DatabaseGateway.GARDEN_ALIASES.get(
            canonical_garden.strip().lower(), [canonical_garden]
        )
    )
    dist_by_sub_id: Dict[int, float] = {}
    for dist in store.list_garden_distances():
        if dist.get("garden_name") in garden_aliases and dist.get("substitute_id") is not None:
            sid = int(dist["substitute_id"])
            km = float(dist["distance_km"])
            if sid not in dist_by_sub_id or km < dist_by_sub_id[sid]:
                dist_by_sub_id[sid] = km

    eligible_matches: List[CandidateMatch] = []
    constraints: Dict[int, CandidateConstraint] = {}
    thread_by_sub_id: Dict[int, Dict[str, Any]] = {}

    for thread in threads:
        t_status = thread.get("status")
        ext_status = thread.get("extracted_status")
        is_confirming = t_status == "CONFIRMED_ASSIGNED" or (
            t_status in ("SENT", "PENDING", "QUESTION_ANSWERED")
            and ext_status in ("CONFIRMED", "CONDITIONAL")
        )
        if not is_confirming:
            continue

        raw_sub_id = thread.get("substitute_id")
        if raw_sub_id is None:
            continue
        try:
            sub_id = int(raw_sub_id)
        except (TypeError, ValueError):
            continue
        if sub_id in thread_by_sub_id:
            continue

        sub = subs_by_id.get(sub_id)
        if sub is None:
            # Orphaned thread: the substitute record is gone. Do not invent
            # distance_km=0.0 / experience_years=0, which would unfairly boost rank.
            continue

        match = CandidateMatch(
            substitute_id=sub_id,
            first_name=sub.get("first_name", ""),
            last_name=sub.get("last_name", ""),
            city=sub.get("city", ""),
            neighborhood=sub.get("neighborhood", ""),
            experience_years=int(sub.get("experience_years", 0) or 0),
            certifications=list(sub.get("certifications", [])),
            distance_km=dist_by_sub_id.get(sub_id, 0.0),
            phone_number=sub.get("phone_number", thread.get("candidate_phone", "")),
            available_start=sub.get("available_start") or "07:30",
            available_end=sub.get("available_end") or "15:00",
        )

        delay_minutes = int(thread.get("delay_minutes") or 0)
        eligible_matches.append(match)
        constraints[sub_id] = CandidateConstraint(
            substitute_id=sub_id,
            delay_minutes=delay_minutes,
            is_available=True,
            notes=str(thread.get("extraction_notes") or ""),
        )
        thread_by_sub_id[sub_id] = thread

    absence_req = AbsenceRequest(
        garden_name=canonical_garden,
        date=absence["date"],
        start_time=absence["start_time"],
        end_time=absence["end_time"],
        absence_id=absence.get("absence_id"),
        requirements=list(absence.get("requirements") or []),
    )
    ranked_objs = HeuristicRankingEngine().rank_candidates(
        eligible_matches, absence_req, constraints=constraints
    )

    reranked_candidates: List[Dict[str, Any]] = []
    for ranked in ranked_objs:
        cand = ranked.candidate
        t_rec = thread_by_sub_id[cand.substitute_id]
        exp_score = round(float(ranked.breakdown.get("experience_points", 0.0)), 2)
        dist_pen = round(float(ranked.breakdown.get("distance_penalty", 0.0)), 2)
        delay_pen = round(float(ranked.breakdown.get("delay_penalty", 0.0)), 2)
        cert_bonus = round(float(ranked.breakdown.get("certification_bonus", 0.0)), 2)
        reranked_candidates.append(
            {
                "rank": ranked.rank,
                "substitute_id": cand.substitute_id,
                "full_name": f"{cand.first_name} {cand.last_name}".strip(),
                "arrival_time": t_rec.get("arrival_time"),
                "delay_minutes": int(t_rec.get("delay_minutes") or 0),
                "score": round(float(ranked.score), 2),
                "breakdown": {
                    "experience_score": exp_score,
                    "distance_penalty": -dist_pen if dist_pen > 0 else 0.0,
                    "delay_penalty": -delay_pen if delay_pen > 0 else 0.0,
                    "certification_bonus": cert_bonus,
                },
            }
        )

    return {
        "absence_code": clean_code,
        "garden_name": canonical_garden,
        "shift_date": absence["date"],
        "reranked_candidates": reranked_candidates,
    }


def get_garden_info(garden_name: str) -> str:
    """Fetch kindergarten operational details from the live data store."""
    clean_name = (garden_name or "").strip()
    if not clean_name:
        return "נא לציין את שם הגן כדי לקבל פרטים."

    store = data_store.get_default_store()
    store.reload_if_changed()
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
    store.reload_if_changed()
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
    store.reload_if_changed()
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


def _assignment_result(
    status: str,
    message: str,
    reason: str = "",
    shift: Optional[Dict[str, Any]] = None,
    arrival_time: Optional[str] = None,
    requires_coordinator_approval: bool = False,
    policy_overridden: bool = False,
) -> Dict[str, Any]:
    """Build the structured payload returned by ``assign_substitute_structured``."""
    return {
        "status": status,
        "reason": reason,
        "message": message,
        "shift": shift,
        "arrival_time": arrival_time,
        "requires_coordinator_approval": requires_coordinator_approval,
        "policy_overridden": policy_overridden,
    }


def assign_substitute_structured(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    arrival_time: Optional[str] = None,
    override_policy: bool = False,
) -> Dict[str, Any]:
    """Assign a substitute and return a structured result.

    ``override_policy`` bypasses only the auto-approval delay window
    (``requires_coordinator_approval`` / ``MAX_AUTO_APPROVE_DELAY_MINUTES``).
    The approved ``arrival_time`` is still written to the shift. Other gates
    (missing shift, hours outside the window, cross-garden conflicts, and
    double-booking) stay in force.

    This flag is internal. It is not part of ``TOOL_SCHEMAS``, so a model
    calling tools cannot set it.
    """
    clean_candidate = (candidate_name or "").strip()
    clean_garden = (garden_name or "").strip()
    clean_date = (shift_date or "").strip()

    if not clean_candidate or not clean_garden or not clean_date:
        return _assignment_result(
            status="rejected",
            reason="missing_fields",
            message="לא ניתן לבצע שיבוץ: חסרים שם מועמדת, שם גן או תאריך משמרת.",
        )

    try:
        normalized_arrival = _normalize_arrival_time(arrival_time)
    except ValueError as exc:
        return _assignment_result(
            status="rejected",
            reason="invalid_arrival_time",
            message=str(exc),
            arrival_time=arrival_time,
        )

    store = data_store.get_default_store()
    store.reload_if_changed()
    garden = store.get_garden(clean_garden)
    if garden is None:
        return _assignment_result(
            status="rejected",
            reason="garden_not_found",
            message=f"לא ניתן לבצע שיבוץ: הגן '{clean_garden}' לא נמצא במערכת.",
            arrival_time=normalized_arrival,
        )

    canonical_garden = garden["garden_name"]
    existing_shift = store.get_shift(canonical_garden, clean_date)
    if existing_shift is None:
        return _assignment_result(
            status="rejected",
            reason="shift_not_found",
            message=(
                f"לא ניתן לבצע שיבוץ: לא נמצאה משמרת עבור {canonical_garden} "
                f"בתאריך {clean_date}."
            ),
            arrival_time=normalized_arrival,
        )

    if (
        existing_shift["status"] == "ASSIGNED"
        and existing_shift.get("assigned_candidate") == clean_candidate
    ):
        existing_arrival = existing_shift.get("arrival_time")
        arrival_suffix = (
            f" (שעת הגעה רשומה: {existing_arrival})" if existing_arrival else ""
        )
        return _assignment_result(
            status="already_assigned",
            reason="already_assigned",
            message=(
                f"{clean_candidate} כבר משובצת למשמרת ב{canonical_garden} "
                f"בתאריך {clean_date} ({existing_shift['shift_hours']}){arrival_suffix}."
            ),
            shift=existing_shift,
            arrival_time=existing_arrival,
        )

    eligibility = check_shift_eligibility(
        candidate_name=clean_candidate,
        garden_name=canonical_garden,
        shift_date=clean_date,
        arrival_time=normalized_arrival,
    )
    needs_coordinator = bool(eligibility.get("requires_coordinator_approval"))
    policy_overridden = bool(
        override_policy and (not eligibility["eligible"]) and needs_coordinator
    )
    if not eligibility["eligible"] and not policy_overridden:
        return _assignment_result(
            status="rejected",
            reason=str(eligibility.get("reason") or ""),
            message=f"לא ניתן לשבץ את {clean_candidate}: {eligibility['reason']}.",
            shift=existing_shift,
            arrival_time=normalized_arrival,
            requires_coordinator_approval=needs_coordinator,
        )

    assigned, updated_shift = store.assign_shift(
        garden_name=canonical_garden,
        shift_date=clean_date,
        candidate_name=clean_candidate,
        arrival_time=normalized_arrival,
    )

    hours = updated_shift["shift_hours"]
    if not assigned:
        current_holder = updated_shift.get("assigned_candidate") or "מועמדת אחרת"
        return _assignment_result(
            status="rejected",
            reason="double_booking",
            message=(
                f"לא ניתן לשבץ את {clean_candidate} (מניעת כפל שיבוץ): "
                f"המשמרת ב{canonical_garden} בתאריך {clean_date} ({hours}) "
                f"כבר מאוישת על ידי {current_holder}."
            ),
            shift=updated_shift,
            arrival_time=normalized_arrival,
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
    message = (
        f"השיבוץ אושר ונרשם במערכת:\n"
        f"- מועמדת: {clean_candidate}\n"
        f"- גן: {canonical_garden}\n"
        f"- תאריך: {clean_date}\n"
        f"- שעות משמרת: {hours}\n"
        f"- סטטוס: ASSIGNED\n"
        f"- הגעה: {arrival_summary}"
    )
    return _assignment_result(
        status="assigned",
        reason="coordinator_override" if policy_overridden else "eligible",
        message=message,
        shift=updated_shift,
        arrival_time=normalized_arrival,
        requires_coordinator_approval=needs_coordinator,
        policy_overridden=policy_overridden,
    )


def assign_substitute_to_shift(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    arrival_time: Optional[str] = None,
    override_policy: bool = False,
) -> str:
    """Assign a substitute candidate to an open shift and close any matching absence request.

    Returns the Hebrew confirmation or rejection message. ``override_policy`` is
    an internal coordinator switch and is intentionally omitted from ``TOOL_SCHEMAS``.
    """
    result = assign_substitute_structured(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        arrival_time=arrival_time,
        override_policy=override_policy,
    )
    return str(result["message"])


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
    store.reload_if_changed()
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

        # The model must not be able to bypass the delay policy, even if a
        # caller injects override_policy into the raw tool arguments.
        if tool_name == "assign_substitute_to_shift":
            parsed_args.pop("override_policy", None)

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
                "Candidate agrees to attend the shift with a time constraint: a late "
                "arrival, an early departure, or both. Use departure_time for leaving "
                "early so it is not recorded as a late arrival."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "arrival_time": {
                        "type": ["string", "null"],
                        "description": (
                            "Expected arrival time in HH:MM 24-hour format, or null when "
                            "the candidate is not arriving late."
                        ),
                    },
                    "departure_time": {
                        "type": ["string", "null"],
                        "description": (
                            "Expected departure time in HH:MM 24-hour format when the "
                            "candidate must leave before the shift ends, or null when "
                            "she is staying until the end."
                        ),
                    },
                    "notes": {
                        "type": "string",
                        "description": "Concise Hebrew summary of the time constraint.",
                    },
                },
                "required": ["arrival_time", "departure_time", "notes"],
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
    "rank_candidates_for_absence",
    "rerank_confirmed_candidates",
    "get_garden_info",
    "get_shift_status",
    "check_shift_eligibility",
    "assign_substitute_structured",
    "assign_substitute_to_shift",
    "escalate_question_to_coordinator",
    "TOOL_SCHEMAS",
    "INTENT_CLASSIFICATION_TOOLS",
    "NAME_TO_FUNC",
    "execute_tool_call",
]