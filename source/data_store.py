"""Structured live data store for kindergartens, substitutes, shifts, and coordinator escalations.

Provides an in-memory and optional JSON-backed store used by deterministic
application-layer tools (Module 4 - Part A) before wiring them to the LLM API.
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
    """In-memory and optional JSON-backed store for kindergartens, substitutes, shifts, and escalations."""

    def __init__(self, json_path: Optional[str] = None, auto_load: bool = True) -> None:
        self.json_path: Optional[str] = json_path
        self._kindergartens: Dict[str, Dict[str, Any]] = {}
        self._substitutes: List[Dict[str, Any]] = []
        self._shifts: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self._escalations: List[Dict[str, Any]] = []
        self._ticket_counter: int = 0

        if json_path and auto_load and os.path.exists(json_path):
            self.load_from_json(json_path)
        else:
            self.reset()

    def reset(self) -> None:
        """Reset all kindergartens, substitutes, shifts, and escalations to initial defaults."""
        self._kindergartens = copy.deepcopy(DEFAULT_KINDERGARTENS)
        self._substitutes = copy.deepcopy(DEFAULT_SUBSTITUTES)
        self._shifts = {}
        for shift in DEFAULT_SHIFTS:
            key = (shift["garden_name"], shift["shift_date"])
            self._shifts[key] = copy.deepcopy(shift)
        self._escalations = []
        self._ticket_counter = 0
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
        }
        with open(target_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)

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

        max_seq = self._max_ticket_sequence(self._escalations)
        stored_counter = int(payload.get("ticket_counter", 0))
        self._ticket_counter = max(stored_counter, max_seq)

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
        canonical_garden = self.resolve_garden_name(garden_name)
        clean_date = (shift_date or "").strip()
        record = self._shifts.get((canonical_garden, clean_date))
        if record is None:
            return None
        return copy.deepcopy(record)

    def list_shifts(self) -> List[Dict[str, Any]]:
        """Return copies of all shift records in the store."""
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

    def create_escalation(
        self,
        candidate_name: str,
        garden_name: str,
        shift_date: str,
        question: str,
    ) -> Dict[str, Any]:
        """Record a new coordinator escalation and return the created ticket."""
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