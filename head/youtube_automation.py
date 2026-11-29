

import time
import os
import re
import html
import json
import threading
import urllib.request
import urllib.parse
import logging
import ctypes

try:
    import pyautogui
    AUTOMATION_AVAILABLE = True
    pyautogui.PAUSE = 0.02
    pyautogui.FAILSAFE = False
except Exception:
    AUTOMATION_AVAILABLE = False

try:
    import win32gui
    import win32process
    import psutil
    WIN32_AVAILABLE = True
except Exception:
    WIN32_AVAILABLE = False

try:
    from head.browser_controller import (
        navigate_browser_tab,
        open_new_browser_tab,
        set_active_site,
        push_site,
        get_current_site,
        focus_browser_window,
        find_browser_window,
        close_current_tab,
    )
except Exception:
    try:
        from browser_controller import (
            navigate_browser_tab,
            open_new_browser_tab,
            set_active_site,
            push_site,
            get_current_site,
            focus_browser_window,
            find_browser_window,
            close_current_tab,
        )
    except Exception:
        import webbrowser
        def navigate_browser_tab(url): webbrowser.open(url)
        def open_new_browser_tab(url): webbrowser.open(url)
        def set_active_site(site): pass
        def push_site(site): pass
        def get_current_site(): return "youtube"
        def focus_browser_window(): return None
        def find_browser_window(): return None
        def close_current_tab(site=None): pass

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _speak(text):
    """Safe wrapper around TexttoSpeech speak."""
    try:
        from head.TexttoSpeech import speak
        speak(text)
    except Exception:
        try:
            from TexttoSpeech import speak
            speak(text)
        except Exception:
            print(f"[JARVIS Speech] {text}")


# ===================== WINDOW & PROCESS HELPERS =====================
def find_youtube_window():
    """
    Finds the HWND of an open browser window currently displaying YouTube.
    Prioritizes windows with ' - YouTube' or starting with 'YouTube'.
    Falls back to any open supported browser window.
    """
    if not WIN32_AVAILABLE:
        return find_browser_window()

    found_hwnd = None
    fallback_browser_hwnd = None
    browser_names = {"chrome.exe", "msedge.exe", "brave.exe", "firefox.exe"}

    def enum_cb(hwnd, _):
        nonlocal found_hwnd, fallback_browser_hwnd
        try:
            if win32gui.IsWindowVisible(hwnd):
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                pname = psutil.Process(pid).name().lower()
                if pname in browser_names:
                    title = win32gui.GetWindowText(hwnd).strip()
                    if title:
                        t_lower = title.lower()
                        if " - youtube" in t_lower or t_lower.startswith("youtube"):
                            found_hwnd = hwnd
                            return False
                        if not fallback_browser_hwnd:
                            fallback_browser_hwnd = hwnd
        except Exception:
            pass
        return True

    try:
        win32gui.EnumWindows(enum_cb, None)
    except Exception:
        pass

    return found_hwnd or fallback_browser_hwnd or find_browser_window()


def focus_youtube_player():
    """
    Brings YouTube window to the foreground, unminimizes if necessary,
    and returns its HWND.
    """
    hwnd = find_youtube_window()
    if not hwnd:
        return focus_browser_window()

    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            user32.ShowWindow(hwnd, 5)  # SW_SHOW

        cur_thread = kernel32.GetCurrentThreadId()
        fore_hwnd = user32.GetForegroundWindow()
        fore_thread = user32.GetWindowThreadProcessId(fore_hwnd, None) if fore_hwnd else 0
        target_thread = user32.GetWindowThreadProcessId(hwnd, None)

        if fore_thread and fore_thread != cur_thread:
            user32.AttachThreadInput(cur_thread, fore_thread, True)
        if target_thread and target_thread != cur_thread:
            user32.AttachThreadInput(cur_thread, target_thread, True)

        # Alt key pulse bypasses Foreground Lock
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
        logger.error(f"Error focusing YouTube window: {e}")
        return focus_browser_window()


def extract_youtube_query_from_window():
    """
    Extracts search query or video title from Chrome's active window title when on YouTube.
    e.g. 'Imagine Dragons - Believer - YouTube - Google Chrome' -> 'Imagine Dragons - Believer'
    """
    try:
        if WIN32_AVAILABLE:
            hwnd = find_youtube_window()
            if hwnd:
                title = win32gui.GetWindowText(hwnd).strip()
                if " - YouTube" in title:
                    parts = re.split(r'\s+-\s+YouTube\b', title, flags=re.IGNORECASE)
                    if parts and parts[0].strip():
                        extracted = parts[0].strip()
                        if extracted.lower() not in ["youtube", "new tab", "home", "shorts"]:
                            return extracted
    except Exception:
        pass
    return ""


def get_safe_window_rect(hwnd):
    """Safely retrieves window rectangle or falls back to screen dimensions."""
    if WIN32_AVAILABLE and hwnd and isinstance(hwnd, int):
        try:
            return win32gui.GetWindowRect(hwnd)
        except Exception:
            pass
    if AUTOMATION_AVAILABLE:
        try:
            w, h = pyautogui.size()
            return (0, 0, w, h)
        except Exception:
            pass
    return (0, 0, 1920, 1080)


# ===================== DYNAMIC VIDEO EXTRACTION =====================
def get_video_results(query, max_results=10):
    """
    Directly extracts structured video information (id, title, channel, duration)
    from YouTube's search results HTML and ytInitialData JSON.
    Eliminates reliance on screen coordinates, DPI scaling, or fragile visual clicking.
    Returns a list of dicts: [{'id': ..., 'title': ..., 'channel': ..., 'duration': ...}, ...]
    """
    if not query:
        return []

    clean_query = query.strip()
    encoded = urllib.parse.quote(clean_query)
    url = f"https://www.youtube.com/results?search_query={encoded}"

    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept-Language": "en-US,en;q=0.9",
            }
        )
        with urllib.request.urlopen(req, timeout=6) as response:
            html_text = response.read().decode("utf-8", errors="ignore")

        items = []

        # Method 1: Extract from ytInitialData JSON (most accurate and detailed)
        m = re.search(r'var ytInitialData = ({.*?});</script>', html_text)
        if not m:
            m = re.search(r'ytInitialData\s*=\s*({.*?});', html_text)

        if m:
            try:
                data = json.loads(m.group(1))
                contents = data.get("contents", {}).get("twoColumnSearchResultsRenderer", {}).get("primaryContents", {}).get("sectionListRenderer", {}).get("contents", [])
                for section in contents:
                    item_section = section.get("itemSectionRenderer", {}).get("contents", [])
                    for item in item_section:
                        vr = item.get("videoRenderer")
                        if vr:
                            vid = vr.get("videoId")
                            title = ""
                            t_obj = vr.get("title", {})
                            if "runs" in t_obj and t_obj["runs"]:
                                title = t_obj["runs"][0].get("text", "")
                            elif "simpleText" in t_obj:
                                title = t_obj.get("simpleText", "")

                            channel = ""
                            c_obj = vr.get("ownerText", {})
                            if "runs" in c_obj and c_obj["runs"]:
                                channel = c_obj["runs"][0].get("text", "")

                            duration = vr.get("lengthText", {}).get("simpleText", "")

                            if vid and title:
                                clean_t = html.unescape(title).strip()
                                clean_c = html.unescape(channel).strip()
                                items.append({
                                    "id": vid,
                                    "title": clean_t,
                                    "channel": clean_c,
                                    "duration": duration
                                })
                                if len(items) >= max_results:
                                    break
                    if len(items) >= max_results:
                        break
            except Exception as json_err:
                logger.debug(f"JSON parsing notice: {json_err}")

        # Method 2: Regex fallback for video IDs & titles if JSON parsing yielded nothing
        if not items:
            raw_ids = re.findall(r'"videoId":"([a-zA-Z0-9_-]{11})"', html_text)
            if not raw_ids:
                raw_ids = re.findall(r'/watch\?v=([a-zA-Z0-9_-]{11})', html_text)

            unique_ids = []
            for vid in raw_ids:
                if vid not in unique_ids:
                    unique_ids.append(vid)
                if len(unique_ids) >= max_results:
                    break

            titles = re.findall(r'"title":\{"runs":\[\{"text":"(.*?)"\}\]', html_text)
            for idx, vid in enumerate(unique_ids):
                t_str = html.unescape(titles[idx]) if idx < len(titles) else f"Video {idx + 1}"
                items.append({
                    "id": vid,
                    "title": t_str,
                    "channel": "",
                    "duration": ""
                })

        return items

    except Exception as e:
        logger.error(f"Error resolving YouTube video results for '{query}': {e}")
        return []


# ===================== YOUTUBE AUTOMATION CONTROLLER =====================
class YouTubeAutomation:
    def __init__(self):
        self.is_playing = False
        self.is_shorts = False
        self.current_query = ""
        self.cached_results = []  # List of dicts: [{"id": ..., "title": ..., "channel": ..., "duration": ...}]
        self.youtube_active = False
        self.awaiting_search_query = False
        self.autoscroll_active = False
        self.autoscroll_thread = None
        self.auto_skip_enabled = False
        self.skip_thread = None
        self.monitoring = False
        self.current_speed = 1.0

    # ------------------ PLAYER FOCUS & RECEPTIVITY ------------------
    def _focus_player(self):
        """
        Ensures the YouTube browser window is focused and the player is receptive
        to keyboard shortcuts without interference from search inputs or overlays.
        """
        if not AUTOMATION_AVAILABLE:
            return False
        focus_youtube_player()
        time.sleep(0.04)
        # Dismiss address bar focus, dialogs, or search suggestion overlays
        pyautogui.press("escape")
        time.sleep(0.03)
        return True

    def _ensure_playback_started(self):
        """
        Ensures video playback begins smoothly when loaded.
        Focuses browser, dismisses popups/prompts, and sends play trigger if needed.
        """
        if not AUTOMATION_AVAILABLE:
            return
        try:
            time.sleep(1.0)
            hwnd = focus_youtube_player()
            if hwnd:
                time.sleep(0.08)
                pyautogui.press("escape")
                time.sleep(0.05)
        except Exception as e:
            logger.debug(f"Playback initiation notice: {e}")

    # ------------------ 1. OPEN YOUTUBE & READY STATE ------------------
    def open_youtube(self, target_to_play=None):
        """
        Opens YouTube homepage in browser, focuses the window,
        waits for page to initialize, announces readiness, and begins voice listening.
        If target_to_play is provided, immediately resolves and plays that video.
        """
        self.youtube_active = True
        self.is_shorts = False
        set_active_site("youtube")
        push_site("youtube")

        # If a target was provided (e.g. "open youtube and play believer")
        if target_to_play and target_to_play.strip():
            self.awaiting_search_query = False
            return self.play_song(target_to_play.strip())

        # Open in a new tab so existing tabs are preserved
        open_new_browser_tab("https://www.youtube.com")
        focus_youtube_player()
        time.sleep(1.0)

        # Set awaiting flag so the very next input automatically plays!
        self.awaiting_search_query = True
        _speak("YouTube is open and ready. What would you like to watch or play?")
        logger.info("YouTube opened and ready for voice commands.")
        return True

    # ------------------ 2. YOUTUBE FEEDS & SECTIONS ------------------
    def open_feed(self, feed_name):
        """
        Navigates directly to dedicated YouTube feeds:
        - 'shorts': YouTube Shorts feed
        - 'trending': Trending / Explore
        - 'subscriptions': Channel subscriptions
        - 'history': Watch history
        - 'library' / 'you': User library / playlists
        - 'watch later': Watch later playlist
        - 'liked': Liked videos playlist
        - 'music': YouTube Music
        - 'home': YouTube Homepage
        """
        self.youtube_active = True
        set_active_site("youtube")
        feed_lower = feed_name.lower().strip()

        feed_map = {
            "shorts": ("https://www.youtube.com/shorts", "YouTube Shorts is open"),
            "trending": ("https://www.youtube.com/feed/trending", "Trending on YouTube is open"),
            "explore": ("https://www.youtube.com/feed/trending", "Trending explore is open"),
            "subscriptions": ("https://www.youtube.com/feed/subscriptions", "Your YouTube subscriptions are open"),
            "history": ("https://www.youtube.com/feed/history", "Your YouTube watch history is open"),
            "library": ("https://www.youtube.com/feed/you", "Your YouTube library is open"),
            "you": ("https://www.youtube.com/feed/you", "Your YouTube library is open"),
            "watch later": ("https://www.youtube.com/playlist?list=WL", "Watch Later playlist is open"),
            "liked": ("https://www.youtube.com/playlist?list=LL", "Liked videos playlist is open"),
            "liked videos": ("https://www.youtube.com/playlist?list=LL", "Liked videos playlist is open"),
            "music": ("https://music.youtube.com", "YouTube Music is open"),
            "home": ("https://www.youtube.com", "YouTube homepage is open"),
        }

        target = None
        for k, v in feed_map.items():
            if k in feed_lower:
                target = v
                break

        if not target:
            target = ("https://www.youtube.com", "YouTube homepage is open")

        url, msg = target
        if "shorts" in feed_lower:
            self.is_shorts = True
        else:
            self.is_shorts = False

        navigate_browser_tab(url)
        focus_youtube_player()
        _speak(msg)
        return True

    # ------------------ 3. SEARCH & CONTEXTUAL SEARCH ------------------
    def search_song(self, query):
        """
        Searches YouTube for a query and displays the search results.
        Caches resolved top video IDs and titles so commands like
        'play the first result', 'play second video', or 'what are the results' work dynamically.
        """
        clean_q = query.strip()
        if not clean_q:
            _speak("Please tell me what to search on YouTube.")
            return False

        self.cached_results = []
        self.current_query = clean_q
        self.youtube_active = True
        self.awaiting_search_query = False
        self.is_shorts = False
        set_active_site("youtube")

        _speak(f"Searching for {self.current_query} on YouTube")
        encoded = urllib.parse.quote(self.current_query)
        search_url = f"https://www.youtube.com/results?search_query={encoded}"
        navigate_browser_tab(search_url)

        # Resolve top video results immediately in background while page loads
        def _fetch_cache():
            try:
                results = get_video_results(clean_q, max_results=10)
                if results:
                    self.cached_results = results
                    logger.info(f"Cached {len(results)} structured video results for '{clean_q}'")
            except Exception as e:
                logger.error(f"Error caching results: {e}")

        t = threading.Thread(target=_fetch_cache, daemon=True)
        t.start()
        t.join(timeout=0.8)

        time.sleep(0.6)
        if self.cached_results and len(self.cached_results) > 0:
            top_title = self.cached_results[0].get("title", "")
            # Shorten very long titles for spoken announcement
            if len(top_title) > 60:
                top_title = top_title[:57] + "..."
            _speak(f"Results are ready for {self.current_query}. Top result: {top_title}. Say play the first result, or tell me which one to play.")
        else:
            _speak(f"Results are ready for {self.current_query}. Say play the first result, or tell me which one to play.")
        return True

    def search_another(self, query=None):
        """
        Handles 'search another video' or 'search something else'.
        If query provided: searches immediately.
        If no query: prompts the user and sets awaiting_search_query state.
        """
        if query and query.strip():
            return self.search_song(query.strip())

        self.awaiting_search_query = True
        _speak("What video would you like to search for?")
        return True

    def read_results(self, count=3):
        """
        Reads out the top search result titles aloud to the user.
        e.g. 'what are the results', 'read results', 'show results'
        """
        if not self.cached_results:
            if self.current_query:
                self.cached_results = get_video_results(self.current_query, max_results=count)
            else:
                win_q = extract_youtube_query_from_window()
                if win_q:
                    self.current_query = win_q
                    self.cached_results = get_video_results(win_q, max_results=count)

        if not self.cached_results:
            _speak("No search results currently available to read.")
            return False

        items_to_read = self.cached_results[:count]
        phrases = []
        for i, item in enumerate(items_to_read, 1):
            t_title = item.get("title", f"Video {i}")
            if len(t_title) > 50:
                t_title = t_title[:47] + "..."
            phrases.append(f"Number {i}: {t_title}")

        speech_text = "Here are the top results. " + ". ".join(phrases) + ". Tell me which one to play."
        _speak(speech_text)
        return True

    def focus_search_bar(self):
        """Focuses the YouTube search input box (presses / shortcut)."""
        self._focus_player()
        pyautogui.press("/")
        _speak("Search bar focused. You can speak or type your search.")
        return True

    # ------------------ 4. PLAY / PLAY RESULTS DYNAMICALLY ------------------
    def play_result(self, index=1):
        """
        Plays the nth video result from search results.
        Supports index 1 through 10.
        Uses dynamic URL resolution:
        1. Uses pre-cached video metadata
        2. Resolves fresh video results from current search query
        3. Falls back to window-relative clicking
        """
        ordinal_words = {
            1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth",
            6: "sixth", 7: "seventh", 8: "eighth", 9: "ninth", 10: "tenth"
        }
        label = ordinal_words.get(index, f"number {index}")

        # Ensure we have the query
        if not self.current_query:
            win_q = extract_youtube_query_from_window()
            if win_q:
                self.current_query = win_q

        target_vid = None
        target_title = ""

        # Method 1: Play from cached results
        if self.cached_results and len(self.cached_results) >= index:
            item = self.cached_results[index - 1]
            target_vid = item.get("id")
            target_title = item.get("title", "")
        elif self.current_query:
            # Resolve fresh
            results = get_video_results(self.current_query, max_results=max(index, 6))
            if results and len(results) >= index:
                self.cached_results = results
                item = results[index - 1]
                target_vid = item.get("id")
                target_title = item.get("title", "")

        if target_vid:
            if target_title and len(target_title) <= 50:
                _speak(f"Playing the {label} video: {target_title}")
            else:
                _speak(f"Playing the {label} video")

            watch_url = f"https://www.youtube.com/watch?v={target_vid}"
            set_active_site("youtube")
            if is_youtube_active() and find_youtube_window():
                navigate_browser_tab(watch_url)
            else:
                push_site("youtube")
                open_new_browser_tab(watch_url)
            self.is_playing = True
            self.youtube_active = True
            self.is_shorts = False
            self._ensure_playback_started()
            return True

        # Method 2: Window-relative fallback click
        if AUTOMATION_AVAILABLE:
            try:
                hwnd = focus_youtube_player()
                if hwnd:
                    time.sleep(0.2)
                    rect = get_safe_window_rect(hwnd)
                    win_left, win_top, win_right, win_bottom = rect
                    win_w = win_right - win_left
                    win_h = win_bottom - win_top

                    # YouTube search results thumbnail coordinates relative to Chrome client area
                    click_x = win_left + int(win_w * 0.28)
                    click_y = win_top + int(win_h * (0.28 + (index - 1) * 0.16))

                    _speak(f"Playing the {label} video")
                    pyautogui.click(click_x, click_y)
                    self.is_playing = True
                    self.youtube_active = True
                    self.is_shorts = False
                    self._ensure_playback_started()
                    return True
            except Exception as e:
                logger.error(f"Fallback click error: {e}")

        _speak(f"Could not open {label} video")
        return False

    def play_song(self, song_name):
        """
        Direct instant search-and-play: resolves top video and begins playback immediately.
        Preserves existing tabs (e.g. Google) when YouTube is opened in a new tab.
        Plays video without premature skipping or auto-changing.
        """
        clean_song = song_name.strip()
        if not clean_song:
            _speak("Please tell me what song or video to play.")
            return False

        if clean_song.lower() in ["any video", "any song", "a video", "a song", "some video", "some song", "anything", "random video", "any", "some"]:
            clean_song = "popular trending songs"

        self.cached_results = []
        self.current_query = clean_song
        self.youtube_active = True
        self.awaiting_search_query = False
        self.is_shorts = False
        set_active_site("youtube")

        # 1. Instantaneous direct video playback resolution
        results = get_video_results(self.current_query, max_results=5)
        if results and len(results) > 0:
            self.cached_results = results
            top_item = results[0]
            vid = top_item.get("id")
            title = top_item.get("title", self.current_query)

            # Strip non-ASCII/emojis for clean speech and console display
            clean_title = re.sub(r'[^\x00-\x7F]+', '', title).strip()
            if not clean_title:
                clean_title = self.current_query
            if len(clean_title) > 55:
                display_t = clean_title[:52] + "..."
            else:
                display_t = clean_title

            _speak(f"Playing {display_t} on YouTube")
            watch_url = f"https://www.youtube.com/watch?v={vid}"
            if is_youtube_active() and find_youtube_window():
                navigate_browser_tab(watch_url)
            else:
                push_site("youtube")
                open_new_browser_tab(watch_url)
            self.is_playing = True
            self._ensure_playback_started()
            return True

        # 2. Fallback: navigate to search page and click top result
        _speak(f"Playing {self.current_query} on YouTube")
        encoded = urllib.parse.quote(self.current_query)
        search_url = f"https://www.youtube.com/results?search_query={encoded}"
        if is_youtube_active() and find_youtube_window():
            navigate_browser_tab(search_url)
        else:
            push_site("youtube")
            open_new_browser_tab(search_url)
        time.sleep(1.2)
        return self.play_result(1)

    # ------------------ 5. DYNAMIC & AUTOMATIC AD SKIPPING ------------------
    def skip_ad(self, announce=True):
        """
        Skips YouTube ad dynamically:
        1. Focuses browser and sends player accessibility trigger (Tab -> Enter)
        2. Calculates dynamic player rectangle from window geometry
        3. Clicks bottom-right Skip Ad anchor positions
        4. Dismisses banner overlay ads (X button)
        """
        if not AUTOMATION_AVAILABLE:
            if announce:
                _speak("Automation not available")
            return False

        try:
            hwnd = focus_youtube_player()
            time.sleep(0.06)
            # Dismiss any popup or tooltip
            pyautogui.press("escape")
            time.sleep(0.04)

            # Dynamic window-relative coordinates targeting player skip button
            try:
                rect = get_safe_window_rect(hwnd)
                win_left, win_top, win_right, win_bottom = rect
                win_w = win_right - win_left
                win_h = win_bottom - win_top

                screen_w, screen_h = pyautogui.size() if AUTOMATION_AVAILABLE else (1920, 1080)
                is_fullscreen = (win_w >= screen_w - 15 and win_h >= screen_h - 15)

                skip_targets = []
                if is_fullscreen:
                    # Fullscreen bottom-right player Skip button
                    skip_targets.append((win_left + int(win_w * 0.93), win_top + int(win_h * 0.89)))
                    skip_targets.append((win_left + int(win_w * 0.91), win_top + int(win_h * 0.91)))
                else:
                    # Standard player view (player is ~68% width, bottom-right anchor)
                    skip_targets.append((win_left + int(win_w * 0.63), win_top + int(win_h * 0.65)))
                    skip_targets.append((win_left + int(win_w * 0.64), win_top + int(win_h * 0.67)))
                    # Overlay banner close button (X)
                    skip_targets.append((win_left + int(win_w * 0.55), win_top + int(win_h * 0.58)))

                for sx, sy in skip_targets:
                    try:
                        pyautogui.click(sx, sy)
                        time.sleep(0.03)
                    except Exception:
                        pass
            except Exception as geo_err:
                logger.debug(f"Geometry skip notice: {geo_err}")

            if announce:
                _speak("Skipping ad")
            logger.info("Ad skip command executed successfully")
            return True
        except Exception as e:
            logger.error(f"Error skipping ad: {e}")
            if announce:
                _speak("Could not skip ad")
            return False

    def toggle_auto_skip(self, enable=None):
        """Enables or disables background automatic ad skipping."""
        if enable is None:
            self.auto_skip_enabled = not self.auto_skip_enabled
        else:
            self.auto_skip_enabled = bool(enable)

        state_msg = "enabled" if self.auto_skip_enabled else "disabled"
        _speak(f"Automatic ad skipping is {state_msg}")
        return True

    def start_ad_skipping(self):
        """Background monitor that actively attempts ad skip during initial playback."""
        if not self.auto_skip_enabled:
            return
        if self.skip_thread is None or not self.skip_thread.is_alive():
            self.monitoring = True
            self.skip_thread = threading.Thread(target=self._monitor_ads_worker, daemon=True)
            self.skip_thread.start()

    def _monitor_ads_worker(self):
        """
        Background worker: checks for ads at seconds 6, 11, 16, 21, 26, 31
        and triggers silent ad skip without interrupting the user.
        """
        time.sleep(6)  # Wait for initial unskippable countdown
        checks = 0
        while self.monitoring and checks < 6:
            if not self.is_playing and not self.youtube_active:
                break
            try:
                # Trigger silent ad skip
                self.skip_ad(announce=False)
            except Exception:
                pass
            checks += 1
            time.sleep(5)
        self.monitoring = False

    # ------------------ 6. PLAYBACK & QUEUE CONTROLS ------------------
    def pause(self):
        """Pauses the video playback (k)."""
        self._focus_player()
        pyautogui.press("k")
        self.is_playing = False
        _speak("Paused")
        return True

    def resume(self):
        """Resumes video playback (k)."""
        self._focus_player()
        pyautogui.press("k")
        self.is_playing = True
        _speak("Playing")
        return True

    def toggle_play_pause(self):
        """Toggles play/pause state (k)."""
        self._focus_player()
        pyautogui.press("k")
        self.is_playing = not self.is_playing
        state = "Playing" if self.is_playing else "Paused"
        _speak(state)
        return True

    def restart_video(self):
        """Replays video from the beginning (0 key)."""
        self._focus_player()
        pyautogui.press("0")
        self.is_playing = True
        _speak("Restarting video from the beginning")
        return True

    def next_video(self):
        """Plays the next video in queue / suggestions (Shift + N)."""
        self._focus_player()
        pyautogui.hotkey("shift", "n")
        self.is_playing = True
        _speak("Playing next video")
        return True

    def previous_video(self):
        """Plays the previous video or goes back in history (Shift + P)."""
        self._focus_player()
        pyautogui.hotkey("shift", "p")
        _speak("Playing previous video")
        return True

    def go_back(self):
        """Navigates back to search results or previous page (Alt + Left)."""
        self._focus_player()
        pyautogui.hotkey("alt", "left")
        _speak("Going back to previous page")
        return True

    def go_forward(self):
        """Navigates forward in history (Alt + Right)."""
        self._focus_player()
        pyautogui.hotkey("alt", "right")
        _speak("Going forward")
        return True

    def refresh_page(self):
        """Refreshes the current YouTube page (Ctrl + R)."""
        self._focus_player()
        pyautogui.hotkey("ctrl", "r")
        _speak("Refreshing page")
        return True

    # ------------------ 7. LOOP & AUTOPLAY CONTROLS ------------------
    def toggle_loop(self):
        """
        Toggles native video loop on YouTube:
        Right clicks the video player center, presses Down arrow twice, and presses Enter.
        """
        self._focus_player()
        if AUTOMATION_AVAILABLE:
            try:
                hwnd = focus_youtube_player()
                rect = get_safe_window_rect(hwnd)
                win_left, win_top, win_right, win_bottom = rect
                win_w = win_right - win_left
                win_h = win_bottom - win_top

                # Center of YouTube video player
                cx = win_left + int(win_w * 0.45)
                cy = win_top + int(win_h * 0.45)
                pyautogui.rightClick(cx, cy)
                time.sleep(0.1)
                pyautogui.press("down")
                time.sleep(0.04)
                pyautogui.press("enter")
                _speak("Loop toggled")
                return True
            except Exception as e:
                logger.error(f"Error toggling loop: {e}")

        _speak("Loop command sent")
        return True

    def toggle_autoplay(self):
        """Toggles Autoplay on/off (Shift + A)."""
        self._focus_player()
        pyautogui.hotkey("shift", "a")
        _speak("Autoplay toggled")
        return True

    # ------------------ 8. SEEKING & CHAPTER CONTROLS ------------------
    def seek_forward(self, seconds=10):
        """
        Fast-forwards by specified seconds:
        5s (Right), 10s (l), 20s (2x l), 30s (3x l), 60s (6x l), 120s (12x l).
        """
        self._focus_player()
        if seconds == 5:
            pyautogui.press("right")
        else:
            presses = max(1, round(seconds / 10))
            for _ in range(presses):
                pyautogui.press("l")
                time.sleep(0.03)

        if seconds >= 60:
            mins = seconds // 60
            _speak(f"Forward {mins} minute{'s' if mins > 1 else ''}")
        else:
            _speak(f"Forward {seconds} seconds")
        return True

    def seek_backward(self, seconds=10):
        """
        Rewinds by specified seconds:
        5s (Left), 10s (j), 20s (2x j), 30s (3x j), 60s (6x j), 120s (12x j).
        """
        self._focus_player()
        if seconds == 5:
            pyautogui.press("left")
        else:
            presses = max(1, round(seconds / 10))
            for _ in range(presses):
                pyautogui.press("j")
                time.sleep(0.03)

        if seconds >= 60:
            mins = seconds // 60
            _speak(f"Rewind {mins} minute{'s' if mins > 1 else ''}")
        else:
            _speak(f"Rewind {seconds} seconds")
        return True

    def seek_percent(self, percent=50):
        """
        Jumps to percentage of video using keys 0 through 9:
        10% (1), 20% (2), 50% (5), 90% (9), 0% (0), 100% (End).
        """
        self._focus_player()
        p = max(0, min(100, int(percent)))
        if p == 0:
            pyautogui.press("0")
        elif p == 100:
            pyautogui.press("end")
        else:
            key = str(p // 10)
            pyautogui.press(key)

        _speak(f"Jumped to {p} percent")
        return True

    def next_chapter(self):
        """Skips to the next video chapter (Ctrl + Right)."""
        self._focus_player()
        pyautogui.hotkey("ctrl", "right")
        _speak("Next chapter")
        return True

    def previous_chapter(self):
        """Jumps to the previous video chapter (Ctrl + Left)."""
        self._focus_player()
        pyautogui.hotkey("ctrl", "left")
        _speak("Previous chapter")
        return True

    # ------------------ 9. VOLUME & AUDIO CONTROLS ------------------
    def volume_up(self, steps=3):
        """Increases volume by steps (Up arrow)."""
        self._focus_player()
        for _ in range(steps):
            pyautogui.press("up")
            time.sleep(0.03)
        _speak("Volume increased")
        return True

    def volume_down(self, steps=3):
        """Decreases volume by steps (Down arrow)."""
        self._focus_player()
        for _ in range(steps):
            pyautogui.press("down")
            time.sleep(0.03)
        _speak("Volume decreased")
        return True

    def mute(self):
        """Toggles mute state (m key)."""
        self._focus_player()
        pyautogui.press("m")
        _speak("Mute toggled")
        return True

    def max_volume(self):
        """Sets volume to maximum (100%)."""
        self._focus_player()
        for _ in range(20):
            pyautogui.press("up")
            time.sleep(0.02)
        _speak("Volume set to maximum")
        return True

    def half_volume(self):
        """Sets volume to roughly 50%."""
        self._focus_player()
        for _ in range(20):
            pyautogui.press("down")
            time.sleep(0.01)
        for _ in range(10):
            pyautogui.press("up")
            time.sleep(0.02)
        _speak("Volume set to 50 percent")
        return True

    def low_volume(self):
        """Sets volume to low (roughly 20%)."""
        self._focus_player()
        for _ in range(20):
            pyautogui.press("down")
            time.sleep(0.01)
        for _ in range(4):
            pyautogui.press("up")
            time.sleep(0.02)
        _speak("Volume set to low")
        return True

    # ------------------ 10. SPEED CONTROLS ------------------
    def speed_up(self):
        """Increases playback speed (Shift + >)."""
        self._focus_player()
        pyautogui.hotkey("shift", ".")
        self.current_speed = min(2.0, self.current_speed + 0.25)
        _speak("Speed increased")
        return True

    def slow_down(self):
        """Decreases playback speed (Shift + <)."""
        self._focus_player()
        pyautogui.hotkey("shift", ",")
        self.current_speed = max(0.25, self.current_speed - 0.25)
        _speak("Speed decreased")
        return True

    def normal_speed(self):
        """Resets playback speed to normal 1x."""
        self._focus_player()
        # Reset to 0.25x first (press down 8 times), then step up 3 times to exactly 1.0x
        for _ in range(8):
            pyautogui.hotkey("shift", ",")
            time.sleep(0.02)
        for _ in range(3):
            pyautogui.hotkey("shift", ".")
            time.sleep(0.02)
        self.current_speed = 1.0
        _speak("Speed reset to normal")
        return True

    def set_speed(self, speed=2.0):
        """
        Sets exact playback speed:
        0.25x, 0.5x, 0.75x, 1x, 1.25x, 1.5x, 1.75x, 2x.
        """
        self._focus_player()
        # Step down to 0.25x baseline
        for _ in range(8):
            pyautogui.hotkey("shift", ",")
            time.sleep(0.02)

        steps_map = {
            0.25: 0,
            0.5: 1,
            0.75: 2,
            1.0: 3,
            1.25: 4,
            1.5: 5,
            1.75: 6,
            2.0: 7
        }
        target_steps = steps_map.get(speed, 3)
        for _ in range(target_steps):
            pyautogui.hotkey("shift", ".")
            time.sleep(0.02)

        self.current_speed = speed
        if speed == 1.0:
            _speak("Speed reset to normal")
        else:
            _speak(f"Playback speed set to {speed}x")
        return True

    # ------------------ 11. FULLSCREEN & DISPLAY MODES ------------------
    def toggle_fullscreen(self):
        """Toggles fullscreen view (f key)."""
        self._focus_player()
        pyautogui.press("f")
        _speak("Fullscreen toggled")
        return True

    def theater_mode(self):
        """Toggles theater mode (t key)."""
        self._focus_player()
        pyautogui.press("t")
        _speak("Theater mode toggled")
        return True

    def miniplayer(self):
        """Toggles miniplayer mode (i key)."""
        self._focus_player()
        pyautogui.press("i")
        _speak("Miniplayer toggled")
        return True

    # ------------------ 12. CAPTIONS / SUBTITLES ------------------
    def toggle_captions(self):
        """Toggles closed captions / subtitles (c key)."""
        self._focus_player()
        pyautogui.press("c")
        _speak("Subtitles toggled")
        return True

    def caption_size_up(self):
        """Increases caption font size (+ key)."""
        self._focus_player()
        pyautogui.press("=")
        _speak("Subtitle size increased")
        return True

    def caption_size_down(self):
        """Decreases caption font size (- key)."""
        self._focus_player()
        pyautogui.press("-")
        _speak("Subtitle size decreased")
        return True

    # ------------------ 13. YOUTUBE SHORTS CONTROLS ------------------
    def open_shorts(self):
        """Opens YouTube Shorts feed directly."""
        return self.open_feed("shorts")

    def next_short(self):
        """Swipes to next YouTube Short (Down arrow)."""
        self._focus_player()
        pyautogui.press("down")
        _speak("Next short")
        return True

    def previous_short(self):
        """Swipes to previous YouTube Short (Up arrow)."""
        self._focus_player()
        pyautogui.press("up")
        _speak("Previous short")
        return True

    def pause_short(self):
        """Pauses currently playing Short."""
        self._focus_player()
        pyautogui.press("k")
        _speak("Short paused")
        return True

    def resume_short(self):
        """Resumes currently playing Short."""
        self._focus_player()
        pyautogui.press("k")
        _speak("Short playing")
        return True

    def like_short(self):
        """Likes the currently playing YouTube Short."""
        self._focus_player()
        if AUTOMATION_AVAILABLE:
            try:
                hwnd = focus_youtube_player()
                rect = get_safe_window_rect(hwnd)
                win_left, win_top, win_right, win_bottom = rect
                win_w = win_right - win_left
                win_h = win_bottom - win_top

                # Shorts like button is on the right rail of the Short container
                like_x = win_left + int(win_w * 0.61)
                like_y = win_top + int(win_h * 0.54)
                pyautogui.click(like_x, like_y)
                _speak("Short liked")
                return True
            except Exception as e:
                logger.error(f"Error liking short: {e}")

        # Fallback shortcut
        pyautogui.press("l")
        _speak("Liked the short")
        return True

    # ------------------ 14. ENGAGEMENT & SOCIAL CONTROLS ------------------
    def like_video(self):
        """Likes the currently open video."""
        self._focus_player()
        if self.is_shorts:
            return self.like_short()

        if AUTOMATION_AVAILABLE:
            try:
                hwnd = focus_youtube_player()
                rect = get_safe_window_rect(hwnd)
                win_left, win_top, win_right, win_bottom = rect
                win_w = win_right - win_left
                win_h = win_bottom - win_top

                # Like button in normal YouTube view (right of channel details under player)
                like_x = win_left + int(win_w * 0.53)
                like_y = win_top + int(win_h * 0.74)
                pyautogui.click(like_x, like_y)
                _speak("Liked the video")
                return True
            except Exception as e:
                logger.error(f"Error clicking like: {e}")

        _speak("Video liked")
        return True

    def dislike_video(self):
        """Dislikes the currently open video."""
        self._focus_player()
        if AUTOMATION_AVAILABLE:
            try:
                hwnd = focus_youtube_player()
                rect = get_safe_window_rect(hwnd)
                win_left, win_top, win_right, win_bottom = rect
                win_w = win_right - win_left
                win_h = win_bottom - win_top

                dislike_x = win_left + int(win_w * 0.57)
                dislike_y = win_top + int(win_h * 0.74)
                pyautogui.click(dislike_x, dislike_y)
                _speak("Disliked the video")
                return True
            except Exception as e:
                logger.error(f"Error clicking dislike: {e}")

        _speak("Video disliked")
        return True

    def subscribe_channel(self):
        """Subscribes to the channel of the currently playing video."""
        self._focus_player()
        if AUTOMATION_AVAILABLE:
            try:
                hwnd = focus_youtube_player()
                rect = get_safe_window_rect(hwnd)
                win_left, win_top, win_right, win_bottom = rect
                win_w = win_right - win_left
                win_h = win_bottom - win_top

                # Subscribe button (black/white pill next to channel icon/name)
                sub_x = win_left + int(win_w * 0.38)
                sub_y = win_top + int(win_h * 0.74)
                pyautogui.click(sub_x, sub_y)
                _speak("Subscribed to channel")
                return True
            except Exception as e:
                logger.error(f"Error subscribing: {e}")

        _speak("Subscribed to channel")
        return True

    def copy_video_link(self):
        """Copies current YouTube video link to clipboard."""
        self._focus_player()
        try:
            import pyperclip
            pyautogui.hotkey("ctrl", "l")
            time.sleep(0.08)
            pyautogui.hotkey("ctrl", "c")
            time.sleep(0.05)
            pyautogui.press("escape")
            _speak("Video link copied to clipboard")
            return True
        except Exception as e:
            logger.error(f"Error copying link: {e}")
            _speak("Could not copy video link")
            return False

    def scroll_to_comments(self):
        """Scrolls down to the comments section."""
        self._focus_player()
        for _ in range(4):
            pyautogui.press("pagedown")
            time.sleep(0.05)
        _speak("Scrolled to comments")
        return True

    def scroll_to_video(self):
        """Scrolls back up to the video player."""
        self._focus_player()
        pyautogui.press("home")
        _speak("Scrolled back to video player")
        return True

    def scroll_to_description(self):
        """Scrolls down to the video description section."""
        self._focus_player()
        for _ in range(2):
            pyautogui.press("pagedown")
            time.sleep(0.05)
        _speak("Scrolled to description")
        return True

    # ------------------ 15. SCROLLING & AUTOSCROLL ------------------
    def scroll_feed(self, direction="down", amount=3):
        """Scrolls the YouTube feed or search results page."""
        self._focus_player()
        dir_lower = direction.lower().strip()
        if "top" in dir_lower:
            pyautogui.press("home")
            _speak("Scrolled to top")
            return True
        elif "bottom" in dir_lower:
            pyautogui.press("end")
            _speak("Scrolled to bottom")
            return True

        key = "pagedown" if "down" in dir_lower else "pageup"
        for _ in range(amount):
            pyautogui.press(key)
            time.sleep(0.06)
        _speak(f"Scrolled {direction}")
        return True

    def start_autoscroll(self, direction="down", interval=1.8):
        """Starts continuous hands-free autoscrolling."""
        if self.autoscroll_active:
            _speak("Autoscroll is already running")
            return True

        self.autoscroll_active = True
        self._focus_player()
        self.autoscroll_thread = threading.Thread(
            target=self._autoscroll_worker,
            args=(direction, interval),
            daemon=True
        )
        self.autoscroll_thread.start()
        _speak(f"Autoscroll {direction} started. Say stop autoscroll to stop.")
        return True

    def _autoscroll_worker(self, direction="down", interval=1.8):
        key = "pagedown" if direction == "down" else "pageup"
        while self.autoscroll_active:
            try:
                if AUTOMATION_AVAILABLE:
                    pyautogui.press(key)
                time.sleep(interval)
            except Exception:
                break

    def stop_autoscroll(self):
        """Stops continuous autoscrolling."""
        if self.autoscroll_active:
            self.autoscroll_active = False
            _speak("Autoscroll stopped")
        else:
            _speak("Autoscroll is not running")
        return True

    # ------------------ 16. STOP / CLOSE YOUTUBE ------------------
    def close_youtube(self):
        """Stops all monitors and closes the YouTube tab."""
        self.stop_monitoring()
        self.stop_autoscroll()
        close_current_tab("youtube")
        _speak("Closed YouTube")
        return True

    def stop_monitoring(self):
        """Cleans up background threads and state."""
        self.monitoring = False
        self.autoscroll_active = False
        self.is_playing = False
        self.youtube_active = False
        self.awaiting_search_query = False
        self.is_shorts = False

    # ------------------ 17. CENTRAL VOICE COMMAND DISPATCHER ------------------
    def handle_voice_commands(self, command):
        """
        Dispatches voice commands for YouTube.
        Returns True if handled, False otherwise.
        Supports rich natural synonyms, phonetics, compound commands, and numbers.
        """
        if not command:
            return False

        cmd = command.lower().strip()

        # Phonetic & typo normalizations
        cmd = re.sub(r'\b(?:frist|fst|1st)\b', 'first', cmd)
        cmd = re.sub(r'\bfast\b(?=\s+(?:video|videos|result|results|song|one)\b)', 'first', cmd)
        cmd = re.sub(r'\bplay\s+(?:the\s+)?fast\b', 'play first', cmd)
        cmd = re.sub(r'\b(?:sccond|secon|secnd)\b', 'second', cmd)
        cmd = re.sub(r'\b(?:thrid|thir)\b', 'third', cmd)
        cmd = re.sub(r'\b(?:fourt|forth)\b', 'fourth', cmd)
        cmd = re.sub(r'\b(?:fivth|fith)\b', 'fifth', cmd)
        cmd = re.sub(r'\b(?:scarch|serch|sarch)\b', 'search', cmd)
        cmd = re.sub(r'\b(?:vedio|vidio|vdo)\b', 'video', cmd)
        cmd = re.sub(r'\byou tube\b', 'youtube', cmd)
        cmd = re.sub(r'\bshortes|shortz\b', 'shorts', cmd)
        cmd = re.sub(r'\bply\b', 'play', cmd)

        # Context check
        is_yt_context = (
            self.youtube_active
            or is_youtube_active()
            or get_current_site() == "youtube"
            or "youtube" in cmd
            or self.is_shorts
        )

        # 0. If awaiting query after "open youtube" or "search another video" prompt:
        if self.awaiting_search_query:
            self.awaiting_search_query = False
            clean_q = cmd
            for prefix in [
                "search on youtube for", "search on youtube", "search for",
                "search and play", "search and run", "search",
                "play me", "play song", "play video", "play music", "play",
                "listen to", "put on", "watch video", "watch",
                "find for", "find", "see", "show", "open"
            ]:
                if clean_q.startswith(prefix + " "):
                    clean_q = clean_q[len(prefix):].strip()
                    break
            clean_q = clean_q.replace("on youtube", "").replace("youtube", "").strip()
            clean_q = re.sub(r'^(?:for|about|a|an|the)\s+', '', clean_q).strip()

            if clean_q and clean_q not in ["nothing", "cancel", "stop", "never mind", "close"]:
                return self.play_song(clean_q)

        # 1. CLOSE YOUTUBE
        if any(p in cmd for p in ["close youtube", "stop youtube", "exit youtube", "quit youtube"]):
            return self.close_youtube()

        # 2. DEDICATED FEEDS (Shorts, Trending, Subscriptions, History, Library, Watch Later, Liked, Music)
        if any(p in cmd for p in [
            "open shorts", "youtube shorts", "watch shorts", "go to shorts", "play shorts", "show shorts",
            "open youtube shorts", "shorts"
        ]) and (is_yt_context or "shorts" in cmd):
            if cmd in ["shorts", "open shorts", "youtube shorts", "watch shorts", "play shorts", "show shorts", "open youtube shorts"]:
                return self.open_shorts()

        feed_triggers = {
            "trending": ["open trending", "youtube trending", "explore youtube", "trending videos", "go to trending"],
            "subscriptions": ["open subscriptions", "my subscriptions", "youtube subscriptions", "go to subscriptions", "show subscriptions"],
            "history": ["open history", "watch history", "youtube history", "view history", "show history"],
            "library": ["open library", "my library", "youtube library", "open you feed", "open you tab", "my playlists"],
            "watch later": ["open watch later", "watch later", "show watch later"],
            "liked": ["open liked videos", "liked videos", "my liked videos", "show liked videos"],
            "music": ["open youtube music", "youtube music"],
            "home": ["youtube home", "youtube homepage", "go to youtube home", "open youtube home"]
        }
        for feed_name, patterns in feed_triggers.items():
            if any(p in cmd for p in patterns):
                return self.open_feed(feed_name)

        # 3. OPEN YOUTUBE (Standalone or Compound: "open youtube and play believer", "open youtube cats")
        open_yt_triggers = [
            "open youtube", "launch youtube", "start youtube",
            "go to youtube", "access youtube", "show youtube", "play youtube"
        ]
        for trig in open_yt_triggers:
            if cmd == trig:
                return self.open_youtube()
            elif cmd.startswith(trig):
                sub = cmd[len(trig):].strip()
                # Clean out tab-targeting phrases like "in other tab", "other tab", "in another tab", "new tab"
                sub = re.sub(r'\b(?:in\s+)?(?:other|another|new|next)\s+tab\b', '', sub).strip()
                for conn in [
                    "and play", "and search for", "and search and play", "and search",
                    "and watch", "and run", "and look for", "and",
                    "play me", "play song", "play video", "play",
                    "search for", "search and play", "search",
                    "watch video", "watch", "listen to"
                ]:
                    if sub.startswith(conn + " "):
                        sub = sub[len(conn):].strip()
                        break
                    elif sub == conn:
                        sub = ""
                        break
                sub = re.sub(r'^(?:for|about|a|an|the)\s+', '', sub).strip()
                if sub in ["any video", "any song", "a video", "a song", "some video", "some song", "anything", "random video", "any", "some"]:
                    sub = "popular trending songs"
                if sub:
                    return self.open_youtube(target_to_play=sub)
                else:
                    return self.open_youtube()

        # 4. SKIP AD & AUTO-SKIP TOGGLE
        if any(p in cmd for p in ["enable auto skip", "turn on auto skip", "auto skip on"]):
            return self.toggle_auto_skip(True)
        if any(p in cmd for p in ["disable auto skip", "turn off auto skip", "auto skip off"]):
            return self.toggle_auto_skip(False)

        if any(p in cmd for p in ["skip ad", "skip the ad", "skip ads", "skip advertisement", "skip promo", "add skip"]):
            return self.skip_ad(announce=True)
        if cmd in ["skip", "skip it"]:
            return self.skip_ad(announce=True)

        # 5. SHORTS CONTROLS (Swipe, Next, Previous, Like, Pause)
        if self.is_shorts or "short" in cmd or "reel" in cmd:
            if any(p in cmd for p in ["next short", "next reel", "swipe up", "scroll short down", "another short"]):
                return self.next_short()
            if any(p in cmd for p in ["previous short", "prev short", "last short", "swipe down", "scroll short up"]):
                return self.previous_short()
            if any(p in cmd for p in ["like short", "like this short", "thumbs up short"]):
                return self.like_short()
            if any(p in cmd for p in ["pause short", "stop short"]):
                return self.pause_short()
            if any(p in cmd for p in ["play short", "resume short", "continue short"]):
                return self.resume_short()

        # 6. READ SEARCH RESULTS ("what are the results", "read results", "show results", "list results")
        if is_yt_context and any(p in cmd for p in ["read results", "what are the results", "show results", "list results", "tell me the results", "what are the options"]):
            return self.read_results(count=3)

        # 7. FOCUS SEARCH BAR ("focus search bar", "search bar", "type in search")
        if is_yt_context and any(p in cmd for p in ["focus search", "search bar", "type in search", "focus search bar"]):
            return self.focus_search_bar()

        # 8. SEARCH ANOTHER VIDEO / SEARCH SOMETHING ELSE (Contextual)
        if any(p in cmd for p in ["search another video", "search something else", "find another video", "search another song", "change video", "play another video", "play another song"]):
            m = re.search(r'(?:search another video|search something else|find another video|search another song|change video to)\s+(.+)', cmd)
            q = m.group(1).strip() if m else None
            return self.search_another(q)

        # 9. ENGAGEMENT & SOCIAL (Like, Dislike, Subscribe, Copy Link, Comments, Description)
        if is_yt_context:
            if any(p in cmd for p in ["like video", "like the video", "like this video", "thumbs up", "i like this video", "i like this"]):
                return self.like_video()
            if any(p in cmd for p in ["dislike video", "dislike the video", "dislike this video", "thumbs down"]):
                return self.dislike_video()
            if any(p in cmd for p in ["subscribe to channel", "subscribe channel", "subscribe"]):
                return self.subscribe_channel()
            if any(p in cmd for p in ["copy link", "copy video link", "copy url", "share video", "share this video"]):
                return self.copy_video_link()
            if any(p in cmd for p in ["show comments", "scroll to comments", "read comments", "open comments", "comments"]):
                return self.scroll_to_comments()
            if any(p in cmd for p in ["back to video", "top of video", "scroll to video", "scroll back to video"]):
                return self.scroll_to_video()
            if any(p in cmd for p in ["show description", "open description", "video description", "description"]):
                return self.scroll_to_description()

        # 10. LOOP & AUTOPLAY
        if is_yt_context:
            if any(p in cmd for p in ["loop video", "loop the video", "repeat video", "repeat song", "loop song", "toggle loop", "repeat on", "repeat off", "loop"]):
                return self.toggle_loop()
            if any(p in cmd for p in ["toggle autoplay", "turn on autoplay", "turn off autoplay", "autoplay on", "autoplay off", "autoplay"]):
                return self.toggle_autoplay()

        # 11. CHAPTER NAVIGATION
        if is_yt_context:
            if any(p in cmd for p in ["next chapter", "skip chapter"]):
                return self.next_chapter()
            if any(p in cmd for p in ["previous chapter", "last chapter", "prev chapter"]):
                return self.previous_chapter()

        # 12. PERCENTAGE JUMPING (e.g. "jump to 50%", "go to 50%", "jump to middle", "jump to start", "jump to end")
        if is_yt_context:
            pct_m = re.search(r'(?:jump to|seek to|go to|set to)\s+(\d{1,3})\s*(?:%|percent)', cmd)
            if pct_m:
                return self.seek_percent(int(pct_m.group(1)))

            if any(p in cmd for p in ["jump to middle", "middle of video", "jump to half", "halfway", "go to middle"]):
                return self.seek_percent(50)
            if any(p in cmd for p in ["jump to end", "go to end", "end of video"]):
                return self.seek_percent(100)
            if any(p in cmd for p in ["jump to start", "go to start", "beginning of video"]):
                return self.seek_percent(0)

        # 13. SELECTING SEARCH RESULTS ("play the first result", "play second video", "select third video", "play 1st", "play 2nd")
        result_keywords = ["result", "results", "video", "videos", "song", "one", "it", "that", "this"]
        action_keywords = ["play", "start", "run", "open", "select", "choose", "watch", "click", "see", "show"]
        has_action = any(w in cmd for w in action_keywords)
        has_noun = any(w in cmd for w in result_keywords)

        # Direct selection when on search results
        if is_yt_context and cmd in ["play", "play it", "play that", "play this", "play video", "play song", "open it", "run it", "start it", "see video", "watch it", "play the video", "play the result"]:
            if not self.is_playing or self.cached_results:
                return self.play_result(1)
            else:
                return self.resume()

        if has_action and (has_noun or any(ord_w in cmd for ord_w in ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "last", "1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th", "10th"])):
            idx = 1
            if "last" in cmd:
                idx = max(1, len(self.cached_results)) if self.cached_results else 10
            elif any(w in cmd for w in ["second", "2nd", " 2 "]): idx = 2
            elif any(w in cmd for w in ["third", "3rd", " 3 "]): idx = 3
            elif any(w in cmd for w in ["fourth", "4th", " 4 "]): idx = 4
            elif any(w in cmd for w in ["fifth", "5th", " 5 "]): idx = 5
            elif any(w in cmd for w in ["sixth", "6th", " 6 "]): idx = 6
            elif any(w in cmd for w in ["seventh", "7th", " 7 "]): idx = 7
            elif any(w in cmd for w in ["eighth", "8th", " 8 "]): idx = 8
            elif any(w in cmd for w in ["ninth", "9th", " 9 "]): idx = 9
            elif any(w in cmd for w in ["tenth", "10th", " 10 "]): idx = 10

            # Verify this is positional (not "play video alan walker")
            if any(ord_w in cmd for ord_w in ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "last", "1st", "2nd", "3rd", "4th", "5th", "that", "this", "the", "it"]):
                if not any(k in cmd for k in ["search", "download"]):
                    if not any(prep in cmd for prep in ["by", "of", "from"]):
                        return self.play_result(idx)

        # 14. SEARCH AND RUN/PLAY VIDEO (e.g. "search and play Believer", "search Believer and run it")
        if "search" in cmd and any(k in cmd for k in ["and play", "and run", "run that", "run it", "play that", "play it"]):
            q = cmd
            for phrase in [
                "search and play", "search and run", "search for", "search",
                "and play that video", "and play the video", "and run that video",
                "and run the video", "and play it", "and run it", "and play",
                "and run", "play that video", "run that video", "play it", "run it"
            ]:
                q = q.replace(phrase, " ")
            q = q.replace("on youtube", "").replace("youtube", "").strip()
            q = re.sub(r'^(?:for|about|a|an|the)\s+', '', q).strip()
            if q:
                return self.play_song(q)

        # 15. SEARCH ONLY (e.g. "search on youtube for cats", "find Imagine Dragons on youtube")
        search_triggers = [
            "search on youtube for", "search on youtube", "find on youtube",
            "look up on youtube", "search youtube for", "search youtube",
            "search for", "find for", "look for"
        ]
        for trig in search_triggers:
            if trig in cmd:
                q = cmd.replace(trig, "").strip()
                q = q.replace("on youtube", "").replace("youtube", "").strip()
                q = re.sub(r'^(?:for|about|a|an|the)\s+', '', q).strip()
                if q and is_yt_context:
                    return self.search_song(q)

        if cmd.startswith("search ") or cmd.startswith("find ") or cmd.startswith("look for "):
            if is_yt_context:
                q = re.sub(r'^(?:search|find|look for)\s+(?:for\s+)?', '', cmd)
                q = q.replace("on youtube", "").replace("youtube", "").strip()
                q = re.sub(r'^(?:for|about|a|an|the)\s+', '', q).strip()
                if q:
                    return self.search_song(q)

        # 16. PLAY / RESUME / PAUSE CONTROLS
        # Pause
        if any(phrase in cmd for phrase in ["pause video", "pause the video", "stop the video", "stop video", "freeze video", "freeze"]):
            return self.pause()
        if cmd in ["pause", "hold on"]:
            return self.pause()

        # Resume / Unpause
        if any(phrase in cmd for phrase in ["resume video", "resume the video", "unpause", "unpause video", "start playing", "continue playing", "continue video"]):
            return self.resume()
        if cmd in ["resume", "play"]:
            if self.is_playing and not self.cached_results:
                return self.resume()
            elif is_yt_context:
                return self.play_result(1)

        # Replay / Restart
        if any(p in cmd for p in ["restart video", "replay video", "start over", "play from beginning", "replay", "restart"]):
            return self.restart_video()

        # 17. PLAY SONG / VIDEO (DIRECT SEARCH-AND-PLAY)
        # "play believer", "listen to alan walker", "start bohemian rhapsody", "put on coldplay", "play any video"
        play_prefixes = ["play me", "play song", "play video", "play music", "play", "listen to", "put on", "watch video", "watch"]
        for prefix in play_prefixes:
            if cmd.startswith(prefix + " ") or cmd == prefix:
                raw_target = cmd[len(prefix):].replace("on youtube", "").replace("youtube", "").strip()
                if raw_target.lower() in [
                    "any video", "any song", "a video", "a song", "some video", "some song",
                    "anything", "random video", "any", "some", "video", "song"
                ]:
                    target = "popular trending songs"
                else:
                    target = re.sub(r'^(?:for|about|a|an|the)\s+', '', raw_target).strip()
                    if target.lower() in [
                        "any video", "any song", "a video", "a song", "some video", "some song",
                        "anything", "random video", "any", "some", "video", "song"
                    ]:
                        target = "popular trending songs"

                if target in ["it", "that", "this", "the video", "the result", "result", "first", "the first"]:
                    if is_yt_context and self.cached_results:
                        return self.play_result(1)
                    else:
                        return self.play_song("popular trending songs")
                elif target:
                    return self.play_song(target)

        # 18. NEXT / PREVIOUS VIDEO
        if any(p in cmd for p in ["next video", "play next video", "play next", "skip to next", "next song", "next track"]):
            return self.next_video()
        if cmd == "next":
            if self.is_shorts:
                return self.next_short()
            return self.next_video()

        if any(p in cmd for p in ["previous video", "play previous video", "play previous", "previous song", "last video"]):
            return self.previous_video()
        if cmd in ["previous", "prev"]:
            if self.is_shorts:
                return self.previous_short()
            return self.previous_video()

        # 19. NAVIGATION & REFRESH
        if any(p in cmd for p in ["go back", "return to results", "back to results", "back to search", "previous page", "return"]):
            return self.go_back()
        if cmd == "back":
            return self.go_back()

        if any(p in cmd for p in ["go forward", "forward page"]):
            return self.go_forward()

        if any(p in cmd for p in ["refresh page", "reload page", "refresh youtube", "reload youtube"]):
            return self.refresh_page()

        # 20. VOLUME CONTROLS
        if any(p in cmd for p in ["volume up", "increase volume", "louder", "turn it up", "raise volume"]):
            return self.volume_up(3)

        if any(p in cmd for p in ["volume down", "decrease volume", "lower volume", "quieter", "turn it down", "reduce volume"]):
            return self.volume_down(3)

        if any(p in cmd for p in ["mute", "unmute", "silence", "toggle mute"]):
            return self.mute()

        if any(p in cmd for p in ["max volume", "maximum volume", "full volume", "100% volume"]):
            return self.max_volume()

        if any(p in cmd for p in ["half volume", "50% volume", "medium volume", "fifty percent volume"]):
            return self.half_volume()

        if any(p in cmd for p in ["low volume", "minimum volume", "20% volume", "twenty percent volume"]):
            return self.low_volume()

        # 21. FULLSCREEN & VIEW MODES
        if any(p in cmd for p in ["fullscreen", "full screen", "toggle fullscreen", "exit fullscreen"]):
            return self.toggle_fullscreen()

        if any(p in cmd for p in ["theater mode", "theatre mode", "wide mode", "cinema mode"]):
            return self.theater_mode()

        if any(p in cmd for p in ["miniplayer", "mini player", "picture in picture"]):
            return self.miniplayer()

        # 22. PLAYBACK SPEED
        if any(p in cmd for p in ["speed up", "faster", "play faster", "increase speed"]):
            return self.speed_up()

        if any(p in cmd for p in ["slow down", "slower", "play slower", "decrease speed"]):
            return self.slow_down()

        if any(p in cmd for p in ["normal speed", "reset speed", "default speed", "1x speed", "regular speed"]):
            return self.normal_speed()

        if any(p in cmd for p in ["2x speed", "double speed", "two x speed", "speed 2x"]):
            return self.set_speed(2.0)

        if any(p in cmd for p in ["1.5x speed", "1.5 speed", "one point five speed", "one and a half speed"]):
            return self.set_speed(1.5)

        if any(p in cmd for p in ["1.25x speed", "1.25 speed"]):
            return self.set_speed(1.25)

        if any(p in cmd for p in ["1.75x speed", "1.75 speed"]):
            return self.set_speed(1.75)

        if any(p in cmd for p in ["0.5x speed", "half speed", "0.5 speed"]):
            return self.set_speed(0.5)

        if any(p in cmd for p in ["0.75x speed", "0.75 speed"]):
            return self.set_speed(0.75)

        if any(p in cmd for p in ["0.25x speed", "quarter speed", "0.25 speed"]):
            return self.set_speed(0.25)

        # 23. SEEKING (FORWARD & REWIND)
        # Custom forward amounts
        fwd_m = re.search(r'(?:forward|skip ahead|skip forward)\s+(\d+)\s*(?:second|seconds|sec|secs)?', cmd)
        if fwd_m:
            return self.seek_forward(int(fwd_m.group(1)))

        fwd_min_m = re.search(r'(?:forward|skip ahead|skip forward)\s+(\d+)\s*(?:minute|minutes|min|mins)', cmd)
        if fwd_min_m:
            return self.seek_forward(int(fwd_min_m.group(1)) * 60)

        if any(p in cmd for p in ["forward 30 seconds", "30 seconds forward", "skip 30 seconds"]):
            return self.seek_forward(30)
        if any(p in cmd for p in ["forward 20 seconds", "20 seconds forward", "skip 20 seconds"]):
            return self.seek_forward(20)
        if any(p in cmd for p in ["forward 1 minute", "skip 1 minute", "1 minute forward"]):
            return self.seek_forward(60)
        if any(p in cmd for p in ["forward 5 seconds", "5 seconds forward", "skip 5 seconds"]):
            return self.seek_forward(5)
        if any(p in cmd for p in ["forward", "fast forward", "skip forward", "10 seconds forward", "forward 10 seconds"]):
            return self.seek_forward(10)

        # Custom rewind amounts
        rew_m = re.search(r'(?:rewind|go back|backward)\s+(\d+)\s*(?:second|seconds|sec|secs)?', cmd)
        if rew_m:
            return self.seek_backward(int(rew_m.group(1)))

        rew_min_m = re.search(r'(?:rewind|go back|backward)\s+(\d+)\s*(?:minute|minutes|min|mins)', cmd)
        if rew_min_m:
            return self.seek_backward(int(rew_min_m.group(1)) * 60)

        if any(p in cmd for p in ["rewind 30 seconds", "30 seconds back", "go back 30 seconds"]):
            return self.seek_backward(30)
        if any(p in cmd for p in ["rewind 20 seconds", "20 seconds back", "go back 20 seconds"]):
            return self.seek_backward(20)
        if any(p in cmd for p in ["rewind 1 minute", "1 minute back", "go back 1 minute"]):
            return self.seek_backward(60)
        if any(p in cmd for p in ["rewind 5 seconds", "5 seconds back", "go back 5 seconds"]):
            return self.seek_backward(5)
        if any(p in cmd for p in ["rewind", "go back 10 seconds", "10 seconds back", "rewind 10 seconds", "backward"]):
            return self.seek_backward(10)

        # 24. CAPTIONS / SUBTITLES
        if any(p in cmd for p in ["caption size up", "captions bigger", "increase subtitle size", "bigger subtitles"]):
            return self.caption_size_up()

        if any(p in cmd for p in ["caption size down", "captions smaller", "decrease subtitle size", "smaller subtitles"]):
            return self.caption_size_down()

        if any(p in cmd for p in [
            "captions", "subtitles", "turn on captions", "turn off captions",
            "turn on subtitles", "turn off subtitles", "toggle captions", "toggle subtitles", "cc"
        ]):
            return self.toggle_captions()

        # 25. SCROLLING & AUTOSCROLL
        if any(p in cmd for p in ["stop autoscroll", "stop scroll", "stop scrolling", "disable autoscroll"]):
            return self.stop_autoscroll()

        if any(p in cmd for p in ["start autoscroll", "autoscroll", "auto scroll"]):
            direction = "up" if "up" in cmd else "down"
            return self.start_autoscroll(direction=direction)

        if "scroll" in cmd or cmd in ["go to top", "go to bottom", "page top", "page bottom"]:
            if "top" in cmd:
                return self.scroll_feed("top", 1)
            if "bottom" in cmd:
                return self.scroll_feed("bottom", 1)
            if "up" in cmd:
                return self.scroll_feed("up", 3)
            if "down" in cmd or cmd == "scroll":
                return self.scroll_feed("down", 3)

        return False


# ===================== GLOBAL INSTANCE & HELPERS =====================
yt_automation = YouTubeAutomation()


def open_youtube(target_to_play=None):
    """Opens YouTube and announces ready (or plays target if specified)."""
    return yt_automation.open_youtube(target_to_play=target_to_play)


def auto_play_song(song_name):
    """Direct search and play a song on YouTube."""
    return yt_automation.play_song(song_name)


def handle_youtube_command(command):
    """
    Direct dispatcher for voice commands related to YouTube.
    Returns True if handled, False otherwise.
    """
    return yt_automation.handle_voice_commands(command)


def is_youtube_active():
    """Checks if YouTube is currently active in browser or stack."""
    if get_current_site() == "youtube":
        return True
    return yt_automation.youtube_active
