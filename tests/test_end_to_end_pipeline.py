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