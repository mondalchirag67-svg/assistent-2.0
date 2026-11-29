

import ast
import html
import json
import math
import operator
import os
import re
import urllib.parse
from typing import Dict, List, Optional, Tuple

import requests

try:
    import sympy as sp
    HAS_SYMPY = True
    x, y, z, t, n = sp.symbols('x y z t n')
except ImportError:
    HAS_SYMPY = False





_ACADEMIC_KB_CACHE = None

def load_academic_knowledge_base() -> List[Dict]:
    """Loads the curated offline academic knowledge base JSON."""
    global _ACADEMIC_KB_CACHE
    if _ACADEMIC_KB_CACHE is not None:
        return _ACADEMIC_KB_CACHE

    kb_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "Data", "Brain_data", "academic_knowledge.json"
    )

    if os.path.exists(kb_path):
        try:
            with open(kb_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                _ACADEMIC_KB_CACHE = data.get("knowledge_base", [])
                return _ACADEMIC_KB_CACHE
        except Exception as e:
            print(f"[AcademicSolver] KB load error: {e}")

    _ACADEMIC_KB_CACHE = []
    return _ACADEMIC_KB_CACHE


def lookup_academic_knowledge(query: str) -> Optional[Tuple[str, str, float]]:
    """
    Matches query against curated offline academic knowledge base.
    Returns (answer, topic, confidence) or None.
    """
    kb = load_academic_knowledge_base()
    if not kb:
        return None

    q_clean = query.lower().strip()
    q_words = set(re.findall(r"\b[a-z0-9_]{2,}\b", q_clean))
    
    # Strip common conversational prefixes
    q_words -= {"what", "is", "the", "difference", "between", "explain", "describe", "define", "how", "does", "work", "in", "of", "and", "a", "an", "tell", "me", "about"}

    best_entry = None
    best_score = 0.0

    for entry in kb:
        score = 0.0
        keywords = entry.get("keywords", [])
        entry_topic = entry.get("topic", "").lower()
        entry_question = entry.get("question", "").lower()

        # Check keyword matches
        for kw in keywords:
            kw_clean = kw.lower()
            if len(kw_clean) <= 3:
                matched = bool(re.search(r"\b" + re.escape(kw_clean) + r"\b", q_clean))
            else:
                matched = (kw_clean in q_clean)

            if matched:
                score += 8.0
            else:
                kw_tokens = set(kw_clean.split())
                if kw_tokens and kw_tokens.issubset(q_words):
                    score += 5.0

        # Topic match boost if mentioned with word boundary
        if re.search(r"\b" + re.escape(entry_topic) + r"\b", q_clean):
            score += 2.0

        # Word overlap with entry question
        eq_words = set(re.findall(r"\b[a-z0-9_]{3,}\b", entry_question))
        overlap = len(q_words & eq_words)
        score += overlap * 2.0

        if score > best_score:
            best_score = score
            best_entry = entry

    # Threshold for confident offline match
    if best_entry and best_score >= 7.0:
        conf = min(0.98, max(0.70, best_score / 15.0))
        return (best_entry["answer"], best_entry.get("topic", "Computer Science"), conf)

    return None





def solve_advanced_calculus(query: str) -> Optional[Tuple[str, str]]:
    """
    Solves Calculus queries: Derivatives, Integrals, Limits, Series.
    Returns (answer, explanation) or None.
    """
    if not HAS_SYMPY:
        return None

    q = query.lower().strip()
    q = q.replace("^", "**").replace("×", "*").replace("÷", "/")

    # 1. Derivative e.g. "derivative of x^3 + 5x", "diff sin(x)*cos(x)", "differentiate e^(2x)"
    deriv_match = re.search(
        r"(?:derivative\s+of|diff(?:erentiate)?|d/dx|find\s+(?:the\s+)?derivative\s+of)\s+([a-zA-Z0-9\s\+\-\*\/\(\)\.]+?)(?:\s+with\s+respect\s+to\s+[a-z]|\s+wrt\s+[a-z]|\?|$)",
        q
    )
    if deriv_match:
        expr_str = deriv_match.group(1).strip()
        expr_str = re.sub(r"(\d)\s*([a-zA-Z\(])", r"\1*\2", expr_str)
        try:
            expr = sp.sympify(expr_str)
            res = sp.diff(expr, x)
            return str(res), f"d/dx ({expr_str}) = {res}"
        except Exception:
            pass

    # 2. Definite Integral e.g. "integral of x^2 from 0 to 3"
    def_int_match = re.search(
        r"(?:integral\s+of|integrate)\s+([a-zA-Z0-9\s\+\-\*\/\(\)\.]+?)\s+from\s+([-\d\w]+)\s+to\s+([-\d\w]+)",
        q
    )
    if def_int_match:
        expr_str = def_int_match.group(1).replace("dx", "").strip()
        lower_str = def_int_match.group(2).strip()
        upper_str = def_int_match.group(3).strip()
        expr_str = re.sub(r"(\d)\s*([a-zA-Z\(])", r"\1*\2", expr_str)
        try:
            expr = sp.sympify(expr_str)
            lower_val = sp.sympify(lower_str)
            upper_val = sp.sympify(upper_str)
            res = sp.integrate(expr, (x, lower_val, upper_val))
            return str(res), f"Definite integral of ({expr_str}) from {lower_str} to {upper_str} = {res}"
        except Exception:
            pass

    # 3. Indefinite Integral e.g. "integrate x^2 + 4x dx", "integral of 1/(1+x^2)"
    int_match = re.search(
        r"(?:integral\s+of|integrate|antiderivative\s+of)\s+([a-zA-Z0-9\s\+\-\*\/\(\)\.]+?)(?:\s+dx|\?|$)",
        q
    )
    if int_match:
        expr_str = int_match.group(1).replace("dx", "").strip()
        expr_str = re.sub(r"(\d)\s*([a-zA-Z\(])", r"\1*\2", expr_str)
        try:
            expr = sp.sympify(expr_str)
            res = sp.integrate(expr, x)
            return f"{res} + C", f"Integral of ({expr_str}) dx = {res} + C"
        except Exception:
            pass

    # 4. Limit e.g. "limit of sin(x)/x as x approaches 0"
    lim_match = re.search(
        r"(?:limit\s+of)\s+([a-zA-Z0-9\s\+\-\*\/\(\)\.]+?)\s+as\s+[a-z]\s*(?:->|approaches|tends\s+to|to)\s*([-\d\w]+)",
        q
    )
    if lim_match:
        expr_str = lim_match.group(1).strip()
        val_str = lim_match.group(2).strip()
        expr_str = re.sub(r"(\d)\s*([a-zA-Z\(])", r"\1*\2", expr_str)
        try:
            expr = sp.sympify(expr_str)
            val = sp.sympify(val_str)
            res = sp.limit(expr, x, val)
            return str(res), f"lim(x -> {val_str}) ({expr_str}) = {res}"
        except Exception:
            pass

    return None


def solve_discrete_mathematics(query: str) -> Optional[Tuple[str, str]]:
    """
    Solves Discrete Math & Number Theory queries:
    - Combinations (n choose r, nCr)
    - Permutations (nPr)
    - Factorials (n!)
    - GCD / HCF and LCM
    - Prime tests & prime factorizations
    Returns (answer, explanation) or None.
    """
    if not HAS_SYMPY:
        return None

    q = query.lower().strip()

    # 1. Combinations e.g. "10 choose 3", "combinations of 10 items taken 3 at a time", "10C3"
    comb_match = re.search(r"(\d+)\s*(?:choose|c)\s*(\d+)", q) or re.search(r"combinations?\s*(?:of)?\s*(\d+)\s*(?:items?)?\s*(?:taken)?\s*(\d+)", q)
    if comb_match:
        n_val = int(comb_match.group(1))
        r_val = int(comb_match.group(2))
        try:
            res = sp.binomial(n_val, r_val)
            return str(res), f"C({n_val}, {r_val}) = {n_val}! / ({r_val}! * {n_val - r_val}!) = {res}"
        except Exception:
            pass

    # 1.5 Permutations e.g. "5 permute 2", "5P2", "permutations of 5 items taken 2 at a time"
    perm_match = re.search(r"(\d+)\s*(?:permute|p)\s*(\d+)", q) or re.search(r"permutations?\s*(?:of)?\s*(\d+)\s*(?:items?)?\s*(?:taken)?\s*(\d+)", q)
    if perm_match:
        n_val = int(perm_match.group(1))
        r_val = int(perm_match.group(2))
        if n_val >= r_val >= 0:
            try:
                res = sp.factorial(n_val) // sp.factorial(n_val - r_val)
                return str(res), f"P({n_val}, {r_val}) = {n_val}! / ({n_val - r_val}!) = {res}"
            except Exception:
                pass

    # 2. Factorial e.g. "6!", "factorial of 6", "6 factorial", "what is 6 factorial"
    fact_match = re.search(r"(?:factorial\s+of\s*(\d+)|(\d+)\s*factorial|(\d+)\s*!)", q)
    if fact_match:
        num = int(fact_match.group(1) or fact_match.group(2) or fact_match.group(3))
        try:
            res = sp.factorial(num)
            return str(res), f"{num}! = {res}"
        except Exception:
            pass

    # 3. GCD / HCF e.g. "gcd of 48 and 180", "hcf of 48, 180"
    gcd_match = re.search(r"(?:gcd|greatest\s+common\s+divisor|hcf)\s*(?:of)?\s*(\d+)\s*(?:and|,)\s*(\d+)", q)
    if gcd_match:
        a_val = int(gcd_match.group(1))
        b_val = int(gcd_match.group(2))
        try:
            res = sp.gcd(a_val, b_val)
            return str(res), f"GCD({a_val}, {b_val}) = {res}"
        except Exception:
            pass

    # 4. LCM e.g. "lcm of 12 and 18"
    lcm_match = re.search(r"(?:lcm|least\s+common\s+multiple)\s*(?:of)?\s*(\d+)\s*(?:and|,)\s*(\d+)", q)
    if lcm_match:
        a_val = int(lcm_match.group(1))
        b_val = int(lcm_match.group(2))
        try:
            res = sp.lcm(a_val, b_val)
            return str(res), f"LCM({a_val}, {b_val}) = {res}"
        except Exception:
            pass

    # 5. Prime check e.g. "is 97 prime", "is 97 a prime number"
    prime_match = re.search(r"is\s+(\d+)\s+(?:a\s+)?prime(?:\s+number)?", q)
    if prime_match:
        num = int(prime_match.group(1))
        is_p = sp.isprime(num)
        ans = "Yes, it is prime" if is_p else "No, it is not prime"
        return ans, f"{num} {'is a prime number' if is_p else 'is a composite number (not prime)'}"

    # 6. Prime factorization e.g. "prime factors of 360", "prime factorization of 360"
    pfact_match = re.search(r"prime\s+factors?(?:ization)?\s+of\s+(\d+)", q)
    if pfact_match:
        num = int(pfact_match.group(1))
        try:
            factors = sp.factorint(num)
            formatted = " * ".join([f"{base}^{exp}" if exp > 1 else str(base) for base, exp in factors.items()])
            return formatted, f"Prime factorization of {num} = {formatted}"
        except Exception:
            pass

    return None






def live_synthesize_knowledge(query: str) -> Optional[Tuple[str, str, float]]:
    """
    Synthesizes concise academic answers from Wikipedia REST API and DuckDuckGo.
    Returns (answer, source_topic, confidence).
    """
    headers = {"User-Agent": "JarvisAcademicAssistant/2.0 (Mozilla/5.0; Windows NT 10.0; Win64; x64)"}
    q_lower = query.lower().strip()
    question_starters = [
        "what", "who", "when", "where", "why", "how", "explain", "describe",
        "define", "difference", "meaning of", "tell me about", "can you explain",
        "which is", "which of", "is it true", "does ", "do ", "can "
    ]
    has_question_starter = any(q_lower.startswith(w) for w in question_starters) or "?" in query

    # Live internet synthesis (Wikipedia / DDG) should ONLY be invoked for genuine questions or multi-word topics
    words = [w for w in re.findall(r"\b[a-zA-Z0-9]+\b", q_lower) if len(w) > 1]

    # Disallow 1-word or 2-word non-questions from triggering Wikipedia search!
    if not has_question_starter and len(words) < 3:
        return None

    clean_q = re.sub(
        r"^(?:what\s+is|who\s+is|explain|describe|define|tell\s+me\s+about|what\s+are\s+the|what\s+does)\s+",
        "", query, flags=re.IGNORECASE
    ).replace("?", "").strip()
    
    if not clean_q:
        clean_q = query

    # 1. Search Wikipedia for best-matching article titles
    try:
        s_url = "https://en.wikipedia.org/w/api.php"
        params = {
            "action": "query",
            "list": "search",
            "srsearch": clean_q,
            "format": "json"
        }
        res = requests.get(s_url, params=params, headers=headers, timeout=3.5).json()
        search_items = res.get("query", {}).get("search", [])

        if search_items:
            # Pick top article and get summary extract
            best_title = search_items[0]["title"]
            sum_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(best_title)}"
            sum_res = requests.get(sum_url, headers=headers, timeout=3.5)
            if sum_res.status_code == 200:
                data = sum_res.json()
                extract = data.get("extract", "")
                if extract and len(extract) > 25:
                    sentences = re.split(r"(?<=[.!?])\s+", extract)
                    ans = " ".join(sentences[:2]).strip()
                    return (ans, best_title, 0.90)
    except Exception as e:
        print(f"[AcademicSolver] Live Wiki notice: {e}")

    # 2. DuckDuckGo Instant Answer API Fallback
    try:
        ddg_url = f"https://api.duckduckgo.com/?q={urllib.parse.quote(query)}&format=json&no_html=1&skip_disambig=1"
        res = requests.get(ddg_url, headers=headers, timeout=3.0).json()
        abstract = res.get("AbstractText") or res.get("Abstract")
        if abstract and len(abstract) > 20:
            sentences = re.split(r"(?<=[.!?])\s+", abstract)
            return (" ".join(sentences[:2]).strip(), "Encyclopedic Knowledge", 0.85)
        answer = res.get("Answer")
        if answer:
            return (answer, "Instant Answer", 0.90)
    except Exception as e:
        print(f"[AcademicSolver] Live DDG notice: {e}")

    return None


_SAFE_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_SAFE_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_SAFE_MATH_FUNCS = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
}
_SAFE_MATH_CONSTS = {"pi": math.pi, "e": math.e}


def _eval_math_ast(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_math_ast(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in _SAFE_MATH_CONSTS:
        return _SAFE_MATH_CONSTS[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BIN_OPS:
        if isinstance(node.op, ast.Pow):
            exp = _eval_math_ast(node.right)
            if abs(exp) > 1000:
                raise ValueError("Exponent too large")
        return float(_SAFE_BIN_OPS[type(node.op)](_eval_math_ast(node.left), _eval_math_ast(node.right)))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARY_OPS:
        return float(_SAFE_UNARY_OPS[type(node.op)](_eval_math_ast(node.operand)))
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _SAFE_MATH_FUNCS
        and not node.keywords
    ):
        args = [_eval_math_ast(a) for a in node.args]
        return float(_SAFE_MATH_FUNCS[node.func.id](*args))
    raise ValueError("Unsupported arithmetic expression")


def solve_arithmetic(query: str) -> Optional[Tuple[str, str]]:
    """Safely evaluates numeric arithmetic queries such as 'solve 15 + 27' or 'what is 12 * 8'."""
    q = (query or "").strip().lower()
    if not q or not re.search(r"\d", q):
        return None

    expr = re.sub(
        r"^(?:please\s+|jarvis\s+|can you\s+|could you\s+)*"
        r"(?:what\s+is|what's|calculate|compute|evaluate|solve|find)"
        r"(?:\s+the(?:\s+value\s+of)?)?\s+",
        "",
        q,
    ).strip(" ?.")

    word_replacements = [
        (r"\bmultiplied by\b", "*"),
        (r"\bdivided by\b", "/"),
        (r"\b(?:the\s+)?square root of\b", "sqrt "),
        (r"\bplus\b", "+"),
        (r"\bminus\b", "-"),
        (r"\btimes\b", "*"),
        (r"\binto\b", "*"),
        (r"\bover\b", "/"),
        (r"\bmodulo\b|\bmod\b", "%"),
        (r"\bto the power of\b|\bpower\b", "**"),
        (r"\bsquared\b", "**2"),
        (r"\bcubed\b", "**3"),
        (r"\bx\b", "*"),
        (r"\^", "**"),
    ]
    for pat, rep in word_replacements:
        expr = re.sub(pat, rep, expr)

    expr = re.sub(r"\bsqrt\s+([+-]?\d+(?:\.\d+)?)", r"sqrt(\1)", expr)

    stripped_tokens = re.sub(r"\b(?:sqrt|abs|round|sin|cos|tan|log10|log|pi|e)\b", "", expr)
    if not expr or re.search(r"[^0-9+\-*/%().\s]", stripped_tokens):
        return None
    if not re.search(r"[+\-*/%]|\*\*|\b(?:sqrt|abs|round|sin|cos|tan|log10|log)\s*\(", expr):
        return None

    try:
        tree = ast.parse(expr, mode="eval")
        val = _eval_math_ast(tree)
        if not math.isfinite(val):
            return None
        if abs(val - round(val)) < 1e-9:
            res_str = str(int(round(val)))
        else:
            res_str = f"{val:.6f}".rstrip("0").rstrip(".")
        return (res_str, f"The answer is {res_str}.")
    except Exception:
        return None


# =========================================================================
# 4. UNIFIED ACADEMIC QUESTION DISPATCHER
# =========================================================================

def answer_academic_question(query: str) -> Tuple[Optional[str], str, float]:
    """
    Unified entry point for answering any basic to advanced educational question:
    1. Calculus & Higher Math (sympy)
    2. Discrete Math & Combinatorics (sympy)
    3. Computer Science & Curated Academic KB (Python, DSA, C, Java, OS, DBMS, Networks)
    4. Live Encyclopedic Synthesizer (Wikipedia REST + DDG)
    Returns (answer_text, category, confidence).
    """
    if not query or len(query.strip()) <= 1:
        return (None, "Unknown", 0.0)

    # Normalize common typing/STT misspellings before matching
    typo_fixes = {
        r"\bcatipal\b": "capital",
        r"\bcapitel\b": "capital",
        r"\bcaptial\b": "capital",
        r"\bpresedent\b": "president",
        r"\bpriminister\b": "prime minister",
    }
    for pat, rep in typo_fixes.items():
        query = re.sub(pat, rep, query, flags=re.IGNORECASE)

    q_lower = query.lower().strip()

    # Guard against action commands being misidentified as encyclopedia entries
    action_prefixes = [
        "open ", "launch ", "start ", "play ", "pause", "resume", "skip",
        "next video", "previous video", "volume ", "speed ", "scroll ",
        "download ", "zoom ", "close ", "exit", "quit", "shut down",
        "go to sleep", "sleep mode", "standby", "wake up", "show gui", "hide gui"
    ]
    is_action = any(q_lower.startswith(p) for p in action_prefixes)
    question_starters = [
        "what", "who", "when", "where", "why", "how", "explain", "describe",
        "define", "difference", "calculate", "solve", "derivative", "integral",
        "limit", "is ", "are ", "can "
    ]
    is_question = any(q_lower.startswith(w) for w in question_starters) or "?" in q_lower

    if is_action and not is_question:
        return (None, "ActionCommand", 0.0)

    # Guard against greetings and conversational small-talk being misidentified as encyclopedia entries
    conversational_phrases = {
        "hello", "hi", "hey", "halo", "namaste", "greetings", "good morning",
        "good afternoon", "good evening", "good night", "how are you", "who are you",
        "what are you", "what is your name", "bye", "goodbye", "thank you", "thanks",
        "ok", "okay", "yes", "no", "cool", "nice", "great", "welcome", "hello there",
        "hi there", "hey there", "are you there", "you there",
        "exam", "exam mode", "exam on", "exam off", "start exam", "stop exam",
        "hello jar", "hey jar", "hi jar", "jar", "javis", "hello javis"
    }
    if q_lower in conversational_phrases or any(q_lower == f"jarvis {w}" or q_lower == f"{w} jarvis" for w in conversational_phrases):
        return (None, "Conversational", 0.0)

    # 1. Try Calculus
    calc_sol = solve_advanced_calculus(query)
    if calc_sol:
        ans, expl = calc_sol
        return (f"{expl}", "Calculus", 0.98)

    # 2. Try Discrete Mathematics
    disc_sol = solve_discrete_mathematics(query)
    if disc_sol:
        ans, expl = disc_sol
        return (f"{expl}", "Discrete Mathematics", 0.98)

    # 2.5 Try Basic & Scientific Arithmetic
    arith_sol = solve_arithmetic(query)
    if arith_sol:
        _, expl = arith_sol
        return (expl, "Mathematics", 0.98)

    # 3. Try Curated Academic Knowledge Base (Python, DSA, C, Java, OS, DBMS, Networks, GK)
    kb_match = lookup_academic_knowledge(query)
    if kb_match:
        ans, topic, conf = kb_match
        return (ans, topic, conf)

    # 4. Try Gemini AI Model for accurate direct answers on unseen open-world questions
    try:
        from head.ai_engine import generate_gemini_text
        gem_ans, status = generate_gemini_text(
            f"Answer accurately and concisely in 1 to 2 plain spoken sentences without markdown:\nQuestion: {query}",
            max_tokens=220,
            temperature=0.2,
            timeout_sec=8.0,
        )
        if gem_ans and status == 200:
            return (gem_ans, "AI Knowledge", 0.92)
    except Exception:
        pass

    # 5. Fallback to Live Synthesizer (Wikipedia REST + DuckDuckGo) when AI key is unavailable/offline
    live_match = live_synthesize_knowledge(query)
    if live_match:
        ans, topic, conf = live_match
        return (ans, topic, conf)

    return (None, "General", 0.0)
