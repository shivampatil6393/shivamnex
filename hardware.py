#!/usr/bin/env python3
"""ShivamNex Ultra: local serial control panel for explicitly staged AI tasks."""
import argparse
import os
import threading
import time
from urllib.parse import urlparse

from shivamnex import API, PROFILES, SYSTEM, VERSION, is_repeating, say

from ultra_services import CloudAPI, LocalAPI, Router, Voice, desktop_action, desktop_command, speak
from wakeword import wait_for_wake
from diagnostics import microphone_list
from serial_link import SerialLink

STATES = {"READY", "ARMED", "THINKING", "STREAMING", "DONE", "CANCELLED", "ERROR",
          "LISTENING", "VERIFY", "SPEAKING"}
MODES = tuple(PROFILES)


def frame(state, mode, count=0):
    if state not in STATES or mode not in MODES:
        raise ValueError("Invalid OLED state")
    return f"STATE|{state}|{mode.upper()}|{min(max(int(count), 0), 999999)}\n".encode("ascii")


def parse_event(data):
    # The serial peer can request only these three fixed operations.
    if len(data) > 32 or not data.endswith(b"\n"):
        return None
    return {b"HELLO": "HELLO", b"PRESS": "PRESS", b"HOLD": "HOLD"}.get(data.strip())


class DesktopPort:
    """No physical serial device: the same console runs from the PC keyboard."""
    def write(self, data):
        return len(data)

    def read_until(self, expected, size):
        time.sleep(0.2)
        return b""

    def close(self):
        pass


class Console:
    def __init__(self, port, api, profile="fast", voice=None, wake_model=None, voice_challenge=False):
        self.port, self.api, self.mode = port, api, profile
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.stop = threading.Event()
        self.pending = None
        self.worker = None
        self.result = ""
        self.state = "READY"
        self.count = 0
        self.voice = voice or Voice()
        self.modal = False
        self.wake_model = wake_model
        self.voice_challenge = voice_challenge
        self.last_hello = None

    def show(self, state=None, count=None):
        with self.lock:
            if state is not None:
                self.state = state
            if count is not None:
                self.count = count
            self.port.write(frame(self.state, self.mode, self.count))

    def link_ready(self):
        return not getattr(self.port, "require_handshake", False) or (
            self.last_hello is not None and time.monotonic() - self.last_hello < 10)

    def arm(self, kind, goal):
        with self.lock:
            if not self.link_ready():
                raise ValueError("Waiting for ESP32 HELLO heartbeat.")
            if self.worker is not None and self.worker.is_alive():
                raise ValueError("A task is active. Cancel or wait.")
            if kind not in {"ask", "plan"} or not goal.strip():
                raise ValueError("Enter a nonempty ask or plan task.")
            if len(goal) > 4000:
                raise ValueError("Task exceeds 4000 characters.")
            self.pending = (kind, goal)
            self.show("ARMED", 0)

    def action(self, event):
        with self.lock:
            if event == "HELLO":
                self.last_hello = time.monotonic()
                self.show()
            elif self.modal or not self.link_ready():
                return
            elif event == "HOLD":
                if self.worker is not None and self.worker.is_alive():
                    self.cancel.set()
                    self.show("CANCELLED")
                elif self.pending is not None:
                    self.pending = None
                    self.show("READY", 0)
                else:
                    self.mode = MODES[(MODES.index(self.mode) + 1) % len(MODES)]
                    self.show("READY", 0)
            elif event == "PRESS" and self.pending is not None:
                if self.worker is not None and self.worker.is_alive():
                    return
                kind, goal = self.pending
                self.pending = None  # one-shot: cannot replay a completed task
                self.cancel.clear()
                self.result = ""
                self.show("THINKING", 0)
                self.worker = threading.Thread(target=self.generate, args=(kind, goal), daemon=True)
                self.worker.start()

    def generate(self, kind, goal):
        chunks = []
        count = 0
        last = time.monotonic()
        tail = ""
        stream = None
        try:
            task = goal
            if kind == "plan":
                task = ("Prepare a practical implementation plan with milestones, "
                        "verification steps, assumptions and risks. Do not execute actions. Goal: " + goal)
            self.api.max_tokens = PROFILES[self.mode][0]
            stream = self.api.stream([
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": task},
            ])
            say("\nSHIVAMNEX ULTRA")
            for chunk in stream:
                if self.cancel.is_set() or self.stop.is_set():
                    break
                candidate = (tail + chunk)[-8192:]
                if is_repeating(candidate):
                    say("\n[Stopped repeated output.]")
                    break
                tail = candidate
                chunks.append(chunk)
                count += len(chunk)
                say(chunk, end="", flush=True)
                now = time.monotonic()
                if now - last >= 0.25:
                    with self.lock:
                        if not self.cancel.is_set():
                            self.show("STREAMING", count)
                    last = now
            say()
            with self.lock:
                if self.cancel.is_set() or self.stop.is_set():
                    self.result = "".join(chunks)
                    self.show("CANCELLED", count)
                elif not chunks:
                    self.show("ERROR", 0)
                    say("Provider returned no text.")
                else:
                    self.result = "".join(chunks)
                    self.show("DONE", count)
                    if getattr(self.api, "truncated", False):
                        say("[Reached response limit.]")
                    say("[Task complete. Use /result to view again.]")
        except (OSError, ValueError, RuntimeError) as exc:
            say("Task error: " + str(exc))
            if not self.stop.is_set():
                try:
                    self.show("ERROR", count)
                except OSError:
                    pass
        finally:
            if stream is not None:
                stream.close()

    def link_lost(self):
        with self.lock:
            self.last_hello = None
            self.pending = None
            self.cancel.set()
            self.state = "ERROR"

    def listen(self):
        while not self.stop.is_set():
            try:
                event = parse_event(self.port.read_until(b"\n", size=33))
                if event:
                    self.action(event)
                if self.last_hello is not None and not self.link_ready():
                    self.link_lost()
                    say("ESP32 heartbeat lost; prepared task disarmed.")
            except OSError:
                self.link_lost()
                if self.stop.is_set():
                    break
                if not hasattr(self.port, "reconnect"):
                    self.stop.set()
                    break
                say("ESP32 disconnected; prepared task disarmed. Reconnecting selected port.")
                while not self.stop.is_set():
                    if self.stop.wait(1):
                        break
                    try:
                        self.port.reconnect()
                        say("Serial link reopened. Waiting for ESP32 HELLO.")
                        break
                    except OSError:
                        continue

    def local_service(self, line):
        # Serial events cannot start or approve a task during a local interaction.
        with self.lock:
            if self.pending is not None or (self.worker is not None and self.worker.is_alive()):
                say("Finish or disarm the current task first.")
                return
            self.modal = True
        try:
            if line == "/enroll":
                if input("Enroll your own voice? Store three local voice embeddings. Type YES: ").strip() == "YES":
                    self.show("LISTENING", 0)
                    self.voice.enroll()
                    say("Voice profile saved locally.")
            elif line == "/voice-reset":
                if input("Delete your saved voice profile? Type YES: ").strip() == "YES":
                    self.voice.remove()
                    say("Voice profile deleted.")
            elif line in {"/voice", "/wake"}:
                if not self.voice.profile.is_file():
                    raise ValueError("Use /enroll first.")
                if not self.voice.model_path:
                    raise ValueError("Configure --whisper-model first.")
                self.show("LISTENING", 0)
                if line == "/wake":
                    say("Wake listening enabled for 60 seconds. Ctrl+C stops; no audio saved.")
                    if not wait_for_wake(self.wake_model, device=self.voice.device):
                        say("Wake window ended.")
                        return
                    say("Wake word heard. Microphone will now capture your task.")
                say("Speak now (six seconds).")
                audio = self.voice.record()
                self.show("VERIFY", 0)
                score = self.voice.score(audio)
                say(f"Voice similarity: {score:.2f} (experimental threshold 0.78)")
                if score < 0.78:
                    say("Voice did not match the enrolled profile. Nothing armed.")
                    return
                transcript = self.voice.transcribe(audio)
                if self.voice_challenge and not self.voice.challenge():
                    say("Voice challenge did not match. Nothing armed.")
                    return
                say("Recognized: " + transcript)
                # Voice is never an authorization token; user must confirm via the PC.
                if desktop_command(transcript) is not None:
                    desktop_action(transcript)
                elif input("Prepare this AI task? Type YES: ").strip() == "YES":
                    self.arm("ask", transcript)
                    say("Voice task armed. Tap ESP32 or /start.")
            elif line == "/devices":
                for device in microphone_list():
                    say(f"{device['index']}: {device['name']} ({device['channels']} input channels)")
            elif line == "/mic-test":
                self.show("LISTENING", 0)
                say("Speak for six seconds.")
                self.voice.record()
                say("Microphone capture passed basic signal checks. No audio saved.")
            elif line == "/speak":
                self.show("SPEAKING", 0)
                speak(self.result)
            elif line.startswith("/desktop "):
                desktop_action(line.split(" ", 1)[1])
            elif line in {"/cloud on", "/cloud off"}:
                if not isinstance(self.api, Router) or self.api.cloud is None:
                    raise ValueError("No cloud provider configured.")
                if line == "/cloud off":
                    self.api.enabled = False
                    say("Local only.")
                elif input("Prepared AI prompts will be sent to the configured HTTPS provider. Charges may apply. Type YES: ").strip() == "YES":
                    self.api.enabled = True
                    say("Cloud preferred; local fallback enabled until /cloud off or exit.")
        except KeyboardInterrupt:
            say("Local service cancelled.")
        except Exception as exc:
            say("Service unavailable: " + str(exc))
        finally:
            with self.lock:
                self.modal = False
                if self.pending is None:
                    self.show("READY", 0)

    def run(self):
        listener = threading.Thread(target=self.listen, daemon=True)
        listener.start()
        say("ShivamNex Ultra / desktop mode" if isinstance(self.port, DesktopPort) else "ShivamNex Ultra / ESP32 connected")
        say("ask <question> or plan <goal> to arm; type /start or tap a connected ESP32.")
        say("Hold button to cancel/disarm or cycle mode when idle.")
        say("/start, /cancel, /result, /status, /exit also work on PC.")
        say("/enroll, /voice, /wake, /voice-reset, /speak, /devices, /mic-test, /desktop <action>, /cloud on|off")
        try:
            while not self.stop.is_set():
                line = input("ultra > ").strip()
                if line == "/exit":
                    break
                if line == "/start":
                    self.action("PRESS")
                elif line == "/cancel":
                    self.action("HOLD")
                elif line == "/result":
                    say(self.result or "(no result yet)")
                elif line in {"/enroll", "/voice", "/wake", "/voice-reset", "/speak", "/devices", "/mic-test", "/cloud on", "/cloud off"} or line.startswith("/desktop "):
                    self.local_service(line)
                elif line == "/status":
                    route = "cloud preferred" if getattr(self.api, "enabled", False) else "local only"
                    heartbeat = "desktop mode" if isinstance(self.port, DesktopPort) else ("awaiting HELLO" if self.last_hello is None else f"ESP heartbeat {time.monotonic()-self.last_hello:.1f}s ago")
                    say(f"{self.state} | {self.mode} | {self.count} characters | {route} | {heartbeat}")
                elif line.startswith(("ask ", "plan ")):
                    kind, goal = line.split(" ", 1)
                    try:
                        self.arm(kind, goal)
                        say("Task prepared. Tap ESP32 button or type /start.")
                    except ValueError as exc:
                        say(str(exc))
                elif line:
                    say("Use ask <question>, plan <goal>, or /exit.")
        except (KeyboardInterrupt, EOFError):
            pass
        finally:
            self.stop.set()
            self.cancel.set()
            listener.join(timeout=1)
            self.port.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version", action="version", version=VERSION)
    connection = p.add_mutually_exclusive_group(required=True)
    connection.add_argument("--port", help="Serial port (COM22, /dev/ttyUSB0 or /dev/cu.usbserial-...)")
    connection.add_argument("--no-esp", action="store_true", help="Run the desktop console without hardware")
    p.add_argument("--base-url", default=os.getenv("SHIVAMNEX_BASE_URL", "http://127.0.0.1:8081/v1"))
    p.add_argument("--model", default=os.getenv("SHIVAMNEX_MODEL", "qwen-local"))
    p.add_argument("--profile", choices=MODES, default=os.getenv("SHIVAMNEX_PROFILE", "fast"))
    p.add_argument("--whisper-model", default=os.getenv("SHIVAMNEX_WHISPER_MODEL"))
    p.add_argument("--wake-model", default=os.getenv("SHIVAMNEX_WAKE_MODEL"))
    p.add_argument("--mic-device", type=int, help="Audio input index from diagnostics.py --mic-list")
    p.add_argument("--voice-challenge", action="store_true", help="Require an extra randomized spoken phrase")
    p.add_argument("--fallback-url", default=os.getenv("SHIVAMNEX_FALLBACK_URL"))
    p.add_argument("--fallback-model", default=os.getenv("SHIVAMNEX_FALLBACK_MODEL"))
    p.add_argument("--cloud-url", default=os.getenv("SHIVAMNEX_CLOUD_URL"))
    p.add_argument("--cloud-model", default=os.getenv("SHIVAMNEX_CLOUD_MODEL"))
    a = p.parse_args()
    url = urlparse(a.base_url)
    if url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost", "::1"} or url.username or url.password:
        p.error("Hardware console accepts only a local HTTP provider.")
    cloud = None
    if a.cloud_url or a.cloud_model:
        try:
            cloud = CloudAPI(a.cloud_url or "", a.cloud_model, os.getenv("SHIVAMNEX_CLOUD_KEY"))
        except ValueError as exc:
            p.error(str(exc))
    try:
        primary = LocalAPI(a.base_url, a.model, os.getenv("SHIVAMNEX_LOCAL_KEY", ""))
        backup = None
        if a.fallback_url or a.fallback_model:
            backup = LocalAPI(a.fallback_url or "", a.fallback_model, os.getenv("SHIVAMNEX_FALLBACK_KEY", ""))
    except ValueError as exc:
        p.error(str(exc))
    router = Router(primary, cloud, backup)
    if a.no_esp:
        port = DesktopPort()
    else:
        try:
            import serial
        except ImportError:
            p.error("Install requirements-hardware.txt in your Python environment.")
        try:
            port = SerialLink(serial.Serial, a.port)
        except OSError:
            p.error("Cannot open selected serial port. Run diagnostics.py to list ports.")
    Console(port, router, a.profile, Voice(a.whisper_model, device=a.mic_device),
            a.wake_model, a.voice_challenge).run()


if __name__ == "__main__":
    main()
