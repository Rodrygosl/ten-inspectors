# Changelog

## 0.1.0 — 2026-12-29

First release.

- Ten deterministic inspectors: hook, structure, pacing, captions, audio,
  picture, motion, safe zone, technical, loop & CTA.
- Presets for Shorts, Reels, TikTok, YouTube and generic video.
- Caption readability (chars/s, flash cues, overlaps, dead zones) and
  beat-sheet structure checks (turn at 70–80%, closing question).
- Loudness vs −14 LUFS with two-pass `fix-audio` repair.
- Safe-zone proof overlay and contact-sheet generation.
- Text, JSON, Markdown and HTML reports; CI-friendly exit codes.
- Agent Skill (`skills/ten-inspectors/`) and GitHub Action.
