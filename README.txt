Sardoon - video cleanup (speech transcription and subtitle burn-in)
=====================================================================

Sardoon 4 interface (trial)
---------------------------
The same program and the same engine, with a second interface built on Qt. The
shortcut on the desktop opens the old (Tk) interface exactly as it was, and
nothing in it has changed.

- To try the new interface: run Sardoon.bat. It needs this once only:
      py -3.11 -m pip install PySide6==6.12.1
- The program's number is one number everywhere: the status bar, the window
  title, the package and the new interface. The engine's number is shown on its
  own beside it. The number is not written in this file; the program is what
  says it.
- The new interface has every page: transcription, translation, burning
  subtitles, export (srt/txt/VTT/ASS/Word/PDF), the subtitle editor, separating
  the music, the check, the log, the settings.
- Both work in the same work folder: the same settings, the same models and the
  same results. Do not run both at once; whichever opens second says a copy is
  already open and closes.

How to run it (the portable copy)
---------------------------------
This is a portable copy: it has no Setup exe and no setup.bat, and it copies
nothing onto the system.
1. Unzip the zip into an empty folder (not from inside the zip itself).
2. Double-click Sardoon.bat.
3. First time only: if it says PySide6 is missing, type the line it gives you:
      py -3.11 -m pip install PySide6==6.12.1
   and then run Sardoon.bat again.
4. If Python 3.11 is not installed at all, download it from python.org first.

What installs itself and what you do by hand
--------------------------------------------
- Nothing installs itself in the portable copy, and no files are put anywhere
  else.
- PySide6: once, with the pip line above, and only for the new interface. The
  old interface does not need it.
- ffmpeg: if it is missing, the "check" page inside the program tells you and
  downloads it from there.
- There is no Setup exe in this zip. The portable copy runs straight from the
  folder with no installation, and that is the simplest way today.

Right-click on any file
-----------------------
- After installing with setup.bat (the installed copy, not the portable zip),
  right-clicking any file offers "Extract with Sardoon". The file is added to
  the program and transcription starts at once, without opening the program and
  looking for it.
- Choose several files at the same time: they are all added at once.
- If the program is running (even with the window closed), the file goes to the
  running copy and its window comes up; a second copy is not opened.
- A type the program does not work on (like zip or exe) is said in the message,
  not passed over in silence.
- On Windows 11 that entry is under "Show more options" (or Shift+F10), not in
  the new short menu; that needs a packaged copy and is not built yet.
- The entry is removed with the program when you uninstall it.

The portable copy that runs from the folder with no setup has no entry of its
own. Register it once from the program folder:
      py -3.11 explorer_menu.py --register-shell
and remove it with:
      py -3.11 explorer_menu.py --unregister-shell

If Python, ffmpeg and the libraries are already there, the program opens in
seconds with no question at all.

New after 4.0.0 (not released yet)
----------------------------------
- Translation: the translation direction is now one place, and that place is
  the template. Before, there was a second direction saved for the translation
  page on its own and not tied to the template, so the two could disagree
  inside the same settings file (the template "auto to Arabic" and the settings
  "Arabic to English").
- The translation page takes the pair from the template. If the template's
  source is "auto", the page takes the first language in its list that is not
  the target: "auto to Arabic" opens "English to Arabic".
- What is saved from the translation page is the engine only. The pair is not
  saved: if you change it, it applies to this run, and next time the page goes
  back to the template's pair.
- What someone may notice after upgrading: if you had changed the pair on the
  translation page before, the old choice is removed with the old keys and
  without a message, and the page goes back to the template's pair. Want a
  direction to stay? Change it in the template card.

New in 4.0.0
------------
- A completely new interface on Qt on the same engine: transcription,
  translation, burning subtitles, export, the subtitle editor, separating the
  music, the check, the log, the settings.
- Splitting a long line now reaches the burn for real: a long line goes down as
  two lines inside the frame in Arabic and English, not one line cut.
- The burn no longer deletes the work files beside it (the separated audio and
  the clean video).
- The lock between the two copies is fixed: it does not open two copies on the
  same session, and if an old copy crashed the lock is taken by the next one
  instead of the door being shut on it.
- The editor aligns every line by its own language, and saves srt beside the
  ass file instead of writing over it.
- The check page shows the transcription models and the translation models,
  each on its own line.
- Export: line numbers in PDF come out "1)" correctly now, and the time box in
  Word is not split.

New in v3.4.36
--------------
- "Position: top" in the burn really puts the subtitle at the top now. Before,
  it came out in the middle of the frame on the left, and that covered the
  picture.
- Google auto-translation now stops and says why when the connection drops,
  instead of retrying on every line (it could sit there for hours). And the
  cancel button now stops it.
- If you press burn while another file is still being transcribed, the work no
  longer erases itself from under itself.
- The version number in the files is one number now, and the installer file
  names in this document are right.

New in v3.4.34
--------------
- The end-of-run message now describes what actually happened: if a video in
  the batch was burned, it does not say "no mp4".
- If the burn is switched off in the settings, the message does not put the
  blame on the audio.
- If burning the subtitles failed, the closing message says so instead of just
  "the files are ready".

New in v3.4.33
--------------
- An audio file that carries cover art is treated as audio, not as video, so it
  no longer produces an empty mp4.
- The last message on screen says why there is no mp4 when the input is audio.
- If ffprobe exits with an error, the decision falls back to the extension
  instead of counting as "no video".
- Neutral text on the audio path: "taking the audio from the file", "drop the
  file here", "choose a file".

New in v3.4.32
--------------
- When the burn is skipped for an audio file there is now a message on screen
  that says so, not only a line in the log.
- The decision comes from the file's contents now: if the file carries a video
  stream inside it is treated as video even if it is named .wav or .mp3, and if
  there is no video stream the burn and the clean-video step are skipped.
- The burn button refuses any file with no video in it instead of producing an
  mp4 with no burned subtitles.
- Clearer messages: "there is no speech in this file" and "this file is not a
  sound media file, or it is damaged".

New in v3.4.31
--------------
- New: the program accepts audio files on their own now (mp3, wav, m4a, aac,
  flac, ogg, opus, wma) and does transcription, translation, srt and txt on
  them like video.
- When the input is audio: the "clean video" step and the burn are skipped, and
  the log says so. The video path did not change at all.

New in v3.4.30
--------------
- Important fix: after transcription the program failed in one step (an
  attribute that did not exist), so the automatic mode (translate + burn)
  stopped at the subtitle file. Fixed.
- Added: a permanent check in check_release that catches any attribute that is
  read and not defined on the class, so this defect does not come back.

New in v3.4.29
--------------
- Important fix: the "the program is running" check in the installer was
  inverted, so it refused the installation while the program was not running at
  all. It asks once now and stops only when it finds a copy that really is
  running.

New in v3.4.28
--------------
- Fix: the file names in the installation steps follow the current version
  number now (they were still 3.4.26).
- Fix: if the package was built but did not reach the desktop, the build
  returns a failure code instead of saying fine.
- Fix: installing the package now cleans the old source copy's shortcuts out of
  the Start menu.
- Fix: the launcher deletes the old error file from the old place as well, so
  there are no phantom failures.
- Fix: the installer knows when the source copy is running (pythonw +
  video_clean.py) and tells you to close it.

New in v3.4.27
--------------
- Fix: if the package (the exe copy) stopped while opening, a dialog with the
  reason appears now, and the reason is written to
  %LOCALAPPDATA%\SubFlow\logs\startup-error.txt instead of inside the program
  folder.
- Fix: building the package fails loudly when a library is missing now, instead
  of producing an incomplete package that fails at the first transcription.
- Fix: installing the package over the ordinary copy (or the other way round)
  removes the other copy's files now, so there is no mixture.
- Fix: the installer tells you to close the program if it is running, instead
  of throwing an error in the middle of the installation.
- Fix: the "libraries" button does not appear in the package copy (it opened an
  empty tab).
- Fix: the numpy pin is gone, because no code uses it directly and the 2026
  libraries are built on numpy 2.

New in v3.4.26
--------------
- Fix: the "libraries" button and the "fix what is missing" button work again
  in every case (success, failure, and a window that did not open).
- Fix: the installation steps in this file cover the Setup exe and the zip now,
  and say exactly what installs itself and what you do by hand.

New in v3.4.25
--------------
- Fix: the question "delete the models, settings and logs?" takes y = delete and
  n = keep now, exactly as the question is written.
- Fix: if the program stopped after it opened, the launcher shows the reason it
  stopped in a message (it never appeared at all in 3.4.24).
- Fix: the launcher treats the Python launcher's exit codes (100, 106 and 107)
  as "it never started" now, like the rest.
- Fix: the "libraries" button is disabled during the tools installation too,
  not only the "fix what is missing" button.
- Fix: the kit check refuses any folder that is not the kit itself, so it does
  not pass while it is checking something else.

New in v3.4.24
--------------
- Fix: the "fix what is missing" button works (it used to fall into an internal
  error while the installation window opened).
- Fix: the launcher tries the registered Python path, the install folders and
  pythonw before pyw, so the English pyw dialog comes up last of all.
- Fix: the package installer deletes the old shortcuts like the ordinary
  installer does.
- Fix: the start failure message comes once (it used to appear twice).
- Fix: setup.bat copies README.txt, and the uninstaller asks before deleting the
  data.

New in v3.4.23
--------------
- Fix: if the program stopped after it opened, the launcher shows the reason
  once instead of opening it four times and saying "Python is not there".
- Fix: the "fix what is missing" button stays usable after the installation
  window: the button releases itself as soon as the window closes.
- Fix: the uninstaller deletes itself last, cleans the registry before any
  failure check, and the models, settings and logs are removed only if you
  answered y (and its question takes y = delete and n = keep now).

New in v3.4.22
--------------
- Fix: the uninstaller no longer deletes the whole folder in one blow: it
  deletes the program's files one at a time, and asks on its own about the
  models, settings and logs.
- Fix: "fix what is missing" installs the required packages only now, not the
  optional ones (demucs was pulling torch at about 2.5 GB).
- Fix: if ffmpeg is missing, "fix what is missing" opens a visible window that
  installs it while you watch the progress.
- Fix: the installer deletes the old shortcuts that point at an old copy.

New in v3.4.21
--------------
- Fix: the "check" tab counts ffmpeg as a real gap now (it used to say everything
  was fine while it was missing).
- Fix: separating the music is optional in the check tab now, not a red gap that
  asks for torch to be installed.
- Fix: with ffmpeg missing, the "fix what is missing" button opens a visible
  window that installs ffmpeg and the libraries while you see the progress and
  the permission request.
- Fix: the libraries page in the exe copy has its buttons disabled with the
  reason written beside them (pip inside the package breaks the run).
- Fix: the "fix the console window" shortcut writes the shortcut path right now
  even when the user name has a space in it.
- Fix: the installation description says exactly what gets installed: the
  libraries from the installer, and ffmpeg from setup.bat or from "fix what is
  missing".

New in v3.4.20
--------------
- Fix: the uninstaller does not delete a folder called SubFlow on your desktop.
- Fix: the ordinary copy's installer installs the libraries only now, and does
  not run winget inside it (ffmpeg has its own way).
- Fix: if winget installed ffmpeg but the PATH is still the old one, the program
  says "it downloaded, close and open" instead of saying it failed.
- Fix: the check tab shows demucs as optional, like ffsubsync.
- Fix: building the kit verifies ffmpeg before the installer even in
  --installer-only mode, and the version comparison is numeric now.

New in v3.4.19
--------------
- Fix: the build kit copied the package installer to the desktop with an old
  value for the variable, so the installer was not copied at all and the last
  message said two. Fixed with clear paths instead of blocks.
- Fix: the version number in BUILD.bat is read the way cmd understands it
  (findstr) instead of Python commands with nested brackets.
- Fix: the ordinary copy's installer runs bootstrap.py after copying the files,
  so the libraries and ffmpeg are prepared by the installer itself instead of
  the first run saying "ffmpeg is not in PATH".
- Fix: the package installer does not delete settings.json unless you chose to
  delete your files, and it removes its own app.ico.
- Fix: setup.bat does not delete a folder called SubFlow on your desktop; it
  removes only its own shortcut and its own Start menu folder.
- Fix: the "sync with the video" button in the package is disabled with a note
  beside it saying it is not available, instead of failing and telling you to
  install ffsubsync with no Python.
- Fix: the check tab no longer counts demucs as missing in the package (it is
  not part of it by choice).
- Fix: bootstrap makes sure Python 3.11 works before it tries to install it, and
  it no longer installs customtkinter or demucs.
- Fix: text with an ffmpeg path in the README carried wrong control bytes;
  fixed.
- Fix: ffmpeg downloads from version 9.1 exactly, and if the download fails it
  waits 18 seconds and tries again.

New in v3.4.18
--------------
- Important fix in the build kit: the version number was read before Python was
  found, so it came out empty and the build stopped. It is read after Python is
  found now, and the kit makes sure itself that the version number is one number
  in every file.
- The kit ships the installation files under fixed names (SubFlow.nsi and
  SubFlow_bundle.nsi) now, and the build refers to them through variables, so it
  cannot ask for a file that is not there.
- ffmpeg downloads from a fixed version (9.1) and the build checks its size and
  its fingerprint (sha256) before it goes on, and tries a second time if the
  download failed.
- setup.bat and check-tools.bat: the Python path and its arguments are separate
  now, so both "py -3.11" and a path with a space in it (like C:\Program Files)
  work.
- Package installer: the uninstaller does not delete settings.json or the data
  folder if you chose to keep them.
- The package ships without torch and demucs now (about 900 MB saved), and the
  "separate the music" button is disabled and says why instead of failing.
- The "check" tab relies on the same "the model is already downloaded" test the
  rest of the program uses.
- The tools check no longer says "Python is not there" while it is running on
  Python 3.11 itself.
- The "sync with the video" button inside the package uses the internal work
  mode now instead of opening a second window.

New in v3.4.17
--------------
- Fix: detecting a downloaded model makes sure the model file itself is there,
  not only the folder, so a cancelled download does not count as complete.
- Fix: the program does not write an internal key into settings.json, and writes
  settings only if it is the copy that is really running.
- Fix: the "run on" box is wider so the longest name shows in full.

New in v3.4.16
--------------
- Fix: the program finds the large model in the cache (the folder is named
  large-v3, not large).
- Fix: the "run on" choice really falls back to the processor when the value is
  not known, and resets the box.
- Fix: the "Settings" line in the log shows the values that were read and the
  final values now.
- Fix: if settings.json carries a BOM or is not valid JSON, the program reads it
  right or falls back to the default without falling over.
- Fix: if another copy of the program is running, the copy that closes exits
  before any save, so it does not write its settings over the other one's.
- Clearer naming: "graphics card" is "graphics card (CUDA)" now, so it is clear
  it is for NVIDIA.

New in v3.4.15
--------------
- The pre-start check counts the model's size only if it has not downloaded yet
  (not every time), and the details say that the first download cannot be
  cancelled.

New in v3.4.14
--------------
- A third quality choice: "the most accurate, very slow (large model)". It is
  about 2.9 GB and downloads the first time, on the processor it is slower than
  the video is long, and it is the most accurate in Arabic. The default is still
  small as it was.
- A new choice beside the quality: "run on" - automatic / processor / graphics
  card.
  - Processor: exactly as it was.
  - Automatic: it tries an NVIDIA card if there is one, and if there is none or
    there is a problem it falls back to the processor on its own with no error
    message.
  - Graphics card: needs an NVIDIA card with CUDA 12 and cuDNN. Your current
    machine is a processor with a Radeon integrated card, so there is no NVIDIA
    card, and this choice will fall back to the processor and tell you so.
- The pre-start check counts the model's size as well now, so it does not tell
  you the space is enough and then the download fails.
- Fix: if the transcription tab stopped in the middle, the buttons and the bar
  do not stay hung now, and the error message appears.
- Fix: the AVX message appears only if the processor really does not support AVX
  now. If the problem is a missing Windows component (Visual C++) a message says
  so.
- Fix: the subtitle editor opens srt files in UTF-16 or ANSI encoding now, and
  ass files.

New in v3.4.13
--------------
- Fix: the ass file's colour, splitting long lines, the shortcuts are in the
  visible tab only now, and the subtitle editor opens UTF-16 and ass.

New in v3.2.1
-------------
- The card and field borders are clearer (they were 1.4:1 and are 2.1:1 for the
  card and 2.1:1 for the field, hover 3.0:1, focus 6.5:1).

New in v3.2.0
-------------
- Every tab is split into cards: each group has a frame and a small title above
  it, so it is clear where everything is.
- Three colour levels in dark mode: the program background, the card, and the
  field inside the card. The borders are clearer.
- The selected tab is in the teal colour with a line under it now, not a filled
  box.
- Field borders show on hover and on typing (the teal colour).
- The video drop area shows as a field inside the card.
- Still to do: the dotted focus frame on the tab name, and switching draws the
  new page before it finishes.

New in v3.1.1
-------------
- Fix: the dotted focus frame was drawn on the selected tab's name and looked
  like a strike through the letters. Removed altogether.
- Fix: switching between tabs draws the new page completely before the switch
  finishes, so there is no moment with an empty page.
- All six tabs are built once at opening, and switching between them shows a
  page that is ready rather than building it again.

New in v3.1.0
-------------
- Dark mode is closer to black and easier on the eye: background #0b0b0c,
  surface #151517, text #e6e1de (not pure white), secondary text #a8a2a3.
- The font is bigger: 11 to 13, 12 to 14, 13 to 15, 16 to 19, 19 to 23, 24 to
  29, and the row, button, field and tab bar heights grew with it.
- The inner icons are bigger: the checkbox 18px, and the combobox and spinbox
  arrows 14px.
- Secondary buttons have a clear 1px border now, and the field and combobox
  borders are clearer.
- Any tab longer than the screen scrolls on its own now instead of being cut,
  and the bar appears only when it needs to.
- Fix: the selected tab's text was cut at the bottom.

New in v3.0.4
-------------
- The interface layer is rebuilt on the standard tkinter/ttk: no CustomTkinter
  at all.
- Every element with its colour and font at creation time, and a full dark
  theme.
- The tabs are six as they were, and ttk.Notebook is what manages the showing.
- Tahoma for the interface, and the titles in Bold.
- Drag and drop works on a tkinterdnd2 window when it is there.

New in v2.2.3
-------------
- Fix: the program could refuse to open if an old process held the lock with no
  window. The lock is checked now: if the old copy's window is there it is
  brought to the front, and if it is not there the lock is released and the new
  one takes its place.
- The window appears whatever happens: a safety timer shows it if the build was
  late, and any error appears inside the program instead of preventing it from
  opening.
- The program makes sure it really exited when the window closes.

New in v2.2.2
-------------
- The flicker fix: all six tabs are built once before the window appears
  (withdraw then deiconify), and switching is raising a page only now: zero new
  elements, and under 10 ms.
- The tab bar updates after the page appears, not before it.
- The "video tools" tab is deleted altogether.

New in v2.2.1
-------------
- Fix: the tab content was placed at a small size in the top-left corner on
  Windows, so the tabs looked empty. The pages take the full size of the tab
  area now, and the placing waits until the window takes its real size.
- Built-in diagnosis: if a tab failed to build, red text appears inside it
  instead of it staying empty, and the log writes the Python version, the tk
  version, the screen size and the actual font, and a line per tab with its size
  and how many elements it has.

New in v2.2.0
-------------
- A new "video tools" tab: format conversion (mp4/webm/mkv/avi and audio
  mp3/wav/m4a/ogg), compression, and trimming - with a progress bar and cancel.
- Exporting subtitles in more formats from the "subtitle editor" tab: VTT, ASS,
  Word (docx) and PDF, beside srt/txt.
- The "remove background noise" choice in the transcription tab (off by default)
  runs highpass + afftdn before transcription.
- Moving between tabs needs no redrawing at all now, and the first page draws
  completely from the first moment.

New in v2.1.7
-------------
- Moving between tabs needs no redrawing now: the pages are built once and
  stacked on each other, and switching is raising and lowering only (it used to
  take apart and mount all the pages with every press). The state stays as it
  was.
- Saving the last tab is delayed by 800 ms now, not a file write with every
  press.
- The subtitle table is dark in night mode and light in light mode, with the
  table header and the scrollbar.

New in v2.1.6
-------------
- Two rows wider than the window are split: the three Subtitle Edit buttons in
  transcription (1043 px), and the three open buttons in the burn (1016 px) -
  each is two lines now.

New in v2.1.5
-------------
- The ffmpeg path in the check tab is shortened (C:\...\bin\ffmpeg.exe) and the
  full path is in a tooltip on hover.
- A 14 pixel margin for every row, and 12 for the tab bar.
- The window width is capped at 1060 px whatever the content is (it used to
  take a saved width larger than that from old settings).

New in v2.1.4
-------------
- Fix for Arabic text being cut: every title's width is computed with its real
  font size (it used to be computed at size 12 for everything, so a 20pt title
  was cut).
- A 10 pixel margin on every row that fills the width, so no text is stuck to
  the window edge in Arabic or English.
- The drop box went back to its natural height (it had become a thin strip
  because the height is in pixels, not lines).
- The transcription tab fits on a 768 pixel high screen now without any element
  being crowded.
- After downloading the interface library, the program reloads the interface in
  the same run, and if that fails it restarts itself on its own.

New in v2.1.3
-------------
- The shortcut opens the program with pythonw.exe (with no black command
  window), and finding Python is from the registry, then py, then where, then
  the usual paths.
- If Python is not installed: the installer says so clearly and does not make a
  shortcut, instead of opening a console.
- If the interface library is not there, the program asks to download it with a
  clear message and a retry button, and does not open with an old interface in
  silence.
- run.bat is a fallback only now, and its first line says so.

New in v2.1.2
-------------
- Better colour contrast: slightly darker grey text in light mode, and darker
  blue in night mode (all of it above the WCAG 4.5:1 line).

New in v2.1.1
-------------
- The first run has a progress bar now: it checks every package, skips the one
  that is there, and downloads the missing one with no console.
- If the download failed it says so and opens the program with whatever is
  available.

New in v2.1.0
-------------
- A completely new interface (CustomTkinter): modern tabs, rounded buttons, soft
  edges, a real night mode.
- One primary button in every tab in a distinct colour, the rest are grey
  secondary buttons, and cancel is always grey.
- Every button takes the width of its text exactly, so no text is cut in any
  button in either language.
- The settings rows are [title][value] now and the direction flips right:
  Arabic from the right, English from the left.
- The ffmpeg path in the "check" tab shows in full now without riding over what
  is beside it.
- The choice lists expand to their widest value, so no text is cut inside the
  list.
- Drag and drop works as it was with the new interface.
- The same engine: transcription, translation, burn, check and log exactly as in
  v2.0.2.

New in v2.0.2
-------------
- The program opens in the saved language from the first moment (the settings
  load before the interface is built).
- Every choice list follows the interface language: quality, transcription
  language, "also translate to", burn colour, subtitle position, font, and the
  translation engine.
- The language names are translated now: each name appears in the interface's
  own language with the English name beside it - Arabic, English, Korean,
  Japanese.

New in v2.0.1
-------------
- A new choice in the "transcription" tab: "open the output folder on its own
  when it finishes" (on by default, and it is saved).
- Text shown at run time (the status line and the progress) changes with the
  interface language straight away, not only the fixed text.
- The log is always in English whatever the interface language is (easier to
  search and to support).
- Fix: in automatic mode with a Japanese or Korean video, the line splitting
  rules were applied with the Arabic rules.
- Fix: the burn font is picked from the subtitle file's contents (Yu Gothic for
  Japanese, Malgun Gothic for Korean, Arial for Arabic and English).
- Fix: Google translation was being switched off in automatic mode when the pair
  was not in the Argos tables.
- The burn progress bar moves now instead of standing still at 100%.

Features of the previous major release
--------------------------------------
- A button to switch the interface language (Arabic/English) at the top left,
  and the change is instant and saved.
- Transcription languages: Arabic, English, Korean, Japanese, and automatic.
- The "translation" tab: three engines to choose from:
  * Google (online, the default) - the best quality and it understands the
    colloquial, and it needs a connection.
  * Argos (offline) - works with no connection after the model downloads, and
    the quality is lower.
  * MyMemory (online) - a fallback, and it has a daily limit.
  Google translates Arabic to Korean and Japanese directly, and Argos does it
  through English. The local engine works offline and for free, and the online
  one reads better most of the time. We have not measured either of them on your
  kind of text, so try it on two lines before burning a whole file.
- The "subtitle editor" tab: a "tidy the lines" button (line length and reading
  speed by language), a "check the quality" button, and a "sync with the video"
  button.
- The "burn" tab: a font choice (automatic by language: Yu Gothic for Japanese,
  Malgun Gothic for Korean) and ready templates that are named and saved.
- Automatic mode: after transcription it tidies the lines, translates if you
  chose a language, and burns straight away.
- Fix: the "burn the subtitles" button in the burn tab used to fall with an
  error; fixed.
- A cleaner screen: a bigger font, clearer colours, a status bar at the bottom,
  and buttons of the same size.

Notes
-----
- If the program stops before its window opens, the reason is written to
  %LOCALAPPDATA%\Sardoon\logs\startup-error.txt and the launcher shows it.
- Automatic translation of the Egyptian colloquial is approximate. Review it
  before you publish it.
- The models download once from inside the program, and they are not in the zip.
- If any tool came out FAILED in the report, open the program and press "fix
  what is missing" in the "check" tab.
