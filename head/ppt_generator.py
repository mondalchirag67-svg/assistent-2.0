# head/ppt_generator.py
"""
JARVIS PowerPoint (.pptx) Presentation Generator
Creates widescreen 16:9 PowerPoint decks from voice/text prompts using python-pptx,
with AI / Wikipedia / offline knowledge slide synthesis and automatic opening.
"""

import datetime
import json
import os
import re
import tempfile
import time
import urllib.parse
from typing import Dict, List, Optional, Tuple

import requests
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMP_PPT_DIR = os.path.join(tempfile.gettempdir(), "jarvis_ppt_staging")
DEFAULT_PPT_DIR = TEMP_PPT_DIR
DESKTOP_PPT_DIR = os.path.join(os.path.expanduser("~"), "Desktop", "JARVIS_Presentations")

_LAST_PPT_PATH: Optional[str] = None
_LAST_PPT_TOPIC: Optional[str] = None


def _notify_hud(message: str, state: str = "processing") -> None:
    """Updates HUD status telemetry safely without triggering early listening."""
    try:
        from GUI.bridge import bridge
        bridge.set_state(state)
        bridge.set_jarvis_speech(message, is_speaking=False)
    except Exception:
        pass


def _strip_wake_and_polite(cmd_text: str) -> str:
    c = (cmd_text or "").lower().strip()
    c = re.sub(
        r"^(?:hey\s+|hello\s+|hi\s+|ok\s+|okay\s+)?(?:jarvis|jervis|javis|jarvish|jarves|jarvas)[\s,]*",
        "",
        c,
    ).strip()
    c = re.sub(r"^(?:please|can\s+you|could\s+you|would\s+you|kindly|just)\s+", "", c).strip()
    return re.sub(r"\s+", " ", c)


def is_open_last_ppt_command(cmd_text: str) -> bool:
    c = _strip_wake_and_polite(cmd_text)
    return bool(
        re.search(
            r"^(?:open|show|view|launch)\s+(?:my\s+|the\s+|last\s+|latest\s+|this\s+)?(?:ppt|presentation|slides|slideshow|deck)$",
            c,
        )
    )


def is_ppt_command(cmd_text: str) -> bool:
    """Detects requests to create/generate a PowerPoint presentation or view the last deck."""
    if not cmd_text:
        return False
    c = _strip_wake_and_polite(cmd_text)

    # Keep bare "open powerpoint" / "open ppt" with app_manager unless user refers to the deck just created
    if is_open_last_ppt_command(c) and _LAST_PPT_PATH and os.path.exists(_LAST_PPT_PATH):
        return True
    if re.match(r"^(?:open|launch|start|close|exit|quit)\s+(?:ms\s+)?(?:powerpoint|power\s*point|ppt)\b", c):
        return False

    ppt_nouns = r"(?:ppt|pptx|power\s*point|powerpoint|presentation|slide\s*deck|slides|slideshow)"
    create_verbs = r"(?:make|create|build|generate|prepare|design|write|draft)"

    if re.search(rf"\b{create_verbs}\b.*\b{ppt_nouns}\b", c):
        return True
    if re.search(rf"\b{ppt_nouns}\b.*\b{create_verbs}\b", c):
        return True
    if re.search(rf"\b(?:new|a)\s+{ppt_nouns}\s+(?:on|about|for|of)\b", c):
        return True
    return False


def is_bare_ppt_command(cmd_text: str) -> bool:
    """Returns True when user asked to make a PPT without specifying any topic."""
    if not is_ppt_command(cmd_text) or is_open_last_ppt_command(cmd_text):
        return False
    topic, _, _ = parse_ppt_request(cmd_text)
    return not topic


def parse_ppt_request(cmd_text: str) -> Tuple[str, int, bool]:
    """
    Extracts `(topic, num_slides, save_to_desktop)` from a voice or text prompt.
    """
    c = _strip_wake_and_polite(cmd_text)
    negated_save = bool(re.search(r"\b(?:don'?t|do\s+not|without|never|no)\s+sav(?:e|ing)\b", c))
    use_desktop = ("desktop" in c) and not negated_save

    num_slides = 6
    m_slides = re.search(r"\b(\d{1,2})\s*(?:slides?|pages?)\b", c)
    if m_slides:
        num_slides = max(4, min(12, int(m_slides.group(1))))

    cleaned = re.sub(r"\b\d{1,2}\s*(?:slides?|pages?)\b", " ", c)
    cleaned = re.sub(
        r"\b(?:but\s+)?(?:please\s+)?(?:don'?t|do\s+not|never|not|without)\s+sav(?:e|ing)(?:\s+it)?(?:\s+(?:in|on|to)\s+here|\s+here|\s+(?:on|to)\s+disk)?\b",
        " ",
        cleaned,
    )
    cleaned = re.sub(r"\b(?:in|into|inside|using|with|via|on)\s+(?:ms\s+)?(?:power\s*point|powerpoint)\b", " ", cleaned)
    cleaned = re.sub(r"\b(?:on|in|to)\s+(?:my\s+)?(?:desktop|here|this\s+folder)\b", " ", cleaned)
    cleaned = re.sub(
        r"\b(?:make|create|build|generate|prepare|design|write|draft|new|save|saved|it|here|but)\b",
        " ",
        cleaned,
    )
    cleaned = re.sub(
        r"\b(?:power\s*point|powerpoint|presentation|slide\s*deck|slideshow|slides|pptx|ppt)\b",
        " ",
        cleaned,
    )
    cleaned = re.sub(r"\b(?:a|an|the|my|me|us|for|on|about|of|topic|called|named|titled)\b", " ", cleaned)
    topic = re.sub(r"\s+", " ", cleaned).strip(" .,:-?!")
    return topic.title() if topic else "", num_slides, use_desktop


def _clean_env_key(var_name: str) -> Optional[str]:
    val = (os.environ.get(var_name) or "").strip()
    if not val or val.lower() in {"your_api_key", "your_api_key_here", "none", "null"}:
        return None
    return val


def _extract_json_dict(raw: str) -> Optional[Dict]:
    if not raw:
        return None
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict) and isinstance(parsed.get("slides"), list) and parsed["slides"]:
            return parsed
    except Exception:
        pass
    return None


def _try_llm_slide_plan(topic: str, num_slides: int) -> Optional[Dict]:
    """Queries Ollama, configured cloud APIs, or Pollinations for structured slide content."""
    body_count = max(2, num_slides - 2)
    sys_prompt = (
        "You are an executive presentation designer. Return ONLY valid JSON with keys: "
        '"title" (string), "subtitle" (string), "slides" (list of objects with '
        '"heading" string and "bullets" list of 3-4 concise informative strings under 16 words each). '
        f"Provide exactly {body_count} content slides covering definitions, key concepts, applications, and future impact."
    )
    user_prompt = f"Create a professional presentation outline on: {topic}"

    # 1. Local Ollama (fast check)
    try:
        base = (os.environ.get("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").strip().rstrip("/")
        tags = requests.get(f"{base}/api/tags", timeout=1.0)
        if tags.status_code == 200:
            models = [m.get("name") for m in tags.json().get("models", []) if m.get("name")]
            if models:
                cfg = (os.environ.get("OLLAMA_MODEL") or "").strip()
                model = cfg if cfg in models else models[0]
                r = requests.post(
                    f"{base}/api/chat",
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": sys_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "stream": False,
                    },
                    timeout=18.0,
                )
                if r.status_code == 200:
                    plan = _extract_json_dict(r.json().get("message", {}).get("content", ""))
                    if plan:
                        return plan
    except Exception:
        pass

    # 2. Cloud APIs if keys are configured
    openai_key = _clean_env_key("OPENAI_API_KEY")
    if openai_key:
        try:
            r = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.4,
                    "max_tokens": 1400,
                },
                timeout=12.0,
            )
            if r.status_code == 200:
                plan = _extract_json_dict(r.json()["choices"][0]["message"]["content"])
                if plan:
                    return plan
        except Exception:
            pass

    groq_key = _clean_env_key("GROQ_API_KEY")
    if groq_key:
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                json={
                    "model": "llama-3.3-70b-versatile",
                    "messages": [
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.4,
                    "max_tokens": 1400,
                },
                timeout=12.0,
            )
            if r.status_code == 200:
                plan = _extract_json_dict(r.json()["choices"][0]["message"]["content"])
                if plan:
                    return plan
        except Exception:
            pass

    gemini_key = _clean_env_key("GEMINI_API_KEY") or _clean_env_key("GOOGLE_API_KEY")
    if gemini_key:
        try:
            from head.ai_engine import generate_gemini_text
            text, _ = generate_gemini_text(
                f"{sys_prompt}\n\n{user_prompt}",
                max_tokens=1400,
                temperature=0.4,
                timeout_sec=12.0,
                api_key=gemini_key,
            )
            if text:
                plan = _extract_json_dict(text)
                if plan:
                    return plan
        except Exception:
            pass

    # 3. Free Pollinations text endpoint
    try:
        r = requests.post(
            "https://text.pollinations.ai/openai",
            headers={"Content-Type": "application/json"},
            json={
                "model": "openai",
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "seed": int(time.time()) % 100000,
            },
            timeout=14.0,
        )
        if r.status_code == 200:
            choices = r.json().get("choices", [])
            if choices:
                plan = _extract_json_dict(choices[0].get("message", {}).get("content", ""))
                if plan:
                    return plan
    except Exception:
        pass

    return None


def _build_knowledge_fallback_plan(topic: str, num_slides: int) -> Dict:
    """
    Synthesizes an informative multi-slide deck using academic KB + Wikipedia when online,
    with a structured executive outline fallback offline.
    """
    summary_facts: List[str] = []
    try:
        from head.academic_solver import answer_academic_question
        ans_text, _, conf = answer_academic_question(f"what is {topic}")
        if ans_text and conf >= 0.55:
            summary_facts.extend(
                [s.strip() for s in re.split(r"(?<=[.!?])\s+", ans_text) if len(s.strip()) > 18][:3]
            )
    except Exception:
        pass

    if not summary_facts:
        try:
            from head.ai_engine import get_wikipedia_summary
            wiki = get_wikipedia_summary(topic)
            if wiki:
                summary_facts.extend(
                    [s.strip() for s in re.split(r"(?<=[.!?])\s+", wiki) if len(s.strip()) > 18][:3]
                )
        except Exception:
            pass

    overview_bullets = summary_facts or [
        f"{topic} addresses foundational principles, structured workflows, and real-world problem solving.",
        f"Modern adoption of {topic} improves efficiency, decision quality, and measurable scalability.",
        f"Understanding core terminology and key drivers enables effective execution across teams.",
    ]

    catalog = [
        {
            "heading": f"Introduction & Overview of {topic}",
            "bullets": overview_bullets[:4],
        },
        {
            "heading": "Core Architecture & Key Concepts",
            "bullets": [
                f"Foundational components: clear structure, reliable inputs, and measurable outputs in {topic}.",
                "Standardized methodology ensures repeatability, accuracy, and maintainability.",
                "Integration with modern digital tooling accelerates prototyping and evaluation.",
                "Iterative feedback loops refine quality and uncover performance bottlenecks early.",
            ],
        },
        {
            "heading": "Real-World Applications & Use Cases",
            "bullets": [
                f"Industry transformation: organizations leverage {topic} to streamline operations.",
                "Automation of repetitive analysis frees specialists for higher-value strategy.",
                "Data-backed workflows support faster insights across education, healthcare, and enterprise.",
                "Scalable deployment models adapt seamlessly from small pilots to global rollouts.",
            ],
        },
        {
            "heading": "Key Benefits & Strategic Advantages",
            "bullets": [
                f"Higher consistency and reduced manual error rates when applying {topic}.",
                "Faster turnaround time from concept validation to production delivery.",
                "Improved visibility through structured metrics, benchmarks, and clear reporting.",
                "Stronger cross-functional alignment around shared goals and deliverables.",
            ],
        },
        {
            "heading": "Challenges, Risks & Best Practices",
            "bullets": [
                "Quality control: validate source data, edge cases, and assumptions continuously.",
                "Security & ethics: enforce privacy safeguards, transparency, and governance checks.",
                "Avoid over-engineering by starting with clear scope and measurable milestones.",
                "Invest in documentation and team enablement to sustain long-term adoption.",
            ],
        },
        {
            "heading": f"Future Outlook & Roadmap for {topic}",
            "bullets": [
                f"Emerging innovations continue expanding the capabilities and reach of {topic}.",
                "Greater interoperability and intelligent automation will lower barriers to entry.",
                "Continuous learning and adaptability remain essential for long-term success.",
            ],
        },
    ]

    body_count = max(2, num_slides - 2)
    return {
        "title": topic,
        "subtitle": f"Comprehensive Overview, Architecture, Applications & Future Outlook",
        "slides": catalog[:body_count],
    }


def _fetch_topic_photo(topic: str, dest_dir: str) -> Optional[str]:
    """Attempts to download a single crisp topic photo for the cover slide (fast budget)."""
    try:
        from head.web_builder import (
            _download_validated_image,
            _search_bing_image_urls,
            _search_wikipedia_pageimages,
        )

        candidates = _search_bing_image_urls(topic, limit=4) + _search_wikipedia_pageimages(topic, limit=3)
        dest_base = os.path.join(dest_dir, "cover_photo")
        for url in candidates[:5]:
            saved = _download_validated_image(url, dest_base, slot_key="hero", timeout=4.0)
            if saved and os.path.exists(saved):
                return saved
    except Exception:
        pass
    return None


def _add_rect(slide, left, top, width, height, fill_rgb: RGBColor, line_rgb: Optional[RGBColor] = None):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, left, top, width, height)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_rgb
    if line_rgb:
        shape.line.color.rgb = line_rgb
        shape.line.width = Pt(1.2)
    else:
        shape.line.fill.background()
    return shape


def build_presentation_pptx(
    topic: str,
    output_path: str,
    num_slides: int = 6,
    slide_plan: Optional[Dict] = None,
    image_path: Optional[str] = None,
) -> str:
    """Renders a modern 16:9 PowerPoint presentation to `output_path` and returns it."""
    plan = slide_plan or _try_llm_slide_plan(topic, num_slides) or _build_knowledge_fallback_plan(topic, num_slides)
    slides_data = plan.get("slides") or []

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    bg_dark = RGBColor(11, 18, 32)
    card_bg = RGBColor(20, 31, 54)
    border_col = RGBColor(46, 68, 108)
    accent_cyan = RGBColor(56, 189, 248)
    accent_gold = RGBColor(245, 158, 11)
    text_light = RGBColor(248, 250, 252)
    text_muted = RGBColor(186, 200, 220)

    def _paint_bg(slide):
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = bg_dark
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.1))
        bar.fill.solid()
        bar.fill.fore_color.rgb = accent_cyan
        bar.line.fill.background()

    # ----- Slide 1: Cover Slide -----
    cover = prs.slides.add_slide(blank_layout)
    _paint_bg(cover)

    badge = _add_rect(cover, Inches(0.85), Inches(0.9), Inches(3.2), Inches(0.45), card_bg, accent_cyan)
    btf = badge.text_frame
    btf.vertical_anchor = MSO_ANCHOR.MIDDLE
    bp = btf.paragraphs[0]
    bp.text = "JARVIS PRESENTATION STUDIO"
    bp.alignment = PP_ALIGN.CENTER
    bp.font.size = Pt(11)
    bp.font.bold = True
    bp.font.color.rgb = accent_cyan

    title_width = Inches(6.8) if image_path else Inches(11.4)
    title_box = cover.shapes.add_textbox(Inches(0.85), Inches(1.8), title_width, Inches(2.5))
    tf = title_box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = str(plan.get("title") or topic)[:85]
    p.font.size = Pt(42)
    p.font.bold = True
    p.font.color.rgb = text_light

    sub_box = cover.shapes.add_textbox(Inches(0.85), Inches(4.35), title_width, Inches(1.3))
    stf = sub_box.text_frame
    stf.word_wrap = True
    sp = stf.paragraphs[0]
    sp.text = str(plan.get("subtitle") or f"Structured Overview & Key Insights on {topic}")[:150]
    sp.font.size = Pt(19)
    sp.font.color.rgb = text_muted

    if image_path and os.path.exists(image_path):
        _add_rect(cover, Inches(8.0), Inches(1.7), Inches(4.55), Inches(3.35), card_bg, border_col)
        cover.shapes.add_picture(image_path, Inches(8.17), Inches(1.88), width=Inches(4.2))
        cap = cover.shapes.add_textbox(Inches(8.17), Inches(4.42), Inches(4.2), Inches(0.45))
        cap_p = cap.text_frame.paragraphs[0]
        cap_p.text = f"Featured Visual  •  {topic}"[:48]
        cap_p.alignment = PP_ALIGN.CENTER
        cap_p.font.size = Pt(11)
        cap_p.font.color.rgb = accent_gold
    else:
        panel = _add_rect(cover, Inches(0.85), Inches(5.85), Inches(11.6), Inches(0.95), card_bg, border_col)
        ptf = panel.text_frame
        ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
        pp = ptf.paragraphs[0]
        pp.text = f"   Prepared by JARVIS AI  •  {datetime.date.today().strftime('%B %d, %Y')}  •  {len(slides_data) + 2} Slides"
        pp.font.size = Pt(14)
        pp.font.color.rgb = accent_gold

    # ----- Slides 2..N-1: Content Slides -----
    total_slides = len(slides_data) + 2
    for idx, s_data in enumerate(slides_data, start=2):
        slide = prs.slides.add_slide(blank_layout)
        _paint_bg(slide)

        num_badge = _add_rect(slide, Inches(0.85), Inches(0.55), Inches(1.25), Inches(0.42), card_bg, accent_gold)
        ntf = num_badge.text_frame
        ntf.vertical_anchor = MSO_ANCHOR.MIDDLE
        np = ntf.paragraphs[0]
        np.text = f"SLIDE {idx:02d}"
        np.alignment = PP_ALIGN.CENTER
        np.font.size = Pt(11)
        np.font.bold = True
        np.font.color.rgb = accent_gold

        h_box = slide.shapes.add_textbox(Inches(2.3), Inches(0.45), Inches(10.2), Inches(0.85))
        htf = h_box.text_frame
        htf.word_wrap = True
        hp = htf.paragraphs[0]
        hp.text = str(s_data.get("heading") or f"{topic} — Section {idx - 1}")[:95]
        hp.font.size = Pt(28)
        hp.font.bold = True
        hp.font.color.rgb = text_light

        card = _add_rect(slide, Inches(0.85), Inches(1.5), Inches(11.63), Inches(5.15), card_bg, border_col)
        ctf = card.text_frame
        ctf.word_wrap = True
        ctf.margin_left = Inches(0.45)
        ctf.margin_right = Inches(0.45)
        ctf.margin_top = Inches(0.35)
        ctf.margin_bottom = Inches(0.3)

        bullets = [str(b).strip() for b in (s_data.get("bullets") or []) if str(b).strip()][:5]
        if not bullets:
            bullets = [f"Key highlights and strategic details covering {topic}."]

        for b_idx, bullet in enumerate(bullets):
            bp = ctf.paragraphs[0] if b_idx == 0 else ctf.add_paragraph()
            bp.text = f"▸  {bullet}"
            bp.space_after = Pt(16)
            bp.font.size = Pt(19)
            bp.font.color.rgb = text_light

        footer = slide.shapes.add_textbox(Inches(0.85), Inches(6.9), Inches(11.63), Inches(0.4))
        ftf = footer.text_frame
        fp = ftf.paragraphs[0]
        fp.text = f"{topic}  |  Slide {idx} of {total_slides}"
        fp.font.size = Pt(11)
        fp.font.color.rgb = text_muted

    # ----- Final Slide: Summary & Thank You -----
    end_slide = prs.slides.add_slide(blank_layout)
    _paint_bg(end_slide)
    end_card = _add_rect(end_slide, Inches(1.4), Inches(1.5), Inches(10.53), Inches(4.5), card_bg, accent_cyan)
    etf = end_card.text_frame
    etf.word_wrap = True
    etf.vertical_anchor = MSO_ANCHOR.MIDDLE

    ep1 = etf.paragraphs[0]
    ep1.text = "Thank You"
    ep1.alignment = PP_ALIGN.CENTER
    ep1.font.size = Pt(44)
    ep1.font.bold = True
    ep1.font.color.rgb = text_light
    ep1.space_after = Pt(14)

    ep2 = etf.add_paragraph()
    ep2.text = f"Questions & Discussion on {topic}"
    ep2.alignment = PP_ALIGN.CENTER
    ep2.font.size = Pt(22)
    ep2.font.color.rgb = accent_cyan
    ep2.space_after = Pt(16)

    ep3 = etf.add_paragraph()
    ep3.text = f"Generated automatically by JARVIS Presentation Studio  •  {datetime.date.today().strftime('%B %d, %Y')}"
    ep3.alignment = PP_ALIGN.CENTER
    ep3.font.size = Pt(14)
    ep3.font.color.rgb = text_muted

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    prs.save(output_path)
    return output_path


def _open_unsaved_in_powerpoint(staged_pptx_path: str) -> bool:
    """
    Opens `staged_pptx_path` inside Microsoft PowerPoint as an untitled unsaved presentation
    (`Untitled=True`) so zero files are kept saved unless the user saves manually.
    """
    if not os.path.exists(staged_pptx_path):
        return False
    pythoncom = None
    try:
        import pythoncom as _pythoncom
        import win32com.client
        pythoncom = _pythoncom
        pythoncom.CoInitialize()
        try:
            ppt_app = win32com.client.GetActiveObject("PowerPoint.Application")
        except Exception:
            ppt_app = win32com.client.DispatchEx("PowerPoint.Application")
        ppt_app.Visible = True
        # Open as ReadOnly=False (0), Untitled=True (-1), WithWindow=True (-1)
        ppt_app.Presentations.Open(os.path.abspath(staged_pptx_path), 0, -1, -1)
        try:
            ppt_app.Activate()
        except Exception:
            pass
        return True
    except Exception as e:
        print(f"[PPTGenerator] PowerPoint COM fallback notice: {e}")
        return False
    finally:
        if pythoncom is not None:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass


def create_presentation(
    cmd_text: str,
    open_file: bool = True,
    base_dir: Optional[str] = None,
    fetch_photo: bool = True,
) -> Dict[str, object]:
    """Generates a complete 16:9 PowerPoint presentation in PowerPoint without saving inside the project folder."""
    global _LAST_PPT_PATH, _LAST_PPT_TOPIC

    topic, num_slides, save_to_desktop = parse_ppt_request(cmd_text)
    if not topic:
        topic = "Modern Technology Overview"

    keep_saved = bool(base_dir or save_to_desktop)
    target_dir = base_dir or (DESKTOP_PPT_DIR if save_to_desktop else TEMP_PPT_DIR)
    os.makedirs(target_dir, exist_ok=True)
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", topic.lower()).strip("_")[:48] or "presentation"
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(target_dir, f"{slug}_{stamp}.pptx")

    _notify_hud(f"Researching content and designing slides on {topic}...")
    plan = _try_llm_slide_plan(topic, num_slides) or _build_knowledge_fallback_plan(topic, num_slides)

    if fetch_photo:
        with tempfile.TemporaryDirectory() as img_tmp:
            photo_path = _fetch_topic_photo(topic, img_tmp)
            build_presentation_pptx(
                topic=topic,
                output_path=output_path,
                num_slides=num_slides,
                slide_plan=plan,
                image_path=photo_path,
            )
    else:
        build_presentation_pptx(
            topic=topic,
            output_path=output_path,
            num_slides=num_slides,
            slide_plan=plan,
            image_path=None,
        )

    _LAST_PPT_TOPIC = topic
    total_slides = len(plan.get("slides") or []) + 2
    opened = False
    opened_unsaved_com = False
    final_path: Optional[str] = output_path

    if open_file and os.path.exists(output_path):
        if not keep_saved and _open_unsaved_in_powerpoint(output_path):
            opened = True
            opened_unsaved_com = True
            # Opened directly inside PowerPoint as an untitled unsaved deck; clean up temp file
            for _ in range(3):
                try:
                    if os.path.exists(output_path):
                        os.remove(output_path)
                    final_path = None
                    break
                except Exception:
                    time.sleep(0.15)
        else:
            try:
                os.startfile(output_path)
                opened = True
            except Exception as e:
                print(f"[PPTGenerator] Open notice: {e}")

    _LAST_PPT_PATH = final_path
    if opened_unsaved_com:
        summary = (
            f"Successfully created a {total_slides}-slide presentation on {topic} directly inside PowerPoint "
            f"without saving any file in this folder. You can edit or save it wherever you like."
        )
    elif not keep_saved:
        summary = (
            f"Successfully created a {total_slides}-slide PowerPoint presentation on {topic} "
            f"and opened it in PowerPoint without saving inside your project folder. Can I change anything?"
        )
    else:
        summary = (
            f"Successfully created a {total_slides}-slide PowerPoint presentation on {topic} "
            f"saved as {os.path.basename(output_path)}. "
            f"{'I have opened it for you. ' if opened else ''}Can I change anything?"
        )
    return {
        "status": "ok",
        "topic": topic,
        "slides": total_slides,
        "path": final_path,
        "opened": opened,
        "unsaved_in_powerpoint": opened_unsaved_com,
        "summary": summary,
    }


def handle_ppt_command(cmd_text: str, user_lang: str = "en") -> bool:
    """
    JARVIS command handler: creates or opens PowerPoint presentations and updates HUD/speech.
    Returns True if handled.
    """
    if not is_ppt_command(cmd_text):
        return False

    from head.TexttoSpeech import speak
    from head.language_manager import translate_response

    if is_open_last_ppt_command(cmd_text) and _LAST_PPT_PATH and os.path.exists(_LAST_PPT_PATH):
        try:
            os.startfile(_LAST_PPT_PATH)
        except Exception as e:
            print(f"[PPTGenerator] Reopen notice: {e}")
        msg = f"Opening your presentation on {_LAST_PPT_TOPIC or 'the requested topic'}."
        speak(translate_response(msg, user_lang), lang=user_lang)
        return True

    result = create_presentation(cmd_text, open_file=True)
    summary = str(result.get("summary", "PowerPoint presentation created successfully."))

    try:
        from GUI.bridge import bridge
        hud_msg = f"{summary}\nPath: {result['path']}" if result.get("path") else summary
        bridge.set_jarvis_speech(hud_msg, is_speaking=True)
    except Exception:
        pass

    speak(translate_response(summary, user_lang), lang=user_lang)
    print(f"[PPTGenerator] Created {result['slides']} slides | saved_path={result.get('path')} | unsaved_com={result.get('unsaved_in_powerpoint')}")
    return True
