"""剪辑助手视频工具。

字幕合成功能参考 VoiceTransl 视频合成流程，并在剪辑助手中重新实现。
字幕合成部分按 GNU GPL v3.0 发布，许可证与上游地址见随包文件。
上游项目：https://github.com/shinnpuru/VoiceTransl
"""

import json
import os
import re
import subprocess
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


APP_NAME = "剪辑助手"
VIDEO_TYPES = ("*.mp4", "*.mkv", "*.mov", "*.avi", "*.webm", "*.m4v", "*.wmv", "*.flv", "*.ts", "*.mts", "*.m2ts", "*.mpeg", "*.mpg", "*.3gp")


def app_root():
    return Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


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
    return nums[-1] + nums[-2] * 60 + (nums[-3] * 3600 if len(nums) == 3 else 0)


def stamp(seconds):
    return f"{seconds:.6f}".rstrip("0").rstrip(".") or "0"


def normalize_path(value):
    value = str(value).strip()
    return value.replace("/", "\\") if os.name == "nt" else value


def normalize_path_var(var):
    value = normalize_path(var.get())
    if value != var.get():
        var.set(value)


def read_srt(path):
    raw = Path(path).read_text(encoding="utf-8-sig")
    pattern = re.compile(r"(?m)^\s*(\d{2}:\d{2}:\d{2}[,.]\d{1,})\s+-->\s+(\d{2}:\d{2}:\d{2}[,.]\d{1,})")
    matches = list(pattern.finditer(raw))
    if not matches:
        raise ValueError("没有找到有效的 SRT 时间码。")
    result = []
    for i, match in enumerate(matches):
        start, end = time_seconds(match.group(1)), time_seconds(match.group(2))
        if end <= start:
            raise ValueError(f"第 {i + 1} 条字幕结束时间不晚于开始时间。")
        result.append((start, end))
    return result


def run(args):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def probe(path):
    result = run([binary("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "ffprobe 读取失败")
    return json.loads(result.stdout)


def duration(info):
    return float(info.get("format", {}).get("duration") or 0)


def has_video(info):
    return any(s.get("codec_type") == "video" for s in info.get("streams", []))


class ClipTool:
    def __init__(self, root):
        self.root = root
        root.title(APP_NAME)
        root.geometry("780x560")
        root.minsize(720, 540)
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
        style.configure("TNotebook.Tab", padding=(12, 7), font=("Microsoft YaHei UI", 9))
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="剪辑助手", font=("Microsoft YaHei UI", 16, "bold")).pack(anchor="w", pady=(0, 8))

        self.status = tk.StringVar(value="就绪")
        notebook = ttk.Notebook(outer)
        self.notebook = notebook
        notebook.pack(fill="x")

        srt_page = ttk.Frame(notebook, padding=10)
        notebook.add(srt_page, text="按 SRT 剪切")
        self._build_srt_page(srt_page)

        time_page = ttk.Frame(notebook, padding=10)
        notebook.add(time_page, text="按时间裁剪")
        self._build_time_page(time_page)

        wav_page = ttk.Frame(notebook, padding=10)
        notebook.add(wav_page, text="提取 WAV")
        self._build_wav_page(wav_page)

        subtitle_page = SubtitleSynthPage(notebook, self)
        notebook.add(subtitle_page, text="字幕合成")
        notebook.bind("<<NotebookTabChanged>>", self._fit_notebook_to_page)
        self.root.after_idle(self._fit_notebook_to_page)

        logframe = ttk.LabelFrame(outer, text="处理记录", padding=6)
        logframe.pack(fill="both", expand=True, pady=(8, 0))
        self.logbox = tk.Text(logframe, height=3, wrap="word", state="disabled", font=("Consolas", 9))
        scroll = ttk.Scrollbar(logframe, command=self.logbox.yview)
        self.logbox.configure(yscrollcommand=scroll.set)
        self.logbox.pack(side="left", fill="both", expand=True); scroll.pack(side="right", fill="y")
        ttk.Label(outer, textvariable=self.status, anchor="w").pack(fill="x", pady=(4, 0))

    def _fit_notebook_to_page(self, _event=None):
        self.root.after_idle(self._apply_notebook_height)

    def _apply_notebook_height(self):
        selected = self.notebook.select()
        if selected:
            page = self.root.nametowidget(selected)
            page.update_idletasks()
            self.notebook.configure(height=page.winfo_reqheight())

    def _source_section(self, page, include_srt=False):
        source = ttk.LabelFrame(page, text="素材", padding=8)
        source.pack(fill="x", pady=(0, 6))
        self._path_row(source, "视频文件", self.input, self._pick_video)
        self._path_row(source, "输出文件夹", self.output, self._pick_output)
        if include_srt:
            self._path_row(source, "SRT 字幕", self.srt, self._pick_srt)

    @staticmethod
    def _action_button(parent, text, command):
        footer = ttk.Frame(parent)
        footer.pack(fill="x", pady=(12, 0))
        ttk.Button(footer, text=text, command=command).pack(side="right")

    def _build_srt_page(self, page):
        self._source_section(page, include_srt=True)
        settings = ttk.LabelFrame(page, text="切片设置", padding=8)
        settings.pack(fill="x", pady=4)
        ttk.Checkbutton(settings, text="切片后按顺序另生成拼接视频", variable=self.concat).pack(anchor="w")
        self._action_button(settings, "开始按 SRT 切片", lambda: self._thread(self._cut_srt))

    def _build_time_page(self, page):
        self._source_section(page)
        settings = ttk.LabelFrame(page, text="裁剪时间", padding=8)
        settings.pack(fill="x", pady=4)
        row = ttk.Frame(settings); row.pack(fill="x", pady=4)
        ttk.Label(row, text="开始").pack(side="left")
        ttk.Entry(row, textvariable=self.start, width=14).pack(side="left", padx=(6, 15))
        ttk.Label(row, text="结束").pack(side="left")
        ttk.Entry(row, textvariable=self.end, width=14).pack(side="left", padx=6)
        ttk.Label(row, text="时间格式：MM:SS 或 HH:MM:SS").pack(side="left", padx=8)
        self._action_button(settings, "开始按时间裁剪", lambda: self._thread(self._cut_time))

    def _build_wav_page(self, page):
        self._source_section(page)
        settings = ttk.LabelFrame(page, text="音频设置", padding=8)
        settings.pack(fill="x", pady=4)
        row = ttk.Frame(settings); row.pack(fill="x", pady=4)
        ttk.Label(row, text="采样率").pack(side="left")
        ttk.Combobox(
            row,
            textvariable=self.wav_rate,
            state="readonly",
            values=("原采样率", "44100", "48000"),
            width=14,
        ).pack(side="left", padx=(6, 20))
        ttk.Label(row, text="位深").pack(side="left")
        ttk.Combobox(
            row,
            textvariable=self.wav_depth,
            state="readonly",
            values=("16 位 PCM", "24 位 PCM"),
            width=14,
        ).pack(side="left", padx=6)
        self._action_button(settings, "开始提取 WAV", lambda: self._thread(self._extract_wav_full))

    def _path_row(self, parent, label, var, command):
        row = ttk.Frame(parent); row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, width=31).pack(side="left")
        entry = ttk.Entry(row, textvariable=var)
        entry.pack(side="left", fill="x", expand=True, padx=6)
        entry.bind("<FocusOut>", lambda _event, var=var: normalize_path_var(var), add="+")
        ttk.Button(row, text="浏览…", command=command).pack(side="right")

    def _pick_video(self):
        path = filedialog.askopenfilename(filetypes=[("视频文件", " ".join(VIDEO_TYPES)), ("所有文件", "*.*")])
        if path:
            self.input.set(normalize_path(path))
            if not self.output.get(): self.output.set(normalize_path(Path(path).parent))

    def _pick_output(self):
        path = filedialog.askdirectory()
        if path: self.output.set(normalize_path(path))

    def _pick_srt(self):
        path = filedialog.askopenfilename(filetypes=[("SRT 字幕", "*.srt"), ("所有文件", "*.*")])
        if path: self.srt.set(normalize_path(path))

    def _thread(self, fn):
        threading.Thread(target=self._guard, args=(fn,), daemon=True).start()

    def _guard(self, fn):
        try:
            fn()
        except Exception as exc:
            message = str(exc)
            self.root.after(0, lambda: self._log("错误：" + message))
            self.root.after(0, lambda: self.status.set("处理失败"))
            self.root.after(0, lambda: messagebox.showerror("处理失败", message))

    def _log(self, message):
        self.logbox.configure(state="normal")
        self.logbox.insert("end", message + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def _set_status(self, value):
        self.root.after(0, lambda: self.status.set(value))

    def _paths(self):
        source_value = normalize_path(self.input.get())
        output_value = normalize_path(self.output.get())
        self.input.set(source_value)
        self.output.set(output_value)
        source = Path(source_value)
        out = Path(output_value) if output_value else source.parent
        if not source.is_file(): raise ValueError("请选择有效的视频文件。")
        out.mkdir(parents=True, exist_ok=True)
        return source, out

    def _cut_one(self, source, out, start, end, target):
        args = [binary("ffmpeg"), "-hide_banner", "-y", "-i", str(source), "-ss", stamp(start), "-t", stamp(end - start), "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-avoid_negative_ts", "make_zero", str(target)]
        result = run(args)
        if result.returncode: raise RuntimeError(result.stderr[-1800:] or "FFmpeg 裁剪失败")
        info = probe(target)
        if not has_video(info): raise RuntimeError(f"输出文件没有视频流：{target.name}")
        actual = duration(info)
        error = abs(actual - (end - start))
        if error > 2:
            target.unlink(missing_ok=True)
            raise RuntimeError(f"{target.name} 实际时长误差 {error:.3f} 秒，超过 2 秒，已移除该输出。")
        return actual

    def _cut_srt(self):
        source, out = self._paths()
        srt_path = normalize_path(self.srt.get())
        self.srt.set(srt_path)
        if not srt_path: raise ValueError("请选择 SRT 字幕文件。")
        self._set_status("检查视频和字幕…")
        info = probe(source); total = duration(info)
        if not has_video(info): raise ValueError("输入文件没有视频流。")
        segments = read_srt(srt_path)
        for i, (start, end) in enumerate(segments, 1):
            if start < 0 or end <= start or end > total + 0.001:
                raise ValueError(f"第 {i} 段时间 {stamp(start)}–{stamp(end)} 超出视频时长 {stamp(total)} 秒，已停止处理。")
        names = [out / f"{source.stem}_{i}{source.suffix}" for i in range(1, len(segments) + 1)]
        summary = "\n".join(f"{i}. {stamp(a)}–{stamp(b)}（{stamp(b-a)} 秒）→ {p.name}" for i, ((a,b),p) in enumerate(zip(segments,names),1))
        if not messagebox.askokcancel("确认处理", f"找到 {len(segments)} 段字幕，预计输出：\n\n{summary}\n\n是否开始？"):
            self._set_status("已取消"); return
        made = []
        for i, ((start, end), target) in enumerate(zip(segments, names), 1):
            self._set_status(f"正在裁剪 {i}/{len(segments)}…")
            self.root.after(0, lambda i=i: self._log(f"裁剪第 {i} 段：{stamp(segments[i-1][0])}–{stamp(segments[i-1][1])}"))
            actual = self._cut_one(source, out, start, end, target)
            made.append(target)
            self.root.after(0, lambda p=target, a=actual, s=end-start: self._log(f"核验通过：{p.name}，目标 {stamp(s)} 秒，实际 {stamp(a)} 秒，时长差 {abs(a-s):.3f} 秒。"))
        if self.concat.get() and len(made) > 1:
            joined = out / f"{source.stem}_拼接{source.suffix}"
            list_path = out / f"{source.stem}_concat.txt"
            try:
                list_path.write_text("\n".join("file '" + p.name.replace("'", "'\\''") + "'" for p in made), encoding="utf-8")
                result = run([binary("ffmpeg"), "-hide_banner", "-y", "-f", "concat", "-safe", "0", "-i", str(list_path), "-c", "copy", str(joined)])
                if result.returncode: raise RuntimeError(result.stderr[-1500:])
                probe(joined)
                self.root.after(0, lambda: self._log(f"拼接完成：{joined.name}"))
            finally:
                list_path.unlink(missing_ok=True)
        self._set_status("完成")
        self.root.after(0, lambda: messagebox.showinfo("完成", f"已处理 {len(made)} 段，输出目录：\n{out}"))

    def _cut_time(self):
        source, out = self._paths()
        start, end = time_seconds(self.start.get()), time_seconds(self.end.get())
        info = probe(source); total = duration(info)
        if start < 0 or end <= start or end > total + 0.001: raise ValueError(f"裁剪时间须满足 0 ≤ 开始 < 结束 ≤ 视频时长（{stamp(total)} 秒）。")
        target = out / f"{source.stem}_裁剪{source.suffix}"
        self._set_status("正在精确裁剪并核验…")
        actual = self._cut_one(source, out, start, end, target)
        self.root.after(0, lambda: self._log(f"核验通过：{target.name}，目标 {stamp(end-start)} 秒，实际 {stamp(actual)} 秒，时长差 {abs(actual-(end-start)):.3f} 秒。"))
        self._set_status("完成")
        self.root.after(0, lambda: messagebox.showinfo("完成", f"输出文件：\n{target}"))

    def _wav(self, source, out, start=None, end=None):
        args = [binary("ffmpeg"), "-hide_banner", "-y", "-i", str(source)]
        if start is not None: args += ["-ss", stamp(start), "-t", stamp(end-start)]
        args += ["-map", "0:a:0", "-vn", "-c:a", "pcm_s16le" if self.wav_depth.get().startswith("16") else "pcm_s24le"]
        rate = self.wav_rate.get()
        if rate != "原采样率": args += ["-ar", rate]
        target = out / (source.stem + ("_音频.wav" if start is None else "_音频裁剪.wav"))
        args.append(str(target))
        result = run(args)
        if result.returncode: raise RuntimeError(result.stderr[-1800:] or "WAV 导出失败；请确认视频包含音轨。")
        info = probe(target)
        if not any(
            s.get("codec_type") == "audio"
            and s.get("codec_name") in {"pcm_s16le", "pcm_s24le"}
            for s in info.get("streams", [])
        ):
            raise RuntimeError("WAV 输出核验失败。")
        self.root.after(0, lambda: self._log(f"WAV 导出完成：{target.name}（{stamp(duration(info))} 秒）"))
        return target

    def _extract_wav_full(self):
        source, out = self._paths()
        info = probe(source)
        if not any(s.get("codec_type") == "audio" for s in info.get("streams", [])): raise ValueError("这个视频没有音轨，无法提取 WAV。")
        self._set_status("正在导出 WAV…"); target = self._wav(source, out); self._set_status("完成")
        self.root.after(0, lambda: messagebox.showinfo("完成", f"已导出：\n{target}"))

class SubtitleSynthPage(ttk.Frame):
    """独立的批量字幕合成功能页。"""

    def __init__(self, parent, app):
        super().__init__(parent, padding=10)
        self.app = app
        self.window = parent.winfo_toplevel()
        self.videos = []
        self.subtitles = []
        self.output_dir = tk.StringVar(master=self, value=app.output.get())
        self.mode = tk.StringVar(master=self, value="硬字幕（烧录进画面）")
        self.font_name = tk.StringVar(master=self, value="")

        columns = ttk.Frame(self)
        columns.pack(fill="both", expand=True)
        columns.columnconfigure(0, weight=1, uniform="files")
        columns.columnconfigure(1, weight=1, uniform="files")
        columns.rowconfigure(0, weight=1)
        self.video_list = self._file_group(columns, "视频文件", self._pick_videos, 0)
        self.subtitle_list = self._file_group(columns, "字幕文件", self._pick_subtitles, 1)

        settings = ttk.LabelFrame(self, text="输出设置", padding=8)
        settings.pack(fill="x", pady=(8, 5))
        row = ttk.Frame(settings); row.pack(fill="x", pady=2)
        ttk.Label(row, text="字幕类型", width=12).pack(side="left")
        mode_box = ttk.Combobox(row, textvariable=self.mode, state="readonly", values=("硬字幕（烧录进画面）", "软字幕（可开关字幕）"), width=26)
        mode_box.pack(side="left")
        mode_box.bind("<<ComboboxSelected>>", self._update_font_state)
        ttk.Label(row, text="软字幕输出为 MP4，目前需要 SRT。", foreground="#56616f").pack(side="left", padx=12)

        row = ttk.Frame(settings); row.pack(fill="x", pady=2)
        ttk.Label(row, text="字体（硬字幕）", width=12).pack(side="left")
        families = sorted(set(tkfont.families(self.window)))
        self.font_box = ttk.Combobox(row, textvariable=self.font_name, values=families, width=30)
        self.font_box.pack(side="left")
        ttk.Label(row, text="留空则使用默认字体。", foreground="#56616f").pack(side="left", padx=12)

        row = ttk.Frame(settings); row.pack(fill="x", pady=2)
        ttk.Label(row, text="输出文件夹", width=12).pack(side="left")
        output_entry = ttk.Entry(row, textvariable=self.output_dir)
        output_entry.pack(side="left", fill="x", expand=True, padx=5)
        output_entry.bind("<FocusOut>", lambda _event: normalize_path_var(self.output_dir), add="+")
        ttk.Button(row, text="浏览…", command=self._pick_output).pack(side="left")

        footer = ttk.Frame(self)
        footer.pack(fill="x", pady=(3, 0))
        self.status = tk.StringVar(master=self, value="就绪")
        ttk.Label(footer, textvariable=self.status, anchor="w").pack(side="left", fill="x", expand=True)
        buttons = ttk.Frame(footer); buttons.pack(side="right")
        self.start_button = ttk.Button(buttons, text="开始合成", command=self._start)
        self.start_button.pack(side="right")
        self._update_font_state()

    def _file_group(self, parent, title, pick, column):
        box = ttk.LabelFrame(parent, text=title, padding=6)
        box.grid(row=0, column=column, sticky="nsew", padx=(0, 6) if column == 0 else (6, 0))
        body = ttk.Frame(box); body.pack(fill="both", expand=True)
        listing = tk.Listbox(body, height=5, selectmode="extended", exportselection=False)
        scroll = ttk.Scrollbar(body, command=listing.yview)
        listing.configure(yscrollcommand=scroll.set)
        listing.pack(side="left", fill="both", expand=True); scroll.pack(side="right", fill="y")
        controls = ttk.Frame(box); controls.pack(fill="x", pady=(4, 0))
        ttk.Button(controls, text="添加…", command=pick).pack(side="left")
        if title.startswith("视频"):
            self.video_box = listing
            files = self.videos
        else:
            self.subtitle_box = listing
            files = self.subtitles
        ttk.Button(controls, text="移除选中", command=lambda: self._remove_selected(listing, files)).pack(side="left", padx=6)
        ttk.Button(controls, text="清空", command=lambda: self._clear_list(listing, files)).pack(side="left")
        ttk.Button(controls, text="上移", command=lambda: self._move_selected(listing, files, -1)).pack(side="right")
        ttk.Button(controls, text="下移", command=lambda: self._move_selected(listing, files, 1)).pack(side="right", padx=6)
        return listing

    @staticmethod
    def _clear_list(listing, files):
        listing.delete(0, "end")
        files.clear()

    @staticmethod
    def _remove_selected(listing, files):
        for index in reversed(listing.curselection()):
            listing.delete(index)
            del files[index]

    @staticmethod
    def _move_selected(listing, files, direction):
        selection = list(listing.curselection())
        if not selection:
            return
        selected = set(selection)
        if direction < 0:
            for index in range(1, len(files)):
                if index in selected and index - 1 not in selected:
                    files[index - 1], files[index] = files[index], files[index - 1]
                    selected.remove(index)
                    selected.add(index - 1)
        else:
            for index in range(len(files) - 2, -1, -1):
                if index in selected and index + 1 not in selected:
                    files[index], files[index + 1] = files[index + 1], files[index]
                    selected.remove(index)
                    selected.add(index + 1)
        listing.delete(0, "end")
        for path in files:
            listing.insert("end", path)
        for index in selected:
            listing.selection_set(index)

    def _pick_videos(self):
        paths = filedialog.askopenfilenames(parent=self.window, filetypes=[("视频文件", " ".join(VIDEO_TYPES)), ("所有文件", "*.*")])
        self._append_paths(self.videos, self.video_box, paths)

    def _pick_subtitles(self):
        paths = filedialog.askopenfilenames(parent=self.window, filetypes=[("字幕文件", "*.srt *.ass *.ssa *.vtt"), ("所有文件", "*.*")])
        self._append_paths(self.subtitles, self.subtitle_box, paths)

    @staticmethod
    def _append_paths(target, listing, paths):
        for path in paths:
            path = normalize_path(path)
            if path not in target:
                target.append(path)
                listing.insert("end", path)

    def _pick_output(self):
        path = filedialog.askdirectory(parent=self.window, initialdir=normalize_path(self.output_dir.get()) or None)
        if path:
            self.output_dir.set(normalize_path(path))

    def _update_font_state(self, _event=None):
        self.font_box.configure(state="readonly" if self.mode.get().startswith("硬字幕") else "disabled")

    @staticmethod
    def _filter_escape(value):
        return str(value).replace("\\", "/").replace(":", "\\:").replace("'", "\\'").replace(",", "\\,").replace("[", "\\[").replace("]", "\\]")

    def _subtitle_filter(self, subtitle_path, font_name):
        escaped = self._filter_escape(Path(subtitle_path).resolve())
        parts = [f"subtitles=filename='{escaped}'"]
        family = font_name.strip()
        if family:
            safe_family = family.replace("'", "\\'").replace(":", "\\:").replace(",", "\\,")
            parts.append(f"force_style='FontName={safe_family}'")
        return ":".join(parts)

    def _next_output(self, folder, stem):
        candidate = folder / f"{stem}_synth.mp4"
        i = 2
        while candidate.exists():
            candidate = folder / f"{stem}_synth_{i}.mp4"
            i += 1
        return candidate

    def _start(self):
        if not self.videos or not self.subtitles:
            messagebox.showerror("字幕合成", "请添加视频和对应字幕文件。", parent=self.window)
            return
        if len(self.videos) != len(self.subtitles):
            messagebox.showerror("字幕合成", f"视频有 {len(self.videos)} 个，字幕有 {len(self.subtitles)} 个；请确保数量一致并按相同顺序配对。", parent=self.window)
            return
        for path in self.videos + self.subtitles:
            if not Path(path).is_file():
                messagebox.showerror("字幕合成", f"找不到文件：\n{path}", parent=self.window)
                return
        if self.mode.get().startswith("软字幕") and any(Path(p).suffix.lower() != ".srt" for p in self.subtitles):
            messagebox.showerror("字幕合成", "软字幕模式目前仅支持 SRT 字幕；ASS/SSA/VTT 请使用硬字幕模式。", parent=self.window)
            return
        output_value = normalize_path(self.output_dir.get())
        self.output_dir.set(output_value)
        output = Path(output_value) if output_value else Path(self.videos[0]).parent
        output.mkdir(parents=True, exist_ok=True)
        self.output_dir.set(str(output))
        hard = self.mode.get().startswith("硬字幕")
        font_name = self.font_name.get().strip()
        videos = list(self.videos)
        subtitles = list(self.subtitles)
        self.start_button.configure(state="disabled")
        self.status.set("准备合成…")
        threading.Thread(target=self._process_all, args=(output, hard, font_name, videos, subtitles), daemon=True).start()

    def _process_all(self, output_dir, hard, font_name, videos, subtitles):
        try:
            if hard:
                filters = run([binary("ffmpeg"), "-hide_banner", "-filters"])
                if filters.returncode or not re.search(r"\bsubtitles\b", filters.stdout + filters.stderr):
                    raise RuntimeError("当前 FFmpeg 不包含字幕渲染组件，无法制作硬字幕。")
            made = []
            for index, (video, subtitle) in enumerate(zip(videos, subtitles), 1):
                self.window.after(0, lambda i=index, n=len(videos): self.status.set(f"正在合成 {i}/{n}…"))
                info = probe(video)
                if not has_video(info):
                    raise RuntimeError(f"文件没有视频流：{video}")
                output = self._next_output(output_dir, Path(video).stem)
                if hard:
                    args = [binary("ffmpeg"), "-hide_banner", "-n", "-i", video, "-vf", self._subtitle_filter(subtitle, font_name), "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(output)]
                else:
                    args = [binary("ffmpeg"), "-hide_banner", "-n", "-i", video, "-i", subtitle, "-map", "0:v:0", "-map", "0:a?", "-map", "1:0", "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text", "-movflags", "+faststart", str(output)]
                result = run(args)
                if result.returncode:
                    raise RuntimeError(f"处理失败：{Path(video).name}\n{result.stderr[-1600:]}")
                result_info = probe(output)
                if not has_video(result_info):
                    output.unlink(missing_ok=True)
                    raise RuntimeError(f"输出文件核验失败：{output.name}")
                if not hard and not any(s.get("codec_type") == "subtitle" for s in result_info.get("streams", [])):
                    output.unlink(missing_ok=True)
                    raise RuntimeError(f"软字幕没有写入输出文件：{output.name}")
                made.append(output)
                self.app.root.after(0, lambda p=output: self.app._log(f"字幕合成完成：{p}"))
            self.window.after(0, lambda: self._finish(made))
        except Exception as exc:
            self.window.after(0, lambda e=str(exc): self._fail(e))

    def _finish(self, made):
        self.start_button.configure(state="normal")
        self.status.set(f"完成，共 {len(made)} 个视频。")
        messagebox.showinfo("字幕合成完成", "\n".join(str(p) for p in made), parent=self.window)

    def _fail(self, error):
        self.start_button.configure(state="normal")
        self.status.set("处理失败")
        messagebox.showerror("字幕合成失败", error, parent=self.window)


def main():
    root = tk.Tk()
    ClipTool(root)
    root.mainloop()


if __name__ == "__main__":
    main()
