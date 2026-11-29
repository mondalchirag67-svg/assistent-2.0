

import datetime
import os
import threading
import time
import psutil

class JarvisBridge:
    def __init__(self):
        self._lock = threading.Lock()
        self.state = "idle"  # "idle", "listening", "processing", "speaking"
        self.last_user_input = ""
        self.last_jarvis_speech = "All systems online and ready, sir."
        self.last_speech_finished_at = 0.0
        self.active_command = ""
        self.command_queue = None
        self.listening_event = None
        self.mic_enabled = False  # Mic stays OFF by default until user clicks Listen in the UI
        self.busy_processing = False
        self.exam_mode = False
        self.speaking_lang = "en"
        self.logs = [
            {"time": datetime.datetime.now().strftime("%H:%M:%S"), "ts": time.time(), "speaker": "system", "text": "JARVIS v2.0 Core Initialized"},
            {"time": datetime.datetime.now().strftime("%H:%M:%S"), "ts": time.time(), "speaker": "jarvis", "text": "All systems online and ready, sir."}
        ]
        self._prev_net = psutil.net_io_counters()
        self._prev_time = time.time()
        self.net_upload_kbps = 0.0
        self.net_download_kbps = 0.0
        self.weather_data = None
        self._last_weather_fetch = 0
        self._fetching_weather = False

    def set_weather_data(self, data):
        with self._lock:
            self.weather_data = data
            self._last_weather_fetch = time.time()

    def get_weather(self, city=None, lat=None, lon=None):
        try:
            from head.weather_engine import get_weather_data
            data = get_weather_data(city_name=city, lat=lat, lon=lon)
            self.set_weather_data(data)
            return data
        except Exception as e:
            print(f"Weather bridge notice: {e}")
            return self.weather_data

    def _async_fetch_weather(self):
        if self._fetching_weather:
            return
        self._fetching_weather = True
        def worker():
            try:
                from head.weather_engine import get_weather_data
                w = get_weather_data()
                self.set_weather_data(w)
            except Exception:
                pass
            finally:
                self._fetching_weather = False
        threading.Thread(target=worker, daemon=True).start()

    def register_command_queue(self, queue_obj):
        with self._lock:
            self.command_queue = queue_obj

    def register_listening_event(self, event_obj):
        with self._lock:
            self.listening_event = event_obj

    def set_mic_enabled(self, enabled: bool) -> bool:
        with self._lock:
            self.mic_enabled = bool(enabled)
            if not self.mic_enabled:
                if self.state == "listening":
                    self.state = "processing" if self.busy_processing else "idle"
            else:
                ev_ok = (self.listening_event is None) or self.listening_event.is_set()
                if not self.busy_processing and ev_ok and self.state != "speaking":
                    self.state = "listening"
            msg = "Microphone listening started" if self.mic_enabled else "Microphone listening stopped"
            self.logs.append({
                "time": datetime.datetime.now().strftime("%H:%M:%S"),
                "ts": time.time(),
                "speaker": "system",
                "text": msg,
            })
            if len(self.logs) > 30:
                self.logs.pop(0)
            return self.mic_enabled

    def is_listening_allowed(self):
        with self._lock:
            if not self.mic_enabled:
                return False
            if self.busy_processing:
                return False
            if self.listening_event is not None and not self.listening_event.is_set():
                return False
            return True

    def begin_task(self, user_text=""):
        with self._lock:
            self.busy_processing = True
            self.state = "processing"
            if user_text:
                self.active_command = str(user_text).strip()
            if self.listening_event is not None:
                self.listening_event.clear()

    def end_task(self):
        with self._lock:
            self.busy_processing = False
            self.active_command = ""
            if self.state != "speaking":
                self.state = "listening" if self.mic_enabled else "idle"
            ev = self.listening_event
        if ev is not None:
            ev.set()

    def set_state(self, state):
        with self._lock:
            if state == "listening":
                if not self.mic_enabled or self.busy_processing:
                    return
                if self.listening_event is not None and not self.listening_event.is_set():
                    return
            self.state = state

    def set_user_input(self, text):
        if not text:
            return
        with self._lock:
            self.last_user_input = str(text).strip()
            self.busy_processing = True
            self.state = "processing"
            if self.listening_event is not None:
                self.listening_event.clear()
            self.logs.append({
                "time": datetime.datetime.now().strftime("%H:%M:%S"),
                "ts": time.time(),
                "speaker": "user",
                "text": str(text).strip()
            })
            if len(self.logs) > 30:
                self.logs.pop(0)

    def set_jarvis_speech(self, text, is_speaking=True):
        if not text:
            return
        with self._lock:
            self.last_jarvis_speech = str(text).strip()
            if is_speaking:
                self.state = "speaking"
            elif not self.busy_processing:
                self.state = "idle"
            self.logs.append({
                "time": datetime.datetime.now().strftime("%H:%M:%S"),
                "ts": time.time(),
                "speaker": "jarvis",
                "text": str(text).strip()
            })
            if len(self.logs) > 30:
                self.logs.pop(0)

    def finish_speech(self):
        with self._lock:
            self.last_speech_finished_at = time.time()
            if self.state == "speaking":
                self.state = "processing" if self.busy_processing else "idle"

    def submit_command(self, cmd_text):
        """Called when a command is submitted from the Web UI."""
        clean_cmd = str(cmd_text).strip()
        if not clean_cmd:
            return False
        with self._lock:
            self.last_user_input = clean_cmd
            self.busy_processing = True
            self.active_command = clean_cmd
            self.state = "processing"
            if self.listening_event is not None:
                self.listening_event.clear()
            self.logs.append({
                "time": datetime.datetime.now().strftime("%H:%M:%S"),
                "ts": time.time(),
                "speaker": "user",
                "text": clean_cmd
            })
            if len(self.logs) > 30:
                self.logs.pop(0)
            if self.command_queue is not None:
                self.command_queue.put(clean_cmd)
                return True
        return False

    def clear_logs(self):
        with self._lock:
            self.logs.clear()

    def update_network_stats(self):
        try:
            curr_net = psutil.net_io_counters()
            curr_time = time.time()
            elapsed = curr_time - self._prev_time
            if elapsed >= 0.5:
                bytes_sent = curr_net.bytes_sent - self._prev_net.bytes_sent
                bytes_recv = curr_net.bytes_recv - self._prev_net.bytes_recv
                self.net_upload_kbps = max(0.0, round((bytes_sent / elapsed) / 1024, 1))
                self.net_download_kbps = max(0.0, round((bytes_recv / elapsed) / 1024, 1))
                self._prev_net = curr_net
                self._prev_time = curr_time
        except Exception:
            pass

    def get_telemetry(self):
        self.update_network_stats()

        try:
            cpu_p = psutil.cpu_percent(interval=None)
        except Exception:
            cpu_p = 18.0

        try:
            vmem = psutil.virtual_memory()
            ram_p = vmem.percent
            ram_used = round(vmem.used / (1024 ** 3), 1)
            ram_total = round(vmem.total / (1024 ** 3), 1)
        except Exception:
            ram_p = 45.0
            ram_used = 7.2
            ram_total = 16.0

        try:
            disk = psutil.disk_usage("C:\\")
            disk_p = disk.percent
            disk_used = round(disk.used / (1024 ** 3), 1)
            disk_total = round(disk.total / (1024 ** 3), 1)
        except Exception:
            disk_p = 62.0
            disk_used = 120.0
            disk_total = 512.0

        try:
            battery = psutil.sensors_battery()
            battery_p = round(battery.percent) if battery else 100
        except Exception:
            battery_p = 100

        # Refresh weather every 5 minutes asynchronously
        if (time.time() - self._last_weather_fetch) > 300 or self.weather_data is None:
            self._async_fetch_weather()

        now = datetime.datetime.now()

        with self._lock:
            return {
                "state": self.state,
                "mic_enabled": self.mic_enabled,
                "last_user_input": self.last_user_input,
                "last_jarvis_speech": self.last_jarvis_speech,
                "active_command": self.active_command,
                "exam_mode": self.exam_mode,
                "logs": list(self.logs[-10:]),
                "weather": self.weather_data,
                "time_str": now.strftime("%H:%M:%S"),
                "date_str": now.strftime("%A, %d %B %Y").upper(),
                "day_num": now.day,
                "cpu_percent": cpu_p,
                "cpu_cores": psutil.cpu_count(logical=True) or 8,
                "ram_percent": ram_p,
                "ram_used_gb": ram_used,
                "ram_total_gb": ram_total,
                "disk_percent": disk_p,
                "disk_used_gb": disk_used,
                "disk_total_gb": disk_total,
                "battery_percent": battery_p,
                "net_upload_kbps": self.net_upload_kbps,
                "net_download_kbps": self.net_download_kbps,
            }


# Singleton bridge instance
bridge = JarvisBridge()
