import os
import queue
import random
import re
import sys 
import threading
import time


if sys.stdout is None:
    try:
        sys.stdout = open(os.devnull, 'w')
    except Exception:
        pass
elif hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

if sys.stderr is None:
    try:
        sys.stderr = open(os.devnull, 'w')
    except Exception:
        pass
elif hasattr(sys.stderr, 'reconfigure'):
    try:
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass


PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(PROJECT_ROOT, ".env"), override=False)
except Exception:
    pass

from GUI.GUIanimation import start_gui, show_gui, hide_gui, is_gui_visible
from funcation.welcom import welcome
from funcation.wish import make_wish
from head.brain import brain, get_answer, load_brain_model
from head.language_manager import (
    check_language_switch_command,
    get_active_reply_language,
    process_input_speech,
    translate_response,
)
from head.SpeechtoText import listen
from head.TexttoSpeech import speak
from head.two_way_communicator import two_way_communicator



vectorizer, X, dataset = None, None, None
_brain_lock = threading.Lock()


def init_brain_model():
    global vectorizer, X, dataset
    try:
        v, x_mat, ds = load_brain_model()
        with _brain_lock:
            vectorizer, X, dataset = v, x_mat, ds
        return v, x_mat, ds
    except Exception as e:
        print(f"Brain model loading notice: {e}")
        return None, None, None


COMMAND_KEYWORDS = {
    "play": [
        "play", "playing", "start", "listen", "listen to",
        "put on", "play me", "start playing", "begin",
        "run", "launch"
    ],

    "open": [
        "open", "launch", "start", "run", "begin",
        "access", "bring up", "show", "go to"
    ],

    "code": [
        "write code", "write a code", "make a folder", "create a folder",
        "make folder", "create folder", "new folder", "folder",
        "make a website", "create a website", "build a website",
        "make a chatbot", "write a program", "vs code", "v s code",
        "visual studio code", "open vs code"
    ],

    "youtube": [
        "youtube", "you tube", "yt", "video", "videos",
        "watch video", "watch", "video platform"
    ],

    "search": [
        "search", "find", "look for", "look up", "search for",
        "find me", "query", "lookup", "seek", "explore",
        "scarch", "serch", "sarch"
    ],

    "weather": [
        "weather", "temperature", "forecast", "climate",
        "rain", "raining", "sunny", "cloudy", "humidity",
        "weather report", "weather update", "weather prediction",
        "weather forecast", "rain prediction", "how is the weather",
        "what is the weather"
    ],

    "news": [
        "news", "headlines", "latest news", "breaking news",
        "news update", "current news", "today's news",
        "latest headlines", "what's happening"
    ],

    "cpu": [
        "cpu", "processor", "processing", "processor usage",
        "cpu usage", "processor usage", "cpu load"
    ],

    "system": [
        "system", "computer", "pc", "laptop", "machine",
        "system information", "system info", "computer information",
        "device information"
    ],

    "time": [
        "time", "current time", "what time", "tell me the time",
        "clock", "time now", "present time"
    ],

    "date": [
        "date", "today", "today's date", "what date",
        "current date", "day", "which day", "tell me the date"
    ],

    "joke": [
        "joke", "jokes", "funny", "make me laugh",
        "tell me something funny", "say a joke",
        "give me a joke", "humor"
    ],

    "close": [
        "close", "exit", "quit", "stop", "terminate",
        "shut", "dismiss", "end", "leave", "cancel"
    ],

    "image": [
        "image", "images", "photo", "photos", "picture",
        "pictures", "pic", "pics", "photograph",
        "photographs", "visual", "visuals", "graphics",
        "pictucher", "picher", "phote", "photes",
        "imge", "imges", "img", "imgs"
    ],

    "download": [
        "download", "downlode", "save", "save it",
        "download it", "get it", "store", "save image",
        "save photo", "save picture", "download image",
        "download photo", "download picture", "downlor", "downlod",
        "dwonload", "donload"
    ],

    "mode": [
        "mode", "view", "display", "screen mode",
        "view mode", "display mode", "switch mode",
        "change mode"
    ],

    "scroll": [
        "scroll", "move down", "go down", "scroll down",
        "move up", "go up", "scroll up", "page down",
        "page up", "move the page", "scrole"
    ],

    "autoscroll": [
        "autoscroll", "auto scroll", "automatic scroll",
        "scroll automatically", "keep scrolling",
        "scroll continuously", "continuous scroll",
        "start auto scroll", "enable auto scroll"
    ],

    "zoom": [
        "zoom", "zoom in", "zoom out", "magnify",
        "enlarge", "make bigger", "make smaller",
        "increase zoom", "decrease zoom"
    ],

    "select": [
        "select", "choose", "pick", "mark", "highlight",
        "select this", "choose this", "pick this",
        "selletce", "selletc", "particular", "paarticuler", "particler",
        "first", "frist", "1st", "second", "sccond", "secnd", "2nd",
        "third", "thrid", "3rd", "fourth", "fourt", "4th"
    ],

    "result": [
        "result", "results", "answer", "answers",
        "search result", "search results", "first result",
        "second result", "third result", "last result"
    ],

    "link": [
        "link", "links", "url", "urls", "website",
        "websites", "web link", "web links", "open link",
        "show link"
    ],

    "text": [
        "text", "write", "words", "content", "read",
        "read text", "show text", "extract text",
        "get text", "copy text"
    ],

    "pause": [
        "pause", "pause video", "stop video", "freeze", "freeze video",
        "hold on", "resume", "unpause", "continue playing"
    ],

    "skip": [
        "skip", "skip ad", "skip the ad", "skip ads", "skip advertisement",
        "skip promo", "add skip"
    ],

    "next": [
        "next", "next video", "play next", "skip to next",
        "next song", "next track"
    ],

    "previous": [
        "previous", "previous video", "play previous",
        "previous song", "last video"
    ],

    "back": [
        "go back", "back", "return to results", "back to results",
        "back to search", "previous page"
    ],

    "volume": [
        "volume up", "volume down", "increase volume", "decrease volume",
        "louder", "turn it up", "raise volume", "lower volume", "quieter",
        "turn it down", "reduce volume", "mute", "unmute", "silence",
        "max volume", "maximum volume", "full volume"
    ],

    "speed": [
        "speed up", "faster", "play faster", "increase speed",
        "slow down", "slower", "play slower", "decrease speed",
        "normal speed", "reset speed", "default speed", "1x speed",
        "2x speed", "double speed"
    ],

    "caption": [
        "captions", "subtitles", "turn on captions", "turn off captions",
        "turn on subtitles", "turn off subtitles", "toggle captions",
        "toggle subtitles"
    ],

    "skip": [
        "forward", "fast forward", "skip forward", "10 seconds forward",
        "rewind", "go back 10 seconds", "10 seconds back",
        "restart video", "replay video", "start over", "play from beginning"
    ],

    "fullscreen": [
        "fullscreen", "full screen", "toggle fullscreen", "exit fullscreen",
        "theater mode", "theatre mode", "wide mode", "miniplayer", "mini player"
    ],

    "shorts": [
        "shorts", "short", "youtube shorts", "next short", "previous short",
        "like short", "swipe up", "swipe down", "open shorts", "play shorts",
        "pause short", "resume short"
    ],

    "loop": [
        "loop", "loop video", "repeat video", "repeat song", "toggle loop",
        "autoplay", "toggle autoplay", "turn on autoplay", "turn off autoplay"
    ],

    "chapter": [
        "next chapter", "previous chapter", "skip chapter", "last chapter"
    ],

    "social": [
        "like video", "dislike video", "subscribe", "copy link", "share video",
        "comments", "show comments", "description", "show description"
    ],

    "feed": [
        "trending", "subscriptions", "history", "watch history", "library",
        "watch later", "liked videos", "youtube music"
    ],

    "standby": [
        "sleep", "go to sleep", "sleep mode", "standby mode", "standby",
        "wake up", "hello jarvis", "hey jarvis", "hi jarvis", "wake up jarvis",
        "show gui", "hide gui", "take a rest"
    ],

    "startup": [
        "start on boot", "enable background startup", "disable background startup",
        "run on startup", "start with windows"
    ],

    "exam": [
        "exam", "exam mode", "exam on", "exam off", "exam mode on", "exam mode off",
        "activate exam mode", "start exam mode", "turn on exam mode", "turn off exam mode",
        "start exam", "stop exam", "turn on exam", "turn off exam", "online exam", "online exam mode",
        "inspect question", "scan question", "solve question", "solve this",
        "what is the answer", "read the answer", "read answer", "speak answer",
        "hide overlay", "close overlay", "show overlay", "inspect this",
        "check question", "analyze question", "read question", "solve screen",
        "find answer"
    ]
}


def is_actionable_command(cmd):
   
    cmd_lower = cmd.lower().strip()
    for category, phrases in COMMAND_KEYWORDS.items():
        for phrase in phrases:
            if len(phrase) <= 3:
                if re.search(r'\b' + re.escape(phrase) + r'\b', cmd_lower):
                    return True
            else:
                if phrase in cmd_lower:
                    return True
    return False



standby_mode = False


awaiting_feedback = False


command_queue = queue.Queue()
ready_to_listen = threading.Event()
ready_to_listen.clear()  # Wait until startup welcome finishes before opening mic
running = True

try:
    from GUI.bridge import bridge
    bridge.register_command_queue(command_queue)
    bridge.register_listening_event(ready_to_listen)
except Exception as e:
    print(f"Bridge notice: {e}")


def startup_welcome():
    ready_to_listen.clear()
    try:
        from GUI.bridge import bridge
        bridge.begin_task("Startup welcome")
    except Exception:
        pass
    try:
        welcome_phrases = [
            "Hello, welcome to the Jarvis world. All systems are online and ready.",
            "Hello, welcome to the Jarvis world. I am active and ready for your command.",
            "Hello, welcome to the Jarvis world. How can I assist you today?",
            "Greetings! Welcome to the Jarvis world. Systems are fully operational.",
        ]
        speak(random.choice(welcome_phrases))
    except Exception as e:
        print(f"Startup welcome notice: {e}")
    finally:
        time.sleep(0.55)
        try:
            from GUI.bridge import bridge
            bridge.end_task()
        except Exception:
            ready_to_listen.set()



def listener():
    global running
    while running:
        ready_to_listen.wait()
        if not running:
            break

        try:
            from GUI.bridge import bridge
            if not bridge.is_listening_allowed():
                time.sleep(0.15)
                continue
        except Exception:
            pass

        try:
            text = listen()
            if not running:
                break

            if text:
                # Block microphone listening immediately while task executes
                ready_to_listen.clear()
                command_queue.put(text)
        except Exception as e:
            print(f"Listener loop notice: {e}")
            time.sleep(0.3)



def processor():
    

    global running, awaiting_feedback, standby_mode
    while running:
        try:
            text = command_queue.get(timeout=0.2)
        except queue.Empty:
            continue

        try:
            ready_to_listen.clear()
            if text == "__NOT_UNDERSTOOD__":
                if not standby_mode:
                    speak("I don't understand, please say that again.")
                continue

            text_raw = str(text).strip()
            if not text_raw:
                continue

            try:
                from GUI.bridge import bridge
                bridge.begin_task(text_raw)
            except Exception:
                pass

            english_cmd, detected_lang, _ = process_input_speech(text_raw)
            user_lang = get_active_reply_language(detected_lang)
            cmd = english_cmd.lower().strip()
            print(f"[JARVIS Processor] Recognized: '{text_raw}' -> Intent: '{cmd}' (Lang: {user_lang}) [Standby: {standby_mode}]")

            try:
                from GUI.bridge import bridge
                if getattr(bridge, "last_user_input", "") != text_raw:
                    bridge.set_user_input(text_raw)
                bridge.set_state("processing")
            except Exception:
                pass

            # 2.1 Ignore phantom standalone numbers ('2020') or single-character noise (unless answering a clarifying question)
            if (cmd.isdigit() or len(cmd) <= 1) and not awaiting_feedback and not two_way_communicator.has_pending_clarification():
                print(f"[JARVIS] Discarding isolated noise/number: '{cmd}'")
                continue

           
            wake_phrases = [
                "hello jarvis", "hey jarvis", "hi jarvis", "ok jarvis", "okay jarvis",
                "wake up jarvis", "wake up", "activate jarvis", "start jarvis", "jarvis online",
                "hello jar", "hey jar", "hi jar", "jar", "javis", "hello javis"
            ]
            has_wake_trigger = any(w in cmd for w in wake_phrases) or "jarvis" in cmd or "javis" in cmd or cmd == "jar" or cmd.startswith("jar ") or cmd.endswith(" jar")

            
            if standby_mode:
                if not has_wake_trigger:
                    print(f"[JARVIS Standby] Ignored ambient audio: '{cmd}'")
                    continue
                else:
                    print(f"[JARVIS] Wake word detected! Waking up from background standby...")

                    # Strip wake phrases to see if there's an immediate command attached
                    stripped_cmd = cmd
                    for wp in wake_phrases:
                        stripped_cmd = stripped_cmd.replace(wp, " ").strip()
                    stripped_cmd = stripped_cmd.replace("jarvis", " ").replace("javis", " ").strip()
                    fillers = {"hey", "hello", "hi", "ok", "okay", "please", "mr", "sir", "wake", "up", "activate", "jar", "javis"}
                    remaining_tokens = [w for w in stripped_cmd.split() if w not in fillers]

                    if not remaining_tokens:
                        standby_mode = False
                        show_gui()
                        
                        welcome()
                        continue
                    else:
                        
                        cmd = " ".join(remaining_tokens).strip()
                        print(f"[JARVIS] Woke up with compound command: '{cmd}'")
                        standby_mode = False
                        
                        if any(w in cmd for w in ["exam", "screen", "inspect", "scan question", "solve this", "solve question", "look at my screen", "see my screen"]):
                            print("[JARVIS] Stealth Exam Mode requested - keeping main GUI hidden.")
                        else:
                            show_gui()

           
            # Preserve raw command before wake-word stripping so "stop jarvis" / "good night jarvis" still match
            cmd_before_wake_strip = cmd

            # Normalize wake-word & polite STT variations before pending-clarification or routing checks
            wake_variants = ["jarvis", "jervis", "javis", "jarvish", "jarves", "jarvas"]
            if any(v in cmd for v in wake_variants) or cmd.startswith("jar ") or cmd.endswith(" jar"):
                clean_cmd = cmd
                for v in wake_variants:
                    clean_cmd = re.sub(r"\b" + re.escape(v) + r"\b", " ", clean_cmd)
                clean_cmd = re.sub(r"\bjar\b", " ", clean_cmd).strip()
                clean_cmd = re.sub(r"\s+", " ", clean_cmd).strip()
                fillers = {"hey", "hello", "hi", "ok", "okay", "please", "mr", "sir", "wake", "up", "there"}
                remaining_tokens = [w for w in clean_cmd.split() if w not in fillers]
                if not remaining_tokens:
                    welcome()
                    continue
                cmd = " ".join(remaining_tokens).strip()

            cmd = re.sub(r"^(?:please|can\s+you|could\s+you|would\s+you|kindly|just)\s+", "", cmd).strip()

            if two_way_communicator.has_pending_clarification():
                # Do not swallow clear top-level coding/app/folder commands into a stale pending question
                try:
                    from head.code_generator import is_coding_command
                    if is_coding_command(cmd) or cmd.startswith(("open ", "close ", "make ", "create ", "write ")):
                        two_way_communicator.state.reset_pending()
                except Exception:
                    pass
            if two_way_communicator.has_pending_clarification():
                handled, reply = two_way_communicator.resolve_pending_answer(cmd, user_lang)
                if handled:
                    if reply:
                        speak(reply, lang=user_lang)
                    continue


            if awaiting_feedback:
                affirmative_words = {"yes", "yeah", "yep", "right", "good", "correct", "perfect", "true", "exactly", "sure", "ok", "okay", "fine"}
                negative_words = {"no", "nope", "not", "wrong", "incorrect", "retry", "again"}
                cmd_words = set(cmd.split())

                if any(w in cmd_words for w in affirmative_words) or any(p in cmd for p in ["it's good", "its good", "it is good", "what i wanted", "thats it", "that's it", "is ok", "it is ok", "its ok", "that is ok", "result is ok"]):
                    glad_msg = translate_response("Glad to hear that! Standing by for your next command.", user_lang)
                    speak(glad_msg, lang=user_lang)
                    awaiting_feedback = False
                    continue
                elif any(w in cmd_words for w in negative_words) or any(p in cmd for p in ["not this", "not right", "not what i wanted", "search again", "not ok", "is not ok"]):
                    retry_msg = translate_response("Understood. Please tell me what you would like me to search or do.", user_lang)
                    speak(retry_msg, lang=user_lang)
                    awaiting_feedback = False
                    continue
                else:
                    awaiting_feedback = False

            
            sleep_triggers = [
                "go to sleep", "sleep jarvis", "sleep mode", "standby mode",
                "enter standby", "standby", "take a rest"
            ]
            if any(s in cmd for s in sleep_triggers) or cmd in ["sleep", "good night jarvis"] or cmd_before_wake_strip in ["sleep jarvis", "good night jarvis"]:
                print("[JARVIS] Sleep/Exit command received. Shutting down...")
                sleep_msg = translate_response("Good night sir, shutting down. Have a wonderful time.", user_lang)
                speak(sleep_msg, lang=user_lang)
                running = False
                os._exit(0)

           
            if any(w in cmd for w in ["show gui", "open gui", "show window", "open window", "show interface"]):
                show_gui()
                speak("Interface is now visible.")
                continue

            if any(w in cmd for w in ["hide gui", "close gui", "hide window", "minimize window", "hide interface"]):
                hide_gui()
                speak("Interface minimized to background.")
                continue

            # 2.55 Exam Mode Commands & Stealth Handling
            try:
                from head.exam_mode import handle_exam_mode_command, exam_manager
                if handle_exam_mode_command(cmd):
                    continue
                # If Exam Mode is actively running, handle all question solving silently without opening browser tabs
                if exam_manager.is_active:
                    from head.exam_mode import parse_question_data, solve_question
                    # If command asks to inspect/capture/answer from screen, trigger screen capture without switching tabs
                    if any(w in cmd.lower() for w in ["screen", "inspect", "see", "seen", "look", "scan", "capture", "captcher", "display", "option", "right", "correct", "analyze", "analyse"]):
                        threading.Thread(target=exam_manager.inspect_and_solve, daemon=True, name="ExamInspectWorker").start()
                        continue
                    q_data = parse_question_data(cmd)
                    solved = solve_question(q_data)
                    exam_manager.last_result = solved
                    if exam_manager.overlay:
                        exam_manager.overlay.update_content(solved)
                        exam_manager.overlay.show()
                    # Safety Mode: For MCQs, keep 100% SILENT (just blink the answer on HUD)!
                    # For non-MCQ questions (SAQ/Math), speak if asked verbally
                    if solved.get("question_type") != "MCQ":
                        if any(cmd.startswith(p) for p in ["what", "who", "where", "when", "how", "solve", "evaluate", "calculate", "is "]):
                            exam_manager.read_answer()
                    else:
                        print("[Safety Mode] MCQ question: Audio suppressed. Blinking answer on HUD.")
                    continue
            except Exception as e:
                print(f"Exam Mode command notice: {e}")

            # 2.56 Standalone Screen Capture & Screen Reading (works even when Exam Mode is OFF)
            is_screenshot_req = any(
                k in cmd for k in (
                    "screenshot", "capture screen", "capture my screen", "capture my laptop screen",
                    "captcher my screen", "captcher my laptop screen", "take a screenshot",
                )
            )
            is_screen_read_req = any(
                k in cmd for k in (
                    "see my screen", "seen my screen", "look at my screen", "read my screen",
                    "what is on my screen", "inspect my screen", "scan my screen",
                )
            )
            if is_screenshot_req or is_screen_read_req:
                try:
                    import datetime as _dt
                    from head.exam_mode import capture_screen, extract_text_from_image
                    img = capture_screen()
                    if img is None:
                        speak(translate_response("I could not capture the screen right now, sir.", user_lang), lang=user_lang)
                        continue
                    shot_dir = os.path.join(PROJECT_ROOT, "Projects", "Screenshots")
                    os.makedirs(shot_dir, exist_ok=True)
                    shot_path = os.path.join(shot_dir, f"screenshot_{_dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
                    img.save(shot_path)
                    if is_screenshot_req and not is_screen_read_req:
                        speak(translate_response(f"Screenshot captured and saved as {os.path.basename(shot_path)}.", user_lang), lang=user_lang)
                        continue
                    ocr_txt = (extract_text_from_image(img) or "").strip()
                    if ocr_txt:
                        from head.ai_engine import generate_gemini_text
                        gem_summary, st = generate_gemini_text(
                            f"The user asked: '{cmd}'. Summarize what is on their screen in 1 to 2 short plain spoken sentences:\n{ocr_txt[:1500]}",
                            max_tokens=160,
                            temperature=0.2,
                            timeout_sec=6.0,
                        )
                        ans = gem_summary if (gem_summary and st == 200) else f"I can see on your screen: {ocr_txt[:180]}"
                    else:
                        ans = f"I captured your screen and saved it as {os.path.basename(shot_path)}, but no readable text was detected."
                    speak(translate_response(ans, user_lang), lang=user_lang)
                    continue
                except Exception as e:
                    print(f"Screen capture notice: {e}")
                    speak(translate_response("I encountered an issue capturing your screen, sir.", user_lang), lang=user_lang)
                    continue

            
            
            startup_triggers = [
                "enable background startup", "enable startup", "start on boot",
                "start with windows", "run on startup", "auto start on boot",
                "enable auto start", "turn on background startup", "on background",
                "background on", "disable background startup", "disable startup",
                "remove from startup", "stop starting with windows", "disable auto start",
                "off background", "off the background", "turn off background",
                "turn off the background", "background off", "disable background",
                "stop background startup", "stop auto start", "turn off auto start"
            ]
            if any(w in cmd for w in startup_triggers):
                speak("Jarvis is configured to run only when you open main.py. Background auto-start is disabled.")
                continue

            # 3. Explicit language switch commands ("speak in Hindi", "speak in Bengali", "speak in Spanish", etc.)
            switched, conf, target_lang = check_language_switch_command(text_raw)
            if switched:
                user_lang = target_lang
                speak(conf, lang=target_lang)
                continue

            if cmd in {"stop listening", "turn off mic", "turn off microphone", "mute mic", "mute microphone", "mic off"}:
                try:
                    from GUI.bridge import bridge
                    bridge.set_mic_enabled(False)
                except Exception:
                    pass
                speak(translate_response("Microphone stopped. Click Start Listening when you want to talk, or type below.", user_lang), lang=user_lang)
                continue

            # 4. System Exit keywords (for shutting down JARVIS completely)
            system_shutdown_triggers = {
                "exit", "bye", "goodbye", "good bye", "quit", "shut down", "shut down jarvis",
                "stop jarvis", "exit jarvis", "quit jarvis", "terminate jarvis",
                "turn off jarvis"
            }
            if cmd in system_shutdown_triggers or cmd_before_wake_strip in system_shutdown_triggers:
                print("[JARVIS] Exit command received. Shutting down...")
                make_wish()
                running = False
                os._exit(0)

            # 5. Greetings & Wake Word handling (when already awake)
            pure_greetings = {
                "hello", "hi", "hey", "halo", "namaste", "greetings",
                "good morning", "good afternoon", "good evening", "good day",
                "hello jarvis", "hey jarvis", "hi jarvis", "ok jarvis", "okay jarvis",
                "wake up jarvis", "wake up", "jarvis online", "jarvis",
                "hello there", "hi there", "hey there",
                "hello jar", "hey jar", "hi jar", "jar", "javis", "hello javis", "hey javis"
            }
            if cmd in pure_greetings:
                welcome()
                continue

            if cmd in ["how are you", "how are you doing", "how do you do", "are you there", "you there"]:
                status_msg = translate_response("I am functioning at peak performance, sir! How can I assist you today?", user_lang)
                speak(status_msg, lang=user_lang)
                continue

            if cmd in ["who are you", "what are you", "what is your name"]:
                identity_msg = translate_response("I am Jarvis, your personal artificial intelligence assistant. Systems are fully operational and ready for your command.", user_lang)
                speak(identity_msg, lang=user_lang)
                continue

            # 5.5 Incomplete Action Commands & Proactive Clarification
            # (e.g. User said "open", "play", "search", "solve", "explain" without details)
            is_inc, clar_q = two_way_communicator.check_incomplete_command(cmd, user_lang)
            if is_inc and clar_q:
                speak(clar_q, lang=user_lang)
                continue

            # 5.7 Automated PowerPoint (.pptx) Presentation Generator
            try:
                from head.ppt_generator import handle_ppt_command
                if handle_ppt_command(cmd, user_lang):
                    continue
            except Exception as e:
                print(f"PPT generator error: {e}")

            # 5.8 Automated VS Code Project Creation & Code Generation
            try:
                from head.code_generator import handle_coding_command
                if handle_coding_command(cmd, user_lang):
                    continue
            except Exception as e:
                print(f"Code generator error: {e}")

            # 6. Unified Application, Tab & Website Open / Close Engine
            try:
                from head.app_manager import handle_open_or_close_command
                handled, _ = handle_open_or_close_command(cmd, user_lang)
                if handled:
                    continue
            except Exception as e:
                print(f"App manager error: {e}")

            # 6.2 Dedicated New Tab / Other Tab commands
            new_tab_triggers = [
                "open other tab", "open another tab", "open new tab", "open a new tab",
                "open a other tab", "open in other tab", "open in another tab", "new tab", "another tab", "other tab"
            ]
            if cmd in new_tab_triggers:
                try:
                    from head.browser_controller import open_new_browser_tab, push_site
                    speak("Opening a new tab")
                    push_site("google")
                    open_new_browser_tab("https://www.google.com")
                    continue
                except Exception as e:
                    print(f"New tab notice: {e}")

            # 6.3 Dedicated Open Google commands (preserves existing tabs in a new tab)
            if any(cmd.startswith(p) for p in [
                "open google", "launch google", "start google", "go to google", "show google"
            ]):
                try:
                    from head.browser_controller import open_new_browser_tab, push_site
                    speak("Opening Google in a new tab")
                    push_site("google")
                    open_new_browser_tab("https://www.google.com")
                    continue
                except Exception as e:
                    print(f"Open Google notice: {e}")

            # 6.5 Dedicated Open YouTube command (Standalone or Compound: "open youtube and play X", "open youtube other tab")
            if any(cmd.startswith(p) for p in [
                "open youtube", "launch youtube", "start youtube", "go to youtube",
                "show youtube", "access youtube", "play youtube"
            ]):
                try:
                    from head.youtube_automation import handle_youtube_command
                    if handle_youtube_command(cmd):
                        continue
                except Exception as e:
                    print(f"Open YouTube notice: {e}")

            # 6.6 Complete YouTube Voice Automation (Play, Pause, Skip Ads, Next, Prev, Back, Vol, Speed, Results)
            try:
                from head.youtube_automation import handle_youtube_command
                if handle_youtube_command(cmd):
                    continue
            except Exception as e:
                print(f"YouTube automation notice: {e}")

            # 7. In-browser / contextual search (e.g. after opening Google/YouTube, search topic)
            if cmd.startswith("search ") or "search for " in cmd or "search on " in cmd:
                brain(cmd)
                continue

            # 7.5 Google & Browser Automation (Modes: AI/Images/Videos/News/Shopping/All, Download, Preview, Scroll)
            try:
                from head.google_automation import handle_google_automation_command
                if handle_google_automation_command(cmd):
                    continue
            except Exception as e:
                print(f"Google automation notice: {e}")

            # 7.8 Local-First RAG Knowledge Base (Data/Brain_data/qna_data.txt + local docs)
            # Runs strictly BEFORE Wikipedia / Google unless query is a live-sensor or direct action.
            live_or_action_terms = ("weather", "forecast", "temperature", "climate", "rain", "cpu", "ram", "disk", "time", "date", "news", "joke")
            is_live_or_action = (
                any(re.search(r"\b" + re.escape(t) + r"\b", cmd) for t in live_or_action_terms)
                or cmd.startswith(("open ", "close ", "play ", "pause", "skip", "next", "previous", "volume ", "speed ", "scroll ", "search "))
            )
            if not is_live_or_action:
                try:
                    from head.rag_engine import query_local_rag
                    rag_ans, rag_conf, rag_src = query_local_rag(cmd, use_llm_synthesis=True)
                    if (not rag_ans or rag_conf < 0.56) and text_raw.lower().strip() != cmd:
                        rag_ans, rag_conf, rag_src = query_local_rag(text_raw, use_llm_synthesis=True)
                    if rag_ans and rag_conf >= 0.56:
                        reply = translate_response(rag_ans, user_lang)
                        speak(reply, lang=user_lang)
                        print(f"[LocalRAG] Answered from {rag_src} (conf={rag_conf:.2f}): {rag_ans}")
                        continue
                except Exception as e:
                    print(f"Local RAG notice: {e}")

            # 7.9 Check Academic / Math / Educational / Universal Knowledge Inquiries
            is_inquiry = (
                any(cmd.startswith(p) for p in [
                    "what", "who", "when", "where", "why", "how", "explain",
                    "describe", "define", "difference", "calculate", "solve",
                    "derivative", "integral", "limit", "differentiate", "integrate"
                ]) or
                any(p in cmd for p in [
                    "derivative of", "integral of", "limit of", "factorial",
                    "choose", "permute", "gcd of", "lcm of", "deadlock",
                    "polymorphism", "acid properties", "tcp and udp"
                ])
            )
            if is_inquiry:
                try:
                    from head.academic_solver import answer_academic_question
                    ans_text, category, conf = answer_academic_question(cmd)
                    if ans_text and conf >= 0.60:
                        reply = translate_response(ans_text, user_lang)
                        speak(reply, lang=user_lang)
                        print(f"[AcademicSolver] Answered ({category}, conf={conf:.2f}): {ans_text}")
                        continue
                except Exception as e:
                    print(f"Academic solver inquiry notice: {e}")

            # 8. Actionable command keywords (play, open, weather, cpu, joke, etc.)
            if is_actionable_command(cmd):
                brain(cmd)
                continue

            # 8.5 Academic & Universal Knowledge Engine (General academic topics and queries)
            try:
                from head.academic_solver import answer_academic_question
                ans_text, category, conf = answer_academic_question(cmd)
                if ans_text and conf >= 0.60:
                    reply = translate_response(ans_text, user_lang)
                    speak(reply, lang=user_lang)
                    print(f"[AcademicSolver] Answered ({category}, conf={conf:.2f}): {ans_text}")
                    continue
            except Exception as e:
                print(f"Academic solver fallback notice: {e}")

            # 9. High-confidence Q&A dataset fallback (never guesses on low-confidence partial matches)
            answered = False
            with _brain_lock:
                _vec, _x_mat, _ds = vectorizer, X, dataset
            if _vec is not None and _x_mat is not None and _ds:
                try:
                    answer, conf = get_answer(cmd, _vec, _x_mat, _ds, with_confidence=True)
                    if answer and conf >= 0.62:
                        reply = translate_response(answer, user_lang)
                        speak(reply, lang=user_lang)
                        answered = True
                except Exception as e:
                    print(f"Q&A lookup notice: {e}")

            if answered:
                continue

            # 10. Two-Way Conversational Dialogue Engine & Active Clarification
            # Answers any query (chit-chat, emotions, philosophy, GK, technical)
            # or actively asks a clarifying question if not understood!
            try:
                handled, conv_reply = two_way_communicator.handle_conversation(cmd, user_lang)
                if handled and conv_reply:
                    speak(conv_reply, lang=user_lang)
                    continue
            except Exception as e:
                print(f"Two-way dialogue notice: {e}")

            # 11. Fallback execution via brain
            try:
                brain(cmd)
            except Exception:
                # If JARVIS does not understand, ask a helpful clarifying question:
                clarify_msg = translate_response("I didn't quite catch what you'd like me to do, sir. Would you like me to answer a question, open a site, or play a video?", user_lang)
                speak(clarify_msg, lang=user_lang)

        except Exception as e:
            print(f"Processor error: {e}")
            speak("I don't understand, please say that again.")
        finally:
            command_queue.task_done()
            # Task and speech are completely finished; pause briefly so speaker echo decays
            time.sleep(0.45)
            try:
                from GUI.bridge import bridge
                bridge.end_task()
            except Exception:
                ready_to_listen.set()



# ------------------ MAIN ------------------
if __name__ == "__main__":
    print("[JARVIS] Starting JARVIS in interactive mode...")
    standby_mode = False

    # Start listening & processing worker threads
    brain_thread = threading.Thread(target=init_brain_model, daemon=True, name="JarvisBrainInit")
    listener_thread = threading.Thread(target=listener, daemon=True, name="JarvisListener")
    processor_thread = threading.Thread(target=processor, daemon=True, name="JarvisProcessor")

    brain_thread.start()
    listener_thread.start()
    processor_thread.start()

    # Greet user upon launch
    welcome_thread = threading.Thread(target=startup_welcome, daemon=True, name="JarvisWelcome")
    welcome_thread.start()

    # Launch GUI on main thread
    try:
        start_gui(hidden=False)
    except KeyboardInterrupt:
        print("\nJARVIS shutting down...")
    except Exception as e:
        print(f"GUI notice: {e}")
        # Run console loop if GUI is unavailable
        try:
            while running:
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("\nJARVIS shutting down...")
    finally:
        running = False
        os._exit(0)