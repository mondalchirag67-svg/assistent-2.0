# JARVIS 2.0 — Personal AI Voice Assistant

A modular Python desktop AI assistant with voice recognition, multilingual support, a Cyber HUD web interface, local RAG + academic question solving, YouTube/Google automation, and Stealth Exam Mode.

## Features
- **Voice & Multilingual Interaction**: Speech recognition and TTS (`main.py`, `head/TexttoSpeech.py`, `head/listen.py`).
- **Local RAG & Academic Solver**: Trained local TF-IDF/RAG model (`training_model/train_jarvis_rag.ipynb`, `head/rag_engine.py`) plus math/CS academic solving (`head/academic_solver.py`).
- **Cloud & Local AI Support**: Configurable Gemini, OpenAI, Groq, or local Ollama via `.env` (`head/ai_engine.py`).
- **Stealth Exam Mode**: Silent screen capture, OCR + Gemini Vision question analysis, and click-through on-option blinking (`head/exam_mode.py`, [EXAM_MODE_GUIDE.md](EXAM_MODE_GUIDE.md)).
- **Browser & Media Automation**: YouTube playback/search/ad-skip controls (`head/youtube_automation.py`, [YOUTUBE_AUTOMATION_COMMANDS.md](YOUTUBE_AUTOMATION_COMMANDS.md)) and Google automation ([GOOGLE_AUTOMATION_COMMANDS.md](GOOGLE_AUTOMATION_COMMANDS.md)).
- **Cyber HUD Web Interface**: Flask-powered desktop HUD (`GUI/GUIanimation.py`, `GUI/server.py`, `GUI/bridge.py`).

## Setup

1. **Create and activate a virtual environment**
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**
   Copy `.env.example` to `.env` and add your API keys (never commit `.env`):
   ```bash
   copy .env.example .env
   ```

4. **Run JARVIS**
   ```bash
   python main.py
   ```

5. **Run verification tests**
   ```bash
   python test_academic_voice.py
   ```
