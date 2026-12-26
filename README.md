# Course Transcriber · 课程转写

Windows 桌面工具。导入一段课件录像，或采集播放中的声音，生成带时间戳的中文、英文或中英混合文稿。识别使用 faster-whisper small，在本机 CPU 上运行。

## 快速开始

使用 Windows 11 x64、Python 3.12（含 Tkinter）。在本目录打开 PowerShell，运行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe course.py
```

第一次识别会从 Hugging Face 下载 Systran/faster-whisper-small。默认缓存位于用户目录下的 .cache/course-transcriber。可用环境变量 COURSE_MODEL_CACHE 指定缓存根目录。缓存完整后，可设置 COURSE_OFFLINE=1 禁止模型下载。

1. 先用一段自己有权处理的短视频试跑。选语言，填写课名或补充专业词汇。
2. 选择输出位置并导入文件，等待识别结束。默认输出到桌面下的「课程转写稿」。
3. 用「文稿.md」复习，用「字幕.srt」对照视频。另有「文稿.txt」。公式、人名和数字请回听核对。

## 直播和指定应用

系统声音会包含默认播放设备上的通知及其他应用声音。请先取得录制许可。指定应用模式需要在 Visual Studio 2022 的 x64 Native Tools Command Prompt 下进入此目录，运行 build_audio.cmd。需要 C++ 桌面开发工具及支持进程回环采集的 Windows SDK。生成 app_audio.exe 后重启程序，刷新列表并选择目标应用。仅导入文件无需编译。

音频分段和转写结果可能包含私人信息，请勿提交到公开仓库。模型权重、录音和编译产物均未随源码发布。

## 验证

在虚拟环境中运行 python -m unittest -v，检查字幕时间进位、文件名清理和音频分块。测试无需采集真实声音。

## 依赖

识别使用 [faster-whisper](https://github.com/SYSTRAN/faster-whisper)，音视频解码使用 [PyAV](https://github.com/PyAV-Org/PyAV)，系统声音采集使用 [SoundCard](https://github.com/bastibe/SoundCard)。各依赖和模型遵循各自的许可条款。
