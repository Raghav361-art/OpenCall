"""Integration tests for opencall.server (sample data only)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from opencall.config import Settings
from opencall.server import CSRF_HEADER, create_app
from opencall.storage import TranscriptEntry, append_call_record, append_message, build_call_record

UI_HEADERS = {CSRF_HEADER: "1"}


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.settings = Settings.from_env(self.root)
        self.settings.ensure_dirs()
        self.app = create_app(self.settings)
        self.client = TestClient(TestServer(self.app))
        await self.client.start_server()

    async def asyncTearDown(self) -> None:
        await self.client.close()
        self._tmp.cleanup()

    async def test_blocks_bad_host_and_missing_csrf_header(self) -> None:
        resp = await self.client.get("/api/state", headers={"Host": "evil.example"})
        self.assertEqual(resp.status, 403)

        resp = await self.client.post("/api/schedule", json={"text": "nope"})
        self.assertEqual(resp.status, 403)

        resp = await self.client.post(
            "/api/schedule",
            json={"text": "nope"},
            headers={**UI_HEADERS, "Origin": "https://evil.example"},
        )
        self.assertEqual(resp.status, 403)

        resp = await self.client.post(
            "/api/schedule",
            json={"text": "nope"},
            headers={**UI_HEADERS, "Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(resp.status, 403)

    async def test_state_setup_and_missing_keys_start_error(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            resp = await self.client.get("/api/state")
            self.assertEqual(resp.status, 200)
            data = await resp.json()
            self.assertFalse(data["setup_ready"])
            self.assertIn("AI assistant", data["disclosure"])

            start_resp = await self.client.post(
                "/api/calls/start",
                json={"target": "@example_user"},
                headers=UI_HEADERS,
            )
            self.assertEqual(start_resp.status, 400)
            start_data = await start_resp.json()
            self.assertFalse(start_data["ok"])
            self.assertIn("Missing configuration", start_data["error"])

    async def test_schedule_messages_history_and_tools_crud(self) -> None:
        # Schedule
        resp = await self.client.post(
            "/api/schedule",
            json={"text": "Wednesday: free after 3pm"},
            headers=UI_HEADERS,
        )
        self.assertEqual(resp.status, 200)
        get_sched = await (await self.client.get("/api/schedule")).json()
        self.assertEqual(get_sched["text"], "Wednesday: free after 3pm")

        # Instructions
        inst_resp = await self.client.post(
            "/api/instructions",
            json={"text": "Be concise and helpful."},
            headers=UI_HEADERS,
        )
        self.assertEqual(inst_resp.status, 200)
        get_inst = await (await self.client.get("/api/instructions")).json()
        self.assertEqual(get_inst["text"], "Be concise and helpful.")

        # Messages & History
        append_message(self.settings.messages_path, "Sample callback request")
        msgs = await (await self.client.get("/api/messages")).json()
        self.assertEqual(len(msgs["messages"]), 1)

        rec = build_call_record(
            target="@example_user",
            started_at=10.0,
            ended_at=40.0,
            status="completed",
            transcript=[TranscriptEntry(time="12:00:00", role="ai", text="Hello!")],
        )
        append_call_record(self.settings.history_path, rec)
        hist = await (await self.client.get("/api/history")).json()
        self.assertEqual(len(hist["calls"]), 1)
        self.assertEqual(hist["calls"][0]["duration_seconds"], 30)

        # Tools CRUD (keys & URL never returned)
        add = await self.client.post(
            "/api/tools",
            json={
                "name": "sample_api",
                "description": "Look up sample info",
                "kind": "api",
                "url": "https://api.example.com/item?q={query}",
                "header": "X-API-Key",
                "key": "do_not_leak_me",
            },
            headers=UI_HEADERS,
        )
        self.assertEqual(add.status, 200)
        tools_body = await add.text()
        self.assertNotIn("do_not_leak_me", tools_body)
        self.assertNotIn("api.example.com", tools_body)

        deleted = await self.client.delete("/api/tools/sample_api", headers=UI_HEADERS)
        self.assertEqual(deleted.status, 200)
        after = await deleted.json()
        self.assertEqual(after["tools"]["custom"], [])

    async def test_spa_returns_503_when_dist_missing(self) -> None:
        resp = await self.client.get("/")
        self.assertEqual(resp.status, 503)


if __name__ == "__main__":
    unittest.main()
