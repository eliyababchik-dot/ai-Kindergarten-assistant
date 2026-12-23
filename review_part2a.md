# Code Review Export — Part 2a (`review_part2a.md`)

## Summary

This export completes the code review from `source/tools.py` through all remaining `source/` files and all `tests/` files verbatim (no truncation, no omissions, no placeholders).
Because the combined export (13 files, 4,824 source lines, 188.95 KB raw) exceeded the ~120 KB / ~3,000-line threshold, it has been split into two parts:

- **`review_part2a.md` (this file):** 4 files — `source/tools.py`, `source/whatsapp_portal.py`, `tests/test_business_policies.py`, `tests/test_dialogue_agent.py`
- **`review_part2b.md`:** 9 files — `tests/test_e2e_dashboard.py` through `tests/test_tools.py`

### Files Included in `review_part2a.md`

| File | Lines | Size (KB) |
| :--- | ---: | ---: |
| `source/tools.py` | 1,093 | 40.73 |
| `source/whatsapp_portal.py` | 593 | 19.52 |
| `tests/test_business_policies.py` | 219 | 9.17 |
| `tests/test_dialogue_agent.py` | 735 | 31.03 |
| **Total (this part)** | **2,640** | **100.44** |

- **Grand total across Part 2a + Part 2b:** 13 files, 4,824 source lines, 188.95 KB raw.
- **Root configuration/dependency files:** None of `requirements.txt`, `pyproject.toml`, `pytest.ini`, `.env.example`, `Makefile`, or other run/setup scripts exist in the repository root (only `.gitignore` is present).
- **Excluded for security/size:** `.env` (not read or included), binary files, `*.db`, `*.sqlite`, `*.pyc`, and `data/app_state.json`.

## Project Directory Tree

```text
ai-Kindergarten-assistant/
├── data/
│   └── app_state.json
├── design/
│   ├── source/
│   │   ├── coordinator_cli.py
│   │   ├── data_ingestion.py
│   │   ├── database.py
│   │   ├── dialogue_agent.py
│   │   ├── models.py
│   │   ├── orchestrator.py
│   │   └── ranking_engine.py
│   ├── modules.md
│   ├── mvp.md
│   ├── project_vision.md
│   ├── scenarios.md
│   └── setup_db.py
├── evals/
│   └── eval_dataset.json
├── source/
│   ├── __init__.py
│   ├── app.py
│   ├── coordinator_cli.py
│   ├── dashboard.py
│   ├── data_ingestion.py
│   ├── data_store.py
│   ├── database.py
│   ├── dialogue_agent.py
│   ├── evaluate_agent.py
│   ├── exceptions.py
│   ├── models.py
│   ├── orchestrator.py
│   ├── outreach_manager.py
│   ├── ranking_engine.py
│   ├── special_classifier.py
│   ├── substitute_dialogue.py
│   ├── tools.py
│   └── whatsapp_portal.py
├── tests/
│   ├── test_business_policies.py
│   ├── test_dialogue_agent.py
│   ├── test_e2e_dashboard.py
│   ├── test_end_to_end_pipeline.py
│   ├── test_evaluation.py
│   ├── test_mvp_infrastructure.py
│   ├── test_special_classifier.py
│   ├── test_substitute_dialogue.py
│   ├── test_tool_calling.py
│   ├── test_tool_classification.py
│   └── test_tools.py
├── .gitignore
└── project_export.md
```

---

## FILE: source/tools.py

```python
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
            t_status in ("CONFIRMED_ASSIGNED", "SENT", "PENDING", "QUESTION_ANSWERED")
            and ext_status in ("CONFIRMED", "CONDITIONAL")
        )
        if not is_confirming:
            continue

        sub_id = int(thread["substitute_id"])
        if sub_id in thread_by_sub_id:
            continue

        sub = subs_by_id.get(sub_id)
        if sub:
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
        else:
            parts = str(thread.get("candidate_name", "")).strip().split(None, 1)
            match = CandidateMatch(
                substitute_id=sub_id,
                first_name=parts[0] if parts else "",
                last_name=parts[1] if len(parts) > 1 else "",
                city="",
                neighborhood="",
                experience_years=0,
                certifications=[],
                distance_km=dist_by_sub_id.get(sub_id, 0.0),
                phone_number=str(thread.get("candidate_phone", "")),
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
    "rank_candidates_for_absence",
    "rerank_confirmed_candidates",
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
```

## FILE: source/whatsapp_portal.py

```python
"""
Dedicated WhatsApp Substitute Simulator Portal (/whatsapp).
Connects to the shared LiveDataStore via /api/state and /api/whatsapp/reply.
"""

WHATSAPP_HTML = r"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>וואטסאפ סייעות — שיבוצית</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: #dfe5e7;
      color: #111b21;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 14px;
    }
    .top-nav {
      width: 100%;
      max-width: 520px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 10px;
      background: #ffffff;
      padding: 8px 14px;
      border-radius: 12px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.08);
      font-size: 13px;
    }
    .top-nav a {
      color: #008069;
      text-decoration: none;
      font-weight: 600;
    }
    .top-nav a:hover { text-decoration: underline; }
    .mode-box {
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .mode-box select {
      border: 1px solid #d1d7db;
      border-radius: 8px;
      padding: 4px 8px;
      font-size: 12px;
      background: #f8fafc;
      color: #111b21;
    }

    .phone-frame {
      width: 100%;
      max-width: 520px;
      height: calc(100vh - 82px);
      min-height: 580px;
      background: #efeae2;
      border-radius: 20px;
      box-shadow: 0 12px 32px rgba(11, 20, 26, 0.22);
      display: flex;
      flex-direction: column;
      overflow: hidden;
      border: 1px solid #cbd5e1;
    }

    .wa-header {
      background: #008069;
      color: #ffffff;
      padding: 12px 16px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .wa-profile {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .wa-avatar {
      width: 40px;
      height: 40px;
      border-radius: 50%;
      background: #25d366;
      color: #075e54;
      font-weight: 800;
      font-size: 17px;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .wa-title { font-weight: 700; font-size: 15px; }
    .wa-subtitle { font-size: 12px; opacity: 0.9; margin-top: 2px; }
    .live-dot {
      font-size: 11px;
      background: rgba(255,255,255,0.18);
      padding: 4px 9px;
      border-radius: 999px;
      white-space: nowrap;
    }

    .sub-selector-bar {
      background: #f0f2f5;
      padding: 10px 14px;
      border-bottom: 1px solid #d1d7db;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .selector-row {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .selector-row label {
      font-size: 12px;
      font-weight: 700;
      color: #54656f;
      white-space: nowrap;
    }
    .selector-row select {
      flex: 1;
      padding: 7px 10px;
      border-radius: 10px;
      border: 1px solid #cbd5e1;
      background: #ffffff;
      font-size: 14px;
      font-weight: 600;
      color: #111b21;
    }
    .active-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }
    .pill-btn {
      border: 1px solid #cbd5e1;
      background: #ffffff;
      color: #3b4a54;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 12px;
      cursor: pointer;
      transition: all 0.15s;
    }
    .pill-btn:hover { background: #e7fce3; border-color: #25d366; }
    .pill-btn.active {
      background: #008069;
      color: #ffffff;
      border-color: #008069;
      font-weight: 600;
    }

    .thread-tabs {
      background: #ffffff;
      padding: 8px 12px;
      border-bottom: 1px solid #e2e8f0;
      display: flex;
      gap: 6px;
      overflow-x: auto;
    }
    .thread-tab {
      border: 1px solid #e2e8f0;
      background: #f8fafc;
      border-radius: 10px;
      padding: 6px 10px;
      font-size: 12px;
      cursor: pointer;
      white-space: nowrap;
      color: #334155;
    }
    .thread-tab.active {
      background: #e7fce3;
      border-color: #008069;
      color: #075e54;
      font-weight: 700;
    }

    .status-banner {
      padding: 8px 14px;
      font-size: 12.5px;
      font-weight: 600;
      text-align: center;
      border-bottom: 1px solid rgba(0,0,0,0.06);
    }
    .banner-sent { background: #e0f2fe; color: #075985; }
    .banner-pending { background: #fef3c7; color: #92400e; }
    .banner-assigned { background: #dcfce7; color: #166534; }
    .banner-closed { background: #f1f5f9; color: #475569; }
    .banner-escalated { background: #ffedd5; color: #9a3412; }

    .chat-messages {
      flex: 1;
      padding: 14px 16px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 10px;
      background-image: radial-gradient(#d4cdc3 0.75px, transparent 0.75px);
      background-size: 16px 16px;
    }
    .msg-row {
      display: flex;
      flex-direction: column;
      max-width: 84%;
    }
    .msg-row.bot { align-self: flex-start; }
    .msg-row.candidate { align-self: flex-end; }
    .msg-bubble {
      padding: 9px 12px;
      border-radius: 12px;
      font-size: 14px;
      line-height: 1.45;
      white-space: pre-wrap;
      box-shadow: 0 1px 2px rgba(11, 20, 26, 0.12);
    }
    .msg-row.bot .msg-bubble {
      background: #ffffff;
      border-top-right-radius: 2px;
    }
    .msg-row.candidate .msg-bubble {
      background: #d9fdd3;
      border-top-left-radius: 2px;
    }
    .msg-meta {
      font-size: 10.5px;
      color: #667781;
      margin-top: 3px;
      display: flex;
      justify-content: flex-end;
      gap: 4px;
    }
    .empty-state {
      margin: auto;
      text-align: center;
      background: rgba(255,255,255,0.92);
      padding: 20px;
      border-radius: 14px;
      color: #54656f;
      font-size: 14px;
      max-width: 340px;
      line-height: 1.5;
      box-shadow: 0 2px 8px rgba(0,0,0,0.06);
    }

    .quick-replies {
      background: #f0f2f5;
      padding: 8px 10px 4px;
      display: flex;
      gap: 6px;
      overflow-x: auto;
      border-top: 1px solid #d1d7db;
    }
    .qr-chip {
      background: #ffffff;
      border: 1px solid #cbd5e1;
      color: #008069;
      border-radius: 999px;
      padding: 5px 11px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      flex-shrink: 0;
    }
    .qr-chip:hover { background: #e7fce3; border-color: #008069; }

    .chat-input-bar {
      background: #f0f2f5;
      padding: 8px 10px 10px;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .chat-input-bar input {
      flex: 1;
      border: none;
      border-radius: 22px;
      padding: 10px 15px;
      font-size: 14px;
      background: #ffffff;
      color: #111b21;
      outline: none;
    }
    .send-btn {
      width: 42px;
      height: 42px;
      border-radius: 50%;
      border: none;
      background: #008069;
      color: #ffffff;
      font-size: 17px;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .send-btn:disabled { background: #94a3b8; cursor: not-allowed; }
  </style>
</head>
<body>

  <div class="top-nav">
    <a href="/">← חזרה למסך הרכזת</a>
    <div class="mode-box">
      <label for="waUseLlm">מנוע תגובה:</label>
      <select id="waUseLlm">
        <option value="false">הדמיה חכמה</option>
        <option value="true">מודל AI אמיתי</option>
      </select>
    </div>
  </div>

  <div class="phone-frame">
    <div class="wa-header">
      <div class="wa-profile">
        <div class="wa-avatar" id="headerAvatar">ס</div>
        <div>
          <div class="wa-title" id="headerName">וואטסאפ סייעות — שיבוצית</div>
          <div class="wa-subtitle" id="headerSub">בחרי סייעת לצפייה בהודעות שנשלחו אליה</div>
        </div>
      </div>
      <div class="live-dot">🟢 מחובר</div>
    </div>

    <div class="sub-selector-bar">
      <div class="selector-row">
        <label for="subSelect">מחוברת בתור:</label>
        <select id="subSelect"></select>
      </div>
      <div class="active-pills" id="activeSubPills"></div>
    </div>

    <div class="thread-tabs" id="threadTabs" style="display:none;"></div>
    <div class="status-banner banner-sent" id="statusBanner" style="display:none;"></div>

    <div class="chat-messages" id="chatMessages">
      <div class="empty-state">טוען הודעות...</div>
    </div>

    <div class="quick-replies" id="quickReplies">
      <button type="button" class="qr-chip" data-text="כן, מאשרת הגעה בזמן!">✅ מאשרת הגעה בזמן</button>
      <button type="button" class="qr-chip" data-text="אגיע באיחור ב-08:15">⏰ אגיע ב-08:15</button>
      <button type="button" class="qr-chip" data-text="אני לא בטוחה">🤔 אני לא בטוחה</button>
      <button type="button" class="qr-chip" data-text="איפה יש חניה ליד הגן?">🅿️ שאלה על חניה</button>
      <button type="button" class="qr-chip" data-text="לצערי לא פנויה היום">❌ לא פנויה היום</button>
    </div>

    <form class="chat-input-bar" id="chatForm">
      <input type="text" id="replyInput" placeholder="הקלידי תשובה בשם הסייעת..." autocomplete="off" />
      <button type="submit" class="send-btn" id="sendBtn" title="שליחה">➤</button>
    </form>
  </div>

  <script>
    const params = new URLSearchParams(window.location.search);
    let selectedCandidate = params.get("candidate") || "";
    let selectedThreadId = params.get("thread") || "";
    let cachedState = null;
    let lastFingerprint = "";
    let isSending = false;

    const modeSelect = document.getElementById("waUseLlm");
    const savedMode = localStorage.getItem("shibutzit_use_llm");
    if (savedMode === "true" || savedMode === "false") {
      modeSelect.value = savedMode;
    }
    modeSelect.addEventListener("change", () => {
      localStorage.setItem("shibutzit_use_llm", modeSelect.value);
    });

    function statusMeta(status) {
      const map = {
        "SENT": { text: "התקבלה הצעת שיבוץ חדשה — ממתינה לתשובתך", cls: "banner-sent" },
        "PENDING": { text: "ממתינה לאישור סופי שלך", cls: "banner-pending" },
        "QUESTION_ANSWERED": { text: "השאלה נענתה — ממתינה לאישור שלך", cls: "banner-pending" },
        "CONFIRMED_ASSIGNED": { text: "✅ שובצת בהצלחה למשמרת זו!", cls: "banner-assigned" },
        "CLOSED_FILLED": { text: "המשמרת אוישה על ידי מחליפה אחרת", cls: "banner-closed" },
        "DECLINED": { text: "סימנת שאינך פנויה למשמרת זו", cls: "banner-closed" },
        "ESCALATED": { text: "הפנייה הועברה לרכזת לבדיקה ותחזור אלייך", cls: "banner-escalated" }
      };
      return map[status] || { text: "סטטוס שיחה: " + (status || "פעיל"), cls: "banner-sent" };
    }

    function getCandidateName(t) {
      return t.candidate_name || t.substitute_name || "";
    }

    function renderAll(forceScroll) {
      if (!cachedState) return;
      const subs = cachedState.substitutes || [];
      const threads = cachedState.outreach_threads || [];

      if (selectedThreadId && !selectedCandidate) {
        const found = threads.find(t => t.thread_id === selectedThreadId);
        if (found) selectedCandidate = getCandidateName(found);
      }

      const activeNames = [...new Set(threads.map(getCandidateName).filter(Boolean))];
      if (!selectedCandidate) {
        selectedCandidate = activeNames[0] || (subs[0] ? subs[0].full_name : "");
      }

      const subSelect = document.getElementById("subSelect");
      const allNames = [...new Set([...activeNames, ...subs.map(s => s.full_name)])];
      subSelect.innerHTML = allNames.map(name => {
        const hasMsg = activeNames.includes(name);
        const label = hasMsg ? `${name} (יש הודעות)` : name;
        const sel = name === selectedCandidate ? "selected" : "";
        return `<option value="${name.replace(/"/g, "&quot;")}" ${sel}>${label}</option>`;
      }).join("");

      const pillsEl = document.getElementById("activeSubPills");
      if (activeNames.length > 0) {
        pillsEl.innerHTML = activeNames.map(name => {
          const activeCls = name === selectedCandidate ? "active" : "";
          return `<button type="button" class="pill-btn ${activeCls}" data-name="${name.replace(/"/g, "&quot;")}">${name}</button>`;
        }).join("");
        pillsEl.querySelectorAll(".pill-btn").forEach(btn => {
          btn.addEventListener("click", () => {
            selectedCandidate = btn.getAttribute("data-name");
            selectedThreadId = "";
            renderAll(true);
          });
        });
      } else {
        pillsEl.innerHTML = "";
      }

      const subObj = subs.find(s => s.full_name === selectedCandidate);
      document.getElementById("headerAvatar").textContent = selectedCandidate ? selectedCandidate.trim()[0] : "ס";
      document.getElementById("headerName").textContent = selectedCandidate || "וואטסאפ סייעות";
      document.getElementById("headerSub").textContent = subObj
        ? `${subObj.phone_number || ""} • ${subObj.neighborhood || ""}`
        : "מחוברת למערכת שיבוצית";

      const myThreads = threads.filter(t => getCandidateName(t) === selectedCandidate);
      const tabsEl = document.getElementById("threadTabs");
      const bannerEl = document.getElementById("statusBanner");
      const chatEl = document.getElementById("chatMessages");
      const inputEl = document.getElementById("replyInput");
      const sendBtn = document.getElementById("sendBtn");

      if (myThreads.length === 0) {
        tabsEl.style.display = "none";
        bannerEl.style.display = "none";
        chatEl.innerHTML = `
          <div class="empty-state">
            אין כרגע הודעות שיבוץ עבור <strong>${selectedCandidate || "הסייעת שנבחרה"}</strong>.<br><br>
            ברגע שהרכזת תפתח קריאת היעדרות שמתאימה לה, ההודעה תופיע כאן אוטומטית.
          </div>`;
        inputEl.disabled = true;
        sendBtn.disabled = true;
        return;
      }

      let currentThread = myThreads.find(t => t.thread_id === selectedThreadId) || myThreads[myThreads.length - 1];
      selectedThreadId = currentThread.thread_id;

      if (myThreads.length > 1) {
        tabsEl.style.display = "flex";
        tabsEl.innerHTML = myThreads.map(t => {
          const isAct = t.thread_id === currentThread.thread_id ? "active" : "";
          return `<button type="button" class="thread-tab ${isAct}" data-tid="${t.thread_id}">${t.garden_name} (${t.shift_date})</button>`;
        }).join("");
        tabsEl.querySelectorAll(".thread-tab").forEach(btn => {
          btn.addEventListener("click", () => {
            selectedThreadId = btn.getAttribute("data-tid");
            renderAll(true);
          });
        });
      } else {
        tabsEl.style.display = "none";
      }

      const meta = statusMeta(currentThread.status);
      bannerEl.style.display = "block";
      bannerEl.className = "status-banner " + meta.cls;
      bannerEl.textContent = meta.text;

      const messages = currentThread.messages || [];
      chatEl.innerHTML = messages.map(m => {
        const isBot = m.sender === "bot";
        const rowCls = isBot ? "bot" : "candidate";
        const senderTag = isBot ? "שיבוצית • מערכת שיבוץ" : selectedCandidate;
        const timeStr = m.timestamp ? String(m.timestamp).slice(11, 16) : "";
        const ticks = isBot ? "" : " ✓✓";
        const safeText = String(m.text || "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;");
        return `
          <div class="msg-row ${rowCls}">
            <div class="msg-bubble">${safeText}</div>
            <div class="msg-meta">${senderTag}${timeStr ? " • " + timeStr : ""}${ticks}</div>
          </div>`;
      }).join("");

      if (forceScroll) {
        chatEl.scrollTop = chatEl.scrollHeight;
      }

      const isClosed = currentThread.status === "CLOSED_FILLED";
      inputEl.disabled = isClosed || isSending;
      sendBtn.disabled = isClosed || isSending;
      inputEl.placeholder = isClosed
        ? "השיחה נסגרה — המשמרת אוישה על ידי מחליפה אחרת"
        : `הקלידי תשובה בשם ${selectedCandidate}...`;
    }

    document.getElementById("subSelect").addEventListener("change", (e) => {
      selectedCandidate = e.target.value;
      selectedThreadId = "";
      renderAll(true);
    });

    async function sendReply(text) {
      const clean = String(text || "").trim();
      if (!clean || !selectedThreadId || isSending) return;
      isSending = true;
      const inputEl = document.getElementById("replyInput");
      const sendBtn = document.getElementById("sendBtn");
      inputEl.disabled = true;
      sendBtn.disabled = true;

      try {
        const res = await fetch("/api/whatsapp/reply", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            thread_id: selectedThreadId,
            reply_text: clean,
            use_llm: modeSelect.value === "true"
          })
        });
        inputEl.value = "";
        await fetchState(true);
      } catch (err) {
        alert("שגיאה בשליחת ההודעה: " + err);
      } finally {
        isSending = false;
        renderAll(true);
        inputEl.focus();
      }
    }

    document.getElementById("chatForm").addEventListener("submit", (e) => {
      e.preventDefault();
      sendReply(document.getElementById("replyInput").value);
    });

    document.querySelectorAll(".qr-chip").forEach(chip => {
      chip.addEventListener("click", () => {
        sendReply(chip.getAttribute("data-text"));
      });
    });

    async function fetchState(forceScroll = false) {
      try {
        const res = await fetch("/api/state");
        if (!res.ok) return;
        const data = await res.json();
        const fp = JSON.stringify({
          a: (data.absences || []).map(x => [x.absence_code, x.status, x.assigned_substitute_name]),
          t: (data.outreach_threads || []).map(x => [x.thread_id, x.status, (x.messages || []).length])
        });
        if (fp !== lastFingerprint || forceScroll) {
          const isFirst = lastFingerprint === "";
          lastFingerprint = fp;
          cachedState = data;
          renderAll(forceScroll || isFirst);
        }
      } catch (_) {}
    }

    fetchState(true);
    setInterval(() => fetchState(false), 2000);
  </script>
</body>
</html>
"""


def build_whatsapp_html() -> str:
    return WHATSAPP_HTML
```

## FILE: tests/test_business_policies.py

```python
"""Unit tests for Module 4 Part D: deterministic business policies & tool enforcement."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from source import data_store, tools
from source.dashboard import _compose_bot_reply
from source.data_store import LiveDataStore
from source.dialogue_agent import generate_tool_aware_reply
from source.models import DialogueContext, ExtractedConstraints
from source.tools import (
    MAX_AUTO_APPROVE_DELAY_MINUTES,
    assign_substitute_to_shift,
    check_shift_eligibility,
    execute_tool_call,
)


class TestBusinessPolicies(unittest.TestCase):
    """Test deterministic policy checks and enforcement in source.tools and dashboard."""

    def setUp(self) -> None:
        self._previous_store = data_store.get_default_store()
        self.store = LiveDataStore()
        data_store.set_default_store(self.store)

    def tearDown(self) -> None:
        data_store.set_default_store(self._previous_store)

    def test_ontime_and_within_30_min_delay_eligible_and_assigns(self):
        self.assertEqual(MAX_AUTO_APPROVE_DELAY_MINUTES, 30)

        # On-time (arrival_time=None)
        ontime = check_shift_eligibility("חן כהן", "גן שקד", "2026-11-22")
        self.assertTrue(ontime["eligible"])
        self.assertFalse(ontime["requires_coordinator_approval"])
        self.assertEqual(ontime["delay_minutes"], 0)

        # 20-minute delay (08:20 on 08:00-14:00)
        delay_20 = check_shift_eligibility("חן כהן", "גן שקד", "2026-11-22", "08:20")
        self.assertTrue(delay_20["eligible"])
        self.assertFalse(delay_20["requires_coordinator_approval"])
        self.assertEqual(delay_20["delay_minutes"], 20)

        # Boundary 30-minute delay (08:30 on 08:00-14:00)
        delay_30 = check_shift_eligibility("חן כהן", "גן שקד", "2026-11-22", "08:30")
        self.assertTrue(delay_30["eligible"])
        self.assertFalse(delay_30["requires_coordinator_approval"])
        self.assertEqual(delay_30["delay_minutes"], 30)

        # Assignment with 08:20 succeeds
        res = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22", "08:20")
        self.assertIn("ASSIGNED", res)
        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], "חן כהן")
        self.assertEqual(shift["arrival_time"], "08:20")

    def test_over_30_min_delay_requires_coordinator_and_blocks_assignment(self):
        eligibility = check_shift_eligibility("חן כהן", "גן שקד", "2026-11-22", "08:45")
        self.assertFalse(eligibility["eligible"])
        self.assertTrue(eligibility["requires_coordinator_approval"])
        self.assertEqual(eligibility["delay_minutes"], 45)
        self.assertIn("45", eligibility["reason"])

        assign_res = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22", "08:45")
        self.assertIn("לא ניתן לשבץ", assign_res)
        self.assertIn("אישור רכזת", assign_res)

        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["status"], "OPEN")
        self.assertIsNone(shift["assigned_candidate"])

    def test_outside_shift_hours_rejected(self):
        for bad_time in ("07:30", "14:00", "15:00"):
            with self.subTest(arrival_time=bad_time):
                eligibility = check_shift_eligibility(
                    "חן כהן", "גן שקד", "2026-11-22", bad_time
                )
                self.assertFalse(eligibility["eligible"])
                self.assertFalse(eligibility["requires_coordinator_approval"])
                self.assertIsNone(eligibility["delay_minutes"])
                self.assertEqual(
                    eligibility["reason"],
                    "שעת ההגעה המבוקשת אינה בטווח שעות המשמרת",
                )

                res = assign_substitute_to_shift(
                    "חן כהן", "גן שקד", "2026-11-22", bad_time
                )
                self.assertIn("לא ניתן לשבץ", res)
                self.assertEqual(
                    self.store.get_shift("גן שקד", "2026-11-22")["status"], "OPEN"
                )

    def test_dynamic_policy_threshold_change_without_prompt_changes(self):
        with patch.object(tools, "MAX_AUTO_APPROVE_DELAY_MINUTES", 50):
            eligibility = check_shift_eligibility(
                "חן כהן", "גן שקד", "2026-11-22", "08:45"
            )
            self.assertTrue(eligibility["eligible"])
            self.assertFalse(eligibility["requires_coordinator_approval"])
            self.assertEqual(eligibility["delay_minutes"], 45)

            assign_res = assign_substitute_to_shift(
                "חן כהן", "גן שקד", "2026-11-22", "08:45"
            )
            self.assertIn("ASSIGNED", assign_res)
            self.assertEqual(
                self.store.get_shift("גן שקד", "2026-11-22")["status"], "ASSIGNED"
            )

    def test_cross_garden_double_booking_prevented(self):
        first_res = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22")
        self.assertIn("ASSIGNED", first_res)

        eligibility = check_shift_eligibility("חן כהן", "גן אלון", "2026-11-22")
        self.assertFalse(eligibility["eligible"])
        self.assertFalse(eligibility["requires_coordinator_approval"])
        self.assertIn("גן שקד", eligibility["reason"])

        second_res = assign_substitute_to_shift("חן כהן", "גן אלון", "2026-11-22")
        self.assertIn("לא ניתן לשבץ", second_res)
        self.assertIn("גן שקד", second_res)

        alon_shift = self.store.get_shift("גן אלון", "2026-11-22")
        self.assertEqual(alon_shift["status"], "OPEN")
        self.assertIsNone(alon_shift["assigned_candidate"])

    def test_execute_tool_call_check_shift_eligibility_returns_json(self):
        raw_out = execute_tool_call(
            "check_shift_eligibility",
            json.dumps(
                {
                    "candidate_name": "חן כהן",
                    "garden_name": "גן שקד",
                    "shift_date": "2026-11-22",
                    "arrival_time": "08:45",
                },
                ensure_ascii=False,
            ),
        )
        parsed = json.loads(raw_out)
        self.assertFalse(parsed["eligible"])
        self.assertTrue(parsed["requires_coordinator_approval"])
        self.assertEqual(parsed["delay_minutes"], 45)

    @patch("source.dialogue_agent._get_llm_client")
    def test_system_prompt_references_eligibility_tool_without_hardcoded_threshold(self, mock_get_client):
        mock_resp = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        role="assistant",
                        content="תודה, אבדוק זכאות.",
                        tool_calls=None,
                    )
                )
            ],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_resp
        mock_get_client.return_value = mock_client

        ctx = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )
        generate_tool_aware_reply(ctx, "אוכל להגיע ב-08:45", stub_mode=False)

        messages = mock_client.chat.completions.create.call_args[1]["messages"]
        sys_prompt = messages[0]["content"]
        self.assertIn("check_shift_eligibility", sys_prompt)
        self.assertNotIn("30", sys_prompt)

    def test_dashboard_conditional_arrival_policy_enforcement(self):
        ctx = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

        # >30m delay (08:45) must NOT auto-assign and must inform coordinator approval required
        extracted_late = ExtractedConstraints(
            willingness="CONDITIONAL",
            arrival_time="08:45",
            notes="תגיע ב-08:45",
        )
        reply_late = _compose_bot_reply(
            ctx, "אגיע ב-08:45", extracted_late, stub_mode=True
        )
        self.assertIn("אישור רכזת", reply_late)
        self.assertEqual(
            self.store.get_shift("גן שקד", "2026-11-22")["status"], "OPEN"
        )

        # <=30m delay (08:20) passes deterministic policy and auto-assigns
        extracted_ok = ExtractedConstraints(
            willingness="CONDITIONAL",
            arrival_time="08:20",
            notes="תגיע ב-08:20",
        )
        reply_ok = _compose_bot_reply(
            ctx, "אגיע ב-08:20", extracted_ok, stub_mode=True
        )
        self.assertIn("שיבצתי", reply_ok)
        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["arrival_time"], "08:20")


if __name__ == "__main__":
    unittest.main()
```

## FILE: tests/test_dialogue_agent.py

```python
"""Unit tests for dialogue_agent, logprobs confidence scoring, context engineering, and LLM economics."""

import json
import math
import os
import unittest
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import MagicMock, patch

from pydantic import ValidationError

from source.models import (
    CandidateMatch,
    DialogueContext,
    ExtractedConstraints,
    ReplyExtractionSchema,
)
from source.dialogue_agent import (
    DialogueAgent,
    _clean_model_output,
    _enforce_deterministic_constraints,
    _extract_status_alternatives,
    _extract_status_confidence,
    _extract_token_usage,
    _parse_llm_constraints,
    _parse_pydantic_from_raw,
    _resolve_classifier_model,
    _resolve_outreach_model,
    confirm_arrival_dialogue,
    continue_conversation,
    generate_outreach_message,
)


class TestDialogueAgent(unittest.TestCase):
    """Test suite for dialogue agent LLM parameters, logprobs, constraints extraction, and economics."""

    def setUp(self):
        self.candidate = CandidateMatch(
            substitute_id=1,
            first_name="חן",
            last_name="כהן",
            city="ירושלים",
            neighborhood="רחביה",
            experience_years=5,
            certifications=["עזרה ראשונה"],
            distance_km=2.5,
            phone_number="050-1111111",
        )
        self.context = DialogueContext(
            candidate_name="חן כהן",
            garden_name="Gan Shaked",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

    def test_stub_mode_generate_outreach(self):
        """Test outreach message generation in stub mode."""
        msg = generate_outreach_message(
            candidate=self.candidate,
            garden_name="Gan Shaked",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
            stub_mode=True,
        )
        self.assertIn("חן", msg)
        self.assertIn("Gan Shaked", msg)
        self.assertIn("2026-11-22", msg)

    def test_stub_mode_confirm_arrival(self):
        """Test structured arrival confirmation in stub mode."""
        res = confirm_arrival_dialogue(
            context=self.context,
            candidate_reply="אני אגיע בזמן",
            stub_mode=True,
        )
        self.assertEqual(res.willingness, "CONFIRMED")
        self.assertIsNone(res.arrival_time)
        self.assertIsNone(res.confidence)
        self.assertIsNone(res.top_alternatives)

    def test_clean_model_output(self):
        """Test stripping of <think>...</think> blocks."""
        raw = "<think>Analyzing candidate reply...\nShe is asking for late arrival.</think>STATUS: CONDITIONAL\nARRIVAL: 08:30"
        cleaned = _clean_model_output(raw)
        self.assertNotIn("<think>", cleaned)
        self.assertNotIn("Analyzing", cleaned)
        self.assertTrue(cleaned.startswith("STATUS: CONDITIONAL"))

    def test_extract_status_confidence_none_cases(self):
        """Test graceful handling when logprobs or choice is None."""
        self.assertIsNone(_extract_status_confidence(None))

        choice_no_logprobs = SimpleNamespace(logprobs=None)
        self.assertIsNone(_extract_status_confidence(choice_no_logprobs))

        choice_empty_content = SimpleNamespace(
            logprobs=SimpleNamespace(content=[])
        )
        self.assertIsNone(_extract_status_confidence(choice_empty_content))

    def test_extract_status_confidence_high(self):
        """Test high confidence extraction (>= 0.85)."""
        # logprob -0.05 -> exp(-0.05) ~= 0.9512
        token_items = [
            SimpleNamespace(token="STATUS", logprob=-0.01),
            SimpleNamespace(token=":", logprob=-0.001),
            SimpleNamespace(token=" ", logprob=-0.001),
            SimpleNamespace(
                token="CONFIRMED",
                logprob=-0.0513,
                top_logprobs=[
                    SimpleNamespace(token="CONFIRMED", logprob=-0.0513),
                    SimpleNamespace(token="CONDITIONAL", logprob=-3.0),
                ],
            ),
            SimpleNamespace(token="\n", logprob=-0.001),
        ]
        choice = SimpleNamespace(
            logprobs=SimpleNamespace(content=token_items)
        )
        conf = _extract_status_confidence(choice)
        self.assertIsNotNone(conf)
        self.assertAlmostEqual(conf, 0.9500, places=3)
        self.assertGreaterEqual(conf, 0.85)

        alts = _extract_status_alternatives(choice)
        self.assertEqual(len(alts), 2)
        self.assertEqual(alts[0][0], "CONFIRMED")

    def test_extract_status_confidence_low_with_warning(self):
        """Test low confidence extraction (< 0.85) triggers coordinator warning note."""
        # logprob -0.3228 -> exp(-0.3228) ~= 0.7241
        token_items = [
            SimpleNamespace(token="STATUS", logprob=-0.01),
            SimpleNamespace(token=": ", logprob=-0.001),
            SimpleNamespace(
                token=" COND",
                logprob=-0.3228,
                top_logprobs=[
                    SimpleNamespace(token=" COND", logprob=-0.3228),
                    SimpleNamespace(token=" CONF", logprob=-1.45),
                    SimpleNamespace(token=" DECL", logprob=-3.20),
                ],
            ),
            SimpleNamespace(token="ITIONAL", logprob=-0.001),
        ]
        choice = SimpleNamespace(
            logprobs=SimpleNamespace(content=token_items)
        )
        conf = _extract_status_confidence(choice)
        self.assertIsNotNone(conf)
        self.assertAlmostEqual(conf, 0.7241, places=3)
        self.assertLess(conf, 0.85)

        alts = _extract_status_alternatives(choice)
        self.assertEqual(len(alts), 3)

        raw_output = "STATUS: CONDITIONAL\nARRIVAL: 08:30\nNOTES: אגיע ב-08:30"
        parsed = _parse_llm_constraints(
            raw_output=raw_output,
            confidence=conf,
            top_alternatives=alts,
        )
        self.assertEqual(parsed.willingness, "CONDITIONAL")
        self.assertEqual(parsed.arrival_time, "08:30")
        self.assertIn("[דורש בדיקת רכזת - ביטחון סיווג נמוך]", parsed.notes)
        self.assertEqual(parsed.confidence, conf)
        self.assertEqual(parsed.top_alternatives, alts)

    def test_high_confidence_no_warning(self):
        """Verify that high confidence (>= 0.85) does NOT append coordinator warning."""
        raw_output = "STATUS: CONFIRMED\nARRIVAL: NONE\nNOTES: מגיעה בזמן"
        parsed = _parse_llm_constraints(
            raw_output=raw_output,
            confidence=0.96,
        )
        self.assertEqual(parsed.willingness, "CONFIRMED")
        self.assertNotIn("[דורש בדיקת רכזת - ביטחון סיווג נמוך]", parsed.notes)

    def test_none_confidence_no_warning(self):
        """Verify that when confidence is None, warning is not appended."""
        raw_output = "STATUS: CONFIRMED\nARRIVAL: NONE\nNOTES: מגיעה בזמן"
        parsed = _parse_llm_constraints(
            raw_output=raw_output,
            confidence=None,
        )
        self.assertNotIn("[דורש בדיקת רכזת - ביטחון סיווג נמוך]", parsed.notes)

    def test_extracted_constraints_backward_compatibility(self):
        """Verify ExtractedConstraints default initialization without confidence."""
        ec = ExtractedConstraints()
        self.assertEqual(ec.willingness, "CONFIRMED")
        self.assertIsNone(ec.arrival_time)
        self.assertEqual(ec.notes, "Stub confirmation")
        self.assertIsNone(ec.confidence)
        self.assertIsNone(ec.top_alternatives)

    def test_dialogue_agent_class(self):
        """Test DialogueAgent interface with stub_mode."""
        agent = DialogueAgent(stub_mode=True)
        opening = agent.create_opening_message(
            self.candidate, "Gan Shaked", "2026-11-22", "08:00-14:00"
        )
        self.assertIn("Gan Shaked", opening)

        reply_res = agent.process_reply(self.context, "אגיע")
        self.assertEqual(reply_res.willingness, "CONFIRMED")

    @patch("source.dialogue_agent._get_llm_client")
    def test_context_engineering_outreach_message(self, mock_get_client):
        """Verify generate_outreach_message applies role separation, one-shot example, and JSON input."""
        mock_response = MagicMock()
        mock_response.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    content="היי חן, התפנה שיבוץ בגן שקד. נשמח לעזרתך!"
                )
            )
        ]
        mock_response.usage = SimpleNamespace(
            prompt_tokens=120,
            completion_tokens=35,
            prompt_tokens_details=SimpleNamespace(cached_tokens=50),
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response
        mock_get_client.return_value = mock_client

        result = generate_outreach_message(
            candidate=self.candidate,
            garden_name="Gan Shaked",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
            stub_mode=False,
        )

        mock_client.chat.completions.create.assert_called_once()
        call_kwargs = mock_client.chat.completions.create.call_args[1]

        self.assertEqual(call_kwargs["temperature"], 0.7)
        self.assertEqual(call_kwargs["max_tokens"], 150)

        messages = call_kwargs["messages"]
        self.assertEqual(len(messages), 4)

        # 1. System message
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("וואטסאפ", messages[0]["content"])
        self.assertIn("אל תמציא", messages[0]["content"])

        # 2. One-shot user example
        self.assertEqual(messages[1]["role"], "user")
        example_input = json.loads(messages[1]["content"])
        self.assertEqual(example_input["candidate_name"], "מיכל לוי")

        # 3. One-shot assistant example
        self.assertEqual(messages[2]["role"], "assistant")
        self.assertIn("מיכל", messages[2]["content"])

        # 4. Final user input with structured JSON and /no_think
        self.assertEqual(messages[3]["role"], "user")
        self.assertTrue(messages[3]["content"].endswith("/no_think"))
        json_payload = messages[3]["content"].replace("/no_think", "").strip()
        parsed_input = json.loads(json_payload)
        self.assertEqual(parsed_input["candidate_name"], "חן כהן")
        self.assertEqual(parsed_input["garden_name"], "Gan Shaked")
        self.assertEqual(parsed_input["shift_date"], "2026-11-22")
        self.assertEqual(parsed_input["shift_hours"], "08:00-14:00")

        self.assertEqual(result, "היי חן, התפנה שיבוץ בגן שקד. נשמח לעזרתך!")

    @patch("source.dialogue_agent._get_llm_client")
    def test_context_engineering_confirm_arrival(self, mock_get_client):
        """Verify confirm_arrival_dialogue uses client.chat.completions.parse with ReplyExtractionSchema."""
        mock_response = MagicMock()
        mock_response.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    parsed=ReplyExtractionSchema(
                        status="CONDITIONAL",
                        arrival_time="08:30",
                        notes="תגיע ב-08:30",
                    ),
                    content='{"status": "CONDITIONAL", "arrival_time": "08:30", "notes": "תגיע ב-08:30"}',
                ),
                logprobs=None,
            )
        ]
        mock_response.usage = SimpleNamespace(
            prompt_tokens=85,
            completion_tokens=22,
            prompt_tokens_details=SimpleNamespace(cached_tokens=40),
        )
        mock_client = MagicMock()
        mock_client.chat.completions.parse.return_value = mock_response
        mock_get_client.return_value = mock_client

        candidate_reply = "אולי אצליח להגיע ב-08:30 אם אמצא סידור לילד"
        result = confirm_arrival_dialogue(
            context=self.context,
            candidate_reply=candidate_reply,
            stub_mode=False,
        )

        mock_client.chat.completions.parse.assert_called_once()
        call_kwargs = mock_client.chat.completions.parse.call_args[1]

        self.assertEqual(call_kwargs["response_format"], ReplyExtractionSchema)
        self.assertEqual(call_kwargs["temperature"], 0.0)
        self.assertEqual(call_kwargs["seed"], 42)
        self.assertEqual(call_kwargs["max_tokens"], 80)
        self.assertTrue(call_kwargs["logprobs"])
        self.assertEqual(call_kwargs["top_logprobs"], 3)

        messages = call_kwargs["messages"]
        # System + 3 few-shot pairs (6 messages) + 1 runtime user message = 8 messages
        self.assertEqual(len(messages), 8)

        # 1. System message checks
        self.assertEqual(messages[0]["role"], "system")
        system_content = messages[0]["content"]
        expected_negative_constraint = (
            "Under no circumstances classify a reply as CONFIRMED if the candidate mentions arriving late, "
            "leaving early, or any condition/uncertainty (such as 'if', 'maybe', 'only at...'). "
            "Even if the candidate sounds enthusiastic, any time constraint or condition MUST be classified as CONDITIONAL."
        )
        self.assertIn(expected_negative_constraint, system_content)
        self.assertIn("עד 10 מילים", system_content)

        # 2. Few-shot pairs check (assistant replies must match ReplyExtractionSchema JSON)
        ex1_parsed = ReplyExtractionSchema.model_validate_json(messages[2]["content"])
        self.assertEqual(ex1_parsed.status, "CONFIRMED")
        self.assertIsNone(ex1_parsed.arrival_time)

        ex2_parsed = ReplyExtractionSchema.model_validate_json(messages[4]["content"])
        self.assertEqual(ex2_parsed.status, "CONDITIONAL")
        self.assertEqual(ex2_parsed.arrival_time, "08:30")

        ex3_parsed = ReplyExtractionSchema.model_validate_json(messages[6]["content"])
        self.assertEqual(ex3_parsed.status, "DECLINED")
        self.assertIsNone(ex3_parsed.arrival_time)

        # 3. Final runtime user prompt check
        self.assertEqual(messages[7]["role"], "user")
        self.assertTrue(messages[7]["content"].endswith("/no_think"))
        json_payload = messages[7]["content"].replace("/no_think", "").strip()
        runtime_data = json.loads(json_payload)
        self.assertEqual(runtime_data["candidate_name"], "חן כהן")
        self.assertEqual(runtime_data["garden_name"], "Gan Shaked")
        self.assertEqual(runtime_data["shift_date"], "2026-11-22")
        self.assertEqual(runtime_data["shift_hours"], "08:00-14:00")
        self.assertEqual(runtime_data["candidate_reply"], candidate_reply)

        self.assertEqual(result.willingness, "CONDITIONAL")
        self.assertEqual(result.arrival_time, "08:30")

    def test_extract_token_usage_full(self):
        """Test token usage extraction including cached tokens."""
        mock_resp = SimpleNamespace(
            usage=SimpleNamespace(
                prompt_tokens=150,
                completion_tokens=40,
                prompt_tokens_details=SimpleNamespace(cached_tokens=50),
            )
        )
        usage = _extract_token_usage(mock_resp)
        self.assertEqual(usage["prompt_tokens"], 150)
        self.assertEqual(usage["completion_tokens"], 40)
        self.assertEqual(usage["cached_tokens"], 50)
        self.assertEqual(usage["total_tokens"], 190)

    def test_extract_token_usage_none_and_missing_details(self):
        """Test token usage extraction handles missing usage or details gracefully."""
        # 1. response is None
        self.assertEqual(_extract_token_usage(None)["prompt_tokens"], 0)

        # 2. usage is None
        resp_no_usage = SimpleNamespace(usage=None)
        self.assertEqual(_extract_token_usage(resp_no_usage)["total_tokens"], 0)

        # 3. prompt_tokens_details is None (typical for local Ollama)
        resp_ollama = SimpleNamespace(
            usage=SimpleNamespace(
                prompt_tokens=100,
                completion_tokens=25,
                prompt_tokens_details=None,
            )
        )
        usage = _extract_token_usage(resp_ollama)
        self.assertEqual(usage["prompt_tokens"], 100)
        self.assertEqual(usage["completion_tokens"], 25)
        self.assertEqual(usage["cached_tokens"], 0)
        self.assertEqual(usage["total_tokens"], 125)

    @patch("source.dialogue_agent._get_llm_client")
    def test_dialogue_agent_usage_tracking_and_cost(self, mock_get_client):
        """Verify DialogueAgent tracks cumulative tokens, calls, and calculates estimated cost."""
        # First call: outreach
        resp1 = MagicMock()
        resp1.choices = [SimpleNamespace(message=SimpleNamespace(content="הודעה 1"))]
        resp1.usage = SimpleNamespace(
            prompt_tokens=140,
            completion_tokens=30,
            prompt_tokens_details=SimpleNamespace(cached_tokens=60),
        )

        # Second call: classification via parse
        resp2 = MagicMock()
        resp2.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    parsed=ReplyExtractionSchema(
                        status="CONFIRMED",
                        arrival_time=None,
                        notes="מגיעה בזמן",
                    ),
                    content='{"status": "CONFIRMED", "arrival_time": null, "notes": "מגיעה בזמן"}',
                ),
                logprobs=None,
            )
        ]
        resp2.usage = SimpleNamespace(
            prompt_tokens=100,
            completion_tokens=20,
            prompt_tokens_details=SimpleNamespace(cached_tokens=40),
        )

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = resp1
        mock_client.chat.completions.parse.return_value = resp2
        mock_get_client.return_value = mock_client

        agent = DialogueAgent(stub_mode=False)
        self.assertEqual(agent.total_calls, 0)
        self.assertEqual(agent.estimate_cost_usd(), 0.0)

        # Call 1
        agent.create_opening_message(self.candidate, "גן שקד", "2026-11-22", "08:00-14:00")
        self.assertEqual(agent.total_calls, 1)
        self.assertEqual(agent.total_prompt_tokens, 140)
        self.assertEqual(agent.total_completion_tokens, 30)
        self.assertEqual(agent.total_cached_tokens, 60)
        self.assertEqual(agent.last_call_usage["prompt_tokens"], 140)

        # Call 2
        agent.process_reply(self.context, "אגיע בזמן")
        self.assertEqual(agent.total_calls, 2)
        self.assertEqual(agent.total_prompt_tokens, 240)
        self.assertEqual(agent.total_completion_tokens, 50)
        self.assertEqual(agent.total_cached_tokens, 100)
        self.assertEqual(agent.last_call_usage["prompt_tokens"], 100)

        summary = agent.get_usage_summary()
        self.assertEqual(summary["total_calls"], 2)
        self.assertEqual(summary["total_prompt_tokens"], 240)
        self.assertEqual(summary["total_completion_tokens"], 50)
        self.assertEqual(summary["total_cached_tokens"], 100)
        self.assertEqual(summary["total_tokens"], 290)

        # Cost calculation check:
        # non_cached_prompt = 240 - 100 = 140
        # input_cost = (140 / 1e6) * 0.15 = 0.000021
        # cached_cost = (100 / 1e6) * 0.075 = 0.0000075
        # output_cost = (50 / 1e6) * 0.60 = 0.000030
        expected_cost = round(
            (140 / 1e6) * 0.15 + (100 / 1e6) * 0.075 + (50 / 1e6) * 0.60, 6
        )
        self.assertEqual(agent.estimate_cost_usd(), expected_cost)

    def test_dialogue_agent_stub_mode_usage(self):
        """Verify that stub_mode tracks calls and zero tokens without cost."""
        agent = DialogueAgent(stub_mode=True)
        agent.create_opening_message(self.candidate, "גן שקד", "2026-11-22", "08:00-14:00")
        agent.process_reply(self.context, "אגיע")

        summary = agent.get_usage_summary()
        self.assertEqual(summary["total_calls"], 2)
        self.assertEqual(summary["total_prompt_tokens"], 0)
        self.assertEqual(summary["total_completion_tokens"], 0)
        self.assertEqual(summary["total_cached_tokens"], 0)
        self.assertEqual(agent.estimate_cost_usd(), 0.0)

    @patch("source.dialogue_agent._get_llm_client")
    def test_task_specific_model_tiering(self, mock_get_client):
        """Verify model tiering environment variables and fallbacks."""
        mock_response = MagicMock()
        mock_response.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    parsed=ReplyExtractionSchema(status="CONFIRMED", arrival_time=None, notes="אישור"),
                    content='{"status": "CONFIRMED", "arrival_time": null, "notes": "אישור"}',
                ),
                logprobs=None,
            )
        ]
        mock_response.usage = None
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response
        mock_client.chat.completions.parse.return_value = mock_response
        mock_get_client.return_value = mock_client

        # 1. Fallback to base model when tiering env vars are not set
        with patch.dict(os.environ, {"OPENAI_MODEL": "base-model-test"}, clear=False):
            if "OPENAI_OUTREACH_MODEL" in os.environ:
                del os.environ["OPENAI_OUTREACH_MODEL"]
            if "OPENAI_CLASSIFIER_MODEL" in os.environ:
                del os.environ["OPENAI_CLASSIFIER_MODEL"]

            self.assertEqual(_resolve_outreach_model(), "base-model-test")
            self.assertEqual(_resolve_classifier_model(), "base-model-test")

            generate_outreach_message(self.candidate, "גן שקד", "2026-11-22", "08:00-14:00")
            call1_model = mock_client.chat.completions.create.call_args[1]["model"]
            self.assertEqual(call1_model, "base-model-test")

        # 2. Distinct model tiering for outreach vs classification
        with patch.dict(
            os.environ,
            {
                "OPENAI_MODEL": "base-model-test",
                "OPENAI_OUTREACH_MODEL": "strong-outreach-model",
                "OPENAI_CLASSIFIER_MODEL": "fast-classifier-model",
            },
            clear=False,
        ):
            self.assertEqual(_resolve_outreach_model(), "strong-outreach-model")
            self.assertEqual(_resolve_classifier_model(), "fast-classifier-model")

            generate_outreach_message(self.candidate, "גן שקד", "2026-11-22", "08:00-14:00")
            call2_model = mock_client.chat.completions.create.call_args[1]["model"]
            self.assertEqual(call2_model, "strong-outreach-model")

            confirm_arrival_dialogue(self.context, "אגיע בזמן")
            call3_model = mock_client.chat.completions.parse.call_args[1]["model"]
            self.assertEqual(call3_model, "fast-classifier-model")

    def test_pydantic_schema_validation(self):
        """Verify ReplyExtractionSchema validates allowed categories and rejects invalid ones."""
        # Allowed statuses
        for valid_status in ("CONFIRMED", "DECLINED", "CONDITIONAL"):
            schema = ReplyExtractionSchema(
                status=valid_status,
                arrival_time="08:30" if valid_status == "CONDITIONAL" else None,
                notes="תשובה תקינה",
            )
            self.assertEqual(schema.status, valid_status)

        # Invalid status should raise ValidationError
        with self.assertRaises(ValidationError):
            ReplyExtractionSchema(
                status="MAYBE",  # Not in Literal
                arrival_time=None,
                notes="אולי אגיע",
            )

    def test_logprobs_confidence_in_json(self):
        """Verify _extract_status_confidence and _extract_status_alternatives handle JSON-wrapped tokens."""
        # Tokens as generated in JSON structured output
        token_items = [
            SimpleNamespace(token='{\n  "status": "', logprob=-0.01),
            SimpleNamespace(
                token='CONFIRMED',
                logprob=-0.08,
                top_logprobs=[
                    SimpleNamespace(token='"CONFIRMED"', logprob=-0.08),
                    SimpleNamespace(token='"CONDITIONAL"', logprob=-2.7),
                    SimpleNamespace(token='"DECLINED"', logprob=-4.5),
                ],
            ),
            SimpleNamespace(token='",\n  "arrival_time": null\n}', logprob=-0.001),
        ]
        choice = SimpleNamespace(logprobs=SimpleNamespace(content=token_items))

        conf = _extract_status_confidence(choice)
        self.assertIsNotNone(conf)
        self.assertAlmostEqual(conf, round(math.exp(-0.08), 4), places=4)

        alts = _extract_status_alternatives(choice)
        self.assertEqual(len(alts), 3)
        self.assertEqual(alts[0][0], "CONFIRMED")
        self.assertEqual(alts[1][0], "CONDITIONAL")
        self.assertEqual(alts[2][0], "DECLINED")

    @patch("source.dialogue_agent._get_llm_client")
    def test_confirm_arrival_fallback_to_create(self, mock_get_client):
        """Verify graceful fallback to client.chat.completions.create if .parse raises an error."""
        mock_response = MagicMock()
        mock_response.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    content='{"status": "CONDITIONAL", "arrival_time": "08:30", "notes": "הסייעת תגיע ב-08:30"}'
                ),
                logprobs=None,
            )
        ]
        mock_response.usage = SimpleNamespace(
            prompt_tokens=90,
            completion_tokens=25,
            prompt_tokens_details=None,
        )

        mock_client = MagicMock()
        # Simulate local Ollama or unsupported server raising on parse
        mock_client.chat.completions.parse.side_effect = Exception("Ollama endpoint does not support structured outputs")
        mock_client.chat.completions.create.return_value = mock_response
        mock_get_client.return_value = mock_client

        result = confirm_arrival_dialogue(
            context=self.context,
            candidate_reply="אגיע ב-08:30",
            stub_mode=False,
        )

        # Both parse and create should have been invoked (attempted parse, fell back to create)
        mock_client.chat.completions.parse.assert_called_once()
        mock_client.chat.completions.create.assert_called_once()

        self.assertEqual(result.willingness, "CONDITIONAL")
        self.assertEqual(result.arrival_time, "08:30")
        self.assertIn("08:30", result.notes)

    def test_enforce_deterministic_constraints_override_confirmed_with_arrival_time(self):
        """Verify _enforce_deterministic_constraints overrides CONFIRMED + '8:30' into CONDITIONAL + '08:30'."""
        # Case 1: CONFIRMED with late arrival time "8:30" must be overridden to CONDITIONAL and "08:30"
        c1 = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time="8:30",
            notes="הסייעת אישרה אך מגיעה ב-8:30",
        )
        res1 = _enforce_deterministic_constraints(c1)
        self.assertEqual(res1.willingness, "CONDITIONAL")
        self.assertEqual(res1.arrival_time, "08:30")

        # Case 2: CONFIRMED with normalized late arrival time "09:15"
        c2 = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time="09:15",
            notes="מגיעה ב-09:15",
        )
        res2 = _enforce_deterministic_constraints(c2)
        self.assertEqual(res2.willingness, "CONDITIONAL")
        self.assertEqual(res2.arrival_time, "09:15")

        # Case 3: CONFIRMED without arrival_time remains CONFIRMED
        c3 = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="אישרה הגעה מלאה",
        )
        res3 = _enforce_deterministic_constraints(c3)
        self.assertEqual(res3.willingness, "CONFIRMED")
        self.assertIsNone(res3.arrival_time)

    def test_enforce_deterministic_constraints_sanitize_invalid_arrival_time(self):
        """Verify invalid/out-of-range arrival_time strings are sanitized to None."""
        invalid_cases = ["NONE", "invalid", "25:00", "08:65", "noon", "8-30", ""]
        for bad_time in invalid_cases:
            c = ExtractedConstraints(
                willingness="CONFIRMED",
                arrival_time=bad_time,
                notes="תשובה עם שעה לא תקינה",
            )
            res = _enforce_deterministic_constraints(c)
            self.assertIsNone(
                res.arrival_time,
                f"Expected arrival_time to be None for input '{bad_time}'",
            )
            # Since arrival_time is None, CONFIRMED is preserved
            self.assertEqual(res.willingness, "CONFIRMED")

    @patch("source.dialogue_agent._get_llm_client")
    def test_continue_conversation_grounding_constraint(self, mock_get_client):
        """Verify continue_conversation injects anti-hallucination grounding constraint in system prompt."""
        mock_response = MagicMock()
        mock_response.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    content="היי חן, לגבי חניה אבדוק מול הרכזת ואחזור אלייך."
                )
            )
        ]
        mock_response.usage = SimpleNamespace(
            prompt_tokens=110,
            completion_tokens=20,
            prompt_tokens_details=None,
        )

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response
        mock_get_client.return_value = mock_client

        reply = continue_conversation(
            context=self.context,
            candidate_message="יש חניה צמודה לגן?",
            stub_mode=False,
        )

        self.assertIn("חניה", reply)
        mock_client.chat.completions.create.assert_called_once()
        call_kwargs = mock_client.chat.completions.create.call_args[1]
        messages = call_kwargs["messages"]

        system_message = messages[0]
        self.assertEqual(system_message["role"], "system")
        system_content = system_message["content"]

        expected_grounding = (
            "Answer ONLY using facts explicitly provided in the shift context. "
            "Never invent or guess missing details (such as parking, pay rates, or gate codes). "
            "If the substitute asks about something not in the context, politely state in Hebrew "
            "that you will check with the coordinator and get back to her."
        )
        self.assertIn(expected_grounding, system_content)

    def test_dialogue_agent_continue_conversation_stub_mode(self):
        """Verify DialogueAgent.continue_conversation in stub mode operates deterministically and records usage."""
        agent = DialogueAgent(stub_mode=True)
        self.assertEqual(agent.total_calls, 0)

        reply = agent.continue_conversation(
            context=self.context,
            candidate_message="מה הכתובת המדויקת של הגן?",
        )

        self.assertIn("חן כהן", reply)
        self.assertIn("Gan Shaked", reply)
        self.assertIn("אבדוק עם הרכזת", reply)
        self.assertEqual(agent.total_calls, 1)
        self.assertEqual(agent.get_usage_summary()["total_calls"], 1)


if __name__ == "__main__":
    unittest.main()
```
