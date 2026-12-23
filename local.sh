#!/usr/bin/env bash
# Download a small public model, start a local CPU inference server, and run the CLI.
set -euo pipefail
if [[ "$(uname -s)" != Linux ]]; then
  echo "Use python portable.py on Windows or macOS (see README)."
  exit 1
fi
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
entry="shivamnex.py"
if [[ "${1:-}" == "--hardware" ]]; then
  entry="hardware.py"
  shift
fi
python_bin="${SHIVAMNEX_PYTHON:-python3}"
command -v "$python_bin" >/dev/null || { echo "Python executable not found: $python_bin"; exit 1; }
if [[ "$entry" == hardware.py ]]; then
  "$python_bin" -c 'import serial' || { echo "Install requirements-hardware.txt in the selected Python environment."; exit 1; }
fi
home="${SHIVAMNEX_LOCAL_DIR:-$HOME/shivamnex-ai}"
mkdir -p "$home"
for cmd in curl python3 tar sha256sum; do
  command -v "$cmd" >/dev/null || { echo "Missing requirement: $cmd"; exit 1; }
done
server="$(command -v llama-server || true)"
if [[ -z "$server" ]]; then
  server="$(find "$home" -type f -name llama-server -print -quit)"
fi
if [[ -z "$server" ]]; then
  [[ "$(uname -m)" == x86_64 ]] || { echo "Install llama-server for your CPU first."; exit 1; }
  mkdir -p "$home/engine"
  echo "Downloading official llama.cpp Ubuntu CPU runtime..."
  curl -fL --retry 2 -o "$home/llama.tar.gz.part" https://github.com/ggml-org/llama.cpp/releases/download/b13597/llama-b13597-bin-ubuntu-x64.tar.gz
  tar -xzf "$home/llama.tar.gz.part" -C "$home/engine"
  rm "$home/llama.tar.gz.part"
  server="$(find "$home/engine" -type f -name llama-server -print -quit)"
fi
[[ -n "$server" && -x "$server" ]] || { echo "Could not find an executable llama-server."; exit 1; }
model="${SHIVAMNEX_MODEL_FILE:-$home/qwen2.5-0.5b-instruct-q4_0.gguf}"
if [[ -n "${SHIVAMNEX_MODEL_FILE:-}" ]]; then
  [[ -f "$model" ]] || { echo "Configured GGUF model not found: $model"; exit 1; }
else
expected=7671c0c304e6ce5a7fc577bcb12aba01e2c155cc2efd29b2213c95b18edaf6ed
if ! printf '%s  %s\n' "$expected" "$model" | sha256sum --check --status; then
  echo "Downloading Qwen2.5 0.5B Instruct (~429 MB, once only)..."
  curl -fL --retry 2 -C - -o "$model.part" https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_0.gguf
  printf '%s  %s\n' "$expected" "$model.part" | sha256sum --check
  mv "$model.part" "$model"
fi
fi
if curl -fsS --max-time 2 http://127.0.0.1:8081/health >/dev/null 2>&1; then
  echo "Port 8081 is already used by a server. Stop it before launching this script."
  exit 1
fi
threads="${SHIVAMNEX_THREADS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}"
ctx="${SHIVAMNEX_CONTEXT:-4096}"
gpu="${SHIVAMNEX_GPU_LAYERS:-0}"
for value in "$threads" "$ctx" "$gpu"; do
  [[ "$value" =~ ^[0-9]+$ ]] || { echo "Thread, context and GPU settings must be nonnegative integers."; exit 1; }
done
[[ "$threads" -gt 0 && "$ctx" -ge 1024 ]] || { echo "Use at least one thread and 1024 context tokens."; exit 1; }
echo "Starting local inference (threads=$threads, context=$ctx, GPU layers=$gpu)..."
"$server" -m "$model" --host 127.0.0.1 --port 8081 --alias qwen-local -c "$ctx" -t "$threads" -ngl "$gpu" --repeat-penalty 1.15 >"$home/server.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
for i in $(seq 1 120); do
  if ! kill -0 "$pid" 2>/dev/null; then
    echo "Server stopped. See $home/server.log"; tail -n 20 "$home/server.log"; exit 1
  fi
  if curl -fsS --max-time 2 http://127.0.0.1:8081/health >/dev/null 2>&1; then
    env -u SHIVAMNEX_API_KEY SHIVAMNEX_PROFILE="${SHIVAMNEX_PROFILE:-fast}" "$python_bin" "$root/$entry" --base-url http://127.0.0.1:8081/v1 --model qwen-local "$@"
    exit $?
  fi
  sleep 1
done
echo "Server startup timed out. See $home/server.log."
exit 1
