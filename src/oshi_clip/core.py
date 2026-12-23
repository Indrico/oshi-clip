"""Shared filesystem and media operations."""

import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path


def check(ok, message):
    if not ok:
        raise ValueError(message)


def run(args, cwd=None):
    p = subprocess.run(
        [str(x) for x in args],
        cwd=cwd,
        check=False,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
    )
    if p.returncode:
        raise ValueError(f"{args[0]} failed: {(p.stderr or p.stdout)[-900:].strip()}")
    return p.stdout


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = (
        data
        if isinstance(data, str)
        else json.dumps(data, ensure_ascii=False, indent=2)
    )
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, encoding="utf-8", delete=False
    ) as f:
        f.write(text + "\n")
    Path(f.name).replace(path)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def key(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:20]


def language(value):
    check(
        re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", value),
        "Expected a language code such as en, id or pt-BR",
    )
    return value


def seconds(value):
    parts = str(value).replace(",", ".").split(":")
    check(1 <= len(parts) <= 3, "Use seconds or HH:MM:SS.mmm")
    total = 0
    for i, part in enumerate(parts):
        n = float(part)
        check(math.isfinite(n) and n >= 0 and (not i or n < 60), "Invalid timestamp")
        total = total * 60 + n
    return round(total, 3)


def stamp(t, ass=False):
    factor = 100 if ass else 1000
    whole, fraction = divmod(round(t * factor), factor)
    minutes, sec = divmod(whole, 60)
    hours, minute = divmod(minutes, 60)
    return (
        f"{hours}:{minute:02}:{sec:02}.{fraction:02}"
        if ass
        else f"{hours:02}:{minute:02}:{sec:02},{fraction:03}"
    )


def probe(path):
    data = json.loads(
        run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                Path(path).resolve(),
            ]
        )
    )
    streams = data["streams"]
    v = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video"
            and not s.get("disposition", {}).get("attached_pic")
        ),
        {},
    )
    a = next((s for s in streams if s["codec_type"] == "audio"), {})
    duration = float(data["format"].get("duration", v.get("duration", 0)))
    check(math.isfinite(duration) and duration > 0, "Cannot determine media duration")
    return {
        "duration": duration,
        "width": v.get("width"),
        "height": v.get("height"),
        "video": v.get("codec_name"),
        "audio": a.get("codec_name"),
        "fps": v.get("avg_frame_rate"),
        "sample_rate": int(a.get("sample_rate", 0)),
    }


def nvenc():
    try:
        run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=s=256x256",
                "-frames:v",
                "1",
                "-c:v",
                "h264_nvenc",
                "-f",
                "null",
                "-",
            ]
        )
        return True
    except (ValueError, OSError):
        return False


def relative(path, folder):
    return Path(os.path.relpath(path, folder)).as_posix()
