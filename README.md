# ShivamNex
An original, lightweight Claude-Code-inspired coding assistant for Linux terminals. Uses your own model through an OpenAI-compatible chat endpoint. No subscription, dependency or cloud account is required by this client; providers may have their own costs and terms.

## Ubuntu quick start (v0.3)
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
