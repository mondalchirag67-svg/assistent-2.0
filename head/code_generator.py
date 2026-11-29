

import datetime
import html
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
from typing import Dict, List, Optional, Tuple

import requests

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESKTOP_DIR = os.path.expanduser(os.path.join("~", "Desktop"))
DEFAULT_PROJECTS_DIR = DESKTOP_DIR

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(PROJECT_ROOT, ".env"), override=False)
except Exception:
    pass

# Security limits & safeguards
MAX_PROMPT_CHARS = 2400
MAX_GENERATED_FILES = 30
MAX_FILE_BYTES = 512 * 1024  # 512 KB per generated file
BLOCKED_EXTENSIONS = {
    ".exe", ".bat", ".cmd", ".vbs", ".vbe", ".msi", ".dll",
    ".sys", ".scr", ".ps1", ".reg", ".com", ".pif", ".jar"
}
WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"
}
ALLOWED_LOCAL_OLLAMA_HOSTS = {"127.0.0.1", "localhost", "::1"}

# Extension mapping by language
LANG_DEFAULT_FILE = {
    "python": "main.py",
    "web": "index.html",
    "javascript": "index.js",
    "typescript": "index.ts",
    "cpp": "main.cpp",
    "c": "main.c",
    "java": "Main.java",
    "csharp": "Program.cs",
    "go": "main.go",
    "rust": "main.rs",
    "php": "index.php",
    "flask": "app.py",
}


def find_vscode_executable() -> Optional[str]:
    """Finds the Visual Studio Code executable or CLI on Windows."""
    candidates = [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
        r"C:\Program Files\Microsoft VS Code\Code.exe",
        r"C:\Program Files (x86)\Microsoft VS Code\Code.exe",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    which_code = shutil.which("code")
    if which_code:
        # Resolve bin\code.cmd -> Code.exe when available
        candidate_exe = os.path.abspath(os.path.join(os.path.dirname(which_code), "..", "Code.exe"))
        if os.path.exists(candidate_exe):
            return candidate_exe
        return which_code
    return None


def _launch_vscode(args: List[str]) -> bool:
    """Launches VS Code cleanly as a detached process with the given arguments."""
    code_exe = find_vscode_executable()
    if not code_exe or not os.path.isfile(code_exe):
        return False
    creation = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    try:
        if code_exe.lower().endswith((".cmd", ".bat")):
            subprocess.Popen(["cmd", "/c", code_exe] + args, shell=False, creationflags=creation)
        else:
            subprocess.Popen([code_exe] + args, shell=False, creationflags=creation)
        return True
    except Exception as e:
        print(f"[CodeGenerator] VS Code launch notice: {_mask_secrets(e)}")
        return False


def find_codex_executable() -> Optional[str]:
    """Finds the OpenAI Codex CLI (`codex.cmd` / `codex`) on Windows or PATH if installed."""
    if (os.environ.get("CODEX_AGENT_ENABLED") or "true").strip().lower() in {"0", "false", "no", "off"}:
        return None
    for name in ("codex.cmd", "codex"):
        found = shutil.which(name)
        if found and os.path.isfile(found):
            return found
    appdata_cmd = os.path.expandvars(r"%APPDATA%\npm\codex.cmd")
    if os.path.isfile(appdata_cmd):
        return appdata_cmd
    return None


def find_antigravity_cli() -> Optional[str]:
    """Finds the Google Antigravity CLI (`agy`) if installed on PATH."""
    if (os.environ.get("ANTIGRAVITY_AGENT_ENABLED") or "true").strip().lower() in {"0", "false", "no", "off"}:
        return None
    for name in ("agy.cmd", "agy.exe", "agy"):
        found = shutil.which(name)
        if found and os.path.isfile(found):
            return found
    return None


def has_antigravity_sdk() -> bool:
    """Checks whether the `google-antigravity` Python SDK is installed."""
    if (os.environ.get("ANTIGRAVITY_AGENT_ENABLED") or "true").strip().lower() in {"0", "false", "no", "off"}:
        return False
    import importlib.util
    return importlib.util.find_spec("google.antigravity") is not None


def _strip_polite_wake(cmd_text: str) -> str:
    c = cmd_text.lower().strip()
    c = re.sub(r"^(?:hey\s+|hello\s+|hi\s+|ok\s+|okay\s+)?(?:jarvis|jervis|javis|jarvish|jarves)[\s,]*", "", c).strip()
    c = re.sub(r"^(?:please|can\s+you|could\s+you|would\s+you|kindly|just)\s+", "", c).strip()
    return c


def is_folder_only_command(cmd_text: str) -> bool:
    """
    Returns True when the user ONLY wants to create a folder (and optionally open it
    in VS Code) without asking to generate/write code, a website, or an app.
    """
    c = _strip_polite_wake(cmd_text)
    has_folder_create = bool(re.search(r"\b(?:make|create|new)\s+(?:a\s+)?(?:new\s+)?(?:folder|directory)\b", c))
    # Exclude "vs code" / "vscode" itself from triggering code generation when only opening folder in VS Code
    c_no_vscode = re.sub(r"\b(?:in\s+|open\s+)?(?:vs\s*code|v\.?\s*s\.?\s*code|vscode|visual\s+studio(?:\s+code)?)\b", "", c)
    # Strip explicit folder name ("called X" / "named X") before checking for code intent
    c_check = re.sub(r"\b(?:called|named)\s+[a-z0-9_\-]+", "", c_no_vscode)
    has_code_intent = bool(re.search(
        r"\b(?:write|code|program|script|website|webpage|web\s+page|chatbot|chatbord|calculator|game|file|python|java|cpp|html|css|javascript|flask|app)\b|c\+\+",
        c_check,
    ))
    return has_folder_create and not has_code_intent


def is_website_modify_command(cmd_text: str) -> bool:
    """
    Detects follow-up requests to change, customize, add items to, or upgrade an existing website
    (e.g. 'change navbar color to red in my website', 'add biryani and momo to my restaurant website',
    'add login register and online order system', 'rename website to Royal Kitchen').
    """
    if not cmd_text:
        return False
    c = _strip_polite_wake(cmd_text)

    # New project / folder creation should take the create path, not modify
    if re.search(r"\b(?:make|create|build)\s+(?:a\s+)?new\s+(?:folder|website|project)\b", c):
        return False
    if re.search(r"\b(?:make|create)\s+(?:a\s+)?folder\b", c):
        return False

    modify_verbs = r"(?:change|modify|update|edit|upgrade|fix|customize|rename|replace|add|set|improve)"
    web_targets = (
        r"(?:my\s+website|this\s+website|the\s+website|website|websit|web\s*page|webpage|"
        r"navbar|nav\s*bar|footer|home\s*page|contact\s*page|about\s*page|menu|"
        r"login\s*register|order\s*system|cart|theme\s*color|brand\s*name)"
    )
    if re.search(rf"\b{modify_verbs}\b.*\b{web_targets}\b", c) or re.search(rf"\b{web_targets}\b.*\b{modify_verbs}\b", c):
        return True
    if re.search(r"\badd\b.*\b(?:to|in|into|on)\s+(?:my\s+|the\s+|this\s+)?(?:website|websit|menu|catalog|restaurant|cafe|shop|store)\b", c):
        return True
    return False


def is_coding_command(cmd_text: str) -> bool:
    """
    Detects whether the user wants JARVIS to create a project folder,
    generate code in VS Code, or modify an existing website.
    """
    if not cmd_text:
        return False
    if is_website_modify_command(cmd_text):
        return True
    c = _strip_polite_wake(cmd_text)

    # Never hijack pure conceptual questions unless explicitly asking to write/make code
    pure_question_starts = ("what is ", "who is ", "explain ", "define ", "difference between ", "how does ")
    if c.startswith(pure_question_starts) and not any(
        k in c for k in ["write code", "write a code", "write program", "write a program", "make a folder", "create a folder", "in vs code"]
    ):
        return False

    explicit_phrases = [
        "make a folder", "create a folder", "new folder", "make folder", "create folder",
        "make a new folder", "create a new folder", "create new folder", "make new folder",
        "open folder in vs code", "open a folder in vs code", "open the folder in vs code",
        "write a code", "write code", "write the code", "write any code",
        "write program", "write a program", "write a script", "write script",
        "code in vs code", "write in vs code", "open vs code and write",
        "make a website", "create a website", "build a website", "design a website",
        "make website", "create website", "build website", "make any website",
        "professional website", "profacational website",
        "make a web page", "create a web page", "make webpage", "create webpage",
        "landing page", "make a chatbot", "create a chatbot", "build a chatbot", "write a chatbot",
        "code for a chatbot", "code for chatbot", "for a chatbot",
        "chatbord", "for a chatbord",
        "make an app", "create an app", "build an app",
        "create a project", "make a project", "build a project",
        "make a python file", "create a python file", "write a python file",
    ]
    if any(p in c for p in explicit_phrases):
        return True

    patterns = [
        r"\b(?:make|create|build|design|develop)\s+(?:[a-z0-9&'\-]+\s+){0,5}(?:folder|directory|project|website|websit|webpage|web\s*site|landing\s*page|web\s*app|webapp|site|store|ecommerce|chatbot|chatbord|game|calculator)\b",
        r"\b(?:write|generate|create|make|build)\s+(?:a\s+)?(?:[a-z0-9\+\#]+\s+){0,3}(?:code|program|script|file|app|bot|tool)\b",
        r"\bwrite\b.*\b(?:chatbot|chatbord|website|websit|webpage|calculator|game|program|script|code|app)\b",
        r"\b(?:write|code)\b.*\b(?:using|in)\s+(?:python|java|c\+\+|cpp|c|javascript|js|html|css|typescript|ts|go|rust|php|vs code|vscode)\b",
    ]
    return any(re.search(p, c) for p in patterns)


def detect_suitable_language(cmd_text: str) -> str:
    """
    Detects an explicitly requested language or selects the most suitable
    programming language for the user's task.
    """
    c = cmd_text.lower()

    if "flask" in c:
        return "flask"
    if any(k in c for k in ["website", "websit", "web site", "webpage", "web page", "landing page", "web app", "webapp", "html", "css", "portfolio"]):
        return "web"
    if any(re.search(r"\b" + re.escape(k) + r"\b", c) for k in ["python", "py"]):
        return "python"
    if any(k in c for k in ["c++", "cpp", "c plus plus"]):
        return "cpp"
    if re.search(r"\bjava\b", c):
        return "java"
    if any(re.search(r"\b" + re.escape(k) + r"\b", c) for k in ["typescript", "ts"]):
        return "typescript"
    if any(re.search(r"\b" + re.escape(k) + r"\b", c) for k in ["javascript", "js", "node", "nodejs"]):
        return "javascript"
    if any(re.search(r"\b" + re.escape(k) + r"\b", c) for k in ["c#", "csharp", "c sharp"]):
        return "csharp"
    if re.search(r"\b(?:using|in)\s+go\b|\bgolang\b", c):
        return "go"
    if re.search(r"\brust\b", c):
        return "rust"
    if re.search(r"\bphp\b", c):
        return "php"
    if re.search(r"\b(?:using|in)\s+c\b|\bc\s+(?:program|code|language)\b", c):
        return "c"

    # Automatic language selection when none was explicitly named
    web_indicators = [
        "frontend", "front end", "login page", "signup page", "dashboard",
        "blog", "store", "shop", "ecommerce", "e-commerce", "cafe", "coffee",
        "restaurant", "restunt", "resturant", "restudent", "bakery", "hotel",
        "gym", "clinic", "hospital", "school", "college", "academy",
        "real estate", "travel", "resort", "salon", "spa", "agency", "saas",
        "gaming", "esports"
    ]
    if any(w in c for w in web_indicators):
        return "web"

    return "python"


def _sanitize_folder_name(name: str) -> str:
    """Converts a string into a safe snake_case folder name."""
    cleaned = re.sub(r"[^a-zA-Z0-9\s_-]", "", name).strip().lower()
    cleaned = re.sub(r"[\s-]+", "_", cleaned)
    return cleaned.strip("_") or "jarvis_project"


def extract_folder_name_and_task(cmd_text: str) -> Tuple[str, str, bool]:
    """Extracts (folder_name, clean_task_description, use_desktop)."""
    c = _strip_polite_wake(cmd_text)
    use_workspace = ("in workspace" in c or "in projects" in c)
    use_desktop = not use_workspace

    folder_name = None
    reserved_words = {"a", "an", "the", "and", "in", "on", "for", "to", "with", "desktop", "vs", "code", "vscode", "folder", "directory"}
    name_patterns = [
        r"(?:folder|directory|project)\s+(?:named|called|name)\s+([a-zA-Z0-9_\-]+)",
        r"(?:make|create)\s+(?:a\s+)?(?:new\s+)?(?:folder|directory)\s+(?:as\s+|for\s+|named\s+|called\s+)?([a-zA-Z0-9_\-]+)\b",
    ]
    for pat in name_patterns:
        m = re.search(pat, c)
        if m:
            candidate = m.group(1).strip()
            if candidate not in reserved_words:
                folder_name = _sanitize_folder_name(candidate)
                break

    task = c
    strip_phrases = [
        r"\b(?:first|frist|then|than|and then|after that)\b",
        r"\b(?:make|create)\s+(?:a\s+)?(?:new\s+)?(?:folder|directory)(?:\s+(?:named|called|name)\s+[a-zA-Z0-9_\-]+)?\b",
        r"\bopen\s+(?:this\s+|the\s+|a\s+)?(?:folder\s+)?(?:in\s+)?(?:vs\s*code|v\.?\s*s\.?\s*code|vscode|visual\s+studio(?:\s+code)?)\b",
        r"\bin\s+(?:vs\s*code|v\.?\s*s\.?\s*code|vscode|visual\s+studio(?:\s+code)?)\b",
        r"\buse\s+suitable\s+programming\s+language\b",
        r"\b(?:on|in)\s+(?:my\s+)?desktop\b",
        r"\b(?:write|create|make|build)\s+(?:a\s+)?(?:the\s+)?(?:code|program|script)\s+(?:for|to|of)?\b",
    ]
    for pat in strip_phrases:
        task = re.sub(pat, " ", task).strip()

    task = re.sub(r"^(?:and|for|to|a|an|the)\s+", "", task).strip()
    task = re.sub(r"\s+", " ", task).strip() or c

    if not folder_name:
        stop_words = {
            "a", "an", "the", "for", "to", "of", "in", "on", "with", "using",
            "write", "make", "create", "build", "design", "code", "program", "script",
            "python", "java", "cpp", "javascript", "html", "css", "and", "or",
            "folder", "directory", "open", "vs", "vscode", "visual", "studio",
            "fully", "full", "professional", "profacational", "modern", "complete",
            "responsive", "beautiful", "any", "new", "thing", "own"
        }
        words = [w for w in re.findall(r"[a-z0-9]+", task) if w not in stop_words]
        if words:
            folder_name = _sanitize_folder_name("_".join(words[:4]))
        else:
            folder_name = f"jarvis_folder_{datetime.datetime.now().strftime('%H%M%S')}"

    return folder_name, task, use_desktop


# ===================== SECURITY & PARSING HELPERS =====================

def _get_clean_env_key(var_name: str) -> Optional[str]:
    """Reads an API key safely, ignoring empty or placeholder values."""
    val = (os.environ.get(var_name) or "").strip()
    if not val or val.lower() in {"your_api_key", "your_api_key_here", "none", "null"}:
        return None
    return val


def _mask_secrets(text: str) -> str:
    """Redacts any configured API key values from log or error messages."""
    masked = str(text)
    for var in ("OPENAI_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        secret = os.environ.get(var)
        if secret and len(secret) > 4:
            masked = masked.replace(secret, "***REDACTED***")
    return masked


def _get_safe_ollama_url() -> str:
    """Validates that OLLAMA_BASE_URL points strictly to localhost to prevent SSRF."""
    raw_url = (os.environ.get("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").strip().rstrip("/")
    try:
        parsed = urllib.parse.urlparse(raw_url)
        if parsed.scheme in {"http", "https"} and (parsed.hostname or "").lower() in ALLOWED_LOCAL_OLLAMA_HOSTS:
            return raw_url
    except Exception:
        pass
    return "http://127.0.0.1:11434"


def _is_safe_target_root(target_root: str) -> bool:
    """Blocks writing projects into OS system folders or assistant core directories."""
    real_target = os.path.realpath(target_root)
    drive, tail = os.path.splitdrive(real_target)
    # Never write directly to drive root (e.g., C:\)
    if tail in {"", "\\", "/"}:
        return False

    forbidden_prefixes = [
        os.path.realpath(os.environ.get("WINDIR", r"C:\Windows")),
        os.path.realpath(os.environ.get("ProgramFiles", r"C:\Program Files")),
        os.path.realpath(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
        os.path.realpath(os.path.join(PROJECT_ROOT, "head")),
        os.path.realpath(os.path.join(PROJECT_ROOT, "GUI")),
        os.path.realpath(os.path.join(PROJECT_ROOT, "Data")),
    ]
    for f_path in forbidden_prefixes:
        try:
            if os.path.commonpath([real_target, f_path]) == f_path:
                return False
        except ValueError:
            continue
    return True


def _sanitize_filename(filename: str, fallback: str) -> Optional[str]:
    """
    Prevents directory traversal, null-byte injection, reserved Windows names,
    and dangerous binary/script extensions. Returns None if unsafe.
    """
    if not filename or "\x00" in filename:
        return None
    clean = re.sub(r"^[a-zA-Z]:", "", filename.strip()).replace("\\", "/").lstrip("/")
    parts = []
    for part in clean.split("/"):
        p = part.strip()
        if not p or p in {".", ".."}:
            continue
        stem = os.path.splitext(p)[0].upper()
        if stem in WINDOWS_RESERVED_NAMES:
            return None
        parts.append(p)

    safe_rel = "/".join(parts) if parts else fallback
    ext = os.path.splitext(safe_rel)[1].lower()
    if ext in BLOCKED_EXTENSIONS:
        return None
    return safe_rel


def _resolve_safe_path(base_folder: str, relative_filename: str) -> Optional[str]:
    """Resolves a path and verifies it stays strictly inside base_folder."""
    base_real = os.path.realpath(base_folder)
    candidate_real = os.path.realpath(os.path.join(base_real, relative_filename))
    try:
        if os.path.commonpath([base_real, candidate_real]) != base_real:
            return None
    except ValueError:
        return None
    return candidate_real


def parse_ai_code_output(raw_text: str, lang: str) -> Dict[str, str]:
    """
    Parses dynamically generated AI output into {filename: source_code}.
    Enforces file count, size, extension, and path safety limits.
    """
    if not raw_text or not raw_text.strip():
        return {}

    text = raw_text.strip()
    default_file = LANG_DEFAULT_FILE.get(lang, "main.py")

    def _safe_add(target_map: Dict[str, str], fname: str, code_str: str):
        if len(target_map) >= MAX_GENERATED_FILES:
            return
        safe_name = _sanitize_filename(fname, default_file)
        if not safe_name:
            return
        if len(code_str.encode("utf-8", errors="ignore")) > MAX_FILE_BYTES:
            return
        target_map[safe_name] = code_str

    # 1. Try extracting JSON object (either raw or inside ```json ... ```)
    json_candidates = []
    fenced_json = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL | re.IGNORECASE)
    if fenced_json:
        json_candidates.append(fenced_json.group(1))
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        json_candidates.append(text[first_brace:last_brace + 1])

    for candidate in json_candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict) and parsed:
                if "files" in parsed and isinstance(parsed["files"], dict):
                    parsed = parsed["files"]
                files_map: Dict[str, str] = {}
                for k, v in parsed.items():
                    if isinstance(k, str) and isinstance(v, str) and v.strip():
                        # Unescape double-escaped newlines/quotes if LLM double-encoded file strings
                        cleaned_v = v
                        if "\\n" in cleaned_v and cleaned_v.count("\n") <= 2:
                            cleaned_v = cleaned_v.replace("\\r\\n", "\n").replace("\\n", "\n").replace('\\"', '"').replace("\\t", "\t")
                        _safe_add(files_map, k, cleaned_v)
                if files_map:
                    return files_map
        except Exception:
            pass

    # 2. Try extracting fenced code blocks (```html ... ```, ```css ... ```, ```python ... ```)
    block_pattern = re.compile(r"```([a-zA-Z0-9_\-\.\+\s]*)\n(.*?)```", re.DOTALL)
    blocks = block_pattern.findall(text)
    if blocks:
        ext_map = {
            "python": "main.py", "py": "main.py",
            "html": "index.html", "css": "style.css",
            "javascript": "script.js", "js": "script.js",
            "typescript": "index.ts", "ts": "index.ts",
            "cpp": "main.cpp", "c++": "main.cpp", "c": "main.c",
            "java": "Main.java", "go": "main.go", "rust": "main.rs", "php": "index.php",
        }
        files_map = {}
        for idx, (tag, code_body) in enumerate(blocks):
            tag_clean = tag.strip().lower()
            code_clean = code_body.strip()
            if not code_clean or tag_clean == "json":
                continue
            if "." in tag_clean and " " not in tag_clean:
                fname = tag_clean
            else:
                first_line = code_clean.splitlines()[0].strip() if code_clean else ""
                m_fname = re.match(r"^(?://|#|<!--)\s*(?:file(?:name)?:\s*)?([a-zA-Z0-9_\-/]+\.[a-zA-Z0-9]+)", first_line, re.I)
                fname = m_fname.group(1) if m_fname else ext_map.get(tag_clean, default_file)
            safe_name = _sanitize_filename(fname, default_file)
            if not safe_name:
                continue
            if safe_name in files_map:
                base, ext = os.path.splitext(safe_name)
                safe_name = f"{base}_{idx + 1}{ext}"
            _safe_add(files_map, safe_name, code_clean + "\n")
        if files_map:
            return files_map

    # 3. Fallback: treat cleaned response as single file ONLY when it is genuine raw code (never truncated JSON/markdown)
    looks_like_json_wrapper = (
        text.lstrip().startswith(("{", "```json", "```JSON"))
        or '"index.html":' in text[:300]
        or "'index.html':" in text[:300]
        or ('\\n' in text and text.count('\n') < 6)
    )
    if (
        not looks_like_json_wrapper
        and len(text) > 10
        and any(tok in text for tok in ["def ", "import ", "print(", "#include", "public class", "<html", "function ", "const ", "console.log"])
    ):
        files_map = {}
        _safe_add(files_map, default_file, text + "\n")
        return files_map

    return {}


# ===================== DYNAMIC AI PROVIDERS =====================

def _build_prompt(
    task: str,
    lang: str,
    full_cmd: str,
    image_rel_paths: Optional[Dict[str, str]] = None,
) -> Tuple[str, str]:
    lang_label = "HTML, CSS, and JavaScript" if lang == "web" else lang
    safe_cmd = str(full_cmd)[:MAX_PROMPT_CHARS]
    safe_task = str(task)[:MAX_PROMPT_CHARS]
    if lang == "web":
        img_paths_str = ", ".join(
            f"{k}={v}" for k, v in sorted((image_rel_paths or {}).items())
        ) or "hero=assets/images/hero.jpg, about=assets/images/about.jpg, item_1=assets/images/item_1.jpg, item_2=assets/images/item_2.jpg, item_3=assets/images/item_3.jpg, gallery_1=assets/images/gallery_1.jpg"
        system_prompt = (
            "You are a senior full-stack web designer and frontend engineer. Build a complete, rich, production-grade, "
            "Bootstrap 5 multi-page responsive website arranged cleanly in folders: "
            "`index.html`, `pages/menu.html` (or `pages/services.html`), `pages/about.html`, `pages/contact.html`, "
            "`pages/login.html`, `assets/css/style.css`, and `assets/js/script.js`. "
            "Use Bootstrap 5.3 + Bootstrap Icons across ALL pages, keep the EXACT SAME Navbar and Footer layout on EVERY page, "
            "include a working Login & Register account modal/page (localStorage), a live Online Order Bag & Checkout drawer, "
            "live search & category filter, topic-relevant items/dishes/services, FAQ accordion, and contact form. "
            "Return ONLY a valid JSON object mapping those exact file paths to complete file contents."
        )
        user_prompt = (
            f"User request: {safe_cmd}\n"
            f"Website topic: {safe_task}\n"
            f"Local collected images already saved inside the project: {img_paths_str}\n"
            "Use those local `assets/images/...` paths from `index.html` and `../assets/images/...` from `pages/*.html`. "
            "Link CSS via `assets/css/style.css` (`../assets/css/style.css` in `pages/`) and JS via `assets/js/script.js`. "
            "Return complete, richly styled, runnable files as a JSON object."
        )
        return system_prompt, user_prompt

    system_prompt = (
        "You are an expert software engineer. Generate complete, clean, runnable, well-structured code "
        "for the user's request. Return ONLY a valid JSON object mapping filenames to their complete file contents "
        "(for example {\"main.py\": \"...\"}). Do not include explanations outside the JSON."
    )
    user_prompt = (
        f"User request: {safe_cmd}\n"
        f"Task summary: {safe_task}\n"
        f"Target language/stack: {lang_label}\n"
        "Write the complete, working implementation files as a JSON object."
    )
    return system_prompt, user_prompt


_PROVIDER_COOLDOWN_UNTIL: Dict[str, float] = {}


def _provider_on_cooldown(name: str) -> bool:
    return time.time() < _PROVIDER_COOLDOWN_UNTIL.get(name, 0.0)


def _mark_provider_failed(name: str, ttl: float = 120.0) -> None:
    _PROVIDER_COOLDOWN_UNTIL[name] = time.time() + ttl


def _try_ollama(system_prompt: str, user_prompt: str, timeout_sec: float = 28.0) -> Optional[str]:
    """Uses local Ollama server (localhost-only) if running on the user's machine."""
    if _provider_on_cooldown("ollama"):
        return None
    base_url = _get_safe_ollama_url()
    try:
        tags_resp = requests.get(f"{base_url}/api/tags", timeout=1.0)
        if tags_resp.status_code != 200:
            _mark_provider_failed("ollama", ttl=45.0)
            return None
        models = [m.get("name") for m in tags_resp.json().get("models", []) if m.get("name")]
        if not models:
            _mark_provider_failed("ollama", ttl=45.0)
            return None

        configured_model = (os.environ.get("OLLAMA_MODEL") or "").strip()
        if configured_model and configured_model in models:
            preferred = configured_model
        else:
            preferred = next(
                (m for m in models if any(k in m.lower() for k in ["coder", "code", "qwen", "deepseek", "llama"])),
                models[0],
            )
        chat_resp = requests.post(
            f"{base_url}/api/chat",
            json={
                "model": preferred,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
            },
            timeout=timeout_sec,
        )
        if chat_resp.status_code == 200:
            return chat_resp.json().get("message", {}).get("content")
    except Exception as e:
        _mark_provider_failed("ollama", ttl=45.0)
        print(f"[CodeGenerator] Ollama notice: {_mask_secrets(e)}")
    return None


def _try_env_api_providers(system_prompt: str, user_prompt: str, timeout_sec: float = 25.0) -> Optional[str]:
    """Uses OpenAI, Groq, or Gemini API if an API key is configured in .env / environment."""
    openai_key = _get_clean_env_key("OPENAI_API_KEY")
    if openai_key and not _provider_on_cooldown("openai"):
        try:
            r = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.3,
                    "max_tokens": 4096,
                },
                timeout=timeout_sec,
            )
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"]
            if r.status_code in (400, 401, 403, 429):
                _mark_provider_failed("openai", ttl=120.0)
        except Exception as e:
            _mark_provider_failed("openai", ttl=90.0)
            print(f"[CodeGenerator] OpenAI notice: {_mask_secrets(e)}")

    groq_key = _get_clean_env_key("GROQ_API_KEY")
    if groq_key and not _provider_on_cooldown("groq"):
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.3,
                    "max_tokens": 4096,
                },
                timeout=timeout_sec,
            )
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"]
            if r.status_code in (400, 401, 403, 429):
                _mark_provider_failed("groq", ttl=120.0)
        except Exception as e:
            _mark_provider_failed("groq", ttl=90.0)
            print(f"[CodeGenerator] Groq notice: {_mask_secrets(e)}")

    gemini_key = _get_clean_env_key("GEMINI_API_KEY") or _get_clean_env_key("GOOGLE_API_KEY")
    if gemini_key and not _provider_on_cooldown("gemini"):
        try:
            from head.ai_engine import generate_gemini_text
            text, status = generate_gemini_text(
                f"{system_prompt}\n\n{user_prompt}",
                max_tokens=4096,
                temperature=0.3,
                timeout_sec=timeout_sec,
                api_key=gemini_key,
            )
            if text:
                return text
            if status in (400, 401, 403, 429):
                _mark_provider_failed("gemini", ttl=120.0)
        except Exception as e:
            _mark_provider_failed("gemini", ttl=90.0)
            print(f"[CodeGenerator] Gemini notice: {_mask_secrets(e)}")

    return None


def _try_pollinations_ai(system_prompt: str, user_prompt: str, timeout_sec: float = 25.0) -> Optional[str]:
    """Keyless public AI code generation endpoint (OpenAI-compatible + direct fallback)."""
    if _provider_on_cooldown("pollinations"):
        return None
    try:
        r = requests.post(
            "https://text.pollinations.ai/openai",
            headers={"Content-Type": "application/json"},
            json={
                "model": "openai",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "seed": int(time.time()) % 100000,
            },
            timeout=timeout_sec,
        )
        if r.status_code == 200:
            data = r.json()
            choices = data.get("choices", [])
            if choices:
                return choices[0].get("message", {}).get("content")
        # Direct text endpoint fallback if /openai rejects
        r2 = requests.post(
            "https://text.pollinations.ai/",
            headers={"Content-Type": "application/json"},
            json={
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "model": "openai",
                "jsonMode": False,
            },
            timeout=timeout_sec,
        )
        if r2.status_code == 200 and len(r2.text.strip()) > 20:
            return r2.text.strip()
        if r.status_code in (400, 401, 403, 429, 502, 503):
            _mark_provider_failed("pollinations", ttl=90.0)
    except Exception:
        _mark_provider_failed("pollinations", ttl=90.0)
    return None


def _try_web_code_search(task: str, lang: str) -> Optional[str]:
    """Fetches a real code snippet from DuckDuckGo / StackOverflow if AI endpoints fail."""
    try:
        query = f"{task} {lang} code example"
        r = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=5.0,
        )
        links = re.findall(r'class="result__a"[^>]*href="([^"]+)"', r.text)
        for link in links[:3]:
            if "uddg=" in link:
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
                link = qs.get("uddg", [link])[0]
            if any(d in link for d in ["geeksforgeeks.org", "programiz.com", "w3schools.com", "stackoverflow.com"]):
                page = requests.get(link, headers={"User-Agent": "Mozilla/5.0"}, timeout=5.0)
                code_blocks = re.findall(r"<(?:pre|code)[^>]*>(.*?)</(?:pre|code)>", page.text, re.DOTALL | re.IGNORECASE)
                for block in code_blocks:
                    clean_code = html.unescape(re.sub(r"<[^>]+>", "", block)).strip()
                    if len(clean_code) > 40 and ("\n" in clean_code):
                        return clean_code
    except Exception:
        pass
    return None


def _read_generated_text_files(folder_path: str) -> Dict[str, str]:
    """Reads text source files created inside folder_path (excluding image binaries and IDE metadata)."""
    found: Dict[str, str] = {}
    for dp, dn, fn in os.walk(folder_path):
        dn[:] = [d for d in dn if d not in {".git", "__pycache__", "node_modules", ".vscode"}]
        for fname in fn:
            ext = os.path.splitext(fname)[1].lower()
            if ext in {".jpg", ".jpeg", ".png", ".webp", ".svg", ".ico"} or fname == ".jarvis_project.json":
                continue
            full_p = os.path.join(dp, fname)
            rel_p = os.path.relpath(full_p, folder_path).replace("\\", "/")
            if os.path.getsize(full_p) <= MAX_FILE_BYTES:
                try:
                    with open(full_p, "r", encoding="utf-8", errors="ignore") as f:
                        found[rel_p] = f.read()
                except Exception:
                    pass
    return found


def _try_antigravity_workspace_agent(
    folder_path: str,
    task_instruction: str,
    lang: str,
    image_rel_paths: Optional[Dict[str, str]] = None,
    timeout_sec: float = 90.0,
) -> Optional[Dict[str, str]]:
    """
    Backend hook for Google Antigravity (`google-antigravity` Python SDK or `agy` CLI)
    when installed. Follows the 4-stage Antigravity frontend-design orchestrator workflow
    (Brief -> Multi-Page Build -> Asset Verification -> Polish).
    """
    if _provider_on_cooldown("antigravity"):
        return None

    has_sdk = has_antigravity_sdk()
    agy_exe = find_antigravity_cli()
    if not has_sdk and not agy_exe:
        return None

    img_hint = ", ".join(sorted((image_rel_paths or {}).values())) or "assets/images/*.jpg"
    brief_prompt = (
        f"Act as a senior Antigravity frontend-design engineer inside workspace `{folder_path}`. "
        f"Build or update a production-grade {lang} project for: {task_instruction}. "
        "CRITICAL: NEVER delete any files or folders. "
        + (
            f"Create 5 unified Bootstrap 5 pages (`index.html`, `pages/menu.html` or `pages/services.html`, "
            f"`pages/about.html`, `pages/contact.html`, `pages/login.html`), shared `assets/css/style.css`, "
            f"shared `assets/js/script.js` with Login/Register auth + Online Order Bag drawer, identical Navbar & Footer "
            f"across all pages, and bind the existing images ({img_hint}) cleanly with zero broken links."
            if lang == "web"
            else f"Write complete, clean, runnable {lang} files and verify syntax cleanly."
        )
    )

    if has_sdk:
        try:
            import asyncio
            from google.antigravity import Agent, LocalAgentConfig, CapabilitiesConfig

            async def _run_sdk():
                cfg = LocalAgentConfig(
                    system_instructions=(
                        f"Operate strictly inside {folder_path}. "
                        "Plan the design brief, implement all arranged files cleanly, verify all links/syntax, and never delete files."
                    ),
                    capabilities=CapabilitiesConfig(),
                )
                async with Agent(cfg) as agent:
                    resp = await asyncio.wait_for(agent.chat(brief_prompt), timeout=timeout_sec)
                    async for _ in resp:
                        pass

            asyncio.run(_run_sdk())
            written = _read_generated_text_files(folder_path)
            if written:
                if lang == "web":
                    from head.web_builder import _is_professional_web_output, normalize_web_files_layout
                    normalized = normalize_web_files_layout(written, image_rel_paths or {})
                    if _is_professional_web_output(normalized):
                        return normalized
                else:
                    return written
        except Exception as e:
            _mark_provider_failed("antigravity", ttl=180.0)
            print(f"[CodeGenerator] Antigravity SDK notice: {_mask_secrets(e)}")

    if agy_exe:
        try:
            cmd = (["cmd", "/c", agy_exe] if agy_exe.lower().endswith(".cmd") else [agy_exe]) + [
                "--cwd", folder_path, "-p", brief_prompt
            ]
            proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout_sec, check=False)
            if proc.returncode == 0:
                written = _read_generated_text_files(folder_path)
                if written:
                    if lang == "web":
                        from head.web_builder import _is_professional_web_output, normalize_web_files_layout
                        normalized = normalize_web_files_layout(written, image_rel_paths or {})
                        if _is_professional_web_output(normalized):
                            return normalized
                    else:
                        return written
            _mark_provider_failed("antigravity", ttl=180.0)
        except Exception as e:
            _mark_provider_failed("antigravity", ttl=180.0)
            print(f"[CodeGenerator] Antigravity CLI notice: {_mask_secrets(e)}")

    return None


def _try_codex_workspace_agent(
    folder_path: str,
    task_instruction: str,
    lang: str,
    image_rel_paths: Optional[Dict[str, str]] = None,
    timeout_sec: float = 75.0,
) -> Optional[Dict[str, str]]:
    """
    Uses locally installed OpenAI Codex CLI (`codex exec`) inside a workspace-write sandbox
    scoped strictly to `folder_path` for agentic code/website generation and modification.
    """
    if _provider_on_cooldown("codex"):
        return None
    codex_exe = find_codex_executable()
    if not codex_exe:
        return None

    if lang == "web":
        img_hint = ", ".join(sorted((image_rel_paths or {}).values())) or "assets/images/*.jpg"
        agent_prompt = (
            f"Build or update a complete, production-grade Bootstrap 5 multi-page website inside this folder for: {task_instruction}. "
            f"CRITICAL RULES: NEVER delete any files or folders. Keep the EXACT SAME responsive Bootstrap 5 Navbar & Footer on ALL pages "
            f"(`index.html`, `pages/menu.html` or `pages/services.html`, `pages/about.html`, `pages/contact.html`, `pages/login.html`). "
            f"Put shared styles in `assets/css/style.css` and shared JS in `assets/js/script.js` with Login/Register auth and Online Order Cart Drawer. "
            f"Use the already-collected local images ({img_hint}) with proper relative paths (`assets/images/...` in index.html, `../assets/images/...` in pages/*.html). "
            f"Verify zero broken asset links."
        )
    else:
        agent_prompt = (
            f"Write complete, clean, runnable {lang} code inside this workspace folder for: {task_instruction}. "
            f"CRITICAL RULE: NEVER delete any existing file or folder. Verify syntax and create a brief README.md."
        )

    cmd = (
        ["cmd", "/c", codex_exe] if codex_exe.lower().endswith((".cmd", ".bat")) else [codex_exe]
    ) + [
        "exec",
        "-C", folder_path,
        "--skip-git-repo-check",
        "-s", "workspace-write",
        "--ephemeral",
        agent_prompt,
    ]
    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        out_lower = ((proc.stdout or "") + "\n" + (proc.stderr or "")).lower()
        if proc.returncode != 0 or any(err in out_lower for err in ("not logged in", "unauthorized", "access is denied", "api key", "failed to connect")):
            _mark_provider_failed("codex", ttl=180.0)
            return None

        written = _read_generated_text_files(folder_path)
        if not written:
            return None
        if lang == "web":
            from head.web_builder import _is_professional_web_output, normalize_web_files_layout
            normalized = normalize_web_files_layout(written, image_rel_paths or {})
            if _is_professional_web_output(normalized):
                return normalized
            return None
        return written
    except subprocess.TimeoutExpired:
        _mark_provider_failed("codex", ttl=120.0)
    except Exception as e:
        _mark_provider_failed("codex", ttl=180.0)
        print(f"[CodeGenerator] Codex CLI notice: {_mask_secrets(e)}")
    return None


def _verify_and_heal_project_files(folder_path: str, created_paths: List[str], lang: str, task: str) -> None:
    """Antigravity-style verify-and-fix check: validates syntax of generated Python/JSON files cleanly."""
    for p in created_paths:
        if not os.path.isfile(p):
            continue
        low = p.lower()
        if low.endswith(".py"):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    src = f.read()
                compile(src, p, "exec")
            except SyntaxError as syn_err:
                fix_sys = "You are a senior Python engineer. Fix ONLY the syntax error and return valid Python code inside ```python ... ```."
                fix_usr = f"Task: {task}\nSyntaxError: {syn_err}\nCode:\n{src[:3500]}"
                raw = (
                    _try_ollama(fix_sys, fix_usr, timeout_sec=12.0)
                    or _try_env_api_providers(fix_sys, fix_usr, timeout_sec=12.0)
                    or _try_pollinations_ai(fix_sys, fix_usr, timeout_sec=12.0)
                )
                if raw:
                    healed_map = parse_ai_code_output(raw, "python")
                    healed_src = next(iter(healed_map.values()), None) if healed_map else None
                    if healed_src:
                        try:
                            compile(healed_src, p, "exec")
                            with open(p, "w", encoding="utf-8") as fw:
                                fw.write(healed_src)
                        except SyntaxError:
                            pass
        elif low.endswith(".json"):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    json.load(f)
            except Exception:
                pass


def generate_code_dynamically(
    task: str,
    lang: str,
    full_cmd: str,
    folder_name: str = "jarvis_project",
    image_rel_paths: Optional[Dict[str, str]] = None,
    web_profile: Optional[Dict] = None,
) -> Tuple[Dict[str, str], str]:
    """
    Dynamically generates code for ANY user request without hardcoded stubs.
    For `web` projects, ensures full multi-page architecture using collected local images
    and organized folders (`assets/css`, `assets/js`, `assets/images`, `pages`).
    Returns (files_map, source_provider).
    """
    system_prompt, user_prompt = _build_prompt(task, lang, full_cmd, image_rel_paths=image_rel_paths)
    ai_timeout = 28.0 if lang == "web" else 15.0

    def _accept_or_upgrade_web(parsed_files: Dict[str, str], provider_name: str) -> Optional[Tuple[Dict[str, str], str]]:
        if lang != "web":
            return parsed_files, provider_name
        from head.web_builder import _is_professional_web_output, normalize_web_files_layout
        normalized = normalize_web_files_layout(parsed_files, image_rel_paths or {})
        if _is_professional_web_output(normalized):
            return normalized, provider_name
        return None

    # 1. Local Ollama (fastest & private if running)
    raw = _try_ollama(system_prompt, user_prompt, timeout_sec=ai_timeout)
    if raw:
        parsed = parse_ai_code_output(raw, lang)
        if parsed:
            accepted = _accept_or_upgrade_web(parsed, "ollama")
            if accepted:
                return accepted

    # 2. Configured API Keys (OpenAI / Groq / Gemini)
    raw = _try_env_api_providers(system_prompt, user_prompt, timeout_sec=ai_timeout)
    if raw:
        parsed = parse_ai_code_output(raw, lang)
        if parsed:
            accepted = _accept_or_upgrade_web(parsed, "cloud_api")
            if accepted:
                return accepted

    # 3. Keyless Pollinations AI endpoint
    raw = _try_pollinations_ai(system_prompt, user_prompt, timeout_sec=ai_timeout)
    if raw:
        parsed = parse_ai_code_output(raw, lang)
        if parsed:
            accepted = _accept_or_upgrade_web(parsed, "ai_engine")
            if accepted:
                return accepted

    # 4. Full Professional Multi-Page Web Architecture (for websites when AI endpoints are unavailable or minimal)
    if lang == "web":
        from head.web_builder import build_professional_website_files
        pro_files = build_professional_website_files(
            task=task,
            folder_name=folder_name,
            image_rel_paths=image_rel_paths or {},
            profile=web_profile,
        )
        return pro_files, "professional_web_studio"

    # 5. Live Web Code Search fallback for non-web code
    snippet = _try_web_code_search(task, lang)
    if snippet:
        default_file = LANG_DEFAULT_FILE.get(lang, "main.py")
        return {default_file: snippet + "\n"}, "web_search"

    # 6. Offline minimal clean file scaffold (only when no AI/internet is reachable)
    default_file = LANG_DEFAULT_FILE.get(lang, "main.py")
    comment_prefix = "//" if lang in {"javascript", "typescript", "cpp", "c", "java", "csharp", "go", "rust", "php"} else "#"
    return {
        default_file: (
            f"{comment_prefix} Task: {task}\n"
            f"{comment_prefix} Note: Connect to the internet or run local Ollama for full AI code generation.\n\n"
            + ("def main():\n    pass\n\nif __name__ == '__main__':\n    main()\n" if lang in {"python", "flask"} else "")
        )
    }, "offline_scaffold"


# ===================== FOLDER CREATION & VS CODE WORKFLOW =====================

def _get_unique_folder_path(target_root: str, folder_name: str) -> str:
    """
    Returns a folder path inside target_root without EVER deleting or overwriting
    existing folders. Creates a timestamped name if a non-empty folder already exists.
    """
    candidate = os.path.join(target_root, folder_name)
    if os.path.exists(candidate) and os.listdir(candidate):
        suffix = datetime.datetime.now().strftime("%H%M%S")
        candidate = os.path.join(target_root, f"{folder_name}_{suffix}")
    return candidate


def _ai_modify_website(instruction: str, context_excerpt: str) -> Optional[Dict[str, str]]:
    """Asks configured AI providers to modify an existing website when custom structural edits are requested."""
    sys_p = (
        "You are an expert Bootstrap 5 web developer updating an existing website project. "
        "Return ONLY a valid JSON object mapping relative file paths (such as `index.html`, `assets/css/style.css`, "
        "`assets/js/script.js`, `pages/contact.html`) to their complete updated file contents."
    )
    usr_p = f"Requested modification: {instruction}\n\nExisting project context:\n{context_excerpt}"
    for fn in (_try_ollama, _try_env_api_providers, _try_pollinations_ai):
        raw = fn(sys_p, usr_p, timeout_sec=24.0)
        if raw:
            parsed = parse_ai_code_output(raw, "web")
            if parsed:
                return parsed
    return None


def _notify_hud_processing(message: str) -> None:
    """Updates GUI HUD to 'processing' state with a live status message while JARVIS builds."""
    try:
        from GUI.bridge import bridge
        bridge.set_state("processing")
        with bridge._lock:
            bridge.active_command = message
            bridge.last_jarvis_speech = message
    except Exception:
        pass


def create_project_and_open_vscode(
    cmd_text: str,
    base_dir: Optional[str] = None,
    open_vscode: bool = True
) -> Dict:
    """
    Create-only & iterative modification workflow (NEVER deletes any folder or file):
    - If modifying an existing website ('change navbar color', 'add pizza to menu', etc.),
      updates all consistent pages/assets directly in the existing project and reloads VS Code.
    - Otherwise creates the new folder, opens VS Code, collects optimized topic images,
      and generates full Bootstrap 5 multi-page websites or code files.
    """
    # Step 0: Route modification commands to existing website folder when one exists
    if is_website_modify_command(cmd_text):
        from head.web_builder import modify_existing_website, resolve_target_project_folder
        search_roots = [base_dir] if base_dir else [DESKTOP_DIR, os.path.join(PROJECT_ROOT, "projects")]
        target_folder = resolve_target_project_folder(cmd_text, search_roots=search_roots)
        if target_folder:
            def _agent_or_ai_modify(instr: str, ctx: str) -> Optional[Dict[str, str]]:
                codex_res = _try_codex_workspace_agent(target_folder, instr, "web", timeout_sec=60.0)
                if codex_res:
                    return codex_res
                return _ai_modify_website(instr, ctx)

            mod_res = modify_existing_website(target_folder, cmd_text, ai_modify_fn=_agent_or_ai_modify)
            editor_files = [
                p for p in mod_res.get("files", [])
                if not p.lower().endswith((".json", ".jpg", ".jpeg", ".png", ".webp", ".svg"))
            ][:6]
            vscode_opened = False
            if open_vscode:
                args = ["--reuse-window"] + (editor_files or [os.path.join(target_folder, "index.html")])
                vscode_opened = _launch_vscode(args)
            return {
                "status": "ok",
                "folder_path": target_folder,
                "language": "web",
                "provider": "website_modifier",
                "files": mod_res.get("files", []),
                "vscode_opened": vscode_opened,
                "summary": mod_res.get("summary", "Website updated."),
                "modified": True,
            }

    lang = detect_suitable_language(cmd_text)
    folder_name, task, use_desktop = extract_folder_name_and_task(cmd_text)
    folder_only = is_folder_only_command(cmd_text)

    if base_dir:
        target_root = base_dir
    elif use_desktop:
        target_root = os.path.expanduser(os.path.join("~", "Desktop"))
    else:
        target_root = DEFAULT_PROJECTS_DIR

    if not _is_safe_target_root(target_root):
        target_root = DEFAULT_PROJECTS_DIR

    # Step 1: Create-only — make root and unique project folder immediately
    _notify_hud_processing(f"Creating project folder {folder_name}...")
    os.makedirs(target_root, exist_ok=True)
    folder_path = _get_unique_folder_path(target_root, folder_name)
    os.makedirs(folder_path, exist_ok=True)

    # Step 2: Open the newly created folder in VS Code right away
    vscode_opened = False
    if open_vscode:
        vscode_opened = _launch_vscode(["--new-window", folder_path])

    if folder_only:
        summary = (
            f"I have created the folder {os.path.basename(folder_path)}"
            + (" and opened it in VS Code." if vscode_opened else ".")
        )
        return {
            "status": "ok",
            "folder_path": folder_path,
            "language": lang,
            "provider": "folder_only",
            "files": [],
            "vscode_opened": vscode_opened,
            "summary": summary,
        }

    # Step 3: For websites, arrange folder layout cleanly & auto-collect suitable images
    image_rel_paths: Dict[str, str] = {}
    image_sources: Dict[str, str] = {}
    web_profile: Optional[Dict] = None
    if lang == "web":
        _notify_hud_processing("Collecting suitable images and organizing website folders...")
        from head.web_builder import (
            analyze_website_topic,
            build_vscode_support_files,
            collect_website_images,
            enrich_profile_with_ai,
        )
        for sub_dir in ["pages", os.path.join("assets", "css"), os.path.join("assets", "js"), os.path.join("assets", "images"), ".vscode"]:
            os.makedirs(os.path.join(folder_path, sub_dir), exist_ok=True)
        web_profile = analyze_website_topic(task, os.path.basename(folder_path))
        if web_profile.get("domain") == "general":
            def _ai_topic_pack(sys_p: str, usr_p: str) -> Optional[str]:
                return (
                    _try_ollama(sys_p, usr_p, timeout_sec=6.0)
                    or _try_env_api_providers(sys_p, usr_p, timeout_sec=6.0)
                    or _try_pollinations_ai(sys_p, usr_p, timeout_sec=6.0)
                )
            web_profile = enrich_profile_with_ai(task, web_profile, ai_json_fn=_ai_topic_pack)
        image_rel_paths, image_sources = collect_website_images(task, folder_path, profile=web_profile)

    # Step 4: Write code cleanly and reliably
    _notify_hud_processing(f"Writing {lang.upper() if lang != 'web' else 'HTML, CSS, Bootstrap & JS'} code...")
    use_external_web_agent = (os.environ.get("JARVIS_EXTERNAL_AGENT_WEB") or "false").strip().lower() in {"1", "true", "yes"}
    if lang == "web" and not use_external_web_agent:
        from head.web_builder import build_professional_website_files
        files_map = build_professional_website_files(
            task=task,
            folder_name=os.path.basename(folder_path),
            image_rel_paths=image_rel_paths,
            profile=web_profile,
        )
        provider = "professional_web_studio"
    else:
        agy_files = _try_antigravity_workspace_agent(
            folder_path=folder_path,
            task_instruction=task if lang == "web" else cmd_text,
            lang=lang,
            image_rel_paths=image_rel_paths,
            timeout_sec=90.0,
        )
        if agy_files:
            files_map, provider = agy_files, "antigravity"
        else:
            codex_files = _try_codex_workspace_agent(
                folder_path=folder_path,
                task_instruction=task if lang == "web" else cmd_text,
                lang=lang,
                image_rel_paths=image_rel_paths,
                timeout_sec=45.0,
            )
            if codex_files:
                files_map, provider = codex_files, "codex_cli"
            else:
                files_map, provider = generate_code_dynamically(
                    task,
                    lang,
                    cmd_text,
                    folder_name=os.path.basename(folder_path),
                    image_rel_paths=image_rel_paths,
                    web_profile=web_profile,
                )

    if lang == "web" and web_profile:
        from head.web_builder import record_last_project
        support_files = build_vscode_support_files(
            brand=web_profile["brand"],
            folder_name=os.path.basename(folder_path),
            image_rel_paths=image_rel_paths,
            image_sources=image_sources,
            profile=web_profile,
        )
        for k, v in support_files.items():
            files_map.setdefault(k, v)
        record_last_project(folder_path)

    created_paths: List[str] = []

    # Step 5: Write all generated code files inside the new project folder (never leave empty/partial files)
    for filename, content in files_map.items():
        safe_path = _resolve_safe_path(folder_path, filename)
        if not safe_path:
            continue
        os.makedirs(os.path.dirname(safe_path), exist_ok=True)
        with open(safe_path, "w", encoding="utf-8") as f:
            f.write(content)
        created_paths.append(safe_path)

    # Step 5.5: Verify syntax of generated Python / JSON files (self-heal if needed)
    _verify_and_heal_project_files(folder_path, created_paths, lang, task)

    # Step 6: Open key source code files inside that VS Code window (keep image binaries in folder explorer)
    editor_open_paths = [
        p for p in created_paths
        if not p.lower().endswith((".json", ".jpg", ".jpeg", ".png", ".webp", ".svg"))
    ][:6] or created_paths[:4]
    if open_vscode and editor_open_paths:
        if vscode_opened:
            time.sleep(0.5)
            _launch_vscode(["--reuse-window"] + editor_open_paths)
        else:
            vscode_opened = _launch_vscode(["--new-window", folder_path] + editor_open_paths)

    lang_display = "HTML, CSS, and JavaScript" if lang == "web" else lang.upper() if lang in ["cpp", "c"] else lang.title()
    if lang == "web":
        code_names = [k for k in files_map.keys() if not k.startswith(".vscode/")]
        file_names_str = ", ".join(code_names)
        img_count = len(image_rel_paths)
        summary = (
            f"Successfully made the website in folder {os.path.basename(folder_path)} with {img_count} images and complete HTML, CSS, Bootstrap, and JavaScript code. "
            f"Please see the result in VS Code ({file_names_str}). Can I change anything?"
        )
    else:
        file_names_str = ", ".join(files_map.keys())
        summary = (
            f"I have created the folder {os.path.basename(folder_path)}, "
            f"{'opened it in VS Code, ' if vscode_opened else ''}"
            f"and written the {lang_display} code in {file_names_str}."
        )

    return {
        "status": "ok",
        "folder_path": folder_path,
        "language": lang,
        "provider": provider,
        "files": created_paths,
        "vscode_opened": vscode_opened,
        "summary": summary,
    }


def handle_coding_command(cmd_text: str, user_lang: str = "en") -> bool:
    """
    Entry point for main.py processor: detects coding/folder commands,
    creates folder + opens VS Code immediately, generates code, speaks result, and updates HUD.
    """
    if not is_coding_command(cmd_text):
        return False

    from head.TexttoSpeech import speak
    from head.language_manager import translate_response

    _notify_hud_processing("Processing your project request...")
    result = create_project_and_open_vscode(cmd_text, open_vscode=True)
    summary = result.get("summary", "Successfully made the website. Please see the result. Can I change anything?")

    try:
        from GUI.bridge import bridge
        bridge.set_jarvis_speech(f"{summary}\nPath: {result['folder_path']}", is_speaking=True)
    except Exception:
        pass

    try:
        speak(translate_response(summary, user_lang), lang=user_lang)
    except Exception:
        pass

    print(f"[CodeGenerator] Project created ({result['provider']}) at: {result['folder_path']} | Files: {result['files']}")
    return True
