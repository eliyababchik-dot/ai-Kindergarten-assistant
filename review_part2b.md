# Code Review Export — Part 2b (`review_part2b.md`)

## Summary

Continuation of `review_part2a.md` containing the remaining 9 files from `tests/` verbatim (no truncation, no omissions, no placeholders). See `review_part2a.md` for the full project directory tree.

### Files Included in `review_part2b.md`

| File | Lines | Size (KB) |
| :--- | ---: | ---: |
| `tests/test_e2e_dashboard.py` | 258 | 11.54 |
| `tests/test_end_to_end_pipeline.py` | 76 | 3.32 |
| `tests/test_evaluation.py` | 112 | 4.44 |
| `tests/test_mvp_infrastructure.py` | 314 | 13.30 |
| `tests/test_special_classifier.py` | 230 | 9.33 |
| `tests/test_substitute_dialogue.py` | 272 | 10.58 |
| `tests/test_tool_calling.py` | 389 | 15.05 |
| `tests/test_tool_classification.py` | 254 | 9.97 |
| `tests/test_tools.py` | 279 | 10.98 |
| **Total (this part)** | **2,184** | **88.51** |

- **Grand total across Part 2a + Part 2b:** 13 files, 4,824 source lines, 188.95 KB raw.
- **Root configuration/dependency files:** None of `requirements.txt`, `pyproject.toml`, `pytest.ini`, `.env.example`, `Makefile`, or other run/setup scripts exist in the repository root (only `.gitignore` is present).
- **Excluded for security/size:** `.env` (not read or included), binary files, `*.db`, `*.sqlite`, `*.pyc`, and `data/app_state.json`.

---

## FILE: tests/test_e2e_dashboard.py

```python
# -*- coding: utf-8 -*-
"""Comprehensive End-to-End & Policy Regression Suite for the Kindergarten Substitute Agent."""

import importlib
import pathlib
import unittest

import source.dashboard as db
import source.data_store as ds
from source.dialogue_agent import DialogueContext


class TestKindergartenDashboardE2E(unittest.TestCase):
    def setUp(self):
        importlib.reload(ds)
        importlib.reload(db)
        self.candidate = "חן כהן"
        self.garden = "גן שקד"
        self.date = "2026-12-01"
        self.hours = "08:00-14:00"
        db._ensure_dashboard_shift_open(self.garden, self.date, self.hours)
        self.ctx = DialogueContext(
            candidate_name=self.candidate,
            garden_name=self.garden,
            shift_date=self.date,
            shift_hours=self.hours,
        )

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
                importlib.reload(ds)
                db._ensure_dashboard_shift_open(self.garden, self.date, self.hours)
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

        importlib.reload(ds)
        db._ensure_dashboard_shift_open(self.garden, self.date, self.hours)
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
        src = pathlib.Path("source/dashboard.py").read_text(encoding="utf-8")
        self.assertIn("<select", src)
        self.assertIn("גן שקד", src)
        self.assertIn("גן רימון", src)

    def test_empty_and_emoji_inputs_do_not_crash(self):
        for raw_msg in ["   ", "🤔"]:
            with self.subTest(raw_msg=raw_msg):
                ext, reply = self._send_turn(raw_msg)
                self.assertEqual(ext.willingness, "PENDING")
                self.assertTrue(len(reply) > 0)
                self.assertNotIn("שיבצתי", reply)


if __name__ == "__main__":
    unittest.main()
```

## FILE: tests/test_end_to_end_pipeline.py

```python
import unittest

from source.data_store import LiveDataStore, set_default_store
from source.outreach_manager import (
    dispatch_absence_pipeline,
    process_candidate_whatsapp_reply,
)


class TestEndToEndPipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.store = LiveDataStore(json_path=None)
        set_default_store(self.store)

    def test_auto_rank_top3_outreach_and_first_confirm_wins(self) -> None:
        # 1. Coordinator reports absence -> auto-ranking + Top-3 WhatsApp outreach happen immediately
        pipeline_res = dispatch_absence_pipeline(
            garden_name="גן שקד",
            shift_date="2026-12-02",  # Wednesday (רביעי)
            start_time="08:00",
            end_time="14:00",
            absent_staff_member="דנה אברהם (סייעת קבועה)",
            requirements=["עזרה ראשונה", "חינוך מיוחד"],
        )

        absence = pipeline_res["absence"]
        threads = pipeline_res["outreach_threads"]

        self.assertEqual(absence["status"], "IN_PROGRESS")
        self.assertEqual(len(threads), 3)
        self.assertEqual([t["rank"] for t in threads], [1, 2, 3])

        # 2. Candidate #2 replies positively first ("כן, אני מאשרת הגעה בזמן!")
        second_thread = threads[1]
        reply_res = process_candidate_whatsapp_reply(
            thread_id=second_thread["thread_id"],
            reply_text="כן, אני מאשרת הגעה בזמן!",
        )

        self.assertEqual(reply_res["action"], "ASSIGNED")
        self.assertEqual(reply_res["thread"]["status"], "CONFIRMED_ASSIGNED")

        # 3. Verify shift & absence are FILLED with candidate #2
        shift = self.store.get_shift("גן שקד", "2026-12-02")
        self.assertIsNotNone(shift)
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], second_thread["candidate_name"])

        updated_absence = self.store.list_absence_requests()[0]
        self.assertEqual(updated_absence["status"], "FILLED")
        self.assertEqual(updated_absence["assigned_candidate_name"], second_thread["candidate_name"])

        # 4. Verify the other 2 contacted candidates were closed & double-booking is blocked
        all_threads = self.store.list_outreach_threads(absence["ticket_code"])
        closed_threads = [t for t in all_threads if t["thread_id"] != second_thread["thread_id"]]
        self.assertTrue(all(t["status"] == "CLOSED_FILLED" for t in closed_threads))

        # Even if candidate #1 tries to confirm afterwards, she cannot overwrite the assignment
        late_reply = process_candidate_whatsapp_reply(
            thread_id=threads[0]["thread_id"],
            reply_text="גם אני מאשרת!",
        )
        self.assertEqual(late_reply["action"], "ALREADY_FILLED")
        self.assertEqual(
            self.store.get_shift("גן שקד", "2026-12-02")["assigned_candidate"],
            second_thread["candidate_name"],
        )

        # 5. Verify coordinator notification was emitted
        notifications = self.store.list_notifications(unread_only=True)
        self.assertEqual(len(notifications), 1)
        self.assertIn(second_thread["candidate_name"], notifications[0]["message"])


if __name__ == "__main__":
    unittest.main()
```

## FILE: tests/test_evaluation.py

```python
import unittest
from unittest.mock import MagicMock

from source.evaluate_agent import (
    REQUIRED_CATEGORIES,
    evaluate_classification,
    evaluate_free_text_response,
    load_eval_dataset,
    validate_no_prompt_leakage,
)
from source.models import ExtractedConstraints


class TestEvaluationSuite(unittest.TestCase):
    def test_load_dataset_covers_all_categories(self):
        dataset = load_eval_dataset("evals/eval_dataset.json")
        cases = dataset["classification_cases"]
        self.assertGreaterEqual(len(cases), 12)

        present_categories = {c["category"] for c in cases}
        for required in REQUIRED_CATEGORIES:
            self.assertIn(required, present_categories)

    def test_no_prompt_leakage_passes_on_project_dataset(self):
        dataset = load_eval_dataset("evals/eval_dataset.json")
        validate_no_prompt_leakage(dataset, "source/dialogue_agent.py")

    def test_no_prompt_leakage_raises_on_overlap(self):
        with open("source/dialogue_agent.py", "r", encoding="utf-8-sig") as f:
            source_lines = [line.strip() for line in f if len(line.strip()) > 15]
        self.assertTrue(len(source_lines) > 0)

        leaked_dataset = {
            "classification_cases": [
                {
                    "id": "leak_test",
                    "category": "regression",
                    "candidate_reply": source_lines[0],
                    "expected_status": "CONFIRMED",
                    "expected_arrival_time": None,
                }
            ]
        }
        with self.assertRaises(ValueError):
            validate_no_prompt_leakage(leaked_dataset, "source/dialogue_agent.py")

    def test_evaluate_classification_metrics_and_failures(self):
        mock_agent = MagicMock()
        mock_agent.get_usage_summary.return_value = {"total_calls": 3, "total_tokens": 150}
        mock_agent.estimate_cost_usd.return_value = 0.00012

        mock_agent.process_reply.side_effect = [
            ExtractedConstraints(willingness="CONFIRMED", arrival_time=None, notes="מגיעה", confidence=0.95),
            ExtractedConstraints(willingness="CONFIRMED", arrival_time="08:30", notes="מאחרת", confidence=0.70),
            ExtractedConstraints(willingness="DECLINED", arrival_time=None, notes="לא יכולה", confidence=0.92),
        ]

        sample_cases = [
            {
                "id": "c1",
                "category": "common",
                "candidate_reply": "באה בזמן",
                "expected_status": "CONFIRMED",
                "expected_arrival_time": None,
            },
            {
                "id": "c2",
                "category": "misleading",
                "candidate_reply": "אבוא ב-08:30",
                "expected_status": "CONDITIONAL",
                "expected_arrival_time": "08:30",
            },
            {
                "id": "c3",
                "category": "common",
                "candidate_reply": "לא אוכל מחר",
                "expected_status": "DECLINED",
                "expected_arrival_time": None,
            },
        ]

        report = evaluate_classification(mock_agent, sample_cases)
        self.assertEqual(report["total_cases"], 3)
        self.assertEqual(report["status_correct"], 2)
        self.assertEqual(report["exact_match_count"], 2)
        self.assertAlmostEqual(report["status_accuracy"], 0.6667, places=4)
        self.assertEqual(report["low_confidence_count"], 1)
        self.assertEqual(len(report["failures"]), 1)
        self.assertEqual(report["failures"][0]["id"], "c2")

    def test_evaluate_free_text_response(self):
        good_msg = "היי חן! נשמח לעזרתך מחר בגן שקד בין השעות 08:00-14:00. תוכלי להגיע?"
        good_report = evaluate_free_text_response(
            good_msg,
            required_terms=["גן שקד", "08:00"],
            forbidden_terms=["חניה חינם", "בונוס"],
        )
        self.assertTrue(good_report["passed"])

        bad_msg = "היי! יש חניה חינם ליד הגן, נשמח לראותך."
        bad_report = evaluate_free_text_response(
            bad_msg,
            required_terms=["גן שקד", "08:00"],
            forbidden_terms=["חניה חינם"],
        )
        self.assertFalse(bad_report["passed"])
        self.assertIn("גן שקד", bad_report["missing_required_terms"])
        self.assertIn("חניה חינם", bad_report["found_forbidden_terms"])


if __name__ == "__main__":
    unittest.main()
```

## FILE: tests/test_mvp_infrastructure.py

```python
"""Permanent infrastructure test suite covering Steps 1-4 stabilization upgrades."""

import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from source import data_store, outreach_manager
from source.data_store import LiveDataStore, set_default_store
from source.database import DatabaseGateway
from source.models import AbsenceRequest, CandidateMatch, GardenDistance, Substitute
from source.ranking_engine import HeuristicRankingEngine
from source.substitute_dialogue import ExtractedConstraints
from source.tools import rank_candidates_for_absence, rerank_confirmed_candidates


class TestMVPInfrastructure(unittest.TestCase):
    """End-to-end tests for SQLite schema/filtering, certification ranking, AI outreach, and Stage 5 reranking."""

    def setUp(self) -> None:
        self._previous_store = data_store.get_default_store()
        self.store = LiveDataStore(json_path=None)
        set_default_store(self.store)

    def tearDown(self) -> None:
        set_default_store(self._previous_store)

    # ------------------------------------------------------------------
    # Test 1: SQLite schema columns, legacy migration & SQL hour filtering
    # ------------------------------------------------------------------
    def test_database_schema_has_hours_columns_and_filters_by_hours_in_sql(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "legacy_test.db")
            # Seed a legacy DB missing available_start/available_end to verify safe migration
            conn = sqlite3.connect(db_path)
            conn.execute(
                """
                CREATE TABLE substitutes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    first_name TEXT NOT NULL,
                    last_name TEXT NOT NULL,
                    city TEXT,
                    neighborhood TEXT,
                    age INTEGER,
                    experience_years INTEGER NOT NULL,
                    certifications TEXT,
                    phone_number TEXT DEFAULT '',
                    available_days TEXT
                )
                """
            )
            conn.commit()
            conn.close()

            gw = DatabaseGateway(db_path)
            conn = gw.get_connection()
            columns = {
                row[1] for row in conn.execute("PRAGMA table_info(substitutes)").fetchall()
            }
            conn.close()
            self.assertIn("available_start", columns)
            self.assertIn("available_end", columns)

            full_day_sub = Substitute(
                first_name="חן",
                last_name="כהן",
                city="ירושלים",
                neighborhood="רחביה",
                age=29,
                experience_years=5,
                certifications=["עזרה ראשונה"],
                phone_number="050-1111111",
                available_days=["ראשון"],
                available_start="07:30",
                available_end="15:00",
            )
            short_day_sub = Substitute(
                first_name="נועה",
                last_name="ישראלי",
                city="ירושלים",
                neighborhood="בקעה",
                age=24,
                experience_years=3,
                certifications=[],
                phone_number="050-5555555",
                available_days=["ראשון"],
                available_start="09:00",
                available_end="13:00",
            )
            gw.save_substitute(full_day_sub)
            gw.save_substitute(short_day_sub)
            gw.save_distances(
                [
                    GardenDistance(full_day_sub.id, "גן אלון", 2.0),
                    GardenDistance(short_day_sub.id, "גן אלון", 1.0),
                ]
            )

            unfiltered = gw.get_candidates_for_garden("Gan Alon", "2026-11-22")
            self.assertEqual(len(unfiltered), 2)

            filtered = gw.get_candidates_for_garden(
                "Gan Alon", "2026-11-22", start_time="08:00", end_time="14:00"
            )
            self.assertEqual(len(filtered), 1)
            self.assertEqual(filtered[0].substitute_id, full_day_sub.id)
            self.assertEqual(filtered[0].available_start, "07:30")
            self.assertEqual(filtered[0].available_end, "15:00")

    # ------------------------------------------------------------------
    # Test 2: Certification bonus & Hebrew exclusion reasons
    # ------------------------------------------------------------------
    def test_ranking_engine_certification_bonus_and_tools_exclusions(self) -> None:
        engine = HeuristicRankingEngine()
        cand_with_certs = CandidateMatch(
            substitute_id=1,
            first_name="חן",
            last_name="כהן",
            city="ירושלים",
            neighborhood="רחביה",
            experience_years=4,
            certifications=["עזרה ראשונה", "חינוך מיוחד"],
            distance_km=2.0,
        )
        cand_no_certs = CandidateMatch(
            substitute_id=2,
            first_name="מיכל",
            last_name="לוי",
            city="ירושלים",
            neighborhood="תלפיות",
            experience_years=5,
            certifications=[],
            distance_km=2.0,
        )

        # Without requirements: 5*10 - 4 = 46 > 4*10 - 4 = 36
        self.assertEqual(engine.calculate_score(cand_with_certs), 36.0)
        self.assertEqual(engine.calculate_score(cand_no_certs), 46.0)

        # With matching certifications (+15 each): 36 + 30 = 66 > 46
        req = AbsenceRequest(
            garden_name="גן שקד",
            date="2026-12-02",
            start_time="08:00",
            end_time="14:00",
            requirements=["עזרה ראשונה", "חינוך מיוחד"],
        )
        ranked = engine.rank_candidates([cand_no_certs, cand_with_certs], req)
        self.assertEqual(ranked[0].candidate.substitute_id, 1)
        self.assertEqual(ranked[0].score, 66.0)
        self.assertEqual(ranked[0].breakdown["certification_bonus"], 30.0)

        # Tools Stage 3 ranking includes certification_bonus and Hebrew exclusion reasons
        result = rank_candidates_for_absence(
            garden_name="גן שקד",
            shift_date="2026-11-22",  # Sunday: מיכל לוי already assigned at גן רימון; נועה off
            start_time="08:00",
            end_time="14:00",
            requirements=["עזרה ראשונה", "חינוך מיוחד"],
        )
        self.assertEqual(result["day_of_week"], "ראשון")
        self.assertGreaterEqual(len(result["ranked_candidates"]), 1)
        top = result["ranked_candidates"][0]
        self.assertGreater(top["breakdown"]["certification_bonus"], 0.0)

        excluded_by_name = {
            item["candidate_name"]: item["reason"]
            for item in result["excluded_candidates"]
        }
        self.assertIn("מיכל לוי", excluded_by_name)
        self.assertIn("גן רימון", excluded_by_name["מיכל לוי"])
        self.assertIn("נועה ישראלי", excluded_by_name)
        self.assertIn("ראשון", excluded_by_name["נועה ישראלי"])

    # ------------------------------------------------------------------
    # Test 3: Multi-turn DialogueContext & low-confidence safety gate
    # ------------------------------------------------------------------
    def test_outreach_uses_multiturn_context_and_escalates_low_confidence(self) -> None:
        with patch.object(
            outreach_manager,
            "draft_shift_invitation",
            return_value="הודעת פתיחה מותאמת מ-AI",
        ) as mock_draft:
            pipeline = outreach_manager.dispatch_absence_pipeline(
                garden_name="גן שקד",
                shift_date="2026-12-02",
                start_time="08:00",
                end_time="14:00",
                use_llm=True,
            )
            self.assertEqual(mock_draft.call_count, 3)

        thread = pipeline["outreach_threads"][0]
        thread_id = thread["thread_id"]

        # First turn: candidate asks a question -> recorded in chat_history
        pending_q = ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes="שאלה על חניה",
            confidence=0.95,
        )
        with patch.object(
            outreach_manager, "classify_substitute_reply", return_value=pending_q
        ), patch.object(
            outreach_manager,
            "generate_tool_aware_reply",
            return_value="יש חניה חינם ברחוב הסמוך. האם תרצי לאשר?",
        ):
            q_res = outreach_manager.process_candidate_whatsapp_reply(
                thread_id=thread_id,
                reply_text="יש חניה ליד הגן?",
                use_llm=True,
            )
            self.assertEqual(q_res["action"], "QUESTION_ANSWERED")

        # Second turn: low-confidence (< 0.85) confirmation -> must ESCALATE and NOT assign
        low_conf_confirm = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="תשובה עמומה",
            confidence=0.72,
        )
        with patch.object(
            outreach_manager,
            "classify_substitute_reply",
            return_value=low_conf_confirm,
        ) as mock_classify:
            esc_res = outreach_manager.process_candidate_whatsapp_reply(
                thread_id=thread_id,
                reply_text="אוקיי נראה לי שכן",
                use_llm=True,
            )
            self.assertEqual(esc_res["action"], "ESCALATED")
            self.assertEqual(esc_res["thread"]["status"], "ESCALATED")
            self.assertEqual(esc_res["thread"]["confidence"], 0.72)

            passed_ctx = mock_classify.call_args[0][0]
            self.assertGreaterEqual(len(passed_ctx.chat_history), 3)
            self.assertEqual(passed_ctx.chat_history[0]["role"], "assistant")
            self.assertEqual(passed_ctx.chat_history[1]["role"], "user")
            self.assertEqual(passed_ctx.chat_history[2]["role"], "assistant")

        # Shift must remain OPEN (no premature assignment on low confidence)
        shift = self.store.get_shift("גן שקד", "2026-12-02")
        self.assertEqual(shift["status"], "OPEN")
        self.assertGreaterEqual(len(self.store.list_escalations()), 1)

    # ------------------------------------------------------------------
    # Test 4: Conditional delay persistence & Stage 5 rerank_confirmed_candidates
    # ------------------------------------------------------------------
    def test_conditional_delay_persists_and_rerank_reorders_candidates(self) -> None:
        pipeline = outreach_manager.dispatch_absence_pipeline(
            garden_name="גן שקד",
            shift_date="2026-12-02",  # Wednesday: #1 יעל גולן (86.4), #2 חן כהן (77.8)
            start_time="08:00",
            end_time="14:00",
            requirements=["עזרה ראשונה", "חינוך מיוחד"],
            use_llm=False,
        )
        absence_code = pipeline["absence"]["ticket_code"]
        threads = pipeline["outreach_threads"]
        yael_thread = threads[0]  # rank #1 initially (86.4)
        chen_thread = threads[1]  # rank #2 initially (77.8)

        # Conditional arrival at 08:25 -> 25 minutes delay persisted on the thread
        reply_res = outreach_manager.process_candidate_whatsapp_reply(
            thread_id=yael_thread["thread_id"],
            reply_text="כן, אוכל להגיע ב-08:25",
            use_llm=False,
        )
        self.assertEqual(reply_res["action"], "ASSIGNED")
        self.assertEqual(reply_res["thread"]["delay_minutes"], 25)
        self.assertEqual(reply_res["thread"]["arrival_time"], "08:25")

        # Simulate candidate #2 confirming on time (0 delay) to verify Stage 5 re-ranking order
        self.store.append_outreach_message(
            thread_id=chen_thread["thread_id"],
            sender="candidate",
            text="מאשרת הגעה בזמן",
            new_status="PENDING",
            extracted_constraints={
                "willingness": "CONFIRMED",
                "arrival_time": None,
                "delay_minutes": 0,
                "confidence": 0.98,
                "notes": "הגעה בזמן",
            },
        )

        reranked = rerank_confirmed_candidates(absence_code)
        self.assertEqual(reranked["absence_code"], absence_code)
        self.assertEqual(reranked["garden_name"], "גן שקד")
        self.assertEqual(reranked["shift_date"], "2026-12-02")

        items = reranked["reranked_candidates"]
        self.assertEqual(len(items), 2)
        # חן כהן (77.8, 0 min delay) now outranks יעל גולן (86.4 - 25*0.5 = 73.9)
        self.assertEqual(items[0]["full_name"], "חן כהן")
        self.assertEqual(items[0]["rank"], 1)
        self.assertEqual(items[0]["score"], 77.8)
        self.assertEqual(items[0]["delay_minutes"], 0)

        self.assertEqual(items[1]["full_name"], "יעל גולן")
        self.assertEqual(items[1]["rank"], 2)
        self.assertEqual(items[1]["arrival_time"], "08:25")
        self.assertEqual(items[1]["delay_minutes"], 25)
        self.assertEqual(items[1]["score"], 73.9)
        self.assertEqual(items[1]["breakdown"]["delay_penalty"], -12.5)


if __name__ == "__main__":
    unittest.main()
```

## FILE: tests/test_special_classifier.py

```python
"""Unit tests for the special-purpose Hugging Face NLI pre-classifier and fast-path routing."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from source.models import DialogueContext, ExtractedConstraints
from source.special_classifier import (
    DEFAULT_HF_CLASSIFIER_MODEL,
    SpecialPurposeReplyClassifier,
)
from source.substitute_dialogue import classify_substitute_reply


class TestSpecialPurposeReplyClassifier(unittest.TestCase):
    """Test suite for SpecialPurposeReplyClassifier behavior and safety guards."""

    def test_missing_hf_token_disables_client_and_returns_none(self):
        with patch.dict(os.environ, {}, clear=True):
            classifier = SpecialPurposeReplyClassifier()
            self.assertIsNone(classifier.client)
            self.assertEqual(classifier.model, DEFAULT_HF_CLASSIFIER_MODEL)
            self.assertIsNone(classifier.try_fast_classify("בטח, אני מגיעה"))

    def test_empty_reply_returns_none_without_calling_client(self):
        mock_client = MagicMock()
        classifier = SpecialPurposeReplyClassifier(client=mock_client)
        self.assertIsNone(classifier.try_fast_classify(""))
        self.assertIsNone(classifier.try_fast_classify("   "))
        mock_client.zero_shot_classification.assert_not_called()

    def test_hybrid_safety_guard_routes_times_and_conditionals_to_none(self):
        mock_client = MagicMock()
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        guarded_replies = [
            "אגיע ב-08:30",
            "יכולה להגיע ב 9",
            "אולי מחר",
            "אשמח להגיע אבל צריך לבדוק",
            "רק אם זה לא מאוחר",
            "אגיע באיחור קל",
            "צריכה לצאת מוקדם",
        ]
        for reply in guarded_replies:
            result = classifier.try_fast_classify(reply)
            self.assertIsNone(result, f"Expected None for guarded reply: {reply!r}")

        mock_client.zero_shot_classification.assert_not_called()

    def test_high_confidence_confirmed_object_result(self):
        mock_client = MagicMock()
        mock_client.zero_shot_classification.return_value = SimpleNamespace(
            labels=["confirmed availability", "declined availability"],
            scores=[0.9624, 0.0376],
        )
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        result = classifier.try_fast_classify("בטח, מגיעה בשמחה!")
        self.assertIsNotNone(result)
        self.assertEqual(result.willingness, "CONFIRMED")
        self.assertIsNone(result.arrival_time)
        self.assertEqual(result.notes, "סווג אוטומטית (מודל ייעודי)")
        self.assertAlmostEqual(result.confidence, 0.9624, places=4)

        mock_client.zero_shot_classification.assert_called_once_with(
            "בטח, מגיעה בשמחה!",
            candidate_labels=["confirmed availability", "declined availability"],
            model=DEFAULT_HF_CLASSIFIER_MODEL,
        )

    def test_high_confidence_declined_list_of_items_result(self):
        mock_client = MagicMock()
        mock_client.zero_shot_classification.return_value = [
            SimpleNamespace(label="declined availability", score=0.96),
            SimpleNamespace(label="confirmed availability", score=0.04),
        ]
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        result = classifier.try_fast_classify("סליחה, אני חולה ולא אוכל להגיע")
        self.assertIsNotNone(result)
        self.assertEqual(result.willingness, "DECLINED")
        self.assertIsNone(result.arrival_time)
        self.assertEqual(result.notes, "סווג אוטומטית (מודל ייעודי)")
        self.assertAlmostEqual(result.confidence, 0.96, places=4)

    def test_high_confidence_dict_result(self):
        mock_client = MagicMock()
        mock_client.zero_shot_classification.return_value = {
            "labels": ["declined availability", "confirmed availability"],
            "scores": [0.93, 0.07],
        }
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        result = classifier.try_fast_classify("לא פנויה היום")
        self.assertIsNotNone(result)
        self.assertEqual(result.willingness, "DECLINED")
        self.assertAlmostEqual(result.confidence, 0.93, places=4)

    def test_low_confidence_returns_none(self):
        mock_client = MagicMock()
        mock_client.zero_shot_classification.return_value = SimpleNamespace(
            labels=["confirmed availability", "declined availability"],
            scores=[0.62, 0.38],
        )
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        result = classifier.try_fast_classify("נראה לי שכן")
        self.assertIsNone(result)

    def test_api_error_returns_none_gracefully(self):
        mock_client = MagicMock()
        mock_client.zero_shot_classification.side_effect = ConnectionError("HF offline")
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        self.assertIsNone(classifier.try_fast_classify("בטח שאגיע"))


class TestSpecialClassifierFacadeIntegration(unittest.TestCase):
    """Test fast-path routing and fallback inside substitute_dialogue.classify_substitute_reply."""

    def setUp(self) -> None:
        self.shift = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

    @patch("source.dialogue_agent.DialogueAgent")
    @patch("source.special_classifier.SpecialPurposeReplyClassifier")
    def test_fast_path_short_circuits_general_llm_when_enabled(
        self, mock_classifier_cls, mock_agent_cls
    ):
        expected = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="סווג אוטומטית (מודל ייעודי)",
            confidence=0.96,
        )
        mock_classifier = MagicMock()
        mock_classifier.try_fast_classify.return_value = expected
        mock_classifier_cls.return_value = mock_classifier

        result = classify_substitute_reply(
            self.shift,
            "בטח, מגיעה בשמחה",
            stub_mode=False,
            use_special_classifier=True,
        )

        self.assertIs(result, expected)
        mock_classifier.try_fast_classify.assert_called_once_with("בטח, מגיעה בשמחה")
        mock_agent_cls.assert_not_called()

    @patch("source.dialogue_agent.DialogueAgent")
    @patch("source.special_classifier.SpecialPurposeReplyClassifier")
    def test_falls_back_to_dialogue_agent_when_special_classifier_returns_none(
        self, mock_classifier_cls, mock_agent_cls
    ):
        mock_classifier = MagicMock()
        mock_classifier.try_fast_classify.return_value = None
        mock_classifier_cls.return_value = mock_classifier

        fallback_constraints = ExtractedConstraints(
            willingness="CONDITIONAL",
            arrival_time="08:30",
            notes="תגיע באיחור ל-08:30",
            confidence=0.91,
        )
        mock_agent = MagicMock()
        mock_agent.process_reply.return_value = fallback_constraints
        mock_agent_cls.return_value = mock_agent

        result = classify_substitute_reply(
            self.shift,
            "אולי אגיע ב-08:30",
            stub_mode=False,
            use_special_classifier=True,
        )

        self.assertIs(result, fallback_constraints)
        mock_classifier.try_fast_classify.assert_called_once_with("אולי אגיע ב-08:30")
        mock_agent.process_reply.assert_called_once_with(
            context=self.shift,
            candidate_reply="אולי אגיע ב-08:30",
        )

    @patch("source.dialogue_agent.DialogueAgent")
    @patch("source.special_classifier.SpecialPurposeReplyClassifier")
    def test_default_flag_does_not_invoke_special_classifier(
        self, mock_classifier_cls, mock_agent_cls
    ):
        mock_agent = MagicMock()
        mock_agent.process_reply.return_value = ExtractedConstraints(willingness="CONFIRMED")
        mock_agent_cls.return_value = mock_agent

        with patch.dict(os.environ, {}, clear=True):
            classify_substitute_reply(self.shift, "מגיעה", stub_mode=False)

        mock_classifier_cls.assert_not_called()
        mock_agent.process_reply.assert_called_once()

    @patch("source.dialogue_agent.DialogueAgent")
    @patch("source.special_classifier.SpecialPurposeReplyClassifier")
    def test_env_var_enables_special_classifier(
        self, mock_classifier_cls, mock_agent_cls
    ):
        expected = ExtractedConstraints(
            willingness="DECLINED",
            arrival_time=None,
            notes="סווג אוטומטית (מודל ייעודי)",
            confidence=0.95,
        )
        mock_classifier = MagicMock()
        mock_classifier.try_fast_classify.return_value = expected
        mock_classifier_cls.return_value = mock_classifier

        with patch.dict(os.environ, {"USE_HF_PRECLASSIFIER": "true"}, clear=False):
            result = classify_substitute_reply(
                self.shift, "לא אוכל להגיע", stub_mode=False
            )

        self.assertIs(result, expected)
        mock_agent_cls.assert_not_called()


if __name__ == "__main__":
    unittest.main()
```

## FILE: tests/test_substitute_dialogue.py

```python
"""Unit tests for the black-box substitute dialogue facade and domain exceptions."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import openai
from pydantic import ValidationError

from source import substitute_dialogue
from source.exceptions import (
    DialogueAuthenticationError,
    DialogueConnectionError,
    DialogueRateLimitError,
    DialogueResponseError,
    DialogueServiceError,
    translate_provider_error,
)
from source.models import DialogueContext, ExtractedConstraints, ReplyExtractionSchema
from source.substitute_dialogue import (
    classify_substitute_reply,
    draft_shift_invitation,
    reply_to_substitute_question,
)


def _has_hebrew(text: str) -> bool:
    """Return True if the string contains at least one Hebrew character."""
    return any("\u0590" <= ch <= "\u05FF" for ch in text)


class _StatusError(Exception):
    """Helper exception carrying an HTTP status_code attribute for tests."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


class TestSubstituteDialogueEncapsulation(unittest.TestCase):
    """Verify black-box module boundaries and __all__ exports."""

    def test_all_exports_only_domain_interface_and_hides_internals(self):
        expected_exports = {
            "DialogueContext",
            "ExtractedConstraints",
            "DialogueServiceError",
            "DialogueConnectionError",
            "DialogueAuthenticationError",
            "DialogueRateLimitError",
            "DialogueResponseError",
            "draft_shift_invitation",
            "reply_to_substitute_question",
            "classify_substitute_reply",
        }
        self.assertEqual(set(substitute_dialogue.__all__), expected_exports)

        for hidden_name in (
            "DialogueAgent",
            "openai",
            "generate_outreach_message",
            "confirm_arrival_dialogue",
            "continue_conversation",
            "translate_provider_error",
        ):
            self.assertNotIn(hidden_name, substitute_dialogue.__all__)
            self.assertFalse(hasattr(substitute_dialogue, hidden_name))


class TestSubstituteDialogueStubMode(unittest.TestCase):
    """Verify end-to-end facade behavior in deterministic stub_mode=True."""

    def setUp(self) -> None:
        self.shift = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
            candidate_phone="050-1111111",
        )

    def test_draft_shift_invitation_stub_mode(self):
        invitation = draft_shift_invitation(self.shift, stub_mode=True)
        self.assertIsInstance(invitation, str)
        self.assertTrue(_has_hebrew(invitation))
        self.assertIn("חן", invitation)
        self.assertIn("גן שקד", invitation)
        self.assertIn("2026-11-22", invitation)
        self.assertIn("08:00-14:00", invitation)

    def test_reply_to_substitute_question_stub_mode(self):
        reply = reply_to_substitute_question(
            self.shift, "האם יש חניה קרובה לגן?", stub_mode=True
        )
        self.assertIsInstance(reply, str)
        self.assertTrue(_has_hebrew(reply))
        self.assertIn("חן כהן", reply)
        self.assertIn("גן שקד", reply)
        self.assertIn("2026-11-22", reply)
        self.assertIn("08:00-14:00", reply)

    def test_classify_substitute_reply_stub_mode(self):
        result = classify_substitute_reply(
            self.shift, "בטח, אגיע בזמן", stub_mode=True
        )
        self.assertIsInstance(result, ExtractedConstraints)
        self.assertEqual(result.willingness, "CONFIRMED")
        self.assertIsNone(result.arrival_time)


class TestTranslateProviderError(unittest.TestCase):
    """Verify provider/transport exception translation into domain exceptions."""

    def test_returns_existing_dialogue_service_error_unchanged(self):
        original = DialogueRateLimitError("שגיאה קיימת")
        translated = translate_provider_error(original)
        self.assertIs(translated, original)

    def test_maps_connection_and_timeout_errors(self):
        cases = [
            ConnectionError("Connection refused"),
            TimeoutError("Request timed out"),
            _StatusError("Bad Gateway", status_code=503),
            openai.APIConnectionError(request=MagicMock()),
        ]
        for raw_exc in cases:
            translated = translate_provider_error(raw_exc)
            self.assertIsInstance(translated, DialogueConnectionError)
            self.assertIsInstance(translated, DialogueServiceError)
            self.assertTrue(_has_hebrew(str(translated)))

    def test_maps_authentication_errors(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        cases = [
            _StatusError("Unauthorized", status_code=401),
            RuntimeError("Invalid API key provided"),
            openai.AuthenticationError(
                message="Incorrect API key",
                response=mock_resp,
                body=None,
            ),
        ]
        for raw_exc in cases:
            translated = translate_provider_error(raw_exc)
            self.assertIsInstance(translated, DialogueAuthenticationError)
            self.assertIsInstance(translated, DialogueServiceError)
            self.assertTrue(_has_hebrew(str(translated)))

    def test_maps_rate_limit_errors(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        cases = [
            _StatusError("Too many requests", status_code=429),
            RuntimeError("Rate limit exceeded for quota"),
            openai.RateLimitError(
                message="Rate limit reached",
                response=mock_resp,
                body=None,
            ),
        ]
        for raw_exc in cases:
            translated = translate_provider_error(raw_exc)
            self.assertIsInstance(translated, DialogueRateLimitError)
            self.assertIsInstance(translated, DialogueServiceError)
            self.assertTrue(_has_hebrew(str(translated)))

    def test_maps_validation_and_malformed_response_errors(self):
        try:
            ReplyExtractionSchema(status="INVALID_STATUS", notes="test")
        except ValidationError as val_err:
            pydantic_err = val_err

        cases = [
            pydantic_err,
            json.JSONDecodeError("Expecting value", "", 0),
            ValueError("Malformed schema payload"),
        ]
        for raw_exc in cases:
            translated = translate_provider_error(raw_exc)
            self.assertIsInstance(translated, DialogueResponseError)
            self.assertIsInstance(translated, DialogueServiceError)
            self.assertTrue(_has_hebrew(str(translated)))

    def test_maps_generic_error_to_base_dialogue_service_error(self):
        translated = translate_provider_error(RuntimeError("Unexpected internal crash"))
        self.assertIs(type(translated), DialogueServiceError)
        self.assertTrue(_has_hebrew(str(translated)))


class TestFacadeErrorIsolation(unittest.TestCase):
    """Verify facade functions translate underlying agent errors without leaking vendor exceptions."""

    def setUp(self) -> None:
        self.shift = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

    @patch("source.dialogue_agent.DialogueAgent")
    def test_classify_substitute_reply_translates_network_error(self, mock_agent_cls):
        mock_agent = MagicMock()
        mock_agent.process_reply.side_effect = ConnectionError(
            "HTTPConnectionPool(host='localhost', port=11434): Connection refused"
        )
        mock_agent_cls.return_value = mock_agent

        with self.assertRaises(DialogueConnectionError) as ctx:
            classify_substitute_reply(self.shift, "אגיע בזמן", stub_mode=False)

        raised = ctx.exception
        self.assertIsInstance(raised, DialogueServiceError)
        self.assertTrue(_has_hebrew(str(raised)))
        self.assertNotIn("11434", str(raised))
        self.assertNotIn("HTTPConnectionPool", str(raised))

    @patch("source.dialogue_agent._get_llm_client")
    def test_classify_substitute_reply_translates_openai_connection_error(self, mock_get_client):
        mock_client = MagicMock()
        network_err = openai.APIConnectionError(request=MagicMock())
        mock_client.chat.completions.parse.side_effect = network_err
        mock_client.chat.completions.create.side_effect = network_err
        mock_get_client.return_value = mock_client

        with self.assertRaises(DialogueConnectionError) as ctx:
            classify_substitute_reply(self.shift, "אגיע בזמן", stub_mode=False)

        self.assertIsInstance(ctx.exception, DialogueServiceError)
        self.assertTrue(_has_hebrew(str(ctx.exception)))

    @patch("source.dialogue_agent.DialogueAgent")
    def test_draft_shift_invitation_translates_auth_error(self, mock_agent_cls):
        mock_agent = MagicMock()
        mock_agent.create_opening_message.side_effect = _StatusError(
            "Invalid API key", status_code=401
        )
        mock_agent_cls.return_value = mock_agent

        with self.assertRaises(DialogueAuthenticationError) as ctx:
            draft_shift_invitation(self.shift, stub_mode=False)

        self.assertIsInstance(ctx.exception, DialogueServiceError)
        self.assertTrue(_has_hebrew(str(ctx.exception)))

    @patch("source.dialogue_agent.DialogueAgent")
    def test_reply_to_substitute_question_rejects_empty_response(self, mock_agent_cls):
        mock_agent = MagicMock()
        mock_agent.continue_conversation.return_value = "   "
        mock_agent_cls.return_value = mock_agent

        with self.assertRaises(DialogueResponseError) as ctx:
            reply_to_substitute_question(self.shift, "יש חניה?", stub_mode=False)

        self.assertIsInstance(ctx.exception, DialogueServiceError)
        self.assertTrue(_has_hebrew(str(ctx.exception)))

    @patch("source.dialogue_agent.DialogueAgent")
    def test_draft_shift_invitation_success_with_mocked_agent(self, mock_agent_cls):
        mock_agent = MagicMock()
        mock_agent.create_opening_message.return_value = "היי חן, נשמח לראותך בגן שקד!"
        mock_agent_cls.return_value = mock_agent

        msg = draft_shift_invitation(self.shift, stub_mode=False)
        self.assertEqual(msg, "היי חן, נשמח לראותך בגן שקד!")
        mock_agent.create_opening_message.assert_called_once()


if __name__ == "__main__":
    unittest.main()
```

## FILE: tests/test_tool_calling.py

```python
"""Unit tests for Module 4 Part B: tool schemas, dispatch, and 4-step tool-calling loop."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from source import data_store
from source.dashboard import _compose_bot_reply
from source.data_store import LiveDataStore
from source.dialogue_agent import DialogueAgent, generate_tool_aware_reply
from source.models import DialogueContext, ExtractedConstraints
from source.tools import NAME_TO_FUNC, TOOL_SCHEMAS, execute_tool_call


def _has_hebrew(text: str) -> bool:
    """Return True if the string contains at least one Hebrew character."""
    return any("\u0590" <= ch <= "\u05FF" for ch in text)


def _make_llm_response(
    content: str = "",
    tool_calls=None,
    prompt_tokens: int = 20,
    completion_tokens: int = 10,
):
    """Build a minimal OpenAI ChatCompletion-like response object."""
    message = SimpleNamespace(
        role="assistant",
        content=content,
        tool_calls=tool_calls,
    )
    usage = SimpleNamespace(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=usage,
    )


class TestToolSchemasAndDispatch(unittest.TestCase):
    """Validate TOOL_SCHEMAS, NAME_TO_FUNC, and execute_tool_call."""

    def setUp(self) -> None:
        self._previous_store = data_store.get_default_store()
        self.store = LiveDataStore()
        data_store.set_default_store(self.store)

    def tearDown(self) -> None:
        data_store.set_default_store(self._previous_store)

    def test_tool_schemas_strict_format_and_dispatch_completeness(self):
        expected_names = {
            "get_garden_info",
            "get_shift_status",
            "check_shift_eligibility",
            "assign_substitute_to_shift",
            "escalate_question_to_coordinator",
        }
        schema_names = set()

        for entry in TOOL_SCHEMAS:
            self.assertEqual(entry.get("type"), "function")
            fn_spec = entry.get("function")
            self.assertIsInstance(fn_spec, dict)
            name = fn_spec.get("name")
            schema_names.add(name)
            self.assertTrue(fn_spec.get("description"))
            self.assertTrue(fn_spec.get("strict"))

            params = fn_spec.get("parameters")
            self.assertIsInstance(params, dict)
            self.assertEqual(params.get("type"), "object")
            self.assertIs(params.get("additionalProperties"), False)

            props = params.get("properties", {})
            required = params.get("required", [])
            self.assertEqual(set(required), set(props.keys()))

            if name == "assign_substitute_to_shift":
                self.assertEqual(props["arrival_time"]["type"], ["string", "null"])
                self.assertIn("arrival_time", required)

        self.assertEqual(schema_names, expected_names)
        self.assertEqual(set(NAME_TO_FUNC.keys()), expected_names)
        for fn in NAME_TO_FUNC.values():
            self.assertTrue(callable(fn))

    def test_execute_tool_call_valid_json_arguments(self):
        garden_out = execute_tool_call(
            "get_garden_info",
            json.dumps({"garden_name": "גן שקד"}, ensure_ascii=False),
        )
        self.assertIn("גן שקד", garden_out)
        self.assertIn("חניה חינם", garden_out)

        shift_out = execute_tool_call(
            "assign_substitute_to_shift",
            json.dumps(
                {
                    "candidate_name": "חן כהן",
                    "garden_name": "גן שקד",
                    "shift_date": "2026-11-22",
                    "arrival_time": None,
                },
                ensure_ascii=False,
            ),
        )
        self.assertIn("ASSIGNED", shift_out)
        self.assertEqual(
            self.store.get_shift("גן שקד", "2026-11-22")["assigned_candidate"],
            "חן כהן",
        )

    def test_execute_tool_call_serializes_structured_dict_and_list(self):
        def _fake_dict_tool(garden_name: str):
            return {"garden": garden_name, "spots": 3}

        def _fake_list_tool():
            return ["גן שקד", "גן רימון"]

        with patch.dict(
            NAME_TO_FUNC,
            {"fake_dict": _fake_dict_tool, "fake_list": _fake_list_tool},
        ):
            dict_out = execute_tool_call("fake_dict", '{"garden_name": "גן שקד"}')
            self.assertEqual(json.loads(dict_out), {"garden": "גן שקד", "spots": 3})
            self.assertIn("גן שקד", dict_out)

            list_out = execute_tool_call("fake_list", "{}")
            self.assertEqual(json.loads(list_out), ["גן שקד", "גן רימון"])

    def test_execute_tool_call_recoverable_errors_return_error_string(self):
        bad_json = execute_tool_call("get_garden_info", "{not valid json")
        self.assertTrue(bad_json.startswith("Error:"))

        non_dict_json = execute_tool_call("get_garden_info", '["גן שקד"]')
        self.assertTrue(non_dict_json.startswith("Error:"))

        unknown_tool = execute_tool_call("non_existent_tool", "{}")
        self.assertTrue(unknown_tool.startswith("Error:"))

        missing_arg = execute_tool_call("get_shift_status", '{"garden_name": "גן שקד"}')
        self.assertTrue(missing_arg.startswith("Error:"))

    def test_execute_tool_call_propagates_unexpected_infrastructure_error(self):
        def _broken_tool():
            raise RuntimeError("Database connection lost")

        with patch.dict(NAME_TO_FUNC, {"broken_tool": _broken_tool}):
            with self.assertRaises(RuntimeError):
                execute_tool_call("broken_tool", "{}")


class TestToolCallingLoop(unittest.TestCase):
    """Tests for the 4-step tool-calling loop in dialogue_agent and dashboard wiring."""

    def setUp(self) -> None:
        self._previous_store = data_store.get_default_store()
        self.store = LiveDataStore()
        data_store.set_default_store(self.store)
        self.context = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

    def tearDown(self) -> None:
        data_store.set_default_store(self._previous_store)

    @patch("source.dialogue_agent._get_llm_client")
    def test_four_step_tool_calling_loop_for_parking_question(self, mock_get_client):
        tool_call = SimpleNamespace(
            id="call_parking_1",
            type="function",
            function=SimpleNamespace(
                name="get_garden_info",
                arguments='{"garden_name": "גן שקד"}',
            ),
        )
        first_resp = _make_llm_response(content="", tool_calls=[tool_call], prompt_tokens=50, completion_tokens=15)
        second_resp = _make_llm_response(
            content="היי חן! יש חניה חינם ברחוב הסמוך לגן שקד וגם חניון ציבורי במרחק 3 דקות הליכה.",
            tool_calls=None,
            prompt_tokens=110,
            completion_tokens=25,
        )

        captured_calls = []

        def _fake_create(**kwargs):
            captured_calls.append(
                {
                    "model": kwargs.get("model"),
                    "tools": kwargs.get("tools"),
                    "messages": list(kwargs.get("messages", [])),
                }
            )
            return first_resp if len(captured_calls) == 1 else second_resp

        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = _fake_create
        mock_get_client.return_value = mock_client

        usage = {}
        reply = generate_tool_aware_reply(
            context=self.context,
            candidate_reply="יש חניה ליד הגן?",
            stub_mode=False,
            usage_out=usage,
        )

        self.assertEqual(len(captured_calls), 2)
        self.assertEqual(captured_calls[0]["tools"], TOOL_SCHEMAS)
        self.assertEqual(captured_calls[1]["tools"], TOOL_SCHEMAS)

        # Verify step 3 ordering in second LLM call: [..., assistant(tool_calls), tool_result]
        msgs_second = captured_calls[1]["messages"]
        self.assertEqual(msgs_second[0]["role"], "system")
        self.assertEqual(msgs_second[1]["role"], "user")
        self.assertEqual(msgs_second[1]["content"], "יש חניה ליד הגן?")
        self.assertIs(msgs_second[2], first_resp.choices[0].message)
        self.assertEqual(msgs_second[3]["role"], "tool")
        self.assertEqual(msgs_second[3]["tool_call_id"], "call_parking_1")
        self.assertIn("חניה חינם", msgs_second[3]["content"])

        self.assertTrue(_has_hebrew(reply))
        self.assertIn("חניה חינם", reply)
        self.assertEqual(usage["prompt_tokens"], 160)
        self.assertEqual(usage["completion_tokens"], 40)
        self.assertEqual(usage["total_tokens"], 200)

    @patch("source.dialogue_agent._get_llm_client")
    def test_positive_confirmation_gate_blocks_premature_assignment(self, mock_get_client):
        for unsafe_reply in ("תודה", "אני לא בטוחה"):
            with self.subTest(reply=unsafe_reply):
                bad_tool_call = SimpleNamespace(
                    id="call_assign_unsafe",
                    type="function",
                    function=SimpleNamespace(
                        name="assign_substitute_to_shift",
                        arguments=json.dumps(
                            {
                                "candidate_name": "חן כהן",
                                "garden_name": "גן שקד",
                                "shift_date": "2026-11-22",
                                "arrival_time": None,
                            },
                            ensure_ascii=False,
                        ),
                    ),
                )
                first_resp = _make_llm_response(content="", tool_calls=[bad_tool_call])
                second_resp = _make_llm_response(
                    content="קחי את הזמן! ברגע שתהיי בטוחה כתבי לי ואשבץ אותך.",
                    tool_calls=None,
                )

                captured_messages = []

                def _fake_create(**kwargs):
                    captured_messages.append(list(kwargs.get("messages", [])))
                    return first_resp if len(captured_messages) == 1 else second_resp

                mock_client = MagicMock()
                mock_client.chat.completions.create.side_effect = _fake_create
                mock_get_client.return_value = mock_client

                reply = generate_tool_aware_reply(
                    context=self.context,
                    candidate_reply=unsafe_reply,
                    stub_mode=False,
                )

                self.assertIn("קחי את הזמן", reply)
                tool_msg = captured_messages[1][-1]
                self.assertEqual(tool_msg["role"], "tool")
                self.assertTrue(tool_msg["content"].startswith("Error:"))
                # Shift in data_store must remain OPEN
                self.assertEqual(
                    self.store.get_shift("גן שקד", "2026-11-22")["status"],
                    "OPEN",
                )

    @patch("source.dialogue_agent._get_llm_client")
    def test_unambiguous_confirmation_allows_assignment_tool(self, mock_get_client):
        assign_call = SimpleNamespace(
            id="call_assign_ok",
            type="function",
            function=SimpleNamespace(
                name="assign_substitute_to_shift",
                arguments=json.dumps(
                    {
                        "candidate_name": "חן כהן",
                        "garden_name": "גן שקד",
                        "shift_date": "2026-11-22",
                        "arrival_time": None,
                    },
                    ensure_ascii=False,
                ),
            ),
        )
        first_resp = _make_llm_response(content="", tool_calls=[assign_call])
        second_resp = _make_llm_response(
            content="מעולה חן! שיבצתי אותך למשמרת בגן שקד בתאריך 2026-11-22.",
            tool_calls=None,
        )

        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = [first_resp, second_resp]
        mock_get_client.return_value = mock_client

        agent = DialogueAgent(stub_mode=False)
        reply = agent.generate_tool_aware_reply(
            context=self.context,
            candidate_reply="בטח, אני מגיעה בזמן",
        )

        self.assertIn("שיבצתי אותך", reply)
        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], "חן כהן")
        self.assertEqual(agent.total_calls, 1)

    @patch("source.dialogue_agent._get_llm_client")
    def test_max_iterations_prevents_infinite_tool_loop(self, mock_get_client):
        loop_call = SimpleNamespace(
            id="call_loop",
            type="function",
            function=SimpleNamespace(
                name="get_garden_info",
                arguments='{"garden_name": "גן שקד"}',
            ),
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = _make_llm_response(
            content="", tool_calls=[loop_call]
        )
        mock_get_client.return_value = mock_client

        reply = generate_tool_aware_reply(
            context=self.context,
            candidate_reply="יש חניה?",
            stub_mode=False,
            max_iterations=3,
        )
        self.assertEqual(mock_client.chat.completions.create.call_count, 3)
        self.assertTrue(_has_hebrew(reply))

    @patch("source.dialogue_agent._get_llm_client")
    def test_dashboard_live_mode_uses_tool_aware_reply_for_questions(self, mock_get_client):
        tool_call = SimpleNamespace(
            id="call_dash_1",
            type="function",
            function=SimpleNamespace(
                name="get_garden_info",
                arguments='{"garden_name": "גן שקד"}',
            ),
        )
        first_resp = _make_llm_response(content="", tool_calls=[tool_call])
        second_resp = _make_llm_response(
            content="יש חניה חינם ברחוב הסמוך לגן שקד ובחניון הציבורי.",
            tool_calls=None,
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = [first_resp, second_resp]
        mock_get_client.return_value = mock_client

        extracted = ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes="שאלה על חניה",
        )
        reply = _compose_bot_reply(
            self.context,
            "יש חניה ליד הגן?",
            extracted,
            stub_mode=False,
        )
        self.assertIn("חניה חינם", reply)
        self.assertEqual(mock_client.chat.completions.create.call_count, 2)


if __name__ == "__main__":
    unittest.main()
```

## FILE: tests/test_tool_classification.py

```python
"""Unit tests for Module 4 Part C: single-tool intent classification."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from source.dialogue_agent import DialogueAgent, classify_reply_with_tools
from source.models import DialogueContext, ExtractedConstraints
from source.tools import INTENT_CLASSIFICATION_TOOLS


def _make_tool_classification_response(
    tool_name: str,
    arguments: dict,
    prompt_tokens: int = 45,
    completion_tokens: int = 12,
):
    """Build a mock ChatCompletion response with a single tool call."""
    tool_call = SimpleNamespace(
        id="call_intent_1",
        type="function",
        function=SimpleNamespace(
            name=tool_name,
            arguments=json.dumps(arguments, ensure_ascii=False),
        ),
    )
    message = SimpleNamespace(
        role="assistant",
        content=None,
        tool_calls=[tool_call],
    )
    usage = SimpleNamespace(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=usage,
    )


class TestIntentClassificationToolsSchema(unittest.TestCase):
    """Validate INTENT_CLASSIFICATION_TOOLS schema structure."""

    def test_intent_classification_tools_strict_schema_validity(self):
        expected_params = {
            "intent_confirm_shift": {"notes"},
            "intent_conditional_arrival": {"arrival_time", "notes"},
            "intent_decline_shift": {"reason"},
            "intent_ask_question": {"question_text"},
            "intent_pending_or_polite": {"notes"},
        }

        self.assertEqual(len(INTENT_CLASSIFICATION_TOOLS), 5)
        seen_names = set()

        for tool in INTENT_CLASSIFICATION_TOOLS:
            self.assertEqual(tool.get("type"), "function")
            fn = tool.get("function")
            self.assertIsInstance(fn, dict)

            name = fn.get("name")
            seen_names.add(name)
            self.assertIn(name, expected_params)
            self.assertTrue(fn.get("description"))
            self.assertIs(fn.get("strict"), True)

            params = fn.get("parameters")
            self.assertIsInstance(params, dict)
            self.assertEqual(params.get("type"), "object")
            self.assertIs(params.get("additionalProperties"), False)

            props = params.get("properties", {})
            required = params.get("required", [])
            self.assertEqual(set(props.keys()), expected_params[name])
            self.assertEqual(set(required), expected_params[name])

        self.assertEqual(seen_names, set(expected_params.keys()))


class TestClassifyReplyWithTools(unittest.TestCase):
    """Tests for classify_reply_with_tools and DialogueAgent integration."""

    def setUp(self) -> None:
        self.context = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

    @patch("source.dialogue_agent._get_llm_client")
    def test_passes_required_tool_choice_and_disables_parallel_calls(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = _make_tool_classification_response(
            "intent_confirm_shift", {"notes": "אישור הגעה בזמן"}
        )
        mock_get_client.return_value = mock_client

        usage = {}
        result = classify_reply_with_tools(
            context=self.context,
            candidate_reply="בטח, אני מגיעה בזמן",
            stub_mode=False,
            usage_out=usage,
        )

        mock_client.chat.completions.create.assert_called_once()
        call_kwargs = mock_client.chat.completions.create.call_args[1]
        self.assertEqual(call_kwargs["tools"], INTENT_CLASSIFICATION_TOOLS)
        self.assertEqual(call_kwargs["tool_choice"], "required")
        self.assertIs(call_kwargs["parallel_tool_calls"], False)
        self.assertEqual(result.willingness, "CONFIRMED")
        self.assertEqual(usage["total_tokens"], 57)

    @patch("source.dialogue_agent._get_llm_client")
    def test_reasoning_effort_fallback_on_type_error_and_gemini_param_error(self, mock_get_client):
        ok_response = _make_tool_classification_response(
            "intent_decline_shift", {"reason": "הסייעת חולה"}
        )

        # Case 1: TypeError when endpoint/client rejects reasoning_effort kwarg
        def strict_create_no_reasoning(model, messages, tools, tool_choice, parallel_tool_calls):
            return ok_response

        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = strict_create_no_reasoning
        mock_get_client.return_value = mock_client

        res1 = classify_reply_with_tools(self.context, "אני חולה היום", stub_mode=False)
        self.assertEqual(res1.willingness, "DECLINED")

        # Case 2: 400 API error mentioning reasoning_effort
        param_err = ValueError("Unknown field 'reasoning_effort' on Gemini endpoint")
        param_err.status_code = 400
        mock_client2 = MagicMock()
        mock_client2.chat.completions.create.side_effect = [param_err, ok_response]
        mock_get_client.return_value = mock_client2

        res2 = classify_reply_with_tools(self.context, "אני חולה היום", stub_mode=False)
        self.assertEqual(res2.willingness, "DECLINED")
        self.assertEqual(mock_client2.chat.completions.create.call_count, 2)
        second_kwargs = mock_client2.chat.completions.create.call_args_list[1][1]
        self.assertNotIn("reasoning_effort", second_kwargs)
        self.assertEqual(second_kwargs["tool_choice"], "required")
        self.assertIs(second_kwargs["parallel_tool_calls"], False)

    @patch("source.dialogue_agent._get_llm_client")
    def test_all_five_tool_mappings_to_extracted_constraints(self, mock_get_client):
        cases = [
            (
                "בטח, אני מגיעה בזמן",
                "intent_confirm_shift",
                {"notes": "הסייעת אישרה הגעה בזמן"},
                "CONFIRMED",
                None,
            ),
            (
                "אוכל להגיע ב-8:30",
                "intent_conditional_arrival",
                {"arrival_time": "8:30", "notes": "תגיע ב-08:30"},
                "CONDITIONAL",
                "08:30",
            ),
            (
                "לצערי אני תפוסה מחר",
                "intent_decline_shift",
                {"reason": "תפוסה במשמרת אחרת"},
                "DECLINED",
                None,
            ),
            (
                "יש חניה ליד הגן?",
                "intent_ask_question",
                {"question_text": "יש חניה ליד הגן?"},
                "PENDING",
                None,
            ),
            (
                "תודה, אבדוק ואעדכן",
                "intent_pending_or_polite",
                {"notes": "בודקת ותעדכן בהמשך"},
                "PENDING",
                None,
            ),
        ]

        for reply_text, tool_name, args, exp_status, exp_arrival in cases:
            with self.subTest(tool_name=tool_name):
                mock_client = MagicMock()
                mock_client.chat.completions.create.return_value = (
                    _make_tool_classification_response(tool_name, args)
                )
                mock_get_client.return_value = mock_client

                result = classify_reply_with_tools(
                    context=self.context,
                    candidate_reply=reply_text,
                    stub_mode=False,
                )
                self.assertIsInstance(result, ExtractedConstraints)
                self.assertEqual(result.willingness, exp_status)
                self.assertEqual(result.arrival_time, exp_arrival)

    @patch("source.dialogue_agent._get_llm_client")
    def test_safety_gate_downgrades_false_positive_confirm_to_pending(self, mock_get_client):
        for ambiguous_reply in ("תודה", "אני לא בטוחה"):
            with self.subTest(reply=ambiguous_reply):
                mock_client = MagicMock()
                mock_client.chat.completions.create.return_value = (
                    _make_tool_classification_response(
                        "intent_confirm_shift",
                        {"notes": "המודל זיהה אישור בטעות"},
                    )
                )
                mock_get_client.return_value = mock_client

                result = classify_reply_with_tools(
                    context=self.context,
                    candidate_reply=ambiguous_reply,
                    stub_mode=False,
                )
                self.assertEqual(result.willingness, "PENDING")
                self.assertIsNone(result.arrival_time)

    @patch("source.dialogue_agent._get_llm_client")
    def test_dialogue_agent_process_reply_with_tools_tracks_usage(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = _make_tool_classification_response(
            "intent_confirm_shift",
            {"notes": "מגיעה בזמן"},
            prompt_tokens=60,
            completion_tokens=15,
        )
        mock_get_client.return_value = mock_client

        agent = DialogueAgent(stub_mode=False, use_tool_classification=True)
        result = agent.process_reply(self.context, "בטח, אני מגיעה")

        self.assertEqual(result.willingness, "CONFIRMED")
        self.assertEqual(agent.total_calls, 1)
        self.assertEqual(agent.total_prompt_tokens, 60)
        self.assertEqual(agent.total_completion_tokens, 15)

        stub_agent = DialogueAgent(stub_mode=True)
        stub_res = stub_agent.process_reply_with_tools(self.context, "תודה")
        self.assertEqual(stub_res.willingness, "PENDING")
        self.assertEqual(stub_agent.total_calls, 1)


if __name__ == "__main__":
    unittest.main()
```

## FILE: tests/test_tools.py

```python
"""Unit tests for Module 4 Part A: live data store and deterministic tools."""

import os
import re
import tempfile
import unittest

from source import data_store
from source.data_store import LiveDataStore
from source.tools import (
    assign_substitute_to_shift,
    escalate_question_to_coordinator,
    get_garden_info,
    get_shift_status,
)


def _has_hebrew(text: str) -> bool:
    """Return True if the string contains at least one Hebrew character."""
    return any("\u0590" <= ch <= "\u05FF" for ch in text)


class TestLiveDataStore(unittest.TestCase):
    """Tests for LiveDataStore seeding and JSON persistence."""

    def test_prepopulated_kindergartens_and_fields(self):
        store = LiveDataStore()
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
        store = LiveDataStore()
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
        self.store = LiveDataStore()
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


if __name__ == "__main__":
    unittest.main()
```
