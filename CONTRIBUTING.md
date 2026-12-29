# Contributing

Thanks for helping videos ship without silent audio.

## Ground rules

- **Deterministic and local.** No network calls, no API keys, no telemetry.
- **Every finding needs a fix.** A check that cannot tell the creator what to
  do differently does not ship.
- **Honest limits.** Heuristics are labeled heuristics. Never promise views,
  retention, or platform behavior we cannot measure.
- **Zero Python dependencies.** ffmpeg/ffprobe are the only external tools.

## Adding a check

1. Pick the inspector it belongs to (one of the ten).
2. Give it a stable code (`AUD006`, `CAP005`, …) — codes never change meaning.
3. Add a unit test in `tests/test_core.py` with a synthetic case.
4. Run `python -m unittest discover -s tests -v` and the demo:
   `bash examples/make-demo.sh && ten-inspectors check demo-flawed.mp4`
   (the gate must still block the flawed demo).

## Pull requests

Small, focused, with tests. Describe the defect your check catches and a
real example of it biting someone.
