# brain.py
import os
import webbrowser
import time
import re
import requests
import psutil
import datetime
import random

# Lazy NLP & ML caches so importing head.brain is instantaneous (<0.05s)
_nlp_tools = None
_tfidf_cls = None
_cosine_sim_fn = None


def _get_nlp_tools():
    """Lazily initializes optional NLTK stemmer/tokenizer/stopwords without blocking on network downloads."""
    global _nlp_tools
    if _nlp_tools is not None:
        return _nlp_tools

    ps = None
    has_punkt = False
    stop_words = _DEFAULT_STOPWORDS
    wt_fn = None

    try:
        import nltk
        from nltk.stem import PorterStemmer
        ps = PorterStemmer()
        try:
            nltk.data.find('tokenizers/punkt')
            from nltk.tokenize import word_tokenize
            wt_fn = word_tokenize
            has_punkt = True
        except Exception:
            has_punkt = False
        try:
            nltk.data.find('corpora/stopwords')
            from nltk.corpus import stopwords
            stop_words = set(stopwords.words('english'))
        except Exception:
            stop_words = _DEFAULT_STOPWORDS
    except Exception:
        pass

    _nlp_tools = (ps, stop_words, wt_fn if has_punkt else None)
    return _nlp_tools

_DEFAULT_STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are", "aren't",
    "as", "at", "be", "because", "been", "before", "being", "below", "between", "both", "but", "by",
    "can't", "cannot", "could", "couldn't", "did", "didn't", "do", "does", "doesn't", "doing", "don't",
    "down", "during", "each", "few", "for", "from", "further", "had", "hadn't", "has", "hasn't", "have",
    "haven't", "having", "he", "he'd", "he'll", "he's", "her", "here", "here's", "hers", "herself", "him",
    "himself", "his", "how", "how's", "i", "i'd", "i'll", "i'm", "i've", "if", "in", "into", "is", "isn't",
    "it", "it's", "its", "itself", "let's", "me", "more", "most", "mustn't", "my", "myself", "no", "nor",
    "not", "of", "off", "on", "once", "only", "or", "other", "ought", "our", "ours", "ourselves", "out",
    "over", "own", "same", "shan't", "she", "she'd", "she'll", "she's", "should", "shouldn't", "so", "some",
    "such", "than", "that", "that's", "the", "their", "theirs", "them", "themselves", "then", "there",
    "there's", "these", "they", "they'd", "they'll", "they're", "they've", "this", "those", "through", "to",
    "too", "under", "until", "up", "very", "was", "wasn't", "we", "we'd", "we'll", "we're", "we've", "were",
    "weren't", "what", "what's", "when", "when's", "where", "where's", "which", "while", "who", "who's",
    "whom", "why", "why's", "with", "won't", "would", "wouldn't", "you", "you'd", "you'll", "you're", "you've",
    "your", "yours", "yourself", "yourselves"
}

def _safe_get_stopwords():
    _, stop_words, _ = _get_nlp_tools()
    return stop_words


def _safe_tokenize(text):
    _, _, wt_fn = _get_nlp_tools()
    if wt_fn is not None:
        try:
            return wt_fn(text.lower())
        except Exception:
            pass
    return re.findall(r'\b\w+\b', text.lower())



driver = None
dataset_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'Data', 'Brain_data', 'qna_data.txt')
session_memory = {}  


def _preprocess_qna_text(text, ps, stop_words):
    tokens = _safe_tokenize(text)
    if ps is not None:
        tokens = [ps.stem(t) for t in tokens if t.isalnum() and t not in stop_words]
    else:
        tokens = [t for t in tokens if t.isalnum() and t not in stop_words]
    return ' '.join(tokens)


# ===================== LOAD DATASET =====================
def load_brain_model():
    global _tfidf_cls, _cosine_sim_fn
    if _tfidf_cls is None or _cosine_sim_fn is None:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
        _tfidf_cls = TfidfVectorizer
        _cosine_sim_fn = cosine_similarity

    dataset = []
    with open(dataset_path, 'r', encoding='utf-8') as f:
        for line in f:
            if ':' in line:
                q, a = line.strip().split(':', 1)
                dataset.append({'question': q.strip(), 'answer': a.strip()})

    ps, stop_words, _ = _get_nlp_tools()
    corpus = [_preprocess_qna_text(qa['question'], ps, stop_words) for qa in dataset]
    vectorizer = _tfidf_cls()
    X = vectorizer.fit_transform(corpus)

    return vectorizer, X, dataset

# ===================== GET ANSWER =====================
def get_answer(question, vectorizer, X, dataset, with_confidence=False):
    global _cosine_sim_fn
    # Prefer hybrid RAG matching so single-token collisions (e.g. "capital of india" -> "prime minister of india") do not misfire
    try:
        from head.rag_engine import query_local_rag
        rag_ans, rag_conf, _ = query_local_rag(question, min_score=0.60)
        if rag_ans and rag_conf >= 0.60:
            session_memory['last_question'] = question
            return (rag_ans, rag_conf) if with_confidence else rag_ans
        return (None, 0.0) if with_confidence else None
    except Exception:
        pass

    if _cosine_sim_fn is None:
        from sklearn.metrics.pairwise import cosine_similarity
        _cosine_sim_fn = cosine_similarity

    ps, stop_words, _ = _get_nlp_tools()
    question_vec = vectorizer.transform([_preprocess_qna_text(question, ps, stop_words)])
    similarities = _cosine_sim_fn(question_vec, X)
    best_index = similarities.argmax()
    answer = dataset[best_index]['answer']
    confidence = float(similarities[0][best_index])

    if confidence > 0.60:
        session_memory['last_question'] = question
        if with_confidence:
            return answer, confidence
        return answer
    else:
        if with_confidence:
            return None, 0.0
        return None

# ===================== EXTRA FUNCTIONS =====================
def get_weather(query=None):
    try:
        from head.weather_engine import handle_weather_speech_command
        handle_weather_speech_command(query or "weather")
    except Exception as e:
        print(f"Weather execution notice: {e}")
        from head.TexttoSpeech import speak
        speak("I am checking the atmospheric readings for your location.")

def get_news():
    from head.TexttoSpeech import speak
    try:
        from head.browser_controller import open_site
    except Exception:
        from browser_controller import open_site
    open_site("news.google.com/topstories")
    speak("Here are the latest news headlines.")


def tell_joke():
    from head.TexttoSpeech import speak
    jokes = [
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "Why did the computer show up at work late? It had a hard drive.",
    "I would tell you a UDP joke, but you might not get it.",
    "How many programmers does it take to change a light bulb? None, that’s a hardware problem.",
    "Why do Java developers wear glasses? Because they don’t see sharp.",
    "What’s a programmer’s favorite hangout place? The Foo Bar.",
    "Why did the programmer quit his job? He didn’t get arrays.",
    "Why do Python programmers have low self-esteem? They’re constantly comparing themselves to others.",
    "Why do C# and Java developers keep breaking their keyboards? Because they use too many exceptions.",
    "What’s a coder’s favorite tea? Boolean.",
    "Why did the programmer go broke? Because he used up all his cache.",
    "How do you comfort a JavaScript bug? You console it.",
    "Why did the computer get cold? It left its Windows open.",
    "What did the router say to the doctor? It hurts when IP.",
    "Why don’t programmers like nature? It has too many bugs.",
    "What is a programmer’s favorite place to hang out? GitHub.",
    "How do programmers enjoy nature? They log off.",
    "Why was the computer tired when it got home? It had too many tabs open.",
    "What do you call 8 hobbits? A hobbyte.",
    "Why did the developer go broke? He used up all his cache.",
    "Why did the database administrator leave his wife? She had one-to-many relationships.",
    "How did the programmer die in the shower? He read the shampoo bottle instructions: Lather. Rinse. Repeat.",
    "What is a programmer’s favorite snack? Cookies.",
    "Why was the JavaScript developer sad? Because he didn’t Node how to Express himself.",
    "How do you know a programmer is an extrovert? He looks at your shoes when talking to you.",
    "Why did the programmer bring a ladder to work? He wanted to reach the high-level language.",
    "How do functions break up? They stop calling each other.",
    "Why was the cell phone wearing glasses? Because it lost its contacts.",
    "Why did the computer squeak? Someone stepped on its mouse.",
    "Why did the web developer walk out of the restaurant? Because he couldn’t handle the table layout.",
    "How do computers pick their noses? They use their mouse.",
    "Why did the coder get kicked out of school? Because he kept breaking the class rules.",
    "Why are assembly programmers always soaking wet? They work below C-level.",
    "Why did the smartphone go to therapy? It lost its sense of touch.",
    "Why did the programmer go to art school? To learn how to draw arrays.",
    "Why did the computer cross the road? To get to the other site.",
    "Why did the computer go to music class? To improve its processing notes.",
    "How do you catch a runaway laptop? With an internet.",
    "Why did the computer sneeze? It had a virus.",
    "Why don’t programmers like to go outside? The sunlight causes too many glares.",
    "How does a hacker break up with his girlfriend? He just ransomware.",
    "Why do programmers prefer iOS development? Because Apple has fewer core issues.",
    "Why was the computer always calm? It had a lot of cache.",
    "Why did the programmer get stuck in the shower? Because the instructions said: Lather, Rinse, Repeat.",
    "Why did the computer go on a diet? It had too many bytes.",
    "How do programmers make tea? They use a Java.",
    "Why did the software engineer go broke? Because he lost his domain in a bet.",
    "Why did the web developer leave the restaurant? He didn’t like the table layout.",
    "Why did the computer break up with the internet? There was too much buffering.",
    "How does a computer tell you it needs more memory? It says: “Byte me.”",
    "Why did the coder refuse to go outside? Too many bugs in real life.",
    "Why was the computer cold? Because it left its Windows open.",
    "How do you fix a broken website? Ctrl + Alt + Del your life choices.",
    "What’s a programmer’s favorite instrument? The keyboard.",
    "Why did the software developer go broke? Because he used up all his cache.",
    "Why do programmers hate spaces? They prefer tabs.",
    "Why did the CPU break up with the RAM? She needed more space.",
    "Why do coders hate nature? Too many bugs.",
    "Why did the programmer die at the beach? He tried to surf the web.",
    "Why do computers always sing? They have good bytes.",
    "Why did the developer go broke? Because he couldn’t commit.",
    "How do you comfort a programmer? You console.log them.",
    "What did the computer do at lunchtime? Had a byte.",
    "Why did the computer go to art school? To improve its graphics.",
    "Why did the computer go to school? To improve its processing power.",
    "Why was the computer tired after work? Too many tabs open.",
    "What do you call a singing laptop? Adele.",
    "Why did the network administrator get in trouble? For taking too many packets.",
    "How do programmers like their sandwiches? With lots of layers.",
    "Why was the computer freezing? It left Windows open.",
    "How does a hacker fix a function? By patching it.",
    "Why did the programmer bring a broom to work? To sweep the bugs.",
    "Why did the smartphone go to school? To improve its contacts.",
    "Why did the coder go broke? Because he lost his cache.",
    "Why was the JavaScript developer sad? He didn’t Node how to Express himself.",
    "Why do Java developers wear glasses? They can’t C#.",
    "How did the programmer die in the shower? He read the shampoo instructions: Lather, Rinse, Repeat.",
    "Why do programmers love dark mode? Because light attracts bugs.",
    "What do you call a computer superhero? Ctrl + Alt + Defeat.",
    "Why was the computer freezing? Too many open Windows.",
    "Why did the computer go to therapy? It had too many bytes of emotional baggage.",
    "Why did the computer keep sneezing? Because it caught a virus.",
    "How do programmers enjoy nature? They log off.",
    "What’s a programmer’s favorite snack? Cookies.",
    "Why did the coder stay calm during a crisis? He handled exceptions.",
    "Why did the computer cross the road? To get to the other site.",
    "Why was the software developer stressed? Too many deadlines.",
    "How do programmers celebrate Halloween? By trick-or-treating in binary.",
    "Why did the computer go to the doctor? It had a hard drive.",
    "Why do programmers love Halloween? Because Oct 31 == Dec 25.",
    "What do computers eat for lunch? Microchips.",
    "How does a hacker break up with their partner? They just ghost.",
    "Why did the laptop break up with the Wi-Fi? It found a stronger connection.",
    "How do programmers fix a broken function? They patch it.",
    "Why did the coder refuse to go outside? Too many bugs.",
    "Why did the programmer get kicked out of school? For breaking class rules.",
    "Why do developers hate traffic? Because of too many loops.",
    "How do you know a programmer is an extrovert? He looks at your shoes instead of his own.",
    "Why did the computer sit on the roof? To catch a cloud.",
    "Why did the programmer quit his job? Because he didn’t get arrays."

    ]
    speak(random.choice(jokes))

def system_status():
    from head.TexttoSpeech import speak
    cpu = psutil.cpu_percent()
    ram = psutil.virtual_memory().percent
    disk = psutil.disk_usage('/').percent
    speak(f"CPU usage is {cpu} percent, RAM usage is {ram} percent, Disk usage is {disk} percent")

def tell_time():
    from head.TexttoSpeech import speak
    now = datetime.datetime.now()
    speak(f"The time is {now.strftime('%I:%M %p')} on {now.strftime('%A, %d %B %Y')}")

# ===================== BRAIN ACTIONS =====================
def brain(command):
    global driver
    from head.TexttoSpeech import speak

    try:
        from head.browser_controller import (
            open_site,
            open_search,
            close_current_tab,
            close_browser_window,
            get_current_site,
        )
    except Exception:
        from browser_controller import (
            open_site,
            open_search,
            close_current_tab,
            close_browser_window,
            get_current_site,
        )

    cmd_clean = command.strip().lower()

    # ----- AUTOMATED POWERPOINT PRESENTATION GENERATOR -----
    try:
        from head.ppt_generator import handle_ppt_command
        if handle_ppt_command(cmd_clean):
            return
    except Exception as e:
        print(f"PPT generator notice in brain: {e}")

    # ----- AUTOMATED CODE GENERATION & VS CODE PROJECT HANDLER -----
    try:
        from head.code_generator import handle_coding_command
        if handle_coding_command(cmd_clean):
            return
    except Exception as e:
        print(f"Code generator notice in brain: {e}")

    # ----- UNIFIED OPEN / CLOSE COMMAND HANDLER -----
    try:
        from head.app_manager import handle_open_or_close_command
        handled, _ = handle_open_or_close_command(cmd_clean)
        if handled:
            return
    except Exception as e:
        print(f"App manager dispatch notice in brain: {e}")

    # ----- YOUTUBE AUTOMATION -----
    if "youtube" in cmd_clean or cmd_clean.startswith("open youtube"):
        if cmd_clean in ["open youtube", "launch youtube", "start youtube", "go to youtube"]:
            try:
                from head.youtube_automation import open_youtube
                open_youtube()
                return
            except Exception as e:
                print(f"Error opening youtube: {e}")

    try:
        from head.youtube_automation import handle_youtube_command
        if handle_youtube_command(cmd_clean):
            return
    except Exception as e:
        print(f"YouTube automation notice in brain: {e}")

    # ----- GOOGLE SEARCH & BROWSER AUTOMATION -----
    try:
        from head.google_automation import handle_google_automation_command
        if handle_google_automation_command(cmd_clean):
            return
    except Exception as e:
        print(f"Google automation notice in brain: {e}")

    # ----- OPEN APPLICATIONS & WEBSITES -----
    if any(cmd_clean.startswith(pfx) for pfx in ["open ", "launch ", "start ", "run "]):
        try:
            from head.app_manager import handle_open_or_close_command
            handled, _ = handle_open_or_close_command(cmd_clean)
            if handled:
                return
        except Exception as e:
            print(f"App manager open notice: {e}")

    # ----- SEARCH ONLINE / ACTIVE SITE TOPIC SEARCH -----
    search_prefixes = ["search on google for", "search on youtube for", "search for", "search"]
    for prefix in search_prefixes:
        if cmd_clean.startswith(prefix + " ") or cmd_clean == prefix:
            query = cmd_clean[len(prefix):].strip()
            target_site = None
            if "google" in cmd_clean:
                target_site = "google"
            elif "youtube" in cmd_clean:
                target_site = "youtube"
            elif "wikipedia" in cmd_clean:
                target_site = "wikipedia"
            else:
                target_site = get_current_site() or "google"

            if not query:
                speak(f"What would you like to search on {target_site}?")
                return

            if target_site == "youtube":
                try:
                    from head.youtube_automation import yt_automation
                    yt_automation.search_song(query)
                    return
                except Exception:
                    pass

            display_name, cleaned_query = open_search(target_site, query)
            speak(f"Searching for {cleaned_query} on {display_name}")
            return

    # ----- PLAY YOUTUBE SONG -----
    if "play" in cmd_clean:
        # Check YouTube automation first for contextual commands (e.g. "play first video", "play it")
        try:
            from head.youtube_automation import handle_youtube_command
            if handle_youtube_command(cmd_clean):
                return
        except Exception:
            pass

        song = cmd_clean.replace("play", "").replace("youtube", "").strip()
        import re
        song = re.sub(r'^(?:for|about|a|an|the)\s+', '', song).strip()
        if not song or song in ["it", "that", "this", "video", "first", "the first"]:
            speak("Please tell me what song or video to play")
            return
        speak(f"Playing {song} on YouTube")

        try:
            from head.youtube_automation import auto_play_song
            auto_play_song(song)
            return
        except Exception:
            pass

        # Fallback: search & open video on YouTube via browser controller
        open_search("youtube", song)
        return

    # ----- SYSTEM STATUS -----
    if any(word in cmd_clean for word in ["cpu", "ram", "disk", "system"]):
        system_status()
        return

    # ----- TIME & DATE -----
    if "time" in cmd_clean or "date" in cmd_clean:
        tell_time()
        return

    # ----- WEATHER & PREDICTION -----
    if any(w in cmd_clean for w in ["weather", "forecast", "climate", "temperature", "rain prediction", "weather report"]):
        get_weather(cmd_clean)
        return

    # ----- NEWS -----
    if "news" in cmd_clean:
        get_news()
        return

    # ----- JOKE -----
    if "joke" in cmd_clean:
        tell_joke()
        return

    # ----- FALLBACK: LOCAL RAG KNOWLEDGE BASE, ACADEMIC SOLVER, WIKIPEDIA, OR GOOGLE -----
    if cmd_clean.isdigit() or len(cmd_clean) <= 2:
        speak("I didn't catch that clearly, please repeat.")
        return

    # 0. Local-First RAG Search (Data/Brain_data/qna_data.txt + local knowledge files)
    try:
        from head.rag_engine import query_local_rag
        rag_ans, rag_conf, rag_src = query_local_rag(cmd_clean)
        if rag_ans and rag_conf >= 0.56:
            print(f"[Brain-RAG] Answered from {rag_src} (conf={rag_conf:.2f})")
            speak(rag_ans)
            return
    except Exception as e:
        print(f"RAG lookup notice in brain: {e}")

    # 1. Academic & Universal Knowledge Engine (Math, CS, Science, GK) - Zero browser tabs
    try:
        from head.academic_solver import answer_academic_question
        ans_text, category, conf = answer_academic_question(cmd_clean)
        if ans_text and conf >= 0.60:
            speak(ans_text)
            return
    except Exception as e:
        print(f"Academic solver fallback notice in brain: {e}")

    # 2. Wikipedia Summary (lazy-imported for faster startup)
    try:
        import wikipedia
        result = wikipedia.summary(cmd_clean, sentences=2)
        speak(result)
        return
    except Exception:
        pass

    # 3. Safety Mode Check: NEVER open browser tabs if Exam Mode is active
    try:
        from head.exam_mode import exam_manager
        if exam_manager.is_active:
            speak("I could not find a confirmed answer for this query.")
            return
    except Exception:
        pass

    # 4. Fallback search on Google (only when exam mode is inactive)
    speak(f"Searching {cmd_clean} on Google")
    open_search("google", cmd_clean)

