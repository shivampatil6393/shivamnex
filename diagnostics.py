"""Local-only ShivamNex setup diagnostics; no voice profile or secrets are emitted."""
import argparse
import importlib.util
import json
import platform
import sys
import time
from urllib.parse import urlparse
from urllib.request import build_opener, ProxyHandler
from shivamnex import VERSION

PACKAGES = ("serial", "sounddevice", "numpy", "faster_whisper", "resemblyzer",
            "pyttsx3", "openwakeword", "onnxruntime")


def port_list():
    from serial.tools import list_ports
    return [{"port": p.device, "description": p.description, "usb": p.vid is not None} for p in list_ports.comports()]


def microphone_list():
    import sounddevice as sd
    return [{"index": i, "name": d["name"], "channels": d["max_input_channels"]}
            for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]


def local_health(base):
    url = urlparse(base)
    if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"} or url.username or url.password or url.query or url.fragment:
        return {"ok": False, "error": "Only local HTTP endpoints are accepted."}
    try:
        # Do not follow redirects to an external site.
        from ultra_services import NoRedirect
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open(base.rstrip("/") + "/models", timeout=3) as response:
            data = json.loads(response.read(65536))
        return {"ok": True, "models": [str(x["id"]) for x in data.get("data", [])][:30]}
    except Exception:
        return {"ok": False, "error": "Could not list local models."}


def probe_esp(port_name):
    import serial
    deadline = time.monotonic() + 8
    with serial.Serial(port_name, 115200, timeout=0.3, write_timeout=1) as port:
        while time.monotonic() < deadline:
            data = port.read_until(b"\n", size=33)
            if data.strip() == b"HELLO":
                port.write(b"STATE|READY|FAST|0\n")
                return {"ok": True, "port": port_name, "note": "HELLO received; OLED READY frame sent."}
    return {"ok": False, "port": port_name, "note": "No HELLO received within eight seconds."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:8081/v1")
    p.add_argument("--probe-esp", help="Explicit port to open for HELLO test; may reset the ESP32.")
    p.add_argument("--mic-list", action="store_true", help="List input devices, without recording.")
    args = p.parse_args()
    report = {"version": VERSION, "python": sys.version.split()[0], "os": platform.system(),
              "optional_packages": {name: importlib.util.find_spec(name) is not None for name in PACKAGES},
              "local_provider": local_health(args.base_url)}
    try:
        report["serial_ports"] = port_list()
    except Exception:
        report["serial_ports"] = "pyserial unavailable or port enumeration failed"
    if args.mic_list:
        try:
            report["microphones"] = microphone_list()
        except Exception:
            report["microphones"] = "Audio device enumeration failed"
    if args.probe_esp:
        try:
            report["esp_probe"] = probe_esp(args.probe_esp)
        except Exception:
            report["esp_probe"] = {"ok": False, "note": "Could not open or communicate with selected port."}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
