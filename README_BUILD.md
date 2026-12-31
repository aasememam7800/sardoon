# Building Sardoon as a standalone exe (Windows 10/11 64-bit)

## What the build machine needs
- Python 3.11 (64-bit) from python.org.
- Optional: NSIS (makensis), so it produces an installer file `Mihbar_Setup_vX.exe`. Without it you get a `dist\Mihbar` folder.
- Internet (to download the libraries and ffmpeg the first time).

## The steps
1. Unzip everything into an empty folder.
2. Double-click `build_exe.bat`. It does: venv, install `requirements.txt`, download ffmpeg/ffprobe into `build\tools`, run the tests, PyInstaller, and then NSIS if it is there.
3. The result: `dist\Mihbar\Mihbar.exe` and `dist\Mihbar_Setup_v<version>.exe`.

## Important before you distribute
- **You must try it on a clean Windows machine with no Python**: open the program, transcribe a short video, try translation and exporting PDF/Word, and the extras button (demucs).
- **Sign the files** (signtool), or SmartScreen shows a warning.
- ffmpeg (the gyan.dev essentials build) is GPL: check its distribution terms together with the exe.
- The versions in `requirements.txt` are the latest on PyPI when this was written; they have not been tried together on Windows.
- The first transcription downloads a whisper model from the internet (it is not inside the exe).

## The new interface (PySide6) - trial
- Run from the code: `python subflow_qt_main.py` (needs `pip install -r requirements.txt`).
- Trial exe: `build_qt_exe.bat` (after running `build_exe.bat` once). The result is `dist\Sardoon\Sardoon.exe`.
- **It has not been tried on Windows.** The stable copy is still Tk (`Mihbar.exe`). The details are in `DECISIONS.md`.

## Running the tests locally (Linux / Bash)
The runner refuses any Python that is not 3.11, because that is what Windows CI runs on. The script
`tools/py311.sh` builds the environment once and prints the interpreter path, and after that every run
uses the same path without installing again. It needs `uv` installed.

```bash
PY=$(tools/py311.sh)
QT_QPA_PLATFORM=offscreen "$PY" tools/run_tests.py
```

To test specific files, add their paths at the end of the command. The environment is stored in
`~/.cache/subflow-py311`, not in `/tmp`, so it stays after a restart.
That run is local and is not a substitute for testing on Windows or for the FFmpeg build CI pins.

### Folder watch (Qt)

**This module is frozen in this build and is not wired into it.** `subflow_qt/frozen.py` declares `folder_watch`, `frozen.enabled("folder_watch")` is false, and `subflow_qt/window.py` adds the watch panel, its tray entry and its App-menu entry only inside that check - so there is no folder-watch control in the interface. The paragraphs below document the module for whoever opens the code. They are not a description of what this build does, and the frozen line is why: a developer who reads them and then hunts for the control should find this sentence instead of a mystery.

On **Transcribe**, choose a folder under **Folder watch**, wait for **Watching**, then drop supported audio or video files directly into it. Files already present at the first successful scan after enabling the watch (or relaunching Sardoon) are ignored, and subfolders aren't scanned. The selected folder and polling interval are remembered. Jobs use the current Transcribe options, including any automatic translation and burn settings, but do not open the output folder or consume the manual queue.

The watch polls every 5 seconds by default. **Check folder every** also offers 2, 10, 30, or 60 seconds. For a network share, start at 30 seconds or longer. Polling does not depend on SMB change notifications, but SMB and Windows removal/reconnect still need acceptance testing. A file must be non-empty, unchanged in size and modification time for at least 10 seconds across at least three checks, and readable immediately before conversion. Slow polling adds to that wait. A writer that pauses longer than the settling window can still fool a metadata check. For large or intermittent transfers, copy under a temporary extension (for example `episode.mp4.part`), then rename to the final media filename once complete.

Closing the window while the watch is set keeps Sardoon in the system tray. Use **Open Sardoon** to restore it, or **Quit Sardoon** to stop. When no system tray is available, leave the window open. This is not a login service: it does not watch while Sardoon is quit. **Watch activity** in the Transcribe card, App menu, or tray records each detected media arrival, including failures, partial results, cancellation, and interruptions. After an interruption, check Output before retrying. Use the manual queue to retry a file already present. **Stop watch** stops new and waiting work but does not cancel a conversion already in progress.
