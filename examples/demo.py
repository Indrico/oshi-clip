"""Generate a silent animated test scene and walk through the public CLI."""

import argparse
import json
import math
import random
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

LINES = [
    ("Are we there yet?", "Sudah sampai belum?", "もう着いた？"),
    ("You said five minutes!", "Katanya lima menit!", "５分って言ったよね！"),
    ("Five minutes on Saturn.", "Lima menit di Saturnus.", "土星での５分だよ。"),
]


def sky():
    frame = Image.new("RGB", (960, 540))
    d = ImageDraw.Draw(frame)
    rng = random.Random(3)
    for y in range(540):
        t = y / 540
        d.line(
            (0, y, 960, y),
            fill=(int(13 + 98 * t * t), int(18 + 33 * t), int(50 + 107 * t)),
        )
    for _ in range(310):
        x, y = rng.randrange(960), rng.randrange(540)
        r = rng.choice([1, 1, 1, 2])
        d.ellipse(
            (x - r, y - r, x + r, y + r),
            fill=rng.choice(["#C6CEFF", "#FFF5CD", "#939CE2"]),
        )
    for x, y in [(250, 220), (530, 78), (650, 372), (337, 420), (846, 164)]:
        d.polygon(
            [
                (x, y - 11),
                (x + 2, y - 2),
                (x + 9, y),
                (x + 2, y + 2),
                (x, y + 11),
                (x - 2, y + 2),
                (x - 9, y),
                (x - 2, y - 2),
            ],
            "#FDF6C2",
        )
    planet = Image.new("RGBA", (500, 340))
    p = ImageDraw.Draw(planet)
    p.ellipse((28, 128, 472, 212), outline="#F9BC97", width=15)
    p.ellipse((114, 34, 386, 306), "#E57F79")
    p.ellipse((115, 34, 375, 277), "#FFAF82")
    p.pieslice((114, 34, 386, 306), 205, 335, "#FDD0A0")
    p.chord((114, 34, 386, 306), 205, 335, "#FFE2B3")
    p.arc((28, 128, 472, 212), 0, 180, fill="#FFEBBF", width=15)
    planet = planet.rotate(18, resample=Image.Resampling.BICUBIC)
    frame.paste(planet, (344, 28), planet)
    for layer, col in enumerate(["#493F86", "#302960", "#1E1A47"]):
        points = [
            (x, 438 + 38 * layer + rng.randint(-58, 58)) for x in range(-20, 1040, 72)
        ]
        d.polygon(points + [(990, 540), (0, 540)], fill=col)
    return frame


def movie(out, layout):
    base = sky()
    if layout == "gaming":
        d = ImageDraw.Draw(base)
        d.ellipse((741, 292, 938, 489), "#F6FBFF", outline="#69E0CF", width=7)
        d.ellipse((753, 320, 914, 462), "#19264A")
        for px in (804, 859):
            d.rounded_rectangle((px - 6, 371, px + 6, 398), 5, "#6AF2DE")
        d.arc((818, 396, 845, 416), 0, 180, "#6AF2DE", 4)
    args = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pixel_format",
        "rgb24",
        "-video_size",
        "960x540",
        "-framerate",
        "15",
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-preset",
        "veryfast",
        str(out),
    ]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as proc:
        for n in range(90):
            frame = base.copy()
            x, y = 280 + 2 * n, 318 - n + int(12 * math.sin(n / 6))
            if layout == "talking":
                x, y = 382 + n, y + 34
            ship = Image.new("RGBA", (244, 164))
            d = ImageDraw.Draw(ship)
            d.polygon([(80, 61), (10 + n % 6 * 4, 82), (80, 103)], "#FF9156")
            d.polygon([(90, 69), (35 + n % 5 * 4, 82), (90, 95)], "#FFF095")
            for v in (1, -1):
                d.polygon(
                    [(65, 82 + v * 25), (49, 82 + v * 58), (130, 82 + v * 24)],
                    "#37CFC1",
                )
            d.rounded_rectangle((61, 53, 97, 111), 8, "#738CBC")
            d.ellipse((74, 42, 218, 122), "#FFFAF0")
            d.chord((74, 42, 218, 122), -56, 56, "#FF7368")
            d.ellipse((106, 56, 158, 108), "#182644", outline="#5FEAD3", width=5)
            for px in (125, 139):
                d.ellipse((px - 2, 76, px + 2, 84), "#FFFAF0")
            d.arc((126, 81, 138, 91), 0, 180, "#FFFAF0", 2)
            ship = ship.rotate(22, resample=Image.Resampling.BICUBIC)
            frame.paste(ship, (x - 122, y - 82), ship)
            proc.stdin.write(frame.tobytes())
    if proc.returncode:
        raise SystemExit("FFmpeg could not create the demo")


def cli(*args):
    output = subprocess.check_output(
        [sys.executable, "-m", "oshi_clip", *map(str, args)]
    )
    return json.loads(output)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target", choices=["en", "id", "ja"], default="id")
    p.add_argument("--encoder", choices=["auto", "nvenc", "cpu"], default="auto")
    p.add_argument("--aspect", choices=["9x16", "16x9"], default="9x16")
    p.add_argument(
        "--layout", choices=["fullscreen", "gaming", "talking"], default="fullscreen"
    )
    args = p.parse_args()
    root = Path(".oshi/demo")
    root.mkdir(parents=True, exist_ok=True)
    src, vtt = root / f"orbit-{args.layout}.mp4", root / "orbit.vtt"
    movie(src, args.layout)
    vtt.write_text(
        "WEBVTT\n\n"
        + "\n\n".join(
            f"00:00:0{i * 2}.000 --> 00:00:0{i * 2 + 2}.000\n{line[0]}"
            for i, line in enumerate(LINES)
        ),
        encoding="utf-8",
    )
    report = cli("analyze", src, "--captions", vtt, "--work", root)
    clip = cli(
        "extract",
        "--analysis",
        report["analysis"],
        "--start",
        0,
        "--end",
        6,
        "--target",
        args.target,
        "--aspect",
        args.aspect,
        "--layout",
        args.layout,
    )
    path = Path(clip["project"])
    project = json.loads(path.read_text(encoding="utf-8"))
    project.update(
        title="NEXT STOP  /  SATURN", speakers={"Pip": "#FFC178", "Sol": "#73F6E1"}
    )
    for i, cue in enumerate(project["cues"]):
        cue.update(
            speaker="Pip" if i < 2 else "Sol",
            text=LINES[i][["en", "id", "ja"].index(args.target)],
        )
    path.write_text(json.dumps(project, indent=2, ensure_ascii=False), encoding="utf-8")
    result = cli("render", "--project", path, "--encoder", args.encoder)
    posts = {
        "youtube_title": "Five minutes to Saturn",
        "youtube_description": "Pip learns about time on Saturn.",
        "x": "Five minutes. On which planet?",
        "instagram": "One tiny rocket, one very long wait.",
        "tiktok": "When the pilot says five more minutes...",
    }
    (path.parent / "posts.json").write_text(
        json.dumps(posts, indent=2), encoding="utf-8"
    )
    kit = cli("export", "--project", path)
    print(
        json.dumps(dict(project=str(path), encoder=result["encoder"], **kit), indent=2)
    )


if __name__ == "__main__":
    main()
