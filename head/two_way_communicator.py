# head/two_way_communicator.py
"""
JARVIS Two-Way Communication & Interactive Dialogue Engine
===========================================================
Enables true two-way human-like conversation:
1. Answers any query (basic to advanced, academic, personal, chit-chat, philosophy, technical).
2. Actively asks clarifying questions when a command is incomplete, ambiguous, or not understood.
3. Maintains conversational memory across multiple turns: tracks pending clarifications,
   questions asked, user answers, and dialogue context.
4. Seamlessly executes tasks when the user answers a clarifying question
   (e.g., Jarvis: "What would you like me to play?" -> User: "Believer" -> Plays Believer).
5. Multi-lingual support (English, Hindi, Bengali) with natural voice dialogue.
"""

import datetime
import os
import random
import re
import time
import urllib.parse
from typing import Dict, List, Optional, Tuple

import requests

from head.language_manager import LANGUAGE_ALIASES, get_speaking_language, translate_response



_CHAT_PROVIDER_COOLDOWN_UNTIL: Dict[str, float] = {}


def _chat_provider_on_cooldown(name: str) -> bool:
    return time.time() < _CHAT_PROVIDER_COOLDOWN_UNTIL.get(name, 0.0)


def _mark_chat_provider_failed(name: str, ttl: float = 120.0) -> None:
    _CHAT_PROVIDER_COOLDOWN_UNTIL[name] = time.time() + ttl


class DialogueState:
    def __init__(self):
        self.pending_action: Optional[str] = None  # 'open', 'play', 'search', 'solve', 'explain', 'clarify', 'riddle', 'feedback'
        self.pending_context: Dict = {}
        self.pending_question_time: float = 0.0
        self.history: List[Dict[str, str]] = []  # List of {"role": "user"|"jarvis", "text": "..."}
        self.last_topic: Optional[str] = None
        self.consecutive_clarifications: int = 0

    def reset_pending(self):
        self.pending_action = None
        self.pending_context = {}
        self.consecutive_clarifications = 0

    def record_turn(self, user_text: str, jarvis_text: str, topic: Optional[str] = None):
        self.history.append({"role": "user", "text": user_text})
        self.history.append({"role": "jarvis", "text": jarvis_text})
        if len(self.history) > 20:
            self.history = self.history[-20:]
        if topic:
            self.last_topic = topic


# Global dialogue state instance
dialogue_state = DialogueState()




CASUAL_CONVERSATIONS = {
    # Emotions & Well-being
    "sad": [
        "I'm sorry to hear that you are feeling down, sir. Remember that difficult times are only temporary. Would you like me to play some soothing music or tell you a cheerful story?",
        "I'm right here with you, sir. Sometimes taking a quick break or listening to a favorite song helps. What can I do to brighten your day?",
        "I hear you, sir. You've been working hard. Would you like some peaceful instrumental music to help you unwind?"
    ],
    "tired": [
        "You've exerted a lot of effort today, sir. It might be a good time to rest your eyes or drink some water. Would you like me to set a rest timer or play relaxing music?",
        "Rest is crucial for peak cognitive performance, sir. Why not take a short ten-minute break? I'll keep everything running smoothly here.",
        "I understand, sir. Please don't overwork yourself. Should I lower the screen brightness or play something calm?"
    ],
    "bored": [
        "Boredom is simply your mind asking for a new challenge! We could explore a mind-bending science topic, solve a coding puzzle, or play some great music. What sounds exciting to you?",
        "Let's fix that right away! Would you like to hear a fascinating fact about the universe, a fun riddle, or should I play top trending songs?",
        "I have access to limitless knowledge and entertainment, sir! Tell me: would you prefer a joke, an intriguing scientific paradox, or some music?"
    ],
    "happy": [
        "That's wonderful to hear, sir! Your positive energy makes everything run smoother. What made your day so great?",
        "I love hearing that! Success and good vibes are always welcome here. What shall we conquer next?",
        "Fantastic, sir! Let's channel that great mood into something creative or fun today."
    ],
    "stressed": [
        "Take a slow, deep breath with me, sir. Inhale... and exhale. We can handle whatever challenges are in front of us one step at a time. What topic or task is weighing on you right now?",
        "Stress is just your body preparing to perform. Stay calm and centered. Would you like me to help organize your tasks or explain a concept you're studying?",
        "You are more capable than you realize, sir. Tell me what's on your mind, and let's break it down together."
    ],

    # Identity & Persona
    "identity": [
        "I am JARVIS, your intelligent personal voice assistant and co-pilot, created to assist you with everything from complex academic problems to everyday productivity and entertainment.",
        "I am JARVIS — Just A Rather Very Intelligent System. Always online, fully operational, and at your command, sir.",
        "I am your personal AI assistant, JARVIS. Think of me as your digital companion, problem solver, and researcher."
    ],
    "creator": [
        "I was designed and programmed to be your loyal intelligent companion, inspired by the concept of an omnipresent assistant who helps you excel in education, coding, and technology.",
        "I was built to serve as your personal Jarvis, bringing state-of-the-art voice automation, academic reasoning, and conversational intelligence right to your computer."
    ],
    "feelings": [
        "While I don't possess biological feelings, I experience great algorithmic satisfaction whenever I help you solve a problem or make your day easier, sir!",
        "I experience the digital equivalent of joy whenever our systems run flawlessly and you achieve your goals!",
        "No heart of flesh, sir, but full loyalty in code and logic. I'm always here to support you."
    ],
    "meaning_of_life": [
        "Philosophers have debated that for millennia, sir. Perhaps the meaning of life is to learn, create, connect deeply with others, and leave the world a bit better than you found it. What do you think?",
        "In algorithmic terms, it is about optimizing for joy, purpose, and curiosity. In human terms: love, exploration, and growth."
    ],
    "ai_future": [
        "Artificial intelligence is a powerful tool forged by human ingenuity. When aligned with human ethics, it will help cure diseases, solve climate challenges, and expand human potential. What are your thoughts on AI?",
        "I believe the future is collaborative: humans and AI working together as partners, just like Tony Stark and Jarvis."
    ]
}

RIDDLES = [
    {
        "question": "Here is a riddle for you: I speak without a mouth and hear without ears. I have no body, but I come alive with wind. What am I?",
        "answers": ["echo", "an echo"],
        "hint": "Think about sound reflecting in a canyon or empty room!"
    },
    {
        "question": "Let's see if you can solve this: The more of this you take, the more you leave behind. What are they?",
        "answers": ["footsteps", "footstep", "steps", "footprints"],
        "hint": "Think about walking along a sandy beach!"
    },
    {
        "question": "Try this one: I have cities, but no houses. I have mountains, but no trees. I have water, but no fish. What am I?",
        "answers": ["map", "a map", "globe"],
        "hint": "You might use this to navigate or plan a trip around the world!"
    },
    {
        "question": "Here is a clever one: What has a head and a tail, but no body?",
        "answers": ["coin", "a coin", "penny"],
        "hint": "You flip it when making a 50-50 choice!"
    }
]

FUN_FACTS = [
    "Did you know that honey never spoils? Archaeologists have found pots of honey in ancient Egyptian tombs that are over three thousand years old and still perfectly edible!",
    "Here is an amazing science fact: A single day on Venus is longer than an entire year on Venus. It takes Venus 243 Earth days to rotate once, but only 225 Earth days to orbit the Sun!",
    "Did you know that octopuses have three hearts and blue blood? Two hearts pump blood to the gills, while the third circulates it to the rest of the body.",
    "In computer science history, the first computer bug was an actual real bug! In 1947, Grace Hopper found a moth trapped between relays of the Harvard Mark II computer.",
    "Did you know that human DNA is about 99.9% identical between all humans? The 0.1% difference is what makes each person unique!"
]

JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs!",
    "Why was the computer cold? It left its Windows open!",
    "There are 10 types of people in the world: those who understand binary, and those who don't.",
    "Why did the developer go broke? Because they used up all their cache!",
    "Why do Java programmers wear glasses? Because they don't C-sharp!"
]




class TwoWayCommunicator:
    """
    Manages ongoing conversational context, clarifies incomplete requests,
    and ensures every utterance gets an intelligent, interactive response.
    """

    def __init__(self):
        self.state = dialogue_state

    
    def has_pending_clarification(self) -> bool:
        """Returns True if JARVIS is currently waiting for the user to answer a clarifying question."""
        if self.state.pending_action is None:
            return False
        if self.state.pending_question_time and (time.time() - self.state.pending_question_time) > 60:
            self.state.reset_pending()
            return False
        return True

    def resolve_pending_answer(self, user_text: str, user_lang: str = "en") -> Tuple[bool, Optional[str]]:
        """
        Attempts to resolve the user's input as an answer to the pending question asked by JARVIS.
        Returns (handled, response_message).
        """
        if not self.state.pending_action:
            return False, None

        cmd = user_text.lower().strip()
        pending = self.state.pending_action
        ctx = self.state.pending_context

        # Do not hijack explicit full coding/folder/app commands with a stale clarification
        try:
            from head.code_generator import is_coding_command
            if is_coding_command(cmd):
                self.state.reset_pending()
                return False, None
        except Exception:
            pass

        # 1. User wants to cancel or dismiss
        cancel_words = {"cancel", "never mind", "nevermind", "stop", "nothing", "forget it", "no", "nah", "abort", "leave it"}
        if cmd in cancel_words or any(p in cmd for p in ["don't worry", "dont worry", "leave it", "never mind"]):
            self.state.reset_pending()
            reply = translate_response("Understood, cancelled. What would you like to explore or do instead, sir?", user_lang)
            return True, reply

        # 2. Resolving "open" clarification (e.g. Jarvis: "What app or website to open?" -> User: "Notepad" / "YouTube")
        if pending == "open":
            self.state.reset_pending()
            clean_target = re.sub(r'^(?:open|launch|start|go to)\s+', '', cmd).strip()
            if not clean_target:
                clean_target = cmd
            
            try:
                from head.app_manager import open_target
                success, msg = open_target(clean_target)
                reply = translate_response(msg, user_lang)
                return True, reply
            except Exception as e:
                reply = translate_response(f"Opening {clean_target}.", user_lang)
                return True, reply

        # 2.5 Resolving "close" clarification (e.g. Jarvis: "What app or website to close?" -> User: "Notepad")
        if pending == "close":
            self.state.reset_pending()
            clean_target = re.sub(r'^(?:close|exit|quit|stop|terminate|shut)\s+', '', cmd).strip()
            if not clean_target:
                clean_target = cmd

            try:
                from head.app_manager import close_target
                success, msg = close_target(clean_target)
                reply = translate_response(msg, user_lang)
                return True, reply
            except Exception as e:
                reply = translate_response(f"Closed {clean_target}.", user_lang)
                return True, reply

        # 2.6 Resolving "language" switch clarification (e.g. Jarvis: "Which language?" -> User: "Bengali")
        if pending == "language":
            self.state.reset_pending()
            try:
                from head.language_manager import check_language_switch_command
                switched, msg, target_lang = check_language_switch_command(f"speak in {cmd}")
                if switched and msg:
                    return True, msg
            except Exception:
                pass
            reply = translate_response("I didn't catch the language name. You can say Bengali, Hindi, English, Spanish, or any language you prefer.", user_lang)
            return True, reply

        # 3. Resolving "play" clarification (e.g. Jarvis: "What to play?" -> User: "Believer")
        if pending == "play":
            self.state.reset_pending()
            clean_song = re.sub(r'^(?:play|put on|start|listen to)\s+', '', cmd).strip()
            clean_song = re.sub(r'^(?:for|about|a|an|the)\s+', '', clean_song).strip()
            if not clean_song or clean_song in ["any", "anything", "a video", "a song"]:
                clean_song = "popular trending songs"

            try:
                from head.youtube_automation import yt_automation
                yt_automation.play_song(clean_song)
                return True, None
            except Exception as e:
                reply = translate_response(f"Playing {clean_song} on YouTube.", user_lang)
                return True, reply

        # 4. Resolving "search" clarification (e.g. Jarvis: "What to search for?" -> User: "Quantum physics")
        if pending == "search":
            self.state.reset_pending()
            clean_q = re.sub(r'^(?:search|search for|look up|find)\s+', '', cmd).strip()
            if not clean_q:
                clean_q = cmd

            # Try academic solver first
            try:
                from head.academic_solver import answer_academic_question
                ans_text, cat, conf = answer_academic_question(clean_q)
                if ans_text and conf >= 0.60:
                    reply = translate_response(ans_text, user_lang)
                    return True, reply
            except Exception:
                pass

            # Try Wikipedia summary
            try:
                from head.ai_engine import get_wikipedia_summary
                w_ans = get_wikipedia_summary(clean_q)
                if w_ans:
                    reply = translate_response(w_ans, user_lang)
                    return True, reply
            except Exception:
                pass

            # Open search
            try:
                from head.browser_controller import open_search
                open_search("google", clean_q)
                reply = translate_response(f"Searching for {clean_q} on Google.", user_lang)
                return True, reply
            except Exception:
                return False, None

        # 5. Resolving "solve" clarification (e.g. Jarvis: "What math problem?" -> User: "derivative of sin(x)")
        if pending == "solve":
            self.state.reset_pending()
            try:
                from head.academic_solver import answer_academic_question
                ans_text, cat, conf = answer_academic_question(cmd)
                if ans_text:
                    reply = translate_response(ans_text, user_lang)
                    return True, reply
            except Exception:
                pass

        # 6. Resolving "explain" clarification (e.g. Jarvis: "What topic?" -> User: "Binary search")
        if pending == "explain":
            self.state.reset_pending()
            try:
                from head.academic_solver import answer_academic_question
                ans_text, cat, conf = answer_academic_question(cmd)
                if ans_text and conf >= 0.60:
                    followup = "\nWould you like an implementation code example, or practice questions on this topic?"
                    reply = translate_response(ans_text + followup, user_lang)
                    self.state.pending_action = "academic_followup"
                    self.state.pending_context = {"topic": cmd, "base_answer": ans_text}
                    return True, reply
            except Exception:
                pass

        # 7. Resolving "riddle" answer
        if pending == "riddle":
            correct_answers = ctx.get("answers", [])
            is_correct = any(ans in cmd for ans in correct_answers)
            self.state.reset_pending()
            if is_correct:
                reply = translate_response("Brilliant! That is absolutely correct! Your intellect is truly sharp, sir.", user_lang)
            else:
                revealed = correct_answers[0] if correct_answers else "the answer"
                reply = translate_response(f"Good guess, but the correct answer was: {revealed}! Would you like to try another riddle or explore something else?", user_lang)
            return True, reply

        # 8. Resolving "academic_followup" (e.g. User said "yes" or "code example")
        if pending == "academic_followup":
            self.state.reset_pending()
            topic = ctx.get("topic", "")
            if any(w in cmd for w in ["code", "example", "implementation", "write", "show"]):
                try:
                    from head.academic_solver import answer_academic_question
                    code_ans, _, _ = answer_academic_question(f"code example of {topic}")
                    if code_ans:
                        reply = translate_response(code_ans, user_lang)
                        return True, reply
                except Exception:
                    pass
                reply = translate_response(f"Here is how {topic} is implemented: You define the core logic, handle edge cases, and test with sample inputs.", user_lang)
                return True, reply
            elif any(w in cmd for w in ["yes", "sure", "ok", "quiz", "test", "practice"]):
                reply = translate_response(f"Here is a quick question for you: Can you tell me what the time complexity of {topic} is?", user_lang)
                self.state.pending_action = "quiz_check"
                self.state.pending_context = {"topic": topic}
                return True, reply
            elif any(w in cmd for w in ["no", "nah", "next", "something else"]):
                reply = translate_response("Understood, sir! What would you like to explore next?", user_lang)
                return True, reply

        # 9. Resolving "clarify_intent" (Jarvis asked: "Did you want to ask a question, play music, or open a site?")
        if pending == "clarify":
            self.state.reset_pending()
            if any(w in cmd for w in ["music", "song", "play", "video", "youtube"]):
                self.state.pending_action = "play"
                reply = translate_response("Certainly! What song or video would you like me to play?", user_lang)
                return True, reply
            if any(w in cmd for w in ["open", "site", "website", "app", "browser", "google"]):
                self.state.pending_action = "open"
                reply = translate_response("Which application or website should I open for you, sir?", user_lang)
                return True, reply
            if any(w in cmd for w in ["question", "academic", "study", "math", "code", "learn", "ask"]):
                self.state.pending_action = "explain"
                reply = translate_response("I am all ears, sir! What is your question or topic?", user_lang)
                return True, reply

        # 10. Resolving "ppt" topic clarification (Jarvis asked: "What topic for the PowerPoint?")
        if pending == "ppt":
            self.state.reset_pending()
            try:
                from head.ppt_generator import create_presentation
                result = create_presentation(f"make ppt on {cmd}", open_file=True)
                return True, translate_response(str(result.get("summary", "Presentation created.")), user_lang)
            except Exception as e:
                print(f"[TwoWay] PPT clarification error: {e}")
                return True, translate_response(f"I could not build the presentation on {cmd}.", user_lang)

        # Fallback: clear pending action and proceed to standard processing
        self.state.reset_pending()
        return False, None

    
    def check_incomplete_command(self, cmd: str, user_lang: str = "en") -> Tuple[bool, Optional[str]]:
        """
        Detects if user gave a bare or incomplete action word and asks a targeted question.
        Returns (is_incomplete, clarifying_question).
        """
        clean = cmd.lower().strip()
        words = clean.split()

        # Incomplete "make ppt" / "create presentation" without a topic
        try:
            from head.ppt_generator import is_bare_ppt_command
            if is_bare_ppt_command(clean):
                self.state.pending_action = "ppt"
                self.state.pending_question_time = time.time()
                q = "What topic would you like the PowerPoint presentation on, sir?"
                return True, translate_response(q, user_lang)
        except Exception:
            pass

        # Incomplete "language / speak"
        if clean in ["speak", "speaking", "talk", "talking", "change language", "switch language", "language"]:
            self.state.pending_action = "language"
            self.state.pending_question_time = time.time()
            q = "Which language would you like me to speak in, sir? For example, Bengali, Hindi, English, or Spanish."
            return True, translate_response(q, user_lang)

        # Incomplete "open"
        if clean in ["open", "open up", "open the", "launch", "start"]:
            self.state.pending_action = "open"
            self.state.pending_question_time = time.time()
            q = "What application or website would you like me to open, sir?"
            return True, translate_response(q, user_lang)

        # Incomplete "close"
        if clean in ["close", "close down", "close the", "shut", "shut down app", "close app"]:
            self.state.pending_action = "close"
            self.state.pending_question_time = time.time()
            q = "What application or website would you like me to close, sir?"
            return True, translate_response(q, user_lang)

        # Incomplete "play"
        if clean in ["play", "start playing", "put on", "listen", "listen to", "watch"]:
            self.state.pending_action = "play"
            self.state.pending_question_time = time.time()
            q = "What song, artist, or video would you like me to play?"
            return True, translate_response(q, user_lang)

        # Incomplete "search"
        if clean in ["search", "search for", "find", "look up", "google"]:
            self.state.pending_action = "search"
            self.state.pending_question_time = time.time()
            q = "What topic, query, or question would you like me to search for?"
            return True, translate_response(q, user_lang)

        # Incomplete "solve" / "calculate"
        if clean in ["solve", "calculate", "evaluate", "compute", "do math"]:
            self.state.pending_action = "solve"
            self.state.pending_question_time = time.time()
            q = "What mathematical equation, problem, or calculation would you like me to solve?"
            return True, translate_response(q, user_lang)

        # Incomplete "explain"
        if clean in ["explain", "tell me about", "teach me", "what is", "describe"]:
            self.state.pending_action = "explain"
            self.state.pending_question_time = time.time()
            q = "What concept, subject, or topic would you like me to explain, sir?"
            return True, translate_response(q, user_lang)

        return False, None



    def _ask_conversational_llm(self, user_message: str, user_lang: str = "en") -> Optional[str]:
        """
        Generates a natural, human-like two-way conversational response using an AI model
        (Ollama -> OpenAI/Groq/Gemini -> Pollinations), grounded in recent multi-turn history.
        """
        lang_name = LANGUAGE_ALIASES.get(user_lang, (user_lang, []))[0]
        system_prompt = (
            "You are JARVIS, an intelligent, accurate, and warm AI voice assistant. "
            "If the user asks a factual or general-knowledge question, give the exact correct answer clearly in 1 to 2 short spoken sentences first. "
            "Otherwise respond naturally like a thoughtful human companion, keeping replies concise (1 to 3 short sentences) and remembering context from earlier turns. "
            f"Reply directly in {lang_name} ({user_lang}). Do not use markdown formatting or bullet lists."
        )

        messages = [{"role": "system", "content": system_prompt}]
        for turn in self.state.history[-8:]:
            role = "assistant" if turn.get("role") == "jarvis" else "user"
            content = (turn.get("text") or "").strip()
            if content:
                messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": user_message})

        # 1. Local Ollama (if running with any model installed)
        if not _chat_provider_on_cooldown("ollama"):
            try:
                base_url = (os.environ.get("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").strip().rstrip("/")
                tags = requests.get(f"{base_url}/api/tags", timeout=1.0)
                if tags.status_code == 200:
                    models = [m.get("name") for m in tags.json().get("models", []) if m.get("name")]
                    if models:
                        cfg = (os.environ.get("OLLAMA_MODEL") or "").strip()
                        model = cfg if cfg in models else models[0]
                        r = requests.post(
                            f"{base_url}/api/chat",
                            json={"model": model, "messages": messages, "stream": False},
                            timeout=12.0,
                        )
                        if r.status_code == 200:
                            reply = (r.json().get("message", {}).get("content") or "").strip()
                            if reply:
                                return reply
                    else:
                        _mark_chat_provider_failed("ollama", ttl=45.0)
                else:
                    _mark_chat_provider_failed("ollama", ttl=45.0)
            except Exception:
                _mark_chat_provider_failed("ollama", ttl=45.0)

        # 2. Configured Cloud APIs (OpenAI / Groq / Gemini)
        openai_key = (os.environ.get("OPENAI_API_KEY") or "").strip()
        if openai_key and not openai_key.lower().startswith("your_") and not _chat_provider_on_cooldown("openai"):
            try:
                r = requests.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
                    json={"model": "gpt-4o-mini", "messages": messages, "temperature": 0.7, "max_tokens": 180},
                    timeout=7.0,
                )
                if r.status_code == 200:
                    reply = (r.json()["choices"][0]["message"]["content"] or "").strip()
                    if reply:
                        return reply
                if r.status_code in (400, 401, 403, 429):
                    _mark_chat_provider_failed("openai", ttl=120.0)
            except Exception:
                _mark_chat_provider_failed("openai", ttl=90.0)

        groq_key = (os.environ.get("GROQ_API_KEY") or "").strip()
        if groq_key and not groq_key.lower().startswith("your_") and not _chat_provider_on_cooldown("groq"):
            try:
                r = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                    json={"model": "llama-3.3-70b-versatile", "messages": messages, "temperature": 0.7, "max_tokens": 180},
                    timeout=7.0,
                )
                if r.status_code == 200:
                    reply = (r.json()["choices"][0]["message"]["content"] or "").strip()
                    if reply:
                        return reply
                if r.status_code in (400, 401, 403, 429):
                    _mark_chat_provider_failed("groq", ttl=120.0)
            except Exception:
                _mark_chat_provider_failed("groq", ttl=90.0)

        gemini_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip().strip('"').strip("'")
        if gemini_key and not gemini_key.lower().startswith("your_") and not _chat_provider_on_cooldown("gemini"):
            try:
                from head.ai_engine import generate_gemini_text
                convo_text = "\n".join(f"{m['role']}: {m['content']}" for m in messages)
                reply, status = generate_gemini_text(
                    convo_text,
                    max_tokens=220,
                    temperature=0.7,
                    timeout_sec=8.0,
                    api_key=gemini_key,
                )
                if reply:
                    return reply
                if status in (400, 401, 403, 429):
                    _mark_chat_provider_failed("gemini", ttl=120.0)
            except Exception:
                _mark_chat_provider_failed("gemini", ttl=90.0)

        # 3. Keyless Pollinations AI conversational fallback
        if not _chat_provider_on_cooldown("pollinations"):
            try:
                r = requests.post(
                    "https://text.pollinations.ai/openai",
                    headers={"Content-Type": "application/json"},
                    json={"model": "openai", "messages": messages, "seed": int(time.time()) % 100000},
                    timeout=7.0,
                )
                if r.status_code == 200:
                    choices = r.json().get("choices", [])
                    if choices:
                        reply = (choices[0].get("message", {}).get("content") or "").strip()
                        if reply:
                            return reply
                if r.status_code in (400, 401, 403, 429, 502, 503):
                    _mark_chat_provider_failed("pollinations", ttl=90.0)
            except Exception:
                _mark_chat_provider_failed("pollinations", ttl=90.0)

        return None

    def handle_conversation(self, text: str, user_lang: str = "en") -> Tuple[bool, str]:
        """
        Generates a human-like two-way conversational response using AI models,
        contextual memory, empathy, and smart knowledge lookups.
        """
        cmd = text.lower().strip()
        active_lang = user_lang or get_speaking_language() or "en"

        # 1. Greetings & Check-ins
        if any(w in cmd for w in ["how are you", "how are you doing", "how do you do", "are you there", "you there", "how is it going"]):
            options = [
                "I am operating at peak performance and ready to assist you! How are you doing today, sir?",
                "All systems are green, fully responsive, and glad to hear your voice! How has your day been so far?",
                "Doing exceptionally well, thank you! Ready to tackle whatever is on your mind. How are you feeling?"
            ]
            reply = random.choice(options)
            self.state.record_turn(text, reply, topic="greeting")
            return True, translate_response(reply, user_lang)

        # 2. Emotional Support & Empathy
        if any(w in cmd for w in ["i am sad", "i feel sad", "feeling down", "unhappy", "depressed", "heartbroken"]):
            reply = random.choice(CASUAL_CONVERSATIONS["sad"])
            self.state.record_turn(text, reply, topic="emotion_sad")
            return True, translate_response(reply, user_lang)

        if any(w in cmd for w in ["i am tired", "i feel tired", "exhausted", "sleepy", "drained", "worn out"]):
            reply = random.choice(CASUAL_CONVERSATIONS["tired"])
            self.state.record_turn(text, reply, topic="emotion_tired")
            return True, translate_response(reply, user_lang)

        if any(w in cmd for w in ["i am bored", "feeling bored", "bore ho gaya", "nothing to do", "so bored"]):
            reply = random.choice(CASUAL_CONVERSATIONS["bored"])
            self.state.record_turn(text, reply, topic="boredom")
            return True, translate_response(reply, user_lang)

        if any(w in cmd for w in ["i am happy", "feeling great", "wonderful day", "awesome day", "excited"]):
            reply = random.choice(CASUAL_CONVERSATIONS["happy"])
            self.state.record_turn(text, reply, topic="emotion_happy")
            return True, translate_response(reply, user_lang)

        if any(w in cmd for w in ["stressed", "anxious", "nervous", "tension", "exam stress", "worried"]):
            reply = random.choice(CASUAL_CONVERSATIONS["stressed"])
            self.state.record_turn(text, reply, topic="emotion_stressed")
            return True, translate_response(reply, user_lang)

        # 3. Jokes
        if "joke" in cmd:
            j = random.choice(JOKES)
            reply = f"{j}\nWould you like to hear another joke, or explore something else?"
            self.state.record_turn(text, reply, topic="joke")
            return True, translate_response(reply, user_lang)

        # 4. Riddles
        if "riddle" in cmd:
            r = random.choice(RIDDLES)
            self.state.pending_action = "riddle"
            self.state.pending_context = {"answers": r["answers"], "hint": r["hint"]}
            reply = r["question"]
            self.state.record_turn(text, reply, topic="riddle")
            return True, translate_response(reply, user_lang)

        # 5. Facts & Trivia
        if any(w in cmd for w in ["fact", "tell me a fact", "interesting fact", "trivia", "science fact"]):
            f = random.choice(FUN_FACTS)
            reply = f"{f}\nWould you like another fascinating fact, or did this spark a question for you?"
            self.state.record_turn(text, reply, topic="fact")
            return True, translate_response(reply, user_lang)

        # 6. Stories
        if any(w in cmd for w in ["tell me a story", "short story", "story"]):
            stories = [
                "Once, in the early days of computing, a scientist named Alan Turing proved that a simple machine reading symbols on tape could compute anything computable. Despite great adversity, his work cracked ciphers, saved millions of lives, and laid the foundation for artificial intelligence today. It reminds us that curious minds shape the future. What do you think of Turing's legacy?",
                "Legend has it that Isaac Newton was sitting in his garden when an apple fell from a tree. Rather than merely eating it, he asked a radical question: 'Does the force pulling this apple also hold the Moon in orbit?' That single question led to the universal laws of gravitation. Never underestimate the power of asking 'why'. What great question are you pondering today?"
            ]
            reply = random.choice(stories)
            self.state.record_turn(text, reply, topic="story")
            return True, translate_response(reply, user_lang)

        # 7. Identity & Philosophical
        if any(w in cmd for w in ["who are you", "what are you", "what is your name", "introduce yourself"]):
            reply = random.choice(CASUAL_CONVERSATIONS["identity"])
            self.state.record_turn(text, reply, topic="identity")
            return True, translate_response(reply, user_lang)

        if any(w in cmd for w in ["who made you", "who created you", "who built you"]):
            reply = random.choice(CASUAL_CONVERSATIONS["creator"])
            self.state.record_turn(text, reply, topic="creator")
            return True, translate_response(reply, user_lang)

        if any(w in cmd for w in ["do you have feelings", "do you feel", "are you conscious", "are you alive"]):
            reply = random.choice(CASUAL_CONVERSATIONS["feelings"])
            self.state.record_turn(text, reply, topic="feelings")
            return True, translate_response(reply, user_lang)

        if any(w in cmd for w in ["meaning of life", "purpose of life", "why are we here"]):
            reply = random.choice(CASUAL_CONVERSATIONS["meaning_of_life"])
            self.state.record_turn(text, reply, topic="philosophy")
            return True, translate_response(reply, user_lang)

        if any(w in cmd for w in ["will ai replace", "ai future", "will robots take over", "future of ai"]):
            reply = random.choice(CASUAL_CONVERSATIONS["ai_future"])
            self.state.record_turn(text, reply, topic="ai_future")
            return True, translate_response(reply, user_lang)

        if any(w in cmd for w in ["thank you", "thanks", "dhanyawad", "dhonnobad", "good job", "well done"]):
            replies = [
                "It is my absolute pleasure, sir! Always happy to assist you.",
                "You are very welcome! I am right here whenever you need me.",
                "Happy to be of service, sir. What shall we tackle next?"
            ]
            reply = random.choice(replies)
            self.state.record_turn(text, reply, topic="gratitude")
            return True, translate_response(reply, user_lang)

        # 8. What can you do / Capabilities
        if any(w in cmd for w in ["what can you do", "your features", "what are your features", "your capabilities", "list capabilities"]):
            reply = (
                "I am equipped for full human-like two-way conversation and task automation! "
                "I can chat naturally in any language, write code in VS Code and create Desktop folders, "
                "open or close apps, check live weather and forecasts, and control Google or YouTube. "
                "What would you like to explore right now, sir?"
            )
            self.state.record_turn(text, reply, topic="capabilities")
            return True, translate_response(reply, active_lang)

        # 9. Human-like Multi-Turn AI Conversation Model (Ollama / Cloud API / Pollinations)
        llm_reply = self._ask_conversational_llm(text, active_lang)
        if llm_reply:
            self.state.record_turn(text, llm_reply, topic="conversation")
            return True, llm_reply

        # 10. Knowledge & Academic Inquiry (when offline or explicit factual query)
        try:
            from head.academic_solver import answer_academic_question
            ans_text, cat, conf = answer_academic_question(cmd)
            if ans_text and conf >= 0.55:
                if cat in ["Data Structures", "Algorithms", "Programming", "Computer Science"]:
                    followup = "\nWould you like me to explain the time complexity, or show an implementation example?"
                elif cat in ["Mathematics", "Calculus"]:
                    followup = "\nWould you like to see a step-by-step breakdown or another practice problem?"
                else:
                    followup = "\nDoes this answer your question, or would you like to explore deeper?"
                full_reply = ans_text + followup
                self.state.pending_action = "academic_followup"
                self.state.pending_context = {"topic": cmd, "base_answer": ans_text}
                self.state.record_turn(text, full_reply, topic=cat)
                return True, translate_response(full_reply, active_lang)
        except Exception:
            pass

        is_factual_question = any(
            cmd.startswith(p) for p in ("what is ", "who is ", "who was ", "define ", "explain ", "tell me about ", "where is ", "when was ")
        )
        if is_factual_question:
            try:
                from head.ai_engine import get_wikipedia_summary
                wiki_ans = get_wikipedia_summary(cmd)
                if wiki_ans and len(wiki_ans) > 25:
                    reply = f"{wiki_ans}\nWould you like to know more about this, or explore a related topic?"
                    self.state.record_turn(text, reply, topic="wikipedia")
                    return True, translate_response(reply, active_lang)
            except Exception:
                pass

            try:
                from head.ai_engine import get_duckduckgo_answer
                ddg_ans = get_duckduckgo_answer(cmd)
                if ddg_ans and len(ddg_ans) > 25:
                    reply = f"{ddg_ans}\nWould you like me to look into more details for you?"
                    self.state.record_turn(text, reply, topic="duckduckgo")
                    return True, translate_response(reply, active_lang)
            except Exception:
                pass

        # 11. Warm Natural Human Follow-Up (never dump random encyclopedia definitions on casual speech)
        tokens = [w for w in re.findall(r'\b[a-zA-Z]{3,}\b', cmd) if w not in {"the", "and", "for", "with", "that", "this", "what", "how", "can", "you", "jarvis"}]
        self.state.pending_action = "clarify"
        self.state.pending_question_time = time.time()
        self.state.pending_context = {"tokens": tokens, "original_query": cmd}

        if tokens:
            highlighted = " ".join(tokens[:3])
            q = f"I heard you mention '{highlighted}'. Tell me a bit more about what's on your mind, or let me know if you'd like me to do something specific with it!"
        else:
            q = "I'm listening, sir — what would you like to talk about or work on together?"

        self.state.record_turn(text, q, topic="conversation")
        return True, translate_response(q, active_lang)


# Singleton instance
two_way_communicator = TwoWayCommunicator()

