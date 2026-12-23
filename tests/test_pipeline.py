import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from oshi_clip.analysis import (
    analyze,
    chat_counts,
    parse_cues,
    rank,
    tracks,
    youtube_url,
)
from oshi_clip.captions import build
from oshi_clip.cli import parser
from oshi_clip.core import digest, read, run, save, seconds, stamp
from oshi_clip.project import extract, make_cues
from oshi_clip.speech import transcribe
from oshi_clip.video import POSTS, export, graph, render, verify


def args(*values):
    return parser().parse_args(list(map(str, values)))


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="oshi test ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.subs = self.root / "日本語.srt"
        save(
            self.subs,
            "1\n00:00:00,000 --> 00:00:01,000\nこんにちは！\n\n"
            "2\n00:00:01,000 --> 00:00:02,000\n世界",
        )


class AnalysisTests(Workspace):
    def test_time_precision_and_invalid(self):
        self.assertEqual(stamp(seconds("01:02:03.456")), "01:02:03,456")
        self.assertEqual(stamp(59.999, True), "0:01:00.00")
        for value in ["nan", "-1", "0:60", "1:2:3:4"]:
            with self.assertRaises(ValueError):
                seconds(value)

    def test_youtube_normalization(self):
        self.assertEqual(
            youtube_url("https://youtu.be/Abc1234-567?list=ignore"),
            "https://www.youtube.com/watch?v=Abc1234-567",
        )
        self.assertIsNone(youtube_url("C:\\my video.mp4"))
        with self.assertRaises(ValueError):
            youtube_url("https://example.org/watch?v=Abc1234-567")

    def test_rolling_vtt_markup(self):
        path = self.root / "rolling.vtt"
        save(
            path,
            "WEBVTT\n\n00:01.000 --> 00:02.000\n<c>One</c>\n\n"
            "00:02.000 --> 00:03.000\nOne\nTwo &amp; three",
        )
        self.assertEqual([c["text"] for c in parse_cues(path)], ["One", "Two & three"])

    def test_chat_spike(self):
        path = self.root / "chat.json"
        event = {
            "replayChatItemAction": {
                "videoOffsetTimeMsec": "36123",
                "actions": [
                    {"addChatItemAction": {"item": {"liveChatTextMessageRenderer": {}}}}
                ],
            }
        }
        save(path, "bad line\n" + (json.dumps(event) + "\n") * 3)
        ranked = rank(parse_cues(self.subs), chat_counts(path), 48, 2)
        self.assertEqual(
            (ranked[0]["start"], ranked[0]["end"], ranked[0]["chat"]), (30, 48, 3)
        )

    def test_empty_inputs_do_not_invent_moments(self):
        self.assertEqual(rank([], {}, 100, 5), [])

    def test_track_selection(self):
        meta = {"language": "ja", "automatic_captions": {"ja-orig": [{"ext": "vtt"}]}}
        self.assertEqual(tracks(meta, "auto"), "ja-orig")
        self.assertIsNone(tracks(meta, "de"))

    @patch("oshi_clip.analysis.yt")
    def test_youtube_analysis_cache(self, yt):
        yt.return_value = json.dumps({"duration": 10, "title": "Demo"})
        options = args(
            "analyze",
            "https://youtu.be/Abc1234-567",
            "--work",
            self.root,
            "--captions",
            self.subs,
        )
        first = analyze(options)
        self.assertEqual(first, analyze(options))
        self.assertEqual(first["cues"], 2)
        window = args(
            "context", "--analysis", first["analysis"], "--start", "1.0", "--end", "2"
        )
        self.assertEqual([row["text"] for row in window.func(window)["cues"]], ["世界"])
        yt.assert_called_once()

    def test_clamp_translate_and_escape(self):
        cues = make_cues(parse_cues(self.subs), 0.2, 1.8, "id")
        self.assertEqual((cues[0]["start"], cues[1]["end"]), (0, 1.6))
        p = {
            "cues": cues,
            "font": "Arial",
            "accent": "#123456",
            "speakers": {"A": "#00FF55"},
        }
        with self.assertRaises(ValueError):
            build(p, 1080, 1920, 1.6)
        cues[0].update(speaker="A", text=r"Halo {\b1}")
        cues[1].update(text="Dunia")
        ass, srt = build(p, 1080, 1920, 1.6)
        self.assertIn("[A] Halo", srt)
        self.assertIn("55FF00", ass)
        self.assertNotIn(r"{\b1}", ass)
        cues[1]["start"] = 0.1
        with self.assertRaises(ValueError):
            build(p, 1080, 1920, 1.6)

    def test_templates_and_bounds(self):
        for layout in ("gaming", "talking", "fullscreen"):
            for aspect in ("9x16", "16x9"):
                p = {"layout": layout, "aspect": aspect, "accent": "#112233"}
                self.assertIn("ass=subtitles.ass", graph(p))
        p["panels"] = [{"box": [0, 0, 2000, 300], "fit": "cover"}]
        with self.assertRaises(ValueError):
            graph(p)

    @patch("oshi_clip.speech.probe", return_value={"audio": "aac"})
    @patch("oshi_clip.speech.run")
    def test_speech_fallback_and_cache(self, worker, probe):
        def fake(cmd):
            if "cuda" in cmd:
                raise ValueError("GPU offline")
            save(
                cmd[-1],
                {
                    "sha256": digest(self.subs),
                    "segments": parse_cues(self.subs),
                    "language": "ja",
                    "backend": "cpu",
                },
            )

        worker.side_effect = fake
        opt = args("transcribe", self.subs, "--work", self.root)
        self.assertEqual(transcribe(opt)["backend"], "cpu")
        self.assertEqual(transcribe(opt)["segments"], 2)
        self.assertEqual(worker.call_count, 2)


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requires FFmpeg"
)
class MediaTests(Workspace):
    def test_full_roundtrip_and_stale_output(self):
        src = self.root / "日本語 source.mp4"
        run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=blue:s=320x180:d=2",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=d=2",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                src,
            ]
        )
        analysis = analyze(
            args("analyze", src, "--work", self.root, "--captions", self.subs)
        )
        opt = args(
            "extract",
            "--analysis",
            analysis["analysis"],
            "--start",
            0.2,
            "--end",
            1.8,
            "--target",
            "en",
            "--layout",
            "gaming",
        )
        project = Path(extract(opt)["project"])
        p = read(project)
        for c, text in zip(p["cues"], ["Hello", "World"]):
            c["text"] = text
        save(project, p)
        extract(opt)
        self.assertEqual(read(project), p)
        opts = args("render", "--project", project, "--encoder", "cpu")
        self.assertEqual(render(opts)["encoder"], "cpu")
        result = verify(opts)
        with Image.open(result["preview"]) as im:
            self.assertEqual(im.size, (1080, 1440))
        with self.assertRaises(ValueError):
            export(opts)
        save(project.parent / "posts.json", dict.fromkeys(POSTS, "こんにちは"))
        kit = export(opts)
        self.assertFalse(kit["published"])
        self.assertEqual(len(list(Path(kit["directory"]).iterdir())), 9)
        p["title"] = "Changed"
        save(project, p)
        with self.assertRaises(ValueError):
            export(opts)

    def test_invalid_range_before_download(self):
        manifest = self.root / "analysis.json"
        save(manifest, {"duration": 10})
        with self.assertRaises(ValueError):
            extract(args("extract", "--analysis", manifest, "--start", 2, "--end", 11))


if __name__ == "__main__":
    unittest.main()
