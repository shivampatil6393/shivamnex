#!/usr/bin/env python3
"""Cross-platform launcher for user-installed local models and optional ESP32."""
import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler

from shivamnex import VERSION
from ultra_services import NoRedirect
from diagnostics import port_list

ROOT = Path(__file__).resolve().parent

def select_port(ports):
    """Automatically select only one plausible USB serial device; never guess."""
    matches = []
    for item in ports:
        desc = item.get("description", "").casefold()
        name = item.get("port", "")
        if item.get("usb") or any(x in desc for x in ("cp210", "ch340", "ch341", "ftdi", "usb serial", "usb-serial", "usb uart")) or name.startswith(("/dev/ttyUSB", "/dev/ttyACM", "/dev/cu.usbserial", "/dev/cu.usbmodem", "/dev/cu.SLAB_USBtoUART", "/dev/cu.wchusbserial")):
            # macOS often lists both tty and cu for one device; prefer callout.
            if name.startswith("/dev/tty.") and any(p.get("port") == name.replace("/dev/tty.", "/dev/cu.", 1) for p in ports):
                continue
            matches.append(name)
    matches = list(dict.fromkeys(matches))
    if len(matches) != 1:
        raise ValueError("Automatic port selection requires exactly one USB serial device. Run diagnostics.py and pass --port explicitly.")
    return matches[0]


def client_command(mode, base_url, model, port=None, extra=()):
    if mode == "cli":
        entry, flags = "shivamnex.py", []
    elif mode == "desktop":
        entry, flags = "hardware.py", ["--no-esp"]
    elif mode == "hardware" and port:
        entry, flags = "hardware.py", ["--port", port]
    else:
        raise ValueError("Hardware mode requires a port.")
    return [sys.executable, str(ROOT/entry), *flags, "--base-url", base_url, "--model", model, *extra]


def server_command(executable, gguf, port, threads, context, gpu_layers):
    if not 1024 <= port <= 65535 or not 1 <= threads <= 256 or not 1024 <= context <= 262144 or not 0 <= gpu_layers <= 999:
        raise ValueError("Invalid local engine tuning values.")
    if not Path(gguf).expanduser().is_file():
        raise ValueError("The trusted local GGUF model file does not exist.")
    path = shutil.which(executable)
    if not path:
        raise ValueError("Install llama-server for your OS or specify its executable path.")
    return [path, "-m", str(Path(gguf).expanduser().resolve()), "--host", "127.0.0.1",
            "--port", str(port), "--alias", "qwen-local", "-t", str(threads), "-c", str(context),
            "-ngl", str(gpu_layers)]


def port_available(port):
    try:
        with socket.socket() as s:
            s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False


def wait_for_server(process, port, timeout=120):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with opener.open(f"http://127.0.0.1:{port}/health", timeout=1):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=VERSION)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--hardware", action="store_true", help="ESP32 console")
    modes.add_argument("--desktop", action="store_true", help="Voice/desktop console without ESP32")
    p.add_argument("--port", default="auto", help="USB serial port or auto")
    p.add_argument("--base-url", default=os.getenv("SHIVAMNEX_BASE_URL", "http://127.0.0.1:11434/v1"))
    p.add_argument("--model", default=os.getenv("SHIVAMNEX_MODEL", "qwen2.5:3b"))
    p.add_argument("--llama-server", help="Optional installed llama-server executable; starts a local GGUF engine")
    p.add_argument("--gguf", help="Trusted existing GGUF file (required with --llama-server)")
    p.add_argument("--server-port", type=int, default=8081)
    p.add_argument("--threads", type=int, default=min(os.cpu_count() or 4, 8))
    p.add_argument("--context", type=int, default=4096)
    p.add_argument("--gpu-layers", type=int, default=0)
    a, extra = p.parse_known_args()
    if extra[:1] == ["--"]:
        extra = extra[1:]
    mode = "hardware" if a.hardware else "desktop" if a.desktop else "cli"
    port = a.port
    provider_url, model = a.base_url, a.model
    process = None
    log = None
    try:
        if mode == "hardware" and port == "auto":
            port = select_port(port_list())
        if a.llama_server or a.gguf:
            if not a.llama_server or not a.gguf:
                raise ValueError("Supply both --llama-server and --gguf.")
            command = server_command(a.llama_server, a.gguf, a.server_port, a.threads, a.context, a.gpu_layers)
            if not port_available(a.server_port):
                raise ValueError("Local server port is busy. Select another --server-port.")
            logs = Path.home()/".local/share/shivamnex"
            logs.mkdir(parents=True, exist_ok=True)
            log = (logs/"portable-server.log").open("w", encoding="utf-8")
            process = subprocess.Popen(command, shell=False, stdout=log, stderr=subprocess.STDOUT)
            if not wait_for_server(process, a.server_port):
                raise RuntimeError(f"Local model startup failed. See {logs/'portable-server.log'}.")
            provider_url, model = f"http://127.0.0.1:{a.server_port}/v1", "qwen-local"
        command = client_command(mode, provider_url, model, port, extra)
        return subprocess.call(command, shell=False)
    except (ImportError, ValueError, RuntimeError, OSError) as exc:
        print("Launcher error:", exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if log is not None:
            log.close()


if __name__ == "__main__":
    raise SystemExit(main())
