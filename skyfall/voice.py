"""Voice in and out. No PowerShell, no scripts: everything runs inside Skyfall.exe.

- Recording: sounddevice (WASAPI/MME as the current user, no admin), 16 kHz mono WAV.
- Speech-to-text engines:
    "whisper"       faster-whisper on the CPU, fully offline. The model downloads once into
                    the data folder on first use (Whisper edition of the exe).
    "voice-typing"  Windows' own voice typing (Win+H) dictates into Skyfall's text box.
                    Nothing to download. Windows may use Microsoft's online speech service.
    "off"           type requests instead.
- Text-to-speech: built-in Windows voices through SAPI (COM), in-process.
"""
from __future__ import annotations

import logging
import queue
import sys
import threading
import wave
from pathlib import Path

from skyfall.config import data_dir

log = logging.getLogger("skyfall.voice")
RATE = 16000


class Recorder:
    def __init__(self) -> None:
        self._frames: list[bytes] = []
        self._stream = None
        self.recording = False

    def start(self) -> None:
        import sounddevice as sd
        self._frames = []

        def cb(indata, frames, time_info, status):
            self._frames.append(bytes(indata))

        self._stream = sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", callback=cb)
        self._stream.start()
        self.recording = True

    def stop(self) -> Path | None:
        if not self._stream:
            return None
        self._stream.stop()
        self._stream.close()
        self._stream = None
        self.recording = False
        audio = b"".join(self._frames)
        if len(audio) < RATE * 2 * 0.3:  # under 0.3 s: nothing said
            return None
        path = data_dir() / "last_utterance.wav"
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(audio)
        return path


def whisper_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("faster_whisper") is not None


def resolve_engine(engine: str) -> str:
    if engine == "auto":
        return "whisper" if whisper_available() else "voice-typing"
    return engine


def transcribe(path: Path, engine: str, whisper_model: str = "base.en") -> str:
    if engine == "whisper":
        return _whisper(path, whisper_model)
    raise RuntimeError("This speech engine does not transcribe files.")


_whisper_model = None
_whisper_lock = threading.Lock()


def _whisper(path: Path, size: str) -> str:
    global _whisper_model
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise RuntimeError("This edition has no offline Whisper. Use the 'voice-typing' speech engine, or the Skyfall-Whisper edition.")
    with _whisper_lock:
        if _whisper_model is None:
            root = data_dir() / "models"
            root.mkdir(exist_ok=True)
            _whisper_model = WhisperModel(size, device="cpu", compute_type="int8", download_root=str(root))
        segments, _ = _whisper_model.transcribe(str(path), beam_size=1, vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()


class Speaker:
    """Speaks replies with the built-in Windows voice (SAPI). stop() cuts it off at once.

    SAPI is used from one dedicated COM thread; say() and stop() just post to it.
    """

    SVSF_ASYNC = 1
    SVSF_PURGE = 2

    def __init__(self) -> None:
        self._q: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None

    def _loop(self) -> None:
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            voice = comtypes.client.CreateObject("SAPI.SpVoice", dynamic=True)
        except Exception:
            log.exception("Windows voice unavailable")
            return
        while True:
            text = self._q.get()
            if text is None:
                break
            try:
                voice.Speak(text or "", self.SVSF_ASYNC | self.SVSF_PURGE)
            except Exception:
                log.exception("speak failed")

    def _post(self, text: str | None) -> None:
        if sys.platform != "win32":
            return
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        self._q.put(text)

    def say(self, text: str) -> None:
        if text.strip():
            self._post(text[:2000])

    def stop(self) -> None:
        if self._thread is not None:
            self._post("")  # an empty purge-before-speak silences the current sentence
