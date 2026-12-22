# ShivamNex
An original, lightweight Claude-Code-inspired coding assistant for Linux terminals. Uses your own model through an OpenAI-compatible chat endpoint. No subscription, dependency or cloud account is required by this client; providers may have their own costs and terms.

## Ubuntu quick start (v0.2)
No Ollama, account, or API key required. On Ubuntu x64 with Python 3.9+, curl, tar and sha256sum:

```bash
git clone https://github.com/shivampatil6393/shivamnex.git
cd shivamnex
bash local.sh
```

The launcher reuses an installed llama-server or the one previously downloaded into ~/shivamnex-ai. Otherwise it downloads the public Ubuntu CPU runtime from the official llama.cpp release. It downloads the official Qwen2.5 0.5B Instruct Q4_0 model (429 MB) once and verifies its SHA-256. The local server listens only on 127.0.0.1:8081; it is stopped when the terminal exits. Downloads require internet, afterwards the model runs on your CPU. If local startup fails, see ~/shivamnex-ai/server.log. The model is small and has limited coding ability.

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

The assistant does not automatically run shell commands. It only sends your prompt, recent chat, explicitly attached file snapshots, and saved preferences for local providers only to the configured provider. /edit sends the selected file and request. Avoid attaching sensitive data, especially with remote providers; blocked filenames are a convenience rather than a comprehensive secret detector. Changes are single-file, reviewed manually. The model may make mistakes; inspect and test the diff yourself. This is not an exact clone of FCC/Claude Code.

## Tests
```bash
python3 -m unittest discover -s tests -v
```

## Project source
https://github.com/shivampatil6393/shivamnex
