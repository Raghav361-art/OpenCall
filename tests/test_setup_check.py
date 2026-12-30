"""Tests for opencall.setup_check (sample data only)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from opencall.config import Settings, update_settings_file
from opencall.setup_check import run_setup_checks


class TestSetupCheck(unittest.TestCase):
    def test_reports_missing_items_when_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings.from_env(Path(tmp))
            with patch.dict(os.environ, {}, clear=True):
                with patch("shutil.which", return_value=None):
                    result = run_setup_checks(settings)
            self.assertFalse(result["ready"])
            by_id = {c["id"]: c for c in result["checks"]}
            self.assertTrue(by_id["python"]["ok"])
            self.assertFalse(by_id["secret_tg_api_id"]["ok"])
            self.assertFalse(by_id["secret_tg_api_hash"]["ok"])
            self.assertFalse(by_id["secret_groq_api_key"]["ok"])
            self.assertEqual(by_id["secret_groq_api_key"]["docs_url"], "https://console.groq.com/keys")
            self.assertFalse(by_id["telegram_session"]["ok"])
            self.assertFalse(by_id["kokoro_model"]["ok"])
            self.assertFalse(by_id["kokoro_voices"]["ok"])
            self.assertFalse(by_id["ffmpeg"]["ok"])
            self.assertTrue(bool(by_id["ffmpeg"]["install_command"]))

    def test_reports_ready_when_configured_via_settings_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = Settings.from_env(root)
            settings.ensure_dirs()
            update_settings_file(
                settings.settings_path,
                {
                    "tg_api_id": "12345",
                    "tg_api_hash": "abc123def456",
                    "groq_api_key": "gsk_test_key_5678",
                },
            )
            settings.session_path.write_bytes(b"session-bytes")
            settings.kokoro_model_path.write_bytes(b"model-bytes")
            settings.kokoro_voices_path.write_bytes(b"voices-bytes")
            with patch.dict(os.environ, {}, clear=True):
                with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
                    result = run_setup_checks(settings)
            self.assertTrue(result["ready"])
            by_id = {c["id"]: c for c in result["checks"]}
            self.assertEqual(by_id["secret_groq_api_key"]["source"], "file")
            self.assertIn("5678", by_id["secret_groq_api_key"]["detail"])
            self.assertNotIn("gsk_test_key_5678", str(result))

    def test_reports_ready_when_all_present_via_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = Settings.from_env(root)
            settings.ensure_dirs()
            settings.session_path.write_bytes(b"session-bytes")
            settings.kokoro_model_path.write_bytes(b"model-bytes")
            settings.kokoro_voices_path.write_bytes(b"voices-bytes")
            env = {
                "TG_API_ID": "12345",
                "TG_API_HASH": "abc123",
                "GROQ_API_KEY": "gsk_test",
            }
            with patch.dict(os.environ, env, clear=True):
                with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
                    result = run_setup_checks(settings)
            self.assertTrue(result["ready"])
            by_id = {c["id"]: c for c in result["checks"]}
            self.assertEqual(by_id["secret_groq_api_key"]["source"], "env")
            self.assertTrue(all(c["ok"] for c in result["checks"]))


if __name__ == "__main__":
    unittest.main()
