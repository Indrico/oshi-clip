"""Build plain SRT and styled ASS with clip-relative timings."""

import re

from .core import check, stamp


def color(value):
    check(re.fullmatch(r"#[a-fA-F0-9]{6}", value), "Expected #RRGGBB color")
    return "&H00" + value[5:7] + value[3:5] + value[1:3]


def escape(text):
    # Prevent literal captions or speaker names from becoming ASS override tags.
    return (
        text.replace("\\", "＼")
        .replace("{", "｛")
        .replace("}", "｝")
        .replace("\n", r"\N")
    )


def build(project, width, height, duration):
    font = project["font"]
    check(font.strip() and not re.search(r"[,\r\n]", font), "Invalid font family")
    accent = color(project["accent"])
    vertical = width < height
    size, bottom = (58, 310) if vertical else (50, 66)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00181210,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,{bottom},1
Style: Title,{font},{size + 5},{accent},&H00FFFFFF,&H00181210,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,8,50,50,{102 if vertical else 25},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""
    lines, srt = [header], []
    if project.get("title"):
        lines.append(
            f"Dialogue: 1,0:00:00.00,{stamp(duration, True)},Title,,0,0,0,,{escape(project['title'])}"
        )
    last = 0
    for i, cue in enumerate(project["cues"], 1):
        start, end = cue["start"], cue["end"]
        check(
            last <= start < end <= duration + 0.001 and end - start >= 0.01,
            f"Check timing and overlap of cue {i}",
        )
        last = end
        text = cue["text"].strip().replace("\r", "")
        check(
            text and "\n\n" not in text,
            f"Missing translation or invalid break in cue {i}",
        )
        name = cue.get("speaker", "").strip()
        check(not re.search(r"[\r\n]", name), "Invalid speaker")
        styled = plain = ""
        if name:
            tint = color(project.get("speakers", {}).get(name, project["accent"]))[4:]
            plain = f"[{name}] "
            styled = r"{\c&H" + tint + "&}" + escape(plain) + r"{\r}"
        srt.append(f"{i}\n{stamp(start)} --> {stamp(end)}\n{plain}{text}\n")
        lines.append(
            f"Dialogue: 0,{stamp(start, True)},{stamp(end, True)},Sub,,0,0,0,,{styled}{escape(text)}"
        )
    return "\n".join(lines), "\n".join(srt)
