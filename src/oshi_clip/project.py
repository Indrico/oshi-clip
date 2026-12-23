"""Make a reusable section and an editable, clip-relative project."""

import tempfile
from pathlib import Path

from .analysis import youtube_url, yt
from .core import check, digest, language, probe, read, relative, run, save, seconds


def make_cues(rows, start, end, target):
    output = []
    for row in rows:
        left = round(max(start, row["start"]) - start, 3)
        right = round(min(end, row["end"]) - start, 3)
        if right - left < 0.02:
            continue
        if output and left < output[-1]["end"]:
            output[-1]["end"] = left
            if left - output[-1]["start"] < 0.02:
                output.pop()
        output.append(
            {
                "start": left,
                "end": right,
                "speaker": "",
                "source": row["text"],
                "text": row["text"] if target == "source" else "",
            }
        )
    return output


def get_section(source, start, end, folder):
    url = youtube_url(source)
    duration = end - start
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        if url:
            yt(
                "--download-sections",
                f"*{start:.3f}-{end:.3f}",
                "--force-keyframes-at-cuts",
                "--merge-output-format",
                "mp4",
                "-f",
                "bv[height<=1080]+ba/b[height<=1080]/b",
                "-o",
                Path(tmp) / "download.%(ext)s",
                url,
            )
            files = list(Path(tmp).glob("download.*"))
            check(len(files) == 1, "Could not locate downloaded section")
            source = files[0]
            start = 0
        out = Path(tmp) / "segment.mp4"
        run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                start,
                "-i",
                source,
                "-t",
                duration,
                "-map",
                "0:V:0",
                "-map",
                "0:a:0?",
                "-vf",
                "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                16,
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-ar",
                48000,
                "-b:a",
                "192k",
                out,
            ]
        )
        media = probe(out)
        check(
            media["video"] and abs(media["duration"] - duration) < 0.35,
            "Section duration mismatch. Check source timestamps.",
        )
        out.replace(folder / "segment.mp4")


def extract(args):
    path = args.analysis.resolve()
    analysis = read(path)
    start, end = seconds(args.start), seconds(args.end)
    check(
        end - start >= 0.5 and end <= analysis["duration"] + 0.001,
        "Choose at least half a second within the video",
    )
    target = language(args.target)
    folder = path.parent / f"{round(start * 1000)}-{round(end * 1000)}"
    output = folder / f"{target}-{args.aspect}-{args.layout}"
    output.mkdir(parents=True, exist_ok=True)
    segment = folder / "segment.mp4"
    project = output / "project.json"
    source = analysis["source"]
    if not segment.exists():
        if not youtube_url(source):
            check(
                digest(source) == analysis["identity"],
                "Source changed. Analyze it again.",
            )
        get_section(source, start, end, folder)
    if not project.exists():
        rows = read(path.parent / "transcript.json")
        save(
            project,
            {
                "version": 1,
                "media": relative(segment, output),
                "start": start,
                "end": end,
                "target": target,
                "layout": args.layout,
                "aspect": args.aspect,
                "title": "",
                "font": "Arial",
                "accent": "#62E7D2",
                "speakers": {},
                "cues": make_cues(rows, start, end, target),
            },
        )
    data = read(project)
    return {
        "project": str(project),
        "media": str(segment),
        "duration": round(end - start, 3),
        "cues": len(data["cues"]),
        "untranslated": sum(not c["text"] for c in data["cues"]),
    }


def load_project(path):
    path = path.resolve()
    project = read(path)
    check(project["version"] == 1, "Unknown project version")
    media = (path.parent / project["media"]).resolve(strict=True)
    return project, media
