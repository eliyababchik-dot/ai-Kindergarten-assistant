"""Structured live data store for kindergartens, substitutes, distances, absences, shifts, outreach threads, and escalations.

Provides an in-memory and optional JSON-backed store shared across the
coordinator app, automatic Stage 3 ranking engine, and WhatsApp outreach pipeline.
Compatible with Python 3.8+.
"""

import copy
import datetime
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from source.database import DatabaseGateway
    from source.models import AbsenceRequest, GardenDistance, Substitute
except ImportError:
    from .database import DatabaseGateway
    from .models import AbsenceRequest, GardenDistance, Substitute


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
        "age": 29,
        "experience_years": 5,
        "certifications": ["עזרה ראשונה", "חינוך מיוחד"],
        "phone_number": "050-1111111",
        "available_days": ["ראשון", "שני", "שלישי", "רביעי", "חמישי"],
        "available_start": "07:30",
        "available_end": "15:00",
    },
    {
        "substitute_id": 2,
        "first_name": "מיכל",
        "last_name": "לוי",
        "full_name": "מיכל לוי",
        "city": "ירושלים",
        "neighborhood": "תלפיות",
        "age": 27,
        "experience_years": 4,
        "certifications": ["עזרה ראשונה"],
        "phone_number": "050-2222222",
        "available_days": ["ראשון", "שני", "רביעי", "חמישי"],
        "available_start": "07:30",
        "available_end": "14:30",
    },
    {
        "substitute_id": 3,
        "first_name": "שרה",
        "last_name": "לוי",
        "full_name": "שרה לוי",
        "city": "ירושלים",
        "neighborhood": "בית הכרם",
        "age": 25,
        "experience_years": 3,
        "certifications": ["עזרה ראשונה"],
        "phone_number": "050-3333333",
        "available_days": ["ראשון", "שלישי", "רביעי", "שישי"],
        "available_start": "07:30",
        "available_end": "14:00",
    },
    {
        "substitute_id": 4,
        "first_name": "רחל",
        "last_name": "כהן",
        "full_name": "רחל כהן",
        "city": "ירושלים",
        "neighborhood": "קטמון",
        "age": 33,
        "experience_years": 6,
        "certifications": ["עזרה ראשונה", "גיל הרך"],
        "phone_number": "050-4444444",
        "available_days": ["ראשון", "שני", "שלישי", "חמישי"],
        "available_start": "07:30",
        "available_end": "15:00",
    },
    {
        "substitute_id": 5,
        "first_name": "נועה",
        "last_name": "ישראלי",
        "full_name": "נועה ישראלי",
        "city": "ירושלים",
        "neighborhood": "בקעה",
        "age": 23,
        "experience_years": 2,
        "certifications": [],
        "phone_number": "050-5555555",
        "available_days": ["שני", "חמישי", "שישי"],
        "available_start": "08:00",
        "available_end": "14:00",
    },
    {
        "substitute_id": 6,
        "first_name": "מאיה",
        "last_name": "אברהם",
        "full_name": "מאיה אברהם",
        "city": "ירושלים",
        "neighborhood": "גילה",
        "age": 28,
        "experience_years": 4,
        "certifications": ["עזרה ראשונה"],
        "phone_number": "050-6666666",
        "available_days": ["ראשון", "שני", "שלישי", "רביעי", "חמישי"],
        "available_start": "08:00",
        "available_end": "14:30",
    },
    {
        "substitute_id": 7,
        "first_name": "יעל",
        "last_name": "גולן",
        "full_name": "יעל גולן",
        "city": "ירושלים",
        "neighborhood": "רמות",
        "age": 35,
        "experience_years": 7,
        "certifications": ["עזרה ראשונה", "חינוך מיוחד"],
        "phone_number": "050-7777777",
        "available_days": ["ראשון", "שלישי", "רביעי", "חמישי"],
        "available_start": "07:30",
        "available_end": "15:00",
    },
]


DEFAULT_GARDEN_DISTANCES: List[Dict[str, Any]] = [
    {"substitute_id": 1, "garden_name": "גן שקד", "distance_km": 1.1},
    {"substitute_id": 1, "garden_name": "גן רימון", "distance_km": 4.2},
    {"substitute_id": 1, "garden_name": "גן אלון", "distance_km": 3.5},
    {"substitute_id": 2, "garden_name": "גן שקד", "distance_km": 4.0},
    {"substitute_id": 2, "garden_name": "גן רימון", "distance_km": 0.9},
    {"substitute_id": 2, "garden_name": "גן אלון", "distance_km": 6.4},
    {"substitute_id": 3, "garden_name": "גן שקד", "distance_km": 3.2},
    {"substitute_id": 3, "garden_name": "גן רימון", "distance_km": 6.1},
    {"substitute_id": 3, "garden_name": "גן אלון", "distance_km": 0.8},
    {"substitute_id": 4, "garden_name": "גן שקד", "distance_km": 2.3},
    {"substitute_id": 4, "garden_name": "גן רימון", "distance_km": 2.6},
    {"substitute_id": 4, "garden_name": "גן אלון", "distance_km": 4.9},
    {"substitute_id": 5, "garden_name": "גן שקד", "distance_km": 2.9},
    {"substitute_id": 5, "garden_name": "גן רימון", "distance_km": 1.8},
    {"substitute_id": 5, "garden_name": "גן אלון", "distance_km": 5.5},
    {"substitute_id": 6, "garden_name": "גן שקד", "distance_km": 7.4},
    {"substitute_id": 6, "garden_name": "גן רימון", "distance_km": 4.8},
    {"substitute_id": 6, "garden_name": "גן אלון", "distance_km": 8.9},
    {"substitute_id": 7, "garden_name": "גן שקד", "distance_km": 6.8},
    {"substitute_id": 7, "garden_name": "גן רימון", "distance_km": 9.5},
    {"substitute_id": 7, "garden_name": "גן אלון", "distance_km": 5.7},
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
    """In-memory and optional JSON-backed store for kindergartens, substitutes, distances, absences, shifts, outreach threads, and escalations."""

    def __init__(
        self,
        json_path: Optional[str] = None,
        auto_load: bool = True,
        db_path: Optional[str] = None,
    ) -> None:
        self.json_path: Optional[str] = json_path
        if db_path is not None:
            self.db_path: str = db_path
        elif json_path:
            self.db_path = os.path.join(
                os.path.dirname(os.path.abspath(json_path)), "substitutes.db"
            )
        else:
            self.db_path = ":memory:"

        if self.db_path != ":memory:":
            db_parent = os.path.dirname(os.path.abspath(self.db_path))
            if db_parent and not os.path.exists(db_parent):
                os.makedirs(db_parent, exist_ok=True)

        self.db = DatabaseGateway(self.db_path)
        self._last_mtime: Optional[float] = None
        self._kindergartens: Dict[str, Dict[str, Any]] = {}
        self._substitutes: List[Dict[str, Any]] = []
        self._garden_distances: List[Dict[str, Any]] = []
        self._shifts: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self._escalations: List[Dict[str, Any]] = []
        self._ticket_counter: int = 0
        self._absences: List[Dict[str, Any]] = []
        self._absence_counter: int = 0
        self._notifications: List[Dict[str, Any]] = []
        self._notification_counter: int = 0
        self._outreach_threads: List[Dict[str, Any]] = []
        self._outreach_counter: int = 0

        if json_path and auto_load and os.path.exists(json_path):
            self.load_from_json(json_path)
        else:
            self.reset()
        self._sync_reference_data_to_db()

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
        """Reset all kindergartens, substitutes, distances, absences, shifts, outreach threads, and escalations to defaults."""
        self._kindergartens = copy.deepcopy(DEFAULT_KINDERGARTENS)
        self._substitutes = copy.deepcopy(DEFAULT_SUBSTITUTES)
        self._garden_distances = copy.deepcopy(DEFAULT_GARDEN_DISTANCES)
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
        self._outreach_threads = []
        self._outreach_counter = 0
        self._persist_if_configured()

    def _persist_if_configured(self) -> None:
        """Persist current state to disk if a JSON file path is configured."""
        if self.json_path:
            self.save_to_json(self.json_path)

    def _sync_reference_data_to_db(self) -> None:
        """Sync substitutes and garden distances into SQLite when substitutes table is empty."""
        conn = self.db.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM substitutes")
        count = cursor.fetchone()[0]
        if self.db.db_path != ":memory:":
            conn.close()

        if count > 0:
            return

        for sub in self._substitutes:
            sub_id = sub.get("substitute_id")
            self.db.save_substitute(
                Substitute(
                    id=int(sub_id) if sub_id is not None else None,
                    first_name=sub.get("first_name", ""),
                    last_name=sub.get("last_name", ""),
                    city=sub.get("city", ""),
                    neighborhood=sub.get("neighborhood", ""),
                    age=int(sub.get("age", 0) or 0),
                    experience_years=int(sub.get("experience_years", 0) or 0),
                    certifications=list(sub.get("certifications", [])),
                    phone_number=sub.get("phone_number", ""),
                    available_days=list(sub.get("available_days", [])),
                    available_start=sub.get("available_start") or "07:30",
                    available_end=sub.get("available_end") or "15:00",
                )
            )

        distances = [
            GardenDistance(
                substitute_id=int(dist["substitute_id"]),
                garden_name=dist["garden_name"],
                distance_km=float(dist["distance_km"]),
            )
            for dist in self._garden_distances
        ]
        if distances:
            self.db.save_distances(distances)

    def _mirror_assignment_to_db(
        self,
        garden_name: str,
        shift_date: str,
        shift_hours: str,
        candidate_name: str,
    ) -> None:
        """Mirror a shift assignment into the SQLite absences table."""
        sub = self.get_substitute(candidate_name)
        if not sub or sub.get("substitute_id") is None:
            return
        substitute_id = int(sub["substitute_id"])

        search_names = self.db.GARDEN_ALIASES.get(
            garden_name.strip().lower(), [garden_name]
        )
        placeholders = ",".join(["?"] * len(search_names))
        conn = self.db.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            f"""
            SELECT id FROM absences
            WHERE garden_name IN ({placeholders}) AND date = ? AND status != 'FILLED'
            ORDER BY id DESC LIMIT 1
            """,
            tuple(search_names) + (shift_date,),
        )
        row = cursor.fetchone()
        if self.db.db_path != ":memory:":
            conn.close()

        if row is not None:
            absence_id = int(row["id"])
        else:
            start_t, _, end_t = (shift_hours or "08:00-14:00").partition("-")
            absence_id = self.db.create_absence(
                AbsenceRequest(
                    garden_name=garden_name,
                    date=shift_date,
                    start_time=(start_t or "08:00").strip(),
                    end_time=(end_t or "14:00").strip(),
                    status="OPEN",
                )
            )
        self.db.update_assignment(absence_id, substitute_id, status="FILLED")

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
            "garden_distances": self._garden_distances,
            "shifts": list(self._shifts.values()),
            "escalations": self._escalations,
            "ticket_counter": self._ticket_counter,
            "absences": self._absences,
            "absence_counter": self._absence_counter,
            "notifications": self._notifications,
            "notification_counter": self._notification_counter,
            "outreach_threads": self._outreach_threads,
            "outreach_counter": self._outreach_counter,
        }
        with open(target_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        try:
            self._last_mtime = os.path.getmtime(target_path)
        except OSError:
            pass

    def load_from_json(self, path: Optional[str] = None) -> None:
        """Load store state from a UTF-8 JSON file and migrate any legacy substitute fields."""
        target_path = path or self.json_path
        if not target_path:
            raise ValueError("No JSON path specified for loading LiveDataStore.")
        if not os.path.exists(target_path):
            raise FileNotFoundError(f"Data store JSON file not found: {target_path}")

        with open(target_path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)

        self._kindergartens = copy.deepcopy(payload.get("kindergartens", {}))

        raw_subs = payload.get("substitutes")
        needs_migration = False
        if not raw_subs:
            self._substitutes = copy.deepcopy(DEFAULT_SUBSTITUTES)
            needs_migration = True
        else:
            defaults_by_id = {int(s["substitute_id"]): s for s in DEFAULT_SUBSTITUTES}
            defaults_by_name = {s["full_name"]: s for s in DEFAULT_SUBSTITUTES}
            migrated_subs: List[Dict[str, Any]] = []
            for idx, sub in enumerate(raw_subs, start=1):
                item = copy.deepcopy(sub)
                sub_id = int(item.get("substitute_id") or idx)
                item["substitute_id"] = sub_id
                full_name = (
                    item.get("full_name")
                    or f"{item.get('first_name', '')} {item.get('last_name', '')}".strip()
                )
                item["full_name"] = full_name
                default_ref = defaults_by_id.get(sub_id) or defaults_by_name.get(full_name) or {}

                if "available_days" not in item:
                    item["available_days"] = copy.deepcopy(
                        default_ref.get(
                            "available_days",
                            ["ראשון", "שני", "שלישי", "רביעי", "חמישי"],
                        )
                    )
                    needs_migration = True
                if not item.get("available_start"):
                    item["available_start"] = default_ref.get("available_start", "07:30")
                    needs_migration = True
                if not item.get("available_end"):
                    item["available_end"] = default_ref.get("available_end", "15:00")
                    needs_migration = True
                if "age" not in item:
                    item["age"] = default_ref.get("age", 28)
                    needs_migration = True
                migrated_subs.append(item)
            self._substitutes = migrated_subs

        raw_dists = payload.get("garden_distances")
        if not raw_dists:
            self._garden_distances = copy.deepcopy(DEFAULT_GARDEN_DISTANCES)
            needs_migration = True
        else:
            self._garden_distances = copy.deepcopy(raw_dists)

        self._shifts = {}
        for shift in payload.get("shifts", []):
            key = (shift["garden_name"], shift["shift_date"])
            self._shifts[key] = copy.deepcopy(shift)
        self._escalations = copy.deepcopy(payload.get("escalations", []))
        self._absences = copy.deepcopy(payload.get("absences", []))
        self._notifications = copy.deepcopy(payload.get("notifications", []))
        self._outreach_threads = copy.deepcopy(payload.get("outreach_threads", []))

        max_seq = self._max_ticket_sequence(self._escalations)
        stored_counter = int(payload.get("ticket_counter", 0))
        self._ticket_counter = max(stored_counter, max_seq)

        max_abs = max([int(a.get("absence_id", 0)) for a in self._absences] + [0])
        self._absence_counter = max(int(payload.get("absence_counter", 0)), max_abs)

        max_notif = self._max_ticket_sequence(
            [{"ticket_id": n.get("notification_id", "")} for n in self._notifications]
        )
        self._notification_counter = max(int(payload.get("notification_counter", 0)), max_notif)

        max_out = self._max_ticket_sequence(
            [{"ticket_id": t.get("thread_id", "")} for t in self._outreach_threads]
        )
        self._outreach_counter = max(int(payload.get("outreach_counter", 0)), max_out)

        try:
            self._last_mtime = os.path.getmtime(target_path)
        except OSError:
            pass

        if needs_migration and self.json_path:
            self.save_to_json(self.json_path)

    @staticmethod
    def _max_ticket_sequence(escalations: List[Dict[str, Any]]) -> int:
        """Return the highest numeric ticket suffix among loaded records."""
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

    def update_substitute_availability(
        self,
        substitute_id: int,
        available_days: List[str],
        available_start: Optional[str] = None,
        available_end: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update working days and hours for a substitute candidate."""
        self.reload_if_changed()
        valid_days = {"ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי"}
        cleaned_days = [d.strip() for d in available_days if d and d.strip() in valid_days]
        for sub in self._substitutes:
            if int(sub.get("substitute_id", -1)) == int(substitute_id):
                sub["available_days"] = cleaned_days
                if available_start:
                    sub["available_start"] = available_start.strip()
                if available_end:
                    sub["available_end"] = available_end.strip()
                self._persist_if_configured()
                self.db.update_substitute_schedule(
                    substitute_id=int(substitute_id),
                    available_days=cleaned_days,
                    available_start=sub.get("available_start"),
                    available_end=sub.get("available_end"),
                )
                return copy.deepcopy(sub)
        raise KeyError(f"לא נמצאה סייעת עם מזהה {substitute_id}.")

    def list_garden_distances(self) -> List[Dict[str, Any]]:
        """Return copies of all substitute-to-garden distance records."""
        return copy.deepcopy(self._garden_distances)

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
        self._mirror_assignment_to_db(
            garden_name=canonical_garden,
            shift_date=clean_date,
            shift_hours=shift.get("shift_hours", "08:00-14:00"),
            candidate_name=candidate_name.strip(),
        )
        return True, copy.deepcopy(shift)

    # ------------------------------------------------------------------
    # Coordinator Absence Reporting, Auto-Ranking & Closure Notifications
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
        """Open a new sudden-absence call and ensure a matching OPEN shift exists."""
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
            "day_of_week": "",
            "ranked_candidates": [],
            "excluded_candidates": [],
            "contacted_candidates": [],
            "assigned_substitute_id": None,
            "assigned_candidate_name": None,
            "arrival_time": None,
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        self._absences.append(record)
        self._persist_if_configured()
        self.db.create_absence(
            AbsenceRequest(
                garden_name=canonical_garden,
                date=clean_date,
                start_time=norm_start,
                end_time=norm_end,
                status="OPEN",
                requirements=list(requirements or []),
                absent_staff_member=(absent_staff_member or "").strip(),
                notes=(notes or "").strip(),
            )
        )
        return copy.deepcopy(record)

    def save_absence_ranking(
        self,
        ticket_code: str,
        day_of_week: str,
        ranked_candidates: List[Dict[str, Any]],
        excluded_candidates: List[Dict[str, Any]],
        contacted_candidates: Optional[List[str]] = None,
        new_status: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Attach automatic Stage 3 ranking results and outreach status to an absence request."""
        self.reload_if_changed()
        for item in self._absences:
            if item["ticket_code"] == ticket_code:
                item["day_of_week"] = day_of_week
                item["ranked_candidates"] = copy.deepcopy(ranked_candidates)
                item["excluded_candidates"] = copy.deepcopy(excluded_candidates)
                if contacted_candidates is not None:
                    item["contacted_candidates"] = list(contacted_candidates)
                if new_status:
                    item["status"] = new_status
                self._persist_if_configured()
                return copy.deepcopy(item)
        return None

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

    # ------------------------------------------------------------------
    # WhatsApp Outreach Threads (Stage 4 -> Stage 5 Auto-Assignment)
    # ------------------------------------------------------------------

    def create_outreach_thread(
        self,
        absence_code: str,
        garden_name: str,
        shift_date: str,
        shift_hours: str,
        rank: int,
        substitute_id: int,
        candidate_name: str,
        candidate_phone: str,
        score: float,
        initial_message: str,
    ) -> Dict[str, Any]:
        """Create and persist a WhatsApp outreach conversation thread for a ranked candidate."""
        self.reload_if_changed()
        self._outreach_counter += 1
        thread_id = f"WA-{self._outreach_counter:04d}"
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        record: Dict[str, Any] = {
            "thread_id": thread_id,
            "absence_code": absence_code,
            "garden_name": self.resolve_garden_name(garden_name),
            "shift_date": shift_date,
            "shift_hours": shift_hours,
            "rank": int(rank),
            "substitute_id": int(substitute_id),
            "candidate_name": candidate_name.strip(),
            "candidate_phone": candidate_phone.strip(),
            "score": float(score),
            "status": "SENT",  # SENT | PENDING | QUESTION_ANSWERED | CONFIRMED_ASSIGNED | DECLINED | CLOSED_FILLED | ESCALATED
            "extracted_status": "SENT",
            "arrival_time": None,
            "delay_minutes": 0,
            "confidence": None,
            "extraction_notes": "",
            "messages": [
                {
                    "sender": "bot",
                    "text": initial_message,
                    "timestamp": now_iso,
                }
            ],
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        self._outreach_threads.append(record)
        self._persist_if_configured()
        return copy.deepcopy(record)

    def get_outreach_thread(self, thread_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a single outreach thread by ID."""
        self.reload_if_changed()
        for t in self._outreach_threads:
            if t["thread_id"] == thread_id:
                return copy.deepcopy(t)
        return None

    def list_outreach_threads(self, absence_code: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return all outreach threads (optionally filtered by absence_code, ordered by rank)."""
        self.reload_if_changed()
        items = self._outreach_threads
        if absence_code:
            items = [t for t in items if t.get("absence_code") == absence_code]
        return [copy.deepcopy(t) for t in sorted(items, key=lambda x: (x.get("absence_code", ""), x.get("rank", 99)))]

    def append_outreach_message(
        self,
        thread_id: str,
        sender: str,
        text: str,
        new_status: Optional[str] = None,
        extracted_constraints: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Append a message ('candidate' or 'bot') to an outreach thread and optionally update status/constraints."""
        self.reload_if_changed()
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        for t in self._outreach_threads:
            if t["thread_id"] == thread_id:
                t["messages"].append(
                    {
                        "sender": sender,
                        "text": text,
                        "timestamp": now_iso,
                    }
                )
                if new_status:
                    t["status"] = new_status
                if extracted_constraints:
                    if "willingness" in extracted_constraints:
                        t["extracted_status"] = extracted_constraints["willingness"]
                    elif "extracted_status" in extracted_constraints:
                        t["extracted_status"] = extracted_constraints["extracted_status"]
                    if "arrival_time" in extracted_constraints:
                        t["arrival_time"] = extracted_constraints["arrival_time"]
                    if "delay_minutes" in extracted_constraints and extracted_constraints["delay_minutes"] is not None:
                        t["delay_minutes"] = int(extracted_constraints["delay_minutes"])
                    if "confidence" in extracted_constraints:
                        t["confidence"] = extracted_constraints["confidence"]
                    if "notes" in extracted_constraints:
                        t["extraction_notes"] = extracted_constraints["notes"] or ""
                    elif "extraction_notes" in extracted_constraints:
                        t["extraction_notes"] = extracted_constraints["extraction_notes"] or ""
                t["updated_at"] = now_iso
                self._persist_if_configured()
                return copy.deepcopy(t)
        return None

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