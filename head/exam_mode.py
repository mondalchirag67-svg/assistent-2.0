

import ctypes
import html
import math
import os
import queue
import re
import sys
import threading
import time
import urllib.parse
from typing import Dict, List, Optional, Tuple

import requests
from PIL import Image, ImageEnhance, ImageGrab

# Try importing sympy for advanced math solving
try:
    import sympy
    HAS_SYMPY = True
except ImportError:
    HAS_SYMPY = False

# Try importing winocr for Windows Native OCR
try:
    import winocr
    HAS_WINOCR = True
except ImportError:
    HAS_WINOCR = False

# Try importing mss as backup capture
try:
    import mss
    HAS_MSS = True
except ImportError:
    HAS_MSS = False

from head.TexttoSpeech import speak
from GUI.GUIanimation import hide_gui


# Enable Windows DPI awareness for crisp, full-resolution screen grabs
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


# =========================================================================
# 1. SCREEN CAPTURE & OCR ENGINE
# =========================================================================

def capture_win32_gdi() -> Optional[Image.Image]:
    """
    Direct Windows Win32 GDI desktop capture via ctypes.
    Operates without external dependencies.
    """
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32

        w = user32.GetSystemMetrics(0)
        h = user32.GetSystemMetrics(1)
        if w <= 0 or h <= 0:
            return None

        hdesktop = user32.GetDesktopWindow()
        hdc = user32.GetDC(hdesktop)
        if not hdc:
            hdc = user32.GetDC(0)
        if not hdc:
            return None

        memdc = gdi32.CreateCompatibleDC(hdc)
        hbmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
        old_bmp = gdi32.SelectObject(memdc, hbmp)

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ('biSize', wintypes.DWORD),
                ('biWidth', wintypes.LONG),
                ('biHeight', wintypes.LONG),
                ('biPlanes', wintypes.WORD),
                ('biBitCount', wintypes.WORD),
                ('biCompression', wintypes.DWORD),
                ('biSizeImage', wintypes.DWORD),
                ('biXPelsPerMeter', wintypes.LONG),
                ('biYPelsPerMeter', wintypes.LONG),
                ('biClrUsed', wintypes.DWORD),
                ('biClrImportant', wintypes.DWORD)
            ]

        bmi = BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.biWidth = w
        bmi.biHeight = -h  # top-down DIB
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0

        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.BitBlt(memdc, 0, 0, w, h, hdc, 0, 0, 0x00CC0020)
        gdi32.GetDIBits(memdc, hbmp, 0, h, buf, ctypes.byref(bmi), 0)

        # Cleanup Win32 GDI objects
        gdi32.SelectObject(memdc, old_bmp)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(memdc)
        user32.ReleaseDC(hdesktop, hdc)

        img = Image.frombuffer('RGBA', (w, h), buf, 'raw', 'BGRA', 0, 1).convert('RGB')
        return img
    except Exception as e:
        print(f"[ExamMode] Win32 GDI capture notice: {e}")
        return None


def capture_powershell() -> Optional[Image.Image]:
    """
    Fallback screen capture using PowerShell .NET Graphics.CopyFromScreen.
    """
    temp_path = os.path.join(os.path.dirname(__file__), "_screen_cap_ps.png")
    try:
        ps_code = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap($b.Width, $b.Height)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
$bmp.Save('{temp_path.replace(chr(92), "/")}')
$g.Dispose()
$bmp.Dispose()
"""
        import subprocess
        res = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_code], capture_output=True, timeout=8)
        if os.path.exists(temp_path) and os.path.getsize(temp_path) > 1000:
            img = Image.open(temp_path).copy()
            return img
    except Exception as e:
        print(f"[ExamMode] PowerShell capture notice: {e}")
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
    return None


def capture_screen() -> Optional[Image.Image]:
    """
    Captures the primary monitor or full desktop.
    Falls back gracefully across multiple screen capture mechanisms:
    1. PIL ImageGrab (all screens)
    2. PIL ImageGrab (primary screen)
    3. pyautogui screenshot
    4. mss screen grab
    5. Direct Win32 GDI via ctypes
    6. PowerShell .NET Graphics.CopyFromScreen
    """
    # Method 1: PIL ImageGrab (All screens)
    try:
        img = ImageGrab.grab(all_screens=True)
        if img:
            return img
    except Exception as e:
        print(f"[ExamMode] ImageGrab (all_screens) notice: {e}")

    # Method 2: PIL ImageGrab (Standard primary screen)
    try:
        img = ImageGrab.grab()
        if img:
            return img
    except Exception as e:
        print(f"[ExamMode] ImageGrab notice: {e}")

    # Method 3: pyautogui screenshot
    try:
        import pyautogui
        img = pyautogui.screenshot()
        if img:
            return img
    except Exception as e:
        print(f"[ExamMode] pyautogui notice: {e}")

    # Method 4: mss
    if HAS_MSS:
        try:
            with mss.MSS() as sct:
                monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
                sct_img = sct.grab(monitor)
                return Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
        except Exception as e:
            print(f"[ExamMode] mss notice: {e}")

    # Method 5: Direct Win32 GDI via ctypes
    gdi_img = capture_win32_gdi()
    if gdi_img:
        return gdi_img

    # Method 6: PowerShell .NET Graphics.CopyFromScreen
    ps_img = capture_powershell()
    if ps_img:
        return ps_img

    return None


def run_powershell_ocr(image_path: str) -> str:
    """
    Fallback OCR using the Windows Native WinRT OCR PowerShell script.
    """
    try:
        ps_script = os.path.join(os.path.dirname(__file__), "ocr_helper.ps1")
        if not os.path.exists(ps_script):
            return ""
        import subprocess
        cmd = [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", ps_script, image_path
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return res.stdout.strip()
    except Exception as e:
        print(f"[ExamMode] PowerShell OCR notice: {e}")
        return ""


def extract_text_and_boxes(img: Image.Image) -> Tuple[str, List[Dict]]:
    """
    Extracts text AND per-line bounding boxes from a PIL Image using Windows Native OCR (winocr).
    Returns (full_text, lines_with_boxes) where each box is
    {'text': str, 'x': int, 'y': int, 'w': int, 'h': int}.
    """
    if img is None:
        return "", []

    try:
        enhancer = ImageEnhance.Contrast(img)
        enhanced_img = enhancer.enhance(1.4)
    except Exception:
        enhanced_img = img

    ocr_lines: List[Dict] = []

    if HAS_WINOCR:
        try:
            result = winocr.recognize_pil_sync(enhanced_img, lang="en")
            if isinstance(result, dict):
                raw_lines = result.get("lines") or []
                text_parts = []
                for line_obj in raw_lines:
                    ltxt = (line_obj.get("text") or "").strip()
                    if not ltxt:
                        continue
                    text_parts.append(ltxt)
                    words = line_obj.get("words") or []
                    xs, ys, x2s, y2s = [], [], [], []
                    for w_obj in words:
                        br = w_obj.get("bounding_rect") or {}
                        wx = float(br.get("x", 0))
                        wy = float(br.get("y", 0))
                        ww = float(br.get("width", 0))
                        wh = float(br.get("height", 0))
                        if ww > 0 and wh > 0:
                            xs.append(wx)
                            ys.append(wy)
                            x2s.append(wx + ww)
                            y2s.append(wy + wh)
                    if xs:
                        ocr_lines.append({
                            "text": ltxt,
                            "x": int(min(xs)),
                            "y": int(min(ys)),
                            "w": int(max(x2s) - min(xs)),
                            "h": int(max(y2s) - min(ys)),
                        })
                full_txt = "\n".join(text_parts).strip()
                if full_txt:
                    return full_txt, ocr_lines
                if result.get("text"):
                    return str(result["text"]).strip(), ocr_lines
        except Exception as e:
            print(f"[ExamMode] winocr notice: {e}")

    # Fallback OCR: PowerShell WinRT OCR (text only)
    temp_path = os.path.join(os.path.dirname(__file__), f"_exam_capture_{threading.get_ident()}.png")
    try:
        enhanced_img.save(temp_path)
        text = run_powershell_ocr(temp_path)
        if os.path.exists(temp_path):
            os.remove(temp_path)
        return text, ocr_lines
    except Exception as e:
        print(f"[ExamMode] Temp file OCR notice: {e}")
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
        return "", ocr_lines


def extract_text_from_image(img: Image.Image) -> str:
    """
    Extracts text from a PIL Image using Windows Native OCR (winocr) or PowerShell fallback.
    Preserves line structure so MCQ options are cleanly separated.
    """
    text, _ = extract_text_and_boxes(img)
    return text


def find_option_bbox(
    ocr_lines: List[Dict],
    option_key: str,
    option_text: str,
    img_size: Optional[Tuple[int, int]] = None,
    screen_size: Optional[Tuple[int, int]] = None,
) -> Optional[Tuple[int, int, int, int]]:
    """
    Locates the on-screen bounding box (x, y, w, h) of the winning MCQ option
    by matching option_key (e.g. 'B') and/or option_text against OCR line boxes.
    """
    if not ocr_lines or (not option_key and not option_text):
        return None

    key = (option_key or "").strip().upper()
    opt_clean = re.sub(r"^\[?[A-D1-4]\]?\s*", "", (option_text or "").strip(), flags=re.IGNORECASE)
    opt_low = opt_clean.lower()
    opt_tokens = [t for t in re.findall(r"[a-z0-9]+", opt_low) if len(t) >= 2]

    key_num_map = {"A": "1", "B": "2", "C": "3", "D": "4"}
    num_key = key_num_map.get(key, "")

    best_line = None
    best_score = 0.0

    for line in ocr_lines:
        ltxt = (line.get("text") or "").strip()
        llow = ltxt.lower()
        score = 0.0

        # Check option prefix match like "B)", "(B)", "B.", "2)"
        if key:
            prefix_pats = [
                rf"^\s*[\(\[]?{re.escape(key)}[\)\]\.\:]\s*",
            ]
            if num_key:
                prefix_pats.append(rf"^\s*[\(\[]?{re.escape(num_key)}[\)\]\.\:]\s*")
            if any(re.match(p, ltxt, re.IGNORECASE) for p in prefix_pats):
                score += 6.0

        # Exact or substring match with option text
        if opt_low and len(opt_low) >= 2:
            if opt_low in llow:
                score += 10.0
            elif opt_tokens:
                hits = sum(1 for t in opt_tokens if t in llow)
                if hits > 0:
                    score += 6.0 * (hits / len(opt_tokens))

        if score > best_score:
            best_score = score
            best_line = line

    if best_line is None or best_score < 4.5:
        return None

    x, y, w, h = best_line["x"], best_line["y"], best_line["w"], best_line["h"]
    if img_size and screen_size and img_size[0] > 0 and img_size[1] > 0:
        sx = screen_size[0] / float(img_size[0])
        sy = screen_size[1] / float(img_size[1])
        x = int(x * sx)
        y = int(y * sy)
        w = int(w * sx)
        h = int(h * sy)

    return (x, y, max(40, w), max(24, h))


# =========================================================================
# 2. QUESTION & MCQ PARSER
# =========================================================================

def clean_ocr_text(raw_text: str) -> str:
    """
    Cleans OCR output by removing desktop taskbar noise, URLs, or non-exam headers.
    """
    lines = raw_text.splitlines()
    cleaned_lines = []
    
    ignore_patterns = [
        r"^https?://",
        r"^\d{1,2}:\d{2}\s*(?:AM|PM)?$",
        r"^(?:battery|wi-fi|network|sound|volume|notifications|search Windows)",
        r"^type here to search",
        r"^\s*$",
    ]

    for line in lines:
        line_strip = line.strip()
        if not line_strip:
            continue
        skip = False
        for pat in ignore_patterns:
            if re.search(pat, line_strip, re.IGNORECASE):
                skip = True
                break
        if not skip:
            cleaned_lines.append(line_strip)

    return "\n".join(cleaned_lines)


def classify_question(prompt: str, options: Dict[str, str], is_math: bool) -> str:
    """
    Classifies question type:
    - 'MCQ': Multiple Choice Question (options A, B, C, D)
    - 'MATH': Mathematical or numerical calculation
    - 'DESCRIPTIVE': Long-answer / essay / detailed explanation
    - 'SAQ': Short Answer Question (definitions, single-word/fact, fill-in-the-blank)
    """
    if len(options) >= 2:
        return "MCQ"
    if is_math:
        return "MATH"

    prompt_lower = prompt.lower().strip()
    descriptive_patterns = [
        r"^(?:explain|describe|discuss|elaborate|clarify|write a short note|write a note|compare and contrast|what are the differences|give reasons? for)\b",
        r"\b(?:in detail|with diagrams?|step by step explanation|advantages and disadvantages)\b"
    ]
    if any(re.search(pat, prompt_lower) for pat in descriptive_patterns) or len(prompt.split()) > 25:
        return "DESCRIPTIVE"

    return "SAQ"


def parse_question_data(raw_text: str) -> Dict:
    """
    Parses cleaned OCR text into question components:
    - prompt (the question itself)
    - options (dict of {'A': '...', 'B': '...', etc.} if MCQ)
    - question_type ('MCQ', 'SAQ', 'MATH', 'DESCRIPTIVE')
    - is_mcq (True/False)
    - is_math (True/False)
    """
    text = clean_ocr_text(raw_text)
    if not text:
        return {
            "prompt": "",
            "options": {},
            "question_type": "UNKNOWN",
            "is_mcq": False,
            "is_math": False,
            "raw": ""
        }

    # Detect option patterns:
    # A) ... / (A) ... / A. ... / [A] ...
    # Also 1) ... / (1) ... / 1. ...
    lines = text.splitlines()
    options: Dict[str, str] = {}
    question_lines: List[str] = []
    prompt = ""
    
    option_regex = re.compile(
        r"^\s*(?:[\(\[]?([A-Da-d]|[1-4])[\)\]\.\:]|\b([A-Da-d])\s*[\.\:\-\)])\s*(.+)$"
    )

    in_options = False
    current_key = None

    for line in lines:
        m = option_regex.match(line)
        if m:
            in_options = True
            key = (m.group(1) or m.group(2)).upper()
            # Normalize 1->A, 2->B, 3->C, 4->D
            if key == "1": key = "A"
            elif key == "2": key = "B"
            elif key == "3": key = "C"
            elif key == "4": key = "D"

            content = m.group(3).strip()
            options[key] = content
            current_key = key
        elif in_options and current_key and not line.startswith("Question") and not line.startswith("Q."):
            # Continuation of previous option
            options[current_key] += " " + line.strip()
        else:
            if not in_options:
                question_lines.append(line.strip())

    if len(options) < 2:
        # Check for inline options e.g. "What is X? A) Berlin B) Madrid C) Paris D) Rome" or "(1) ... (2) ..."
        inline_regex = re.compile(
            r"(?:^|\s+)(?:[\(\[]?([A-Da-d]|[1-4])[\)\]\.\:]|\b([A-Da-d])\s*[\.\:\-\)])\s*(.+?)(?=(?:\s+[\(\[]?[A-Da-d1-4][\)\]\.\:]|\s+[A-Da-d]\s*[\.\:\-\)])|$)",
            re.IGNORECASE | re.DOTALL
        )
        matches = list(inline_regex.finditer(text))
        if len(matches) >= 2:
            first_pos = matches[0].start()
            prompt = text[:first_pos].strip()
            options = {}
            for m in matches:
                key = (m.group(1) or m.group(2)).upper()
                if key == "1": key = "A"
                elif key == "2": key = "B"
                elif key == "3": key = "C"
                elif key == "4": key = "D"
                val = m.group(3).strip()
                if val:
                    options[key] = val

    if not prompt:
        prompt = " ".join(question_lines).strip()
    
    # Strip leading question indicators e.g. "Question 1:", "Q1.", "1."
    prompt = re.sub(r"^(?:Question|Q\.?)\s*\d+[\.\:\-]?\s*", "", prompt, flags=re.IGNORECASE)
    prompt = re.sub(r"^\d+[\.\:\)]\s*", "", prompt).strip()

    # Detect if math
    math_indicators = ["+", "-", "*", "/", "=", "^", "√", "sqrt", "solve", "evaluate", "value of", "calculate", "find x", "%"]
    is_math = any(ind in prompt.lower() for ind in math_indicators) and bool(re.search(r"\d+", prompt))

    q_type = classify_question(prompt, options, is_math)

    return {
        "prompt": prompt or text[:120],
        "options": options,
        "question_type": q_type,
        "is_mcq": q_type == "MCQ",
        "is_math": q_type == "MATH",
        "raw": text
    }




def solve_math(prompt: str) -> Optional[Tuple[str, str]]:
    """
    Attempts to solve mathematical questions (arithmetic, equations, expressions)
    using sympy and Python math.
    Returns (answer_str, explanation_str) or None.
    """
    clean = prompt.lower()
    clean = re.sub(
        r"^(?:evaluate|solve\s+(?:for\s+[a-z]\s*[:]?|the\s+equation\s*[:]?|equation\s*[:]?)|find\s+(?:the\s+value\s+of\s+[a-z]|value\s+of\s+[a-z]|[a-z])\s*[:]?|calculate|what\s+is|find\s+the\s+value\s+of|compute)\s*",
        "", clean
    ).strip()
    clean = clean.replace("?", "").strip()

    # Percentage e.g. "20% of 150"
    pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", clean)
    if pct_match:
        p_val = float(pct_match.group(1))
        tot = float(pct_match.group(2))
        res = (p_val / 100.0) * tot
        if res == int(res):
            formatted = str(int(res))
        else:
            formatted = f"{res:g}"
        return formatted, f"{p_val}% of {tot} = {formatted}"

    # Replace unicode math symbols
    clean = clean.replace("×", "*").replace("÷", "/").replace("√", "sqrt").replace("^", "**")
    clean = clean.replace("plus", "+").replace("minus", "-").replace("times", "*").replace("divided by", "/")

    # Equation solving e.g. "3*x + 9 = 24" or "2x + 5 = 15"
    if "=" in clean and HAS_SYMPY:
        try:
            parts = clean.split("=")
            if len(parts) == 2:
                lhs_str = parts[0].strip()
                rhs_str = parts[1].strip()
                # Strip any leftover prefix on lhs (e.g. "solve ", "if ", "for x:")
                lhs_str = re.sub(
                    r"^(?:solve|find(?:\s+the\s+value\s+of)?|calculate|evaluate|what\s+is)\s+",
                    "",
                    lhs_str,
                    flags=re.IGNORECASE,
                )
                lhs_str = re.sub(r"^.*?(?:for\s+[a-zA-Z]\s*[:]?|if\s+|equation\s*[:]?)\s*", "", lhs_str)
                # Insert multiplication between numbers and variables: 2x -> 2*x
                lhs_str = re.sub(r"(\d)\s*([a-zA-Z\(])", r"\1*\2", lhs_str)
                rhs_str = re.sub(r"(\d)\s*([a-zA-Z\(])", r"\1*\2", rhs_str)
                
                # Find variable symbol
                var_match = re.search(r"[a-zA-Z]", lhs_str + rhs_str)
                var_name = var_match.group(0) if var_match else "x"
                var_sym = sympy.Symbol(var_name)

                eq = sympy.Eq(sympy.sympify(lhs_str), sympy.sympify(rhs_str))
                solutions = sympy.solve(eq, var_sym)
                if solutions:
                    sol_val = solutions[0]
                    return str(sol_val), f"Solved equation: {var_name} = {sol_val}"
        except Exception:
            pass

    # Expression evaluation e.g. "25 * 4 + 100 / 5"
    # Safe regex extract of mathematical characters
    expr_match = re.search(r"[\d\.\s\+\-\*\/\(\)\^\%]+", clean)
    if expr_match:
        expr = expr_match.group(0).strip()
        # Handle percentage e.g. "20% of 150"
        pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", clean)
        if pct_match:
            p_val = float(pct_match.group(1))
            tot = float(pct_match.group(2))
            res = (p_val / 100.0) * tot
            formatted = f"{res:g}"
            return formatted, f"{p_val}% of {tot} = {formatted}"

        if HAS_SYMPY:
            try:
                sym_expr = sympy.sympify(expr)
                val = sym_expr.evalf()
                # If integer float e.g. 120.0000000 -> 120
                if val == int(val):
                    val_str = str(int(val))
                else:
                    val_str = f"{float(val):.4g}"
                return val_str, f"Evaluated expression: {expr} = {val_str}"
            except Exception:
                pass

        # Python math eval fallback
        try:
            # Safe evaluation restricting builtins
            allowed_chars = set("0123456789+-*/(). ")
            if all(c in allowed_chars for c in expr):
                result = eval(expr, {"__builtins__": None}, {})
                if isinstance(result, (int, float)):
                    if result == int(result):
                        res_str = str(int(result))
                    else:
                        res_str = f"{float(result):.4g}"
                    return res_str, f"Calculation result: {expr} = {res_str}"
        except Exception:
            pass

    return None


def fetch_silent_knowledge(query: str) -> str:
    """
    Fetches reference knowledge via silent HTTP requests (NO browser tabs opened).
    Queries Wikipedia API and DuckDuckGo Instant Answer API.
    """
    snippets: List[str] = []
    headers = {"User-Agent": "JarvisExamAssistant/2.0 (Mozilla/5.0; Windows NT 10.0; Win64; x64)"}

    # 1. Wikipedia Search API
    try:
        clean_q = re.sub(r"^(?:which of the following|what is|who is|where is|which|who was)\s+", "", query, flags=re.IGNORECASE).strip()
        s_url = "https://en.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "list": "search",
            "srsearch": clean_q or query,
            "format": "json"
        }
        res = requests.get(s_url, params=params, headers=headers, timeout=3.5).json()
        search_items = res.get("query", {}).get("search", [])
        
        for item in search_items[:3]:
            raw_snip = item.get("snippet", "")
            clean_snip = html.unescape(re.sub(r"<[^<]+?>", "", raw_snip)).strip()
            if clean_snip:
                snippets.append(clean_snip)

        # Also get summary of the top page
        if search_items:
            top_title = search_items[0].get("title", "")
            sum_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(top_title)}"
            sum_res = requests.get(sum_url, headers=headers, timeout=3.0)
            if sum_res.status_code == 200:
                extract = sum_res.json().get("extract", "")
                if extract:
                    snippets.append(extract)
    except Exception as e:
        print(f"[ExamMode] Wiki search notice: {e}")

    # 2. DuckDuckGo Instant Answer API
    try:
        ddg_url = f"https://api.duckduckgo.com/?q={urllib.parse.quote(query)}&format=json&no_html=1&skip_disambig=1"
        ddg_res = requests.get(ddg_url, headers=headers, timeout=3.0).json()
        abstract = ddg_res.get("AbstractText") or ddg_res.get("Abstract")
        if abstract:
            snippets.append(abstract)
        answer = ddg_res.get("Answer")
        if answer:
            snippets.append(answer)
    except Exception as e:
        print(f"[ExamMode] DDG search notice: {e}")

    return " ".join(snippets)


def score_mcq_options(options: Dict[str, str], knowledge_text: str, question: str) -> Tuple[str, str, float]:
    """
    Ranks multiple choice options against retrieved knowledge.
    Returns (winning_key, winning_text, confidence_score).
    """
    scores: Dict[str, float] = {}
    knowledge_lower = knowledge_text.lower()
    
    # Check if question is negative e.g. "Which of the following is NOT..."
    is_negation = bool(re.search(r"\b(not|except|false|incorrect|never|least)\b", question.lower()))

    def norm_math(s: str) -> str:
        s = s.lower().replace("**", "^").replace("*", "").replace("−", "-")
        return re.sub(r"[\s\(\)]+", "", s)

    k_norm = norm_math(knowledge_lower)
    rhs_norm = norm_math(knowledge_lower.split("=")[-1]) if "=" in knowledge_lower else ""

    clean_q = re.sub(
        r"^(?:which\s+of\s+the\s+following\s+is\s+(?:not\s+)?|what\s+is\s+(?:not\s+)?|which\s+(?:data\s+structure\s+)?(?:follows\s+|uses\s+|is\s+)?(?:not\s+)?)\s*(?:an?|the)?\s*",
        "", question, flags=re.IGNORECASE
    )
    clean_q = clean_q.replace("?", "").strip()
    q_words = [
        w.lower() for w in re.findall(r"\b[a-zA-Z0-9]{3,}\b", clean_q)
        if w.lower() not in {"which", "following", "not", "what", "true", "false", "except", "data", "structure", "follows", "type", "used"}
    ]
    sentences = re.split(r"(?<=[.!?])\s+", knowledge_text)

    for key, opt_text in options.items():
        opt_clean = opt_text.lower().strip()
        opt_norm = norm_math(opt_clean)
        score = 0.0

        # Exact equation right-hand-side match (e.g. d/dx(x^2) = 2x)
        if rhs_norm and opt_norm == rhs_norm:
            score += 50.0
        elif len(opt_clean) <= 2:
            # Short tokens (like 'x', '2', 'C') require word boundaries to avoid false positives
            if re.search(r"\b" + re.escape(opt_clean) + r"\b", knowledge_lower):
                score += 15.0
            elif opt_norm and opt_norm in k_norm:
                score += 12.0
        else:
            # Exact substring match
            if opt_clean and opt_clean in knowledge_lower:
                score += 15.0 + min(5.0, len(opt_clean) * 0.3)
            elif opt_norm and opt_norm in k_norm:
                score += 12.0 + min(5.0, len(opt_norm) * 0.3)

        # Word overlap
        opt_words = [w for w in re.findall(r"\b[a-zA-Z0-9]{3,}\b", opt_clean)]
        if opt_words:
            matched_words = [w for w in opt_words if w in knowledge_lower]
            score += (len(matched_words) / len(opt_words)) * 6.0

        # Sentence co-occurrence & Proximity boost with question keywords
        for s in sentences:
            s_low = s.lower()
            opt_pattern = r"\b" + re.escape(opt_clean) + r"(?:s|es)?\b"
            has_opt = bool(re.search(opt_pattern, s_low)) if len(opt_clean) > 2 else (opt_clean in s_low)
            if has_opt:
                matching_qw = [qw for qw in q_words if qw in s_low]
                if matching_qw:
                    # Weight by how many distinct question keywords appear in the same sentence as this option
                    score += 10.0 * len(matching_qw)
                    for qw in matching_qw:
                        prox1 = r"\b" + re.escape(qw) + r"\b(?:\W+\w+){0,6}\W+" + opt_pattern
                        prox2 = opt_pattern + r"(?:\W+\w+){0,6}\W+\b" + re.escape(qw) + r"\b"
                        if re.search(prox1, s_low) or re.search(prox2, s_low):
                            score += 8.0

        scores[key] = score

    if not scores:
        return ("A", options.get("A", ""), 0.5)

    # If initial text matching yielded no distinction across options (or all 0), try concept matching
    max_score = max(scores.values()) if scores else 0.0
    min_score = min(scores.values()) if scores else 0.0
    
    if (max_score == 0.0 or max_score == min_score or (is_negation and max_score <= 2.0)) and options:
        # Extract core subject/concept words from question e.g. 'operating system'
        clean_q = re.sub(
            r"^(?:which\s+of\s+the\s+following\s+is\s+(?:not\s+)?|what\s+is\s+(?:not\s+)?|which\s+(?:is\s+)?(?:not\s+)?)\s*(?:an?|the)?\s*",
            "", question, flags=re.IGNORECASE
        )
        clean_q = clean_q.replace("?", "").strip()
        concept_words = [
            w.lower() for w in re.findall(r"\b[a-zA-Z]{3,}\b", clean_q)
            if w.lower() not in {"which", "following", "not", "what", "true", "false", "except"}
        ]
        
        if concept_words:
            headers = {"User-Agent": "JarvisExamAssistant/2.0 (Mozilla/5.0)"}
            concept_scores: Dict[str, float] = {}
            for key, opt in options.items():
                c_score = 0.0
                try:
                    clean_opt = opt.strip()
                    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(clean_opt)}"
                    r = requests.get(url, headers=headers, timeout=2.5)
                    if r.status_code == 200:
                        extract = r.json().get("extract", "").lower()
                        matches = [w for w in concept_words if w in extract]
                        c_score = (len(matches) / max(1, len(concept_words))) * 10.0
                except Exception:
                    pass
                concept_scores[key] = c_score

            # If concept scores found meaningful differentiation
            c_max = max(concept_scores.values()) if concept_scores else 0.0
            c_min = min(concept_scores.values()) if concept_scores else 0.0
            if c_max != c_min:
                scores = concept_scores

    if is_negation:
        # In negative questions, the option LEAST mentioned is the correct one
        sorted_keys = sorted(scores.keys(), key=lambda k: scores[k])
    else:
        sorted_keys = sorted(scores.keys(), key=lambda k: scores[k], reverse=True)

    best_key = sorted_keys[0]
    best_score = scores[best_key]
    
    # Normalize confidence
    conf = min(0.95, max(0.40, best_score / 10.0))
    if is_negation:
        conf = 0.95
    return (best_key, options[best_key], conf)


def _solve_with_gemini_vision(screen_img: Optional[Image.Image], raw_ocr: str = "") -> Optional[Dict]:
    """
    Uses Gemini Vision to read the visible question & options directly from the screenshot
    and return structured JSON with the winning option_key / best_answer.
    """
    if screen_img is None:
        return None
    try:
        import json as _json
        from head.ai_engine import generate_gemini_vision

        vision_prompt = (
            "You are an expert exam question solver. Look at the main active question and options visible on this screen.\n"
            "Identify the question, whether it is MCQ, MATH, SAQ, or DESCRIPTIVE, and determine the exact correct answer.\n"
            "Return ONLY valid JSON (no markdown fences) with these exact keys:\n"
            '{"question": "...", "question_type": "MCQ"|"MATH"|"SAQ"|"DESCRIPTIVE", '
            '"option_key": "A"|"B"|"C"|"D"|"", "option_text": "...", '
            '"best_answer": "...", "explanation": "brief 1-sentence reason", "confidence": 0.95}\n'
            "Rules:\n"
            "- If it is an MCQ, option_key MUST be the single letter A, B, C, or D (map 1->A, 2->B, 3->C, 4->D if numbered), "
            "option_text MUST match the exact text of that winning option on screen, and best_answer MUST be '[X] <option_text>'.\n"
            "- If it is not an MCQ, set option_key to '' and best_answer to the concise correct answer.\n"
        )
        if raw_ocr:
            vision_prompt += f"\nOCR hint (may have minor formatting noise):\n{raw_ocr[:1400]}"

        raw_resp, status = generate_gemini_vision(
            vision_prompt,
            screen_img,
            max_tokens=512,
            temperature=0.1,
            timeout_sec=10.0,
        )
        if status != 200 or not raw_resp:
            return None

        cleaned = raw_resp.strip()
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
        m = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not m:
            return None
        parsed = _json.loads(m.group(0))
        q_txt = str(parsed.get("question") or "").strip()
        opt_key = str(parsed.get("option_key") or "").strip().upper()
        opt_txt = str(parsed.get("option_text") or "").strip()
        best_ans = str(parsed.get("best_answer") or "").strip()
        q_type = str(parsed.get("question_type") or ("MCQ" if opt_key else "SAQ")).strip().upper()
        if opt_key and opt_txt and not best_ans.startswith(f"[{opt_key}]"):
            best_ans = f"[{opt_key}] {opt_txt}"
        if not best_ans:
            return None
        return {
            "question": q_txt or "Screen Question",
            "best_answer": best_ans,
            "option_key": opt_key,
            "option_text": opt_txt,
            "question_type": q_type,
            "explanation": str(parsed.get("explanation") or "Analyzed directly from screen.").strip(),
            "confidence": float(parsed.get("confidence") or 0.93),
        }
    except Exception as e:
        print(f"[ExamMode] Gemini Vision solver notice: {e}")
        return None


def solve_question(q_data: Dict, screen_img: Optional[Image.Image] = None) -> Dict:
    """
    Unified question solver:
    - First analyzes question type: MCQ, SAQ, MATH, or DESCRIPTIVE
    - Analyzes math expressions & equations
    - Evaluates local RAG / Academic / Gemini Vision directly from screenshot
    - Solves factual/SAQ questions via silent background APIs
    Returns a dict with: question, best_answer, option_key, question_type, explanation, confidence.
    """
    prompt = q_data.get("prompt", "").strip()
    options = q_data.get("options", {})
    is_mcq = q_data.get("is_mcq", False)
    is_math = q_data.get("is_math", False)
    q_type = q_data.get("question_type", "MCQ" if is_mcq else "MATH" if is_math else "SAQ")

    if not prompt and not options:
        if screen_img is not None:
            vis_res = _solve_with_gemini_vision(screen_img, q_data.get("raw", ""))
            if vis_res:
                return vis_res
        return {
            "question": "No question detected on screen.",
            "best_answer": "Unable to read screen text clearly.",
            "option_key": "",
            "question_type": q_type,
            "explanation": "Please ensure the question is clearly visible on your screen and try again.",
            "confidence": 0.0
        }

    # 1. Try math evaluation
    if is_math:
        math_sol = solve_math(prompt)
        if math_sol:
            ans_val, expl = math_sol
            # If MCQ, match math value with options
            matched_key = ""
            if is_mcq:
                for k, v in options.items():
                    # Check if answer value appears in option text
                    if ans_val in v or re.search(r"\b" + re.escape(ans_val) + r"\b", v):
                        matched_key = k
                        break
            
            return {
                "question": prompt,
                "best_answer": f"[{matched_key}] {options[matched_key]}" if matched_key else ans_val,
                "option_key": matched_key,
                "question_type": "MCQ" if is_mcq else "MATH",
                "explanation": expl,
                "confidence": 0.95
            }

    # 1.2 Local-First Trained RAG Knowledge Base (qna_data.txt, academic_knowledge.json, custom notes)
    rag_context = ""
    try:
        from head.rag_engine import query_exam_rag
        rag_res = query_exam_rag(prompt, options=options if is_mcq else None)
        rag_context = str(rag_res.get("context") or "")
        rag_score = float(rag_res.get("score") or 0.0)
        rag_src = str(rag_res.get("source") or "local_rag")
        if rag_res.get("matched") and rag_score >= 0.56:
            if not is_mcq:
                return {
                    "question": prompt,
                    "best_answer": str(rag_res.get("answer") or ""),
                    "option_key": "",
                    "question_type": q_type,
                    "explanation": f"RAG Model ({rag_src}, conf={rag_score:.2f})",
                    "confidence": min(0.96, max(0.75, rag_score)),
                }
            elif options and (rag_res.get("answer") or rag_context):
                primary_ctx = str(rag_res.get("answer") or rag_context)
                best_k, best_text, conf = score_mcq_options(options, primary_ctx, prompt)
                if conf >= 0.60:
                    return {
                        "question": prompt,
                        "best_answer": f"[{best_k}] {best_text}",
                        "option_key": best_k,
                        "question_type": "MCQ",
                        "explanation": f"RAG Model ({rag_src}): {str(rag_res.get('answer') or '')[:130]}",
                        "confidence": max(conf, min(0.95, rag_score)),
                    }
    except Exception as e:
        print(f"[ExamMode] RAG solver notice: {e}")

    # 1.5 Try academic solver (Calculus, Discrete Math, Python, DSA, C, Java, OS, DBMS, Networks)
    try:
        from head.academic_solver import answer_academic_question
        acad_ans, acad_cat, acad_conf = answer_academic_question(prompt)
        if acad_ans and acad_conf >= 0.75:
            if not is_mcq:
                return {
                    "question": prompt,
                    "best_answer": acad_ans,
                    "option_key": "",
                    "question_type": "MATH" if acad_cat in ["Calculus", "Discrete Mathematics"] else "SAQ",
                    "explanation": f"Domain: {acad_cat}.",
                    "confidence": acad_conf
                }
            else:
                # If MCQ, evaluate options against the academic answer
                best_k, best_text, conf = score_mcq_options(options, acad_ans, prompt)
                return {
                    "question": prompt,
                    "best_answer": f"[{best_k}] {best_text}",
                    "option_key": best_k,
                    "question_type": "MCQ",
                    "explanation": f"[{acad_cat}] {acad_ans[:140]}",
                    "confidence": max(conf, acad_conf)
                }
    except Exception as e:
        print(f"[ExamMode] Academic solver notice: {e}")

    # 1.8 Gemini Vision direct screenshot solver (handles complex MCQs, diagrams, formatting)
    if screen_img is not None:
        vis_res = _solve_with_gemini_vision(screen_img, q_data.get("raw", ""))
        if vis_res:
            return vis_res

    # 2. Fetch reference knowledge via silent background HTTP (combined with any partial RAG context)
    web_knowledge = fetch_silent_knowledge(prompt)
    knowledge = f"{rag_context} {web_knowledge}".strip()

    # 3. If MCQ, score options
    if is_mcq and options:
        best_k, best_text, conf = score_mcq_options(options, knowledge, prompt)
        
        # Prepare concise explanation
        expl = ""
        if knowledge:
            # Pick the sentence containing the best option or keyword
            sentences = re.split(r"(?<=[.!?])\s+", knowledge)
            for s in sentences:
                if best_text.lower() in s.lower() or any(w in s.lower() for w in best_text.lower().split() if len(w) > 3):
                    expl = s.strip()
                    break
            if not expl and sentences:
                expl = sentences[0].strip()
        
        if not expl:
            expl = f"Option {best_k} is the highest-probability answer based on contextual analysis."

        return {
            "question": prompt,
            "best_answer": f"[{best_k}] {best_text}",
            "option_key": best_k,
            "question_type": "MCQ",
            "explanation": expl[:180],
            "confidence": conf
        }

    # 4. Factual / open-ended / SAQ / Descriptive question
    if knowledge:
        # First 1-2 sentences of knowledge
        sentences = re.split(r"(?<=[.!?])\s+", knowledge)
        best_ans = " ".join(sentences[:2]).strip()
        return {
            "question": prompt,
            "best_answer": best_ans,
            "option_key": "",
            "question_type": q_type,
            "explanation": "Direct factual extraction from reference knowledge base.",
            "confidence": 0.85
        }

    return {
        "question": prompt,
        "best_answer": "No conclusive answer found.",
        "option_key": "",
        "question_type": q_type,
        "explanation": "Could not locate matching knowledge for this query without opening a browser.",
        "confidence": 0.20
    }


# =========================================================================
# 4. MINIMALIST STEALTH FLOATING OVERLAY GUI
# =========================================================================

class StealthExamOverlay:
   
   

    def __init__(self, root=None):
        self.root = root
        self.window = None
        self.marker_window = None
        self.marker_canvas = None
        self.is_collapsed = False
        self.is_visible = False

        self._drag_start_x = 0
        self._drag_start_y = 0

        # Dedicated UI thread & queue
        self._cmd_queue: "queue.Queue" = queue.Queue()
        self._ui_thread: Optional[threading.Thread] = None
        self._ui_ready = threading.Event()
        self._ui_lock = threading.Lock()
        self._screen_size: Tuple[int, int] = (1920, 1080)

        # UI Widgets
        self.card_frame = None
        self.header_frame = None
        self.title_lbl = None
        self.type_badge = None
        self.question_lbl = None
        self.answer_card = None
        self.badge_lbl = None
        self.answer_lbl = None
        self.expl_lbl = None
        self._is_blinking = False
        self._marker_blinking = False

        # Last solved content
        self.current_data = {
            "question": "Press or say 'Inspect question' to scan",
            "best_answer": "Standing by...",
            "question_type": "READY",
            "explanation": "Ready to capture and solve screen questions silently.",
            "confidence": 0.0
        }

    def _ensure_ui_thread(self):
        """Starts the dedicated Tkinter daemon thread if not already running."""
        with self._ui_lock:
            if self._ui_thread is not None and self._ui_thread.is_alive():
                return
            self._ui_ready.clear()
            self._ui_thread = threading.Thread(
                target=self._run_tk_loop,
                daemon=True,
                name="ExamOverlayUIThread",
            )
            self._ui_thread.start()
        self._ui_ready.wait(timeout=3.0)

    def _run_tk_loop(self):
        """Dedicated Tkinter mainloop for non-blocking, focus-free HUD & option blinking."""
        import tkinter as tk

        tk_root = tk.Tk()
        tk_root.withdraw()
        try:
            self._screen_size = (tk_root.winfo_screenwidth(), tk_root.winfo_screenheight())
        except Exception:
            pass
        self.root = tk_root
        self._ui_ready.set()

        def _poll():
            try:
                while True:
                    action, payload = self._cmd_queue.get_nowait()
                    if action == "show":
                        self._do_show_on_ui()
                    elif action == "hide":
                        self._do_hide_on_ui()
                    elif action == "update":
                        self._do_update_on_ui(payload)
                    elif action == "blink_hud":
                        self._do_blink_hud_on_ui(payload)
                    elif action == "blink_option":
                        bbox, label = payload
                        self._do_blink_option_on_ui(bbox, label)
                    elif action == "hide_marker":
                        self._do_hide_marker_on_ui()
            except queue.Empty:
                pass
            except Exception as e:
                print(f"[ExamOverlay] UI poll notice: {e}")
            try:
                tk_root.after(40, _poll)
            except Exception:
                pass

        tk_root.after(40, _poll)
        try:
            tk_root.mainloop()
        except Exception as e:
            print(f"[ExamOverlay] Tk mainloop notice: {e}")

    def get_screen_size(self) -> Tuple[int, int]:
        self._ensure_ui_thread()
        return self._screen_size

    def _apply_noactivate_style(self, win, click_through: bool = False):
        """Applies WS_EX_NOACTIVATE | WS_EX_TOPMOST (and optional WS_EX_TRANSPARENT) without stealing focus."""
        try:
            win.update_idletasks()
            user32 = ctypes.windll.user32
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TOPMOST = 0x00000008
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_LAYERED = 0x00080000
            WS_EX_TRANSPARENT = 0x00000020
            hwnd = user32.GetParent(win.winfo_id())
            if hwnd == 0:
                hwnd = win.winfo_id()
            old_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            new_style = old_style | WS_EX_NOACTIVATE | WS_EX_TOPMOST | WS_EX_TOOLWINDOW
            if click_through:
                new_style |= WS_EX_LAYERED | WS_EX_TRANSPARENT
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)

            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOACTIVATE = 0x0010
            HWND_TOPMOST = -1
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        except Exception as e:
            print(f"[ExamOverlay] Non-activate notice: {e}")

    def create_window(self):
        """Builds the Tkinter Toplevel overlay window."""
        import tkinter as tk

        if self.window is not None:
            try:
                self.window.deiconify()
                return
            except Exception:
                self.window = None

        # Create Toplevel from existing root, or new Tk if standalone
        if self.root is None:
            try:
                from GUI.GUIanimation import root_window
                if root_window is not None:
                    self.root = root_window
            except Exception:
                pass

        if self.root is not None:
            self.window = tk.Toplevel(self.root)
        else:
            self.window = tk.Tk()

        win = self.window
        win.title("JARVIS Exam HUD")
        win.overrideredirect(True)  # Borderless
        win.attributes("-topmost", True)  # Always on top

        # Set transparency (alpha 0.92 for sleek stealth look)
        try:
            win.attributes("-alpha", 0.92)
        except Exception:
            pass

        # Position at top-right corner
        screen_w = win.winfo_screenwidth()
        overlay_w = 360
        overlay_h = 220
        pos_x = max(20, screen_w - overlay_w - 30)
        pos_y = 35
        win.geometry(f"{overlay_w}x{overlay_h}+{pos_x}+{pos_y}")

        # Anti-proctoring Focus Protection: NEVER steal OS/browser focus from the exam!
        try:
            win.update_idletasks()
            user32 = ctypes.windll.user32
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TOPMOST = 0x00000008
            hwnd = user32.GetParent(win.winfo_id())
            if hwnd == 0:
                hwnd = win.winfo_id()
            old_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, old_style | WS_EX_NOACTIVATE | WS_EX_TOPMOST)

            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOACTIVATE = 0x0010
            HWND_TOPMOST = -1
            user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
        except Exception as e:
            print(f"[ExamOverlay] Non-activate notice: {e}")

        # Dark theme color palette
        bg_card = "#111827"        # Deep slate
        bg_header = "#1f2937"      # Slightly lighter slate
        accent_cyan = "#38bdf8"    # Cyan accent
        text_white = "#f8fafc"     # Crisp white
        text_dim = "#94a3b8"       # Muted gray
        accent_answer = "#4ade80"  # Vibrant emerald green

        win.configure(bg=bg_card)

        # Outer border frame
        self.border_frame = tk.Frame(win, bg="#334155", bd=1)
        self.border_frame.pack(fill="both", expand=True, padx=1, pady=1)

        self.card_frame = tk.Frame(self.border_frame, bg=bg_card)
        self.card_frame.pack(fill="both", expand=True)

        # --- Header Bar (Draggable) ---
        self.header_frame = tk.Frame(self.card_frame, bg=bg_header, height=28)
        self.header_frame.pack(fill="x", side="top")

        self.title_lbl = tk.Label(
            self.header_frame,
            text="● EXAM HUD",
            font=("Segoe UI", 9, "bold"),
            fg=accent_cyan,
            bg=bg_header
        )
        self.title_lbl.pack(side="left", padx=(8, 4), pady=4)

        self.type_badge = tk.Label(
            self.header_frame,
            text="[ READY ]",
            font=("Segoe UI", 8, "bold"),
            fg="#a3e635",
            bg=bg_header
        )
        self.type_badge.pack(side="left", padx=2, pady=4)

        # Control buttons in header: Read aloud, Collapse, Close
        btn_close = tk.Label(
            self.header_frame,
            text="✕",
            font=("Segoe UI", 9, "bold"),
            fg="#ef4444",
            bg=bg_header,
            cursor="hand2"
        )
        btn_close.pack(side="right", padx=6)
        btn_close.bind("<Button-1>", lambda e: self.hide())

        btn_collapse = tk.Label(
            self.header_frame,
            text="—",
            font=("Segoe UI", 9, "bold"),
            fg=text_dim,
            bg=bg_header,
            cursor="hand2"
        )
        btn_collapse.pack(side="right", padx=6)
        btn_collapse.bind("<Button-1>", lambda e: self.toggle_collapse())

        btn_speak = tk.Label(
            self.header_frame,
            text="🔊",
            font=("Segoe UI", 9),
            fg=accent_cyan,
            bg=bg_header,
            cursor="hand2"
        )
        btn_speak.pack(side="right", padx=6)
        btn_speak.bind("<Button-1>", lambda e: self.read_current_answer())

        # Enable dragging from header and body
        for widget in [self.header_frame, self.title_lbl, self.type_badge, self.card_frame]:
            widget.bind("<Button-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)

        # Double-click anywhere to collapse/expand
        self.header_frame.bind("<Double-Button-1>", lambda e: self.toggle_collapse())

        # --- Content Body ---
        self.body_frame = tk.Frame(self.card_frame, bg=bg_card, padx=10, pady=6)
        self.body_frame.pack(fill="both", expand=True)

        # Question snippet label
        self.question_lbl = tk.Label(
            self.body_frame,
            text="Standing by to scan questions...",
            font=("Segoe UI", 8),
            fg=text_dim,
            bg=bg_card,
            wraplength=335,
            justify="left",
            anchor="w"
        )
        self.question_lbl.pack(fill="x", pady=(2, 4))

        # Divider line
        div = tk.Frame(self.body_frame, bg="#1e293b", height=1)
        div.pack(fill="x", pady=2)

        # --- Answer Card (Supports dynamic blink animation) ---
        self.answer_card = tk.Frame(self.body_frame, bg="#1e293b", padx=6, pady=4)
        self.answer_card.pack(fill="x", pady=(3, 2))

        self.badge_lbl = tk.Label(
            self.answer_card,
            text="● STANDING BY",
            font=("Segoe UI", 7, "bold"),
            fg=text_dim,
            bg="#1e293b",
            anchor="w"
        )
        self.badge_lbl.pack(fill="x")

        self.answer_lbl = tk.Label(
            self.answer_card,
            text="🎯 Ready",
            font=("Segoe UI", 12, "bold"),
            fg=accent_answer,
            bg="#1e293b",
            wraplength=325,
            justify="left",
            anchor="w"
        )
        self.answer_lbl.pack(fill="x", pady=(2, 1))

        # Explanation / Rationale label
        self.expl_lbl = tk.Label(
            self.body_frame,
            text="",
            font=("Segoe UI", 8),
            fg="#cbd5e1",
            bg=bg_card,
            wraplength=335,
            justify="left",
            anchor="w"
        )
        self.expl_lbl.pack(fill="x", pady=(2, 2))

        self.is_visible = True
        self.update_content(self.current_data)

    def start_blink_animation(self, answer_text: str):
        """
        Blinks / pulses the correct MCQ answer visually on the HUD
        with 100% SILENCE (Zero speech).
        """
        self._ensure_ui_thread()
        self._cmd_queue.put(("blink_hud", answer_text))

    def _do_blink_hud_on_ui(self, answer_text: str):
        if self.window is None:
            return

        flash_palette = [
            ("#15803d", "#4ade80", "● BLINKING ANSWER (SILENT)"),
            ("#0369a1", "#38bdf8", "● BLINKING ANSWER (SILENT)"),
            ("#b45309", "#fde047", "● BLINKING ANSWER (SILENT)"),
            ("#15803d", "#4ade80", "● BLINKING ANSWER (SILENT)"),
            ("#0369a1", "#38bdf8", "● BLINKING ANSWER (SILENT)"),
            ("#15803d", "#4ade80", "● BLINKING ANSWER (SILENT)"),
        ]

        count = [0]
        self._is_blinking = True

        def _pulse():
            if not getattr(self, "_is_blinking", False) or self.window is None:
                return
            if count[0] < len(flash_palette):
                bg_col, fg_col, badge_text = flash_palette[count[0]]
                try:
                    self.answer_card.config(bg=bg_col)
                    self.answer_lbl.config(bg=bg_col, fg=fg_col)
                    self.badge_lbl.config(text=badge_text, fg=fg_col, bg=bg_col)
                except Exception:
                    pass
                count[0] += 1
                self.window.after(180, _pulse)
            else:
                try:
                    self.answer_card.config(bg="#064e3b")
                    self.answer_lbl.config(bg="#064e3b", fg="#4ade80")
                    self.badge_lbl.config(text="● MCQ ANSWER (SILENT)", fg="#4ade80", bg="#064e3b")
                except Exception:
                    pass
                self._is_blinking = False

        try:
            self.window.after(0, _pulse)
        except Exception:
            pass

    def blink_option_on_screen(self, bbox: Tuple[int, int, int, int], option_label: str = ""):
        """
        Blinks a click-through, non-activating highlight directly on the winning option
        at screen coordinates (x, y, w, h) without switching tabs or stealing focus.
        """
        self._ensure_ui_thread()
        self._cmd_queue.put(("blink_option", (bbox, option_label)))

    def _do_hide_marker_on_ui(self):
        self._marker_blinking = False
        if self.marker_window is not None:
            try:
                self.marker_window.withdraw()
            except Exception:
                pass

    def _do_blink_option_on_ui(self, bbox: Tuple[int, int, int, int], option_label: str = ""):
        import tkinter as tk

        x, y, w, h = bbox
        pad_x, pad_y = 10, 6
        mx = max(0, x - pad_x)
        my = max(0, y - pad_y)
        mw = max(60, w + pad_x * 2)
        mh = max(32, h + pad_y * 2)

        if self.marker_window is None:
            mwin = tk.Toplevel(self.root)
            mwin.overrideredirect(True)
            mwin.attributes("-topmost", True)
            try:
                mwin.attributes("-transparentcolor", "#010101")
            except Exception:
                pass
            mwin.configure(bg="#010101")
            canvas = tk.Canvas(mwin, bg="#010101", highlightthickness=0, bd=0)
            canvas.pack(fill="both", expand=True)
            self.marker_window = mwin
            self.marker_canvas = canvas
        else:
            mwin = self.marker_window
            canvas = self.marker_canvas

        mwin.geometry(f"{mw}x{mh}+{mx}+{my}")
        mwin.deiconify()
        self._apply_noactivate_style(mwin, click_through=True)

        self._marker_blinking = True
        colors = ["#22c55e", "#fde047", "#22c55e", "#38bdf8", "#22c55e", "#fde047", "#22c55e", "#010101", "#22c55e", "#010101", "#22c55e"]
        step = [0]

        def _draw_pulse():
            if not self._marker_blinking or self.marker_window is None:
                return
            try:
                canvas.delete("all")
                if step[0] < len(colors):
                    col = colors[step[0]]
                    if col != "#010101":
                        canvas.create_rectangle(2, 2, mw - 3, mh - 3, outline=col, width=3)
                        canvas.create_oval(5, max(4, mh // 2 - 4), 13, max(12, mh // 2 + 4), fill=col, outline="")
                    step[0] += 1
                    mwin.after(220, _draw_pulse)
                else:
                    # Keep a subtle steady green indicator for 3.5s, then fade out cleanly
                    canvas.create_rectangle(2, 2, mw - 3, mh - 3, outline="#22c55e", width=2)
                    self._marker_blinking = False
                    mwin.after(3500, self._do_hide_marker_on_ui)
            except Exception:
                self._marker_blinking = False

        mwin.after(0, _draw_pulse)

    def _start_drag(self, event):
        self._drag_start_x = event.x_root - self.window.winfo_x()
        self._drag_start_y = event.y_root - self.window.winfo_y()

    def _on_drag(self, event):
        x = event.x_root - self._drag_start_x
        y = event.y_root - self._drag_start_y
        self.window.geometry(f"+{x}+{y}")

    def toggle_collapse(self):
        """Toggles between expanded HUD card and a tiny discrete badge."""
        if self.window is None:
            return
        if not self.is_collapsed:
            self.body_frame.pack_forget()
            cur_x = self.window.winfo_x()
            cur_y = self.window.winfo_y()
            self.window.geometry(f"160x28+{cur_x}+{cur_y}")
            self.title_lbl.config(text="● JARVIS")
            self.is_collapsed = True
        else:
            cur_x = self.window.winfo_x()
            cur_y = self.window.winfo_y()
            self.window.geometry(f"360x210+{cur_x}+{cur_y}")
            self.body_frame.pack(fill="both", expand=True)
            self.title_lbl.config(text="● EXAM MODE ACTIVE")
            self.is_collapsed = False

    def update_content(self, data: Dict):
        """Updates text and formatting of the overlay with new solve data."""
        self.current_data = data
        self._ensure_ui_thread()
        self._cmd_queue.put(("update", data))

    def _do_update_on_ui(self, data: Dict):
        self.current_data = data
        if self.window is None:
            self.create_window()
        try:
            q_type = data.get("question_type", "MCQ" if data.get("option_key") else "SAQ")
            type_colors = {
                "MCQ": "#a3e635",       # Lime
                "MATH": "#38bdf8",      # Cyan
                "SAQ": "#fbbf24",       # Amber
                "DESCRIPTIVE": "#c084fc", # Purple
                "READY": "#94a3b8"
            }
            badge_col = type_colors.get(q_type, "#a3e635")
            self.type_badge.config(text=f"[ {q_type} ]", fg=badge_col)

            # Format question
            q_text = data.get("question", "").strip()
            if len(q_text) > 90:
                q_text = q_text[:87] + "..."
            self.question_lbl.config(text=f"Q: {q_text}" if q_text else "")

            # Format answer
            ans = data.get("best_answer", "").strip()
            if ans:
                self.answer_lbl.config(text=f"🎯 {ans}")
            else:
                self.answer_lbl.config(text="🎯 Computing...")

            # Format explanation
            expl = data.get("explanation", "").strip()
            if len(expl) > 130:
                expl = expl[:127] + "..."
            self.expl_lbl.config(text=expl)

            # Uncollapse if was collapsed so answer is instantly readable
            if self.is_collapsed:
                self.toggle_collapse()

            # If MCQ: trigger eye-catching blink effect with ZERO sound!
            if q_type == "MCQ" and ans and ans != "Standing by...":
                self._do_blink_hud_on_ui(ans)
            else:
                self._is_blinking = False
                self.answer_card.config(bg="#1e293b")
                self.answer_lbl.config(bg="#1e293b", fg="#4ade80")
                self.badge_lbl.config(text=f"● {q_type} ANSWER", fg="#38bdf8", bg="#1e293b")

            self.window.deiconify()
            self.is_visible = True
            self._apply_noactivate_style(self.window, click_through=False)
        except Exception as e:
            print(f"[ExamOverlay] UI update error: {e}")

    def show(self):
        """Displays the overlay window."""
        self._ensure_ui_thread()
        self._cmd_queue.put(("show", None))

    def _do_show_on_ui(self):
        if self.window is None:
            self.create_window()
        else:
            self.window.deiconify()
            self._apply_noactivate_style(self.window, click_through=False)
        self.is_visible = True

    def hide(self):
        """Hides the overlay window and any on-screen blink marker."""
        if self._ui_thread is None or not self._ui_thread.is_alive():
            return
        self._cmd_queue.put(("hide", None))

    def _do_hide_on_ui(self):
        self._do_hide_marker_on_ui()
        if self.window is not None:
            try:
                self.window.withdraw()
                self.is_visible = False
            except Exception:
                pass

    def read_current_answer(self):
        """Speaks the last computed answer aloud (strictly silenced for MCQs)."""
        q_type = self.current_data.get("question_type", "")
        # For MCQs: STRICT SILENCE! Re-blink the answer on HUD instead of speaking!
        if q_type == "MCQ":
            print("[ExamMode] Safety Mode: Speech suppressed for MCQ. Blinking answer on HUD.")
            ans = self.current_data.get("best_answer", "")
            self.start_blink_animation(ans)
            return

        ans = self.current_data.get("best_answer", "")
        if not ans or ans == "Standing by...":
            speak("I have not inspected any question yet.")
            return

        # Clean answer for speech
        speech_text = ans.replace("🎯", "").strip()
        opt_match = re.match(r"^\[([A-D])\]\s*(.*)$", speech_text)
        if opt_match:
            speech_text = f"Option {opt_match.group(1)}: {opt_match.group(2)}"

        speak(f"The answer is {speech_text}.")


# =========================================================================
# 5. EXAM MODE MANAGER (ORCHESTRATOR)
# =========================================================================

class ExamModeManager:
    """
    Singleton Manager for JARVIS Exam Mode:
    - Maintains activation state
    - Coordinates silent listening
    - Handles screen capture & question solving
    - Manages the floating stealth overlay
    """

    def __init__(self):
        self.is_active = False
        self.overlay: Optional[StealthExamOverlay] = None
        self.last_result: Dict = {}
        self._lock = threading.Lock()

    def initialize_overlay(self, root=None):
        """Initializes the stealth overlay attached to Tkinter root."""
        if root is None:
            try:
                from GUI.GUIanimation import root_window
                root = root_window
            except Exception:
                pass
        if self.overlay is None:
            self.overlay = StealthExamOverlay(root=root)
        elif self.overlay.root is None and root is not None:
            self.overlay.root = root

    def activate(self, silent: bool = False) -> str:
        """
        Activates Exam Mode without switching tabs:
        - Keeps interface hidden / untouched
        - Initializes stealth overlay UI thread
        - If silent=True (e.g. 'jarvis can seen my screen'), replies 'Yes boss.' without popping up HUD
        """
        with self._lock:
            self.is_active = True
            hide_gui()
            self.initialize_overlay()
            if self.overlay:
                self.overlay._ensure_ui_thread()
                if not silent:
                    self.overlay.show()

            if silent:
                msg = "Yes boss."
            else:
                msg = "Exam Mode activated. Interface hidden and standing by silently."
            speak(msg)
            return msg

    def deactivate(self) -> str:
        """
        Deactivates Exam Mode:
        - Closes overlay & blink markers
        - Restores normal JARVIS state
        """
        with self._lock:
            self.is_active = False
            if self.overlay:
                self.overlay.hide()
            msg = "Exam Mode deactivated."
            speak(msg)
            return msg

    def inspect_and_solve(self) -> Dict:
        """
        Performs the complete screen capture, OCR + bounding boxes, and question solving cycle
        without switching any browser tab:
        1. Captures active screen silently.
        2. Extracts OCR text & line bounding boxes.
        3. Parses question and options.
        4. Solves question (Math / Local RAG / Academic / Gemini Vision / Silent Web).
        5. Blinks ONLY the right option directly on screen (if bbox found), or blinks HUD silently.
        """
        print("[ExamMode] Capturing screen silently (no tab switch)...")
        self.initialize_overlay()

        # 1. Capture screen
        img = capture_screen()
        if img is None:
            res = {
                "question": "Screen capture failed",
                "best_answer": "Unable to grab desktop screen",
                "explanation": "Please ensure JARVIS has permission to capture screen.",
                "confidence": 0.0
            }
            if self.overlay:
                self.overlay.update_content(res)
            return res

        # 2. Extract OCR text + line bounding boxes
        raw_text, ocr_lines = extract_text_and_boxes(img)
        print(f"[ExamMode] OCR Extracted {len(raw_text)} characters ({len(ocr_lines)} boxed lines).")

        # 3. Parse question
        q_data = parse_question_data(raw_text)

        # 4. Solve question (including Gemini Vision directly on screenshot) without opening browser tabs
        solved = solve_question(q_data, screen_img=img)
        self.last_result = solved
        print(f"[ExamMode] Solved: {solved.get('best_answer')} (Conf: {solved.get('confidence')})")

        # 5. Locate winning option on screen and blink ONLY that option
        if self.overlay:
            q_type = solved.get("question_type", "")
            opt_key = solved.get("option_key", "")
            opt_text = solved.get("option_text") or q_data.get("options", {}).get(opt_key, "")
            bbox = None
            if (q_type == "MCQ" or opt_key) and ocr_lines:
                screen_sz = self.overlay.get_screen_size()
                bbox = find_option_bbox(ocr_lines, opt_key, opt_text, img_size=img.size, screen_size=screen_sz)
            solved["option_bbox"] = bbox

            if bbox is not None:
                # Blink directly over the right option on screen; keep big HUD hidden!
                self.overlay.hide()
                self.overlay.blink_option_on_screen(bbox, solved.get("best_answer", ""))
            else:
                # Fallback: blink answer silently on compact corner HUD
                self.overlay.update_content(solved)

        return solved

    def read_answer(self):
        """Reads the currently solved answer aloud (silenced for MCQs)."""
        q_type = self.last_result.get("question_type", "")
        # For MCQs: STRICT SILENCE! Re-blink the answer on HUD instead of speaking!
        if q_type == "MCQ":
            print("[ExamMode] Safety Mode: Speech suppressed for MCQ. Blinking answer on HUD.")
            if self.overlay:
                ans = self.last_result.get("best_answer", "")
                self.overlay.start_blink_animation(ans)
            return

        if self.overlay:
            self.overlay.read_current_answer()
        elif self.last_result:
            ans = self.last_result.get("best_answer", "")
            speak(f"The answer is {ans}.")
        else:
            speak("I have not inspected any question yet.")


# Global singleton instance
exam_manager = ExamModeManager()


# =========================================================================
# 6. VOICE COMMAND ROUTER
# =========================================================================

def handle_exam_mode_command(cmd: str) -> bool:
    """
    Direct voice command handler for Exam Mode.
    Returns True if the command was recognized and handled, False otherwise.
    """
    cmd_lower = cmd.lower().strip()

    # 1. Deactivation commands (checked first to prevent 'exam off' matching 'exam')
    deactivation_triggers = [
        "exam mode off", "deactivate exam mode", "stop exam mode",
        "turn off exam mode", "disable exam mode", "exit exam mode",
        "close exam mode", "exam off", "stop exam", "turn off exam",
        "exit exam", "close exam", "disable exam"
    ]
    if any(t in cmd_lower for t in deactivation_triggers) or cmd_lower in ["exam off", "stop exam", "exit exam", "close exam"]:
        exam_manager.deactivate()
        return True

    # 2. Activation commands
    activation_triggers = [
        "exam mode on", "activate exam mode", "start exam mode",
        "turn on exam mode", "enable exam mode", "enter exam mode",
        "switch to exam mode", "open exam mode", "exam mode",
        "start exam", "turn on exam", "online exam mode", "online exam",
        "exam on"
    ]
    is_exam_activation = (
        cmd_lower in ["exam", "exam on", "exam mode", "start exam", "turn on exam", "online exam", "online exam mode"] or
        any(t in cmd_lower for t in activation_triggers)
    )
    is_question = any(cmd_lower.startswith(q) for q in ["what", "who", "why", "how", "explain", "describe", "define"])
    if is_exam_activation and not is_question:
        exam_manager.activate()
        return True

    cmd_clean = re.sub(r"\b(jarvis|javis|jar|please|hey|hi|hello)\b", "", cmd_lower).strip()
    cmd_clean = re.sub(r"\s+", " ", cmd_clean)

    # 2.5 Screen-check wake phrase ("jarvis can seen my screen", "can you see my screen", etc.)
    screen_check_pattern = re.compile(
        r"\b(?:can\s+(?:you\s+)?)?(?:see|seen|watch|look\s+at)\s+(?:my\s+|the\s+|this\s+)?screen\b",
        re.IGNORECASE,
    )
    solve_intent_pattern = re.compile(
        r"\b(?:solve|answer|which\s+(?:option|answer|one)|right\s+(?:option|answer)|correct\s+(?:option|answer)|analyze|analyse|check\s+(?:this|the\s+question|question)|inspect|scan|mcq|blink)\b",
        re.IGNORECASE,
    )
    has_screen_check = bool(screen_check_pattern.search(cmd_lower) or screen_check_pattern.search(cmd_clean))
    has_solve_intent = bool(solve_intent_pattern.search(cmd_lower) or solve_intent_pattern.search(cmd_clean))

    if has_screen_check and not has_solve_intent:
        # User asked "jarvis can you see my screen" / "jarvis can seen my screen"
        # Say "Yes boss." and enter silent Exam Screen Watch mode without switching tabs!
        if not exam_manager.is_active:
            exam_manager.activate(silent=True)
        else:
            speak("Yes boss.")
        return True

    # 3. Inspect Question / Solve Screen commands
    inspect_triggers = [
        "look at this question", "look at this", "can you see this question",
        "can you see this", "can you read my screen", "can you read the screen",
        "can you check my screen", "check my screen", "check the screen",
        "check screen", "inspect screen", "inspect my screen", "inspect the screen",
        "inspect question", "scan question", "inspect this", "scan screen",
        "scan my screen", "solve this", "solve question", "what is the answer",
        "what's the answer", "check question", "analyze question", "analyse question",
        "analyze this", "analyse this", "read question", "solve screen", "solve my screen",
        "find answer", "exam solve", "capture question", "capture screen", "capture my screen",
        "captcher screen", "captcher my screen", "solve this question", "find the answer",
        "tell me the answer to this", "what is on my screen", "what's on my screen",
        "view my screen", "view screen", "which option is correct", "what is the correct option",
        "which option is right", "which answer is right", "which answer is correct",
        "which one is right", "which one is correct", "which option", "solve this problem",
        "solve problem", "inspect problem", "can you solve this", "answer this",
        "can you read this", "solve this mcq", "solve mcq", "solve the mcq",
        "blink the answer", "blink right option", "blink correct option",
    ]

    screen_pattern = re.compile(
        r"\b(?:can\s+you\s+)?(?:see|seen|look\s+at|check|inspect|scan|capture|captcher|read|solve|view|analyze|analyse|watch)\s+(?:my\s+|the\s+|this\s+)?(?:screen|display|question|problem|mcq|answer|option)\b",
        re.IGNORECASE
    )
    is_inspect = (
        (has_screen_check and has_solve_intent) or
        any(t in cmd_lower or t in cmd_clean for t in inspect_triggers) or
        bool(screen_pattern.search(cmd_lower)) or
        bool(screen_pattern.search(cmd_clean)) or
        (exam_manager.is_active and has_solve_intent)
    )

    if is_inspect:
        # Auto-activate exam mode silently if user directly asks to inspect screen or question
        if not exam_manager.is_active:
            exam_manager.activate(silent=True)

        # Run inspect & solve in a worker thread so voice loop isn't blocked
        def _worker():
            solved = exam_manager.inspect_and_solve()
            q_type = solved.get("question_type", "")
            # Safety Mode: For MCQs (or when an option is blinking), keep 100% SILENT!
            if q_type == "MCQ" or solved.get("option_key"):
                print("[ExamMode] Safety Mode: Audio suppressed for MCQ. Right option is blinking.")
            else:
                if any(p in cmd_lower for p in ["what is the answer", "what's the answer", "tell me the answer", "read question", "speak"]):
                    exam_manager.read_answer()

        t = threading.Thread(target=_worker, daemon=True, name="ExamInspectWorker")
        t.start()
        return True

    # 4. Read answer aloud
    read_triggers = [
        "read answer", "read the answer", "speak answer", "speak the answer",
        "read it aloud", "read aloud", "tell me the answer", "speak it"
    ]
    if any(t in cmd_lower for t in read_triggers):
        exam_manager.read_answer()
        return True

    # 5. Overlay window control commands
    if any(t in cmd_lower for t in ["hide overlay", "close overlay", "minimize overlay"]):
        if exam_manager.overlay:
            exam_manager.overlay.hide()
        return True

    if any(t in cmd_lower for t in ["show overlay", "open overlay"]):
        if exam_manager.overlay:
            exam_manager.overlay.show()
        return True

    return False
