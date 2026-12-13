"""Structured live data store for kindergartens, substitutes, absences, shifts, and escalations.

Provides an in-memory and optional JSON-backed store shared across the
coordinator app (MVP Stage 2) and developer dashboard.
Compatible with Python 3.8+.
"""

import copy
import datetime
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple


GARDEN_ALIASES: Dict[str, str] = {
    "gan shaked": "גן שקד",
    "גן שקד": "גן שקד",
    "gan rimon": "גן רימון",
    "גן רימון": "גן רימון",
    "gan alon": "גן אלון",
    "גן אלון": "גן אלון",
}


DEFAULT_GARDEN_HOURS: Dict[str, Tuple[str, str]] = {
    "גן שקד": ("08:00", "14:00"),
    "גן רימון": ("07:30", "13:30"),
    "גן אלון": ("08:00", "13:30"),
}


DEFAULT_SUBSTITUTES: List[Dict[str, Any]] = [
    {
        "substitute_id": 1,
        "first_name": "חן",
        "last_name": "כהן",
        "full_name": "חן כהן",
        "city": "ירושלים",
        "neighborhood": "רחביה",
        "experience_years": 5,
        "certifications": ["עזרה ראשונה", "חינוך מיוחד"],
        "phone_number": "050-1111111",
    },
    {
        "substitute_id": 2,
        "first_name": "מיכל",
        "last_name": "לוי",
        "full_name": "מיכל לוי",
        "city": "ירושלים",
        "neighborhood": "תלפיות",
        "experience_years": 4,
        "certifications": ["עזרה ראשונה"],
        "phone_number": "050-2222222",
    },
    {
        "substitute_id": 3,
        "first_name": "שרה",
        "last_name": "לוי",
        "full_name": "שרה לוי",
        "city": "ירושלים",
        "neighborhood": "בית הכרם",
        "experience_years": 3,
        "certifications": ["עזרה ראשונה"],
        "phone_number": "050-3333333",
    },
    {
        "substitute_id": 4,
        "first_name": "רחל",
        "last_name": "כהן",
        "full_name": "רחל כהן",
        "city": "ירושלים",
        "neighborhood": "קטמון",
        "experience_years": 6,
        "certifications": ["עזרה ראשונה", "גיל הרך"],
        "phone_number": "050-4444444",
    },
    {
        "substitute_id": 5,
        "first_name": "נועה",
        "last_name": "ישראלי",
        "full_name": "נועה ישראלי",
        "city": "ירושלים",
        "neighborhood": "בקעה",
        "experience_years": 2,
        "certifications": [],
        "phone_number": "050-5555555",
    },
    {
        "substitute_id": 6,
        "first_name": "מאיה",
        "last_name": "אברהם",
        "full_name": "מאיה אברהם",
        "city": "ירושלים",
        "neighborhood": "גילה",
        "experience_years": 4,
        "certifications": ["עזרה ראשונה"],
        "phone_number": "050-6666666",
    },
    {
        "substitute_id": 7,
        "first_name": "יעל",
        "last_name": "גולן",
        "full_name": "יעל גולן",
        "city": "ירושלים",
        "neighborhood": "רמות",
        "experience_years": 7,
        "certifications": ["עזרה ראשונה", "חינוך מיוחד"],
        "phone_number": "050-7777777",
    },
]


DEFAULT_KINDERGARTENS: Dict[str, Dict[str, Any]] = {
    "גן שקד": {
        "address": "רחוב הזית 12, רחביה, ירושלים",
        "parking_info": "חניה חינם ברחוב הסמוך (כחול-לבן לתושבי האזור, חניון ציבורי במרחק 3 דקות הליכה)",
        "staff_members": ["רונית לוי (גננת)", "דנה אברהם (סייעת קבועה)"],
        "hourly_rate": 55.0,
        "special_notes": "גן שילוב עם 22 ילדים בגילאי 4-5. יש ילד עם אלרגיה לבוטנים - נדרשת הקפדה על סביבה נקייה מבוטנים.",
    },
    "גן רימון": {
        "address": "דרך חברון 45, תלפיות, ירושלים",
        "parking_info": "חניון עירוני צמוד לשער הגן (ללא עלות לצוות)",
        "staff_members": ["מירי כץ (גננת)", "אורית שמעוני (סייעת קבועה)"],
        "hourly_rate": 58.0,
        "special_notes": "כניסה מהשער האחורי ליד גינת המשחקים. ארוחת בוקר משותפת בשעה 09:00.",
    },
    "גן אלון": {
        "address": "שדרות הרצל 18, בית הכרם, ירושלים",
        "parking_info": "אין חניה צמודה; מומלץ להגיע בתחבורה ציבורית (תחנת רכבת קלה במרחק 4 דקות)",
        "staff_members": ["יעל מזרחי (גננת)", "תמר ביטון (סייעת קבועה)"],
        "hourly_rate": 52.0,
        "special_notes": "גן חובה (גילאי 5-6), חוג מוזיקה בימי שלישי.",
    },
}


DEFAULT_SHIFTS: List[Dict[str, Any]] = [
    {
        "garden_name": "גן שקד",
        "shift_date": "2026-11-22",
        "shift_hours": "08:00-14:00",
        "status": "OPEN",
        "assigned_candidate": None,
        "arrival_time": None,
    },
    {
        "garden_name": "גן שקד",
        "shift_date": "2026-11-23",
        "shift_hours": "08:00-14:00",
        "status": "OPEN",
        "assigned_candidate": None,
        "arrival_time": None,
    },
    {
        "garden_name": "גן שקד",
        "shift_date": "2026-12-01",
        "shift_hours": "08:00-14:00",
        "status": "OPEN",
        "assigned_candidate": None,
        "arrival_time": None,
    },
    {
        "garden_name": "גן רימון",
        "shift_date": "2026-11-22",
        "shift_hours": "07:30-13:30",
        "status": "ASSIGNED",
        "assigned_candidate": "מיכל לוי",
        "arrival_time": "07:30",
    },
    {
        "garden_name": "גן רימון",
        "shift_date": "2026-11-24",
        "shift_hours": "07:30-13:30",
        "status": "OPEN",
        "assigned_candidate": None,
        "arrival_time": None,
    },
    {
        "garden_name": "גן אלון",
        "shift_date": "2026-11-22",
        "shift_hours": "08:00-13:30",
        "status": "OPEN",
        "assigned_candidate": None,
        "arrival_time": None,
    },
]


class LiveDataStore:
    """In-memory and optional JSON-backed store for kindergartens, substitutes, absences, shifts, and escalations."""

    def __init__(self, json_path: Optional[str] = None, auto_load: bool = True) -> None:
        self.json_path: Optional[str] = json_path
        self._last_mtime: Optional[float] = None
        self._kindergartens: Dict[str, Dict[str, Any]] = {}
        self._substitutes: List[Dict[str, Any]] = []
        self._shifts: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self._escalations: List[Dict[str, Any]] = []
        self._ticket_counter: int = 0
        self._absences: List[Dict[str, Any]] = []
        self._absence_counter: int = 0
        self._notifications: List[Dict[str, Any]] = []
        self._notification_counter: int = 0

        if json_path and auto_load and os.path.exists(json_path):
            self.load_from_json(json_path)
        else:
            self.reset()

    def reload_if_changed(self) -> None:
        """Reload state from JSON if another local process updated the file."""
        if not self.json_path or not os.path.exists(self.json_path):
            return
        try:
            mtime = os.path.getmtime(self.json_path)
            if self._last_mtime is None or mtime > self._last_mtime:
                self.load_from_json(self.json_path)
        except OSError:
            pass

    def reset(self) -> None:
        """Reset all kindergartens, substitutes, absences, shifts, and escalations to initial defaults."""
        self._kindergartens = copy.deepcopy(DEFAULT_KINDERGARTENS)
        self._substitutes = copy.deepcopy(DEFAULT_SUBSTITUTES)
        self._shifts = {}
        for shift in DEFAULT_SHIFTS:
            key = (shift["garden_name"], shift["shift_date"])
            self._shifts[key] = copy.deepcopy(shift)
        self._escalations = []
        self._ticket_counter = 0
        self._absences = []
        self._absence_counter = 0
        self._notifications = []
        self._notification_counter = 0
        self._persist_if_configured()

    def _persist_if_configured(self) -> None:
        """Persist current state to disk if a JSON file path is configured."""
        if self.json_path:
            self.save_to_json(self.json_path)

    def save_to_json(self, path: Optional[str] = None) -> None:
        """Serialize the current store state to a UTF-8 JSON file."""
        target_path = path or self.json_path
        if not target_path:
            raise ValueError("No JSON path specified for saving LiveDataStore.")

        parent_dir = os.path.dirname(os.path.abspath(target_path))
        if parent_dir and not os.path.exists(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)

        payload = {
            "kindergartens": self._kindergartens,
            "substitutes": self._substitutes,
            "shifts": list(self._shifts.values()),
            "escalations": self._escalations,
            "ticket_counter": self._ticket_counter,
            "absences": self._absences,
            "absence_counter": self._absence_counter,
            "notifications": self._notifications,
            "notification_counter": self._notification_counter,
        }
        with open(target_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        try:
            self._last_mtime = os.path.getmtime(target_path)
        except OSError:
            pass

    def load_from_json(self, path: Optional[str] = None) -> None:
        """Load store state from a UTF-8 JSON file."""
        target_path = path or self.json_path
        if not target_path:
            raise ValueError("No JSON path specified for loading LiveDataStore.")
        if not os.path.exists(target_path):
            raise FileNotFoundError(f"Data store JSON file not found: {target_path}")

        with open(target_path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)

        self._kindergartens = copy.deepcopy(payload.get("kindergartens", {}))
        self._substitutes = copy.deepcopy(payload.get("substitutes", DEFAULT_SUBSTITUTES))
        self._shifts = {}
        for shift in payload.get("shifts", []):
            key = (shift["garden_name"], shift["shift_date"])
            self._shifts[key] = copy.deepcopy(shift)
        self._escalations = copy.deepcopy(payload.get("escalations", []))
        self._absences = copy.deepcopy(payload.get("absences", []))
        self._notifications = copy.deepcopy(payload.get("notifications", []))

        max_seq = self._max_ticket_sequence(self._escalations)
        stored_counter = int(payload.get("ticket_counter", 0))
        self._ticket_counter = max(stored_counter, max_seq)

        max_abs = max([int(a.get("absence_id", 0)) for a in self._absences] + [0])
        self._absence_counter = max(int(payload.get("absence_counter", 0)), max_abs)

        max_notif = self._max_ticket_sequence(
            [{"ticket_id": n.get("notification_id", "")} for n in self._notifications]
        )
        self._notification_counter = max(int(payload.get("notification_counter", 0)), max_notif)
        try:
            self._last_mtime = os.path.getmtime(target_path)
        except OSError:
            pass

    @staticmethod
    def _max_ticket_sequence(escalations: List[Dict[str, Any]]) -> int:
        """Return the highest numeric ticket suffix among loaded escalations."""
        max_num = 0
        for item in escalations:
            ticket_id = str(item.get("ticket_id", ""))
            match = re.search(r"(\d+)$", ticket_id)
            if match:
                max_num = max(max_num, int(match.group(1)))
        return max_num

    def list_substitutes(self) -> List[Dict[str, Any]]:
        """Return copies of all registered substitute candidates."""
        return copy.deepcopy(self._substitutes)

    def get_substitute(self, candidate_name: str) -> Optional[Dict[str, Any]]:
        """Retrieve a substitute record by full name, or None if not found."""
        cleaned = (candidate_name or "").strip()
        if not cleaned:
            return None
        for sub in self._substitutes:
            full = sub.get("full_name") or f"{sub.get('first_name', '')} {sub.get('last_name', '')}".strip()
            if full == cleaned:
                return copy.deepcopy(sub)
        return None

    def resolve_garden_name(self, garden_name: str) -> str:
        """Normalize garden names and map known aliases to canonical Hebrew names."""
        cleaned = (garden_name or "").strip()
        if not cleaned:
            return ""
        if cleaned in self._kindergartens:
            return cleaned
        alias = GARDEN_ALIASES.get(cleaned.lower())
        if alias and alias in self._kindergartens:
            return alias
        return cleaned

    def get_garden(self, garden_name: str) -> Optional[Dict[str, Any]]:
        """Retrieve a kindergarten record by name, or None if not found."""
        canonical = self.resolve_garden_name(garden_name)
        record = self._kindergartens.get(canonical)
        if record is None:
            return None
        result = copy.deepcopy(record)
        result["garden_name"] = canonical
        return result

    def list_gardens(self) -> List[str]:
        """Return all registered kindergarten names."""
        return list(self._kindergartens.keys())

    def get_shift(self, garden_name: str, shift_date: str) -> Optional[Dict[str, Any]]:
        """Retrieve a shift record by kindergarten name and date, or None if absent."""
        self.reload_if_changed()
        canonical_garden = self.resolve_garden_name(garden_name)
        clean_date = (shift_date or "").strip()
        record = self._shifts.get((canonical_garden, clean_date))
        if record is None:
            return None
        return copy.deepcopy(record)

    def list_shifts(self) -> List[Dict[str, Any]]:
        """Return copies of all shift records in the store."""
        self.reload_if_changed()
        return [copy.deepcopy(shift) for shift in self._shifts.values()]

    def add_shift(
        self,
        garden_name: str,
        shift_date: str,
        shift_hours: str,
        status: str = "OPEN",
        assigned_candidate: Optional[str] = None,
        arrival_time: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Add or replace a shift record in the store."""
        self.reload_if_changed()
        canonical_garden = self.resolve_garden_name(garden_name)
        clean_date = (shift_date or "").strip()
        if status not in ("OPEN", "ASSIGNED"):
            raise ValueError(f"Invalid shift status: {status!r}")
        record: Dict[str, Any] = {
            "garden_name": canonical_garden,
            "shift_date": clean_date,
            "shift_hours": shift_hours.strip(),
            "status": status,
            "assigned_candidate": assigned_candidate,
            "arrival_time": arrival_time,
        }
        self._shifts[(canonical_garden, clean_date)] = record
        self._persist_if_configured()
        return copy.deepcopy(record)

    def assign_shift(
        self,
        garden_name: str,
        shift_date: str,
        candidate_name: str,
        arrival_time: Optional[str] = None,
    ) -> Tuple[bool, Dict[str, Any]]:
        """Attempt to assign a candidate to an open shift without double-booking."""
        self.reload_if_changed()
        canonical_garden = self.resolve_garden_name(garden_name)
        clean_date = (shift_date or "").strip()
        key = (canonical_garden, clean_date)
        shift = self._shifts.get(key)
        if shift is None:
            raise KeyError(f"Shift not found for {canonical_garden} on {clean_date}")

        if shift["status"] == "ASSIGNED":
            return False, copy.deepcopy(shift)

        shift["status"] = "ASSIGNED"
        shift["assigned_candidate"] = candidate_name.strip()
        shift["arrival_time"] = arrival_time
        self._persist_if_configured()
        return True, copy.deepcopy(shift)

    # ------------------------------------------------------------------
    # Coordinator Absence Reporting & Closure Notifications (MVP Stage 2)
    # ------------------------------------------------------------------

    def create_absence_request(
        self,
        garden_name: str,
        shift_date: str,
        start_time: str,
        end_time: str,
        absent_staff_member: str = "",
        notes: str = "",
        requirements: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Open a new sudden-absence call and ensure a matching OPEN shift exists.

        Does NOT send any WhatsApp messages automatically; the request remains
        in OPEN status awaiting Stage 3 candidate ranking.
        """
        self.reload_if_changed()
        canonical_garden = self.resolve_garden_name(garden_name)
        if self.get_garden(canonical_garden) is None:
            raise ValueError(f"הגן '{garden_name}' לא נמצא במערכת.")

        clean_date = (shift_date or "").strip()
        try:
            datetime.date.fromisoformat(clean_date)
        except ValueError as exc:
            raise ValueError("פורמט תאריך לא תקין. יש להזין תאריך בפורמט YYYY-MM-DD.") from exc

        clean_start = (start_time or "").strip()
        clean_end = (end_time or "").strip()
        time_re = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
        m_start = time_re.match(clean_start)
        m_end = time_re.match(clean_end)
        if not m_start or not m_end:
            raise ValueError("פורמט שעות לא תקין. יש להזין שעות בפורמט HH:MM.")

        norm_start = f"{int(m_start.group(1)):02d}:{m_start.group(2)}"
        norm_end = f"{int(m_end.group(1)):02d}:{m_end.group(2)}"
        if norm_start >= norm_end:
            raise ValueError("שעת הסיום חייבת להיות מאוחרת משעת ההתחלה.")

        for existing in self._absences:
            if (
                existing["garden_name"] == canonical_garden
                and existing["date"] == clean_date
                and existing["status"] in ("OPEN", "IN_PROGRESS")
            ):
                raise ValueError(
                    f"כבר קיימת קריאת היעדרות פתוחה ({existing['ticket_code']}) "
                    f"עבור {canonical_garden} בתאריך {clean_date}."
                )

        existing_shift = self._shifts.get((canonical_garden, clean_date))
        if existing_shift and existing_shift.get("status") == "ASSIGNED":
            holder = existing_shift.get("assigned_candidate") or "מחליפה"
            raise ValueError(
                f"המשמרת ב{canonical_garden} בתאריך {clean_date} כבר מאוישת על ידי {holder}."
            )

        self._absence_counter += 1
        absence_id = self._absence_counter
        ticket_code = f"ABS-{absence_id:04d}"
        shift_hours = f"{norm_start}-{norm_end}"

        self._shifts[(canonical_garden, clean_date)] = {
            "garden_name": canonical_garden,
            "shift_date": clean_date,
            "shift_hours": shift_hours,
            "status": "OPEN",
            "assigned_candidate": None,
            "arrival_time": None,
        }

        record: Dict[str, Any] = {
            "absence_id": absence_id,
            "ticket_code": ticket_code,
            "garden_name": canonical_garden,
            "date": clean_date,
            "start_time": norm_start,
            "end_time": norm_end,
            "shift_hours": shift_hours,
            "absent_staff_member": (absent_staff_member or "").strip(),
            "notes": (notes or "").strip(),
            "requirements": list(requirements or []),
            "status": "OPEN",
            "assigned_substitute_id": None,
            "assigned_candidate_name": None,
            "arrival_time": None,
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        self._absences.append(record)
        self._persist_if_configured()
        return copy.deepcopy(record)

    def list_absence_requests(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return copies of all absence requests (newest first)."""
        self.reload_if_changed()
        items = self._absences
        if status:
            items = [a for a in items if a.get("status") == status]
        return [copy.deepcopy(a) for a in reversed(items)]

    def update_absence_status(
        self,
        garden_name: str,
        shift_date: str,
        status: str,
        assigned_candidate: Optional[str] = None,
        arrival_time: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Update the matching absence request status and emit a coordinator alert when filled."""
        self.reload_if_changed()
        canonical_garden = self.resolve_garden_name(garden_name)
        clean_date = (shift_date or "").strip()

        target: Optional[Dict[str, Any]] = None
        for item in reversed(self._absences):
            if (
                item["garden_name"] == canonical_garden
                and item["date"] == clean_date
                and item["status"] in ("OPEN", "IN_PROGRESS")
            ):
                target = item
                break

        if target is None:
            return None

        target["status"] = status
        if assigned_candidate:
            target["assigned_candidate_name"] = assigned_candidate.strip()
            sub = self.get_substitute(assigned_candidate)
            if sub and sub.get("substitute_id") is not None:
                target["assigned_substitute_id"] = int(sub["substitute_id"])
        if arrival_time is not None:
            target["arrival_time"] = arrival_time

        if status == "FILLED" and assigned_candidate:
            self._notification_counter += 1
            notif_id = f"NOTIF-{self._notification_counter:04d}"
            arr_text = f", שעת הגעה: {arrival_time}" if arrival_time else " (הגעה בזמן)"
            self._notifications.append(
                {
                    "notification_id": notif_id,
                    "absence_code": target["ticket_code"],
                    "title": f"השיבוץ נסגר ({target['ticket_code']}): {canonical_garden}",
                    "message": (
                        f"הסייעת {assigned_candidate.strip()} שובצה למשמרת ב{canonical_garden} "
                        f"בתאריך {clean_date} ({target['shift_hours']}){arr_text}."
                    ),
                    "garden_name": canonical_garden,
                    "shift_date": clean_date,
                    "candidate_name": assigned_candidate.strip(),
                    "arrival_time": arrival_time,
                    "is_read": False,
                    "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
                }
            )

        self._persist_if_configured()
        return copy.deepcopy(target)

    def list_notifications(self, unread_only: bool = False) -> List[Dict[str, Any]]:
        """Return coordinator closure notifications (newest first)."""
        self.reload_if_changed()
        items = self._notifications
        if unread_only:
            items = [n for n in items if not n.get("is_read", False)]
        return [copy.deepcopy(n) for n in reversed(items)]

    def mark_notifications_read(self) -> None:
        """Mark all coordinator notifications as read."""
        self.reload_if_changed()
        for n in self._notifications:
            n["is_read"] = True
        self._persist_if_configured()

    def create_escalation(
        self,
        candidate_name: str,
        garden_name: str,
        shift_date: str,
        question: str,
    ) -> Dict[str, Any]:
        """Record a new coordinator escalation and return the created ticket."""
        self.reload_if_changed()
        self._ticket_counter += 1
        ticket_id = f"ESC-{self._ticket_counter:04d}"
        canonical_garden = self.resolve_garden_name(garden_name)
        record: Dict[str, Any] = {
            "ticket_id": ticket_id,
            "candidate_name": (candidate_name or "").strip(),
            "garden_name": canonical_garden,
            "shift_date": (shift_date or "").strip(),
            "question": (question or "").strip(),
            "status": "OPEN",
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        self._escalations.append(record)
        self._persist_if_configured()
        return copy.deepcopy(record)

    def list_escalations(self) -> List[Dict[str, Any]]:
        """Return copies of all logged coordinator escalations."""
        self.reload_if_changed()
        return [copy.deepcopy(item) for item in self._escalations]


_default_store: Optional[LiveDataStore] = None


def get_default_store() -> LiveDataStore:
    """Return the process-wide default LiveDataStore instance."""
    global _default_store
    if _default_store is None:
        _default_store = LiveDataStore()
    return _default_store


def set_default_store(store: LiveDataStore) -> None:
    """Replace the process-wide default LiveDataStore (useful for tests or JSON paths)."""
    global _default_store
    _default_store = store


def reset_default_store() -> LiveDataStore:
    """Reset the default LiveDataStore to initial sample data and return it."""
    store = get_default_store()
    store.reset()
    return store