"""Command line interface: check, fix-audio, proof, contact-sheet."""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

from . import __version__
from .core import PRESETS, Report, contact_sheet, fix_audio, inspect_video, safezone_proof

ICONS = {"PASS": "✅", "WARN": "⚠️", "FAIL": "❌", "SKIP": "➖",
         "pass": "✅", "warn": "⚠️", "fail": "❌", "info": "ℹ️"}


def _fmt_ts(ts: float | None) -> str:
    if ts is None:
        return ""
    return f" [{int(ts // 60):02d}:{ts % 60:04.1f}]"


def render_text(report: Report) -> str:
    lines = [f"ten-inspectors — {Path(report.file).name} ({report.preset})",
             f"Score {report.score}/100 · Verdict: {report.verdict}", ""]
    for insp in report.inspector_status():
        lines.append(f"{ICONS[insp['status']]} {insp['label']}")
        for f in insp["findings"]:
            lines.append(f"   {ICONS[f['severity']]} {f['code']}{_fmt_ts(f['timestamp'])} {f['message']}")
            if f["fix"] and f["severity"] in ("warn", "fail"):
                lines.append(f"      fix: {f['fix']}")
    return "\n".join(lines)


def render_markdown(report: Report) -> str:
    lines = [f"# Ten Inspectors report — `{Path(report.file).name}`", "",
             f"**Score {report.score}/100 · Verdict: {report.verdict}** · preset `{report.preset}`", "",
             "| Inspector | Status |", "|---|---|"]
    for insp in report.inspector_status():
        lines.append(f"| {insp['label']} | {ICONS[insp['status']]} {insp['status']} |")
    lines += ["", "## Findings", ""]
    for insp in report.inspector_status():
        for f in insp["findings"]:
            lines.append(f"- {ICONS[f['severity']]} **{f['code']}**{_fmt_ts(f['timestamp'])} {f['message']}"
                         + (f" _Fix: {f['fix']}_" if f["fix"] and f["severity"] in ("warn", "fail") else ""))
    lines += ["", "_Generated locally by ten-inspectors. No upload, no API key._"]
    return "\n".join(lines)


def render_html(report: Report) -> str:
    rows = "".join(
        f"<tr><td>{ICONS[i['status']]}</td><td>{html.escape(i['label'])}</td>"
        f"<td>{i['status']}</td></tr>" for i in report.inspector_status())
    items = "".join(
        f"<li>{ICONS[f.severity]} <b>{f.code}</b>{_fmt_ts(f.timestamp)} {html.escape(f.message)}"
        + (f"<br><i>fix: {html.escape(f.fix)}</i>" if f.fix and f.severity in ("warn", "fail") else "")
        + "</li>" for f in report.findings)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Ten Inspectors — {html.escape(Path(report.file).name)}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:820px;margin:40px auto;padding:0 20px;background:#0b0f14;color:#e6edf3}}
table{{border-collapse:collapse;width:100%}}td{{border-bottom:1px solid #26313d;padding:8px}}
.score{{font-size:56px;font-weight:800}}</style></head><body>
<h1>Ten Inspectors</h1><p>{html.escape(Path(report.file).name)} · preset {report.preset}</p>
<div class="score">{report.score}/100</div><p><b>{report.verdict}</b></p>
<table>{rows}</table><h2>Findings</h2><ul>{items}</ul>
<p><small>Generated locally. No upload, no API key.</small></p></body></html>"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ten-inspectors",
        description="The 10-inspector pre-publish QC gate for short-form and AI video.")
    parser.add_argument("--version", action="version", version=f"ten-inspectors {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="Run all ten inspectors on a video")
    check.add_argument("file")
    check.add_argument("--preset", choices=sorted(PRESETS), default="shorts")
    check.add_argument("--captions", help="Caption file (.srt/.vtt)")
    check.add_argument("--script", help="Script/beat sheet (.md/.txt with [mm:ss] beats)")
    check.add_argument("--format", choices=["text", "json", "markdown", "html"], default="text")
    check.add_argument("--out", help="Write the report to this file")
    check.add_argument("--fast", action="store_true", help="Skip freeze/scene analysis")
    check.add_argument("--strict", action="store_true", help="Warnings also fail (exit 1)")

    fix = sub.add_parser("fix-audio", help="Two-pass loudnorm to -14 LUFS (video untouched)")
    fix.add_argument("file")
    fix.add_argument("--out", required=True)
    fix.add_argument("--lufs", type=float, default=-14.0)

    proof = sub.add_parser("proof", help="Safe-zone proof overlay PNG")
    proof.add_argument("file")
    proof.add_argument("--out", default="proof.png")
    proof.add_argument("--at", type=float, default=1.0, help="Second to sample")

    sheet = sub.add_parser("contact-sheet", help="Contact sheet JPG to eyeball the whole video")
    sheet.add_argument("file")
    sheet.add_argument("--out", default="contact-sheet.jpg")

    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            report = inspect_video(args.file, args.preset, args.captions, args.script, args.fast)
            rendered = {"text": render_text, "markdown": render_markdown,
                        "html": render_html}.get(args.format)
            output = (json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
                      if args.format == "json" else rendered(report))
            if args.out:
                protected = {Path(args.file).resolve()}
                for extra in (args.captions, args.script):
                    if extra:
                        protected.add(Path(extra).resolve())
                if Path(args.out).resolve() in protected:
                    print("ten-inspectors: --out would overwrite an input file", file=sys.stderr)
                    return 2
                Path(args.out).write_text(output + "\n", encoding="utf-8")
                print(f"Report written to {args.out} — score {report.score}/100, {report.verdict}")
            else:
                print(output)
            failed = report.verdict == "FIX FIRST" or (args.strict and report.verdict != "SHIP")
            return 1 if failed else 0
        if args.command == "fix-audio":
            result = fix_audio(Path(args.file), Path(args.out), args.lufs)
            after = result["after_lufs"]
            print(f"Audio mastered: {result['before_lufs']:.1f} → "
                  f"{after:.1f} LUFS" if after is not None else "Audio mastered (re-measure failed)",
                  f"→ {result['out']}")
            return 0
        if args.command == "proof":
            print(f"Safe-zone proof: {safezone_proof(Path(args.file), Path(args.out), args.at)}")
            return 0
        if args.command == "contact-sheet":
            print(f"Contact sheet: {contact_sheet(Path(args.file), Path(args.out))}")
            return 0
    except (RuntimeError, OSError) as exc:
        print(f"ten-inspectors: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
