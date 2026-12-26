# Course Transcriber · 课程转写

Windows 桌面工具。导入一段课件录像，或采集播放中的声音，生成带时间戳的中文、英文或中英混合文稿。识别使用 faster-whisper small，在本机 CPU 上运行。

## 下载 Windows 版

**[下载 CourseTranscriber v1.5.0 · Windows x64 单文件版（96.4 MiB）](https://github.com/NorthstarOvO/course-transcriber/releases/download/v1.5.0/CourseTranscriber-v1.5.0-win-x64.exe)**　·　[版本说明与校验文件](https://github.com/NorthstarOvO/course-transcriber/releases/tag/v1.5.0)

推荐 Windows 11 x64。无需安装 Python、Visual Studio 或单独编译音频组件。程序未签名，请核对下载来源与校验值。

1. 点击上方下载链接。也可以打开版本页，在 **Assets** 中选择以 **win-x64.exe** 结尾的文件。Source code 是开发用源码包。
2. 将 EXE 放入可长期保留的文件夹，双击运行。程序会先解包到临时目录，首次打开可能需要等待数秒。
3. 第一次转写需要联网从 Hugging Face 下载约 484 MB 的识别模型。下载完成前请保持程序运行。之后同一用户可以复用缓存，语音识别在本地完成。
4. 点击 **保存位置…** 选择有写入权限的目录。选好语言，点击 **导入音视频**，先试一小段有权处理的 MP4 或 WAV。
5. 看到「已保存」后，点击 **打开文稿目录**。用文稿搜索关键词，用字幕在播放器里对照时间。读音相近的术语、数字和公式请回听核实。

![课程转写主界面，演示英文音频转写完成后的时间戳与两条字幕](docs/interface.png)

图中使用合成英文语音。课名和补词可留空，遇到专业词汇可用逗号分隔填写。

### 直播或回放

播放课程后点击 **刷新应用**，在「直播音源」里选择播放器，再点击 **开始直播 / 回放**。结束时点 **停止并保存**。选「全部系统声音」会同时收录其他应用及通知声，请先确认录制许可。暂停期间不计入字幕时间。

| 输出 | 用途 |
| --- | --- |
| 文稿.md、文稿.txt | 按时间戳检索和校对 |
| 字幕.srt | 给视频外挂字幕 |
| 音频目录 | 回听原声，核对识别结果 |

### 常见问题

- **下载模型失败**　检查能否访问 [模型页面](https://huggingface.co/Systran/faster-whisper-small)，以及用户目录的剩余空间。首次下载可能需要数分钟，文件大小暂时不变也可能仍在下载。网络恢复后重新导入即可。
- **没有识别到声音**　确认播放设备和直播音源，重启播放器后需要刷新应用列表。导入本地文件不依赖播放音量。
- **如何卸载**　退出程序后移除 EXE 即可。模型缓存和已保存的文稿、音频独立保留。
- **如何校验**　在下载目录打开 PowerShell，运行以下命令，将结果与同一版本的 SHA256SUMS.txt 比较。若不一致请勿运行。

```powershell
Get-FileHash .\CourseTranscriber-v1.5.0-win-x64.exe -Algorithm SHA256
```

### 离线电脑如何准备模型

在一台能联网的 Windows 电脑上先成功转写一段短音频。按 Win + R，输入 `%USERPROFILE%\.cache\course-transcriber`，将其中整个 `models--Systran--faster-whisper-small` 文件夹复制到离线电脑的同一缓存位置。保留 refs、snapshots 和 blobs（如有）的层级，确保复制的是实际文件而非失效链接。随后在 EXE 所在目录打开 PowerShell，运行以下两行。

```powershell
$env:COURSE_OFFLINE = "1"
.\CourseTranscriber-v1.5.0-win-x64.exe
```

这只会影响当前终端启动的程序。模型缓存与软件分开保存，更新 EXE 时可以继续使用。

## 从源码运行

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

### 从源码编译指定应用采集组件

系统声音会包含默认播放设备上的通知及其他应用声音。请先取得录制许可。指定应用模式需要在 Visual Studio 2022 的 x64 Native Tools Command Prompt 下进入此目录，运行 build_audio.cmd。需要 C++ 桌面开发工具及支持进程回环采集的 Windows SDK。生成 app_audio.exe 后重启程序，刷新列表并选择目标应用。仅导入文件无需编译。

音频分段和转写结果可能包含私人信息，请勿提交到公开仓库。模型权重、录音和编译产物均未随源码发布。

### 打包 EXE

在已激活的独立虚拟环境中安装上述依赖及 PyInstaller 6.22.3。在 x64 Native Tools 命令提示符运行 package.cmd，输出为 dist/CourseTranscriber.exe。请使用干净的虚拟环境，打包会收集依赖的许可声明。

## 验证

在虚拟环境中运行 python -m unittest -v，检查字幕时间进位、文件名清理和音频分块。测试无需采集真实声音。

## 依赖

识别使用 [faster-whisper](https://github.com/SYSTRAN/faster-whisper)，音视频解码使用 [PyAV](https://github.com/PyAV-Org/PyAV)，系统声音采集使用 [SoundCard](https://github.com/bastibe/SoundCard)。各依赖和模型遵循各自的许可条款。
