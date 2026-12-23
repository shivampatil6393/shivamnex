"""Optional voice, user-confirmed desktop controls, and opt-in cloud routing."""
import json
import math
import os
from pathlib import Path
import shutil
import secrets
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from urllib.parse import urlparse

from shivamnex import API, say


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class CloudAPI(API):
    def __init__(self, base, model, key):
        u = urlparse(base)
        if u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment:
            raise ValueError("Cloud provider must use an HTTPS base URL without credentials or query.")
        if not model or not key:
            raise ValueError("Configure cloud model and SHIVAMNEX_CLOUD_KEY.")
        super().__init__(base, model, key)
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def request(self, route, payload=None):
        req = urllib.request.Request(
            self.base + route,
            headers={"Accept": "application/json", "Content-Type": "application/json",
                     "Authorization": "Bearer " + self.key},
            data=json.dumps(payload).encode() if payload is not None else None)
        try:
            return self.opener.open(req, timeout=25)
        except (OSError, urllib.error.URLError):
            # Never echo provider response bodies or credentials into the console.
            raise RuntimeError("Cloud provider unavailable.") from None


class LocalAPI(API):
    """Loopback-only direct provider, with no redirect or proxy forwarding."""
    def __init__(self, base, model, key="", timeout=90):
        u = urlparse(base)
        if (u.scheme != "http" or u.hostname not in {"localhost", "127.0.0.1", "::1"}
                or u.username or u.password or u.query or u.fragment or not model):
            raise ValueError("Local provider requires a loopback HTTP URL and model name.")
        super().__init__(base, model, key)
        self.timeout = timeout
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def request(self, route, payload=None):
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        req = urllib.request.Request(self.base + route, headers=headers,
                                     data=json.dumps(payload).encode() if payload is not None else None)
        try:
            return self.opener.open(req, timeout=self.timeout)
        except (OSError, urllib.error.URLError):
            raise RuntimeError("Local provider unavailable.") from None


class Router:
    """Cloud is disabled by default. Fallback only before any text is emitted."""
    def __init__(self, local, cloud=None, backup=None):
        self.local, self.cloud, self.backup = local, cloud, backup
        self.enabled = False
        self.max_tokens = local.max_tokens
        self.truncated = False
        self.last_provider = "local"

    def stream(self, messages):
        self.truncated = False
        providers = [("local", self.local)]
        if self.backup is not None:
            providers.append(("backup", self.backup))
        if self.enabled and self.cloud is not None:
            providers.insert(0, ("cloud", self.cloud))
        for index, (name, api) in enumerate(providers):
            emitted = False
            iterator = None
            self.last_provider = name
            api.max_tokens = self.max_tokens
            try:
                iterator = api.stream(messages)
                for text in iterator:
                    if text:
                        emitted = True
                        yield text
                self.truncated = api.truncated
                if emitted:
                    return
                raise RuntimeError("Empty provider response")
            except (RuntimeError, OSError, ValueError) as exc:
                if emitted:
                    raise RuntimeError("Provider stream interrupted after text; retry manually.") from None
                if index == len(providers) - 1:
                    raise RuntimeError("No configured provider returned an answer.") from None
                say(f"[{name} provider unavailable; switching to {providers[index+1][0]} model.]")
            finally:
                if iterator is not None:
                    iterator.close()


def cosine(a, b):
    if len(a) != len(b) or not a:
        raise ValueError("Incompatible voice embeddings")
    x = math.sqrt(sum(v*v for v in a))
    y = math.sqrt(sum(v*v for v in b))
    if x <= 0 or y <= 0 or not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("Invalid voice embedding")
    return sum(i*j for i, j in zip(a, b)) / (x*y)


class Voice:
    """Explicit 6-second push-to-talk; no background microphone or raw audio storage."""
    def __init__(self, model_path=None, profile=None, device=None):
        self.model_path = model_path
        self.profile = Path(profile or Path.home()/".local/share/shivamnex/voice.json")
        self.encoder = None
        self.whisper = None
        self.device = device

    def record(self):
        try:
            import sounddevice as sd
            import numpy as np
        except ImportError:
            raise RuntimeError("Install requirements-voice.txt to use voice.") from None
        audio = sd.rec(16000 * 6, samplerate=16000, channels=1, dtype="float32", device=self.device)
        sd.wait()
        data = np.asarray(audio).reshape(-1)
        if not np.isfinite(data).all():
            raise ValueError("Microphone returned invalid audio.")
        rms = float(np.sqrt(np.mean(data * data)))
        if rms < 0.002:
            raise ValueError("Audio too quiet. Select the correct microphone or speak closer.")
        if float(np.mean(np.abs(data) >= 0.99)) > 0.02:
            raise ValueError("Audio is clipping. Reduce microphone gain.")
        return data

    def embedding(self, audio):
        try:
            from resemblyzer import VoiceEncoder, preprocess_wav
        except ImportError:
            raise RuntimeError("Install requirements-voice.txt to use speaker matching.") from None
        wav = preprocess_wav(audio, source_sr=16000)
        if len(wav) < 32000:
            raise ValueError("Speak for at least two seconds in a quiet room.")
        if self.encoder is None:
            self.encoder = VoiceEncoder(device="cpu")
        return self.encoder.embed_utterance(wav).tolist()

    def enroll(self, announce=say):
        embeddings = []
        for i in range(3):
            announce(f"Sample {i+1}/3. Speak naturally for six seconds now.")
            embeddings.append(self.embedding(self.record()))
        if min(cosine(embeddings[i], embeddings[j]) for i in range(3) for j in range(i)) < 0.70:
            raise ValueError("Enrollment samples differ too much. Try again in a quiet room.")
        self.profile.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, name = tempfile.mkstemp(prefix=".voice-", dir=self.profile.parent)
        try:
            with os.fdopen(fd, "w") as output:
                json.dump({"version": 1, "embeddings": embeddings}, output)
            os.chmod(name, 0o600)
            os.replace(name, self.profile)
        finally:
            Path(name).unlink(missing_ok=True)

    def score(self, audio):
        if not self.profile.is_file():
            raise ValueError("Enroll your voice first with /enroll.")
        if self.profile.stat().st_size > 100_000:
            raise ValueError("Invalid voice profile.")
        values = json.loads(self.profile.read_text())
        if values.get("version") != 1 or not isinstance(values.get("embeddings"), list) or len(values["embeddings"]) != 3:
            raise ValueError("Invalid voice profile. Re-enroll.")
        candidate = self.embedding(audio)
        scores = [cosine(candidate, e) for e in values["embeddings"]]
        return sum(scores)/len(scores)

    def verify(self, audio):
        return self.score(audio) >= 0.78

    def challenge(self):
        # A random phrase helps reject simple recordings; it is not anti-spoof authentication.
        words = ("river", "green", "apple", "cloud", "paper", "orange", "garden", "silver")
        phrase = " ".join(secrets.SystemRandom().sample(words, 3))
        say("Read these words in order: " + phrase)
        sample = self.record()
        if not self.verify(sample):
            return False
        heard = " ".join(re.findall(r"[a-z]+", self.transcribe(sample).lower()))
        return heard == phrase

    def transcribe(self, audio):
        if not self.model_path:
            raise ValueError("Set --whisper-model to a downloaded local Whisper CTranslate2 directory.")
        path = Path(self.model_path).expanduser()
        if not all((path/name).is_file() for name in ("model.bin", "config.json", "tokenizer.json")):
            raise ValueError("Whisper model directory is incomplete; install it first.")
        if self.whisper is None:
            from faster_whisper import WhisperModel
            self.whisper = WhisperModel(str(path), device="cpu", compute_type="int8", local_files_only=True)
        segments, _ = self.whisper.transcribe(audio, beam_size=1, vad_filter=True)
        text = " ".join(segment.text.strip() for segment in segments).strip()
        if not text:
            raise ValueError("No speech recognized.")
        return text[:4000]

    def remove(self):
        self.profile.unlink(missing_ok=True)


# Fixed action names, fixed arguments. No shell, model-generated commands, typing,
# network operations, arbitrary executable paths, or privileged actions.
def desktop_command(name, platform=None, which=shutil.which):
    plat = platform or sys.platform
    if plat.startswith("linux"):
        apps = {
            "open calculator": ["gnome-calculator"],
            "open text editor": ["gedit"],
            "open files": ["nautilus"],
            "media play pause": ["playerctl", "play-pause"],
            "media next": ["playerctl", "next"],
            "media previous": ["playerctl", "previous"],
            "volume up": ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%+", "--limit", "1.0"],
            "volume down": ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%-"],
            "mute volume": ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1"],
            "unmute volume": ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"],
        }
    elif plat == "win32":
        root = Path(os.getenv("SystemRoot", r"C:\Windows"))
        apps = {"open calculator": [str(root/"System32"/"calc.exe")],
                "open text editor": [str(root/"System32"/"notepad.exe")],
                "open files": [str(root/"explorer.exe")]}
        media = {"volume up": 0xAF, "volume down": 0xAE, "toggle mute": 0xAD,
                 "media play pause": 0xB3, "media next": 0xB0, "media previous": 0xB1}
        action = name.strip().casefold()
        if action in media:
            return ["__windows_media_key__", str(media[action])]
    elif plat == "darwin":
        apps = {
            "open calculator": ["/usr/bin/open", "-a", "Calculator"],
            "open text editor": ["/usr/bin/open", "-a", "TextEdit"],
            "open files": ["/usr/bin/open", "-a", "Finder"],
            "volume up": ["/usr/bin/osascript", "-e", "set v to output volume of (get volume settings)\nif v < 95 then\nset volume output volume (v + 5)\nelse\nset volume output volume 100\nend if"],
            "volume down": ["/usr/bin/osascript", "-e", "set v to output volume of (get volume settings)\nif v > 5 then\nset volume output volume (v - 5)\nelse\nset volume output volume 0\nend if"],
            "mute volume": ["/usr/bin/osascript", "-e", "set volume with output muted"],
            "unmute volume": ["/usr/bin/osascript", "-e", "set volume without output muted"],
            "media play pause": ["/usr/bin/osascript", "-e", 'tell application "Music" to playpause'],
            "media next": ["/usr/bin/osascript", "-e", 'tell application "Music" to next track'],
            "media previous": ["/usr/bin/osascript", "-e", 'tell application "Music" to previous track'],
        }
    else:
        apps = {}
    argv = apps.get(name.strip().casefold())
    if not argv:
        return None
    executable = which(argv[0])
    if not executable:
        raise ValueError("Supported desktop application or audio tool is not installed.")
    return [executable, *argv[1:]]


def desktop_action(name, confirm=input):
    argv = desktop_command(name)
    if argv is None:
        raise ValueError("Unknown action. Use open calculator, open text editor, open files, media play pause/next/previous, volume up/down, mute/unmute volume (Windows: toggle mute).")
    if confirm(f"Run desktop action '{name}'? Type YES: ").strip() != "YES":
        say("Cancelled.")
        return False
    if argv[0] == "__windows_media_key__":
        # Only fixed multimedia virtual keys. No text injection or arbitrary key input.
        if sys.platform != "win32" or int(argv[1]) not in {0xAF, 0xAE, 0xAD, 0xB3, 0xB0, 0xB1}:
            raise ValueError("Unsupported multimedia action.")
        import ctypes
        key = int(argv[1])
        ctypes.windll.user32.keybd_event(key, 0, 0, 0)
        ctypes.windll.user32.keybd_event(key, 0, 2, 0)
    elif name.strip().casefold().startswith("open "):
        subprocess.Popen(argv, shell=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.run(argv, shell=False, check=True, timeout=5,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def speak(text):
    if not text.strip():
        raise ValueError("No response to speak.")
    try:
        import pyttsx3
    except ImportError:
        raise RuntimeError("Install requirements-voice.txt first.") from None
    engine = pyttsx3.init()
    engine.say(text[:4000])
    engine.runAndWait()
