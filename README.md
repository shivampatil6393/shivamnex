# ShivamNex
An original, lightweight Claude-Code-inspired coding assistant for Linux terminals. Uses your own model through an OpenAI-compatible chat endpoint. No subscription, dependency or cloud account is required by this client; providers may have their own costs and terms.

## Cross-platform quick start (v0.7)

The Python launcher is shared across Linux, Windows and macOS (Python 3.10–3.12 recommended). Install a compatible local inference provider separately for your OS, for example [Ollama](https://ollama.com/download) with the model you choose to pull. The default example assumes a running Ollama server on port 11434 and a downloaded `qwen2.5:3b`. You may point it to your own existing server and exact model using `--base-url` and `--model`. The portable launcher does not download executable runtimes or models automatically.

**Linux/macOS**:

```bash
git clone https://github.com/shivampatil6393/shivamnex.git
cd shivamnex
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-hardware.txt
ollama pull qwen2.5:3b
python portable.py --desktop
# Or connect ESP32 and allow unique USB port detection:
python portable.py --hardware --port auto
```

**Windows PowerShell** (no activation required):

```powershell
git clone https://github.com/shivampatil6393/shivamnex.git
cd shivamnex
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-hardware.txt
ollama pull qwen2.5:3b
.venv\Scripts\python.exe portable.py --desktop
# Or connect ESP32:
.venv\Scripts\python.exe portable.py --hardware --port auto
```

Start Ollama separately if not already running. Use the exact serial port from `diagnostics.py` when automatic detection sees zero or multiple USB devices. Typical ports are `/dev/ttyUSB0` or `/dev/ttyACM0` (Linux), `COM22` (Windows), and `/dev/cu.usbserial-...` or `/dev/cu.usbmodem-...` (macOS). USB-UART chip drivers, permissions and firmware upload must be installed/configured for the actual hardware. On Linux a serial group may be required; on macOS use the callout device (/dev/cu.*). Do not use sudo to run the assistant.

| Command | Mode |
| --- | --- |
| `python portable.py` | Existing full terminal coding assistant |
| `python portable.py --desktop` | Ultra voice, desktop and model console without an ESP32 |
| `python portable.py --hardware --port auto` | Ultra with a unique connected USB serial device |
| `python portable.py --hardware --port COM22` | Explicit hardware port |

For an already installed llama.cpp executable and trusted GGUF file, the launcher can start and stop its own server on any OS:
```text
python portable.py --desktop --llama-server /path/to/llama-server --gguf "/path/to/model.gguf" --threads 4 --context 4096
```

On Windows use the full path to llama-server.exe if needed. Set GPU layers only when using a compatible GPU build; CPU is the default. Linux's legacy `bash local.sh` still supports the previously documented automatic CPU-runtime download.

### Cross-platform optional capabilities

Install `requirements-voice.txt` in the virtual environment for voice, or `requirements-wake.txt` for the optional wake-word detector if compatible wheels are available for your OS/architecture. Apple Silicon and some Windows/Python combinations may need a compatible ONNX/audio stack; the core text and hardware console does not require those dependencies. Follow the v0.5/v0.6 model download steps below, then append `--whisper-model models/whisper-tiny` (and optionally `--wake-model PATH_TO_ONNX`) to the portable launch command. Linux may need PortAudio/eSpeak system packages, Windows uses the system speech engine, and macOS may require microphone permissions in System Settings and an appropriate local speech backend. Windows filesystem access permissions protect the voice profile; POSIX chmod is not an ACL on Windows.

| Desktop action | Linux | Windows | macOS |
| --- | --- | --- | --- |
| Calculator, text editor, file manager | GNOME apps | Built-in apps | Calculator, TextEdit, Finder |
| Volume controls | wpctl | Fixed multimedia keys (toggle mute) | System volume |
| Media playback controls | playerctl | Fixed multimedia keys | Music app via fixed AppleScript |

All desktop actions require typed YES confirmation; OS tools must be available, and macOS may prompt for permission to control Music. No arbitrary keys, shell commands or model-generated actions are accepted. A cross-platform GitHub Actions matrix is included for dependency-free unit tests on Windows, Linux and macOS, but physical hardware, model runtime and optional audio dependencies still need actual testing on each target OS.

## Ubuntu quick start (v0.7)
No Ollama, account, or API key required. On Ubuntu x64 with Python 3.9+, curl, tar and sha256sum:

```bash
git clone https://github.com/shivampatil6393/shivamnex.git
cd shivamnex
bash local.sh
```

The launcher reuses an installed llama-server or the one previously downloaded into ~/shivamnex-ai. Otherwise it downloads the public Ubuntu CPU runtime from the official llama.cpp release. It downloads the official Qwen2.5 0.5B Instruct Q4_0 model (429 MB) once and verifies its SHA-256. The local server listens only on 127.0.0.1:8081; it is stopped when the terminal exits. Downloads require internet, afterwards the model runs on your CPU. If local startup fails, see ~/shivamnex-ai/server.log. The model is small and has limited coding ability. After the first verified download, it can work offline as long as the engine and model remain installed.

## Performance and model upgrades
The local launcher defaults to Fast mode for low latency. Change profile during chat with /profile fast, /profile balanced or /profile deep; larger budgets may improve complex answers at the cost of speed. /stats reports elapsed time, first-text latency and characters generated (not token throughput).

| Profile | Output token limit | Context character budget |
| --- | ---: | ---: |
| Fast | 256 | 6,000 |
| Balanced | 768 | 10,000 |
| Deep | 1,536 | 16,000 |

These character budgets are approximate; actual tokenizer limits vary. Increase the server context or use a smaller prompt if the server rejects a request. Recent conversation pairs and selected file excerpts are included within the budget; older history and some attachments can be omitted, and truncated excerpts are labelled.

For a compatible, already downloaded GGUF model:
```bash
SHIVAMNEX_MODEL_FILE="$HOME/models/my-model.gguf" SHIVAMNEX_CONTEXT=8192 SHIVAMNEX_THREADS=4 bash local.sh --profile balanced
```

Only use a trusted GGUF. The built-in model download remains checksum-verified; your custom model is not automatically verified. Set SHIVAMNEX_GPU_LAYERS to the number of layers you want offloaded only if your installed llama-server was built for your GPU; the downloaded CPU runtime is not a GPU build. Experiment with thread count and compare /stats on the same prompt. A larger model may be slower but more capable. No model is guaranteed to match Claude or perform every task.

Optional: install the standalone CLI with `bash install.sh`, then `export PATH="$HOME/.local/bin:$PATH"`. Standalone use requires a running compatible server.

## Connect to your own provider
Default: `http://127.0.0.1:8081/v1` with model alias `qwen-local`. To use Ollama separately, launch with `shivamnex --base-url http://127.0.0.1:11434/v1 --model YOUR_INSTALLED_MODEL`. For an OpenAI-compatible gateway such as your local FreeLLMAPI instance, set its actual API base URL and model name:

```bash
export SHIVAMNEX_BASE_URL=http://127.0.0.1:3001/v1
export SHIVAMNEX_MODEL=your-available-model
# If the provider requires authentication, set SHIVAMNEX_API_KEY privately.
shivamnex
```

The client does not provide or bypass authentication for Claude or any paid provider. The specific FCC gateway is not bundled; it must expose OpenAI-compatible /models and streaming /chat/completions endpoints.

## Workflow
- Chat naturally; responses stream into your terminal. Common identity questions and /about return fixed Raghunex AI identity information without model inference.
- /remember language=Python saves an explicit project preference to a local SQLite database. /memory views saved preferences; /forget language removes it. Preferences are sent to loopback providers only and are not automatically saved from conversations.
- Responses have a bounded token budget and a repeated-phrase guard.
- `/models` lists models; `/model qwen2.5:3b` switches models.
- `/tree` lists up to 200 project files.
- `/read main.py` attaches source to context; `/unread main.py` detaches it.
- `/edit main.py add a unit test helper` requests a full replacement and previews a unified diff. Explicitly enter y to write.
- `/git` shows local Git status and unstaged diff without automatically sending it to the provider.
- `/clear` clears chat history and attachments; `/exit` quits.

The assistant does not automatically run shell commands. It only sends your prompt, bounded recent chat, explicitly attached file excerpts, and saved preferences for local providers only to the configured provider. /edit sends the selected file and request. Avoid attaching sensitive data, especially with remote providers; blocked filenames are a convenience rather than a comprehensive secret detector. Changes are single-file, reviewed manually. The model may make mistakes; inspect and test the diff yourself. This is not an exact clone of FCC/Claude Code.

## Tests
```bash
python3 -m unittest discover -s tests -v
```

## Project source
https://github.com/shivampatil6393/shivamnex

## Ultra hardware console (ESP32 + OLED)

An original hardware companion inspired by the status-driven desktop design documented in [OpenUltron](https://github.com/Open-Ultron/OpenUltron). No OpenUltron code or assets are copied. This console uses the PC for model inference and the ESP32 for a USB-only control panel. It does not run model-generated shell commands, emulate a keyboard, or take control of other programs.

### Wiring

| Module | ESP32 |
| --- | --- |
| SSD1306 I2C OLED VCC/GND | 3.3V/GND |
| OLED SDA/SCL | GPIO 21 / GPIO 22 |
| Active-low push button | GPIO 27 to GND (internal pull-up) |
| Optional low-current passive piezo | GPIO 25 and GND |

Use a 3.3V-compatible button module. For a buzzer module that needs more current, use its proper driver circuit; do not connect an inductive or high-current load directly to a GPIO.

### Firmware

In Arduino IDE, select the ESP32 Dev Module, install Adafruit GFX and Adafruit SSD1306, then open and upload `firmware/ShivamNexUltra/ShivamNexUltra.ino`. Select your actual board's serial port. Close the serial monitor before running the PC bridge.

### Ubuntu

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-hardware.txt
ls /dev/ttyUSB* /dev/ttyACM* 2>/dev/null
SHIVAMNEX_PYTHON="$VIRTUAL_ENV/bin/python" bash local.sh --hardware --port /dev/ttyUSB0
```

Replace the port with the actual device. If Linux denies access, verify your serial group membership (usually dialout) and log in again after any authorized change. The launcher starts the existing local model engine and stops it when you exit.

On Windows, or if a compatible local model server is already running, use:

```powershell
python -m pip install -r requirements-hardware.txt
python hardware.py --port COM22 --base-url http://127.0.0.1:11434/v1 --model YOUR_INSTALLED_MODEL
```

Replace the example port and model name with your actual port and a model installed in the running local server. The bridge only accepts a loopback HTTP provider.

### Operation

1. Type `ask Explain NLP` or `plan Build a study timetable` at the PC's Ultra prompt.
2. The OLED shows ARMED. Tap the physical button (or type /start) to begin the one-shot prepared task.
3. The OLED displays THINKING, STREAMING, and DONE with generated character count. A passive buzzer sounds on completion.
4. Hold the button for at least 800 ms and release to cancel or disarm. While idle, hold it to toggle Fast, Balanced and Deep.
5. Type /result to redisplay the last generated answer; /status reports current state. /exit disconnects.

Cancellation is cooperative: it is checked when the model yields a chunk, and a stalled provider may take until its HTTP timeout to release the connection. The hardware console is independent of the existing CLI and does not share its conversation history. Version 0.5 adds optional PC voice input, experimental speaker matching, confirmed desktop controls and opt-in cloud routing below. Firmware installation and physical hardware validation are required on your PC.

## Ultra v0.5: voice, speaker matching, desktop controls and cloud fallback

Voice features run on the PC, not the ESP32. The optional Python dependencies are not needed for text chat. Use a supported Python 3.10–3.12 virtual environment; platform audio libraries and sufficient RAM are required. Ubuntu may need PortAudio and eSpeak system packages.

```bash
source .venv/bin/activate
python -m pip install -r requirements-voice.txt
# One-time model download (internet required); afterwards keep the complete directory.
python -c 'from huggingface_hub import snapshot_download; snapshot_download(repo_id="Systran/faster-whisper-tiny", local_dir="models/whisper-tiny")'
SHIVAMNEX_PYTHON="$VIRTUAL_ENV/bin/python" bash local.sh --hardware --port /dev/ttyUSB0 --whisper-model models/whisper-tiny
```

Use the correct serial port. With an existing compatible local provider, run `python hardware.py --port COM22 --base-url http://127.0.0.1:11434/v1 --model YOUR_MODEL --whisper-model models/whisper-tiny` on Windows.

- `/enroll`: record three six-second samples of your own voice after explicit consent. Locally save embeddings, not raw audio, in ~/.local/share/shivamnex/voice.json.
- `/voice`: manually record six seconds, compare the voice with the enrolled profile, then transcribe offline with Faster Whisper. Read the transcript and confirm on the PC before arming a task. No background listening or wake word.
- `/voice-reset`: after confirmation, delete the saved voice profile.
- `/speak`: read the last response aloud via the local OS speech engine.
- `/desktop open calculator`, `/desktop open text editor`, `/desktop volume up`, `/desktop volume down`, `/desktop mute volume`, `/desktop unmute volume`: fixed, user-confirmed actions. Linux requires the corresponding installed GNOME apps and wpctl audio tool; Windows supports calculator and text editor. A matching spoken phrase is also offered for typed confirmation. Model output never invokes desktop tools.

Speaker matching is experimental. The cosine similarity threshold is provisional and not calibrated for your microphone or population. Replay or synthetic voice can fool this kind of comparison; it is **not** secure authentication, proof of identity or authorization. Every desktop action still requires typed confirmation. Only enroll your own voice, keep your profile private, and delete it when no longer needed. Audio is recorded only on demand. Embeddings are sensitive biometric data; on Windows the profile inherits the user's filesystem access permissions.

### Optional cloud preference (local is default)

Set your own OpenAI-compatible HTTPS endpoint, model and API key privately before launching the hardware console. Example configuration uses placeholders:

```bash
export SHIVAMNEX_CLOUD_URL='https://your-provider.example/v1'
export SHIVAMNEX_CLOUD_MODEL='your-model'
read -rsp 'Cloud API key: ' SHIVAMNEX_CLOUD_KEY; echo
export SHIVAMNEX_CLOUD_KEY
SHIVAMNEX_PYTHON="$VIRTUAL_ENV/bin/python" bash local.sh --hardware --port /dev/ttyUSB0
```

Type `/cloud on` and explicitly confirm to send future prepared task prompts to the configured provider (not raw microphone audio, voice profile, saved memory, attachments, or desktop actions). If the cloud fails before returning text, the router retries locally. If it fails after returning text, it stops rather than mixing or duplicating output. `/cloud off` returns to local-only. Paid providers may charge or rate limit. No API key, free cloud service, or credentials are bundled. Cloud and local engines are not benchmarked against OpenUltron.

The firmware adds LISTENING, VERIFY and SPEAKING states. Hardware, mic, real model hosting, speaker accuracy, and OS action support require testing on the target PC. This is supervised desktop control, not unrestricted desktop automation.

## v0.6 reliability and local wake words

### Diagnose your machine
```bash
python diagnostics.py --mic-list
# Close the running bridge and serial monitor before the optional hardware test:
python diagnostics.py --probe-esp /dev/ttyUSB0 --mic-list
```

The diagnostic reports optional dependencies, local model availability, serial ports, input audio devices, and whether the selected ESP32 returned its HELLO handshake. It does not record audio or contact cloud providers. The ESP32 bridge now requires a recent heartbeat before arming a task, disarms prepared tasks when the link is lost, cancels active generation cooperatively, and attempts to reopen only the original selected port. It does not replay tasks after reconnecting.

### Local wake word
```bash
python -m pip install -r requirements-wake.txt
python -c 'from openwakeword.utils import download_models; download_models()'
python -c 'import openwakeword, pathlib; print(*pathlib.Path(openwakeword.__file__).parent.rglob("*.onnx"), sep="\n")'
```

Select the trusted downloaded wake-word model file (e.g. the Hey Jarvis ONNX model if present). Pass its full path and your microphone index from diagnostics:
```bash
SHIVAMNEX_PYTHON="$VIRTUAL_ENV/bin/python" bash local.sh --hardware --port /dev/ttyUSB0 --whisper-model models/whisper-tiny --wake-model /path/to/hey_jarvis_model.onnx --mic-device 0 --voice-challenge
```

Type /wake to explicitly listen for up to 60 seconds, then say the configured wake phrase. Once detected, the listener closes and the normal six-second voice input starts. A wake word never authorizes an action. The matching score is displayed; the optional randomized three-word voice challenge adds a simple live-response check, not secure liveness detection. Transcript approval is still required on the PC. Ctrl+C cancels the foreground voice service. /devices lists microphone choices and /mic-test checks audio capture for silence, non-finite samples and excessive clipping. No raw audio is saved. This is bounded foreground wake listening, not hidden or persistent background capture.

### Two local providers
You can use an already-running, authorized local gateway as primary and your local Ollama or llama.cpp server as backup. Both must be loopback HTTP endpoints with the correct installed/available model names. Example:
```bash
python hardware.py --port /dev/ttyUSB0 --base-url http://127.0.0.1:3001/v1 --model YOUR_GATEWAY_MODEL --fallback-url http://127.0.0.1:11434/v1 --fallback-model YOUR_OLLAMA_MODEL --whisper-model models/whisper-tiny
```

If your local gateway requires a key, set SHIVAMNEX_LOCAL_KEY privately; SHIVAMNEX_FALLBACK_KEY is separate. The local client disables proxies and redirects and never sends a cloud API key to a local provider. A backup is tried only if the primary fails before producing text. If cloud preference is explicitly enabled too, the order is cloud, primary, backup. Gateway providers may independently require authentication, access, internet connectivity, or fees. No external provider limits are bypassed.

Linux desktop actions additionally support open files (Nautilus) and media play pause/next/previous (playerctl) with the same typed confirmation and fixed command mapping. Optional packages, model assets, firmware builds, latency, wake-word accuracy and actual audio/desktop behavior still need target-machine validation.
