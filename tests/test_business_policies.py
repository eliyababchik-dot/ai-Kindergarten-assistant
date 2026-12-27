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
from source.outreach_manager import approve_partial_offer_by_coordinator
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
        self.store = LiveDataStore(json_path=None)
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
            shift_date="2026-11-30",
            shift_hours="08:30-14:00",
        )
        generate_tool_aware_reply(ctx, "אוכל להגיע ב-08:45", stub_mode=False)

        messages = mock_client.chat.completions.create.call_args[1]["messages"]
        sys_prompt = messages[0]["content"]
        self.assertIn("check_shift_eligibility", sys_prompt)
        self.assertIn("2026-11-30", sys_prompt)
        self.assertIn("08:30", sys_prompt)
        self.assertNotRegex(sys_prompt, r"30\s*דקות")
        self.assertNotIn("איחור של 30", sys_prompt)
        self.assertNotIn("עד 30", sys_prompt)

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

    def test_coordinator_partial_offer_approval_keeps_late_arrival(self):
        thread = self.store.create_outreach_thread(
            absence_code="ABS-PARTIAL",
            garden_name="גן שקד",
            shift_date="2026-11-23",
            shift_hours="08:00-14:00",
            rank=1,
            substitute_id=1,
            candidate_name="חן כהן",
            candidate_phone="050-1111111",
            score=48.0,
            initial_message="הזמנה למשמרת",
        )
        self.store.append_outreach_message(
            thread_id=thread["thread_id"],
            sender="candidate",
            text="אוכל להגיע רק ב-08:45",
            new_status="PARTIAL_OFFER",
            extracted_constraints={
                "willingness": "PARTIAL_OFFER",
                "arrival_time": "08:45",
                "delay_minutes": 45,
                "notes": "איחור של 45 דקות",
            },
        )

        result = approve_partial_offer_by_coordinator(thread["thread_id"])
        self.assertEqual(result["action"], "ASSIGNED")
        self.assertIn("08:45", result["bot_reply"])

        shift = self.store.get_shift("גן שקד", "2026-11-23")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], "חן כהן")
        self.assertEqual(shift["arrival_time"], "08:45")


if __name__ == "__main__":
    unittest.main()
