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
        self.assertEqual(reply_res["action"], "NEGOTIATE_FULL_SHIFT")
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

# ------------------------------------------------------------------
    # Test 5: Legacy absences migration & round-trip of absent_staff_member / notes
    # ------------------------------------------------------------------
    def test_legacy_absences_migration_and_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "legacy_absences.db")
            legacy_conn = sqlite3.connect(db_path)
            try:
                legacy_conn.execute(
                    """
                    CREATE TABLE absences (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        garden_name TEXT NOT NULL,
                        date TEXT NOT NULL,
                        start_time TEXT NOT NULL,
                        end_time TEXT NOT NULL,
                        status TEXT DEFAULT 'OPEN',
                        assigned_substitute_id INTEGER,
                        requirements TEXT DEFAULT ''
                    )
                    """
                )
                legacy_conn.commit()
            finally:
                legacy_conn.close()

            gw = DatabaseGateway(db_path)
            with gw._managed_connection() as conn:
                columns = {
                    row[1]
                    for row in conn.execute("PRAGMA table_info(absences)").fetchall()
                }
            self.assertIn("absent_staff_member", columns)
            self.assertIn("notes", columns)

            absence = AbsenceRequest(
                garden_name="גן שקד",
                date="2026-12-02",
                start_time="08:00",
                end_time="14:00",
                requirements=["עזרה ראשונה"],
                absent_staff_member="דנה לוי",
                notes="יום טיול",
            )
            absence_id = gw.create_absence(absence)
            loaded = gw.get_absence(absence_id)

            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.absent_staff_member, "דנה לוי")
            self.assertEqual(loaded.notes, "יום טיול")
            self.assertEqual(loaded.requirements, ["עזרה ראשונה"])

    # ------------------------------------------------------------------
    # Test 6: File SQLite connections roll back and close on query error
    # ------------------------------------------------------------------
    def test_managed_connection_rolls_back_and_closes_on_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "error_close.db")
            gw = DatabaseGateway(db_path)
            real_conn = gw.get_connection()
            events = {"committed": False, "rolled_back": False, "closed": False}

            class _TrackingConn:
                def cursor(self):
                    return real_conn.cursor()

                def commit(self):
                    events["committed"] = True
                    return real_conn.commit()

                def rollback(self):
                    events["rolled_back"] = True
                    return real_conn.rollback()

                def close(self):
                    events["closed"] = True
                    return real_conn.close()

            try:
                with patch.object(gw, "get_connection", return_value=_TrackingConn()):
                    with self.assertRaises(sqlite3.OperationalError):
                        with gw._managed_connection() as conn:
                            conn.cursor().execute("SELECT * FROM nonexistent_table")

                self.assertFalse(events["committed"])
                self.assertTrue(events["rolled_back"])
                self.assertTrue(events["closed"])
                with self.assertRaises(sqlite3.ProgrammingError):
                    real_conn.execute("SELECT 1")
            finally:
                try:
                    real_conn.close()
                except Exception:
                    pass
if __name__ == "__main__":
    unittest.main()
