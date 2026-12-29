# 🔟 Ten Inspectors

### The 10-inspector pre-publish QC gate for short-form & AI video

[![CI](https://github.com/Rodrygosl/ten-inspectors/actions/workflows/ci.yml/badge.svg)](https://github.com/Rodrygosl/ten-inspectors/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![No API key](https://img.shields.io/badge/API%20key-none-brightgreen.svg)](#why)

**Your video looks fine to you. It does not look fine to the feed.**
Quiet audio, a black opening frame, captions nobody can read at feed speed,
text hiding under the platform buttons, a 9-second shot with nothing changing —
viewers spot these in three seconds and swipe. Ten Inspectors spots them first,
locally, deterministically, with timestamps and concrete fixes.

```bash
ten-inspectors check video.mp4 --preset shorts \
  --captions captions.srt --script script.md
```

```text
ten-inspectors — demo-flawed.mp4 (shorts)
Score 61/100 · Verdict: FIX FIRST

❌ Hook — the first 3 seconds
   ❌ HOOK004 [00:00.0] Opens on 1.0s of black frames.
      fix: First frame must already show the subject.
❌ Audio — loudness, peaks, silence
   ❌ AUD002 Too quiet: -52.2 LUFS (target -14). Quiet uploads are not turned up.
      fix: Run: ten-inspectors fix-audio <file>  (two-pass loudnorm to -14 LUFS).
✅ Structure — hook, development, turn, payoff
   ✅ STR001 [00:36.0] Turn lands at 7s (70% of the video).
```

Real output on the bundled flawed demo — [full example report](docs/example-report.md).

## The ten inspectors

| # | Inspector | What it catches |
|---|---|---|
| 1 | **Hook** | Silence/black frames in the opening, first word landing late, opening line too long |
| 2 | **Structure** | Turn outside the 70–80% window, script too long for short-form |
| 3 | **Pacing** | Dead zones with no speech, beats and shots that run too long |
| 4 | **Captions** | Too-fast captions (chars/s), flash cues, overlaps |
| 5 | **Audio** | Loudness vs −14 LUFS, true peak, dead air |
| 6 | **Picture** | Black-frame stretches |
| 7 | **Motion** | Frozen picture that reads as a stuck video |
| 8 | **Safe zone** | Proof overlay so *your eyes* verify text vs platform UI |
| 9 | **Technical** | Aspect, resolution, fps, pixel format, duration per platform |
| 10 | **Loop & CTA** | Voiceless tails, endings with no question or loop |

Findings carry a **timestamp** (when measured) and a **fix**. A FAIL blocks publishing
(exit code `1`) — fix it, re-run, and the same inspector must pass before you ship.
That loop is the whole point: *inspect → fix → re-inspect → ship.*

## Install

Requires Python 3.10+ and [ffmpeg](https://ffmpeg.org/download.html) on your PATH.
Zero Python dependencies.

```bash
# From source (PyPI release planned)
git clone https://github.com/Rodrygosl/ten-inspectors
cd ten-inspectors && pip install .

# Or run without installing
PYTHONPATH=src python -m ten_inspectors check video.mp4
```

## Use

```bash
# Full gate: video + captions + beat sheet
ten-inspectors check video.mp4 --preset tiktok \
  --captions captions.srt --script script.md

# Machine-readable / shareable reports
ten-inspectors check video.mp4 --format json
ten-inspectors check video.mp4 --format markdown --out report.md
ten-inspectors check video.mp4 --format html --out report.html

# Repair quiet/loud audio (two-pass loudnorm, video stream untouched)
ten-inspectors fix-audio video.mp4 --out video-mastered.mp4
# Audio mastered: -52.2 → -14.1 LUFS (true peak -9.8 dBTP)

# See the whole video at a glance, and where platform UI will cover it
ten-inspectors contact-sheet video.mp4 --out sheet.jpg
ten-inspectors proof video.mp4 --out proof.png --at 3
```

![Safe-zone proof](docs/safezone-proof.png)
![Contact sheet](docs/contact-sheet.jpg)

Presets: `shorts` · `reels` · `tiktok` · `youtube` · `generic`.
`--fast` skips freeze/scene analysis. `--strict` makes warnings fail too — use it in CI.

### Beat sheets

Give the structure inspector something to measure — a Markdown file with
`[mm:ss]` beats (see [examples/script.md](examples/script.md)):

```markdown
[00:00] The clock struck yesterday!
[00:20] He grabbed the key and ran for the tower.
[00:36] But the clock was not broken — it was protecting the town.
[00:47] Would you have turned the key?
```

## Use it as an Agent Skill 🤖

Built for the agent era: your coding agent runs the gate before *it* ships a video.
Copy [`skills/ten-inspectors/`](skills/ten-inspectors/SKILL.md) into your agent's
skills directory (Claude Code, Codex, Cursor, Copilot…) and it will inspect,
fix, and re-inspect until all ten pass — instead of declaring "done" on a
video with silent audio.

## GitHub Action

```yaml
- uses: Rodrygosl/ten-inspectors@v1
  with:
    file: out/video.mp4
    preset: shorts
    captions: out/captions.srt
```

## Why

- **Local & private** — your video never leaves your machine. No upload, no account, no API key.
- **Deterministic** — measurements, not vibes. Same file, same verdict, every run.
- **Honest limits** — it measures what can be measured (loudness, timing, format,
  structure) and generates proof images for what needs eyes (safe zone, framing).
  It does not promise views. Nobody honest can.
- **Born from production** — the checklist comes from shipping daily short-form
  and coded-cartoon video, where every one of these defects was caught by a
  human eye *after* delivery — until the inspectors existed.

## Development

```bash
python -m unittest discover -s tests -v
bash examples/make-demo.sh   # generates a deliberately flawed demo video
```

Contributions welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
New inspector checks need a test and a concrete fix message.

## License

MIT © Rodrigo da Silva Luz. Use it, ship better video.
