"""Opt-in, bounded, foreground offline wake-word detector."""
from pathlib import Path
import math
import time


class WakeGate:
    def __init__(self, threshold=0.65, consecutive=2):
        if not 0.0 < threshold <= 1.0 or consecutive < 1:
            raise ValueError("Invalid wake settings")
        self.threshold, self.consecutive = threshold, consecutive
        self.hits = 0

    def accept(self, scores):
        score = max((float(s) for s in scores if math.isfinite(float(s))), default=0.0)
        self.hits = self.hits + 1 if score >= self.threshold else 0
        return self.hits >= self.consecutive


def wait_for_wake(model_path, device=None, seconds=60, threshold=0.65):
    """Listen only during this explicit foreground invocation; stop on wake or timeout."""
    path = Path(model_path or "").expanduser()
    if not path.is_file() or path.suffix.lower() != ".onnx":
        raise ValueError("Set --wake-model to an installed, trusted ONNX wake-word file.")
    if not 1 <= seconds <= 300:
        raise ValueError("Wake window must be 1–300 seconds.")
    try:
        import sounddevice as sd
        import numpy as np
        from openwakeword.model import Model
    except ImportError:
        raise RuntimeError("Install requirements-wake.txt.") from None
    model = Model(wakeword_models=[str(path.resolve())], inference_framework="onnx")
    gate = WakeGate(threshold)
    deadline = time.monotonic() + seconds
    with sd.RawInputStream(device=device, samplerate=16000, channels=1,
                           dtype="int16", blocksize=1280) as mic:
        while time.monotonic() < deadline:
            raw, overflowed = mic.read(1280)
            if overflowed:
                gate.hits = 0
                continue
            scores = model.predict(np.frombuffer(raw, dtype=np.int16))
            if gate.accept(scores.values()):
                return True
    return False
