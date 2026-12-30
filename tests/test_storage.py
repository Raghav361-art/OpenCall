"""Tests for opencall.storage (sample data only)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from opencall.storage import (
    TranscriptEntry,
    append_call_record,
    append_message,
    build_call_record,
    read_call_history,
    read_messages,
    read_schedule,
    write_schedule,
)


class TestStorage(unittest.TestCase):
    def test_messages_roundtrip_newest_first_and_redacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "messages.txt"
            self.assertFalse(append_message(path, "   "))
            self.assertTrue(append_message(path, "Call Alex back after 5pm."))
            fake_key = "gsk_" + "Z" * 32
            self.assertTrue(append_message(path, f"Note {fake_key}", source="callback_form"))

            items = read_messages(path)
            self.assertEqual(len(items), 2)
            self.assertIn("[callback_form]", items[0]["text"])
            self.assertNotIn(fake_key, items[0]["text"])
            self.assertIn("[REDACTED]", items[0]["text"])
            self.assertEqual(items[1]["text"], "Call Alex back after 5pm.")

    def test_schedule_roundtrip_and_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "schedule.txt"
            self.assertEqual(read_schedule(path), "")
            write_schedule(path, "Monday: free after 3pm\n" * 200)
            self.assertEqual(len(read_schedule(path)), 3000)

    def test_call_history_roundtrip_and_skips_corrupt_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            rec1 = build_call_record(
                target="@example_user",
                started_at=100.0,
                ended_at=145.6,
                status="completed",
                transcript=[
                    TranscriptEntry(time="10:00:00", role="ai", text="Hello!"),
                    TranscriptEntry(time="10:00:05", role="caller", text="Hi there."),
                ],
            )
            append_call_record(path, rec1)
            with path.open("a", encoding="utf-8") as handle:
                handle.write("{not-json\n")
            rec2 = build_call_record(
                target="@second_user",
                started_at=200.0,
                ended_at=200.0,
                status="declined",
                transcript=[],
            )
            append_call_record(path, rec2)

            history = read_call_history(path)
            self.assertEqual(len(history), 2)
            self.assertEqual(history[0]["target"], "@second_user")
            self.assertEqual(history[0]["duration_seconds"], 0)
            self.assertEqual(history[1]["target"], "@example_user")
            self.assertEqual(history[1]["duration_seconds"], 46)
            self.assertEqual(len(history[1]["transcript"]), 2)


if __name__ == "__main__":
    unittest.main()
