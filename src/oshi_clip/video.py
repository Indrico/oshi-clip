"""Compose the selected section, check the output and prepare a manual upload kit."""

import shutil
import tempfile
from fractions import Fraction
from pathlib import Path

from .captions import build
from .core import check, digest, key, nvenc, probe, read, run, save
from .project import load_project

ASPECTS = {"9x16": (1080, 1920), "16x9": (1920, 1080)}
LAYOUTS = ("fullscreen", "talking", "gaming")
POSTS = ("youtube_title", "youtube_description", "x", "instagram", "tiktok")


def panels(project):
    name = project["layout"]
    check(name in LAYOUTS, "Unknown layout")
    template = read(Path(__file__).parent / "templates" / (name + ".json"))
    return project.get("panels", template[project["aspect"]])


def graph(project):
    w, h = ASPECTS[project["aspect"]]
    items = panels(project)
    check(1 <= len(items) <= 4, "Use 1 to 4 panels")
    scale = "scale={}:{}:force_original_aspect_ratio={}:force_divisible_by=2"
    filters = [
        f"[0:V:0]setpts=PTS-STARTPTS,fps=30,split={len(items) + 1}[base]"
        + "".join(f"[s{i}]" for i in range(len(items))),
        "[base]"
        + scale.format(w // 6, h // 6, "increase")
        + f",crop={w // 6}:{h // 6},gblur=sigma=14,eq=brightness=-0.32,"
        f"scale={w}:{h},setsar=1[bg0]",
    ]
    for i, item in enumerate(items):
        x, y, width, height = item["box"]
        check(
            all(type(v) is int and v >= 0 and v % 2 == 0 for v in item["box"])
            and 0 < width <= w - x
            and 0 < height <= h - y,
            "Invalid panel box",
        )
        u, v, rw, rh = item.get("region", [0, 0, 1, 1])
        check(
            all(type(n) in (int, float) for n in (u, v, rw, rh))
            and 0 <= u < u + rw <= 1
            and 0 <= v < v + rh <= 1,
            "Invalid source region",
        )
        check(item["fit"] in ("contain", "cover"), "Invalid fit")
        cover = item["fit"] == "cover"
        resize = scale.format(width, height, "increase" if cover else "decrease")
        apply = (
            f"crop={width}:{height}"
            if cover
            else f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x10121C"
        )
        filters.append(
            f"[s{i}]crop=iw*{rw}:ih*{rh}:iw*{u}:ih*{v},{resize},{apply},setsar=1[p{i}]"
        )
        border = ""
        if width < w and height < h:
            border = f",drawbox=x={x}:y={y}:w={width}:h={height}:color=0x{project['accent'][1:]}:t=5"
        filters.append(f"[bg{i}][p{i}]overlay={x}:{y}:shortest=1{border}[bg{i + 1}]")
    filters.append(
        f"[bg{len(items)}]ass=subtitles.ass:fontsdir=fonts,format=yuv420p[out]"
    )
    return ";".join(filters)


def encode(media, duration, audio, filters, encoder, tmp):
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", media]
    if not audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    codec = (
        ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", 21, "-b:v", 0]
        if encoder == "nvenc"
        else ["-c:v", "libx264", "-crf", 20, "-preset", "fast"]
    )
    run(
        cmd
        + [
            "-filter_complex",
            filters,
            "-map",
            "[out]",
            "-map",
            "0:a:0" if audio else "1:a:0",
            "-t",
            duration,
            *codec,
            "-r",
            30,
            "-af",
            "apad",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            48000,
            "-movflags",
            "+faststart",
            "clip.mp4",
        ],
        cwd=tmp,
    )


def inspect(path, project):
    info = probe(path)
    expected = project["end"] - project["start"]
    check(
        (info["width"], info["height"]) == ASPECTS[project["aspect"]],
        "Unexpected dimensions",
    )
    check(
        info["video"] == "h264"
        and info["audio"] == "aac"
        and info["sample_rate"] == 48000,
        "Expected H.264 and AAC 48 kHz",
    )
    check(Fraction(info["fps"]) == 30, "Expected 30 fps")
    check(abs(info["duration"] - expected) < 0.35, "Unexpected duration")
    return info


def render(args):
    path = args.project.resolve()
    project, media = load_project(path)
    info = probe(media)
    duration = round(project["end"] - project["start"], 3)
    check(
        abs(info["duration"] - duration) < 0.35, "Input duration differs from project"
    )
    ass, srt = build(project, *ASPECTS[project["aspect"]], duration)
    filters = graph(project)
    folder = path.parent
    encoder = args.encoder
    if encoder == "auto":
        encoder = "nvenc" if nvenc() else "cpu"
    warnings = []
    if not project["cues"]:
        check(
            project["target"] == "source",
            "Missing cues. Transcribe the project before translating.",
        )
        warnings.append("No subtitles in this project")
    with tempfile.TemporaryDirectory(dir=folder) as name:
        tmp = Path(name)
        (tmp / "fonts").mkdir()
        for font in (folder / "fonts").glob("*"):
            if font.suffix.lower() in (".ttf", ".ttc", ".otf"):
                shutil.copy2(font, tmp / "fonts")
        save(tmp / "subtitles.ass", ass)
        save(tmp / "subtitles.srt", srt)
        try:
            encode(media, duration, info["audio"], filters, encoder, tmp)
        except ValueError:
            if encoder != "nvenc" or args.encoder != "auto":
                raise
            warnings.append("NVENC failed. Rendered on CPU.")
            encoder = "cpu"
            encode(media, duration, info["audio"], filters, encoder, tmp)
        inspect(tmp / "clip.mp4", project)
        for filename in ("subtitles.ass", "subtitles.srt", "clip.mp4"):
            (tmp / filename).replace(folder / filename)
    save(
        folder / "render.json",
        {
            "project": key(project),
            "encoder": encoder,
            "files": {
                n: digest(folder / n)
                for n in ("clip.mp4", "subtitles.ass", "subtitles.srt")
            },
        },
    )
    if not (folder / "posts.json").exists():
        save(folder / "posts.json", dict.fromkeys(POSTS, ""))
    return {
        "video": str(folder / "clip.mp4"),
        "encoder": encoder,
        "warnings": warnings,
        "posts": str(folder / "posts.json"),
    }


def verify(args):
    path = args.project.resolve()
    folder = path.parent
    project = read(path)
    receipt = read(folder / "render.json")
    check(receipt["project"] == key(project), "Project changed. Render again.")
    for n in ("clip.mp4", "subtitles.ass", "subtitles.srt"):
        check(receipt["files"][n] == digest(folder / n), f"{n} changed. Render again.")
    video = folder / "clip.mp4"
    info = inspect(video, project)
    preview = folder / "preview.jpg"
    width = 270 if info["width"] < info["height"] else 480
    run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            video,
            "-vf",
            (
                f"tpad=stop_mode=clone:stop_duration=1,fps=12/{info['duration']},"
                f"scale={width}:-2,tile=4x3"
            ),
            "-frames:v",
            1,
            "-q:v",
            2,
            preview,
        ]
    )
    check(preview.stat().st_size > 0, "No preview generated")
    return dict(**info, path=str(video), preview=str(preview), frames=12)


def export(args):
    folder = args.project.resolve().parent
    posts = read(folder / "posts.json")
    for field in POSTS:
        check(
            isinstance(posts.get(field), str) and posts[field].strip(),
            f"Fill in {field} in posts.json before export",
        )
    verify(args)
    output = folder / "upload-kit"
    output.mkdir(exist_ok=True)
    for n in ("clip.mp4", "subtitles.ass", "subtitles.srt", "preview.jpg"):
        shutil.copy2(folder / n, output / n)
    for field in POSTS:
        save(output / (field + ".txt"), posts[field].strip())
    return {
        "directory": str(output),
        "platforms": ["YouTube", "X", "Instagram", "TikTok"],
        "published": False,
    }
