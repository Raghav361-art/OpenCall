"""Tests for opencall.tools and plugins.news (sample data only)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from opencall.config import Settings
from opencall.plugins.news import parse_news_rss
from opencall.storage import read_messages, write_schedule
from opencall.tools import (
    NoRedirect,
    ToolRegistry,
    delete_or_toggle_tool,
    public_tools_view,
    validate_and_add_tool,
    validate_https_url,
)


class TestTools(unittest.IsolatedAsyncioTestCase):
    def test_url_validation_and_no_redirect(self) -> None:
        self.assertIsNotNone(validate_https_url("http://example.com/api"))
        self.assertIsNotNone(validate_https_url("https://{host}/api"))
        self.assertIsNotNone(validate_https_url("https://localhost/secret"))
        self.assertIsNotNone(validate_https_url("https://127.0.0.1/secret"))
        self.assertIsNotNone(validate_https_url("https://10.0.0.1/internal"))
        self.assertIsNone(validate_https_url("https://example.com/search?q={query}"))
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://evil.example"))

    def test_custom_tool_crud_and_public_view_hides_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tools.json"
            self.assertIsNotNone(validate_and_add_tool(path, {"name": "end_call", "description": "dup", "kind": "answer", "text": "x"}))
            self.assertIsNotNone(validate_and_add_tool(path, {"name": "bad-name", "description": "bad", "kind": "answer", "text": "x"}))
            self.assertIsNone(
                validate_and_add_tool(
                    path,
                    {
                        "name": "weather_lookup",
                        "description": "Fetch weather",
                        "kind": "api",
                        "url": "https://api.example.com/weather?q={query}",
                        "header": "X-API-Key",
                        "key": "super_secret_api_key",
                    },
                )
            )
            view = public_tools_view(path)
            self.assertEqual(view["custom"], [{"name": "weather_lookup", "description": "Fetch weather", "kind": "api"}])
            self.assertNotIn("super_secret_api_key", str(view))
            self.assertNotIn("api.example.com", str(view))

            delete_or_toggle_tool(path, "get_time")
            self.assertIn("get_time", public_tools_view(path)["off"])
            delete_or_toggle_tool(path, "get_time")
            self.assertNotIn("get_time", public_tools_view(path)["off"])

            delete_or_toggle_tool(path, "weather_lookup")
            self.assertEqual(public_tools_view(path)["custom"], [])

    async def test_builtin_and_custom_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings.from_env(Path(tmp))
            settings.ensure_dirs()
            write_schedule(settings.schedule_path, "Tuesday: free after 2pm")
            validate_and_add_tool(
                settings.tools_path,
                {"name": "office_hours", "description": "Office hours", "kind": "answer", "text": "9am to 5pm"},
            )
            validate_and_add_tool(
                settings.tools_path,
                {"name": "callback_note", "description": "Save callback note", "kind": "collect"},
            )
            registry = ToolRegistry(settings)
            try:
                self.assertIn("Tuesday", await registry.execute("check_schedule", {}))
                self.assertEqual(await registry.execute("office_hours", {}), "9am to 5pm")
                self.assertEqual(await registry.execute("callback_note", {"details": "Call Jordan"}), "Message saved.")
                self.assertIn("Call Jordan", read_messages(settings.messages_path)[0]["text"])
                self.assertIn("goodbye", (await registry.execute("end_call", {})).lower())
            finally:
                registry.close()

    def test_parse_news_rss(self) -> None:
        xml = (
            b"<rss><channel>"
            b"<item><title>Sample Headline One</title><pubDate>Mon, 01 Jan 2026</pubDate></item>"
            b"<item><title>Sample Headline Two</title></item>"
            b"</channel></rss>"
        )
        text = parse_news_rss(xml, max_items=5)
        self.assertIn("Sample Headline One (Mon, 01 Jan 2026)", text)
        self.assertIn("Sample Headline Two", text)
        self.assertIn("couldn't find", parse_news_rss(b"<rss><channel></channel></rss>").lower())


if __name__ == "__main__":
    unittest.main()
