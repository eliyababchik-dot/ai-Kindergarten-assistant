"""Regression tests for AbsenceOrchestrator shift-window filtering."""

import unittest
from unittest.mock import MagicMock

from source.models import AbsenceRequest
from source.orchestrator import AbsenceOrchestrator


class TestAbsenceOrchestratorTimeWindow(unittest.TestCase):
    def test_handle_absence_report_forwards_start_and_end_time(self):
        db_gateway = MagicMock()
        ranking_engine = MagicMock()
        ingestion_service = MagicMock()
        db_gateway.get_candidates_for_garden.return_value = ["candidate"]
        ranking_engine.rank_candidates.return_value = ["ranked"]

        orchestrator = AbsenceOrchestrator(
            db_gateway=db_gateway,
            ranking_engine=ranking_engine,
            ingestion_service=ingestion_service,
        )
        request = AbsenceRequest(
            garden_name="גן שקד",
            date="2026-12-02",
            start_time="09:15",
            end_time="13:45",
        )

        ranked = orchestrator.handle_absence_report(request)

        ingestion_service.seed_default_data.assert_called_once_with()
        db_gateway.create_absence.assert_called_once_with(request)
        db_gateway.get_candidates_for_garden.assert_called_once_with(
            "גן שקד",
            "2026-12-02",
            start_time="09:15",
            end_time="13:45",
        )
        ranking_engine.rank_candidates.assert_called_once_with(["candidate"], request)
        self.assertEqual(ranked, ["ranked"])


if __name__ == "__main__":
    unittest.main()
