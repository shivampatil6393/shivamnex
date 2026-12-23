#!/usr/bin/env python3
"""ShivamNex Ultra: local serial control panel for explicitly staged AI tasks."""
import argparse
import os
import threading
import time
from urllib.parse import urlparse

from shivamnex import API, PROFILES, SYSTEM, VERSION, is_repeating, say

STATES = {"READY", "ARMED", "THINKING", "STREAMING", "DONE", "CANCELLED", "ERROR"}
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


class Console:
    def __init__(self, port, api, profile="fast"):
        self.port, self.api, self.mode = port, api, profile
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.stop = threading.Event()
        self.pending = None
        self.worker = None
        self.result = ""
        self.state = "READY"
        self.count = 0

    def show(self, state=None, count=None):
        with self.lock:
            if state is not None:
                self.state = state
            if count is not None:
                self.count = count
            self.port.write(frame(self.state, self.mode, self.count))

    def arm(self, kind, goal):
        with self.lock:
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
                self.show()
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

    def listen(self):
        try:
            self.show()
            while not self.stop.is_set():
                # A bounded read protects the host from unbounded serial messages.
                event = parse_event(self.port.read_until(b"\n", size=33))
                if event:
                    self.action(event)
        except OSError as exc:
            if not self.stop.is_set():
                say("Serial disconnected: " + str(exc))
                self.stop.set()
                self.cancel.set()

    def run(self):
        listener = threading.Thread(target=self.listen, daemon=True)
        listener.start()
        say("ShivamNex Ultra / ESP32 connected")
        say("ask <question> or plan <goal> to arm; tap button to start.")
        say("Hold button to cancel/disarm or cycle mode when idle.")
        say("/start, /cancel, /result, /status, /exit also work on PC.")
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
                elif line == "/status":
                    say(f"{self.state} | {self.mode} | {self.count} characters")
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
    p.add_argument("--port", required=True, help="Serial port (e.g. COM22 or /dev/ttyUSB0)")
    p.add_argument("--base-url", default=os.getenv("SHIVAMNEX_BASE_URL", "http://127.0.0.1:8081/v1"))
    p.add_argument("--model", default=os.getenv("SHIVAMNEX_MODEL", "qwen-local"))
    p.add_argument("--profile", choices=MODES, default=os.getenv("SHIVAMNEX_PROFILE", "fast"))
    a = p.parse_args()
    url = urlparse(a.base_url)
    if url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost", "::1"} or url.username or url.password:
        p.error("Hardware console accepts only a local HTTP provider.")
    try:
        import serial
    except ImportError:
        p.error("Install pyserial: python3 -m pip install pyserial (prefer a virtual environment)")
    with serial.Serial(a.port, 115200, timeout=0.2, write_timeout=1.0) as port:
        Console(port, API(a.base_url, a.model), a.profile).run()


if __name__ == "__main__":
    main()
