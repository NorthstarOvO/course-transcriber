@echo off
setlocal
cd /d "%~dp0"
call build_audio.cmd || exit /b 1
python notices.py || exit /b 1
python -m PyInstaller --noconfirm --clean --onefile --windowed --name CourseTranscriber --add-binary "app_audio.exe;." --collect-all faster_whisper --collect-data soundcard --collect-all huggingface_hub --collect-binaries ctranslate2 --collect-binaries onnxruntime --collect-all av --copy-metadata tqdm --copy-metadata huggingface-hub --exclude-module playwright --exclude-module torch --exclude-module tensorflow --exclude-module matplotlib --add-data "licenses;licenses" launcher.py
