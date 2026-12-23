# -*- coding: utf-8 -*-
"""Comprehensive End-to-End & Policy Regression Suite for the Kindergarten Substitute Agent."""

import unittest

import source.dashboard as db
import source.data_store as ds
from source.dialogue_agent import DialogueContext


class TestKindergartenDashboardE2E(unittest.TestCase):
    def _reset_store(self):
        store = ds.LiveDataStore(json_path=None)
        ds.set_default_store(store)
        db._ensure_dashboard_shift_open(self.garden, self.date, self.hours)
        return store

    def setUp(self):
        self._prev_store = ds.get_default_store()
        self.candidate = "חן כהן"
        self.garden = "גן שקד"
        self.date = "2026-12-01"
        self.hours = "08:00-14:00"
        self.store = self._reset_store()
        self.ctx = DialogueContext(
            candidate_name=self.candidate,
            garden_name=self.garden,
            shift_date=self.date,
            shift_hours=self.hours,
        )

    def tearDown(self):
        ds.set_default_store(self._prev_store)

    def _send_turn(self, message, ctx=None):
        active_ctx = ctx or self.ctx
        extracted = db._simulate_stub_classification(message)
        reply = db._compose_bot_reply(active_ctx, message, extracted, stub_mode=True)
        return extracted, reply

    # ------------------------------------------------------------------
    # 1. Real-Time Tool Calling & Topic-Aware Escalation
    # ------------------------------------------------------------------
    def test_topic_aware_address_and_parking(self):
        ext, reply = self._send_turn("איפה הגן נמצא ויש חניה?")
        self.assertEqual(ext.willingness, "PENDING")
        self.assertIn("כתובת:", reply)
        self.assertIn("חניה:", reply)
        self.assertNotIn("תעריף", reply)
        self.assertNotIn("ASSIGNED", reply)

    def test_topic_aware_staff_and_wage(self):
        ext, reply = self._send_turn("מי הצוות הקבוע בגן ומה השכר?")
        self.assertEqual(ext.willingness, "PENDING")
        self.assertIn("צוות קבוע:", reply)
        self.assertIn("תעריף שעתי:", reply)

    def test_missing_info_escalates_cleanly(self):
        ext, reply = self._send_turn("יש מיקרוגל לחמם אוכל בצוות?")
        self.assertEqual(ext.willingness, "PENDING")
        self.assertIn("לא מופיע", reply)
        self.assertIn("ESC-", reply)
        self.assertNotIn("רחוב הזית", reply)

    # ------------------------------------------------------------------
    # 2. Deterministic Business Policies & Boundary Values
    # ------------------------------------------------------------------
    def test_delay_within_30_minutes_auto_assigns(self):
        ext, reply = self._send_turn("יכולה להגיע ב-08:20")
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "08:20")
        self.assertIn("שיבצתי", reply)

    def test_boundary_exact_30_minutes_auto_assigns(self):
        ext, reply = self._send_turn("אוכל להגיע ב-08:30")
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "08:30")
        self.assertIn("שיבצתי", reply)

    def test_boundary_31_minutes_blocks_auto_assign(self):
        ext, reply = self._send_turn("אגיע ב-08:31")
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "08:31")
        self.assertNotIn("שיבצתי", reply)
        self.assertIn("אישור רכזת", reply)

    def test_attached_preposition_delay_45_minutes_blocks(self):
        ext, reply = self._send_turn("יכולה להגיע ב08:45")
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "08:45")
        self.assertNotIn("שיבצתי", reply)
        self.assertIn("אישור רכזת", reply)

    def test_on_time_exact_conditional_auto_assigns(self):
        ext, reply = self._send_turn("אגיע ב-08:00")
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "08:00")
        self.assertIn("שיבצתי", reply)

    def test_outside_shift_hours_prompts_for_earlier(self):
        db._ensure_dashboard_shift_open("גן רימון", self.date, self.hours)
        rimon_ctx = DialogueContext(
            candidate_name=self.candidate,
            garden_name="גן רימון",
            shift_date=self.date,
            shift_hours=self.hours,
        )
        ext, reply = self._send_turn("אגיע ב-15:00", ctx=rimon_ctx)
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "15:00")
        self.assertNotIn("שיבצתי", reply)
        self.assertIn("מוקדם יותר", reply)

    # ------------------------------------------------------------------
    # 3. Safety Gates & Hebrew NLP Edge Cases
    # ------------------------------------------------------------------
    def test_unambiguous_confirmations_assign(self):
        for idx, phrase in enumerate(["מאשרת", "יכולה", "מעדכנת שאגיע"]):
            with self.subTest(phrase=phrase):
                self._reset_store()
                cand = f"סייעת בדיקה {idx}"
                c_ctx = DialogueContext(
                    candidate_name=cand,
                    garden_name=self.garden,
                    shift_date=self.date,
                    shift_hours=self.hours,
                )
                ext, reply = self._send_turn(phrase, ctx=c_ctx)
                self.assertEqual(ext.willingness, "CONFIRMED")
                self.assertIn("שיבצתי", reply)

    def test_polite_fillers_stay_pending(self):
        for phrase in ["תודה", "סבבה"]:
            with self.subTest(phrase=phrase):
                ext, reply = self._send_turn(phrase)
                self.assertEqual(ext.willingness, "PENDING")
                self.assertIn("בשמחה", reply)
                self.assertNotIn("שיבצתי", reply)

    def test_hesitation_safety_gates_block_assignment(self):
        hesitations = [
            "היי אני עוד לא יודעת אם יכולה",
            "לא בטוחה שאגיע בזמן",
            "אולי אגיע ב-08:15",
            "אבדוק אם אספיק ל-08:20",
        ]
        for phrase in hesitations:
            with self.subTest(phrase=phrase):
                ext, reply = self._send_turn(phrase)
                self.assertEqual(ext.willingness, "PENDING")
                self.assertNotIn("שיבצתי", reply)

    def test_question_with_time_answers_question_first(self):
        ext, reply = self._send_turn("יש חניה? כי אם כן אוכל להגיע ב-08:15")
        self.assertEqual(ext.willingness, "PENDING")
        self.assertIn("חניה:", reply)
        self.assertNotIn("שיבצתי", reply)

    def test_explicit_and_short_declines(self):
        for phrase in ["לצערי לא אוכל מחר", "לא", "ממש לא", "אוותר הפעם"]:
            with self.subTest(phrase=phrase):
                ext, reply = self._send_turn(phrase)
                self.assertEqual(ext.willingness, "DECLINED")
                self.assertNotIn("שיבצתי", reply)

    def test_spoken_hebrew_clock_phrases(self):
        ext_half, reply_half = self._send_turn("אוכל להגיע בשמונה וחצי")
        self.assertEqual(ext_half.willingness, "CONDITIONAL")
        self.assertEqual(ext_half.arrival_time, "08:30")
        self.assertIn("שיבצתי", reply_half)

        self._reset_store()
        ext_q, reply_q = self._send_turn("אגיע ברבע לתשע")
        self.assertEqual(ext_q.willingness, "CONDITIONAL")
        self.assertEqual(ext_q.arrival_time, "08:45")
        self.assertNotIn("שיבצתי", reply_q)
        self.assertIn("אישור רכזת", reply_q)

    # ------------------------------------------------------------------
    # 4. Multi-Turn Flows, Double-Booking & Dynamic State
    # ------------------------------------------------------------------
    def test_multiturn_info_then_confirm(self):
        ext1, rep1 = self._send_turn("יש ילדים עם אלרגיות בגן?")
        self.assertEqual(ext1.willingness, "PENDING")
        self.assertIn("הערות מיוחדות:", rep1)
        self.assertNotIn("שיבצתי", rep1)

        ext2, rep2 = self._send_turn("מעולה, תודה! מאשרת הגעה")
        self.assertEqual(ext2.willingness, "CONFIRMED")
        self.assertIn("שיבצתי", rep2)

    def test_multiturn_out_of_hours_then_valid_adjustment(self):
        ext1, rep1 = self._send_turn("אגיע ב-15:00")
        self.assertEqual(ext1.willingness, "CONDITIONAL")
        self.assertIn("מוקדם יותר", rep1)

        ext2, rep2 = self._send_turn("טוב, אסתדר להגיע ב-08:25")
        self.assertEqual(ext2.willingness, "CONDITIONAL")
        self.assertEqual(ext2.arrival_time, "08:25")
        self.assertIn("שיבצתי", rep2)

    def test_multiturn_out_of_hours_then_short_refusal(self):
        _, rep1 = self._send_turn("אוכל להגיע רק ב-15:00")
        self.assertIn("מוקדם יותר", rep1)

        ext2, rep2 = self._send_turn("לא")
        self.assertEqual(ext2.willingness, "DECLINED")
        self.assertNotIn("שיבצתי", rep2)

    def test_multiturn_known_wage_then_unknown_travel_escalation(self):
        ext1, rep1 = self._send_turn("כמה משלמים לשעה?")
        self.assertEqual(ext1.willingness, "PENDING")
        self.assertIn("תעריף שעתי:", rep1)

        ext2, rep2 = self._send_turn("ויש החזר נסיעות?")
        self.assertEqual(ext2.willingness, "PENDING")
        self.assertIn("ESC-", rep2)

    def test_double_booking_is_blocked(self):
        _, rep_first = self._send_turn("מאשרת")
        self.assertIn("שיבצתי", rep_first)

        second_ctx = DialogueContext(
            candidate_name="נועה לוי",
            garden_name=self.garden,
            shift_date=self.date,
            shift_hours=self.hours,
        )
        _, rep_second = self._send_turn("מאשרת", ctx=second_ctx)
        self.assertNotIn("שיבצתי", rep_second)

    def test_dynamic_custom_shift_hours(self):
        custom_hours = "10:00-16:00"
        db._ensure_dashboard_shift_open("גן רימון", "2026-12-05", custom_hours)
        custom_ctx = DialogueContext(
            candidate_name=self.candidate,
            garden_name="גן רימון",
            shift_date="2026-12-05",
            shift_hours=custom_hours,
        )
        ext, reply = self._send_turn("אגיע ב-10:20", ctx=custom_ctx)
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "10:20")
        self.assertIn("שיבצתי", reply)

    def test_ssot_garden_dropdown_in_dashboard_source(self):
        gardens = self.store.list_gardens()
        self.assertGreater(len(gardens), 0)
        html = db._build_html_page()
        self.assertIn('<select id="gardenName">', html)
        for garden_name in gardens:
            self.assertIn(f'value="{garden_name}"', html)

    def test_empty_and_emoji_inputs_do_not_crash(self):
        for raw_msg in ["   ", "🤔"]:
            with self.subTest(raw_msg=raw_msg):
                ext, reply = self._send_turn(raw_msg)
                self.assertEqual(ext.willingness, "PENDING")
                self.assertTrue(len(reply) > 0)
                self.assertNotIn("שיבצתי", reply)


if __name__ == "__main__":
    unittest.main()
