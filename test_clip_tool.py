import os
import shutil
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import clip_tool as ct


class ClipToolTests(unittest.TestCase):
    def test_time_seconds(self):
        self.assertEqual(ct.time_seconds("01:02"), 62)
        self.assertEqual(ct.time_seconds("01:02:03.5"), 3723.5)
        self.assertEqual(ct.time_seconds("00:00:01,250"), 1.25)
        with self.assertRaises(ValueError):
            ct.time_seconds("01:60")

    def test_stamp(self):
        self.assertEqual(ct.stamp(0), "0")
        self.assertEqual(ct.stamp(1.25), "1.25")
        self.assertEqual(ct.stamp(2.0), "2")

    def test_read_srt(self):
        with tempfile.TemporaryDirectory() as tmp:
            srt = Path(tmp) / "sample.srt"
            srt.write_text(
                "1\n00:00:01,000 --> 00:00:02,500\n第一句\n\n"
                "2\n00:00:03.000 --> 00:00:05.000\n第二句\n",
                encoding="utf-8-sig",
            )
            self.assertEqual(ct.read_srt(srt), [(1.0, 2.5), (3.0, 5.0)])

    def test_read_srt_rejects_invalid_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            srt = Path(tmp) / "bad.srt"
            srt.write_text(
                "1\n00:00:03,000 --> 00:00:02,000\n错误时间\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                ct.read_srt(srt)

    def test_normalize_path_uses_windows_separators(self):
        with patch.object(ct.os, "name", "nt"):
            self.assertEqual(ct.normalize_path("D:/Videos/example.mp4"), r"D:\Videos\example.mp4")
            self.assertEqual(ct.normalize_path("  //server/share/a.mp4  "), r"\\server\share\a.mp4")

    def test_ui_builds(self):
        root = tk.Tk()
        root.withdraw()
        try:
            app = ct.ClipTool(root)
            root.update_idletasks()
            self.assertEqual(root.title(), ct.APP_NAME)
            self.assertEqual(app.start.get(), "00:00")
            self.assertEqual(
                [app.notebook.tab(tab, "text") for tab in app.notebook.tabs()],
                ["按 SRT 剪切", "按时间裁剪", "提取 WAV", "字幕合成"],
            )
            self.assertEqual(root.geometry().split("+")[0], "780x560")
        finally:
            root.destroy()

    def test_cut_one_with_bundled_ffmpeg(self):
        ffmpeg_dir = os.environ.get("CLIP_TOOL_FFMPEG_DIR")
        ffmpeg = Path(ffmpeg_dir) / "ffmpeg.exe" if ffmpeg_dir else None
        ffprobe = Path(ffmpeg_dir) / "ffprobe.exe" if ffmpeg_dir else None
        if (ffmpeg is None or ffprobe is None) and shutil.which("ffmpeg") and shutil.which("ffprobe"):
            ffmpeg = Path(shutil.which("ffmpeg"))
            ffprobe = Path(shutil.which("ffprobe"))
        if ffmpeg is None or ffprobe is None or not ffmpeg.exists() or not ffprobe.exists():
            self.skipTest("本机没有可用的 FFmpeg 样例")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.mp4"
            target = root / "target.mp4"
            generated = ct.subprocess.run(
                [
                    str(ffmpeg),
                    "-hide_banner",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "testsrc=size=160x90:rate=25",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=440:sample_rate=44100",
                    "-t",
                    "2",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    str(source),
                ],
                capture_output=True,
                creationflags=getattr(ct.subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(generated.returncode, 0, generated.stderr[-500:])
            with (
                patch.object(ct, "binary", side_effect=lambda name: str(ffmpeg if name == "ffmpeg" else ffprobe)),
                patch.object(ct.messagebox, "showinfo"),
            ):
                app = ct.ClipTool.__new__(ct.ClipTool)
                actual = app._cut_one(source, root, 0.5, 1.5, target)
                self.assertTrue(target.exists())
                self.assertAlmostEqual(actual, 1.0, delta=0.25)


if __name__ == "__main__":
    unittest.main()
