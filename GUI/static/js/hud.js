// GUI/static/js/hud.js
// JARVIS v2.0 Modern Glassmorphic Dashboard Controller

class SciFiAudio {
    constructor() {
        this.ctx = null;
        this.enabled = true;
    }

    init() {
        if (!this.ctx) {
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (AudioCtx) this.ctx = new AudioCtx();
        }
        if (this.ctx && this.ctx.state === 'suspended') {
            this.ctx.resume();
        }
    }

    playClick() {
        if (!this.enabled) return;
        this.init();
        if (!this.ctx) return;
        const now = this.ctx.currentTime;
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(1600, now);
        osc.frequency.exponentialRampToValueAtTime(750, now + 0.04);
        gain.gain.setValueAtTime(0.06, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.04);
        osc.connect(gain);
        gain.connect(this.ctx.destination);
        osc.start(now);
        osc.stop(now + 0.05);
    }

    playChirp() {
        if (!this.enabled) return;
        this.init();
        if (!this.ctx) return;
        const now = this.ctx.currentTime;
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(880, now);
        osc.frequency.linearRampToValueAtTime(1900, now + 0.07);
        gain.gain.setValueAtTime(0.06, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.08);
        osc.connect(gain);
        gain.connect(this.ctx.destination);
        osc.start(now);
        osc.stop(now + 0.09);
    }
}

let sfx = new SciFiAudio();
let currentJarvisState = 'idle';
let currentMicEnabled = false;
let lastRecordedSpeech = '';
let sparkHistory = [22, 26, 24, 30, 34, 28, 36, 40, 33, 29, 38, 44, 39, 31, 35, 42, 37, 30, 34, 29];

// ================= AMBIENT STARS / PARTICLES =================
function initBackgroundCanvas() {
    const canvas = document.getElementById('bg-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    let w = (canvas.width = window.innerWidth);
    let h = (canvas.height = window.innerHeight);

    window.addEventListener('resize', () => {
        w = canvas.width = window.innerWidth;
        h = canvas.height = window.innerHeight;
    });

    const dots = Array.from({ length: 45 }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        r: Math.random() * 1.4 + 0.4,
        vx: (Math.random() - 0.5) * 0.25,
        vy: (Math.random() - 0.5) * 0.25,
    }));

    function draw() {
        ctx.clearRect(0, 0, w, h);
        for (const d of dots) {
            d.x += d.vx;
            d.y += d.vy;
            if (d.x < 0) d.x = w;
            if (d.x > w) d.x = 0;
            if (d.y < 0) d.y = h;
            if (d.y > h) d.y = 0;
            ctx.beginPath();
            ctx.arc(d.x, d.y, d.r, 0, Math.PI * 2);
            ctx.fillStyle = 'rgba(56, 189, 248, 0.35)';
            ctx.fill();
        }
        requestAnimationFrame(draw);
    }
    draw();
}

// ================= SIDEBAR NAVIGATION =================
function switchView(viewName) {
    document.querySelectorAll('.nav-item').forEach((btn) => {
        btn.classList.toggle('active', btn.dataset.view === viewName);
    });
    document.querySelectorAll('.view-section').forEach((sec) => {
        sec.classList.toggle('active', sec.id === `view-${viewName}`);
    });
    sfx.playClick();
}

function initSidebarNav() {
    document.querySelectorAll('#sidebar-nav .nav-item').forEach((btn) => {
        btn.addEventListener('click', () => switchView(btn.dataset.view));
    });
}

// ================= DYNAMIC GREETING & LIVE CLOCK =================
function updateHeroClockAndGreeting() {
    const now = new Date();
    const hours = now.getHours();
    const greetEl = document.getElementById('hero-greeting');
    const sunEl = document.getElementById('hero-sun-icon');

    if (greetEl) {
        if (hours >= 5 && hours < 12) {
            greetEl.innerText = 'Good Morning!';
            if (sunEl) sunEl.innerText = '☀️';
        } else if (hours >= 12 && hours < 17) {
            greetEl.innerText = 'Good Afternoon!';
            if (sunEl) sunEl.innerText = '🌤️';
        } else if (hours >= 17 && hours < 21) {
            greetEl.innerText = 'Good Evening!';
            if (sunEl) sunEl.innerText = '🌇';
        } else {
            greetEl.innerText = 'Good Night!';
            if (sunEl) sunEl.innerText = '🌙';
        }
    }

    const clockEl = document.getElementById('hero-clock');
    if (clockEl) {
        const ampm = hours >= 12 ? 'PM' : 'AM';
        const h12 = hours % 12 || 12;
        const mins = String(now.getMinutes()).padStart(2, '0');
        clockEl.innerHTML = `${h12}:${mins} <small>${ampm}</small>`;
    }

    const dateEl = document.getElementById('hero-date');
    if (dateEl) {
        dateEl.innerText = now.toLocaleDateString('en-US', {
            weekday: 'short',
            month: 'short',
            day: 'numeric',
            year: 'numeric',
        });
    }
}

// ================= AUDIO WAVEFORM BARS =================
const NUM_MAIN_BARS = 34;
const NUM_MINI_BARS = 22;
let wavePhase = 0;

function initWaveforms() {
    const mainWrap = document.getElementById('waveform-bars');
    if (mainWrap) {
        mainWrap.innerHTML = '';
        for (let i = 0; i < NUM_MAIN_BARS; i++) {
            const bar = document.createElement('div');
            bar.className = 'wf-bar';
            mainWrap.appendChild(bar);
        }
    }
    const miniWrap = document.getElementById('sidebar-mini-wave');
    if (miniWrap) {
        miniWrap.innerHTML = '';
        for (let i = 0; i < NUM_MINI_BARS; i++) {
            const bar = document.createElement('div');
            bar.className = 'mini-bar';
            miniWrap.appendChild(bar);
        }
    }
}

function animateWaveforms() {
    wavePhase += 0.16;
    const isSpeaking = currentJarvisState === 'speaking';
    const isListening = currentJarvisState === 'listening';
    const isProcessing = currentJarvisState === 'processing';

    const mainBars = document.querySelectorAll('#waveform-bars .wf-bar');
    const mid = (mainBars.length - 1) / 2;
    mainBars.forEach((bar, i) => {
        const centerBell = Math.max(0.25, 1 - Math.abs(i - mid) / (mid + 1));
        let h = 6;
        if (isSpeaking) {
            const wave = Math.abs(Math.sin(i * 0.45 + wavePhase * 2.1));
            h = 8 + wave * 38 * centerBell + Math.random() * 6;
            bar.style.background = '#00e5ff';
        } else if (isListening) {
            const wave = Math.abs(Math.sin(i * 0.5 + wavePhase * 1.6));
            h = 6 + wave * 32 * centerBell + Math.random() * 4;
            bar.style.background = '#38bdf8';
        } else if (isProcessing) {
            const wave = Math.abs(Math.cos(i * 0.4 - wavePhase * 2.4));
            h = 6 + wave * 24 * centerBell;
            bar.style.background = '#a855f7';
        } else {
            const wave = 0.5 + 0.5 * Math.sin(i * 0.35 + wavePhase * 0.8);
            h = 5 + wave * 16 * centerBell;
            bar.style.background = 'rgba(56, 189, 248, 0.55)';
        }
        bar.style.height = `${Math.round(h)}px`;
    });

    const miniBars = document.querySelectorAll('#sidebar-mini-wave .mini-bar');
    const miniMid = (miniBars.length - 1) / 2;
    miniBars.forEach((bar, i) => {
        const bell = Math.max(0.3, 1 - Math.abs(i - miniMid) / (miniMid + 1));
        const speed = isSpeaking || isListening ? 2.2 : 0.9;
        const h = 4 + Math.abs(Math.sin(i * 0.5 + wavePhase * speed)) * 16 * bell;
        bar.style.height = `${Math.round(h)}px`;
    });
}

// ================= SPARKLINE CHART =================
function drawSparkline() {
    const canvas = document.getElementById('sys-sparkline');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    if (sparkHistory.length < 2) return;
    const step = w / (sparkHistory.length - 1);
    const maxV = 100;

    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, 'rgba(56, 189, 248, 0.32)');
    grad.addColorStop(1, 'rgba(56, 189, 248, 0.0)');

    ctx.beginPath();
    ctx.moveTo(0, h);
    sparkHistory.forEach((val, idx) => {
        const x = idx * step;
        const y = h - (Math.min(maxV, Math.max(5, val)) / maxV) * (h - 6);
        ctx.lineTo(x, y);
    });
    ctx.lineTo(w, h);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    ctx.beginPath();
    sparkHistory.forEach((val, idx) => {
        const x = idx * step;
        const y = h - (Math.min(maxV, Math.max(5, val)) / maxV) * (h - 6);
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 2;
    ctx.stroke();
}

// ================= TELEMETRY SYNC =================
function updateJarvisState(state, lastSpeech, activeCmd, micEnabled) {
    currentJarvisState = state || 'idle';
    currentMicEnabled = Boolean(micEnabled);
    const titleEl = document.getElementById('voice-state-title');
    const subEl = document.getElementById('voice-state-sub');
    const orbEl = document.getElementById('voice-orb-btn');
    const micBtn = document.getElementById('mic-toggle-btn');
    const barMicBtn = document.getElementById('bar-mic-btn');
    const tileSub = document.getElementById('tile-voice-sub');
    const sideTitle = document.getElementById('sidebar-status-title');
    const sideSub = document.getElementById('sidebar-status-sub');
    const sideDot = document.getElementById('sidebar-status-dot');

    if (orbEl) {
        orbEl.className = `voice-orb state-${currentJarvisState} ${currentMicEnabled ? 'mic-on' : 'mic-off'}`;
    }
    if (micBtn) {
        micBtn.classList.toggle('active', currentMicEnabled);
        micBtn.innerText = currentMicEnabled ? '🔴 Stop Listening' : '🎙 Start Listening';
    }
    if (barMicBtn) {
        barMicBtn.classList.toggle('active', currentMicEnabled);
        barMicBtn.title = currentMicEnabled ? 'Microphone ON (Click to stop listening)' : 'Microphone OFF (Click to start listening)';
    }
    if (tileSub) {
        tileSub.innerText = currentMicEnabled ? '(Listening ON)' : '(Click to Listen)';
    }

    if (currentJarvisState === 'listening' && currentMicEnabled) {
        if (titleEl) titleEl.innerText = 'Listening...';
        if (subEl) subEl.innerText = 'Speak now into your microphone (click button to stop)';
        if (sideTitle) sideTitle.innerText = 'Listening Active';
        if (sideSub) sideSub.innerText = 'Listening for speech...';
        if (sideDot) sideDot.style.background = '#22c55e';
    } else if (currentJarvisState === 'processing') {
        if (titleEl) titleEl.innerText = 'Processing...';
        if (subEl) subEl.innerText = activeCmd ? `Working on: "${activeCmd}"` : 'Executing task...';
        if (sideTitle) sideTitle.innerText = 'Processing Task';
        if (sideSub) sideSub.innerText = activeCmd || 'Running module...';
        if (sideDot) sideDot.style.background = '#a855f7';
    } else if (currentJarvisState === 'speaking') {
        if (titleEl) titleEl.innerText = 'Speaking...';
        if (subEl) subEl.innerText = lastSpeech || 'Synthesizing voice response...';
        if (sideTitle) sideTitle.innerText = 'Voice Output';
        if (sideSub) sideSub.innerText = 'Speaking response...';
        if (sideDot) sideDot.style.background = '#38bdf8';
    } else if (currentMicEnabled) {
        if (titleEl) titleEl.innerText = 'Mic Armed...';
        if (subEl) subEl.innerText = lastSpeech || 'Ready for your next voice command';
        if (sideTitle) sideTitle.innerText = 'Mic Active';
        if (sideSub) sideSub.innerText = 'Ready for speech...';
        if (sideDot) sideDot.style.background = '#22c55e';
    } else {
        if (titleEl) titleEl.innerText = 'Mic Off (Text Mode)';
        if (subEl) subEl.innerText = lastSpeech || 'Click Start Listening to speak, or type a message below';
        if (sideTitle) sideTitle.innerText = 'Text Mode Ready';
        if (sideSub) sideSub.innerText = 'Mic paused • Type below';
        if (sideDot) sideDot.style.background = '#38bdf8';
    }
}

function formatRelativeTime(ts) {
    if (!ts) return 'Just now';
    const diff = Math.max(0, Math.floor(Date.now() / 1000 - ts));
    if (diff < 15) return 'Just now';
    if (diff < 60) return `${diff} sec ago`;
    const mins = Math.floor(diff / 60);
    if (mins < 60) return `${mins} min ago`;
    return `${Math.floor(mins / 60)} hr ago`;
}

function renderActivityFeed(logs) {
    const feed = document.getElementById('activity-feed');
    if (!feed || !Array.isArray(logs)) return;

    if (logs.length === 0) {
        feed.innerHTML = '<div class="activity-row"><span class="act-dot cyan"></span><span class="act-text">No recent activity</span><span class="act-time">--</span></div>';
        return;
    }

    const recent = logs.slice(-5).reverse();
    feed.innerHTML = recent.map((item) => {
        const spk = (item.speaker || 'system').toLowerCase();
        const dotClass = spk === 'user' ? 'amber' : spk === 'jarvis' ? 'green' : 'cyan';
        const txt = String(item.text || '').replace(/</g, '&lt;');
        const ago = item.ts ? formatRelativeTime(item.ts) : (item.time || 'Now');
        return `<div class="activity-row">
            <span class="act-dot ${dotClass}"></span>
            <span class="act-text" title="${txt}">${txt}</span>
            <span class="act-time">${ago}</span>
        </div>`;
    }).join('');
}

async function fetchTelemetry() {
    try {
        const res = await fetch('/api/telemetry');
        if (!res.ok) return;
        const data = await res.json();

        const cpuVal = Math.round(data.cpu_percent || 0);
        const ramVal = Math.round(data.ram_percent || 0);
        const diskVal = Math.round(data.disk_percent || 0);

        const setTxt = (id, val) => { const el = document.getElementById(id); if (el) el.innerText = val; };
        const setRing = (id, pct) => {
            const el = document.getElementById(id);
            if (el) el.setAttribute('stroke-dasharray', `${Math.max(2, Math.min(100, pct))}, 100`);
        };

        setTxt('cpu-val', `${cpuVal}%`);
        setTxt('ram-val', `${ramVal}%`);
        setTxt('disk-val', `${diskVal}%`);
        setRing('cpu-donut', cpuVal);
        setRing('ram-donut', ramVal);
        setRing('disk-donut', diskVal);

        // Detailed System View metrics
        setTxt('sys-cpu-detail', `${cpuVal}%`);
        setTxt('sys-cores-detail', `${data.cpu_cores || 8} Logical Cores`);
        setTxt('sys-ram-detail', `${ramVal}%`);
        setTxt('sys-ram-gb', `${data.ram_used_gb || '--'} / ${data.ram_total_gb || '--'} GB`);
        setTxt('sys-disk-detail', `${diskVal}%`);
        setTxt('sys-disk-gb', `${data.disk_used_gb || '--'} / ${data.disk_total_gb || '--'} GB`);
        setTxt('sys-bat-detail', `${Math.round(data.battery_percent || 100)}%`);
        setTxt('sys-up-detail', `${(data.net_upload_kbps || 0).toFixed(1)} KB/s`);
        setTxt('sys-down-detail', `${(data.net_download_kbps || 0).toFixed(1)} KB/s`);

        sparkHistory.shift();
        sparkHistory.push(cpuVal || 18);
        drawSparkline();

        updateJarvisState(data.state, data.last_jarvis_speech, data.active_command, data.mic_enabled);

        if (data.weather) renderWeather(data.weather);
        if (data.logs) renderActivityFeed(data.logs);

        if (data.last_jarvis_speech && data.last_jarvis_speech !== lastRecordedSpeech) {
            lastRecordedSpeech = data.last_jarvis_speech;
            sfx.playChirp();
        }
    } catch (err) {
        console.warn('Telemetry sync note:', err);
    }
}

// ================= WEATHER RENDERING =================
function renderWeather(w) {
    if (!w) return;
    const setTxt = (id, val) => { const el = document.getElementById(id); if (el) el.innerText = val; };

    const temp = w.temp !== undefined ? Math.round(w.temp) : '--';
    const cond = w.condition || 'Clear';
    const emoji = w.emoji || '⛅';
    const city = w.city ? `${w.city}${w.country_code ? ', ' + w.country_code : ''}` : 'Local Area';

    setTxt('hero-temp', temp);
    setTxt('hero-cond', cond);
    setTxt('hero-loc', `${w.city || 'Local'} 📍`);
    setTxt('hero-weather-emoji', emoji);

    setTxt('weather-temp', temp);
    setTxt('weather-desc', cond);
    setTxt('weather-city', city);
    setTxt('weather-emoji', emoji);
    setTxt('weather-feels', w.feels_like !== undefined ? `${Math.round(w.feels_like)}°C` : '--°C');
    setTxt('weather-humidity', w.humidity !== undefined ? `${Math.round(w.humidity)}%` : '--%');
    setTxt('weather-wind', w.wind_speed !== undefined ? `${Math.round(w.wind_speed)} km/h` : '-- km/h');

    setTxt('we-temp', temp);
    setTxt('we-cond', cond);
    setTxt('we-city', city);
    setTxt('we-emoji', emoji);
    setTxt('we-feels', w.feels_like !== undefined ? `${Math.round(w.feels_like)}°C` : '--°C');
    setTxt('we-hum', w.humidity !== undefined ? `${Math.round(w.humidity)}%` : '--%');
    setTxt('we-wind', w.wind_speed !== undefined ? `${Math.round(w.wind_speed)} km/h` : '-- km/h');

    const preds = Array.isArray(w.predictions) ? w.predictions.slice(0, 4) : [];
    const html = preds.map((p) => `
        <div class="fc-day">
            <span class="d-name">${p.day_label || p.day_name || 'Day'}</span>
            <span class="d-ico">${p.emoji || '⛅'}</span>
            <span class="d-temp">${p.max_temp}° | ${p.min_temp}°</span>
        </div>
    `).join('');

    if (html) {
        const homeRow = document.getElementById('forecast-row');
        const expRow = document.getElementById('weather-expanded-forecast');
        if (homeRow) homeRow.innerHTML = html;
        if (expRow) expRow.innerHTML = html;
    }
}

function refreshUserLocationWeather() {
    sfx.playClick();
    if (navigator.geolocation) {
        navigator.geolocation.getCurrentPosition(
            async (pos) => {
                const res = await fetch(`/api/weather?lat=${pos.coords.latitude}&lon=${pos.coords.longitude}`);
                renderWeather(await res.json());
            },
            async () => {
                const res = await fetch('/api/weather');
                renderWeather(await res.json());
            },
            { timeout: 5000 }
        );
    } else {
        fetch('/api/weather').then((r) => r.json()).then(renderWeather).catch(() => {});
    }
}

function refreshAndShowWeather() {
    refreshUserLocationWeather();
    switchView('weather');
}

async function searchCityWeather(e) {
    e.preventDefault();
    const input = document.getElementById('weather-city-input');
    const city = input ? input.value.trim() : '';
    if (!city) return;
    sfx.playClick();
    const res = await fetch(`/api/weather?city=${encodeURIComponent(city)}`);
    renderWeather(await res.json());
}

// ================= ACTIONS & COMMANDS =================
async function launchAppAction(appName) {
    sfx.playClick();
    try {
        await fetch('/api/launch_app', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ app: appName }),
        });
    } catch (err) {
        console.error('App action error:', err);
    }
}

async function toggleMicListening() {
    if (document.activeElement && document.activeElement.blur) {
        document.activeElement.blur();
    }
    sfx.playClick();
    try {
        const res = await fetch('/api/mic', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'toggle' }),
        });
        const data = await res.json();
        updateJarvisState(data.state, lastRecordedSpeech, '', data.mic_enabled);
        if (data.mic_enabled) sfx.playChirp();
    } catch (err) {
        console.warn('Mic toggle error:', err);
    }
}

let lastVoicePingAt = 0;
function triggerVoicePing() {
    toggleMicListening();
}

function submitQuick(cmd) {
    sfx.playClick();
    fetch('/api/command', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ command: cmd }),
    }).catch(() => {});
}

async function handleCommandSubmit(e) {
    e.preventDefault();
    const input = document.getElementById('cmd-input');
    if (!input) return;
    const cmd = input.value.trim();
    if (!cmd) return;
    input.value = '';
    submitQuick(cmd);
}

function prefillCommand(text) {
    const input = document.getElementById('cmd-input');
    if (input) {
        input.value = text;
        input.focus();
    }
    sfx.playClick();
}

async function clearActivityLogs() {
    sfx.playClick();
    try {
        await fetch('/api/clear_logs', { method: 'POST' });
        renderActivityFeed([]);
    } catch (err) {
        console.warn('Clear logs error:', err);
    }
}

async function changeLanguage(langCode) {
    sfx.playClick();
    try {
        await fetch('/api/language', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ lang: langCode }),
        });
    } catch (err) {
        console.warn('Language switch error:', err);
    }
}

function initSfxToggle() {
    const btn = document.getElementById('sfx-toggle');
    if (!btn) return;
    btn.addEventListener('click', () => {
        sfx.enabled = !sfx.enabled;
        btn.innerText = sfx.enabled ? '🔊 SFX ON' : '🔇 SFX OFF';
        if (sfx.enabled) sfx.playClick();
    });
}

// ================= INIT =================
document.addEventListener('DOMContentLoaded', () => {
    initBackgroundCanvas();
    initSidebarNav();
    initWaveforms();
    initSfxToggle();
    updateHeroClockAndGreeting();
    setInterval(updateHeroClockAndGreeting, 10000);
    setInterval(animateWaveforms, 55);
    drawSparkline();
    fetchTelemetry();
    setInterval(fetchTelemetry, 500);
    setTimeout(refreshUserLocationWeather, 800);
});
