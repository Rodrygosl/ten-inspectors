"""Deterministic, local video QC. No network, no API key, no uploads.

Ten inspectors, each with one job. Every finding carries a timestamp (when
known) and a concrete fix. A FAIL blocks publishing (exit code 1); the same
inspector must pass on re-check before the video ships.
"""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

INSPECTORS = [
    ("hook", "Hook — the first 3 seconds"),
    ("structure", "Structure — hook, development, turn, payoff"),
    ("pacing", "Pacing — cuts, beats and dead zones"),
    ("captions", "Captions — readable at feed speed"),
    ("audio", "Audio — loudness, peaks, silence"),
    ("picture", "Picture — black frames"),
    ("motion", "Motion — frozen and static stretches"),
    ("safezone", "Safe zone — platform UI will not eat your text"),
    ("technical", "Technical — format the platform accepts"),
    ("loop", "Loop & CTA — the ending earns the replay"),
]

PRESETS = {
    "shorts": {"aspect": (9, 16), "min_w": 720, "max_duration": 180.0, "label": "YouTube Shorts"},
    "reels": {"aspect": (9, 16), "min_w": 720, "max_duration": 180.0, "label": "Instagram Reels"},
    "tiktok": {"aspect": (9, 16), "min_w": 720, "max_duration": 600.0, "label": "TikTok"},
    "youtube": {"aspect": (16, 9), "min_w": 1280, "max_duration": 43200.0, "label": "YouTube"},
    "generic": {"aspect": None, "min_w": 0, "max_duration": 43200.0, "label": "Generic"},
}


@dataclass
class Finding:
    inspector: str
    severity: str  # pass | warn | fail | info
    code: str
    message: str
    timestamp: float | None = None
    fix: str = ""


@dataclass
class Report:
    file: str
    preset: str
    duration: float | None = None
    findings: list[Finding] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)

    def add(self, inspector, severity, code, message, timestamp=None, fix=""):
        self.findings.append(Finding(inspector, severity, code, message, timestamp, fix))

    @property
    def score(self) -> int:
        score = 100
        per_inspector: dict[str, int] = {}
        for f in self.findings:
            penalty = {"fail": 14, "warn": 5, "info": 3}.get(f.severity, 0)
            # Cap the damage one inspector can do, so the score stays readable.
            used = per_inspector.get(f.inspector, 0)
            penalty = min(penalty, max(0, 20 - used))
            per_inspector[f.inspector] = used + penalty
            score -= penalty
        return max(0, score)

    @property
    def verdict(self) -> str:
        if any(f.severity == "fail" for f in self.findings):
            return "FIX FIRST"
        if any(f.severity in ("warn", "info") for f in self.findings):
            return "SHIP WITH WARNINGS"
        return "SHIP"

    def inspector_status(self) -> list[dict]:
        out = []
        for key, label in INSPECTORS:
            mine = [f for f in self.findings if f.inspector == key]
            if any(f.severity == "fail" for f in mine):
                status = "FAIL"
            elif any(f.severity == "warn" for f in mine):
                status = "WARN"
            elif any(f.severity == "pass" for f in mine):
                status = "PASS"
            else:
                status = "SKIP"
            out.append({"id": key, "label": label, "status": status,
                        "findings": [asdict(f) for f in mine]})
        return out

    def to_dict(self) -> dict:
        return {
            "tool": "ten-inspectors",
            "file": self.file,
            "preset": self.preset,
            "duration_s": self.duration,
            "score": self.score,
            "verdict": self.verdict,
            "metrics": self.metrics,
            "inspectors": self.inspector_status(),
        }


def _run(cmd: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def probe(path: Path) -> dict | None:
    if not shutil.which("ffprobe"):
        return None
    r = _run(["ffprobe", "-v", "quiet", "-print_format", "json",
              "-show_format", "-show_streams", str(path)])
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return None


def _fps(stream: dict) -> float | None:
    for key in ("avg_frame_rate", "r_frame_rate"):
        raw = stream.get(key, "")
        if "/" in raw:
            num, den = raw.split("/", 1)
            if float(den):
                return float(num) / float(den)
    return None


# ---------------------------------------------------------------- captions

_TS = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{3})\s*-->\s*(?:(\d+):)?(\d{1,2}):(\d{2})[,.](\d{3})")


def parse_captions(text: str) -> list[dict]:
    cues = []
    blocks = re.split(r"\n\s*\n", text.strip())
    for block in blocks:
        m = _TS.search(block)
        if not m:
            continue
        g = [int(x) if x else 0 for x in m.groups()]
        start = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        end = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        body = block[m.end():].strip()
        body = re.sub(r"<[^>]+>", "", body).replace("\n", " ").strip()
        cues.append({"start": start, "end": end, "text": body})
    return sorted(cues, key=lambda c: c["start"])


def check_captions(report: Report, cues: list[dict], duration: float | None) -> None:
    if not cues:
        report.add("captions", "warn", "CAP000", "Caption file has no readable cues.",
                   fix="Export an .srt/.vtt with timed cues.")
        return
    report.metrics["caption_cues"] = len(cues)
    first = cues[0]
    if first["start"] > 1.0:
        report.add("hook", "warn", "HOOK001",
                   f"First caption/word lands at {first['start']:.1f}s; the hook window is 0-3s.",
                   first["start"], "Start speaking on frame 1; move the first line earlier.")
    else:
        report.add("hook", "pass", "HOOK000",
                   f"First word at {first['start']:.2f}s — inside the hook window.", first["start"])
    prev_end = None
    problems = 0
    for cue in cues:
        span = cue["end"] - cue["start"]
        chars = len(cue["text"])
        if span <= 0:
            report.add("captions", "fail", "CAP001", "Cue ends before it starts.", cue["start"],
                       "Fix the cue timing.")
            problems += 1
            continue
        cps = chars / span
        if cps > 21:
            report.add("captions", "warn", "CAP002",
                       f"Caption at {cps:.0f} chars/s is too fast to read: “{cue['text'][:40]}…”",
                       cue["start"], "Split the cue or hold it longer (target ≤ 17 chars/s).")
            problems += 1
        if span < 0.35 and chars > 4:
            report.add("captions", "warn", "CAP003",
                       f"Flash caption ({span:.2f}s): “{cue['text'][:40]}”", cue["start"],
                       "Hold each caption at least ~0.8s.")
            problems += 1
        if prev_end is not None and cue["start"] < prev_end - 0.01:
            report.add("captions", "warn", "CAP004", "Overlapping captions.", cue["start"],
                       "End the previous cue before this one starts.")
            problems += 1
        if prev_end is not None and cue["start"] - prev_end > 3.0:
            report.add("pacing", "warn", "PACE001",
                       f"{cue['start'] - prev_end:.1f}s with no speech or caption — a dead zone.",
                       prev_end, "Cut the gap or add a beat (new shot, sound, or line).")
        prev_end = cue["end"]
    if duration and cues[-1]["end"] < duration - 2.5:
        report.add("loop", "warn", "LOOP001",
                   f"Speech ends at {cues[-1]['end']:.1f}s but the video runs {duration:.1f}s — "
                   "a voiceless tail.", cues[-1]["end"],
                   "End on the payoff/question, or loop straight back to frame 1.")
    if problems == 0:
        report.add("captions", "pass", "CAP000",
                   f"{len(cues)} cues, all readable at feed speed.")


# ------------------------------------------------------------------ script

_BEAT = re.compile(r"\[(\d{1,2}):(\d{2})(?:[.:](\d))?\]\s*(.*)")


def check_script(report: Report, text: str) -> None:
    beats = []
    for line in text.splitlines():
        m = _BEAT.search(line)
        if m:
            t = int(m.group(1)) * 60 + int(m.group(2)) + (int(m.group(3) or 0) / 10)
            beats.append((t, m.group(4).strip()))
    words = len(re.findall(r"\S+", re.sub(r"\[[^\]]*\]", " ", text)))
    est = words / 2.6 if words else 0  # ~156 wpm spoken
    report.metrics["script_words"] = words
    report.metrics["script_est_seconds"] = round(est, 1)
    if beats:
        total = max(beats[-1][0] * 1.1, 1)
        gaps = [(b[0] - a[0], a[0]) for a, b in zip(beats, beats[1:])]
        for gap, at in gaps:
            if gap > 6.0:
                report.add("pacing", "warn", "PACE002",
                           f"{gap:.1f}s beat with no new shot/information planned.", at,
                           "Split beats to 2-3s; something must change on screen.")
        turn_words = ("but", "until", "suddenly", "turns out", "secret", "actually",
                      "mas", "até que", "de repente", "segredo", "na verdade")
        turns = [t for t, line in beats if any(re.search(rf"\b{re.escape(w)}\b", line.lower()) for w in turn_words)]
        if turns:
            pct = turns[0] / total * 100
            sev = "pass" if 65 <= pct <= 85 else "warn"
            report.add("structure", sev, "STR001",
                       f"Turn lands at {turns[0]:.0f}s ({pct:.0f}% of the video).",
                       turns[0], "Aim for the turn at 70-80%, then pay off fast.")
        else:
            report.add("structure", "info", "STR002",
                       "No explicit turn marker found in the beat sheet.",
                       fix="Mark the turn beat (the reveal) around 70-80%.")
    tail = "\n".join(text.strip().splitlines()[-3:])
    if "?" not in tail:
        report.add("loop", "warn", "LOOP002",
                   "No question in the script — nothing pulls a comment or a replay.",
                   fix="End with one specific question, or a line that loops to frame 1.")
    else:
        report.add("loop", "pass", "LOOP000", "Script ends with a question/loop hook.")
    first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()
                       and not ln.strip().startswith("#")), "")
    hook_words = len(first_line.split())
    if hook_words > 14:
        report.add("hook", "warn", "HOOK002",
                   f"Opening line is {hook_words} words — the promise lands late.",
                   0.0, "Say the absurd thing first, in under ~10 words.")
    if est and est > 95:
        report.add("structure", "info", "STR003",
                   f"Script reads ~{est:.0f}s at speaking pace; short-form sweet spot is under 90s.")


# ------------------------------------------------------------------- media

def _ffmpeg_filter(path: Path, vf: str | None = None, af: str | None = None) -> str:
    cmd = ["ffmpeg", "-hide_banner", "-nostats", "-i", str(path)]
    if vf:
        cmd += ["-vf", vf, "-an"]
    if af:
        cmd += ["-af", af, "-vn"]
    cmd += ["-f", "null", "-"]
    return _run(cmd).stderr


def parse_loudnorm(stderr: str) -> dict | None:
    m = re.search(r"\{\s*\"input_i\".*?\}", stderr, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def parse_intervals(stderr: str, start_key: str, end_key: str) -> list[tuple[float, float]]:
    starts = [float(x) for x in re.findall(rf"{start_key}:\s*([\d.]+)", stderr)]
    ends = [float(x) for x in re.findall(rf"{end_key}:\s*([\d.]+)", stderr)]
    return list(zip(starts, ends))


def check_media(report: Report, path: Path, preset: dict, fast: bool) -> None:
    data = probe(path)
    if data is None:
        report.add("technical", "fail", "TECH000",
                   "ffprobe could not read this file (missing ffmpeg, or corrupt media).",
                   fix="Install ffmpeg and re-export the video.")
        return
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = data.get("format", {})
    duration = float(fmt.get("duration") or 0) or None
    report.duration = duration
    report.metrics["duration_s"] = duration
    if video is None:
        report.add("technical", "fail", "TECH001", "No video stream found.")
        return
    w, h = int(video.get("width") or 0), int(video.get("height") or 0)
    _rot = str((video.get("tags") or {}).get("rotate") or "")
    for _sd in video.get("side_data_list") or []:
        _rot = str(_sd.get("rotation", _rot))
    if _rot.lstrip("-") in ("90", "270"):
        w, h = h, w
    fps = _fps(video)
    report.metrics.update({"width": w, "height": h, "fps": round(fps, 2) if fps else None,
                           "video_codec": video.get("codec_name"),
                           "pix_fmt": video.get("pix_fmt"),
                           "audio_codec": audio.get("codec_name") if audio else None})
    if preset["aspect"] and w and h:
        want = preset["aspect"][0] / preset["aspect"][1]
        if abs(w / h - want) > 0.02:
            report.add("technical", "fail", "TECH002",
                       f"{w}x{h} is not {preset['aspect'][0]}:{preset['aspect'][1]} for {preset['label']}.",
                       fix="Re-export at 1080x1920 (9:16) without letterbox bars.")
        else:
            report.add("technical", "pass", "TECH000", f"{w}x{h} matches {preset['label']} framing.")
    if preset["min_w"] and w < preset["min_w"]:
        report.add("technical", "warn", "TECH003",
                   f"Width {w}px is soft for {preset['label']} (platforms recompress).",
                   fix="Export at 1080px on the short side.")
    if fps and not (23 <= fps <= 61):
        report.add("technical", "warn", "TECH004", f"Unusual frame rate: {fps:.2f} fps.",
                   fix="Export at 24, 25, 30 or 60 fps.")
    if video.get("pix_fmt") not in (None, "yuv420p", "yuvj420p"):
        report.add("technical", "warn", "TECH005",
                   f"Pixel format {video.get('pix_fmt')} can break platform players.",
                   fix="Export yuv420p.")
    if duration and duration > preset["max_duration"]:
        report.add("technical", "warn", "TECH006",
                   f"{duration:.0f}s exceeds the {preset['label']} limit ({preset['max_duration']:.0f}s).")
    has_audio = audio is not None
    if not has_audio:
        report.add("audio", "fail", "AUD000", "No audio stream — silent videos get swiped past.",
                   fix="Add voice/music and re-export with AAC audio.")
    if not shutil.which("ffmpeg"):
        report.add("audio", "warn", "AUD001", "ffmpeg not found; loudness not measured.")
        return

    if has_audio:
        loud = parse_loudnorm(_ffmpeg_filter(path, af="loudnorm=print_format=json"))
        if loud:
            lufs = float(loud["input_i"]); tp = float(loud["input_tp"])
            report.metrics.update({"lufs": lufs, "true_peak_dbtp": tp})
            if lufs < -17:
                report.add("audio", "fail", "AUD002",
                           f"Too quiet: {lufs:.1f} LUFS (target -14). Quiet uploads are not turned up.",
                           fix="Run: ten-inspectors fix-audio <file>  (two-pass loudnorm to -14 LUFS).")
            elif lufs > -11:
                report.add("audio", "warn", "AUD003",
                           f"Too loud: {lufs:.1f} LUFS; the platform will turn it down and squash it.",
                           fix="Normalize to -14 LUFS, true peak ≤ -1 dBTP.")
            else:
                report.add("audio", "pass", "AUD000", f"Loudness {lufs:.1f} LUFS, true peak {tp:.1f} dBTP.")
            if tp > -0.9:
                report.add("audio", "warn", "AUD004",
                           f"True peak {tp:.1f} dBTP risks clipping after platform re-encode.",
                           fix="Ceiling at -1 dBTP.")

        silence = parse_intervals(
            _ffmpeg_filter(path, af="silencedetect=noise=-35dB:d=0.6"),
            "silence_start", "silence_end")
        report.metrics["silence_gaps"] = [[round(a, 2), round(b, 2)] for a, b in silence]
        for a, b in silence:
            if a < 0.5 and b - a > 0.6:
                whole = bool(duration and (b - a) > duration * 0.8)
                report.add("hook", "fail", "HOOK003",
                           (f"Audio is below the silence threshold for {b - a:.1f}s — effectively silent."
                            if whole else
                            f"Video opens with {b - a:.1f}s of silence. The hook is dead air."), a,
                           "Raise/master the audio (fix-audio)." if whole else "Trim to the first sound/word.")
            elif b - a > 1.2:
                report.add("audio", "warn", "AUD005",
                           f"{b - a:.1f}s of dead air.", a, "Cut it or fill it with a beat.")

    black = parse_intervals(
        _ffmpeg_filter(path, vf="blackdetect=d=0.4:pix_th=0.10"),
        "black_start", "black_end")
    for a, b in black:
        if a < 0.5:
            report.add("hook", "fail", "HOOK004",
                       f"Opens on {b - a:.1f}s of black frames.", a,
                       "First frame must already show the subject.")
        else:
            report.add("picture", "warn", "PIC001", f"{b - a:.1f}s of black frames.", a,
                       "Check for a missing clip or a fade that went too far.")
    if not black:
        report.add("picture", "pass", "PIC000", "No black-frame stretches.")

    if fast:
        report.add("motion", "info", "MOT000", "Skipped in --fast mode.")
        report.add("pacing", "info", "PACE000", "Scene pacing skipped in --fast mode.")
        return

    freeze_err = _ffmpeg_filter(path, vf="freezedetect=n=-50dB:d=1.5")
    freezes = parse_intervals(freeze_err, "freeze_start", "freeze_end")
    _fstarts = [float(x) for x in re.findall(r"freeze_start:\s*([\d.]+)", freeze_err)]
    if duration and len(_fstarts) > len(freezes):
        freezes.append((_fstarts[-1], duration))
    report.metrics["freeze_gaps"] = [[round(a, 2), round(b, 2)] for a, b in freezes]
    for a, b in freezes:
        report.add("motion", "warn", "MOT001",
                   f"Picture is frozen for {b - a:.1f}s — viewers read it as a stuck video.", a,
                   "Add camera/subject motion, or cut the stretch.")
    if not freezes:
        report.add("motion", "pass", "MOT000", "No frozen stretches ≥1.5s.")

    scene_err = _ffmpeg_filter(
        path, vf="select='gt(scene,0.4)',metadata=print:key=lavfi.scene_score")
    cuts = sorted({float(x) for x in re.findall(r"pts_time:([\d.]+)", scene_err)})
    report.metrics["scene_cuts_s"] = [round(c, 2) for c in cuts]
    if duration and duration > 8:
        points = [0.0] + cuts + [duration]
        longest = max((b - a, a) for a, b in zip(points, points[1:]))
        if longest[0] > 6.0:
            report.add("pacing", "warn", "PACE003",
                       f"Longest shot runs {longest[0]:.1f}s with no cut or composition change.",
                       longest[1], "Change shot/composition every ~1.2-3s in short-form.")
        else:
            report.add("pacing", "pass", "PACE000",
                       f"{len(cuts)} cuts; longest shot {longest[0]:.1f}s.")


def inspect_video(path: str | Path, preset: str = "shorts",
                  captions: str | Path | None = None,
                  script: str | Path | None = None,
                  fast: bool = False) -> Report:
    path = Path(path)
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset {preset!r}; choose from {sorted(PRESETS)}")
    preset_cfg = PRESETS[preset]
    report = Report(file=str(path), preset=preset)
    if not path.exists():
        report.add("technical", "fail", "TECH404", f"File not found: {path}")
        return report
    check_media(report, path, preset_cfg, fast)
    if captions and Path(captions).exists():
        check_captions(report, parse_captions(Path(captions).read_text(
            encoding="utf-8", errors="replace")), report.duration)
    elif captions:
        report.add("captions", "fail", "CAP404", f"Caption file not found: {captions}")
    else:
        report.add("captions", "info", "CAP100",
                   "No caption file given; caption readability not checked.",
                   fix="Pass --captions captions.srt to enable the captions inspector.")
    if script and Path(script).exists():
        check_script(report, Path(script).read_text(encoding="utf-8", errors="replace"))
    elif script:
        report.add("structure", "fail", "STR404", f"Script file not found: {script}")
    else:
        report.add("structure", "info", "STR100",
                   "No script/beat sheet given; structure not checked.",
                   fix="Pass --script script.md with [mm:ss] beats.")
    if report.metrics.get("height", 0) > report.metrics.get("width", 0):
        report.add("safezone", "pass", "SAFE000",
                   "Vertical framing; verify text placement with the proof overlay.",
                   fix="Run: ten-inspectors proof <file> --out proof.png")
    else:
        report.add("safezone", "info", "SAFE000",
                   "Safe zone needs eyes on a frame: generate the proof overlay and look.",
                   fix="Run: ten-inspectors proof <file> --out proof.png")
    return report


def fix_audio(path: Path, out: Path, target_lufs: float = -14.0) -> dict:
    """Two-pass loudnorm. Video stream is copied untouched."""
    measured = parse_loudnorm(_ffmpeg_filter(path, af=f"loudnorm=I={target_lufs}:TP=-1:LRA=11:print_format=json"))
    if not measured:
        raise RuntimeError("Could not measure loudness (ffmpeg loudnorm failed).")
    af = (f"loudnorm=I={target_lufs}:TP=-1:LRA=11"
          f":measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
          f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
          f":offset={measured['target_offset']}:linear=true")
    r = _run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-i", str(path),
              "-c:v", "copy", "-af", af, "-c:a", "aac", "-b:a", "192k", str(out)])
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-800:])
    after = parse_loudnorm(_ffmpeg_filter(out, af="loudnorm=print_format=json"))
    return {"before_lufs": float(measured["input_i"]),
            "after_lufs": float(after["input_i"]) if after else None,
            "after_true_peak": float(after["input_tp"]) if after else None,
            "out": str(out)}


def safezone_proof(path: Path, out: Path, at: float = 1.0) -> Path:
    """Burn platform danger zones onto one frame: red top/bottom/right rail."""
    data = probe(path) or {}
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    w, h = int(video.get("width") or 1080), int(video.get("height") or 1920)
    top, bottom, right = int(h * 0.15), int(h * 0.35), int(w * 0.18)
    # Blend translucent danger zones over the frame (drawbox fill alone
    # replaces pixels instead of blending on some ffmpeg builds).
    fc = (f"[0:v]format=rgba,split=2[base][zones];"
          f"[zones]drawbox=x=0:y=0:w={w}:h={top}:color=red:t=fill,"
          f"drawbox=x=0:y={h-bottom}:w={w}:h={bottom}:color=red:t=fill,"
          f"drawbox=x={w-right}:y={int(h*0.45)}:w={right}:h={int(h*0.35)}:color=orange:t=fill,"
          f"format=rgba,colorchannelmixer=aa=0.45[overlay];"
          f"[base][overlay]overlay=0:0,"
          f"drawbox=x={int(w*0.06)}:y={top}:w={w-right-int(w*0.06)}:h={h-top-bottom}:color=green:t=6")
    r = _run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-ss", str(at), "-i", str(path),
              "-frames:v", "1", "-filter_complex", fc, str(out)])
    if r.returncode != 0 or not out.exists():
        raise RuntimeError(f"Safe-zone proof failed (sample at {at}s may be past the end).")
    return out


def contact_sheet(path: Path, out: Path, cols: int = 5, rows: int = 4) -> Path:
    data = probe(path) or {}
    duration = float((data.get("format") or {}).get("duration") or 10)
    fps = max(cols * rows / max(duration, 1), 0.05)
    vf = f"fps={fps:.4f},scale=216:-2,tile={cols}x{rows}:margin=4:padding=4"
    r = _run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-i", str(path),
              "-vf", vf, "-frames:v", "1", str(out)])
    if r.returncode != 0 or not out.exists():
        raise RuntimeError("Contact sheet failed.")
    return out
