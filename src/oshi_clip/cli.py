"""One JSON response per operation. Diagnostics are sent to stderr."""

import argparse
import json
import shutil
import sys
from importlib.util import find_spec
from pathlib import Path

from .analysis import analyze, context
from .core import nvenc, run
from .project import extract
from .speech import transcribe
from .video import ASPECTS, LAYOUTS, export, render, verify


def doctor(args):
    bins = {n: bool(shutil.which(n)) for n in ("ffmpeg", "ffprobe", "yt-dlp", "node")}
    filters = run(["ffmpeg", "-hide_banner", "-filters"]) if bins["ffmpeg"] else ""
    encoders = run(["ffmpeg", "-hide_banner", "-encoders"]) if bins["ffmpeg"] else ""
    bins.update(
        libass=" ass " in filters,
        libx264=" libx264 " in encoders,
        nvenc=nvenc(),
        speech=find_spec("faster_whisper") is not None,
    )
    return {
        "ready": all(bins[n] for n in ("ffmpeg", "ffprobe", "libass", "libx264")),
        "features": bins,
    }


def parser():
    cli = argparse.ArgumentParser(prog="oshi-clip", description=__doc__)
    commands = cli.add_subparsers(required=True)
    for func, description in [
        (doctor, "Report local capabilities"),
        (analyze, "Rank candidate windows from a video, captions and live chat"),
        (context, "Read only the overlapping cues from a cached time range"),
        (extract, "Cut an approved range and initialize a project"),
        (transcribe, "Run local faster-whisper on a file or empty project"),
        (render, "Burn captions and render H.264/AAC"),
        (verify, "Validate the render and create a 12-frame grid"),
        (export, "Prepare a manual upload kit without signing in or posting"),
    ]:
        p = commands.add_parser(
            func.__name__, help=description, description=description
        )
        p.set_defaults(func=func)
        if func in (analyze, transcribe):
            p.add_argument(
                "--work", type=Path, default=Path(".oshi"), help="Cache location"
            )
            p.add_argument("--language", default="auto", help="Source language code")
            p.add_argument(
                "--refresh", action="store_true", help="Rebuild cached source data"
            )
        if func == analyze:
            p.add_argument("source", help="Local path or YouTube URL")
            p.add_argument(
                "--captions", type=Path, help="Source VTT, SRT or transcript JSON"
            )
            g = p.add_mutually_exclusive_group()
            g.add_argument("--chat", type=Path, help="YouTube live_chat.json replay")
            g.add_argument("--no-chat", action="store_true")
            p.add_argument("--limit", type=int, default=5)
        if func in (context, extract):
            p.add_argument("--analysis", type=Path, required=True)
            p.add_argument("--start", required=True, help="Seconds or HH:MM:SS.mmm")
            p.add_argument("--end", required=True)
        if func == extract:
            p.add_argument(
                "--target", default="source", help="Subtitle language or source"
            )
            p.add_argument("--aspect", choices=ASPECTS, default="9x16")
            p.add_argument("--layout", choices=LAYOUTS, default="fullscreen")
        if func == transcribe:
            source = p.add_mutually_exclusive_group(required=True)
            source.add_argument("media", type=Path, nargs="?")
            source.add_argument("--project", type=Path)
            p.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
            p.add_argument("--model", default="base")
        if func in (render, verify, export):
            p.add_argument("--project", type=Path, required=True)
        if func == render:
            p.add_argument(
                "--encoder", choices=["auto", "nvenc", "cpu"], default="auto"
            )
    return cli


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    args = parser().parse_args()
    try:
        result = args.func(args)
    except (ValueError, OSError, KeyError, TypeError, IndexError, ArithmeticError) as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps(result, ensure_ascii=False))
    if result.get("ready") is False:
        raise SystemExit(1)
