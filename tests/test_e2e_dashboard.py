# -*- coding: utf-8 -*-
"""Comprehensive End-to-End & Policy Regression Suite for the Kindergarten Substitute Agent."""

import json
import os
import re
import tempfile
import threading
import unittest
from http.server import HTTPServer
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

import source.app as coord_app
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


class TestCoordinatorAppPhase1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._prev_store = ds.get_default_store()
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.store = ds.LiveDataStore(
            json_path=os.path.join(cls._tmpdir.name, "test_state.json"),
            auto_load=False,
        )
        ds.set_default_store(cls.store)
        cls.server = HTTPServer(("127.0.0.1", 0), coord_app.CoordinatorAppHandler)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        ds.set_default_store(cls._prev_store)
        cls._tmpdir.cleanup()

    def _get_text(self, path):
        with urlopen(f"{self.base_url}{path}", timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def _post_json(self, path, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_coordinator_root_removes_old_launch_button(self):
        status, html = self._get_text("/")
        self.assertEqual(status, 200)
        self.assertIn('dir="rtl"', html)
        self.assertIn("Gveret Levin", html)
        self.assertIn("Assistant", html)
        self.assertIn("שיבוצית", html)
        self.assertNotIn("פתח מסך וואטסאפ סייעות", html)
        self.assertNotIn('id="alertsBanner"', html)

    def test_phase1_ui_shell_elements_present(self):
        status, html = self._get_text("/")
        self.assertEqual(status, 200)

        # Sidebar views & bottom AI status pill
        for label in ("לוח בקרה", "קריאות חיות", "מאגר סייעות", "יומן שבועי", "הגדרות", "AI פעיל — מסונכרן"):
            self.assertIn(label, html)

        # Header controls: search, live sync, bell popover, CTA
        for marker in (
            'id="globalSearch"',
            "מסונכרן חי",
            'id="notifBellBtn"',
            'id="notifPopover"',
            "סמן כנקרא",
            "דיווח היעדרות",
            'id="llmModeSelect"',
            'id="autoOpenChatToggle"',
        ):
            self.assertIn(marker, html)

        # 4 KPI cards with real labels
        kpi_cards = re.findall(r'class="kpi-card\s+kpi-[a-z]+"', html)
        self.assertEqual(len(kpi_cards), 4)
        for kpi_label in ("קריאות פתוחות", "בשיחה פעילה", "שובצו בהצלחה", "סייעות זמינות"):
            self.assertIn(kpi_label, html)

        # Asymmetric side panels & weekly coverage 5 unique Sun-Thu bars
        self.assertIn("עדכונים חיים", html)
        self.assertIn("כיסוי שבועי", html)
        wk_match = re.search(r"const WEEKDAYS_SUN_THU = \[(.*?)\];", html, re.S)
        self.assertIsNotNone(wk_match)
        short_days = re.findall(r"short:\s*\"([^\"]+)\"", wk_match.group(1))
        self.assertEqual(short_days, ["א'", "ב'", "ג'", "ד'", "ה'"])

        # Candidate chat launcher opens substitute portal with ?name= and phone-sized dimensions
        self.assertIn("targetW = 390", html)
        self.assertIn("targetH = 780", html)
        self.assertIn("buildSubstituteChatUrl", html)
        self.assertIn("'name=' + encodeURIComponent", html)

    def test_phase3_auto_open_and_polish_elements(self):
        status, html = self._get_text("/")
        self.assertEqual(status, 200)

        # Clean Hebrew settings copy without developer wording + popup test button
        self.assertIn('id="autoOpenChatToggle"', html)
        self.assertNotIn("Phase 3", html)
        self.assertNotIn("(בקרוב)", html)
        self.assertIn("בדוק פתיחת חלונות", html)
        self.assertIn('id="testPopupsBtn"', html)
        self.assertIn("shibutzit_slot_", html)
        self.assertIn("shibutzit_chat_", html)
        self.assertIn("thread_id=", html)
        self.assertIn("absence_id=", html)
        self.assertIn("availLeft", html)
        self.assertIn("availTop", html)
        self.assertIn("availWidth", html)
        self.assertIn("availHeight", html)

        # Popup-blocker fallback banner UI & handler
        self.assertIn('id="popupFallbackBanner"', html)
        self.assertIn("showPopupFallbackBanner", html)
        self.assertIn("closePlaceholderWindows", html)

        # BiDi fixes for score breakdown and roster hours + compact live updates cap
        self.assertIn('dir="ltr"', html)
        self.assertIn("formatSignedScore", html)
        self.assertIn("formatHoursRangeLtr", html)
        self.assertIn("bd-bonus", html)
        self.assertIn("bd-penalty", html)
        self.assertIn("LIVE_UPDATES_LIMIT = 4", html)
        self.assertIn("toggleLiveUpdatesBtn", html)
        self.assertEqual(re.findall(r"__[A-Z_]+__", html), [])

    def test_phase4_explainability_filters_calendar_and_roster(self):
        status, html = self._get_text("/")
        self.assertEqual(status, 200)

        # 1. AI ranking explainability with real ScoringWeights & tiered bar classes
        weights = coord_app.ScoringWeights()
        self.assertIn(f'"experience_weight": {weights.experience_weight}', html)
        self.assertIn(f'"distance_penalty_weight": {weights.distance_penalty_weight}', html)
        self.assertIn(f'"certification_match_bonus": {weights.certification_match_bonus}', html)
        self.assertIn(f'"delay_penalty_per_minute": {weights.delay_penalty_per_minute}', html)
        for marker in (
            'id="scoreInfoPopover"',
            'data-info-trigger="score"',
            "toggleScoreInfoPopover",
            "score-high",
            "score-mid",
            "score-low",
        ):
            self.assertIn(marker, html)

        # 2. Smart filters, collapsing & contacted vs ranked-only chat button classes
        for marker in (
            'id="liveFilterBar"',
            "ממתין לתשובה",
            "דורש הכרעה",
            "שובץ",
            "expandedRankedCards",
            "rank-expand-btn",
            "chat-launch-btn contacted",
            "chat-launch-btn ranked-only",
        ):
            self.assertIn(marker, html)

        # 3. Connected Weekly Coverage <-> Weekly Calendar (local date, legend, +, jump, highlight)
        for marker in (
            "cal-legend",
            "formatLocalYmd",
            "today-pill",
            "data-cal-date=",
            "data-jump-ticket=",
            "jumpToAbsenceRequest",
            "highlightedCalendarSub",
            "is-sub-match",
            "is-sub-dim",
            "data-cov-day=",
        ):
            self.assertIn(marker, html)
        self.assertNotIn("toISOString", html)

        # 4. Smart roster: dirty-aware save button, pastel skill pills, weekday & skill filters
        for marker in (
            "dirtyRosterMap",
            "isRosterRowDirty",
            "is-dirty",
            "cert-pill",
            'id="rosterFilterBar"',
            "rosterDayFilter",
            "rosterCertFilter",
            "נקה סינונים",
        ):
            self.assertIn(marker, html)

        # 5. Zero inline onclick handlers & zero unreplaced placeholders
        self.assertNotIn("onclick=", html)
        self.assertEqual(re.findall(r"__[A-Z_]+__", html), [])

    def test_api_state_and_substitute_route_work(self):
        status, raw_state = self._get_text("/api/state")
        self.assertEqual(status, 200)
        state = json.loads(raw_state)
        for key in ("gardens", "substitutes", "absences", "outreach_threads", "notifications"):
            self.assertIn(key, state)

        wa_status, wa_html = self._get_text(coord_app.SUBSTITUTE_PORTAL_PATH)
        self.assertEqual(wa_status, 200)
        self.assertIn("<!DOCTYPE html>", wa_html)

        post_status, created = self._post_json(
            "/api/absences",
            {
                "garden_name": "גן שקד",
                "absent_staff_member": "דנה אברהם (סייעת קבועה)",
                "shift_date": "2026-12-08",
                "start_time": "08:00",
                "end_time": "14:00",
                "requirements": ["עזרה ראשונה"],
                "notes": "בדיקת Phase 1",
                "use_llm": False,
            },
        )
        self.assertEqual(post_status, 200)
        self.assertIn("absence", created)
        self.assertIn("outreach_threads", created)

        notif_status, notif_res = self._post_json("/api/notifications/read", {})
        self.assertEqual(notif_status, 200)
        self.assertTrue(notif_res.get("ok"))


class TestSubstitutePortalPhase2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._prev_store = ds.get_default_store()
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.store = ds.LiveDataStore(
            json_path=os.path.join(cls._tmpdir.name, "phase2_state.json"),
            auto_load=False,
        )
        ds.set_default_store(cls.store)
        cls.server = HTTPServer(("127.0.0.1", 0), coord_app.CoordinatorAppHandler)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        ds.set_default_store(cls._prev_store)
        cls._tmpdir.cleanup()

    def _get_text(self, path):
        with urlopen(f"{self.base_url}{path}", timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def _post_json(self, path, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_whatsapp_portal_bare_and_locked_urls(self):
        encoded_name = quote("חן כהן")
        for route in (
            "/whatsapp",
            f"/whatsapp?name={encoded_name}",
            f"/whatsapp?name={encoded_name}&thread_id=WA-0001&absence_id=ABS-0001",
        ):
            with self.subTest(route=route):
                status, html = self._get_text(route)
                self.assertEqual(status, 200)
                self.assertIn('dir="rtl"', html)
                self.assertIn("Gveret Levin", html)
                self.assertIn("Assistant", html)
                self.assertIn("שיבוצית", html)
                self.assertIn('params.get("name")', html)
                self.assertIn('params.get("thread_id")', html)
                self.assertIn('params.get("absence_id")', html)
                self.assertIn('document.title = "שיבוצית — " + name', html)
                self.assertIn("אין פניות פעילות כרגע", html)
                self.assertIn("שיבוצית מקלידה...", html)
                self.assertIn("data-pick-name=", html)
                self.assertNotIn("onclick=", html)
                self.assertNotIn("שאלה על חניה", html)
                self.assertNotIn("איפה יש חניה ליד הגן?", html)
                for chip_label in ("מאשרת הגעה", "אגיע ב-08:15", "לא פנויה"):
                    self.assertIn(chip_label, html)
                self.assertEqual(re.findall(r"__[A-Z_]+__", html), [])

    def test_whatsapp_portal_api_reply_flow_end_to_end(self):
        post_status, created = self._post_json(
            "/api/absences",
            {
                "garden_name": "גן שקד",
                "absent_staff_member": "דנה אברהם (סייעת קבועה)",
                "shift_date": "2026-12-09",
                "start_time": "08:00",
                "end_time": "14:00",
                "requirements": ["עזרה ראשונה"],
                "notes": "בדיקת Phase 2",
                "use_llm": False,
            },
        )
        self.assertEqual(post_status, 200)
        threads = created.get("outreach_threads") or []
        self.assertGreater(len(threads), 0)
        target_tid = threads[0]["thread_id"]
        target_name = threads[0]["candidate_name"]

        reply_status, reply_res = self._post_json(
            "/api/whatsapp/reply",
            {
                "thread_id": target_tid,
                "reply_text": "איפה יש חניה ליד הגן?",
                "use_llm": False,
            },
        )
        self.assertEqual(reply_status, 200)
        self.assertEqual(reply_res.get("action"), "QUESTION_ANSWERED")
        self.assertIn("bot_reply", reply_res)
        self.assertIn("חניה", reply_res["bot_reply"])

        state_status, raw_state = self._get_text("/api/state")
        self.assertEqual(state_status, 200)
        state = json.loads(raw_state)
        updated_thread = next(t for t in state["outreach_threads"] if t["thread_id"] == target_tid)
        self.assertEqual(updated_thread["candidate_name"], target_name)
        self.assertGreaterEqual(len(updated_thread["messages"]), 3)
        self.assertTrue(
            any(m["sender"] == "candidate" and "חניה" in m["text"] for m in updated_thread["messages"])
        )


class TestEscalationInboxPhase5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._prev_store = ds.get_default_store()
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.store = ds.LiveDataStore(
            json_path=os.path.join(cls._tmpdir.name, "phase5_state.json"),
            auto_load=False,
        )
        ds.set_default_store(cls.store)
        cls.server = HTTPServer(("127.0.0.1", 0), coord_app.CoordinatorAppHandler)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)
        ds.set_default_store(cls._prev_store)
        cls._tmpdir.cleanup()

    def _get_text(self, path):
        with urlopen(f"{self.base_url}{path}", timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def _post_json(self, path, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def test_phase5_ui_elements_and_no_inline_onclick(self):
        status, html = self._get_text("/")
        self.assertEqual(status, 200)
        for marker in (
            "coordinatorReplyDrafts",
            "sendingEscalations",
            "isEscalationOpen",
            "escalationMatchesAbsence",
            "formatCoordinatorReplyPreview",
            "captureFocusedEscTextarea",
            "restoreFocusedEscTextarea",
            "פנייה פתוחה לרכזת",
            "כתבי תשובה לסייעת...",
            "שלח דרך שיבוצית",
            "data-esc-textarea=",
            "data-esc-send=",
            "/api/escalations/reply",
        ):
            self.assertIn(marker, html)
        self.assertNotIn("onclick=", html)
        self.assertEqual(re.findall(r"__[A-Z_]+__", html), [])

    def test_open_escalation_persists_in_state_after_followup_and_resolves_cleanly(self):
        post_status, created = self._post_json(
            "/api/absences",
            {
                "garden_name": "גן שקד",
                "absent_staff_member": "דנה אברהם (סייעת קבועה)",
                "shift_date": "2026-12-16",
                "start_time": "08:00",
                "end_time": "14:00",
                "requirements": ["עזרה ראשונה"],
                "notes": "בדיקת Phase 5",
                "use_llm": False,
            },
        )
        self.assertEqual(post_status, 200)
        absence = created["absence"]
        threads = created["outreach_threads"]
        target_thread = threads[0]
        tid = target_thread["thread_id"]
        cand_name = target_thread["candidate_name"]
        first_name = cand_name.split()[0]

        # Substitute asks an unknown question -> creates OPEN escalation
        esc_status, esc_res = self._post_json(
            "/api/whatsapp/reply",
            {
                "thread_id": tid,
                "reply_text": "מה בתכנית באותו יום בגן?",
                "use_llm": False,
            },
        )
        self.assertEqual(esc_status, 200)
        self.assertEqual(esc_res["action"], "ESCALATED")

        # Substitute follows up with a known question -> thread flips to QUESTION_ANSWERED
        fu_status, fu_res = self._post_json(
            "/api/whatsapp/reply",
            {
                "thread_id": tid,
                "reply_text": "מה השכר?",
                "use_llm": False,
            },
        )
        self.assertEqual(fu_status, 200)
        self.assertEqual(fu_res["action"], "QUESTION_ANSWERED")

        # GET /api/state exposes the OPEN escalation alongside the QUESTION_ANSWERED thread
        st_status, raw_state = self._get_text("/api/state")
        self.assertEqual(st_status, 200)
        state = json.loads(raw_state)
        self.assertIn("escalations", state)
        open_escs = [e for e in state["escalations"] if e.get("status") == "OPEN"]
        self.assertEqual(len(open_escs), 1)
        ticket_id = open_escs[0]["ticket_id"]
        self.assertEqual(open_escs[0]["candidate_name"], cand_name)
        self.assertEqual(open_escs[0]["garden_name"], absence["garden_name"])
        self.assertEqual(open_escs[0]["shift_date"], absence["date"])
        ref_thread = next(t for t in state["outreach_threads"] if t["thread_id"] == tid)
        self.assertEqual(ref_thread["status"], "QUESTION_ANSWERED")

        # Coordinator replies without greeting prefix
        rep_status, rep_res = self._post_json(
            "/api/escalations/reply",
            {
                "ticket_id": ticket_id,
                "reply_text": "יש פעילות מוזיקה וחצר פתוחה בבוקר.",
            },
        )
        self.assertEqual(rep_status, 200)
        self.assertTrue(rep_res.get("ok"))
        expected_msg = (
            f"היי {first_name}, לגבי שאלתך — הרכזת ענתה:\n"
            f"יש פעילות מוזיקה וחצר פתוחה בבוקר."
        )
        self.assertEqual(rep_res["outgoing_message"], expected_msg)
        self.assertNotIn(ticket_id, rep_res["outgoing_message"])

        # Verify persisted state: escalation resolved, thread still open, message appended with real timestamp
        _, raw_state_after = self._get_text("/api/state")
        state_after = json.loads(raw_state_after)
        updated_esc = next(e for e in state_after["escalations"] if e["ticket_id"] == ticket_id)
        self.assertEqual(updated_esc["status"], "RESOLVED")
        self.assertTrue(updated_esc.get("resolved_at"))
        updated_thread = next(t for t in state_after["outreach_threads"] if t["thread_id"] == tid)
        self.assertEqual(updated_thread["status"], "QUESTION_ANSWERED")
        last_msg = updated_thread["messages"][-1]
        self.assertEqual(last_msg["sender"], "bot")
        self.assertEqual(last_msg["text"], expected_msg)
        self.assertNotIn(ticket_id, last_msg["text"])
        self.assertRegex(last_msg["timestamp"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")

        # Verify unrelated sibling threads were not changed
        for other in threads[1:]:
            other_after = next(
                t for t in state_after["outreach_threads"] if t["thread_id"] == other["thread_id"]
            )
            self.assertEqual(other_after["status"], "SENT")

    def test_greeting_prefix_not_duplicated_and_invalid_replies_return_400_404(self):
        # Empty reply / missing ticket -> 400
        s_empty, b_empty = self._post_json(
            "/api/escalations/reply",
            {"ticket_id": "ESC-9999", "reply_text": "   "},
        )
        self.assertEqual(s_empty, 400)
        self.assertIn("error", b_empty)

        s_no_tid, b_no_tid = self._post_json(
            "/api/escalations/reply",
            {"ticket_id": "", "reply_text": "שלום"},
        )
        self.assertEqual(s_no_tid, 400)
        self.assertIn("error", b_no_tid)

        # Non-existent ticket -> 404
        s_missing, b_missing = self._post_json(
            "/api/escalations/reply",
            {"ticket_id": "ESC-9999", "reply_text": "תשובה כלשהי"},
        )
        self.assertEqual(s_missing, 404)
        self.assertIn("error", b_missing)

        # Greeting deduplication unit check
        msg_hei = coord_app._format_coordinator_reply_message("חן כהן", "היי חן, הכל מסודר!")
        self.assertEqual(msg_hei, "היי חן, הכל מסודר!")
        msg_legabei = coord_app._format_coordinator_reply_message("חן כהן", "לגבי שאלתך, יש חצר.")
        self.assertEqual(msg_legabei, "לגבי שאלתך, יש חצר.")

    def test_whatsapp_portal_safe_markdown_and_declined_quick_replies(self):
        status, html = self._get_text("/whatsapp")
        self.assertEqual(status, 200)
        self.assertIn("function formatBotMessageHtml(value)", html)
        # Ensure escapeHtml runs BEFORE **bold** conversion
        fn_match = re.search(
            r"function formatBotMessageHtml\(value\)\s*\{([^}]+)\}",
            html,
        )
        self.assertIsNotNone(fn_match)
        fn_body = fn_match.group(1)
        self.assertIn("escapeHtml(value)", fn_body)
        self.assertLess(fn_body.index("escapeHtml(value)"), fn_body.index("<strong>"))

        # Ensure quick replies are hidden for both CLOSED_FILLED and DECLINED
        self.assertIn('currentThread.status === "DECLINED"', html)
        self.assertIn("qrEl.classList.toggle(\"hidden\", hideQuickReplies)", html)
        self.assertNotIn("onclick=", html)
        self.assertEqual(re.findall(r"__[A-Z_]+__", html), [])


if __name__ == "__main__":
    unittest.main()
