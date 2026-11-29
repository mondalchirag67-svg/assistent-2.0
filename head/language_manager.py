# head/language_manager.py
# Multilingual Understanding, Dynamic All-Language Switching & Speech Synthesis Mapping

import json
import re
import urllib.parse
import urllib.request
from mtranslate import translate

# Neural Edge-TTS voices for world and Indian languages
LANGUAGE_VOICES = {
    'en': 'en-US-JennyNeural',
    'hi': 'hi-IN-SwaraNeural',
    'bn': 'bn-IN-TanishaaNeural',
    'es': 'es-ES-ElviraNeural',
    'fr': 'fr-FR-DeniseNeural',
    'de': 'de-DE-KatjaNeural',
    'it': 'it-IT-ElsaNeural',
    'pt': 'pt-BR-FranciscaNeural',
    'ru': 'ru-RU-SvetlanaNeural',
    'ja': 'ja-JP-NanamiNeural',
    'ko': 'ko-KR-SunHiNeural',
    'zh': 'zh-CN-XiaoxiaoNeural',
    'ar': 'ar-EG-SalmaNeural',
    'ur': 'ur-PK-UzmaNeural',
    'ta': 'ta-IN-PallaviNeural',
    'te': 'te-IN-ShrutiNeural',
    'mr': 'mr-IN-AarohiNeural',
    'gu': 'gu-IN-DhwaniNeural',
    'kn': 'kn-IN-SapnaNeural',
    'ml': 'ml-IN-SobhaNeural',
    'pa': 'pa-IN-VaaniNeural',
    'ne': 'ne-NP-HemkalaNeural',
    'tr': 'tr-TR-EmelNeural',
    'nl': 'nl-NL-ColetteNeural',
    'pl': 'pl-PL-ZofiaNeural',
    'sv': 'sv-SE-SofieNeural',
    'id': 'id-ID-GadisNeural',
    'vi': 'vi-VN-HoaiMyNeural',
    'th': 'th-TH-PremwadeeNeural',
    'el': 'el-GR-AthinaNeural',
    'he': 'he-IL-HilaNeural',
    'fa': 'fa-IR-DilaraNeural',
    'uk': 'uk-UA-PolinaNeural',
    'sw': 'sw-KE-ZuriNeural',
    'fil': 'fil-PH-BlessicaNeural',
}

# Google Speech Recognition BCP-47 locale mapping
STT_LOCALE_MAP = {
    'en': 'en-IN',
    'hi': 'hi-IN',
    'bn': 'bn-IN',
    'es': 'es-ES',
    'fr': 'fr-FR',
    'de': 'de-DE',
    'it': 'it-IT',
    'pt': 'pt-BR',
    'ru': 'ru-RU',
    'ja': 'ja-JP',
    'ko': 'ko-KR',
    'zh': 'zh-CN',
    'ar': 'ar-EG',
    'ur': 'ur-PK',
    'ta': 'ta-IN',
    'te': 'te-IN',
    'mr': 'mr-IN',
    'gu': 'gu-IN',
    'kn': 'kn-IN',
    'ml': 'ml-IN',
    'pa': 'pa-IN',
    'ne': 'ne-NP',
    'tr': 'tr-TR',
    'nl': 'nl-NL',
    'pl': 'pl-PL',
    'sv': 'sv-SE',
    'id': 'id-ID',
    'vi': 'vi-VN',
    'th': 'th-TH',
    'el': 'el-GR',
    'he': 'he-IL',
    'fa': 'fa-IR',
    'uk': 'uk-UA',
    'sw': 'sw-KE',
    'fil': 'fil-PH',
}

# Language names & voice/STT aliases -> ISO code
LANGUAGE_ALIASES = {
    'en': ('English', ['english', 'angrezi', 'ingreji', 'eng']),
    'hi': ('Hindi', ['hindi']),
    'bn': ('Bengali', ['bengali', 'bangla', 'bangali']),
    'es': ('Spanish', ['spanish', 'espanol']),
    'fr': ('French', ['french', 'francais']),
    'de': ('German', ['german', 'deutsch']),
    'it': ('Italian', ['italian', 'italiano']),
    'pt': ('Portuguese', ['portuguese']),
    'ru': ('Russian', ['russian']),
    'ja': ('Japanese', ['japanese', 'nihongo']),
    'ko': ('Korean', ['korean']),
    'zh': ('Chinese', ['chinese', 'mandarin']),
    'ar': ('Arabic', ['arabic']),
    'ur': ('Urdu', ['urdu']),
    'ta': ('Tamil', ['tamil']),
    'te': ('Telugu', ['telugu']),
    'mr': ('Marathi', ['marathi']),
    'gu': ('Gujarati', ['gujarati']),
    'kn': ('Kannada', ['kannada']),
    'ml': ('Malayalam', ['malayalam']),
    'pa': ('Punjabi', ['punjabi', 'panjabi']),
    'ne': ('Nepali', ['nepali']),
    'tr': ('Turkish', ['turkish']),
    'nl': ('Dutch', ['dutch']),
    'pl': ('Polish', ['polish']),
    'sv': ('Swedish', ['swedish']),
    'id': ('Indonesian', ['indonesian', 'bahasa']),
    'vi': ('Vietnamese', ['vietnamese']),
    'th': ('Thai', ['thai']),
    'el': ('Greek', ['greek']),
    'he': ('Hebrew', ['hebrew']),
    'fa': ('Persian', ['persian', 'farsi']),
    'uk': ('Ukrainian', ['ukrainian']),
    'sw': ('Swahili', ['swahili']),
    'fil': ('Filipino', ['filipino', 'tagalog']),
}

# Native preset confirmations for common languages (works even offline)
PRESET_CONFIRMATIONS = {
    'en': "Sure, I will now speak in English.",
    'hi': "ज़रूर, अब मैं हिंदी में बात करूँगा।",
    'bn': "অবশ্যই, আমি এখন বাংলায় কথা বলব।",
}

# Speaking language state (default English)
speaking_language = 'en'
_explicit_language_locked = False

# Common Hinglish phrases and triggers
HINGLISH_PATTERNS = [
    r"\b(kaise|kaisa|kaisi)\s+ho\b",
    r"\bkya\s+(hua|hai|kar|chal|raha|hoga|kare|baat)\b",
    r"\b(khol|kholo|banao|chalao|bajao|band\s+karo|suno|batao|dikhao)\b",
    r"\b(samay|tarikh|mausam|gaana|aaj|abhi|kaha|kaun|tum\s+kaun)\b",
    r"\b(theek|achha|dhanyawad|shukriya|namaste|alvida)\b"
]

# Common Banglish phrases and triggers
BANGLISH_PATTERNS = [
    r"\b(kemon|kemn|kmon)\s+(acho|achen|chole|cholche)\b",
    r"\b(ki|kee)\s+(hoyeche|korcho|korchho|khobor|obostha|bhabe|hobe)\b",
    r"\b(tumi|apni)\s+(ke|kemon|ki)\b",
    r"\b(tomar|apnar)\s+naam\s+ki\b",
    r"\b(bhalo|valobashi|shuno|bolo|shob|ekhon|aajke|kothay|kichu)\b",
    r"\b(khule\s+dao|kholo|chalao|bajao|gaan|dekhao|katha\s+bolo)\b",
    r"\b(dhonnobad|namaskar|shuvo|shokal|ratri)\b"
]

COMMON_CONVERSATIONS = {
    'kya hua hai': 'what happened',
    'kya hua': 'what happened',
    'kaise ho': 'how are you',
    'kaisa hai': 'how are you',
    'kya kar rahe ho': 'what are you doing',
    'kaha ho': 'where are you',
    'tum kaun ho': 'who are you',
    'kemon acho': 'how are you',
    'kemon achen': 'how are you',
    'tumi kemon acho': 'how are you',
    'ki hoyeche': 'what happened',
    'ki korcho': 'what are you doing',
    'ki korchho': 'what are you doing',
    'ki khobor': 'what is up',
    'tumi ke': 'who are you',
    'tomar naam ki': 'who are you',
    'samay kya hai': 'what time is it',
    'time kya hua hai': 'what time is it',
    'somoy koto': 'what time is it',
    'time koto': 'what time is it',
    'mausam kaisa hai': 'how is the weather',
    'aajker abhawa kemon': 'how is the weather'
}


def set_speaking_language(lang_code, locked=True):
    """Set the language JARVIS will speak in."""
    global speaking_language, _explicit_language_locked
    if not lang_code:
        return
    norm = lang_code.lower().strip()
    if norm in LANGUAGE_VOICES:
        speaking_language = norm
    else:
        speaking_language = norm[:2]
    _explicit_language_locked = (speaking_language != 'en') and locked


def get_speaking_language():
    """Get the current configured speaking language."""
    return speaking_language


def get_active_reply_language(detected_input_lang='en'):
    """
    Returns the language JARVIS should reply in:
    - If user explicitly switched language (e.g. 'speak in Bengali' / 'speak in Spanish'),
      replies in that selected language even if the user asks questions in English.
    - Otherwise uses the detected input language.
    """
    if _explicit_language_locked and speaking_language:
        return speaking_language
    return detected_input_lang or speaking_language or 'en'


def get_stt_locale(lang_code=None):
    """Returns Google Speech Recognition BCP-47 locale for a language code."""
    code = (lang_code or speaking_language or 'en').lower().strip()
    if code in STT_LOCALE_MAP:
        return STT_LOCALE_MAP[code]
    return STT_LOCALE_MAP.get(code[:2], 'en-IN')


def check_language_switch_command(text):
    """
    Detects commands to switch JARVIS's speaking language across all supported languages:
    - 'speak in Bengali', 'speak in Spanish', 'talk in Hindi', 'reply in Japanese'
    - 'switch language to Tamil', 'change language to French'
    - 'bengali me bolo', 'hindi me baat karo', 'বাংলায় কথা বলুন', 'हिंदी में बोलो'
    Returns (True, confirmation_text, target_lang) or (False, None, None).
    """
    if not text:
        return False, None, None

    text_lower = text.lower().strip()

    # Script shortcuts for Hindi / Bengali
    if re.search(r"इंगलिश|इंग्लिश|ইংরেজিতে|ইংলিশ", text_lower):
        set_speaking_language('en', locked=False)
        return True, PRESET_CONFIRMATIONS['en'], 'en'
    if re.search(r"हिनदी|हिंदी|হিন্দিতে", text_lower) and any(k in text_lower for k in ["बोल", "बात", "বল"]):
        set_speaking_language('hi', locked=True)
        return True, PRESET_CONFIRMATIONS['hi'], 'hi'
    if re.search(r"বাংলায়|বাংলা", text_lower) and any(k in text_lower for k in ["বল", "কথা"]):
        set_speaking_language('bn', locked=True)
        return True, PRESET_CONFIRMATIONS['bn'], 'bn'

    # Unified pattern matching across all languages in LANGUAGE_ALIASES
    verbs = r"(?:speak|speaking|say|talk|talking|reply|respond|answer|switch(?:\s+language)?|change(?:\s+language)?|baat\s+karo|bolo|bolun|katha\s+bolo|kotha\s+bolo)"
    for code, (display_name, aliases) in LANGUAGE_ALIASES.items():
        alias_pat = "|".join(re.escape(a) for a in aliases)
        pat_1 = rf"\b{verbs}\s+(?:in|to)?\s*(?:{alias_pat})\b"
        pat_2 = rf"\b(?:{alias_pat})\s+(?:me|mein|te)?\s*{verbs}\b"
        pat_3 = rf"^(?:speak\s+in\s+|talk\s+in\s+|language\s+)?(?:{alias_pat})$"
        if re.search(pat_1, text_lower, re.I) or re.search(pat_2, text_lower, re.I) or re.search(pat_3, text_lower, re.I):
            set_speaking_language(code, locked=(code != 'en'))
            if code in PRESET_CONFIRMATIONS:
                msg = PRESET_CONFIRMATIONS[code]
            else:
                msg = translate_response(f"Sure, I will now speak in {display_name}.", code)
            return True, msg, code

    return False, None, None


# In-memory translation cache
_translation_cache = {}


def detect_language(text):
    """Detect input language using fast Unicode script checks and Hinglish/Banglish rules."""
    if not text or not text.strip():
        return 'en'

    text_lower = text.lower().strip()

    if re.search(r"[\u0980-\u09FF]", text):
        return 'bn'
    if re.search(r"[\u0900-\u097F]", text):
        return 'hi'
    if re.search(r"[\u0B80-\u0BFF]", text):
        return 'ta'
    if re.search(r"[\u0C00-\u0C7F]", text):
        return 'te'
    if re.search(r"[\u0A80-\u0AFF]", text):
        return 'gu'
    if re.search(r"[\u0C80-\u0CFF]", text):
        return 'kn'
    if re.search(r"[\u0D00-\u0D7F]", text):
        return 'ml'
    if re.search(r"[\u0600-\u06FF]", text):
        return 'ar'
    if re.search(r"[\u3040-\u30FF]", text):
        return 'ja'
    if re.search(r"[\uAC00-\uD7AF]", text):
        return 'ko'
    if re.search(r"[\u4E00-\u9FFF]", text):
        return 'zh'
    if re.search(r"[\u0400-\u04FF]", text):
        return 'ru'

    for pat in BANGLISH_PATTERNS:
        if re.search(pat, text_lower):
            return 'bn'
    for pat in HINGLISH_PATTERNS:
        if re.search(pat, text_lower):
            return 'hi'

    if text.isascii():
        return 'en'

    try:
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=en&dt=t&q={urllib.parse.quote(text)}"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        res_json = json.loads(urllib.request.urlopen(req, timeout=1.5).read().decode('utf-8'))
        detected = res_json[2]
        if detected:
            return detected[:2].lower()
    except Exception:
        pass

    return 'en'


def process_input_speech(text):
    """
    Processes user speech: detects input language and normalizes to English intent
    for JARVIS brain without overwriting explicit speaking_language.
    """
    if not text or not text.strip():
        return text, 'en', None

    text_lower = text.lower().strip()

    normalized_search = re.sub(r'^(?:google\s+(?:me|par|pe|e|te)\s+search\s+(?:karo|koro)|গুগলে\s+সার্চ\s+করো)\s+', 'search on google for ', text_lower)
    normalized_search = re.sub(r'^(?:youtube\s+(?:me|par|pe|e|te)\s+search\s+(?:karo|koro)|ইউটিউবে\s+সার্চ\s+করো)\s+', 'search on youtube for ', normalized_search)
    normalized_search = re.sub(r'^(?:search\s+(?:karo|koro)|সার্চ\s+করো)\s+', 'search for ', normalized_search)
    if normalized_search != text_lower:
        lang = detect_language(text)
        return normalized_search, lang, None

    direct_response = None
    for phrase, answer in COMMON_CONVERSATIONS.items():
        if phrase in text_lower:
            direct_response = answer
            break

    lang = detect_language(text)

    if direct_response:
        english_command = direct_response
    elif lang == 'en':
        english_command = text_lower
    else:
        english_command = text_lower
        try:
            url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=en&dt=t&q={urllib.parse.quote(text)}"
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            res_json = json.loads(urllib.request.urlopen(req, timeout=1.5).read().decode('utf-8'))
            trans = res_json[0][0][0]
            if trans and trans.strip():
                english_command = trans.lower().strip()
        except Exception:
            try:
                english_command = translate(text, to_language='en').lower().strip()
            except Exception:
                english_command = text_lower

    return english_command, lang, direct_response


_translation_cache = {}
_mtranslate_cooldown_until = 0.0


def translate_response(text, target_lang=None):
    """Translate JARVIS response into target_lang (mtranslate with Gemini fallback on 429)."""
    global _mtranslate_cooldown_until
    import time

    if target_lang is None:
        target_lang = get_speaking_language()

    if not target_lang or target_lang == 'en' or not text or not str(text).strip():
        return text

    cache_key = (str(text).strip(), target_lang)
    if cache_key in _translation_cache:
        return _translation_cache[cache_key]

    mtrans_code = 'zh-CN' if target_lang == 'zh' else target_lang
    if time.time() >= _mtranslate_cooldown_until:
        try:
            translated = translate(text, to_language=mtrans_code)
            if translated and translated.strip():
                _translation_cache[cache_key] = translated
                return translated
        except Exception as e:
            if "429" in str(e):
                _mtranslate_cooldown_until = time.time() + 180.0
            print(f"Translation to {target_lang} failed: {e}")

    # Fallback to Gemini API when mtranslate is rate-limited (429)
    try:
        from head.ai_engine import generate_gemini_text
        lang_name = LANGUAGE_ALIASES.get(target_lang, (target_lang, []))[0]
        gem_trans, status = generate_gemini_text(
            f"Translate the following text naturally into {lang_name} ({target_lang}). Return ONLY the translated text:\n{text}",
            max_tokens=300,
            temperature=0.1,
            timeout_sec=6.0,
        )
        if gem_trans and status == 200:
            _translation_cache[cache_key] = gem_trans
            return gem_trans
    except Exception:
        pass

    return text
