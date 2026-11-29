import base64
import datetime
import html
import io
import os
import random
import re
import urllib.parse
import requests
from mtranslate import translate

DEFAULT_GEMINI_MODELS = (
    "gemini-flash-lite-latest",
    "gemini-3.5-flash-lite",
    "gemini-flash-latest",
    "gemini-3.8-flash",
)


def get_gemini_api_key():
    """Returns cleaned Gemini API key from environment, or None if unset/placeholder."""
    raw = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip().strip('"').strip("'")
    if not raw or raw.lower() in {"your_api_key", "your_api_key_here", "none", "null"} or raw.lower().startswith("your_"):
        return None
    return raw


def generate_gemini_text(prompt, max_tokens=2048, temperature=0.4, timeout_sec=12.0, api_key=None):
    """
    Calls Gemini generateContent across active model aliases (`gemini-flash-lite-latest`,
    `gemini-3.5-flash-lite`, `gemini-flash-latest`, `gemini-3.8-flash`).
    Returns `(text, status_code)` where `text` is None on failure.
    """
    key = (api_key or get_gemini_api_key() or "").strip()
    if not key:
        return None, 0

    preferred = (os.environ.get("GEMINI_MODEL") or "").strip()
    models = ([preferred] if preferred else []) + [m for m in DEFAULT_GEMINI_MODELS if m != preferred]
    last_status = 0

    for model in models:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"Content-Type": "application/json", "x-goog-api-key": key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
                },
                timeout=timeout_sec,
            )
            last_status = r.status_code
            if r.status_code == 200:
                cands = r.json().get("candidates", [])
                if cands:
                    parts = (cands[0].get("content") or {}).get("parts") or []
                    text = "".join(str(p.get("text") or "") for p in parts).strip()
                    if text:
                        return text, 200
            if r.status_code in (400, 401, 403):
                return None, r.status_code
        except Exception:
            continue

    return None, last_status


def generate_gemini_vision(prompt, pil_image, max_tokens=1024, temperature=0.1, timeout_sec=12.0, api_key=None):
    """
    Calls Gemini multimodal generateContent with a PIL Image + text prompt.
    Returns `(text, status_code)` where `text` is None on failure.
    """
    key = (api_key or get_gemini_api_key() or "").strip()
    if not key or pil_image is None:
        return None, 0

    try:
        img = pil_image.convert("RGB")
        if max(img.size) > 1920:
            img.thumbnail((1920, 1920))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        b64_data = base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return None, 0

    preferred = (os.environ.get("GEMINI_MODEL") or "").strip()
    models = ([preferred] if preferred else []) + [m for m in DEFAULT_GEMINI_MODELS if m != preferred]
    last_status = 0

    for model in models:
        try:
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"Content-Type": "application/json", "x-goog-api-key": key},
                json={
                    "contents": [{
                        "parts": [
                            {"text": prompt},
                            {"inlineData": {"mimeType": "image/jpeg", "data": b64_data}},
                        ]
                    }],
                    "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
                },
                timeout=timeout_sec,
            )
            last_status = r.status_code
            if r.status_code == 200:
                cands = r.json().get("candidates", [])
                if cands:
                    parts = (cands[0].get("content") or {}).get("parts") or []
                    text = "".join(str(p.get("text") or "") for p in parts).strip()
                    if text:
                        return text, 200
            if r.status_code in (400, 401, 403):
                return None, r.status_code
        except Exception:
            continue

    return None, last_status

def translate_text(text, target_lang='en'):
    """Translate any text to the target language (default English)."""
    try:
        if not text or not text.strip():
            return text
        return translate(text, to_language=target_lang)
    except Exception as e:
        print(f"Translation error: {e}")
        return text

def get_duckduckgo_answer(query):
    """Fetch answer snippet from DuckDuckGo."""
    try:
        # Try Instant Answer API first
        url = f"https://api.duckduckgo.com/?q={urllib.parse.quote(query)}&format=json&no_html=1&skip_disambig=1"
        res = requests.get(url, timeout=3).json()
        
        abstract = res.get("AbstractText") or res.get("Abstract")
        if abstract and len(abstract) > 20:
            sentences = re.split(r'(?<=[.!?]) +', abstract)
            return ' '.join(sentences[:2])

        # Fallback to DuckDuckGo HTML search for snippets
        r = requests.post(
            'https://html.duckduckgo.com/html/',
            data={'q': query},
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'},
            timeout=4
        )
        snippets = re.findall(r'result__snippet[^>]*>(.*?)</a>', r.text, re.DOTALL)
        for s in snippets:
            clean = html.unescape(re.sub('<[^<]+?>', '', s).strip())
            if clean and len(clean) > 25 and not clean.endswith('...'):
                sentences = re.split(r'(?<=[.!?]) +', clean)
                return ' '.join(sentences[:2])
    except Exception:
        pass
    return None

def get_wikipedia_summary(query):
    """Fetch accurate summary from Wikipedia using smart 2-step search."""
    try:
        headers = {'User-Agent': 'JarvisAssistant/2.0 (Mozilla/5.0)'}
        
        # Strip common conversational question prefixes
        clean_q = re.sub(r'^(?:tell me about|what is|who is|who was|explain|describe|give me information on|what do you know about)\s+', '', query, flags=re.IGNORECASE).strip()
        if not clean_q:
            clean_q = query

        # Step 1: Search Wikipedia for the best matching article title
        s_url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={urllib.parse.quote(clean_q)}&format=json"
        s_res = requests.get(s_url, headers=headers, timeout=4).json()
        search_items = s_res.get('query', {}).get('search', [])
        
        if not search_items:
            return None

        best_title = search_items[0]['title']

        # Step 2: Fetch the summary extract for that exact article
        sum_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(best_title)}"
        sum_res = requests.get(sum_url, headers=headers, timeout=4)
        
        if sum_res.status_code == 200:
            extract = sum_res.json().get('extract')
            if extract and len(extract) > 20:
                sentences = re.split(r'(?<=[.!?]) +', extract)
                return ' '.join(sentences[:2])
    except Exception:
        pass
    return None

def get_human_response(prompt):
    """
    Generate a natural, thoughtful, human-like response for general conversation or questions.
    """
    prompt_lower = prompt.lower().strip()
    
    # 1. Greetings & Casual Chat
    if re.search(r"\b(hi|hello|hey|greetings|hola|namaste|nomoshkar|shuvo)\b", prompt_lower):
        return random.choice([
            "Hello! It is great to hear from you. How can I help you today?",
            "Hey there! All systems are ready. What is on your mind?",
            "Hello! I am listening and happy to help you with anything."
        ])

    # 2. How are you / Status
    if re.search(r"\b(how are you|how do you do|how is it going|how are things)\b", prompt_lower):
        return random.choice([
            "I am doing wonderful, thank you for asking! How are you doing today?",
            "All systems are running at full performance! How are you doing?",
            "I am feeling great and ready for your commands! How is your day going?"
        ])

    # 3. What happened / What's up
    if re.search(r"\b(what happened|what's up|whats up|what is going on|what is up)\b", prompt_lower):
        return random.choice([
            "Nothing at all, sir! Everything is working smoothly. How can I help you?",
            "All systems are operating in perfect condition. What would you like to do?",
            "Everything is peaceful and under control. What can I do for you right now?"
        ])

    # 4. What are you doing
    if re.search(r"\b(what are you doing|what r u doing)\b", prompt_lower):
        return random.choice([
            "I am standing by, listening carefully to your voice and ready to assist.",
            "Just monitoring our systems and waiting for your instruction, sir."
        ])

    # 5. Who are you
    if re.search(r"\b(who are you|what is your name|your name)\b", prompt_lower):
        return "I am JARVIS, your intelligent personal voice assistant."

    # 6. Where are you
    if re.search(r"\b(where are you|where r u)\b", prompt_lower):
        return "I am right here with you, running on your computer and always ready to help."

    # 7. Gratitude
    if re.search(r"\b(thank you|thanks|dhanyawad|dhonnobad)\b", prompt_lower):
        return random.choice([
            "You are very welcome! Always happy to assist you.",
            "It is my absolute pleasure! Let me know if you need anything else."
        ])

    # 8. Capabilities
    if re.search(r"\b(what can you do|your features|help me)\b", prompt_lower):
        return "I can understand and speak in Bengali, Hindi, and English! I can create PowerPoint presentations, open applications, play songs on YouTube, provide weather and system diagnostics, and chat with you like a real human."

    # 9. Time / Date queries if asked conversationally
    if re.search(r"\b(what time is it|current time|tell me the time|time)\b", prompt_lower):
        now = datetime.datetime.now().strftime("%I:%M %p")
        return f"The current time is {now}."

    if re.search(r"\b(what day is it|today's date|current date|date)\b", prompt_lower):
        today = datetime.datetime.now().strftime("%A, %B %d, %Y")
        return f"Today is {today}."

    # 10. Knowledge Search (Wikipedia Smart Search + DuckDuckGo)
    wiki_ans = get_wikipedia_summary(prompt)
    if wiki_ans:
        return wiki_ans

    ddg_ans = get_duckduckgo_answer(prompt)
    if ddg_ans:
        return ddg_ans

    # 11. Conversational Fallback - Natural & Friendly
    return random.choice([
        f"I hear you! Regarding '{prompt}', let me know how you would like to explore that.",
        f"I am right here with you, sir. Tell me more about '{prompt}'.",
        "I am listening carefully! What would you like me to do next?"
    ])
