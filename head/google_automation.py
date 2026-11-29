# google_automation.py
# Advanced Google search automation: category switching (Images, Videos, News, Shopping, All),
# image thumbnail opening, image downloading, and page scrolling / autoscrolling.

import time
import os
import re
import threading
import urllib.request
import urllib.parse
import json
import datetime
import logging

try:
    import pyautogui
    import pyperclip
    AUTOMATION_AVAILABLE = True
except Exception as e:
    print(f"Warning: pyautogui/pyperclip not available in google_automation: {e}")
    AUTOMATION_AVAILABLE = False

try:
    from head.browser_controller import (
        navigate_browser_tab,
        focus_browser_window,
        is_browser_running,
        clean_search_query,
        get_current_site,
        set_active_site,
    )
except Exception:
    from browser_controller import (
        navigate_browser_tab,
        focus_browser_window,
        is_browser_running,
        clean_search_query,
        get_current_site,
        set_active_site,
    )

logger = logging.getLogger(__name__)

# State tracking for Google search
_last_google_query = ""
_current_category = "all"
_last_downloaded_image_path = None
_autoscroll_active = False
_autoscroll_thread = None


def extract_query_from_active_window():
    """
    Extracts search query from Chrome's window title in real-time.
    e.g. 'German shepherd - Google Search - Google Chrome' -> 'German shepherd'
    e.g. 'cat - Google Images - Google Chrome' -> 'cat'
    """
    try:
        import win32gui
        try:
            from head.browser_controller import find_browser_window
        except Exception:
            from browser_controller import find_browser_window
        hwnd = find_browser_window()
        if hwnd:
            title = win32gui.GetWindowText(hwnd).strip()
            # Check pattern: "<query> - Google..."
            match = re.search(r'^(.*?)\s*-\s*Google(?:\s+(?:Search|Images|Chrome))?', title, flags=re.IGNORECASE)
            if match:
                candidate = match.group(1).strip()
                if candidate and candidate.lower() not in ["google", "new tab", "about:blank", "chrome"]:
                    return candidate
            if " - Google" in title:
                parts = re.split(r'\s+-\s+Google\b', title, flags=re.IGNORECASE)
                if parts and parts[0].strip():
                    extracted = parts[0].strip()
                    if extracted.lower() not in ["google", "new tab", "about:blank", "chrome"]:
                        return extracted
    except Exception:
        pass
    return ""


def get_current_search_query():
    """
    Retrieves the active Google search query in real time.
    Always checks active window title first so switching topics (e.g. dog -> cat) is immediate.
    """
    global _last_google_query
    extracted = extract_query_from_active_window()
    if extracted:
        _last_google_query = extracted
        return extracted
    return _last_google_query or "general"


def get_last_google_query():
    return get_current_search_query()


def set_last_google_query(query):
    global _last_google_query
    if query:
        _last_google_query = clean_search_query(query)


def get_last_downloaded_image():
    global _last_downloaded_image_path
    return _last_downloaded_image_path


def switch_category(category, query=None):
    """
    Switches Google search category in the currently active tab:
    Categories: 'images', 'videos', 'news', 'shopping', 'all', 'short videos', 'maps', 'books', 'finance'
    """
    global _current_category, _last_google_query
    try:
        from head.TexttoSpeech import speak
    except Exception:
        from TexttoSpeech import speak

    target_query = clean_search_query(query) if query else ""
    if not target_query:
        extracted = extract_query_from_active_window()
        if extracted:
            target_query = extracted
            _last_google_query = extracted
    if not target_query and _last_google_query:
        target_query = _last_google_query
    if not target_query:
        target_query = "trending"

    encoded = urllib.parse.quote(target_query)
    cat_lower = category.lower().strip()
    _current_category = cat_lower

    if "image" in cat_lower:
        url = f"https://www.google.com/search?q={encoded}&udm=2"
        display_name = "Images"
    elif "short" in cat_lower:
        url = f"https://www.google.com/search?q={encoded}+short+videos&tbm=vid"
        display_name = "Short videos"
    elif "video" in cat_lower:
        url = f"https://www.google.com/search?q={encoded}&tbm=vid"
        display_name = "Videos"
    elif "news" in cat_lower:
        url = f"https://www.google.com/search?q={encoded}&tbm=nws"
        display_name = "News"
    elif "shop" in cat_lower:
        url = f"https://www.google.com/search?q={encoded}&tbm=shop"
        display_name = "Shopping"
    elif "map" in cat_lower:
        url = f"https://www.google.com/maps/search/{encoded}"
        display_name = "Maps"
    elif "book" in cat_lower:
        url = f"https://www.google.com/search?q={encoded}&tbm=bks"
        display_name = "Books"
    elif "finance" in cat_lower:
        url = f"https://www.google.com/finance/quote/{encoded}"
        display_name = "Finance"
    elif "ai" in cat_lower:
        url = f"https://www.google.com/search?q={encoded}"
        display_name = "AI Mode"
    else:
        url = f"https://www.google.com/search?q={encoded}"
        display_name = "All results"

    speak(f"Switching to {display_name} for {target_query}")
    set_active_site("google")
    navigate_browser_tab(url)
    return display_name, url


def open_first_image(index=1, ask_confirmation=True):
    """
    Clicks an image thumbnail on Google Images to view the enlarged preview panel.
    If the current tab is not on Google Images, it automatically navigates to Images first.
    Supports index 1..8 for clicking specific thumbnails.
    """
    global _current_category, _last_google_query
    try:
        from head.TexttoSpeech import speak
    except Exception:
        from TexttoSpeech import speak

    if not AUTOMATION_AVAILABLE:
        speak("Automation modules are not available")
        return False

    try:
        # Check active window title to see if already on Images or extract query
        extracted_q = extract_query_from_active_window()
        if extracted_q:
            _last_google_query = extracted_q

        # If not currently on Images tab, switch to Images first!
        if _current_category != "images":
            switch_category("images")
            time.sleep(1.2)

        browser_hwnd = focus_browser_window()
        if not browser_hwnd:
            speak("Browser is not currently active")
            return False

        time.sleep(0.2)
        w, h = pyautogui.size()

        # Defocus address bar or popups
        pyautogui.press("escape")
        time.sleep(0.05)

        # Precise position of image thumbnails on Google Images grid (Row 1 at Y ~ 44%, Col 1 at X ~ 16%)
        # In Google Images with filter pills row (1920x1080):
        # Header + search + category tabs + filter pills reach down to Y ~ 350-360px.
        # Row 1 thumbnail center is at Y ~ 44% (475px on 1080p).
        # Row 2 thumbnail center is at Y ~ 69% (745px on 1080p).
        # Columns start at X ~ 16% (307px), column pitch is ~16.7% (320px).
        idx_bounded = max(1, min(8, index))
        col = (idx_bounded - 1) % 4
        row = (idx_bounded - 1) // 4
        click_x = int(w * (0.16 + col * 0.167))
        click_y = int(h * (0.44 + row * 0.25))

        target_query = _last_google_query or "searched"
        ordinal_names = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth", 7: "seventh", 8: "eighth"}
        img_label = ordinal_names.get(idx_bounded, f"number {idx_bounded}")

        pyautogui.moveTo(click_x, click_y, duration=0.2)
        time.sleep(0.05)
        pyautogui.click(click_x, click_y)

        if ask_confirmation:
            speak(f"Opening {img_label} {target_query} image. Is this result ok, or what you wanted?")
            try:
                import main
                main.awaiting_feedback = True
            except Exception:
                pass
        return True
    except Exception as e:
        print(f"Error opening image: {e}")
        speak("I could not open the image")
        return False


def open_search_result(index=1):
    """
    Clicks and opens a Google search result (web text link) on the current search page.
    Index 1 corresponds to the 1st search result, 2 to the 2nd, etc.
    """
    try:
        from head.TexttoSpeech import speak
    except Exception:
        from TexttoSpeech import speak

    if not AUTOMATION_AVAILABLE:
        speak("Automation modules are not available")
        return False

    try:
        browser_hwnd = focus_browser_window()
        if not browser_hwnd:
            speak("Browser is not currently active")
            return False

        time.sleep(0.2)
        w, h = pyautogui.size()

        # Defocus address bar or popups
        pyautogui.press("escape")
        time.sleep(0.05)

        # Approximate Y position for Google search results text headlines:
        # Result 1 is typically around Y ~ 280-320px (~0.28-0.30 of 1080)
        # Each subsequent result is spaced by ~135-155px (~0.135 of 1080)
        idx_bounded = max(1, min(6, index))
        click_x = int(w * 0.25)
        click_y = int(h * (0.28 + (idx_bounded - 1) * 0.135))

        label = f"search result {index}" if index > 1 else "first search result"
        speak(f"Opening {label}. Is this result ok, or what you wanted?")
        try:
            import main
            main.awaiting_feedback = True
        except Exception:
            pass

        pyautogui.moveTo(click_x, click_y, duration=0.2)
        time.sleep(0.05)
        pyautogui.click(click_x, click_y)
        return True
    except Exception as e:
        print(f"Error opening search result: {e}")
        speak("I could not open the result")
        return False


def next_image():
    """
    Navigates to the next image on Google Images preview by pressing Right Arrow.
    """
    if not AUTOMATION_AVAILABLE:
        return False
    try:
        focus_browser_window()
        time.sleep(0.1)
        pyautogui.press("right")
        return True
    except Exception as e:
        print(f"Error navigating to next image: {e}")
        return False


def previous_image():
    """
    Navigates to the previous image on Google Images preview by pressing Left Arrow.
    """
    if not AUTOMATION_AVAILABLE:
        return False
    try:
        focus_browser_window()
        time.sleep(0.1)
        pyautogui.press("left")
        return True
    except Exception as e:
        print(f"Error navigating to previous image: {e}")
        return False


def close_image_preview():
    """
    Closes the enlarged image preview modal on Google Images (by pressing Escape).
    """
    try:
        from head.TexttoSpeech import speak
    except Exception:
        from TexttoSpeech import speak

    if not AUTOMATION_AVAILABLE:
        return False
    try:
        browser_hwnd = focus_browser_window()
        if browser_hwnd:
            time.sleep(0.1)
            pyautogui.press("escape")
            speak("Closing image preview")
            return True
    except Exception as e:
        print(f"Error closing image preview: {e}")
    return False


def _fetch_direct_image_url(query):
    """
    Fetches a high-resolution image URL for `query` using:
    1. Wikipedia PageImages API
    2. Wikimedia Commons search API
    """
    # 1. Wikipedia PageImages
    try:
        url = f"https://en.wikipedia.org/w/api.php?action=query&generator=search&gsrsearch={urllib.parse.quote(query)}&gsrlimit=1&prop=pageimages&piprop=original&format=json"
        req = urllib.request.Request(url, headers={"User-Agent": "JarvisAssistant/1.0"})
        with urllib.request.urlopen(req, timeout=5) as res:
            data = json.loads(res.read().decode("utf-8"))
            pages = data.get("query", {}).get("pages", {})
            for pid, page in pages.items():
                if "original" in page:
                    return page["original"]["source"]
    except Exception as e:
        logger.debug(f"Direct wiki image fetch failed: {e}")

    # 2. Wikimedia Commons
    try:
        url = f"https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrsearch={urllib.parse.quote(query)}&gsrnamespace=6&prop=imageinfo&iiprop=url&gsrlimit=3&format=json"
        req = urllib.request.Request(url, headers={"User-Agent": "JarvisAssistant/1.0"})
        with urllib.request.urlopen(req, timeout=5) as res:
            data = json.loads(res.read().decode("utf-8"))
            pages = data.get("query", {}).get("pages", {})
            for pid, page in pages.items():
                imageinfo = page.get("imageinfo", [])
                if imageinfo and "url" in imageinfo[0]:
                    return imageinfo[0]["url"]
    except Exception as e:
        logger.debug(f"Wikimedia Commons image fetch failed: {e}")

    return None


def download_image(query=None, index=1):
    """
    Downloads an image for the current search query or active browser view and saves it directly to Downloads.
    Prioritizes real-time active Chrome window query (e.g. 'German shepherd', 'cat').
    Announces the topic before downloading and asks satisfaction confirmation after downloading.
    """
    global _last_downloaded_image_path, _last_google_query
    try:
        from head.TexttoSpeech import speak
    except Exception:
        from TexttoSpeech import speak

    target_query = clean_search_query(query) if query else ""
    if not target_query:
        extracted = extract_query_from_active_window()
        if extracted:
            target_query = extracted
            _last_google_query = extracted
    if not target_query and _last_google_query:
        target_query = _last_google_query

    if not target_query:
        speak("Which picture would you like me to download? Please tell me the search topic.")
        return False

    _last_google_query = target_query

    # Open thumbnail in browser if on images tab so the user sees the preview
    if index and index > 0 and _current_category == "images":
        try:
            open_first_image(index=index, ask_confirmation=False)
            time.sleep(0.4)
        except Exception:
            pass

    # Pre-download announcement as requested
    speak(f"Downloading the {target_query} picture to your Downloads folder.")

    downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
    os.makedirs(downloads_dir, exist_ok=True)

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_q = re.sub(r'[^a-zA-Z0-9_\-]', '_', target_query)[:25]
    dest_path = os.path.join(downloads_dir, f"{safe_q}_{timestamp}.jpg")

    downloaded = False

    # Method 1: Fetch and save original high-res image directly for target_query via Wikimedia/Wikipedia APIs
    img_url = _fetch_direct_image_url(target_query)
    if img_url:
        try:
            req = urllib.request.Request(img_url, headers={"User-Agent": "JarvisAssistant/1.0"})
            with urllib.request.urlopen(req, timeout=8) as response, open(dest_path, "wb") as out_file:
                out_file.write(response.read())
            downloaded = True
            _last_downloaded_image_path = dest_path
            logger.info(f"Direct image downloaded successfully to {dest_path}")
        except Exception as e:
            logger.error(f"Error writing direct image: {e}")

    # Method 2: Browser context menu "Save Image As" on the active window if direct fetch did not succeed
    if not downloaded and AUTOMATION_AVAILABLE:
        try:
            browser_hwnd = focus_browser_window()
            if browser_hwnd:
                time.sleep(0.2)
                w, h = pyautogui.size()
                # Right click on the enlarged image preview panel or top thumbnail
                preview_x = int(w * 0.68)
                preview_y = int(h * 0.45)
                pyautogui.rightClick(preview_x, preview_y)
                time.sleep(0.3)
                # Press 'v' (Save image as shortcut in Chrome/Edge)
                pyautogui.press("v")
                time.sleep(0.8)
                # Confirm Save dialog
                pyautogui.press("enter")
                downloaded = True
                _last_downloaded_image_path = dest_path
        except Exception as e:
            logger.error(f"Browser save image error: {e}")

    if downloaded:
        speak(f"Downloaded {target_query} image to your Downloads folder. Is this result ok, or what you wanted?")
        try:
            import main
            main.awaiting_feedback = True
        except Exception:
            pass
        return True
    else:
        speak(f"I could not download the {target_query} image.")
        return False


def open_downloaded_image():
    """
    Opens the most recently downloaded image or latest photo in Downloads in Windows Photos.
    """
    global _last_downloaded_image_path
    try:
        from head.TexttoSpeech import speak
    except Exception:
        from TexttoSpeech import speak

    target = _last_downloaded_image_path
    if not target or not os.path.exists(target):
        downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        if os.path.exists(downloads_dir):
            images = [
                os.path.join(downloads_dir, f) for f in os.listdir(downloads_dir)
                if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp', '.gif'))
            ]
            if images:
                images.sort(key=os.path.getmtime, reverse=True)
                target = images[0]

    if target and os.path.exists(target):
        speak("Opening downloaded photo")
        try:
            os.startfile(target)
            return True
        except Exception as e:
            print(f"Error opening image file: {e}")
    speak("No downloaded photos found")
    return False


def open_downloads_folder():
    """
    Opens the Windows Downloads folder in File Explorer.
    """
    try:
        from head.TexttoSpeech import speak
    except Exception:
        from TexttoSpeech import speak

    downloads_dir = os.path.join(os.path.expanduser("~"), "Downloads")
    speak("Opening Downloads folder")
    os.startfile(downloads_dir)
    return True


def scroll_page(direction="down", steps=3):
    """
    Scrolls the browser page smoothly and reliably.
    Ensures web body focus by pressing Escape and moving cursor to page center,
    then sends PageDown/PageUp + arrow keys + mouse wheel scroll.
    """
    if not AUTOMATION_AVAILABLE:
        return False

    try:
        browser_hwnd = focus_browser_window()
        if not browser_hwnd:
            return False

        w, h = pyautogui.size()
        center_x = int(w * 0.5)
        center_y = int(h * 0.5)

        # Defocus address bar or search input so scroll events hit the document body
        pyautogui.press("escape")
        time.sleep(0.05)

        # Move mouse to page center so mouse wheel events hit the scrollable body
        pyautogui.moveTo(center_x, center_y, duration=0.1)

        dir_lower = direction.lower().strip()
        if "down" in dir_lower:
            for _ in range(max(1, steps)):
                pyautogui.press("pagedown")
                time.sleep(0.04)
            pyautogui.scroll(-500 * steps)
        elif "up" in dir_lower:
            for _ in range(max(1, steps)):
                pyautogui.press("pageup")
                time.sleep(0.04)
            pyautogui.scroll(500 * steps)
        elif "top" in dir_lower:
            pyautogui.press("home")
        elif "bottom" in dir_lower:
            pyautogui.press("end")

        return True
    except Exception as e:
        print(f"Error scrolling page: {e}")
        return False


def _autoscroll_worker(direction="down", speed=0.9):
    global _autoscroll_active
    key = "down" if direction == "down" else "up"
    scroll_amount = -300 if direction == "down" else 300
    while _autoscroll_active:
        try:
            if AUTOMATION_AVAILABLE and is_browser_running():
                pyautogui.press(key)
                pyautogui.scroll(scroll_amount)
            time.sleep(speed)
        except Exception:
            break


def start_autoscroll(direction="down", speed=0.9):
    """
    Starts smooth continuous autoscrolling in background.
    """
    global _autoscroll_active, _autoscroll_thread
    try:
        from head.TexttoSpeech import speak
    except Exception:
        from TexttoSpeech import speak

    if _autoscroll_active:
        speak("Autoscroll is already active")
        return

    _autoscroll_active = True
    focus_browser_window()
    time.sleep(0.1)
    pyautogui.press("escape")
    speak(f"Starting autoscroll {direction}")
    _autoscroll_thread = threading.Thread(target=_autoscroll_worker, args=(direction, speed), daemon=True)
    _autoscroll_thread.start()


def stop_autoscroll():
    """
    Stops continuous autoscrolling.
    """
    global _autoscroll_active
    try:
        from head.TexttoSpeech import speak
    except Exception:
        from TexttoSpeech import speak

    if _autoscroll_active:
        _autoscroll_active = False
        speak("Autoscroll stopped")
    else:
        speak("Autoscroll is not active")


# ===================== EXTRA ANIMATION & BROWSER CONTROLS =====================
def zoom_in():
    """Zooms in the current browser page (Ctrl + Plus)."""
    if not AUTOMATION_AVAILABLE:
        return False
    focus_browser_window()
    time.sleep(0.05)
    pyautogui.hotkey("ctrl", "+")
    return True


def zoom_out():
    """Zooms out the current browser page (Ctrl + Minus)."""
    if not AUTOMATION_AVAILABLE:
        return False
    focus_browser_window()
    time.sleep(0.05)
    pyautogui.hotkey("ctrl", "-")
    return True


def reset_zoom():
    """Resets browser page zoom to 100% (Ctrl + 0)."""
    if not AUTOMATION_AVAILABLE:
        return False
    focus_browser_window()
    time.sleep(0.05)
    pyautogui.hotkey("ctrl", "0")
    return True


def toggle_fullscreen():
    """Toggles browser fullscreen mode (F11)."""
    if not AUTOMATION_AVAILABLE:
        return False
    focus_browser_window()
    time.sleep(0.05)
    pyautogui.press("f11")
    return True


def refresh_page():
    """Refreshes the active browser tab (Ctrl + R)."""
    if not AUTOMATION_AVAILABLE:
        return False
    focus_browser_window()
    time.sleep(0.05)
    pyautogui.hotkey("ctrl", "r")
    return True


def browser_back():
    """Navigates back to the previous page in history (Alt + Left)."""
    if not AUTOMATION_AVAILABLE:
        return False
    focus_browser_window()
    time.sleep(0.05)
    pyautogui.hotkey("alt", "left")
    return True


def browser_forward():
    """Navigates forward in browser history (Alt + Right)."""
    if not AUTOMATION_AVAILABLE:
        return False
    focus_browser_window()
    time.sleep(0.05)
    pyautogui.hotkey("alt", "right")
    return True


# ===================== GOOGLE AUTOMATION VOICE COMMAND HANDLER =====================
def handle_google_automation_command(command):
    """
    Central dispatcher for Google search automation, category switching,
    image viewing/downloading, scrolling, and browser controls.
    Returns True if handled, False otherwise.
    """
    if not command:
        return False

    cmd = command.lower().strip()

    # Phonetic fixes for "see" when followed by first/fast/image/pic/photo/etc.
    cmd = re.sub(r'\b(?:si|sea|so)\s+(?=(?:first|fast|frist|1st|2nd|3rd|4th|second|third|fourth|any|this|the|image|images|pic|pics|pictucher|picture|pictures|photo|photos|text|link|links|result|results))', 'see ', cmd)
    cmd = re.sub(r'^(?:si|sea|so)\b', 'see', cmd)
    cmd = re.sub(r'\b(?:frist|fst|1st)\b', 'first', cmd)
    cmd = re.sub(r'\b(?:sccond|secon|secnd|2nd)\b', 'second', cmd)
    cmd = re.sub(r'\b(?:thrid|thir|3rd)\b', 'third', cmd)
    cmd = re.sub(r'\b(?:fourt|forth|4th)\b', 'fourth', cmd)
    cmd = re.sub(r'\b(?:paarticuler|particuler|particler)\b', 'particular', cmd)
    cmd = re.sub(r'\b(?:scarch|serch|sarch)\b', 'search', cmd)
    cmd = re.sub(r'\b(?:imge|imges|imgs|img)\b', 'image', cmd)
    cmd = re.sub(r'\b(?:downlode|downlod|downlor|dwonload|donload)\b', 'download', cmd)
    cmd = re.sub(r'\b(see|open|select|click|view|show|choose)\s+fast\b', r'\1 first', cmd)
    cmd = re.sub(r'\bfast\s+(image|images|pic|pics|pictucher|picture|pictures|photo|photos|link|links|result|results|text)\b', r'first \1', cmd)
    cmd = re.sub(r'\b(?:selletce|selletc|seletc|selekt)\b', 'select', cmd)
    cmd = re.sub(r'\b(?:pictucher|picher|pickture|picter)\b', 'picture', cmd)
    cmd = re.sub(r'\bscrole\b', 'scroll', cmd)
    cmd = re.sub(r'\bdrown\b', 'down', cmd)
    cmd = re.sub(r'\bphotes\b', 'photos', cmd)

    # Check common target words and index
    has_target = any(w in cmd for w in ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "particular", "any", "this", "that", "the first", "one", "thumbnail"])
    has_action = any(w in cmd for w in ["open", "click", "view", "show", "see", "select", "choose", "pick"])
    has_img = any(w in cmd for w in ["image", "images", "photo", "photos", "picture", "pictures", "pic", "pics", "thumbnail", "preview"])
    has_text_result = any(w in cmd for w in ["result", "results", "link", "links", "website", "site", "text"])

    idx = 1
    if any(w in cmd for w in ["second", "2nd", " 2 "]):
        idx = 2
    elif any(w in cmd for w in ["third", "3rd", " 3 "]):
        idx = 3
    elif any(w in cmd for w in ["fourth", "4th", " 4 "]):
        idx = 4
    elif any(w in cmd for w in ["fifth", "5th", " 5 "]):
        idx = 5
    elif any(w in cmd for w in ["sixth", "6th", " 6 "]):
        idx = 6

    # 1. Download image / photo / pic
    if any(k in cmd for k in ["download", "save image", "save photo", "save picture", "save this image", "save this photo", "save pic"]):
        if any(w in cmd for w in ["image", "photo", "picture", "pictures", "images", "pic", "pics"]) or cmd.startswith("download"):
            # Specific query with of/for: "download image of cars" or "save photo of lion"
            m = re.search(r'(?:download|save)\s+(?:any\s+|the\s+|this\s+)?(?:image|photo|picture|pictures|images|pic|pics)\s+(?:of|for)\s+(.+)', cmd)
            if m:
                q = m.group(1).strip()
                download_image(q, index=idx)
                return True
            # Specific query: "download cars image" or "download cat picture"
            m2 = re.search(r'(?:download|save)\s+(.+?)\s+(?:image|photo|picture|pictures|images|pic|pics)\b', cmd)
            if m2:
                candidate = m2.group(1).strip()
                excluded = {"any", "the", "this", "that", "a", "an", "all", "first", "second", "third", "fourth", "fifth", "1st", "2nd", "3rd", "4th", "particular", "selected", "opened"}
                if candidate not in excluded:
                    download_image(candidate, index=idx)
                    return True
            # Positional download: "download first image", "downlode frist images", "download picture"
            download_image(None, index=idx)
            return True

    # 2. Open downloads folder / Open downloaded image
    if any(phrase in cmd for phrase in ["open downloads folder", "show downloads folder", "open downloads", "show downloads"]):
        open_downloads_folder()
        return True

    if any(phrase in cmd for phrase in [
        "open downloaded photo", "open downloaded image", "open downloaded picture", "open downloaded pic",
        "view downloaded photo", "view downloaded image", "view downloaded pic",
        "open photo", "open photos", "show photo", "view photo", "open pic"
    ]):
        open_downloaded_image()
        return True

    # 3. Text / Web Result Link Opening (e.g. "open first result", "select text", "open first link", "click first result")
    if has_action and has_text_result and not has_img:
        open_search_result(idx)
        return True

    # 4. Image thumbnail click / enlarged preview (e.g. "see first image", "open frist imge", "select any pic", "open first image", "click image", "view image")
    if has_action and has_img and not any(w in cmd for w in ["download", "folder", "save"]):
        if has_target or any(w in cmd for w in ["open", "click", "view", "show", "select", "choose"]) or cmd.endswith((" image", " pic", " photo", " picture", " images", " pics", " photos", " pictures")) or any(phrase in cmd for phrase in ["see image", "see pic", "see photo", "see picture", "see the image", "see that image"]):
            open_first_image(idx)
            return True

    # 5. Generic "select first" / "open first" without explicitly saying image or result
    if has_action and has_target and not (has_img or has_text_result):
        if _current_category == "images":
            open_first_image(idx)
        else:
            open_search_result(idx)
        return True

    # 6. Preview navigation (next / previous / close)
    if "next" in cmd and any(w in cmd for w in ["image", "photo", "picture", "pic"]):
        next_image()
        return True
    if any(w in cmd for w in ["previous", "prev", "back"]) and any(w in cmd for w in ["image", "photo", "picture", "pic"]):
        previous_image()
        return True
    if any(w in cmd for w in ["close", "exit"]) and any(w in cmd for w in ["preview", "image preview"]):
        close_image_preview()
        return True

    # 7. Google Categories & Modes (AI Mode, Images, Videos, News, Shopping, etc.)
    # AI Mode
    if "ai mode" in cmd or (any(w in cmd for w in ["mode", "switch", "change", "see", "open"]) and "ai" in cmd.split()):
        switch_category("ai")
        return True

    # Images Mode (e.g. "see images", "images mode", "switch to images", "change mode to images")
    if any(w in cmd for w in ["image", "images"]):
        if any(w in cmd for w in ["mode", "switch", "change", "go to"]) or cmd in ["images", "image", "see images", "click images"]:
            # Check if user said e.g. "see images of cats"
            m = re.search(r'(?:see|show|view|open|switch to|change to)\s+(?:the\s+)?images?\s+(?:of|for)\s+(.+)', cmd)
            q = m.group(1).strip() if m else None
            switch_category("images", query=q)
            return True

    # Other Google Modes / Categories
    mode_map = {
        "short videos": ["short video", "short videos"],
        "videos": ["video", "videos"],
        "news": ["news"],
        "shopping": ["shop", "shopping"],
        "maps": ["map", "maps", "google maps"],
        "books": ["book", "books"],
        "finance": ["finance"],
        "all": ["all results", "all mode", "see all", "normal mode", "everything"],
    }
    for category_name, triggers in mode_map.items():
        if any(trig in cmd for trig in triggers):
            if any(action in cmd for action in ["mode", "see", "switch", "change", "click", "open", "go to", "show"]):
                switch_category(category_name)
                return True

    # 6. Page Scrolling & Autoscroll
    if "stop" in cmd and any(w in cmd for w in ["scroll", "autoscroll"]):
        stop_autoscroll()
        return True
    if "autoscroll" in cmd or ("start" in cmd and "scroll" in cmd):
        direction = "up" if "up" in cmd else "down"
        start_autoscroll(direction)
        return True
    if "scroll" in cmd or cmd in ["go to top", "go to bottom", "page top", "page bottom"]:
        if "top" in cmd:
            scroll_page("top", 1)
            return True
        if "bottom" in cmd:
            scroll_page("bottom", 1)
            return True
        if any(w in cmd for w in ["fast", "lot"]):
            scroll_page("down" if "down" in cmd else "up", 6)
            return True
        if "up" in cmd:
            scroll_page("up", 3)
            return True
        if "down" in cmd or cmd == "scroll":
            scroll_page("down", 3)
            return True

    # 7. Browser Zoom & Window Controls
    if "zoom" in cmd:
        if "in" in cmd:
            zoom_in()
            return True
        if "out" in cmd:
            zoom_out()
            return True
        if any(w in cmd for w in ["reset", "normal", "default", "100"]):
            reset_zoom()
            return True

    if any(w in cmd for w in ["fullscreen", "full screen"]):
        toggle_fullscreen()
        return True

    if any(phrase in cmd for phrase in ["refresh page", "reload page", "refresh tab", "reload tab"]):
        refresh_page()
        return True

    return False

