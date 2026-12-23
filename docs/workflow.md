# From source to upload kit

This is the workflow used by the [agent skill](../skills/oshi-clip/SKILL.md). You can run the same steps yourself. Replace uppercase paths with the paths printed by the prior command. Keep the same working directory throughout.

## 1. Check the source

```sh
oshi-clip doctor
oshi-clip analyze "recording.mp4" --captions "recording.vtt" --limit 5
```

For a completed YouTube video, use its URL in place of the file.

```sh
oshi-clip analyze "https://www.youtube.com/watch?v=VIDEO_ID" --language ja
```

Use `--no-chat` to skip replay downloads. Use `--chat FILE` for a local YouTube replay JSON-lines file. The analyzer counts messages and reaction cues in 30-second windows. It returns start, end, chat count, excerpt and a relative score. A busy chat may be reacting to something that happened a few seconds earlier.

For a local recording without subtitles, install the speech extra and run the following.

```sh
oshi-clip transcribe "recording.mp4" --model base --language auto
oshi-clip analyze "recording.mp4" --captions "TRANSCRIPT.json"
```

The transcriber stores word timing, backend, model, source checksum, language and a timestamped text copy. Set `--device cuda` for strict GPU use or `--device cpu` for CPU inference. Automatic mode tries CUDA, then retries on CPU after a worker failure. Use language codes supported by the speech model.

## 2. Review the shortlist

```sh
oshi-clip context --analysis "ANALYSIS.json" --start 00:01:30 --end 00:02:30
```

Read the surrounding dialogue. Ask the agent for an opening hook, a one-line explanation, evidence and precise boundaries. Choose the moments you want. If the source has no captions or chat, provide a known range, local media or your transcript.

## 3. Cut an approved moment

```sh
oshi-clip extract --analysis "ANALYSIS.json" --start 95.2 --end 121 --target id --aspect 9x16 --layout gaming
```

Times are in source seconds or `HH:MM:SS.mmm`. YouTube extraction requests the selected section. The project directory is keyed by range, language, aspect and layout. Repeating an extraction preserves existing edits. If the selected segment has no cues, use `oshi-clip transcribe --project "PROJECT.json"`.

For another language, rerun extract with a different target. The same cut is reused. Use `--target source` for the original text. A source-language project with no dialogue can render without subtitles.

## 4. Translate and frame

Ask the agent to edit `project.json`, or edit the file yourself. The CLI leaves translations blank when a target language is selected. It refuses incomplete cues. For example, change a Japanese source cue into Indonesian as follows.

```json
{
  "start": 0.25,
  "end": 2.8,
  "speaker": "Ren",
  "source": "まだ着かないの？",
  "text": "Belum sampai juga?"
}
```

Cue times start at zero for the extracted video. The project's top-level start and end stay in source time. Check the first and last words when a cut falls inside a sentence. Use short lines and keep cues ordered. Give each speaker a color in `speakers`, for example `{"Ren":"#50D1FA"}`. Set `title` for a persistent header. Pick a matching installed font family in `font` or add licensed font files in a `fonts/` folder beside the project. See [layout editing](templates.md).

## 5. Render and review

```sh
oshi-clip render --project "PROJECT.json"
oshi-clip verify --project "PROJECT.json"
```

The default encoder tries NVENC and falls back to CPU. Choose `--encoder cpu` or `--encoder nvenc` to force one. Verify checks file hashes, duration, codec, dimensions, frame rate and sample rate. Inspect the 12-frame grid for missing characters, cropped faces and collisions. Play the clip to judge pacing and synchronization. Technical checks cannot assess translation quality.

Change the project and render again for subtitle revisions. Direct changes to generated subtitle files are replaced by a new render. Keep the project and its parent segment together. Use a separate `--work` location for independent edits. `--refresh` requests new source analysis or transcription data and preserves existing clip projects.

## 6. Prepare manual uploads

Render initializes `posts.json` next to the project and preserves existing copy during revisions. Ask your agent to fill all fields using your preferred account voice and source attribution. Example for the bundled animation follows.

```json
{
  "youtube_title": "Five minutes to Saturn",
  "youtube_description": "Pip and Sol discover a small problem with space travel.",
  "x": "Five minutes. On which planet?",
  "instagram": "One little rocket, one very long wait.",
  "tiktok": "When the pilot says five more minutes..."
}
```

```sh
oshi-clip export --project "PROJECT.json"
```

Export rechecks the render and writes nine files to `upload-kit/`. Use the text for the account you choose. Check platform limits, source permissions, credits and safe areas before posting. You can revise post text and export again without rerendering. Nothing is scheduled or published.
