"""Data Storage and Database Gateway Module.

This module provides data access and persistence abstraction for SQLite,
managing table creation, candidate filtering queries, and atomic status updates.
"""

import datetime
import json
import sqlite3
from contextlib import contextmanager
from typing import Iterator, List, Optional

try:
    from source.models import (
        AbsenceRequest,
        CandidateMatch,
        GardenDistance,
        Substitute,
    )
except ImportError:
    from .models import (
        AbsenceRequest,
        CandidateMatch,
        GardenDistance,
        Substitute,
    )


class DatabaseGateway:
    """Gateway for executing SQL operations against the SQLite database."""

    GARDEN_ALIASES = {
        "gan shaked": ["Gan Shaked", "גן שקד"],
        "גן שקד": ["Gan Shaked", "גן שקד"],
        "gan rimon": ["Gan Rimon", "גן רימון"],
        "גן רימון": ["Gan Rimon", "גן רימון"],
        "gan alon": ["Gan Alon", "גן אלון"],
        "גן אלון": ["Gan Alon", "גן אלון"],
    }

    HEBREW_WEEKDAYS = {
        6: "ראשון",
        0: "שני",
        1: "שלישי",
        2: "רביעי",
        3: "חמישי",
        4: "שישי",
        5: "שבת",
    }

    def __init__(self, db_path: str = "substitutes.db") -> None:
        self.db_path = db_path
        self._memory_conn: Optional[sqlite3.Connection] = None
        self.initialize_schema()

    def get_connection(self) -> sqlite3.Connection:
        if self.db_path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:")
                self._memory_conn.row_factory = sqlite3.Row
            return self._memory_conn
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def _managed_connection(self) -> Iterator[sqlite3.Connection]:
        """Commit on success, roll back on error, and always close file connections.

        In-memory connections stay open so later calls share the same database.
        """
        conn = self.get_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            raise
        finally:
            if self.db_path != ":memory:":
                conn.close()

    def initialize_schema(self) -> None:
        with self._managed_connection() as conn:
            self._initialize_schema(conn)

    def _initialize_schema(self, conn: sqlite3.Connection) -> None:
        cursor = conn.cursor()

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS substitutes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            city TEXT,
            neighborhood TEXT,
            age INTEGER,
            experience_years INTEGER NOT NULL,
            certifications TEXT,
            phone_number TEXT DEFAULT '',
            available_days TEXT,
            available_start TEXT DEFAULT '07:30',
            available_end TEXT DEFAULT '15:00'
        )
        """)

        cursor.execute("PRAGMA table_info(substitutes)")
        existing_columns = {row[1] for row in cursor.fetchall()}
        if "available_start" not in existing_columns:
            cursor.execute(
                "ALTER TABLE substitutes ADD COLUMN available_start TEXT DEFAULT '07:30'"
            )
        if "available_end" not in existing_columns:
            cursor.execute(
                "ALTER TABLE substitutes ADD COLUMN available_end TEXT DEFAULT '15:00'"
            )

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS substitute_distances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            substitute_id INTEGER NOT NULL,
            garden_name TEXT NOT NULL,
            distance_km REAL NOT NULL,
            FOREIGN KEY (substitute_id) REFERENCES substitutes (id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS absences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            garden_name TEXT NOT NULL,
            date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            status TEXT DEFAULT 'OPEN',
            assigned_substitute_id INTEGER,
            requirements TEXT DEFAULT '',
            absent_staff_member TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            FOREIGN KEY (assigned_substitute_id) REFERENCES substitutes (id)
        )
        """)

        cursor.execute("PRAGMA table_info(absences)")
        absence_columns = {row[1] for row in cursor.fetchall()}
        if "absent_staff_member" not in absence_columns:
            cursor.execute(
                "ALTER TABLE absences ADD COLUMN absent_staff_member TEXT DEFAULT ''"
            )
        if "notes" not in absence_columns:
            cursor.execute(
                "ALTER TABLE absences ADD COLUMN notes TEXT DEFAULT ''"
            )

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS substitute_availability (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            substitute_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            is_available INTEGER DEFAULT 1,
            FOREIGN KEY (substitute_id) REFERENCES substitutes (id)
        )
        """)

    def save_substitute(self, substitute: Substitute) -> int:
        with self._managed_connection() as conn:
            return self._save_substitute(conn, substitute)

    def _save_substitute(self, conn: sqlite3.Connection, substitute: Substitute) -> int:
        cursor = conn.cursor()

        certs_json = json.dumps(substitute.certifications, ensure_ascii=False)
        days_json = json.dumps(substitute.available_days, ensure_ascii=False)
        avail_start = substitute.available_start or "07:30"
        avail_end = substitute.available_end or "15:00"

        columns = [
            "first_name",
            "last_name",
            "city",
            "neighborhood",
            "age",
            "experience_years",
            "certifications",
            "phone_number",
            "available_days",
            "available_start",
            "available_end",
        ]
        values = [
            substitute.first_name,
            substitute.last_name,
            substitute.city,
            substitute.neighborhood,
            substitute.age,
            substitute.experience_years,
            certs_json,
            substitute.phone_number,
            days_json,
            avail_start,
            avail_end,
        ]
        if substitute.id is not None:
            columns.insert(0, "id")
            values.insert(0, int(substitute.id))

        placeholders = ", ".join(["?"] * len(columns))
        cursor.execute(
            f"INSERT INTO substitutes ({', '.join(columns)}) VALUES ({placeholders})",
            tuple(values),
        )
        sub_id = int(substitute.id) if substitute.id is not None else cursor.lastrowid
        substitute.id = sub_id
        return sub_id

    def update_substitute_schedule(
        self,
        substitute_id: int,
        available_days: List[str],
        available_start: Optional[str] = None,
        available_end: Optional[str] = None,
    ) -> None:
        """Update a substitute's working days and optional availability hours in SQLite."""
        set_clauses = ["available_days = ?"]
        params: list = [json.dumps(available_days, ensure_ascii=False)]
        if available_start and available_start.strip():
            set_clauses.append("available_start = ?")
            params.append(available_start.strip())
        if available_end and available_end.strip():
            set_clauses.append("available_end = ?")
            params.append(available_end.strip())
        params.append(int(substitute_id))

        with self._managed_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"UPDATE substitutes SET {', '.join(set_clauses)} WHERE id = ?",
                tuple(params),
            )

    def save_distances(self, distances: List[GardenDistance]) -> None:
        records = [
            (dist.substitute_id, dist.garden_name, dist.distance_km)
            for dist in distances
        ]
        with self._managed_connection() as conn:
            cursor = conn.cursor()
            cursor.executemany(
                """
                INSERT INTO substitute_distances (substitute_id, garden_name, distance_km)
                VALUES (?, ?, ?)
                """,
                records,
            )

    def set_availability(self, substitute_id: int, date: str, is_available: bool) -> None:
        with self._managed_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO substitute_availability (substitute_id, date, is_available)
                VALUES (?, ?, ?)
                """,
                (substitute_id, date, 1 if is_available else 0),
            )

    def create_absence(self, absence: AbsenceRequest) -> int:
        with self._managed_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO absences (
                    garden_name, date, start_time, end_time, status, requirements,
                    absent_staff_member, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    absence.garden_name,
                    absence.date,
                    absence.start_time,
                    absence.end_time,
                    absence.status,
                    ",".join(absence.requirements),
                    (absence.absent_staff_member or "").strip(),
                    (absence.notes or "").strip(),
                ),
            )
            absence_id = cursor.lastrowid
            absence.absence_id = absence_id
            return absence_id

    def get_absence(self, absence_id: int) -> Optional[AbsenceRequest]:
        """Return one absence, including absent_staff_member and notes."""
        with self._managed_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM absences WHERE id = ?", (absence_id,))
            row = cursor.fetchone()
            if row is None:
                return None
            requirements = [
                part for part in (row["requirements"] or "").split(",") if part
            ]
            return AbsenceRequest(
                garden_name=row["garden_name"],
                date=row["date"],
                start_time=row["start_time"],
                end_time=row["end_time"],
                absence_id=row["id"],
                status=row["status"] or "OPEN",
                assigned_substitute_id=row["assigned_substitute_id"],
                requirements=requirements,
                absent_staff_member=row["absent_staff_member"] or "",
                notes=row["notes"] or "",
            )

    def get_candidates_for_garden(
        self,
        garden_name: str,
        target_date: str,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
    ) -> List[CandidateMatch]:
        normalized_name = garden_name.strip().lower()
        search_names = self.GARDEN_ALIASES.get(normalized_name, [garden_name])

        target_weekday = None
        try:
            parsed_date = datetime.date.fromisoformat(target_date)
            target_weekday = self.HEBREW_WEEKDAYS[parsed_date.weekday()]
        except ValueError:
            target_weekday = None

        time_filter_sql = ""
        params = list(search_names) + [target_date, target_date]
        if start_time and start_time.strip() and end_time and end_time.strip():
            time_filter_sql = "\n          AND s.available_start <= ? AND s.available_end >= ?"
            params.extend([start_time.strip(), end_time.strip()])

        query = f"""
        SELECT
            s.id, s.first_name, s.last_name, s.city, s.neighborhood,
            s.experience_years, s.certifications, s.phone_number, s.available_days,
            s.available_start, s.available_end,
            MIN(d.distance_km) AS distance_km
        FROM substitutes s
        JOIN substitute_distances d ON s.id = d.substitute_id
        WHERE d.garden_name IN ({','.join(['?'] * len(search_names))})
          AND s.id NOT IN (
              SELECT assigned_substitute_id FROM absences
              WHERE date = ? AND status = 'FILLED' AND assigned_substitute_id IS NOT NULL
          )
          AND s.id NOT IN (
              SELECT substitute_id FROM substitute_availability
              WHERE date = ? AND is_available = 0
          ){time_filter_sql}
        GROUP BY s.id
        """

        with self._managed_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, params)
            rows = [dict(row) for row in cursor.fetchall()]

        results = []
        for row in rows:
            days = []
            if row["available_days"]:
                try:
                    days = json.loads(row["available_days"])
                except json.JSONDecodeError:
                    days = []

            if target_weekday and days and target_weekday not in days:
                continue

            certs = []
            if row["certifications"]:
                try:
                    certs = json.loads(row["certifications"])
                except json.JSONDecodeError:
                    certs = []

            results.append(
                CandidateMatch(
                    substitute_id=row["id"],
                    first_name=row["first_name"],
                    last_name=row["last_name"],
                    city=row["city"] or "",
                    neighborhood=row["neighborhood"] or "",
                    experience_years=row["experience_years"],
                    certifications=certs,
                    distance_km=float(row["distance_km"]),
                    phone_number=row["phone_number"] or "",
                    available_start=row["available_start"] or "07:30",
                    available_end=row["available_end"] or "15:00",
                )
            )

        return results

    def update_assignment(
        self, absence_id: int, substitute_id: int, status: str = "FILLED"
    ) -> bool:
        with self._managed_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE absences
                SET status = ?, assigned_substitute_id = ?
                WHERE id = ? AND status != 'FILLED'
                """,
                (status, substitute_id, absence_id),
            )
            affected = cursor.rowcount
            return affected > 0