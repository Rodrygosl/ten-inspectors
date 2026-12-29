# Ten Inspectors report — `demo-flawed.mp4`

**Score 61/100 · Verdict: FIX FIRST** · preset `shorts`

| Inspector | Status |
|---|---|
| Hook — the first 3 seconds | ❌ FAIL |
| Structure — hook, development, turn, payoff | ✅ PASS |
| Pacing — cuts, beats and dead zones | ⚠️ WARN |
| Captions — readable at feed speed | ✅ PASS |
| Audio — loudness, peaks, silence | ❌ FAIL |
| Picture — black frames | ➖ SKIP |
| Motion — frozen and static stretches | ✅ PASS |
| Safe zone — platform UI will not eat your text | ✅ PASS |
| Technical — format the platform accepts | ✅ PASS |
| Loop & CTA — the ending earns the replay | ✅ PASS |

## Findings

- ❌ **HOOK003** [00:00.0] Audio is below the silence threshold for 10.0s — effectively silent. _Fix: Raise/master the audio (fix-audio)._
- ❌ **HOOK004** [00:00.0] Opens on 1.0s of black frames. _Fix: First frame must already show the subject._
- ✅ **HOOK000** [00:00.1] First word at 0.10s — inside the hook window.
- ✅ **STR001** [00:07.0] Turn lands at 7s (71% of the video).
- ⚠️ **PACE003** [00:01.0] Longest shot runs 9.0s with no cut or composition change. _Fix: Change shot/composition every ~1.2-3s in short-form._
- ✅ **CAP000** 5 cues, all readable at feed speed.
- ❌ **AUD002** Too quiet: -52.2 LUFS (target -14). Quiet uploads are not turned up. _Fix: Run: ten-inspectors fix-audio <file>  (two-pass loudnorm to -14 LUFS)._
- ✅ **MOT000** No frozen stretches ≥1.5s.
- ✅ **SAFE000** Vertical framing; verify text placement with the proof overlay.
- ✅ **TECH000** 720x1280 matches YouTube Shorts framing.
- ✅ **LOOP000** Script ends with a question/loop hook.

_Generated locally by ten-inspectors. No upload, no API key._
