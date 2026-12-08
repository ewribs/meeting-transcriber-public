# Installation Guide

Meeting Transcriber supports Apple Silicon macOS and is designed to run its
transcription and AI workloads locally.

For a line-by-line explanation of what setup changes and what it contacts, read
[Setup & Security Transparency](SETUP_AND_SECURITY.md) before running anything.

## Recommended installation flow

The public project is designed to support a review-first setup:

1. Obtain the public repository or download the small GitHub installer script.
2. Read the setup scripts.
3. Run `--dry-run`.
4. Run the bootstrap.
5. Build the native app in Xcode.
6. Validate with an existing recording; the native multi-channel microphone setup
   is optional unless you want to record directly in Meeting Transcriber.

## Option A — clone the public repository yourself

```bash
git clone https://github.com/ewribs/meeting-transcriber-public.git ~/Projects/meeting-transcriber
cd ~/Projects/meeting-transcriber
less tools/setup/bootstrap_macos.sh
./tools/setup/bootstrap_macos.sh --dry-run
./tools/setup/bootstrap_macos.sh
```

The install directory is no longer required to be
`~/Projects/meeting-transcriber`; that is simply a convenient example/default.

## Option B — reviewed GitHub clone helper

`tools/setup/install_from_github.sh` can clone the public repository into a
chosen directory and then run the same bootstrap. If using a copy of that script
outside an existing checkout, inspect it before running it.

Example:

```bash
bash install_from_github.sh \
  --install-dir "$HOME/Projects/meeting-transcriber" \
  --dry-run
```

Then rerun without `--dry-run` when satisfied.

## What the bootstrap configures

The main script can configure:

- project/repository location;
- Working/output folder;
- Archive folder or NAS path;
- Meetings / Recordings folder;
- Ollama model.

For a fresh installation, the default data folders are:

```text
Working:               ~/Documents/Meeting Transcriber/Working
Meetings / Recordings: ~/Documents/Meeting Transcriber/Meetings
Archive:               ~/Documents/Meeting Transcriber/Archive
```

Existing configured paths are preserved as setup defaults when bootstrap is rerun.

Interactive setup offers defaults. The same values can be supplied explicitly:

```bash
./tools/setup/bootstrap_macos.sh \
  --working-dir "$HOME/Documents/Meeting Transcriber/Working" \
  --archive-dir "/Volumes/Transcribe" \
  --recordings-dir "$HOME/Documents/Meeting Transcriber/Meetings" \
  --llm-model "qwen3:8b"
```

For scripted/headless setup, add `--non-interactive`.

## System prerequisites

Bootstrap expects:

- Apple Silicon macOS;
- Apple's Xcode Command Line Tools;
- Homebrew.

If Command Line Tools are missing, setup launches Apple's installer and asks you
to rerun afterward.

Homebrew is intentionally **not** installed automatically. If it is missing,
setup stops and points you to `https://brew.sh` so you can inspect and run the
official Homebrew installation yourself.

After installing Homebrew on Apple Silicon, make sure the `brew` command is available
in your shell. Homebrew's installer normally prints the exact commands to use. The
standard Apple Silicon setup is:

```bash
echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
eval "$(/opt/homebrew/bin/brew shellenv)"
brew --version
```

Then rerun Meeting Transcriber's bootstrap.

Apple's Xcode Command Line Tools and full Xcode are separate:

- **Command Line Tools** are sufficient for setup, the Python backend, Whisper,
  Ollama, tests, and processing existing recordings.
- **Full Xcode** is required to build and run the native Swift application.

## Dependencies installed through Homebrew

The bootstrap checks/installs these explicit formulas:

```text
python@3.13
ffmpeg
whisper.cpp
ollama
```

It then creates `.venv` under the repository and installs the Python requirements
from `requirements.txt`.

## Whisper

Meeting Transcriber currently expects:

```text
whisper-cli: /opt/homebrew/bin/whisper-cli
model:       ~/whisper/models/ggml-medium.en.bin
```

When the model is missing, setup downloads it directly from the documented
`ggerganov/whisper.cpp` Hugging Face model repository. The URL is printed before
the download begins.

The transcription pipeline continues to use approximately five-minute Whisper
chunks.

## MLX acceleration

On Apple Silicon, the Python dependency install also includes `mlx-lm`. Meeting Transcriber can use it through **Auto** or a manual **MLX** selection in Preferences. Auto selects MLX only on Macs with at least 36 GB of detected unified memory; lower-memory Macs continue to use Ollama.

The configured MLX model is `Qwen/Qwen3-30B-A3B-MLX-6bit`. Model weights are loaded lazily. If the model is not already cached locally, the first MLX use may download it from Hugging Face and can require substantial disk space and network transfer. Ollama remains installed/configured as the fallback path.

### Using a different MLX model

The MLX model is the `mlx_model` value in the settings file (`~/Library/Application Support/Meeting Transcriber/settings.json`). Setting the `MT_MLX_MODEL` environment variable overrides it for a single command. Quit the app before editing the settings file, and keep a copy of the old value so you can switch back.

`mlx-community/Qwen3.6-35B-A3B-OptiQ-4bit` (about 20 GB) has been tested on a small set of meetings and runs at about the speed of the default model. Judge any model on your own meetings with the benchmark tools (see `docs/DEVELOPMENT.md`) before relying on it.

## Ollama

Ollama must respond locally at:

```text
http://localhost:11434
```

If it is installed but not responding, setup runs the visible command:

```bash
brew services start ollama
```

The selected model is then installed with `ollama pull` unless
`--skip-model-pull` is supplied.

For a fresh installation, setup chooses the initial Ollama model from unified
memory:

- less than 32 GB: `qwen3:8b`
- 32 GB or more: `qwen3:14b`

The smaller model prioritizes compatibility and lower memory use. It should not be
assumed to produce output identical in quality to the larger model.

The native Preferences UI can select any compatible model discovered through
`ollama list`.

## Optional: voice recognition

Voice recognition turns the generic "Remote" speaker into real names. It is **not**
part of the bootstrap and is off by default; skip this section unless you want it.
Everything runs on your Mac.

It needs a separate Python environment, because PyTorch and the speech models are
large (several GB including model files) and are not needed by the rest of
the app. It also needs a free Hugging Face account, because the speaker models are
gated: you accept their terms once, and the downloads come from Hugging Face.

**What it installs and downloads**

| Item | Source | Purpose |
| --- | --- | --- |
| Python packages `pyannote.audio` (brings PyTorch), `numpy`, `soundfile` | PyPI, into the separate environment | Speaker detection and fingerprints |
| Model `pyannote/speaker-diarization-3.1` | Hugging Face (gated) | Splits a recording into voices |
| Model `pyannote/segmentation-3.0` | Hugging Face (gated) | Used by the pipeline above |
| Model `pyannote/wespeaker-voxceleb-resnet34-LM` | Hugging Face | Voice fingerprints |
| A Hugging Face access token (read) | Your Hugging Face account | Lets the environment download gated models |

Meeting Transcriber never includes, stores or sends your token. It lives in
Hugging Face's own cache (`~/.cache/huggingface`) and is used only by the voice
environment. No audio or fingerprints are uploaded anywhere.

**Steps**

1. Finish the normal setup first (above), so `python@3.13` and `ffmpeg` exist.
2. Create the voice environment anywhere outside the repository, for example:

```bash
python3.13 -m venv ~/voice-venv
~/voice-venv/bin/pip install --upgrade pip
~/voice-venv/bin/pip install pyannote.audio soundfile numpy
```

   This was developed and tested with Python 3.13, `pyannote.audio` 4.x, PyTorch
   2.x and NumPy 2.x. The install is large and can take several minutes.

3. Create a free account at [huggingface.co](https://huggingface.co), then create an
   access token with **Read** permission (Settings → Access Tokens).
4. While signed in, open each model page listed above and accept its conditions if
   it asks (the pages are `huggingface.co/pyannote/speaker-diarization-3.1`,
   `huggingface.co/pyannote/segmentation-3.0` and
   `huggingface.co/pyannote/wespeaker-voxceleb-resnet34-LM`).
5. Log in from the voice environment and paste your token when asked:

```bash
~/voice-venv/bin/hf auth login
```

6. Tell Meeting Transcriber where the environment is, then check it:

```bash
python3 voice_cli.py set-python ~/voice-venv/bin/python
python3 voice_cli.py check
```

   `check` reports each package and each model as `ok`, `MISSING`, `ACCEPT` (open
   that model page and accept its conditions) or `LOGIN`, so you know exactly what
   is left. It downloads nothing and sends no audio. The models themselves download
   the first time a recording is analyzed (a few hundred MB, one time).
7. Continue with [Voice recognition](USER_GUIDE.md#voice-recognition-optional) in the
   User Guide to learn your first people and turn it on.

## Configurable paths and install metadata

Setup writes local configuration under:

```text
~/Library/Application Support/Meeting Transcriber/
```

`install.json` records the repository location so the Swift app can find the
Python backend from an arbitrary install directory.

`settings.json` contains application preferences including Working, Archive,
Meetings / Recordings, model, performance profile, and retention values.

Existing files are backed up before setup changes them.

The Swift backend path resolution order is:

1. explicit `MEETING_TRANSCRIBER_PROJECT_DIR` environment variable;
2. the path in Application Support `install.json`;
3. historical fallback `~/Projects/meeting-transcriber`.

## Native recording / Audio MIDI Setup

Native recording expects an input device named exactly:

```text
Transcribe
```

The five-channel contract is:

- Remote audio: aggregate channel 1 (`c0`).
- Microphone audio: aggregate channel 5 (`c4`).
- At least five input channels total.

This hardware is **not required to validate the rest of the application**. A
headless or secondary Mac can process existing M4A files without Scarlett/mic
hardware. Setup validation therefore treats a missing `Transcribe` device as a
warning.

## Build the native app

Open:

```text
swift/Meeting Transcriber/Meeting Transcriber.xcodeproj
```

In Xcode:

1. Select the **Meeting Transcriber** scheme.
2. Choose the local Mac as the destination.
3. Build and Run.
4. Grant permissions when macOS requests them.
5. Review **Meeting Transcriber Settings** and confirm storage/model/profile.

If full Xcode is already installed and selected, bootstrap can also perform a
command-line build:

```bash
./tools/setup/bootstrap_macos.sh --build-swift
```

### Install the native app for normal Dock use

After setup is complete, build and install a Release copy into `~/Applications`:

```bash
tools/install_local_app.sh
```

The helper builds the app first, records the current repository in Application
Support `install.json`, safely replaces the previously installed app only after a
successful build, and launches the installed copy. Pin **Meeting Transcriber** to
the Dock with **Options > Keep in Dock**. Xcode does not need to remain open for
normal use.

To install elsewhere:

```bash
tools/install_local_app.sh --destination /Applications
```

The installed `.app` is the native frontend. The Python backend and virtualenv
remain in the configured repository, so rerun the helper after native Swift code
changes to refresh the installed app.

## Validate the installation

Read-only validation:

```bash
./tools/setup/bootstrap_macos.sh --check
```

Or directly:

```bash
.venv/bin/python tools/setup/validate_install.py --run-tests
```

The validator checks the project path, virtualenv, ffmpeg/ffprobe, whisper-cli,
Whisper model, Ollama API/model, storage paths, backend import, Xcode project,
and optional Transcribe audio device.

## Run the Python test suite directly

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
```

## Private local context

Optional user identity and business vocabulary stay out of Git:

- `identity.local.json`
- `business_context.local.json`
- `known_people.local.json` / `known_people.json`

Example templates remain in the repository. These local files are not created
with personal content automatically by the installer.

## Troubleshooting

### App says project or Python environment is missing

Check:

```text
~/Library/Application Support/Meeting Transcriber/install.json
<configured-project>/.venv/bin/python
```

You can temporarily override the project location when launching from a shell:

```bash
export MEETING_TRANSCRIBER_PROJECT_DIR="/path/to/meeting-transcriber"
```

### Archive is unavailable

If the archive points to `/Volumes/...`, mount that volume/NAS. Setup deliberately
does not create a fake local mount directory when the expected volume is absent.

### Ollama model is unavailable

```bash
ollama list
ollama pull qwen3:8b
```

Then use **Refresh Models** in Preferences.

### Whisper cannot start

```bash
which whisper-cli
ls -lh ~/whisper/models/ggml-medium.en.bin
```

### Voice recognition says it is not ready

Run `python3 voice_cli.py check`. Each line names the fix: install a missing
package in the voice environment, accept a model's conditions on its Hugging Face
page, or run `hf auth login` in that environment. If the check passes but a first
analysis fails with a "gated repo" or "could not download" message, rerun it with a
working network connection.

### Native recording input is missing

Only the native recording workflow needs the `Transcribe` aggregate input. You
can still test the rest of the app by adding an existing compatible recording.


### Fresh-install model default

When no existing Meeting Transcriber settings are present, bootstrap selects the initial Ollama model conservatively from detected unified memory: 32 GB or more defaults to `qwen3:14b`; smaller Macs default to `qwen3:8b`. Existing installations keep their configured model unless the user explicitly chooses another one.
