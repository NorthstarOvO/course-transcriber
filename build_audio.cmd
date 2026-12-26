@echo off
cd /d "%~dp0"
cl /nologo /std:c++17 /EHsc /O2 /MT /utf-8 app_audio.cpp /link ole32.lib mmdevapi.lib user32.lib
