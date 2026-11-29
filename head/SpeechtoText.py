import os
import re
import sys
import threading
import time
import speech_recognition as sr
from colorama import Fore, Style, init

try:
    import audioop
except ImportError:
    audioop = None

init(autoreset=True)

# Single persistent Recognizer instance tuned to ignore ambient noise while capturing speech clearly
_recognizer = sr.Recognizer()
_recognizer.dynamic_energy_threshold = True
_recognizer.dynamic_energy_adjustment_damping = 0.15
_recognizer.dynamic_energy_ratio = 1.5
_recognizer.phrase_threshold = 0.35         # Ignore brief background clicks/pops
_recognizer.non_speaking_duration = 0.6     # Trim leading/trailing room hiss
_recognizer.pause_threshold = 1.2           # Clean end-of-utterance detection
_recognizer.energy_threshold = 450

# Persistent microphone stream to eliminate open/close latency
_mic = sr.Microphone()
_source = None
_source_lock = threading.Lock()


def get_source():
    """Returns persistent open microphone stream, calibrating ambient noise baseline."""
    global _source
    with _source_lock:
        if _source is None:
            _source = _mic.__enter__()
            try:
                _recognizer.adjust_for_ambient_noise(_source, duration=0.8)
                if _recognizer.energy_threshold < 450:
                    _recognizer.energy_threshold = 450
            except Exception as e:
                print(f"Mic calibration note: {e}")
        return _source


def _drain_mic_buffer(source) -> None:
    """Flushes queued PortAudio frames captured while JARVIS was speaking to prevent self-echo."""
    try:
        stream = getattr(source, "stream", None)
        if stream is None:
            return
        pyaudio_stream = getattr(stream, "pyaudio_stream", None) or stream
        if hasattr(pyaudio_stream, "get_read_available") and hasattr(stream, "read"):
            chunk = getattr(source, "CHUNK", 1024) or 1024
            avail = int(pyaudio_stream.get_read_available())
            reads = 0
            while avail >= chunk and reads < 64:
                stream.read(chunk)
                avail -= chunk
                reads += 1
    except Exception:
        pass


def _is_low_energy_noise(raw: bytes, sample_width: int) -> bool:
    """Returns True if captured PCM bytes are too quiet/short to be intentional human speech."""
    if not raw or audioop is None:
        return False
    try:
        rms = audioop.rms(raw, sample_width)
        min_rms = max(220, int(_recognizer.energy_threshold * 0.45))
        return rms < min_rms
    except Exception:
        return False


def _is_self_echo(recognized_txt: str) -> bool:
    """Filters out speaker echo of what JARVIS just finished speaking."""
    if not recognized_txt:
        return False
    try:
        from GUI.bridge import bridge
        finished_at = getattr(bridge, "last_speech_finished_at", 0.0) or 0.0
        last_spoken = (getattr(bridge, "last_jarvis_speech", "") or "").lower()
        if not last_spoken or (time.time() - finished_at) > 6.0:
            return False
        rec_norm = re.sub(r"[^a-z0-9\s]", "", recognized_txt.lower()).strip()
        spoken_norm = re.sub(r"[^a-z0-9\s]", "", last_spoken).strip()
        if len(rec_norm) >= 4 and rec_norm in spoken_norm:
            return True
    except Exception:
        pass
    return False


def get_recognition_language():
    """Detect current speaking language for Google speech recognition across all supported languages."""
    try:
        from head.language_manager import get_speaking_language, get_stt_locale
        return get_stt_locale(get_speaking_language())
    except Exception:
        pass
    return 'en-IN'


def listen():
    """
    Continuous microphone listener:
    - Pauses cleanly whenever JARVIS is processing or speaking a task
    - Flushes stale audio buffered during speaker output to prevent self-echo loops
    - Rejects low-energy ambient room noise locally before hitting Google STT
    - Dual-pass language recognition (active language with English fallback)
    """
    try:
        from GUI.bridge import bridge
        if not bridge.is_listening_allowed():
            time.sleep(0.15)
            return None
    except Exception:
        pass

    source = get_source()
    _drain_mic_buffer(source)

    try:
        from GUI.bridge import bridge
        if not bridge.is_listening_allowed():
            return None
        print(Fore.LIGHTBLUE_EX + "I am Listening...", end="\r", flush=True)
        bridge.set_state("listening")
    except Exception:
        print(Fore.LIGHTBLUE_EX + "I am Listening...", end="\r", flush=True)

    try:
        audio = _recognizer.listen(source, phrase_time_limit=18, timeout=2)

        try:
            from GUI.bridge import bridge
            if not bridge.is_listening_allowed():
                return None
        except Exception:
            pass

        # Discard tiny pops, clicks, or silent ambient frames locally before calling STT
        raw = audio.get_raw_data()
        audio_duration = len(raw) / max(1, audio.sample_rate * audio.sample_width)
        if audio_duration < 0.45 or _is_low_energy_noise(raw, audio.sample_width):
            return None

        rec_lang = get_recognition_language()
        recognized_txt = None

        # Pass 1: Try current active language
        try:
            recognized_txt = _recognizer.recognize_google(audio, language=rec_lang).strip()
        except sr.UnknownValueError:
            # Pass 2: Fallback to en-IN if active language was non-English
            if rec_lang != "en-IN":
                try:
                    recognized_txt = _recognizer.recognize_google(audio, language="en-IN").strip()
                except Exception:
                    recognized_txt = None

        if recognized_txt and _is_self_echo(recognized_txt):
            print(f"\n[SpeechToText] Suppressed speaker self-echo: '{recognized_txt}'")
            return None

        if recognized_txt:
            try:
                from GUI.bridge import bridge
                if not bridge.is_listening_allowed():
                    return None
                bridge.begin_task(recognized_txt)
            except Exception:
                pass
            print("\n" + Fore.LIGHTGREEN_EX + "Got it, now recognizing...")
            print(Fore.CYAN + f"User: {recognized_txt}")
            try:
                from GUI.bridge import bridge
                bridge.set_user_input(recognized_txt)
            except Exception:
                pass
            return recognized_txt

        return None

    except sr.WaitTimeoutError:
        return None

    except sr.UnknownValueError:
        return None

    except sr.RequestError as e:
        print("\n" + Fore.RED + f"Speech service error: {e}")
        return None

    except Exception as e:
        print(f"\nMicrophone/audio error: {e}")
        time.sleep(0.2)
        return None


if __name__ == "__main__":
    print("Testing persistent listener. Speak into the microphone...")
    while True:
        res = listen()
        if res:
            print(f"Recognized text: {res}")
        time.sleep(0.1)
