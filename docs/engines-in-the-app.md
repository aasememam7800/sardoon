# The three engines in the app

The formats, OCR and TTS engines are in the tree behind one surface: the Engines
page, opened from the App menu. This document says what was built, what it does
not do yet, and what is waiting on a machine.

## What a person can do

Three tasks, one page, one progress bar, one Stop button:

- **Read the text** from an image, a PDF or a video (`read`, the OCR engine).
- **Make speech** from a subtitle file (`dub`, the TTS engine).
- **Convert a file** to another format (`convert`, the formats engine).

The options in the lists are the ones the engine declares, read through the
layer's `choices()`: an option the engine says is not available is left out of the
list and its reason is printed on the page, so it is refused in words rather than
hidden. With no engine installed the page says which folder it looked in and the
Start button stays unavailable.

## Where the engines come from

- `<data folder>/engines/<engine>/manifest.json`, or the folders named in
  `SARDON_ENGINES` (separated by the platform's path separator).
- State goes to `<data folder>/engine-state`, one subdirectory per engine, and is
  never written beside an engine's code.

Both paths are decided in `engine_bridge.py` and nowhere else.

## The consent step

The TTS engine's provider is an online service. Nothing is sent to it until the
person answers a question at the moment of the run: "Speech in <language> is made
by <provider> over the internet, so the subtitle text leaves this machine.
Continue?" The answer is not a setting and is not stored; the next run asks
again. The page passes the answer to `engine_bridge.speak()`, which writes
`provider` and `online_consent: true` into the job only when the answer was yes.
With no yes, no job is routed and no engine runs.

An engine that declares no online provider is not asked, because there is nothing
to send anywhere.

## What is measured, and what is not

Measured on 1 January 2027, on Linux, against the signed archives in
`aasememam7800/subflow-engines` `packages/` (PR #13 head `cae3b94`):

- the three archives hash to the values `EXPECTED.json` records:
  formats `94b5879b…`, ocr `b3764058…`, tts `50d1cc68…`;
- unpacked, the layer loads all three: `formats-engine` 1.3.2, `ocr` 1.0.0,
  `tts` 0.4.0, each declaring contract 1.5, with no load failures;
- the TTS package declares one online provider (`edge`), which is what the
  consent question is about;
- **OCR read a page and the text is the text on the page.** A generated image
  reading "The engine contract reads this line" came back as
  `job-…txt` holding exactly that sentence, status `ok`, `verified: true`,
  `conforming: true`, two files (the text and the job's JSON), both checked by
  the layer itself.
- **formats converted a one-second clip to `clip.mkv`** (2043 bytes), status
  `ok`, in 0.8 s. The layer reports `verified: false` for it because it cannot
  parse an mkv itself, so the file is `engine_only`; `conforming` is true. That
  pair is the reason the bridge has a sentence for "finished, but the files did
  not pass the program's own check": the engine said ok and the layer could not
  confirm it.
- **TTS refused to run without consent.** With no answer from a person the job
  was never routed: the bridge raised `tts_consent_refused` naming `edge`, and
  nothing left the machine. The online run itself was **not** made, because the
  rule is that it does not happen without a person saying yes at that moment.

The bridge's cases (13) and the page's cases (8) run green here.

Not measured, and named so nobody reads this as more than it is:

- **Nothing ran on Windows.** The page is built and pressed on an offscreen Qt
  on Linux. The Windows Qt run is the CI job, and the device test is Aasem's.
- **A job run from a plain script needs a `__main__` guard.** The layer runs each
  job in a spawned child process, so a script that calls it at import time spawns
  itself: the first attempt here hung for over 100 s for exactly that reason, and
  ran in 0.8 s once the calls were inside a `main()`. The app is unaffected -
  `subflow_qt_main.py` already calls `multiprocessing.freeze_support()` - but any
  harness that drives the layer has to have the guard.

## What this cut does not do

- **The pipeline does not use the engines.** Transcribe, translate and burn still
  run on the app's own engine. This cut is one surface that reaches all three
  engines; moving the pipeline onto them is a separate change with its own rows.
- **The page is in the control manifest walk, and its six controls are proved.**
  `tests/control_walk.py` walks it as the `engines` dialog, and each row names the
  probe that presses it: the mode selector, the file picker, the language and
  format lists, Start and Stop. The dialog-probe harness disconnects a control's
  handler and re-runs its probe, and `currentIndexChanged` was added to the
  signals it disconnects - without that, no probe on a combo could ever be shown
  to go red, which is why every combo row in the manifest was unprovable.
- **No publishing.** The installer is untouched, and nothing here should be
  published before the device test.

## Licence

`engine_link` is copied into this tree from the engines repository, which
declares no licence for it. The owner settled that on 1 January 2027: the copy
carries the same proprietary notice the three engines carry, all rights
reserved, and `engine_link/LICENSE` is that notice. It was supplied rather than
inherited, and `engine_link/VENDORED.md` says so where the copy's provenance is
recorded. The three engines are not in this tree at all; they are installed as
components, and their licences are the engines repository's to state.
