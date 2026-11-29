# GUI/GUIanimation.py
# Holographic Cyber HUD Web Interface Launcher for JARVIS

import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from GUI.bridge import bridge
from GUI.server import app

_server_thread = None
_server_port = 5000
_browser_proc = None
_gui_running = True


def find_free_port(start_port=5000):
    """Finds an available local port starting from start_port."""
    for port in range(start_port, start_port + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(('127.0.0.1', port)) != 0:
                return port
    return start_port


def _start_flask_server(port):
    """Runs the Flask web server in a dedicated background thread."""
    try:
        app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)
    except Exception as e:
        print(f"[HUD Server] Notice: {e}")


def open_hud_browser(url):
    """
    Opens the HUD in Google Chrome's borderless standalone application mode (--app)
    to render as an authentic full-screen Iron Man holographic monitor,
    falling back to system default browser if Chrome is unavailable.
    """
    global _browser_proc
    chrome_paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
    ]

    chrome_bin = None
    for p in chrome_paths:
        if os.path.exists(p):
            chrome_bin = p
            break

    if not chrome_bin:
        chrome_bin = shutil.which("chrome") or shutil.which("google-chrome")

    if chrome_bin:
        try:
            print(f"[HUD] Launching Futuristic Holographic Interface via Chrome App Mode...")
            _browser_proc = subprocess.Popen([
                chrome_bin,
                f"--app={url}",
                "--start-maximized",
                "--disable-extensions",
                "--disable-background-networking"
            ])
            return True
        except Exception as e:
            print(f"[HUD] Chrome app launch notice: {e}, using default browser.")

    # Fallback to default browser
    print(f"[HUD] Opening HUD in default browser at {url}...")
    webbrowser.open(url)
    return True


def show_gui():
    """Brings HUD to front or opens if closed."""
    global _server_port
    url = f"http://127.0.0.1:{_server_port}"
    open_hud_browser(url)


def hide_gui():
    """Minimizes or hides GUI."""
    pass


def is_gui_visible():
    return True


def start_gui(hidden=False):
    """
    Starts the JARVIS Holographic Cyber HUD Web Interface:
    1. Boots up the local telemetry server.
    2. Automatically opens the interactive HUD website in maximized Chrome app mode.
    3. Handles main loop lifecycle.
    """
    global _server_thread, _server_port, _gui_running
    _server_port = find_free_port(5000)
    hud_url = f"http://127.0.0.1:{_server_port}"

    print(f"\n[HUD] ===================================================")
    print(f"[HUD] JARVIS Holographic HUD Server initialized at: {hud_url}")
    print(f"[HUD] ===================================================\n")

    # Start Flask server thread
    _server_thread = threading.Thread(
        target=_start_flask_server,
        args=(_server_port,),
        daemon=True,
        name="JarvisHudServer"
    )
    _server_thread.start()

    # Wait for server socket to accept connections
    time.sleep(0.4)

    # Launch HUD in browser
    if not hidden:
        open_hud_browser(hud_url)

    # Main thread keep-alive loop
    try:
        while _gui_running:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[HUD] Shutting down JARVIS HUD...")
    finally:
        _gui_running = False


if __name__ == "__main__":
    start_gui()
