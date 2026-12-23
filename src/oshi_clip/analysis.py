"""Collect a small transcript and rank time windows for editorial review."""

import html
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .core import check, digest, key, language, probe, read, run, save, seconds, stamp


def youtube_url(value):
    u = urlsplit(value)
    if "://" not in value:
        return None
    host = (u.hostname or "").removeprefix("www.")
    check(
        u.scheme in {"http", "https"}
        and host in {"youtu.be", "youtube.com", "m.youtube.com", "music.youtube.com"},
        "Provide a local file or a YouTube video URL",
    )
    parts = u.path.strip("/").split("/")
    video = (
        parts[0]
        if host == "youtu.be"
        else parts[1]
        if len(parts) > 1 and parts[0] in {"shorts", "live", "embed"}
        else parse_qs(u.query).get("v", [""])[0]
    )
    check(re.fullmatch(r"[\w-]{11}", video, re.ASCII), "Missing YouTube video ID")
    return "https://www.youtube.com/watch?v=" + video


def yt(*args):
    return run(
        [
            "yt-dlp",
            "--ignore-config",
            "--no-playlist",
            "--no-progress",
            "--js-runtimes",
            "node",
            *args,
        ]
    )


def tracks(meta, requested):
    available = []
    for group in ("subtitles", "automatic_captions"):
        for code, formats in (meta.get(group) or {}).items():
            if any(f.get("ext") == "vtt" for f in formats):
                available.append(code)
    for lang in (
        [requested] if requested != "auto" else [meta.get("language"), "orig", "en"]
    ):
        if not lang:
            continue
        for code in available:
            if (
                code == lang
                or code.startswith(lang + "-")
                or (lang == "orig" and code.endswith("-orig"))
            ):
                return code
    return available[0] if available and requested == "auto" else None


def online(url, folder, args, warnings):
    meta_file = folder / "metadata.json"
    if not meta_file.exists() or args.refresh:
        meta = json.loads(yt("-J", "--skip-download", url))
        check(meta.get("duration") and not meta.get("is_live"), "Use a finished video")
        save(
            meta_file,
            {
                "duration": meta["duration"],
                "title": meta["title"],
                "track": tracks(meta, args.language),
                "chat": "live_chat" in (meta.get("subtitles") or {}),
            },
        )
    info = read(meta_file)
    paths = []
    for code, supplied, ext in [
        (info["track"], args.captions, "vtt"),
        ("live_chat" if info["chat"] and not args.no_chat else None, args.chat, "json"),
    ]:
        if supplied or not code:
            paths.append(supplied)
            continue
        check(re.fullmatch(r"[\w.-]+", code), "Invalid subtitle track")
        path = folder / f"source.{code}.{ext}"
        if not path.exists() or args.refresh:
            try:
                yt(
                    "--skip-download",
                    "--force-overwrites",
                    "--write-subs",
                    "--write-auto-subs",
                    "--sub-langs",
                    re.escape(code),
                    "--sub-format",
                    "vtt/best",
                    "-o",
                    folder / "source.%(ext)s",
                    url,
                )
            except ValueError as exc:
                warnings.append(f"Could not fetch {code}: {exc}")
                paths.append(None)
                continue
        paths.append(path if path.is_file() else None)
    return info, *paths


def parse_cues(path):
    if path.suffix.lower() == ".json":
        data = read(path)
        rows = data["segments"] if isinstance(data, dict) else data
        return [
            {
                "start": seconds(s["start"]),
                "end": seconds(s["end"]),
                "text": s["text"].strip(),
            }
            for s in rows
            if s["text"].strip()
        ]
    cues = []
    previous = ""
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8-sig")):
        lines = block.splitlines()
        for i, line in enumerate(lines):
            m = re.match(r"([\d:.,]+)\s*-->\s*([\d:.,]+)", line)
            if not m:
                continue
            start, end = map(seconds, m.groups())
            text = [
                html.unescape(re.sub(r"<[^>]*>", "", x)).strip() for x in lines[i + 1 :]
            ]
            # Rolling YouTube captions commonly repeat the prior line.
            if text and text[0] == previous and cues and start <= cues[-1]["end"] + 0.1:
                text.pop(0)
                if not text:
                    cues[-1]["end"] = max(cues[-1]["end"], end)
            if text and end > start and " ".join(text).strip():
                previous = text[-1]
                cues.append(
                    {"start": start, "end": end, "text": " ".join(text).strip()}
                )
            break
    return cues


def chat_counts(path):
    counts = Counter()
    if path:
        with path.open(encoding="utf-8-sig") as f:
            for line in f:
                try:
                    item = json.loads(line).get("replayChatItemAction", {})
                    t = int(item.get("videoOffsetTimeMsec", -1))
                    if t >= 0:
                        counts[t // 30000] += sum(
                            "liveChatTextMessageRenderer"
                            in a.get("addChatItemAction", {}).get("item", {})
                            for a in item.get("actions", [])
                        )
                except (ValueError, TypeError, AttributeError):
                    continue
    return counts


REACTION = re.compile(
    r"草|笑|[wｗ]{2,}|[!?！？]|\b(?:lol|haha\w*|omg|wkwk\w*)\b", re.IGNORECASE
)


def rank(cues, counts, duration, limit):
    buckets = {}
    for c in cues:
        buckets.setdefault(int(c["start"] // 30), []).append(c["text"])
    rows = []
    peak = max(1, max(counts.values(), default=0))
    for index in sorted(set(buckets) | set(counts)):
        start = index * 30
        if start >= duration:
            continue
        text = " ".join(buckets.get(index, []))
        reactions = len(REACTION.findall(text))
        score = counts[index] / peak
        score += min(reactions, 6) / 6 + min(len(text), 200) / 1000
        rows.append(
            {
                "start": start,
                "end": min(start + 30, duration),
                "chat": counts[index],
                "reactions": reactions,
                "excerpt": text[:260],
                "score": round(score, 3),
            }
        )
    return sorted(rows, key=lambda r: -r["score"])[:limit]


def context(args):
    start, end = seconds(args.start), seconds(args.end)
    check(start < end, "End must be after start")
    rows = read(args.analysis.parent / "transcript.json")
    return {"cues": [c for c in rows if c["start"] < end and c["end"] > start]}


def analyze(args):
    check(1 <= args.limit <= 100, "Use --limit between 1 and 100")
    url = youtube_url(args.source)
    source = url or str(Path(args.source).resolve(strict=True))
    identity = url or digest(source)
    subtitles, chat = args.captions, args.chat
    folder = args.work.resolve() / key(
        identity,
        language(args.language),
        args.no_chat,
        digest(subtitles) if subtitles else "",
        digest(chat) if chat else "",
    )
    folder.mkdir(parents=True, exist_ok=True)
    warnings = []
    if url:
        info, subtitles, chat = online(url, folder, args, warnings)
    else:
        info = probe(source)
        check(info["video"], "Input must contain video")
        info["title"] = Path(source).name
    if subtitles and subtitles.suffix.lower() == ".json":
        data = read(subtitles)
        if isinstance(data, dict) and data.get("sha256"):
            check(data["sha256"] == identity, "Transcript belongs to different media")
    cues = parse_cues(subtitles) if subtitles else []
    duration = info["duration"]
    if not cues:
        warnings.append(
            "No transcript. Supply --captions or transcribe local media first."
        )
    candidates = rank(cues, chat_counts(chat), duration, args.limit)
    save(folder / "transcript.json", cues)
    save(
        folder / "transcript.txt",
        "\n".join(f"[{stamp(c['start'])}] {c['text']}" for c in cues),
    )
    path = folder / "analysis.json"
    save(
        path,
        {
            "source": source,
            "identity": identity,
            "title": info["title"],
            "duration": duration,
            "track": info.get("track"),
            "candidates": candidates,
        },
    )
    return {
        "analysis": str(path),
        "title": info["title"],
        "duration": duration,
        "track": info.get("track"),
        "cues": len(cues),
        "candidates": candidates,
        "warnings": warnings,
    }
