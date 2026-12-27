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
        self.store = LiveDataStore(json_path=None)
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
        self.store = LiveDataStore(json_path=None)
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
