"""Whisper runs in a subprocess so CUDA runtime failures can fall back safely."""

import os
import site
import sys
from datetime import datetime, timezone
from pathlib import Path

from .core import check, digest, key, language, probe, read, run, save, stamp
from .project import load_project, make_cues


def worker(source, model, device, lang, destination):
    handles = []
    if os.name == "nt" and device == "cuda":
        for root in site.getsitepackages():
            for path in (Path(root) / "nvidia").glob("*/bin"):
                handles.append(os.add_dll_directory(str(path)))
                os.environ["PATH"] = str(path) + os.pathsep + os.environ["PATH"]
    from faster_whisper import WhisperModel

    engine = WhisperModel(
        model, device=device, compute_type="float16" if device == "cuda" else "int8"
    )
    duration = probe(source)["duration"]
    segments, info = engine.transcribe(
        source,
        language=None if lang == "auto" else lang,
        word_timestamps=True,
        vad_filter=True,
    )
    rows = []
    last = 0
    for seg in segments:
        start, end = max(last, seg.start), min(duration, seg.end)
        if end <= start or not seg.text.strip():
            continue
        words = []
        cursor = start
        for word in seg.words or []:
            left, right = max(cursor, word.start), min(end, word.end)
            if right > left:
                words.append({"start": left, "end": right, "word": word.word})
                cursor = right
        rows.append(
            {"start": start, "end": end, "text": seg.text.strip(), "words": words}
        )
        last = end
    save(
        destination,
        {
            "language": info.language,
            "duration": duration,
            "segments": rows,
            "backend": device,
            "model": model,
            "sha256": digest(source),
            "completed": datetime.now(timezone.utc).isoformat(),
        },
    )


def transcribe(args):
    project = None
    if args.project:
        project, media = load_project(args.project)
        check(
            not project["cues"],
            "Project already has cues. Use a media path to transcribe separately.",
        )
    else:
        check(args.media, "Supply a local media path or --project")
        media = args.media.resolve(strict=True)
    check(probe(media)["audio"], "No audio stream to transcribe")
    lang = language(args.language)
    identity = digest(media)
    folder = (
        args.work.resolve() / "speech" / key(identity, args.model, lang, args.device)
    )
    path = folder / "transcript.json"
    errors = []
    if not path.is_file() or args.refresh:
        devices = ["cuda", "cpu"] if args.device == "auto" else [args.device]
        for device in devices:
            try:
                run(
                    [
                        sys.executable,
                        "-m",
                        "oshi_clip.speech",
                        media,
                        args.model,
                        device,
                        lang,
                        path,
                    ]
                )
                break
            except ValueError as e:
                errors.append(f"{device}: {e}")
                save(folder / f"{device}-error.log", str(e))
        else:
            raise ValueError(
                "Install oshi-clip[speech] and check the model. " + "\n".join(errors)
            )
    result = read(path)
    check(result["sha256"] == identity, "Cached speech source mismatch")
    rows = result["segments"]
    save(
        folder / "transcript.txt",
        "\n".join(f"[{stamp(s['start'])}] {s['text']}" for s in rows),
    )
    if not rows:
        errors.append("No speech detected. Review audio before continuing.")
    if project and rows:
        project["cues"] = make_cues(
            rows, 0, project["end"] - project["start"], project["target"]
        )
        save(args.project, project)
    return {
        "transcript": str(path),
        "segments": len(rows),
        "backend": result["backend"],
        "language": result["language"],
        "warnings": errors,
    }


if __name__ == "__main__":
    worker(*sys.argv[1:])
