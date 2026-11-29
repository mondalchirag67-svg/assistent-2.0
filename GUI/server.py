import datetime
import os
import shutil
import subprocess
import sys
import webbrowser
from flask import Flask, render_template, jsonify, request
from GUI.bridge import bridge

app = Flask(
    __name__,
    template_folder=os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates"),
    static_folder=os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
)

# Disable verbose request logging in console
import logging
log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)
app.logger.disabled = True


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/telemetry", methods=["GET"])
def api_telemetry():
    return jsonify(bridge.get_telemetry())


@app.route("/api/weather", methods=["GET", "POST"])
def api_weather():
    city = request.args.get("city")
    lat = request.args.get("lat")
    lon = request.args.get("lon")
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        city = data.get("city", city)
        lat = data.get("lat", lat)
        lon = data.get("lon", lon)
    try:
        lat = float(lat) if lat is not None else None
        lon = float(lon) if lon is not None else None
    except Exception:
        lat, lon = None, None

    weather = bridge.get_weather(city=city, lat=lat, lon=lon)
    return jsonify(weather or {})


@app.route("/api/command", methods=["POST"])
def api_command():
    data = request.get_json(silent=True) or {}
    cmd = data.get("command", "").strip()
    if cmd:
        success = bridge.submit_command(cmd)
        return jsonify({"status": "ok", "command": cmd, "queued": success})
    return jsonify({"status": "error", "message": "Empty command"}), 400


@app.route("/api/mic", methods=["GET", "POST"])
def api_mic():
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        if data.get("action") == "toggle" or "enabled" not in data:
            new_state = not bridge.mic_enabled
        else:
            new_state = bool(data.get("enabled"))
        enabled = bridge.set_mic_enabled(new_state)
        return jsonify({"status": "ok", "mic_enabled": enabled, "state": bridge.state})
    return jsonify({"mic_enabled": bridge.mic_enabled, "state": bridge.state})


@app.route("/api/clear_logs", methods=["POST"])
def api_clear_logs():
    bridge.clear_logs()
    return jsonify({"status": "ok"})


@app.route("/api/language", methods=["GET", "POST"])
def api_language():
    try:
        from head.language_manager import get_speaking_language, set_speaking_language
        if request.method == "POST":
            data = request.get_json(silent=True) or {}
            lang = (data.get("lang") or "en").strip().lower()
            set_speaking_language(lang, locked=(lang != "en"))
            return jsonify({"status": "ok", "lang": get_speaking_language()})
        return jsonify({"lang": get_speaking_language()})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/launch_app", methods=["POST"])
def api_launch_app():
    data = request.get_json(silent=True) or {}
    app_name = data.get("app", "").lower().strip()
    action = data.get("action", "open").lower().strip()

    try:
        if app_name == "exam_mode":
            bridge.submit_command("exam mode on")
            return jsonify({"status": "triggered", "command": "exam mode on"})

        if app_name == "sleep":
            bridge.submit_command("go to sleep")
            return jsonify({"status": "triggered", "command": "go to sleep"})

        if app_name == "screenshot":
            shot_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Projects", "Screenshots")
            os.makedirs(shot_dir, exist_ok=True)
            shot_path = os.path.join(shot_dir, f"screenshot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
            from PIL import ImageGrab
            img = ImageGrab.grab()
            img.save(shot_path)
            bridge.set_jarvis_speech(f"Screenshot captured and saved to {os.path.basename(shot_path)}.", is_speaking=False)
            return jsonify({"status": "ok", "message": f"Saved {shot_path}", "path": shot_path})

        from head.app_manager import open_target, close_target
        if action == "close":
            success, msg = close_target(app_name)
        else:
            success, msg = open_target(app_name)

        return jsonify({"status": "ok" if success else "error", "message": msg, "app": app_name})

    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


def run_server(port=5000):
    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    run_server()
