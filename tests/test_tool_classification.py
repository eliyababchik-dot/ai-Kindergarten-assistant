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
            "intent_conditional_arrival": {"arrival_time", "departure_time", "notes"},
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
