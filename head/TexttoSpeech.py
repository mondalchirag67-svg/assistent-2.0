import asyncio
import hashlib
import logging
import os
import re
import tempfile
import threading
import time
import edge_tts
import pygame

logging.getLogger("comtypes").setLevel(logging.WARNING)

# Default voice
DEFAULT_VOICE = "en-US-JennyNeural"

# Global mixer state, cached offline engine, and speech concurrency lock
_pygame_initialized = False
_speak_lock = threading.Lock()
_offline_engine = None
_edge_cooldown_until = 0.0

# Persistent disk cache for common spoken phrases (zero network latency on repeat)
_TTS_CACHE_DIR = os.path.join(tempfile.gettempdir(), "jarvis_tts_cache")
os.makedirs(_TTS_CACHE_DIR, exist_ok=True)


def _init_audio():
    """Initializes pygame mixer tuned for Edge-TTS 24kHz audio."""
    global _pygame_initialized
    if not pygame.mixer.get_init():
        try:
            pygame.mixer.init(frequency=24000, size=-16, channels=2, buffer=2048)
            _pygame_initialized = True
        except Exception:
            try:
                pygame.mixer.init()
                _pygame_initialized = True
            except Exception as e:
                print(f"Warning: pygame mixer init error: {e}")


def remove_file(file_path):
    for _ in range(3):
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
            break
        except Exception:
            time.sleep(0.1)


def play_audio(file_path):
    """
    Plays the synthesized MP3 audio with dual-engine fallback:
    1. Primary: pygame.mixer.music (streamed)
    2. Fallback: pygame.mixer.Sound (decoded PCM channel)
    """
    if not file_path or not os.path.exists(file_path) or os.path.getsize(file_path) < 1000:
        return False

    try:
        _init_audio()
        pygame.mixer.music.set_volume(1.0)
        pygame.mixer.music.load(file_path)
        pygame.mixer.music.play()
        # Confirm audio driver actually started playback (prevents silent no-op on device glitch)
        started = False
        for _ in range(10):
            if pygame.mixer.music.get_busy():
                started = True
                break
            pygame.time.wait(15)
        if not started:
            return False
        while pygame.mixer.music.get_busy():
            pygame.time.wait(15)
        try:
            pygame.mixer.music.unload()
        except Exception:
            pass
        return True
    except Exception as e:
        # Fallback to pygame.mixer.Sound channel playback
        try:
            _init_audio()
            snd = pygame.mixer.Sound(file_path)
            snd.set_volume(1.0)
            ch = snd.play()
            while ch and ch.get_busy():
                time.sleep(0.02)
            return True
        except Exception as e2:
            print(f"Audio playback error: {e2}")
            return False


def _get_voice_for_text(text, lang=None):
    """Select the best neural voice for any supported language or Unicode script."""
    try:
        from head.language_manager import LANGUAGE_VOICES
    except Exception:
        LANGUAGE_VOICES = {}

    if lang and lang in LANGUAGE_VOICES:
        return LANGUAGE_VOICES[lang]

    # Script-based detection across Indian & world scripts
    script_checks = [
        (r"[\u0980-\u09FF]", 'bn', 'bn-IN-TanishaaNeural'),
        (r"[\u0900-\u097F]", 'hi', 'hi-IN-SwaraNeural'),
        (r"[\u0B80-\u0BFF]", 'ta', 'ta-IN-PallaviNeural'),
        (r"[\u0C00-\u0C7F]", 'te', 'te-IN-ShrutiNeural'),
        (r"[\u0A80-\u0AFF]", 'gu', 'gu-IN-DhwaniNeural'),
        (r"[\u0C80-\u0CFF]", 'kn', 'kn-IN-SapnaNeural'),
        (r"[\u0D00-\u0D7F]", 'ml', 'ml-IN-SobhaNeural'),
        (r"[\u0600-\u06FF]", 'ar', 'ar-EG-SalmaNeural'),
        (r"[\u3040-\u30FF]", 'ja', 'ja-JP-NanamiNeural'),
        (r"[\uAC00-\uD7AF]", 'ko', 'ko-KR-SunHiNeural'),
        (r"[\u4E00-\u9FFF]", 'zh', 'zh-CN-XiaoxiaoNeural'),
        (r"[\u0400-\u04FF]", 'ru', 'ru-RU-SvetlanaNeural'),
    ]
    for pattern, code, fallback_voice in script_checks:
        if re.search(pattern, text):
            return LANGUAGE_VOICES.get(code, fallback_voice)

    return DEFAULT_VOICE


def _speak_offline(text):
    """Thread-safe offline fallback using a fresh SAPI5/pyttsx3 instance per thread."""
    pythoncom = None
    engine = None
    try:
        try:
            import pythoncom as _pythoncom
            pythoncom = _pythoncom
            pythoncom.CoInitialize()
        except Exception:
            pythoncom = None
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty("rate", 175)
        engine.setProperty("volume", 1.0)
        engine.say(text)
        engine.runAndWait()
    except Exception as e:
        print(f"Offline TTS error: {e}")
    finally:
        if engine is not None:
            try:
                engine.stop()
            except Exception:
                pass
        if pythoncom is not None:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass


def _get_cached_audio_path(text, voice):
    """Returns valid cached audio file path or None, cleaning up any corrupt/empty files."""
    key = hashlib.md5(f"{text}_{voice}".encode('utf-8')).hexdigest()
    path = os.path.join(_TTS_CACHE_DIR, f"{key}.mp3")
    if os.path.exists(path):
        if os.path.getsize(path) >= 1000:
            return path
        else:
            try:
                os.remove(path)
            except Exception:
                pass
    return None


async def amain(text, output_file, voice=DEFAULT_VOICE):
    """Synthesizes text using Edge TTS (with timeout & network cooldown) and plays it."""
    global _edge_cooldown_until
    if time.time() < _edge_cooldown_until:
        _speak_offline(text)
        return
    try:
        communicate = edge_tts.Communicate(text, voice, rate="+20%")
        await asyncio.wait_for(communicate.save(output_file), timeout=3.5)
        if os.path.exists(output_file) and os.path.getsize(output_file) >= 1000:
            played = play_audio(output_file)
            if not played:
                _speak_offline(text)
        else:
            if os.path.exists(output_file):
                try:
                    os.remove(output_file)
                except Exception:
                    pass
            _speak_offline(text)
    except Exception as e:
        _edge_cooldown_until = time.time() + 60.0
        err_label = str(e).strip() or type(e).__name__
        print(f"Edge TTS error ({err_label}), falling back to offline voice.")
        if os.path.exists(output_file):
            try:
                os.remove(output_file)
            except Exception:
                pass
        _speak_offline(text)


def speak(text, output_file=None, lang=None):
    """
    JARVIS speak function:
    - Thread-safe audio output
    - High-speed, natural neural voice (+20% rate)
    - Persistent caching for instant response on common phrases (<10ms)
    - Supports multiple languages (English, Hindi, Bengali, etc.)
    - Automatic offline fallback (pyttsx3) if network fails
    """
    if not text or not str(text).strip():
        return

    raw_text = str(text).strip()

    # Determine target speaking language if not explicitly provided
    if lang is None:
        try:
            from head.language_manager import get_speaking_language
            lang = get_speaking_language()
        except Exception:
            lang = 'en'

    # If speaking language is set to non-English (e.g. 'bn' or 'hi'), translate response
    text_to_speak = raw_text
    if lang and lang != 'en':
        try:
            from head.language_manager import translate_response
            text_to_speak = translate_response(raw_text, target_lang=lang)
        except Exception:
            text_to_speak = raw_text

    try:
        print(f"JARVIS: {text_to_speak}")
    except UnicodeEncodeError:
        try:
            print(f"JARVIS: {text_to_speak.encode('ascii', errors='replace').decode('ascii')}")
        except Exception:
            pass

    voice = _get_voice_for_text(text_to_speak, lang)

    # Notify GUI bridge
    try:
        from GUI.bridge import bridge
        bridge.set_jarvis_speech(text_to_speak, is_speaking=True)
    except Exception:
        pass

    # Thread-safe speech playback
    try:
        with _speak_lock:
            # 1. Fast path: check audio cache for instant playback (0ms network delay!)
            cached_file = _get_cached_audio_path(text_to_speak, voice)
            if cached_file:
                played = play_audio(cached_file)
                if played:
                    return
                else:
                    # If cached file failed to play, remove it so it can re-synthesize
                    try:
                        os.remove(cached_file)
                    except Exception:
                        pass

            # 2. Synthesize audio via Edge-TTS and cache for future instant re-use
            key = hashlib.md5(f"{text_to_speak}_{voice}".encode('utf-8')).hexdigest()
            cache_destination = os.path.join(_TTS_CACHE_DIR, f"{key}.mp3")

            try:
                asyncio.run(amain(text_to_speak, cache_destination, voice))
            except Exception as e:
                print(f"TTS execution error: {e}")
                _speak_offline(text_to_speak)
    finally:
        try:
            from GUI.bridge import bridge
            bridge.finish_speech()
        except Exception:
            pass


if __name__ == "__main__":
    speak("Welcome to the Jarvis world")
