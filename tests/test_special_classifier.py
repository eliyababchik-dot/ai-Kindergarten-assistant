"""Unit tests for the special-purpose Hugging Face NLI pre-classifier and fast-path routing."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from source.models import DialogueContext, ExtractedConstraints
from source.special_classifier import (
    DEFAULT_HF_CLASSIFIER_MODEL,
    SpecialPurposeReplyClassifier,
    is_unambiguous_confirmation,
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

class TestIsUnambiguousConfirmation(unittest.TestCase):
    """Direct unit tests for the is_unambiguous_confirmation() safety gate."""

    def test_allows_valid_unambiguous_confirmations(self):
        for reply in ("👍", "סבבה אחותי אני באה"):
            self.assertTrue(
                is_unambiguous_confirmation(reply),
                f"Expected True for confirmation: {reply!r}",
            )

    def test_rejects_fillers_hesitations_questions_and_time_constraints(self):
        rejected_replies = (
            "תודה",
            "סבבה",
            "אוקיי",
            "אני לא בטוחה",
            "אולי אגיע",
            "אגיע ב-08:30",
            "אגיע באיחור",
            "צריכה לצאת מוקדם",
            "יש חניה?",
        )
        for reply in rejected_replies:
            self.assertFalse(
                is_unambiguous_confirmation(reply),
                f"Expected False for non-confirmation: {reply!r}",
            )

    def test_rejects_emoji_when_awaiting_coordinator(self):
        self.assertFalse(
            is_unambiguous_confirmation("👍", awaiting_coordinator=True)
        )
if __name__ == "__main__":
    unittest.main()
