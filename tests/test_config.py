"""Tests for opencall.config (sample data only)."""

from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from opencall.config import (
    DEFAULT_DISCLOSURE,
    DEFAULT_GREETING,
    Settings,
    delete_secret,
    ensure_disclosure,
    get_secret_with_source,
    known_env_secrets,
    load_env,
    parse_env_file,
    public_settings_view,
    read_settings_file,
    redact_secrets,
    update_settings_file,
)


class TestEnvAndRedaction(unittest.TestCase):
    def test_parse_and_load_env_skips_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(
                '# comment\n'
                'export SAMPLE_KEY="alpha"\n'
                "OTHER_KEY='beta'\n"
                "PROMPT=should_be_ignored\n",
                encoding="utf-8",
            )
            parsed = parse_env_file(env_file)
            self.assertEqual(parsed["SAMPLE_KEY"], "alpha")
            self.assertEqual(parsed["OTHER_KEY"], "beta")

            with patch.dict(os.environ, {}, clear=True):
                load_env(env_file)
                self.assertEqual(os.environ.get("SAMPLE_KEY"), "alpha")
                self.assertEqual(os.environ.get("OTHER_KEY"), "beta")
                self.assertNotIn("PROMPT", os.environ)

    def test_redact_secrets_masks_known_and_pattern_tokens(self) -> None:
        fake_groq = "gsk_" + "A" * 40
        fake_sk = "sk-" + "B" * 30
        text = f"said {fake_groq} and {fake_sk} with custom_secret_token"
        redacted = redact_secrets(text, extra_secrets=("custom_secret_token",))
        self.assertNotIn(fake_groq, redacted)
        self.assertNotIn(fake_sk, redacted)
        self.assertNotIn("custom_secret_token", redacted)
        self.assertEqual(redacted.count("[REDACTED]"), 3)

    def test_ensure_disclosure_always_present(self) -> None:
        self.assertEqual(ensure_disclosure(""), DEFAULT_GREETING)
        self.assertEqual(ensure_disclosure("   "), DEFAULT_GREETING)

        custom = "Hi Jordan, checking on the delivery."
        out = ensure_disclosure(custom)
        self.assertTrue(out.startswith(DEFAULT_DISCLOSURE))
        self.assertTrue(out.endswith(custom))

        already = "Hello, I am an AI assistant and this call is transcribed. Ready?"
        self.assertEqual(ensure_disclosure(already), already)

    def test_settings_always_binds_loopback(self) -> None:
        with patch.dict(os.environ, {"OPENCALL_PORT": "9999"}, clear=True):
            s = Settings.from_env(Path("/tmp/example-opencall"))
            self.assertEqual(s.host, "127.0.0.1")
            self.assertEqual(s.port, 9999)
            self.assertEqual(s.session_path.name, "opencall.session")
            self.assertEqual(s.kokoro_model_path.name, "kokoro-v1.0.int8.onnx")

    def test_settings_json_atomic_chmod_600_and_never_stores_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data" / "settings.json"
            with patch.dict(os.environ, {}, clear=True):
                errors = update_settings_file(
                    path,
                    {
                        "groq_api_key": "gsk_sample_secret_1234",
                        "tg_api_id": "123456",
                        "tg_api_hash": "abcdef987654",
                        "voice": "am_adam",
                        "vad_threshold": 600,
                        "pause_seconds": 1.1,
                        "turn_seconds": 2.5,
                        "login_code": "99999",
                        "two_step_password": "secret-password",
                    },
                )
                self.assertEqual(errors, [])
                mode = stat.S_IMODE(path.stat().st_mode)
                self.assertEqual(mode, 0o600)

                raw = read_settings_file(path)
                self.assertNotIn("login_code", raw)
                self.assertNotIn("two_step_password", raw)
                self.assertEqual(raw["voice"], "am_adam")

                # Public view is write-only for secrets: saved + last4 only.
                view = public_settings_view(path)
                self.assertNotIn("gsk_sample_secret_1234", str(view))
                self.assertNotIn("abcdef987654", str(view))
                self.assertTrue(view["secrets"]["groq_api_key"]["saved"])
                self.assertEqual(view["secrets"]["groq_api_key"]["last4"], "1234")
                self.assertEqual(view["secrets"]["groq_api_key"]["source"], "file")
                self.assertFalse(view["secrets"]["groq_api_key"]["read_only"])
                self.assertEqual(view["settings"]["voice"]["value"], "am_adam")

                # known_env_secrets includes file secrets for redaction.
                self.assertIn("gsk_sample_secret_1234", known_env_secrets(path))

                # Delete secret works for file-backed values.
                self.assertIsNone(delete_secret(path, "groq_api_key"))
                self.assertEqual(get_secret_with_source(path, "groq_api_key"), ("", "none"))

    def test_env_override_takes_precedence_and_is_read_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data" / "settings.json"
            with patch.dict(os.environ, {}, clear=True):
                update_settings_file(path, {"groq_api_key": "gsk_from_file_1111", "voice": "af_sky"})

            with patch.dict(
                os.environ,
                {"GROQ_API_KEY": "gsk_from_env_9999", "OPENCALL_VOICE": "bf_emma"},
                clear=True,
            ):
                val, source = get_secret_with_source(path, "groq_api_key")
                self.assertEqual(val, "gsk_from_env_9999")
                self.assertEqual(source, "env")

                view = public_settings_view(path)
                self.assertTrue(view["secrets"]["groq_api_key"]["read_only"])
                self.assertEqual(view["secrets"]["groq_api_key"]["last4"], "9999")
                self.assertTrue(view["settings"]["voice"]["read_only"])
                self.assertEqual(view["settings"]["voice"]["value"], "bf_emma")

                # Browser cannot delete env-overridden secret.
                self.assertIsNotNone(delete_secret(path, "groq_api_key"))

    def test_invalid_api_id_rejected_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data" / "settings.json"
            with patch.dict(os.environ, {}, clear=True):
                errors = update_settings_file(path, {"tg_api_id": "not-a-number"})
                self.assertEqual(len(errors), 1)
                self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
