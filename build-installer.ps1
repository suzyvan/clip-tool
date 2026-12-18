# 剪辑助手

剪辑助手是一个本地运行的 Windows 视频工具，使用 Python 标准库、Tkinter 和 FFmpeg/FFprobe。

摸鱼时只能看文字版广播和直播，看到好玩的片段，就用这个工具按 SRT 时间轴快速切割、裁剪和提取音频，随后去精翻并投稿。它是自动化内容工作流的一部分，完整流程为：**听译机翻 → 此工具剪辑片段 → AI 翻译 → 人工校对并上传**，帮助从长篇文字记录中快速定位高光片段、整理素材，完成从发现内容到二次投稿的顺畅衔接。

![剪辑助手界面预览](docs/preview.svg)

## 下载安装包

[下载剪辑助手 v1.0.0 安装程序](https://github.com/suzyvan/clip-tool/releases/download/v1.0.0/ClipTool-Setup-1.0.0.exe)

## 功能

- 按 SRT 字幕时间顺序切成独立视频，每段单独重新编码并核验时长。
- 可选将切片顺序拼接为一个视频。
- 输入 `MM:SS` 或 `HH:MM:SS`，对视频进行精确重编码裁剪。
- 从常见视频格式提取完整音轨或指定时间范围的 WAV。
- 支持 16 位或 24 位 PCM，并可选择保留原采样率或指定采样率。

## 运行源码

环境要求：

- Windows 10/11
- Python 3.14
- FFmpeg 和 FFprobe 已加入 `PATH`

```powershell
python clip_tool.py
```

## 打包 Windows 版本

安装 PyInstaller：

```powershell
python -m pip install -r requirements-dev.txt
```

准备 `ffmpeg.exe` 和 `ffprobe.exe`，然后执行：

```powershell
.\build.ps1 -FfmpegDir "C:\path\to\ffmpeg\bin"
```

生成的程序位于 `dist\ClipTool\ClipTool.exe`。

生成安装程序：

```powershell
.\build-installer.ps1 -Iscc "C:\Program Files\Inno Setup 7\ISCC.exe"
```

生成的安装包位于 `dist\installer\ClipTool-Setup-1.0.0.exe`。

## 测试

```powershell
python -m unittest discover -v
```

## 说明

FFmpeg 和 FFprobe 属于各自的权利人。分发打包程序时请一并保留其许可证和说明文件。
