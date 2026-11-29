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
