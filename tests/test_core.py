import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ten_inspectors.core import (  # noqa: E402
    Report, check_captions, check_script, inspect_video,
    parse_captions, parse_intervals, parse_loudnorm,
)

SRT = """1
00:00:00,100 --> 00:00:01,400
The clock struck yesterday!

2
00:00:01,500 --> 00:00:03,000
Nobody in the station believed it.

3
00:00:03,100 --> 00:00:04,600
What would you do?
"""


class TestCaptions(unittest.TestCase):
    def test_parse_srt(self):
        cues = parse_captions(SRT)
        self.assertEqual(len(cues), 3)
        self.assertAlmostEqual(cues[0]["start"], 0.1)
        self.assertIn("clock", cues[0]["text"])

    def test_fast_caption_warns(self):
        report = Report("x.mp4", "shorts")
        cues = parse_captions(
            "1\n00:00:00,000 --> 00:00:00,500\n"
            "This caption is far too long to read in half a second flat\n")
        check_captions(report, cues, 10.0)
        self.assertTrue(any(f.code == "CAP002" for f in report.findings))

    def test_dead_zone_warns(self):
        report = Report("x.mp4", "shorts")
        cues = parse_captions(SRT + "\n4\n00:00:09,000 --> 00:00:10,000\nLate line.\n")
        check_captions(report, cues, 11.0)
        self.assertTrue(any(f.code == "PACE001" for f in report.findings))


class TestScript(unittest.TestCase):
    def test_turn_and_question(self):
        report = Report("x.mp4", "shorts")
        check_script(report, "[00:00] The clock struck yesterday!\n"
                             "[00:20] He ran across the platform.\n"
                             "[00:36] But the train was protecting him.\n"
                             "[00:44] What would you do?\n")
        codes = {f.code for f in report.findings}
        self.assertIn("STR001", codes)
        self.assertIn("LOOP000", codes)

    def test_no_question_warns(self):
        report = Report("x.mp4", "shorts")
        check_script(report, "[00:00] Hello there.\n[00:10] The end.\n")
        self.assertTrue(any(f.code == "LOOP002" for f in report.findings))


class TestParsers(unittest.TestCase):
    def test_loudnorm_json(self):
        stderr = 'noise\n{\n "input_i" : "-23.10",\n "input_tp" : "-4.20"\n}\n'
        data = parse_loudnorm(stderr)
        self.assertEqual(data["input_i"], "-23.10")

    def test_intervals(self):
        stderr = "silence_start: 1.25\nsilence_end: 2.75 | silence_duration: 1.5\n"
        self.assertEqual(parse_intervals(stderr, "silence_start", "silence_end"),
                         [(1.25, 2.75)])

    def test_score_and_verdict(self):
        report = Report("x.mp4", "shorts")
        report.add("audio", "fail", "AUD002", "quiet")
        self.assertEqual(report.verdict, "FIX FIRST")
        self.assertLess(report.score, 100)
        self.assertEqual(len(report.inspector_status()), 10)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "ffmpeg required")
class TestEndToEnd(unittest.TestCase):
    def _make_video(self, folder: Path, name: str, volume: str) -> Path:
        out = folder / name
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostats", "-y",
             "-f", "lavfi", "-i", "testsrc2=size=720x1280:rate=30:duration=6",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
             "-af", f"volume={volume}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-shortest", str(out)],
            check=True, capture_output=True)
        return out

    def test_quiet_video_fails_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = self._make_video(Path(tmp), "quiet.mp4", "0.02")
            report = inspect_video(video, "shorts", fast=True)
            self.assertTrue(any(f.inspector == "audio" and f.severity == "fail"
                                for f in report.findings))
            self.assertEqual(report.verdict, "FIX FIRST")

    def test_missing_file(self):
        report = inspect_video("does-not-exist.mp4")
        self.assertEqual(report.verdict, "FIX FIRST")


if __name__ == "__main__":
    unittest.main()
