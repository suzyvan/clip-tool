import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

import clipwave as cw


class ClipWaveTests(unittest.TestCase):
    def test_time_seconds(self):
        self.assertEqual(cw.time_seconds("01:02"), 62)
        self.assertEqual(cw.time_seconds("01:02:03.5"), 3723.5)
        self.assertEqual(cw.time_seconds("00:00:01,250"), 1.25)
        with self.assertRaises(ValueError):
            cw.time_seconds("01:60")

    def test_stamp(self):
        self.assertEqual(cw.stamp(0), "0")
        self.assertEqual(cw.stamp(1.25), "1.25")
        self.assertEqual(cw.stamp(2.0), "2")

    def test_read_srt(self):
        with tempfile.TemporaryDirectory() as tmp:
            srt = Path(tmp) / "sample.srt"
            srt.write_text(
                "1\n00:00:01,000 --> 00:00:02,500\n第一句\n\n"
                "2\n00:00:03.000 --> 00:00:05.000\n第二句\n",
                encoding="utf-8-sig",
            )
            self.assertEqual(cw.read_srt(srt), [(1.0, 2.5), (3.0, 5.0)])

    def test_read_srt_rejects_invalid_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            srt = Path(tmp) / "bad.srt"
            srt.write_text(
                "1\n00:00:03,000 --> 00:00:02,000\n错误时间\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                cw.read_srt(srt)

    def test_ui_builds(self):
        root = tk.Tk()
        root.withdraw()
        try:
            app = cw.ClipWave(root)
            root.update_idletasks()
            self.assertEqual(root.title(), cw.APP_NAME)
            self.assertEqual(app.start.get(), "00:00")
        finally:
            root.destroy()

    def test_cut_one_with_bundled_ffmpeg(self):
        ffmpeg = Path(r"D:\Game\tools\ClipWave-Windows\_internal\bin\ffmpeg.exe")
        ffprobe = Path(r"D:\Game\tools\ClipWave-Windows\_internal\bin\ffprobe.exe")
        if not ffmpeg.exists() or not ffprobe.exists():
            self.skipTest("本机没有可用的 FFmpeg 样例")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.mp4"
            target = root / "target.mp4"
            generated = cw.subprocess.run(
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
                creationflags=getattr(cw.subprocess, "CREATE_NO_WINDOW", 0),
            )
            self.assertEqual(generated.returncode, 0, generated.stderr[-500:])
            with (
                patch.object(cw, "binary", side_effect=lambda name: str(ffmpeg if name == "ffmpeg" else ffprobe)),
                patch.object(cw.messagebox, "showinfo"),
            ):
                app = cw.ClipWave.__new__(cw.ClipWave)
                actual = app._cut_one(source, root, 0.5, 1.5, target)
                self.assertTrue(target.exists())
                self.assertAlmostEqual(actual, 1.0, delta=0.25)


if __name__ == "__main__":
    unittest.main()
