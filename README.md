# 剪辑助手

[![Vibe Coding](https://img.shields.io/badge/Vibe%20Coding-Project-2563eb)](https://github.com/topics/vibe-coding)

剪辑助手是一个本地运行的 Windows 视频工具，使用 Python 标准库、Tkinter 和 FFmpeg/FFprobe。界面按独立功能页组织，按 SRT 剪切、按时间裁剪、提取 WAV 和字幕合成互不干扰。

摸鱼时只能看文字版广播和直播，看到好玩的片段，就用这个工具按 SRT 时间轴快速切割、裁剪和提取音频，随后去精翻并投稿。它是自动化内容工作流的一部分，完整流程为：**听译机翻 → 此工具剪辑片段 → AI 翻译 → 人工校对并上传**，帮助从长篇文字记录中快速定位高光片段、整理素材，完成从发现内容到二次投稿的顺畅衔接。

![剪辑助手界面预览](docs/preview.svg)

## 下载

[下载单文件版 ClipTool-1.0.0.exe](https://github.com/suzyvan/clip-tool/releases/download/v1.0.0/ClipTool-1.0.0.exe)

## 功能

- 按 SRT 字幕时间顺序切成独立视频，每段单独重新编码并核验时长。
- 可选将切片顺序拼接为一个视频。
- 输入 `MM:SS` 或 `HH:MM:SS`，对视频进行精确重编码裁剪。
- 从常见视频格式提取完整音轨为 WAV。
- 支持 16 位或 24 位 PCM，并可选择保留原采样率或指定采样率。
- 批量将视频与字幕配对，输出烧录画面的硬字幕或可开关的软字幕。

## 测试

源码功能已按成熟工具的标准完成测试；发布文件为无需安装的单文件可执行程序。

## 说明

FFmpeg 和 FFprobe 属于各自的权利人。分发打包程序时请一并保留其许可证和说明文件。
