# head/app_manager.py
# Unified Application & Website Controller for Opening and Closing Anything in JARVIS

import os
import re
import shutil
import subprocess
import time
import psutil

# Registered application definitions with paths, process names, and voice aliases
APP_REGISTRY = {
    "notepad": {
        "display_name": "Notepad",
        "aliases": ["notepad", "note pad", "notes", "text editor"],
        "proc_names": ["notepad.exe"],
        "launch": lambda: subprocess.Popen(["notepad.exe"])
    },
    "calculator": {
        "display_name": "Calculator",
        "aliases": ["calculator", "calc"],
        "proc_names": ["calc.exe", "CalculatorApp.exe", "Calculator.exe"],
        "launch": lambda: subprocess.Popen(["calc.exe"])
    },
    "vscode": {
        "display_name": "Visual Studio Code",
        "aliases": [
            "vs code", "vscode", "v s code", "v.s. code", "vs studio code",
            "visual studio code", "visual studio", "bs code", "code editor", "code"
        ],
        "proc_names": ["Code.exe", "code.exe"],
        "launch": lambda: _launch_vscode()
    },
    "chrome": {
        "display_name": "Google Chrome",
        "aliases": ["chrome", "google chrome", "google"],
        "proc_names": ["chrome.exe"],
        "launch": lambda: _launch_chrome()
    },
    "vlc": {
        "display_name": "VLC Media Player",
        "aliases": ["vlc", "vlc player", "vlc media player"],
        "proc_names": ["vlc.exe"],
        "launch": lambda: _launch_vlc()
    },
    "spotify": {
        "display_name": "Spotify",
        "aliases": ["spotify", "spotify music", "music app"],
        "proc_names": ["Spotify.exe", "spotify.exe"],
        "launch": lambda: _launch_spotify()
    },
    "paint": {
        "display_name": "Paint",
        "aliases": ["paint", "ms paint", "mspaint"],
        "proc_names": ["mspaint.exe", "Paint.exe", "mspaint"],
        "launch": lambda: subprocess.Popen(["start", "mspaint"], shell=True)
    },
    "word": {
        "display_name": "Microsoft Word",
        "aliases": ["word", "ms word", "winword", "microsoft word"],
        "proc_names": ["WINWORD.EXE", "winword.exe"],
        "launch": lambda: subprocess.Popen(["winword.exe"], shell=True)
    },
    "excel": {
        "display_name": "Microsoft Excel",
        "aliases": ["excel", "ms excel", "microsoft excel"],
        "proc_names": ["EXCEL.EXE", "excel.exe"],
        "launch": lambda: subprocess.Popen(["excel.exe"], shell=True)
    },
    "powerpoint": {
        "display_name": "PowerPoint",
        "aliases": ["powerpoint", "ppt", "ms powerpoint", "power point"],
        "proc_names": ["POWERPNT.EXE", "powerpnt.exe"],
        "launch": lambda: subprocess.Popen(["powerpnt.exe"], shell=True)
    },
    "terminal": {
        "display_name": "PowerShell Console",
        "aliases": ["terminal", "powershell", "cmd", "command prompt", "console"],
        "proc_names": ["powershell.exe", "cmd.exe", "WindowsTerminal.exe"],
        "launch": lambda: subprocess.Popen(["start", "powershell"], shell=True)
    },
    "taskmanager": {
        "display_name": "Task Manager",
        "aliases": ["task manager", "taskmanager", "taskmgr"],
        "proc_names": ["Taskmgr.exe", "taskmgr.exe"],
        "launch": lambda: subprocess.Popen(["taskmgr.exe"])
    },
    "explorer": {
        "display_name": "File Explorer",
        "aliases": ["explorer", "file explorer", "files", "my files", "my computer"],
        "proc_names": ["explorer.exe"],
        "launch": lambda: subprocess.Popen(["explorer.exe"])
    },
    "edge": {
        "display_name": "Microsoft Edge",
        "aliases": ["edge", "microsoft edge", "ms edge"],
        "proc_names": ["msedge.exe"],
        "launch": lambda: subprocess.Popen(["msedge.exe"])
    },
    "settings": {
        "display_name": "Windows Settings",
        "aliases": ["settings", "windows settings", "system settings"],
        "proc_names": ["SystemSettings.exe"],
        "launch": lambda: subprocess.Popen(["start", "ms-settings:"], shell=True)
    },
    "camera": {
        "display_name": "Camera",
        "aliases": ["camera", "webcam"],
        "proc_names": ["WindowsCamera.exe"],
        "launch": lambda: subprocess.Popen(["start", "microsoft.windows.camera:"], shell=True)
    }
}


def _launch_vscode():
    creation = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    paths = [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
        r"C:\Program Files\Microsoft VS Code\Code.exe",
        r"C:\Program Files (x86)\Microsoft VS Code\Code.exe",
    ]
    for p in paths:
        if os.path.exists(p):
            return subprocess.Popen([p], creationflags=creation)
    which_code = shutil.which("code")
    if which_code:
        candidate_exe = os.path.abspath(os.path.join(os.path.dirname(which_code), "..", "Code.exe"))
        if os.path.exists(candidate_exe):
            return subprocess.Popen([candidate_exe], creationflags=creation)
        if which_code.lower().endswith((".cmd", ".bat")):
            return subprocess.Popen(["cmd", "/c", which_code], creationflags=creation)
        return subprocess.Popen([which_code], creationflags=creation)
    return subprocess.Popen(["start", "", "code"], shell=True)


def _launch_chrome():
    paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
    ]
    for p in paths:
        if os.path.exists(p):
            return subprocess.Popen([p])
    which_chrome = shutil.which("chrome") or shutil.which("google-chrome")
    if which_chrome:
        return subprocess.Popen([which_chrome])
    return subprocess.Popen(["start", "chrome"], shell=True)


def _launch_vlc():
    paths = [
        r"C:\Program Files\VideoLAN\VLC\vlc.exe",
        r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe"
    ]
    for p in paths:
        if os.path.exists(p):
            return subprocess.Popen([p])
    which_vlc = shutil.which("vlc")
    if which_vlc:
        return subprocess.Popen([which_vlc])
    return subprocess.Popen(["start", "vlc"], shell=True)


def _launch_spotify():
    path = os.path.expandvars(r"%APPDATA%\Spotify\Spotify.exe")
    if os.path.exists(path):
        return subprocess.Popen([path])
    try:
        import webbrowser
        webbrowser.open("https://open.spotify.com")
        return True
    except Exception:
        return False


def find_app_entry(target_text):
    """Finds matching app definition by key or voice alias."""
    target_clean = target_text.lower().strip()
    for app_key, app_info in APP_REGISTRY.items():
        if target_clean == app_key or target_clean in app_info["aliases"]:
            return app_key, app_info
        for alias in app_info["aliases"]:
            if alias in target_clean or target_clean in alias:
                return app_key, app_info
    return None, None


def open_target(target_name):
    """
    Opens an application, website, or browser tool.
    Returns (True, message) on success.
    """
    if not target_name or not target_name.strip():
        return False, "Target not specified"

    t = target_name.lower().strip()

    # 1. Check registered applications
    app_key, app_info = find_app_entry(t)
    if app_info and app_key != "chrome":  # Chrome handled specially if website requested
        try:
            app_info["launch"]()
            return True, f"Opening {app_info['display_name']}"
        except Exception as e:
            print(f"[AppManager] Open error for {app_key}: {e}")

    # 1.5 Check project folder shortcuts
    if t in ["folder", "projects", "projects folder", "project folder", "my projects"]:
        proj_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Projects")
        os.makedirs(proj_dir, exist_ok=True)
        subprocess.Popen(["explorer", proj_dir])
        return True, "Opening Projects folder"

    # 2. Check YouTube
    if "youtube" in t:
        try:
            from head.youtube_automation import open_youtube
            open_youtube()
            return True, "Opening YouTube"
        except Exception:
            pass

    # 3. Check Google Chrome specifically
    if t in ["chrome", "google chrome"]:
        _launch_chrome()
        return True, "Opening Google Chrome"

    # 4. Open website / browser tab
    try:
        from head.browser_controller import open_site
        site_name = t
        for noise in ["in other tab", "in another tab", "in new tab", "other tab", "new tab"]:
            site_name = site_name.replace(noise, "").strip()
        open_site(site_name if site_name else "google")
        return True, f"Opening {site_name.capitalize() if site_name else 'new tab'}"
    except Exception as e:
        print(f"[AppManager] Website open notice: {e}")

    # 5. Generic executable / command fallback
    try:
        subprocess.Popen([f"{t}.exe"], shell=True)
        return True, f"Opening {t.capitalize()}"
    except Exception:
        pass

    return False, f"Could not open {target_name}"


def close_target(target_name):
    """
    Closes an application, website tab, or browser window.
    Terminates processes via psutil/taskkill or closes browser tabs.
    Returns (True, message) on success.
    """
    if not target_name or not target_name.strip():
        return False, "Target not specified"

    t = target_name.lower().strip()

    # 1. Browser tab / browser window shortcuts
    if t in ["tab", "this tab", "current tab", "active tab", "page", "this page"]:
        try:
            from head.browser_controller import close_current_tab
            close_current_tab()
            return True, "Closed tab"
        except Exception:
            pass

    if t in ["browser", "all tabs", "browser window", "internet"]:
        try:
            from head.browser_controller import close_browser_window
            close_browser_window()
            return True, "Closed browser"
        except Exception:
            pass

    # 2. YouTube specifically
    if "youtube" in t:
        try:
            from head.browser_controller import close_current_tab
            close_current_tab("youtube")
            return True, "Closed YouTube tab"
        except Exception:
            pass

    # 3. Check registered desktop applications
    app_key, app_info = find_app_entry(t)
    if app_info:
        killed_any = False
        proc_names = [p.lower() for p in app_info["proc_names"]]

        # Method A: psutil termination
        try:
            for p in psutil.process_iter(['pid', 'name']):
                try:
                    p_name = (p.info.get('name') or '').lower()
                    if p_name in proc_names or any(p_name.startswith(base.replace('.exe', '')) for base in proc_names):
                        p.terminate()
                        killed_any = True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except Exception as e:
            print(f"[AppManager] psutil terminate error: {e}")

        # Method B: taskkill fallback
        for proc in app_info["proc_names"]:
            try:
                subprocess.run(["taskkill", "/F", "/IM", proc], capture_output=True, check=False, timeout=1.5)
                killed_any = True
            except Exception:
                pass

        return True, f"Closed {app_info['display_name']}"

    # 4. Check if target is a website tab (e.g. "close google", "close facebook", "close amazon")
    known_sites = [
        "google", "facebook", "instagram", "twitter", "x", "reddit",
        "github", "amazon", "netflix", "wikipedia", "spotify", "linkedin"
    ]
    for s in known_sites:
        if s in t:
            try:
                from head.browser_controller import close_current_tab
                close_current_tab(s)
                return True, f"Closed {s.capitalize()} tab"
            except Exception:
                pass

    # 5. Check if target matches any currently running desktop process
    killed_processes = []
    try:
        clean_target = t.replace(".exe", "").strip()
        for p in psutil.process_iter(['pid', 'name']):
            try:
                p_name = (p.info.get('name') or '').lower()
                if clean_target in p_name and p_name not in ["python.exe", "pythonw.exe", "code.exe", "chrome.exe"]:
                    p.terminate()
                    killed_processes.append(p_name)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
    except Exception:
        pass

    if killed_processes:
        return True, f"Closed {t.capitalize()}"

    # 6. Fallback: try closing active tab with target
    try:
        from head.browser_controller import close_current_tab
        close_current_tab(t)
        return True, f"Closed {t.capitalize()} tab"
    except Exception:
        pass

    return True, f"Closed {t.capitalize()}"


def handle_open_or_close_command(cmd_text, lang="en"):
    """
    Detects if command is an OPEN or CLOSE command.
    Returns (handled, message) or (False, None).
    """
    from head.TexttoSpeech import speak
    from head.language_manager import translate_response

    c = cmd_text.lower().strip()
    # Strip polite / STT wake prefixes so "please open vs code" or "jervis open vs code" works
    c = re.sub(r"^(?:hey\s+|hello\s+|hi\s+|ok\s+|okay\s+)?(?:jarvis|jervis|javis|jarvish|jarves)[\s,]*", "", c).strip()
    c = re.sub(r"^(?:please|can\s+you|could\s+you|would\s+you|kindly|just)\s+", "", c).strip()

    # Handle reversed app phrasing e.g. "vs code open" / "notepad close"
    if c.endswith(" open") and len(c) > 5:
        c = "open " + c[:-5].strip()
    elif c.endswith(" close") and len(c) > 6:
        c = "close " + c[:-6].strip()

    # Prefixes for closing
    close_prefixes = [
        "close ", "exit ", "quit ", "stop ", "terminate ", "kill ",
        "shut down ", "shut "
    ]

    # Exclusions for full system shutdown / assistant control
    system_exit_commands = [
        "exit", "quit", "bye", "goodbye", "good bye", "shut down jarvis",
        "stop jarvis", "exit jarvis", "quit jarvis", "terminate jarvis",
        "stop listening", "go to sleep", "sleep"
    ]

    if c in system_exit_commands:
        return False, None

    # Check CLOSE commands
    for pfx in close_prefixes:
        if c.startswith(pfx):
            target = c[len(pfx):].strip()
            # Ignore empty or self-referential
            if not target or target in ["jarvis", "system", "listening", "speech"]:
                continue
            success, msg = close_target(target)
            translated = translate_response(msg, lang)
            speak(translated, lang=lang)
            return True, msg

    # Check OPEN commands
    open_prefixes = ["open ", "launch ", "start ", "run "]
    for pfx in open_prefixes:
        if c.startswith(pfx):
            target = c[len(pfx):].strip()
            if not target or target in ["jarvis", "system", "listening"]:
                continue
            # Special case: don't intercept search or questions
            if target.startswith("search ") or target.startswith("google for "):
                continue
            success, msg = open_target(target)
            translated = translate_response(msg, lang)
            speak(translated, lang=lang)
            return True, msg

    return False, None
