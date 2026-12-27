"""Unit tests for Module 4 Part A: live data store and deterministic tools."""

import json
import os
import re
import tempfile
import unittest

from source import data_store
from source.data_store import LiveDataStore
from source.tools import (
    TOOL_SCHEMAS,
    assign_substitute_to_shift,
    escalate_question_to_coordinator,
    execute_tool_call,
    get_garden_info,
    get_shift_status,
    rerank_confirmed_candidates,
)


def _has_hebrew(text: str) -> bool:
    """Return True if the string contains at least one Hebrew character."""
    return any("\u0590" <= ch <= "\u05FF" for ch in text)


class TestLiveDataStore(unittest.TestCase):
    """Tests for LiveDataStore seeding and JSON persistence."""

    def test_prepopulated_kindergartens_and_fields(self):
        store = LiveDataStore(json_path=None)
        gardens = store.list_gardens()
        self.assertGreaterEqual(len(gardens), 3)
        self.assertIn("גן שקד", gardens)

        required_fields = {
            "address",
            "parking_info",
            "staff_members",
            "hourly_rate",
            "special_notes",
        }
        for name in gardens:
            record = store.get_garden(name)
            self.assertIsNotNone(record)
            for field_name in required_fields:
                self.assertIn(field_name, record)

    def test_prepopulated_shifts_and_fields(self):
        store = LiveDataStore(json_path=None)
        shifts = store.list_shifts()
        self.assertGreaterEqual(len(shifts), 3)

        required_fields = {
            "garden_name",
            "shift_date",
            "shift_hours",
            "status",
            "assigned_candidate",
            "arrival_time",
        }
        for shift in shifts:
            for field_name in required_fields:
                self.assertIn(field_name, shift)
            self.assertIn(shift["status"], ("OPEN", "ASSIGNED"))

    def test_json_persistence_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = os.path.join(tmpdir, "live_store.json")
            store1 = LiveDataStore(json_path=json_path)
            assigned, _ = store1.assign_shift(
                garden_name="גן שקד",
                shift_date="2026-11-22",
                candidate_name="חן כהן",
                arrival_time="08:15",
            )
            self.assertTrue(assigned)
            esc1 = store1.create_escalation(
                candidate_name="חן כהן",
                garden_name="גן שקד",
                shift_date="2026-11-22",
                question="האם אפשר להביא רכב?",
            )

            store2 = LiveDataStore(json_path=json_path)
            loaded_shift = store2.get_shift("גן שקד", "2026-11-22")
            self.assertIsNotNone(loaded_shift)
            self.assertEqual(loaded_shift["status"], "ASSIGNED")
            self.assertEqual(loaded_shift["assigned_candidate"], "חן כהן")
            self.assertEqual(loaded_shift["arrival_time"], "08:15")

            esc2 = store2.create_escalation(
                candidate_name="שרה ישראלי",
                garden_name="גן אלון",
                shift_date="2026-11-22",
                question="מה קוד השער?",
            )
            self.assertNotEqual(esc1["ticket_id"], esc2["ticket_id"])
            self.assertEqual(len(store2.list_escalations()), 2)


class TestKindergartenTools(unittest.TestCase):
    """Tests for read and action tools in source.tools."""

    def setUp(self) -> None:
        self._previous_store = data_store.get_default_store()
        self.store = LiveDataStore(json_path=None)
        data_store.set_default_store(self.store)

    def tearDown(self) -> None:
        data_store.set_default_store(self._previous_store)

    def test_get_garden_info_valid_lookup(self):
        result = get_garden_info("גן שקד")
        self.assertTrue(_has_hebrew(result))
        self.assertIn("גן שקד", result)
        self.assertIn("רחוב הזית 12", result)
        self.assertIn("חניה", result)
        self.assertIn("רונית לוי", result)
        self.assertIn("55", result)
        self.assertIn("בוטנים", result)

    def test_get_garden_info_other_kindergartens_and_alias(self):
        rimon = get_garden_info("גן רימון")
        self.assertIn("גן רימון", rimon)
        self.assertIn("דרך חברון 45", rimon)

        alon = get_garden_info("גן אלון")
        self.assertIn("גן אלון", alon)
        self.assertIn("שדרות הרצל 18", alon)

        alias_result = get_garden_info("Gan Shaked")
        self.assertIn("גן שקד", alias_result)
        self.assertIn("רחוב הזית 12", alias_result)

    def test_get_garden_info_unknown_and_empty(self):
        unknown = get_garden_info("גן צבעוני")
        self.assertTrue(_has_hebrew(unknown))
        self.assertIn("לא נמצא", unknown)
        self.assertIn("גן צבעוני", unknown)

        empty = get_garden_info("   ")
        self.assertTrue(_has_hebrew(empty))
        self.assertIn("שם הגן", empty)

    def test_get_shift_status_open_and_assigned(self):
        open_status = get_shift_status("גן שקד", "2026-11-22")
        self.assertTrue(_has_hebrew(open_status))
        self.assertIn("גן שקד", open_status)
        self.assertIn("2026-11-22", open_status)
        self.assertIn("08:00-14:00", open_status)
        self.assertIn("OPEN", open_status)

        assigned_status = get_shift_status("גן רימון", "2026-11-22")
        self.assertTrue(_has_hebrew(assigned_status))
        self.assertIn("07:30-13:30", assigned_status)
        self.assertIn("ASSIGNED", assigned_status)
        self.assertIn("מיכל לוי", assigned_status)
        self.assertIn("07:30", assigned_status)

    def test_get_shift_status_unknown_garden_or_date(self):
        unknown_garden = get_shift_status("גן לא קיים", "2026-11-22")
        self.assertTrue(_has_hebrew(unknown_garden))
        self.assertIn("לא נמצא", unknown_garden)

        unknown_date = get_shift_status("גן שקד", "2026-12-31")
        self.assertTrue(_has_hebrew(unknown_date))
        self.assertIn("לא נמצאה משמרת", unknown_date)

    def test_assign_substitute_to_shift_success_without_arrival_time(self):
        response = assign_substitute_to_shift(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
        )
        self.assertTrue(_has_hebrew(response))
        self.assertIn("חן כהן", response)
        self.assertIn("גן שקד", response)
        self.assertIn("2026-11-22", response)
        self.assertIn("08:00-14:00", response)
        self.assertIn("ASSIGNED", response)

        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], "חן כהן")
        self.assertIsNone(shift["arrival_time"])

        status_after = get_shift_status("גן שקד", "2026-11-22")
        self.assertIn("ASSIGNED", status_after)
        self.assertIn("חן כהן", status_after)

    def test_assign_substitute_to_shift_with_arrival_time_normalization(self):
        response = assign_substitute_to_shift(
            candidate_name="שרה ישראלי",
            garden_name="גן שקד",
            shift_date="2026-11-23",
            arrival_time="8:30",
        )
        self.assertIn("08:30", response)
        self.assertIn("שרה ישראלי", response)

        shift = self.store.get_shift("גן שקד", "2026-11-23")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], "שרה ישראלי")
        self.assertEqual(shift["arrival_time"], "08:30")

    def test_assign_substitute_prevents_double_booking(self):
        first = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22")
        self.assertIn("ASSIGNED", first)

        second = assign_substitute_to_shift(
            candidate_name="שרה ישראלי",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            arrival_time="08:15",
        )
        self.assertTrue(_has_hebrew(second))
        self.assertIn("לא ניתן", second)
        self.assertIn("חן כהן", second)

        # Ensure original assignment was not overwritten
        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["assigned_candidate"], "חן כהן")
        self.assertIsNone(shift["arrival_time"])

    def test_assign_substitute_idempotent_same_candidate_and_invalid_inputs(self):
        assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22")
        repeat = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22")
        self.assertIn("כבר משובצת", repeat)

        bad_time = assign_substitute_to_shift(
            "שרה ישראלי", "גן אלון", "2026-11-22", arrival_time="25:99"
        )
        self.assertIn("אינו תקין", bad_time)
        self.assertEqual(self.store.get_shift("גן אלון", "2026-11-22")["status"], "OPEN")

        missing_garden = assign_substitute_to_shift("חן כהן", "גן דמיוני", "2026-11-22")
        self.assertIn("לא נמצא", missing_garden)

        missing_shift = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-12-30")
        self.assertIn("לא נמצאה משמרת", missing_shift)

        missing_fields = assign_substitute_to_shift("", "גן שקד", "2026-11-22")
        self.assertIn("לא ניתן לבצע שיבוץ", missing_fields)

    def test_escalate_question_to_coordinator_creates_unique_tickets(self):
        res1 = escalate_question_to_coordinator(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            question="האם מותר לצאת חצי שעה מוקדם יותר?",
        )
        res2 = escalate_question_to_coordinator(
            candidate_name="מיכל לוי",
            garden_name="גן רימון",
            shift_date="2026-11-24",
            question="האם יש החזר נסיעות מעבר לתעריף הרגיל?",
        )

        self.assertTrue(_has_hebrew(res1))
        self.assertTrue(_has_hebrew(res2))

        match1 = re.search(r"(ESC-\d+)", res1)
        match2 = re.search(r"(ESC-\d+)", res2)
        self.assertIsNotNone(match1)
        self.assertIsNotNone(match2)
        self.assertNotEqual(match1.group(1), match2.group(1))

        escalations = self.store.list_escalations()
        self.assertEqual(len(escalations), 2)
        self.assertEqual(escalations[0]["ticket_id"], match1.group(1))
        self.assertEqual(escalations[0]["status"], "OPEN")
        self.assertEqual(escalations[0]["candidate_name"], "חן כהן")
        self.assertEqual(escalations[1]["ticket_id"], match2.group(1))

    def test_escalate_question_empty_input_rejected(self):
        res = escalate_question_to_coordinator("חן כהן", "גן שקד", "2026-11-22", "  ")
        self.assertIn("לא ניתן", res)
        self.assertEqual(len(self.store.list_escalations()), 0)

    def test_override_policy_preserves_late_arrival_and_stays_off_the_schema(self):
        blocked = assign_substitute_to_shift(
            "חן כהן", "גן שקד", "2026-11-22", arrival_time="08:45", override_policy=False
        )
        self.assertIn("לא ניתן לשבץ", blocked)
        self.assertEqual(self.store.get_shift("גן שקד", "2026-11-22")["status"], "OPEN")

        response = assign_substitute_to_shift(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            arrival_time="08:45",
            override_policy=True,
        )
        self.assertIn("ASSIGNED", response)
        self.assertIn("08:45", response)

        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], "חן כהן")
        self.assertEqual(shift["arrival_time"], "08:45")

        outside = assign_substitute_to_shift(
            "שרה ישראלי",
            "גן אלון",
            "2026-11-22",
            arrival_time="07:30",
            override_policy=True,
        )
        self.assertIn("לא ניתן לשבץ", outside)
        self.assertEqual(self.store.get_shift("גן אלון", "2026-11-22")["status"], "OPEN")

        for entry in TOOL_SCHEMAS:
            props = entry["function"]["parameters"]["properties"]
            self.assertNotIn("override_policy", props)

        injected = execute_tool_call(
            "assign_substitute_to_shift",
            json.dumps(
                {
                    "candidate_name": "שרה ישראלי",
                    "garden_name": "גן אלון",
                    "shift_date": "2026-11-22",
                    "arrival_time": "08:45",
                    "override_policy": True,
                },
                ensure_ascii=False,
            ),
        )
        self.assertIn("לא ניתן לשבץ", injected)
        self.assertEqual(self.store.get_shift("גן אלון", "2026-11-22")["status"], "OPEN")

    def test_rerank_skips_orphaned_threads_instead_of_zero_distance(self):
        absence = self.store.create_absence_request(
            garden_name="גן שקד",
            shift_date="2026-11-22",
            start_time="08:00",
            end_time="14:00",
        )
        code = absence["ticket_code"]
        real = self.store.create_outreach_thread(
            absence_code=code,
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
            rank=1,
            substitute_id=1,
            candidate_name="חן כהן",
            candidate_phone="050-1111111",
            score=50.0,
            initial_message="הזמנה",
        )
        orphan = self.store.create_outreach_thread(
            absence_code=code,
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
            rank=2,
            substitute_id=9999,
            candidate_name="יתומה לא קיימת",
            candidate_phone="050-0000000",
            score=99.0,
            initial_message="הזמנה",
        )
        for thread_id in (real["thread_id"], orphan["thread_id"]):
            self.store.append_outreach_message(
                thread_id=thread_id,
                sender="candidate",
                text="מאשרת",
                new_status="CONFIRMED_ASSIGNED",
                extracted_constraints={
                    "willingness": "CONFIRMED",
                    "arrival_time": None,
                    "delay_minutes": 0,
                },
            )

        result = rerank_confirmed_candidates(code)
        ranked = result["reranked_candidates"]
        ids = [item["substitute_id"] for item in ranked]
        self.assertEqual(ids, [1])
        self.assertNotEqual(ranked[0]["breakdown"]["distance_penalty"], 0.0)


if __name__ == "__main__":
    unittest.main()
