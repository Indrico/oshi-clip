# Oshi Clip

**Turn a favorite moment into a subtitled clip with your AI agent.**

Give your agent a YouTube link or a local file. Review its shortlist, pick the moments you like and get editable subtitles, a rendered clip and optional post copy for your own accounts.

![Three frames from the included spaceflight demo with English, Indonesian and Japanese subtitles](docs/demo.png)

*One scene, three languages. Rendered locally from the included six-second example.*

[Try the demo](#try-the-demo) · [Production workflow](docs/workflow.md) · [Agent skill](skills/oshi-clip/SKILL.md) · [Customize layouts](docs/templates.md) · [Contribute](CONTRIBUTING.md)

## Ask your agent

Open this checkout in a terminal-capable coding agent and point it to [AGENTS.md](AGENTS.md). For agents with a skill directory, copy [skills/oshi-clip](skills/oshi-clip) there after installing the CLI. Keep the CLI on the agent's PATH.

> Use Oshi Clip on my recording. Find three short moments that make sense without context. Show the exact times, a hook and what happens. Wait for my pick.

> Make the second one vertical. Translate it into casual Indonesian, label both speakers and prepare English post copy for my accounts.

Your agent handles editorial decisions, translation and post writing. The local CLI handles transcript processing, chat counts, cutting, rendering and technical checks. Oshi Clip needs no separate LLM key. Your agent's own costs and data settings still apply.

## Install

Requirements are **Python 3.10+**, **FFmpeg** with libass and libx264, and **ffprobe**. For YouTube, add yt-dlp and Node.js. NVIDIA hardware is optional.

| System | Example prerequisites |
| --- | --- |
| Windows | `winget install Gyan.FFmpeg` and optionally `winget install OpenJS.NodeJS.LTS` |
| macOS | `brew install ffmpeg node` |
| Ubuntu | `sudo apt install python3-venv ffmpeg` and a current Node.js LTS for YouTube |

```sh
git clone https://github.com/Indrico/oshi-clip.git
cd oshi-clip
python -m venv .venv
```

Activate with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS/Linux. Use `python3` if needed to create the environment.

```sh
python -m pip install -e .
oshi-clip doctor
python examples/demo.py
```

Optional features can be installed independently or together.

```sh
python -m pip install -e ".[youtube,speech]"
```

Speech recognition uses faster-whisper. The first run downloads model weights unless they are cached. Use `--device cpu` if CUDA libraries are unavailable. A working hardware encoder and a working Whisper GPU runtime are separate capabilities.

## Try the demo

```sh
python examples/demo.py --target id --layout gaming
python examples/demo.py --target ja --layout talking
python examples/demo.py --target en --aspect 16x9 --encoder cpu
```

The example makes an original silent animation and uses prepared translations. It works offline after installation. Each command prints the path to an `upload-kit` in `.oshi/demo`. Repeating a demo replaces its example edits.

## What you get

| Output | Purpose |
| --- | --- |
| `project.json` | Change timing, translations, speaker labels, font, colors or framing |
| `clip.mp4` | Burned-in subtitles, 9:16 or 16:9, H.264 at 30 fps and AAC at 48 kHz |
| `subtitles.srt` and `subtitles.ass` | Plain and styled copies for other editors |
| `preview.jpg` | Twelve frames for visual review |
| `upload-kit/` | Verified files plus YouTube title and description, X post, Instagram caption and TikTok caption |

**You control publication.** The CLI has no account bindings, browser automation, scheduler or upload action. Review the copy and upload through your own account. Avoid uploading a second visible caption layer over burned-in subtitles.

## Practical limits

- YouTube availability, subtitles and chat replay vary. Use authorized local media or supply a transcript when a track is missing.
- Rankings are suggestions based on 30-second windows. Review the surrounding context before cutting. The agent translates into the requested language. Verify font coverage, wording and timing.
- Current presets use static framing. A moving subject can leave the crop. Inspect the preview and adjust the panels.
- Local validation covered Windows, CPU, NVIDIA, Japanese speech, YouTube captions and section extraction. Test other systems with `doctor` and the demo.

## License and privacy

[MIT](LICENSE) for the project code. Fork, modify and redistribute it with the license notice. Media, fonts, models and third-party tools retain their own terms. Use footage you have permission to process and share.

The default `.oshi/` workspace is ignored by Git. It can contain source paths, transcripts and chat data. Review what your agent can read. Share only the intended exports.
