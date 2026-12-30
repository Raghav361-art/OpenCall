"""Tests for opencall.groq_client (mocked responses, sample data only)."""

from __future__ import annotations

import unittest
from typing import Any

from opencall.groq_client import GroqClient, dedupe_repeated_reply, sanitize_tool_args


class _StubGroq(GroqClient):
    def __init__(self, responses: list[tuple[int, dict[str, Any]]], **kwargs: Any) -> None:
        super().__init__(api_key="test-key", **kwargs)
        self._responses = list(responses)
        self.payloads: list[dict[str, Any]] = []

    async def _post_chat(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        self.payloads.append(dict(payload))
        return self._responses.pop(0)


class TestGroqClient(unittest.IsolatedAsyncioTestCase):
    def test_sanitize_tool_args_drops_empty_keys(self) -> None:
        self.assertEqual(sanitize_tool_args('{"": ""}'), {})
        self.assertEqual(sanitize_tool_args('{"topic": "weather", "  ": "x"}'), {"topic": "weather"})
        self.assertEqual(sanitize_tool_args("not-json"), {})

    def test_dedupe_repeated_reply(self) -> None:
        self.assertEqual(dedupe_repeated_reply("Hello there.Hello there."), "Hello there.")
        self.assertEqual(dedupe_repeated_reply("One unique line."), "One unique line.")

    async def test_tool_call_roundtrip_and_auto_choice(self) -> None:
        events: list[str] = []
        client = _StubGroq(
            [
                (
                    200,
                    {
                        "choices": [
                            {
                                "message": {
                                    "content": "",
                                    "tool_calls": [
                                        {
                                            "id": "call_1",
                                            "function": {"name": "take_message", "arguments": '{"message":"Call Pat"}'},
                                        }
                                    ],
                                }
                            }
                        ]
                    },
                ),
                (200, {"choices": [{"message": {"content": "Got it, I saved that message."}}]}),
            ],
            on_event=lambda k, _d: events.append(k),
        )
        seen_calls: list[tuple[str, dict[str, Any]]] = []

        async def run_tool(name: str, args: dict[str, Any]) -> str:
            seen_calls.append((name, args))
            return "Message saved."

        tools = [{"type": "function", "function": {"name": "take_message"}}]
        reply, hang_up, saved = await client.ask(
            [{"role": "user", "content": "Tell Alex to call Pat"}],
            tools,
            run_tool,
        )
        self.assertEqual(reply, "Got it, I saved that message.")
        self.assertFalse(hang_up)
        self.assertTrue(saved)
        self.assertEqual(seen_calls, [("take_message", {"message": "Call Pat"})])
        self.assertEqual(client.payloads[0]["tool_choice"], "auto")
        self.assertIn("tool_call", events)

    async def test_retries_without_tools_on_tool_choice_400(self) -> None:
        logs: list[str] = []
        client = _StubGroq(
            [
                (400, {"error": {"message": "Tool choice is none, but model called a tool"}}),
                (200, {"choices": [{"message": {"content": "Sure, I can answer plainly."}}]}),
            ],
            log=logs.append,
        )

        async def unused(_name: str, _args: dict[str, Any]) -> str:
            return ""

        tools = [{"type": "function", "function": {"name": "get_time"}}]
        reply, hang_up, saved = await client.ask([{"role": "user", "content": "Hi"}], tools, unused)
        self.assertEqual(reply, "Sure, I can answer plainly.")
        self.assertFalse(hang_up)
        self.assertFalse(saved)
        self.assertNotIn("tools", client.payloads[1])
        self.assertNotIn("tool_choice", client.payloads[1])
        self.assertTrue(any("400" in line for line in logs))

    async def test_omits_tools_when_empty(self) -> None:
        client = _StubGroq([(200, {"choices": [{"message": {"content": "Hello."}}]})])

        async def unused(_name: str, _args: dict[str, Any]) -> str:
            return ""

        reply, _, _ = await client.ask([{"role": "user", "content": "Hi"}], [], unused)
        self.assertEqual(reply, "Hello.")
        self.assertNotIn("tools", client.payloads[0])
        self.assertNotIn("tool_choice", client.payloads[0])


if __name__ == "__main__":
    unittest.main()
