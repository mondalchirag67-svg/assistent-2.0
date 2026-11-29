

import time
import re
import urllib.parse
import webbrowser
import ctypes
from ctypes import wintypes

try:
    import pyautogui
    import pyperclip
    pyautogui.PAUSE = 0.02
    pyautogui.FAILSAFE = False
    AUTOMATION_AVAILABLE = True
except Exception as e:
    print(f"Warning: Automation modules (pyautogui/pyperclip) not loaded: {e}")
    AUTOMATION_AVAILABLE = False


# Search engine URL templates for known platforms
SEARCH_SITES = {
    "google": ("Google", "https://www.google.com/search?q={query}"),
    "youtube": ("YouTube", "https://www.youtube.com/results?search_query={query}"),
    "wikipedia": ("Wikipedia", "https://en.wikipedia.org/wiki/Special:Search?search={query}"),
    "amazon": ("Amazon", "https://www.amazon.com/s?k={query}"),
    "flipkart": ("Flipkart", "https://www.flipkart.com/search?q={query}"),
    "github": ("GitHub", "https://github.com/search?q={query}"),
    "bing": ("Bing", "https://www.bing.com/search?q={query}"),
    "yahoo": ("Yahoo", "https://search.yahoo.com/search?p={query}"),
    "reddit": ("Reddit", "https://www.reddit.com/search/?q={query}"),
    "twitter": ("Twitter", "https://x.com/search?q={query}"),
    "x": ("X", "https://x.com/search?q={query}"),
    "netflix": ("Netflix", "https://www.netflix.com/search?q={query}"),
    "spotify": ("Spotify", "https://open.spotify.com/search/{query}"),
    "imdb": ("IMDb", "https://www.imdb.com/find/?q={query}"),
}


import os
import subprocess

CHROME_PATHS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
]
CHROME_EXE = None
for p in CHROME_PATHS:
    if os.path.exists(p):
        CHROME_EXE = p
        break

if CHROME_EXE:
    try:
        webbrowser.register('chrome', None, webbrowser.BackgroundBrowser(CHROME_EXE), preferred=True)
    except Exception:
        pass


SUPPORTED_BROWSERS = {"chrome.exe", "msedge.exe", "brave.exe", "firefox.exe"}

def is_real_browser(hwnd):
    """Check if the given HWND belongs to a genuine web browser process."""
    try:
        import win32process
        import psutil
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        p = psutil.Process(pid)
        return p.name().lower() in SUPPORTED_BROWSERS
    except Exception:
        return False

def is_real_chrome(hwnd):
    """Backward compatible check for Chrome."""
    return is_real_browser(hwnd)


def open_url_in_chrome(url):
    """Launches URL directly in Google Chrome in a brand new tab and brings it to front."""
    opened = False
    if CHROME_EXE and os.path.exists(CHROME_EXE):
        try:
            # On Windows, launching Chrome with a URL when Chrome is already running
            # creates a brand-new tab in the active window without modifying existing tabs.
            subprocess.Popen([CHROME_EXE, url])
            opened = True
        except Exception as e:
            print(f"Error launching Chrome: {e}")

    if not opened:
        try:
            webbrowser.open_new_tab(url)
            opened = True
        except Exception as e:
            print(f"webbrowser open_new_tab error: {e}")

    time.sleep(0.4)
    focus_browser_window()
    return opened


# Browser identification substrings in window titles (focus specifically on Chrome)
BROWSER_NAME_KEYWORDS = ["chrome", "google chrome", "edge", "brave", "firefox"]

# Global active browser state
_active_site = None
_active_site_timestamp = 0.0


def is_browser_running():
    """
    Quickly checks if a supported browser is visible on the interactive desktop.
    """
    return find_browser_window() is not None


def find_browser_window():
    """
    Finds and returns the HWND of an open, real web browser window on Windows.
    Prioritizes YouTube window if active, then Chrome, then other browsers.
    """
    try:
        import win32gui
        found_hwnd = None
        yt_hwnd = None

        def win_cb(hwnd, _):
            nonlocal found_hwnd, yt_hwnd
            try:
                if win32gui.IsWindowVisible(hwnd):
                    if is_real_browser(hwnd):
                        title = win32gui.GetWindowText(hwnd).strip()
                        if title:
                            t_lower = title.lower()
                            if " - youtube" in t_lower or t_lower.startswith("youtube"):
                                yt_hwnd = hwnd
                                return False
                            if not found_hwnd:
                                found_hwnd = hwnd
            except Exception:
                pass
            return True

        try:
            win32gui.EnumWindows(win_cb, None)
        except Exception:
            pass

        return yt_hwnd or found_hwnd
    except Exception:
        pass

    return None



def focus_browser_window():
    """
    Brings the running browser window to the foreground and activates it.
    Uses Win32 Alt-key pulse and AttachThreadInput to bypass Windows Foreground Lock.
    """
    hwnd = find_browser_window()
    if not hwnd:
        return None

    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        # 1. Un-minimize if minimized
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

        # 2. Attach thread input to bypass Windows Foreground Lock
        cur_thread = kernel32.GetCurrentThreadId()
        fore_hwnd = user32.GetForegroundWindow()
        fore_thread = user32.GetWindowThreadProcessId(fore_hwnd, None) if fore_hwnd else 0
        target_thread = user32.GetWindowThreadProcessId(hwnd, None)

        if fore_thread and fore_thread != cur_thread:
            user32.AttachThreadInput(cur_thread, fore_thread, True)
        if target_thread and target_thread != cur_thread:
            user32.AttachThreadInput(cur_thread, target_thread, True)

        # Alt key pulse allows SetForegroundWindow across processes
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 2, 0)

        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
        user32.SwitchToThisWindow(hwnd, True)

        if fore_thread and fore_thread != cur_thread:
            user32.AttachThreadInput(cur_thread, fore_thread, False)
        if target_thread and target_thread != cur_thread:
            user32.AttachThreadInput(cur_thread, target_thread, False)

        time.sleep(0.04)
        return hwnd
    except Exception as e:
        print(f"Error focusing browser window: {e}")
        return None



def navigate_browser_tab(url):
    """
    Navigates the currently active browser tab to `url` without opening a new tab.
    If a browser window is running:
      1. Brings browser to foreground.
      2. Presses Ctrl + L to focus the address bar.
      3. Pastes `url` via clipboard and presses Enter.
    If no browser is running:
      Opens `url` using default webbrowser.open().
    """
    if not AUTOMATION_AVAILABLE:
        open_url_in_chrome(url)
        return True

    try:
        browser_hwnd = focus_browser_window()
        if browser_hwnd:
            time.sleep(0.08)
            pyautogui.hotkey("ctrl", "l")
            time.sleep(0.15)
            pyperclip.copy(url)
            time.sleep(0.05)
            pyautogui.hotkey("ctrl", "v")
            time.sleep(0.05)
            pyautogui.press("enter")
            return True
        else:
            # No Chrome window currently open, launch Chrome directly
            open_url_in_chrome(url)
            return True
    except Exception as e:
        print(f"Error in navigate_browser_tab: {e}")
        open_url_in_chrome(url)
        return False


def open_new_browser_tab(url):
    """
    Opens `url` in a brand NEW browser tab (Next Tab).
    Preserves all existing open tabs (e.g. Google, YouTube, etc.).
    """
    return open_url_in_chrome(url)



_site_stack = []


def _normalize_site_name(site):
    if not site:
        return "google"
    s = str(site).lower().strip()
    s = re.sub(r'^https?://', '', s)
    s = re.sub(r'^www\.', '', s)
    s = s.split('/')[0]
    return s.split('.')[0]


def push_site(site):
    """
    Pushes an opened site to the history stack and marks it as active.
    """
    global _site_stack
    s = _normalize_site_name(site)
    if not _site_stack or _site_stack[-1] != s:
        _site_stack.append(s)
    set_active_site(s)


def pop_site(target_site=None):
    """
    Pops a site from the history stack when a tab is closed,
    reverting active site focus to the previous tab in sequence.
    """
    global _site_stack
    if not _site_stack:
        clear_active_site()
        return None

    if target_site:
        s = _normalize_site_name(target_site)
        if _site_stack and _site_stack[-1] == s:
            _site_stack.pop()
        elif s in _site_stack:
            _site_stack.remove(s)
        else:
            _site_stack.pop()
    else:
        _site_stack.pop()

    if _site_stack:
        new_active = _site_stack[-1]
        set_active_site(new_active)
        return new_active
    else:
        clear_active_site()
        return None


def get_current_site():
    """
    Returns the currently active site from the top of the tab sequence.
    """
    global _site_stack
    if _site_stack:
        return _site_stack[-1]
    return get_active_site()



def close_current_tab(target_site=None):
    """
    Closes the active tab in the browser using Ctrl + W and updates the site sequence.
    """
    pop_site(target_site)
    if not AUTOMATION_AVAILABLE:
        return False
    try:
        browser_hwnd = focus_browser_window()
        if browser_hwnd:
            time.sleep(0.04)
            pyautogui.hotkey("ctrl", "w")
            return True
    except Exception as e:
        print(f"Error closing tab: {e}")
    return False


def close_browser_window():
    """
    Closes the entire browser application window.
    """
    global _site_stack
    _site_stack.clear()
    clear_active_site()
    if not AUTOMATION_AVAILABLE:
        return False
    try:
        browser_hwnd = focus_browser_window()
        if browser_hwnd:
            time.sleep(0.04)
            pyautogui.hotkey("alt", "f4")
            return True
    except Exception as e:
        print(f"Error closing browser: {e}")
    return False



def set_active_site(site):
    """
    Records the website currently open in the browser.
    """
    global _active_site, _active_site_timestamp
    if site:
        s = str(site).lower().strip()
        s = re.sub(r'^https?://', '', s)
        s = re.sub(r'^www\.', '', s)
        s = s.split('/')[0]
        s = s.split('.')[0]
        _active_site = s
        _active_site_timestamp = time.time()
    else:
        _active_site = None
        _active_site_timestamp = 0.0


def get_active_site(max_age_seconds=300):
    """
    Returns the currently active site if a browser is running and the context is still fresh.
    """
    global _active_site, _active_site_timestamp
    if _active_site:
        if is_browser_running():
            if (time.time() - _active_site_timestamp) <= max_age_seconds:
                return _active_site
        else:
            _active_site = None
    return None


def clear_active_site():
    """
    Clears the recorded active site.
    """
    global _active_site, _active_site_timestamp
    _active_site = None
    _active_site_timestamp = 0.0


def clean_search_query(raw_query):
    """
    Cleans leading articles or conversational phrases from search terms.
    e.g. 'a cat' -> 'cat', 'for a python' -> 'python', 'about dogs' -> 'dogs'
    """
    if not raw_query:
        return ""
    q = raw_query.strip(' ,.!?')
    # Strip leading prepositions/articles: "for a", "about a", "a", "an", "the"
    q = re.sub(r'^(?:for\s+|about\s+)?(?:a|an|the)\s+', '', q, flags=re.IGNORECASE)
    q = re.sub(r'^(?:for|about)\s+', '', q, flags=re.IGNORECASE).strip(' ,.!?')
    return q or raw_query.strip(' ,.!?')


def get_search_url(site, query):
    """
    Builds the search URL for a given site and query.
    Returns (site_display_name, full_search_url).
    """
    s = site.lower().strip() if site else "google"
    s = re.sub(r'^https?://', '', s)
    s = re.sub(r'^www\.', '', s)
    s = s.split('/')[0]
    base_site = s.split('.')[0]

    cleaned_q = clean_search_query(query)
    encoded_q = urllib.parse.quote(cleaned_q)

    if base_site in SEARCH_SITES:
        display_name, template = SEARCH_SITES[base_site]
        return display_name, template.format(query=encoded_q)

    # For any domain with an extension (e.g. 'cnn.com', 'reddit.com')
    if '.' in s:
        return s.capitalize(), f"https://www.google.com/search?q=site%3A{s}+{encoded_q}"

    return "Google", f"https://www.google.com/search?q={encoded_q}"


WEB_APP_URLS = {
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "amazon": "https://www.amazon.com",
    "netflix": "https://www.netflix.com",
    "whatsapp": "https://web.whatsapp.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "twitter": "https://www.x.com",
    "x": "https://www.x.com",
    "reddit": "https://www.reddit.com",
    "wikipedia": "https://www.wikipedia.org",
    "github": "https://www.github.com",
    "gmail": "https://mail.google.com",
    "chatgpt": "https://chatgpt.com",
    "spotify": "https://open.spotify.com",
    "flipkart": "https://www.flipkart.com",
    "linkedin": "https://www.linkedin.com",
}


def open_site(site):
    """
    Opens a website or web application in a brand NEW browser tab (Next Tab).
    Preserves all existing open tabs (e.g. Google, YouTube, etc.).
    """
    site_clean = site.lower().strip()
    site_clean = re.sub(r'^open\s+(?:the\s+)?', '', site_clean).strip()
    site_clean = re.split(r'\s+(?:and|then)\s+', site_clean, maxsplit=1)[0]
    site_clean = re.sub(r'\b(?:in\s+)?(?:other|another|new|next)\s+tab\b', '', site_clean).strip()
    site_clean = re.sub(r'\s+(?:website|site|app|application)\s*$', '', site_clean).strip()

    if not site_clean:
        site_clean = "google"

    if site_clean in WEB_APP_URLS:
        url = WEB_APP_URLS[site_clean]
    elif "." not in site_clean:
        url = f"https://www.{site_clean}.com"
    else:
        url = f"https://{site_clean}"

    push_site(site_clean)
    open_new_browser_tab(url)
    return site_clean, url


def open_search(site, query):
    """
    Executes a search query on the given site inside the currently active tab.
    Does NOT open a new tab.
    """
    site_name = site or get_current_site() or "google"
    display_name, search_url = get_search_url(site_name, query)
    set_active_site(site_name)
    navigate_browser_tab(search_url)
    cleaned_q = clean_search_query(query)
    if "google" in site_name.lower():
        try:
            from head.google_automation import set_last_google_query
            set_last_google_query(cleaned_q)
        except Exception:
            pass
    return display_name, cleaned_q
