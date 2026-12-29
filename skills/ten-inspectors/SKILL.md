---
name: ten-inspectors
description: Pre-publish QC gate for short-form and AI video. Use before declaring any rendered video done or publishable — runs ten deterministic inspectors (hook, structure, pacing, captions, audio loudness, picture, motion, safe zone, technical, loop) and loops fix → re-inspect until all pass.
---

# Ten Inspectors — video QC gate

Never declare a video done on vibes. Measure it.

## Workflow

1. Run the gate on the rendered file (add captions/script when they exist):
   ```bash
   ten-inspectors check <video> --preset shorts \
     --captions <captions.srt> --script <script.md>
   ```
   If the CLI is not installed: `pip install .` from the ten-inspectors repo
   (requires ffmpeg on PATH, zero Python dependencies).
2. Read every FAIL and WARN. Each has a timestamp and a concrete fix.
3. Fix the cause in the source/render — not by arguing with the inspector.
   - Quiet/loud audio: `ten-inspectors fix-audio <video> --out <fixed.mp4>`
     (two-pass loudnorm to −14 LUFS, video stream untouched).
   - Safe zone / framing: generate `proof` and `contact-sheet` images and
     actually look at them before judging.
4. Re-run the gate. The same inspector that failed must pass.
5. Repeat until verdict is `SHIP` (or `SHIP WITH WARNINGS` with each warning
   explicitly accepted by the human).
6. Report the score, verdict, and any accepted warnings. Never hide a FAIL.

## Rules

- A defect a human catches after delivery becomes a permanent checklist item.
- Thresholds are heuristics, not platform promises. Never promise views.
- The video never leaves the machine: no uploads, no API keys.
