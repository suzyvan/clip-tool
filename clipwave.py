import json
import os
import re
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


APP_NAME = "剪映小助手 · ClipWave"
VIDEO_TYPES = (
    "*.mp4",
    "*.mkv",
    "*.mov",
    "*.avi",
    "*.webm",
    "*.m4v",
    "*.wmv",
    "*.flv",
    "*.ts",
    "*.mts",
    "*.m2ts",
    "*.mpeg",
    "*.mpg",
    "*.3gp",
)


def app_root():
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def binary(name):
    suffix = ".exe" if os.name == "nt" else ""
    bundled = app_root() / "bin" / (name + suffix)
    if bundled.exists():
        return str(bundled)
    return name + suffix


def time_seconds(value):
    parts = value.strip().replace(",", ".").split(":")
    if len(parts) not in (2, 3):
        raise ValueError(f"无法识别时间：{value}，请用 MM:SS 或 HH:MM:SS")
    try:
        nums = [float(p) for p in parts]
    except ValueError as exc:
        raise ValueError(f"无法识别时间：{value}") from exc
    if any(n < 0 for n in nums) or any(n >= 60 for n in nums[1:]):
        raise ValueError(f"时间格式无效：{value}")
    result = nums[-1] + nums[-2] * 60
    return result + (nums[-3] * 3600 if len(nums) == 3 else 0)


def stamp(seconds):
    return f"{seconds:.6f}".rstrip("0").rstrip(".") or "0"


def read_srt(path):
    raw = Path(path).read_text(encoding="utf-8-sig")
    pattern = re.compile(
        r"(?m)^\s*(\d{2}:\d{2}:\d{2}[,.]\d{1,})\s+-->\s+(\d{2}:\d{2}:\d{2}[,.]\d{1,})"
    )
    matches = list(pattern.finditer(raw))
    if not matches:
        raise ValueError("没有找到有效的 SRT 时间码。")
    result = []
    for i, match in enumerate(matches):
        start = time_seconds(match.group(1))
        end = time_seconds(match.group(2))
        if end <= start:
            raise ValueError(f"第 {i + 1} 条字幕结束时间不晚于开始时间。")
        result.append((start, end))
    return result


def run(args):
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def probe(path):
    result = run(
        [
            binary("ffprobe"),
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ]
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "ffprobe 读取失败")
    return json.loads(result.stdout)


def duration(info):
    return float(info.get("format", {}).get("duration") or 0)


def has_video(info):
    return any(s.get("codec_type") == "video" for s in info.get("streams", []))


class ClipWave:
    def __init__(self, root):
        self.root = root
        root.title(APP_NAME)
        root.geometry("850x650")
        root.minsize(760, 580)
        self.input = tk.StringVar()
        self.output = tk.StringVar()
        self.srt = tk.StringVar()
        self.start = tk.StringVar(value="00:00")
        self.end = tk.StringVar(value="00:10")
        self.wav_rate = tk.StringVar(value="原采样率")
        self.wav_depth = tk.StringVar(value="16 位 PCM")
        self.concat = tk.BooleanVar(value=False)
        self._build()

    def _build(self):
        style = ttk.Style()
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass

        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill="both", expand=True)
        ttk.Label(
            outer,
            text="ClipWave 视频工具",
            font=("Microsoft YaHei UI", 18, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            outer,
            text="SRT 精确切片 · 时间裁剪与拼接 · 视频转 WAV",
            foreground="#56616f",
        ).pack(anchor="w", pady=(2, 12))

        source = ttk.LabelFrame(outer, text="素材", padding=10)
        source.pack(fill="x", pady=5)
        self._path_row(source, "视频文件", self.input, self._pick_video)
        self._path_row(source, "输出文件夹", self.output, self._pick_output)
        self._path_row(source, "SRT 字幕（按字幕切片时选择）", self.srt, self._pick_srt)

        ops = ttk.LabelFrame(outer, text="操作", padding=10)
        ops.pack(fill="x", pady=5)
        row = ttk.Frame(ops)
        row.pack(fill="x", pady=4)
        ttk.Label(row, text="开始").pack(side="left")
        ttk.Entry(row, textvariable=self.start, width=14).pack(side="left", padx=(6, 15))
        ttk.Label(row, text="结束").pack(side="left")
        ttk.Entry(row, textvariable=self.end, width=14).pack(side="left", padx=6)
        ttk.Label(row, text="时间格式：MM:SS 或 HH:MM:SS").pack(side="left", padx=8)

        buttons = ttk.Frame(ops)
        buttons.pack(fill="x", pady=7)
        ttk.Button(
            buttons, text="按 SRT 切成多个视频", command=lambda: self._thread(self._cut_srt)
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            buttons, text="按时间裁剪当前视频", command=lambda: self._thread(self._cut_time)
        ).pack(side="left", padx=8)
        ttk.Button(
            buttons, text="按时间裁剪并导出 WAV", command=lambda: self._thread(self._extract_wav)
        ).pack(side="left", padx=8)
        ttk.Button(
            buttons, text="整段视频转 WAV", command=lambda: self._thread(self._extract_wav_full)
        ).pack(side="left", padx=8)
        ttk.Checkbutton(
            ops,
            text="SRT 切片后按顺序另生成拼接视频",
            variable=self.concat,
        ).pack(anchor="w", pady=(2, 0))

        logframe = ttk.LabelFrame(outer, text="处理记录", padding=8)
        logframe.pack(fill="both", expand=True, pady=5)
        self.logbox = tk.Text(
            logframe,
            height=10,
            wrap="word",
            state="disabled",
            font=("Consolas", 9),
        )
        scroll = ttk.Scrollbar(logframe, command=self.logbox.yview)
        self.logbox.configure(yscrollcommand=scroll.set)
        self.logbox.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.status = tk.StringVar(value="就绪")
        ttk.Label(outer, textvariable=self.status, anchor="w").pack(fill="x", pady=(6, 0))

    def _path_row(self, parent, label, var, command):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, width=31).pack(side="left")
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(row, text="浏览…", command=command).pack(side="right")

    def _pick_video(self):
        path = filedialog.askopenfilename(
            title="视频文件",
            filetypes=[(" ".join(VIDEO_TYPES), " ".join(VIDEO_TYPES)), ("所有文件", "*.*")],
        )
        if path:
            self.input.set(path)
            if not self.output.get():
                self.output.set(str(Path(path).parent))

    def _pick_output(self):
        path = filedialog.askdirectory()
        if path:
            self.output.set(path)

    def _pick_srt(self):
        path = filedialog.askopenfilename(
            filetypes=[("SRT 字幕", "*.srt"), ("所有文件", "*.*")]
        )
        if path:
            self.srt.set(path)

    def _thread(self, fn):
        threading.Thread(target=self._guard, args=(fn,), daemon=True).start()

    def _guard(self, fn):
        try:
            fn()
        except Exception as exc:
            self.root.after(0, lambda: self._log(f"错误：{exc}"))
            self.root.after(0, lambda: self.status.set("处理失败"))
            self.root.after(0, lambda: messagebox.showerror("处理失败", str(exc)))

    def _log(self, message):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", message + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def _set_status(self, value):
        self.root.after(0, lambda: self.status.set(value))

    def _paths(self):
        source = Path(self.input.get().strip())
        out = Path(self.output.get().strip()) if self.output.get().strip() else source.parent
        if not source.is_file():
            raise ValueError("请选择有效的视频文件。")
        out.mkdir(parents=True, exist_ok=True)
        return source, out

    def _cut_one(self, source, out, start, end, target):
        args = [
            binary("ffmpeg"),
            "-hide_banner",
            "-y",
            "-i",
            str(source),
            "-ss",
            stamp(start),
            "-t",
            stamp(end - start),
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-preset",
            "medium",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-avoid_negative_ts",
            "make_zero",
            str(target),
        ]
        result = run(args)
        if result.returncode:
            raise RuntimeError(result.stderr[-1800:] or "FFmpeg 裁剪失败")
        info = probe(target)
        if not has_video(info):
            raise RuntimeError(f"输出文件没有视频流：{target.name}")
        actual = duration(info)
        error = abs(actual - (end - start))
        if error > 2:
            target.unlink(missing_ok=True)
            raise RuntimeError(f"{target.name} 实际时长误差 {error:.3f} 秒，超过 2 秒，已移除该输出。")
        return actual

    def _cut_srt(self):
        source, out = self._paths()
        if not self.srt.get().strip():
            raise ValueError("请选择 SRT 字幕文件。")
        self._set_status("检查视频和字幕…")
        info = probe(source)
        total = duration(info)
        if not has_video(info):
            raise ValueError("输入文件没有视频流。")
        segments = read_srt(self.srt.get())
        for i, (start, end) in enumerate(segments, 1):
            if start < 0 or end <= start or end > total + 0.001:
                raise ValueError(
                    f"第 {i} 段时间 {stamp(start)}–{stamp(end)} 超出视频时长 {stamp(total)} 秒，已停止处理。"
                )
        names = [out / f"{source.stem}_{i}{source.suffix}" for i in range(1, len(segments) + 1)]
        summary = "\n".join(
            f"{i}. {stamp(a)}–{stamp(b)}（{stamp(b - a)} 秒）→ {p.name}"
            for i, ((a, b), p) in enumerate(zip(segments, names), 1)
        )
        if not messagebox.askokcancel(
            "确认处理",
            f"找到 {len(segments)} 段字幕，预计输出：\n\n{summary}\n\n是否开始？",
        ):
            self._set_status("已取消")
            return
        made = []
        for i, ((start, end), target) in enumerate(zip(segments, names), 1):
            self._set_status(f"正在裁剪 {i}/{len(segments)}…")
            self.root.after(
                0,
                lambda i=i, segments=segments: self._log(
                    f"裁剪第 {i} 段：{stamp(segments[i - 1][0])}–{stamp(segments[i - 1][1])}"
                ),
            )
            actual = self._cut_one(source, out, start, end, target)
            made.append(target)
            self.root.after(
                0,
                lambda p=target, a=actual, s=end - start: self._log(
                    f"核验通过：{p.name}，目标 {stamp(s)} 秒，实际 {stamp(a)} 秒，时长差 {abs(a - s):.3f} 秒。"
                ),
            )
        if self.concat.get() and len(made) > 1:
            joined = out / f"{source.stem}_拼接{source.suffix}"
            list_path = out / f"{source.stem}_concat.txt"
            try:
                list_path.write_text(
                    "\n".join("file '" + p.name.replace("'", "'\\''") + "'" for p in made),
                    encoding="utf-8",
                )
                result = run(
                    [
                        binary("ffmpeg"),
                        "-hide_banner",
                        "-y",
                        "-f",
                        "concat",
                        "-safe",
                        "0",
                        "-i",
                        str(list_path),
                        "-c",
                        "copy",
                        str(joined),
                    ]
                )
                if result.returncode:
                    raise RuntimeError(result.stderr[-1500:])
                probe(joined)
                self.root.after(0, lambda: self._log(f"拼接完成：{joined.name}"))
            finally:
                list_path.unlink(missing_ok=True)
        self._set_status("完成")
        self.root.after(
            0,
            lambda: messagebox.showinfo("完成", f"已处理 {len(made)} 段，输出目录：\n{out}"),
        )

    def _cut_time(self):
        source, out = self._paths()
        start = time_seconds(self.start.get())
        end = time_seconds(self.end.get())
        info = probe(source)
        total = duration(info)
        if start < 0 or end <= start or end > total + 0.001:
            raise ValueError(
                f"裁剪时间须满足 0 ≤ 开始 < 结束 ≤ 视频时长（{stamp(total)} 秒）。"
            )
        target = out / f"{source.stem}_裁剪{source.suffix}"
        self._set_status("正在精确裁剪并核验…")
        actual = self._cut_one(source, out, start, end, target)
        self._log(
            f"核验通过：{target.name}，目标 {stamp(end - start)} 秒，实际 {stamp(actual)} 秒，时长差 {abs(actual - (end - start)):.3f} 秒。"
        )
        self._set_status("完成")
        self.root.after(0, lambda: messagebox.showinfo("完成", f"输出文件：\n{target}"))

    def _wav(self, source, out, start=None, end=None):
        args = [binary("ffmpeg"), "-hide_banner", "-y", "-i", str(source)]
        if start is not None:
            args += ["-ss", stamp(start), "-t", stamp(end - start)]
        args += [
            "-map",
            "0:a:0",
            "-vn",
            "-c:a",
            "pcm_s16le" if self.wav_depth.get().startswith("16") else "pcm_s24le",
        ]
        rate = self.wav_rate.get()
        if rate != "原采样率":
            args += ["-ar", rate]
        target = out / (source.stem + ("_音频裁剪.wav" if start is not None else "_音频.wav"))
        args.append(str(target))
        result = run(args)
        if result.returncode:
            raise RuntimeError(result.stderr[-1800:] or "WAV 导出失败；请确认视频包含音轨。")
        info = probe(target)
        if not any(
            s.get("codec_type") == "audio" and s.get("codec_name") in {"pcm_s16le", "pcm_s24le"}
            for s in info.get("streams", [])
        ):
            raise RuntimeError("WAV 输出核验失败。")
        self.root.after(
            0,
            lambda: self._log(f"WAV 导出完成：{target.name}（{stamp(duration(info))} 秒）"),
        )
        return target

    def _extract_wav(self):
        source, out = self._paths()
        start = time_seconds(self.start.get())
        end = time_seconds(self.end.get())
        info = probe(source)
        total = duration(info)
        if start < 0 or end <= start or end > total + 0.001:
            raise ValueError(f"时间范围超出视频时长（{stamp(total)} 秒）。")
        if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
            raise ValueError("这个视频没有音轨，无法提取 WAV。")
        self._set_status("正在导出 WAV…")
        target = self._wav(source, out, start, end)
        self._set_status("完成")
        self.root.after(0, lambda: messagebox.showinfo("完成", f"已导出：\n{target}"))

    def _extract_wav_full(self):
        source, out = self._paths()
        info = probe(source)
        if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])):
            raise ValueError("这个视频没有音轨，无法提取 WAV。")
        self._set_status("正在导出 WAV…")
        target = self._wav(source, out)
        self._set_status("完成")
        self.root.after(0, lambda: messagebox.showinfo("完成", f"已导出：\n{target}"))


def main():
    root = tk.Tk()
    ClipWave(root)
    root.mainloop()


if __name__ == "__main__":
    main()
