#!/usr/bin/env python3
import asyncio
import datetime
import html
import html
import http.server
import json
import math
import os
import random
import shutil
import socketserver
import struct
import subprocess
import tempfile
import threading
import time
import wave

PORT = int(os.environ.get("PORT", 8765))
OUTPUT_DIR = os.path.join(tempfile.gettempdir(), "pirate_radio_stream")
os.makedirs(OUTPUT_DIR, exist_ok=True)

CUSTOM_DROPS = []
PACKET_HISTORY = [{
    "ts": datetime.datetime.now().strftime("%H:%M:%S"),
    "freq": "7325",
    "snr_db": 18,
    "hex": "41 2D 43 49 50 48 45 52 20 4F 4E 4C 49 4E 45"
}]

CURRENT_BROADCAST = {
    "freq": "7325 kHz CIPHER",
    "segment_type": "CARRIER LOCK",
    "transcript": "Tuning dead air... standby for cipher transmission.",
    "cipher_raw": "",
    "audio_file": "",
    "seq": 0,
    "timestamp": "",
    "messages": [],
    "listeners": 1
}
STATE_LOCK = threading.Lock()
ACTIVE_CLIENTS = {}
LAST_POST = {}
MSG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "messages.json")
try:
    with open(MSG_FILE, "r", encoding="utf-8") as f:
        MESSAGES = json.load(f)[-25:]
except Exception:
    MESSAGES = []
CURRENT_BROADCAST["messages"] = MESSAGES

CALLSIGNS = ["A-CIPHER-7325", "K-VOID-104.3", "THE MILL CREEK RELAY", "STATION 785", "OHIO VALLEY DEAD-DROP"]
LOCATIONS = [
    "the basement of the old post office",
    "a rusted relay tower off River Road",
    "the dry culvert beneath Mill Creek",
    "mile marker seven after midnight",
    "an unindexed basement on West 8th"
]
SECRET_MESSAGES = [
    "MEET AT THE OLD VIADUCT AT MIDNIGHT",
    "DROP BOX LEFT BEHIND THE MILL WALL",
    "DO NOT TRUST THE SECOND BROADCAST",
    "ARCHIVE KEY IS HIDDEN IN THE 1988 LEDGER",
    "LINE IS COMPROMISED SHIFT TO BACKUP FREQ"
]
ANOMALIES = [
    "Barometric pressure is dropping faster than the gauges can log. Keep your doors deadbolted until 0400.",
    "Three independent receivers picked up the same repeating four-tone chime coming from inside the storm drains.",
    "If you see a white sedan idling with its headlights off near the viaduct, do not approach it. Just keep walking.",
    "Archive cross-reference complete: the street address listed in the 1988 directory no longer exists on any county parcel map.",
    "The river fog tonight carries a faint smell of ozone and copper. Stay indoors if your fillings start humming."
]

def caesar_shift(text: str, shift: int) -> str:
    out = []
    for ch in text:
        if "A" <= ch <= "Z":
            out.append(chr((ord(ch) - ord("A") + shift) % 26 + ord("A")))
        elif "a" <= ch <= "z":
            out.append(chr((ord(ch) - ord("a") + shift) % 26 + ord("a")))
        else:
            out.append(ch)
    return "".join(out)

def to_hex_spaced(text: str) -> str:
    return " ".join(f"{b:02X}" for b in text.encode("utf-8")[:16])


MORSE_CODE = {
    'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.',
    'G': '--.', 'H': '....', 'I': '..', 'J': '.---', 'K': '-.-', 'L': '.-..',
    'M': '--', 'N': '-.', 'O': '---', 'P': '.--.', 'Q': '--.-', 'R': '.-.',
    'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-',
    'Y': '-.--', 'Z': '--..', '0': '-----', '1': '.----', '2': '..---',
    '3': '...--', '4': '....-', '5': '.....', '6': '-....', '7': '--...',
    '8': '---..', '9': '----.', ' ': '/'
}

def to_morse(msg: str) -> str:
    return " ".join(MORSE_CODE.get(ch, "") for ch in msg.upper()[:18] if ch in MORSE_CODE)

def generate_morse_wav(filename: str, morse_str: str):
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    sample_rate = 22050
    dot_sec = 0.075
    freq = 680.0
    frames = bytearray()
    def add_tone(sec, on=True):
        n = int(sample_rate * sec)
        for i in range(n):
            if on:
                env = min(1.0, i / 80.0, (n - i) / 80.0)
                val = int(16000 * env * math.sin(2.0 * math.pi * freq * (i / sample_rate)))
            else:
                val = 0
            frames.extend(val.to_bytes(2, byteorder="little", signed=True))
    for sym in morse_str:
        if sym == '.':
            add_tone(dot_sec, True)
            add_tone(dot_sec, False)
        elif sym == '-':
            add_tone(dot_sec * 3, True)
            add_tone(dot_sec, False)
        elif sym == ' ':
            add_tone(dot_sec * 2, False)
        elif sym == '/':
            add_tone(dot_sec * 4, False)
    with wave.open(filename, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


WILD_SIGNALS = [
    "[ANOMALY // 14280 kHz] Unscheduled carrier sweep detected — repeating 3-note harmonic pulse from Sector 09.",
    "[ROGUE TELEMETRY // 14280 kHz] Atmospheric bounce anomaly: clock drift +4.8 seconds, source bearing 312 deg NW.",
    "[DEEP-BAND INTERCEPT // 14280 kHz] Ghost echo on upper sideband — unindexed callsign repeating grid coordinates 39.12N 84.63W.",
    "[SOLAR FLARE BURST // 14280 kHz] Ionospheric whistler sweep recorded — carrier locking onto dormant relay node."
]

def generate_wild_wav(filename: str, duration: float = 8.0):
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    sample_rate = 22050
    num_samples = int(sample_rate * duration)
    frames = bytearray()
    for i in range(num_samples):
        t = i / sample_rate
        sweep = 420.0 + 380.0 * math.sin(2.0 * math.pi * 0.45 * t) + 140.0 * math.sin(2.0 * math.pi * 3.2 * t)
        pulse = 0.65 + 0.35 * math.sin(2.0 * math.pi * 1.5 * t)
        env = min(1.0, i / 400.0, (num_samples - i) / 400.0)
        val = int(14000 * env * pulse * math.sin(2.0 * math.pi * sweep * t))
        frames.extend(val.to_bytes(2, byteorder="little", signed=True))
    with wave.open(filename, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))

def generate_segment_script():
    now = datetime.datetime.now().strftime("%I:%M %p")
    with STATE_LOCK:
        queued = CUSTOM_DROPS.pop(0) if CUSTOM_DROPS else None
    if queued:
        clear_msg, kind = queued
        if kind == "MORSE":
            morse_out = to_morse(clear_msg)
            return "MORSE_BEACON", "5195 kHz CW", clear_msg, f"[CW MORSE] {morse_out}"
        elif kind == "HEX":
            hex_str = to_hex_spaced(clear_msg)
            return "CIPHER_DROP", "7325 kHz CIPHER", f"Priority dead-drop at {now}. Bytes: {hex_str}", f"[HEX PACKET] {hex_str}"
        else:
            shift = random.randint(3, 13)
            encoded = caesar_shift(clear_msg, shift)
            return "CIPHER_DROP", "7325 kHz CIPHER", f"Priority dead-drop at {now}. Caesar shift plus {shift}. Readout: {encoded}", f"[CAESAR +{shift}] {encoded}"
    mode = random.choices(
        ["CIPHER_DROP", "NUMBERS_STATION", "MIDNIGHT_REPORT", "STATION_ID", "SYNTH_DRONE", "MORSE_BEACON", "WILD_SIGNAL"],
        weights=[22, 18, 14, 12, 8, 14, 12]
    )[0]

    if mode == "WILD_SIGNAL":
        msg = random.choice(WILD_SIGNALS)
        return mode, "14280 kHz ANOMALY", msg, msg

    if mode == "MORSE_BEACON":
        clear_msg = random.choice(SECRET_MESSAGES)
        morse_out = to_morse(clear_msg)
        return mode, "5195 kHz CW", clear_msg, f"[CW MORSE] {morse_out}"

    if mode == "CIPHER_DROP":
        clear_msg = random.choice(SECRET_MESSAGES)
        kind = random.choice(["CAESAR", "HEX"])
        if kind == "CAESAR":
            shift = random.randint(3, 13)
            encoded = caesar_shift(clear_msg, shift)
            spoken = f"Cipher drop at {now}. Caesar shift plus {shift}. Readout: {encoded}"
            display = f"[CAESAR +{shift}] {encoded}"
        else:
            hex_str = to_hex_spaced(clear_msg)
            spoken = f"Hex telemetry packet at {now}. Bytes: {hex_str}"
            display = f"[HEX PACKET] {hex_str}"
        return mode, "7325 kHz CIPHER", spoken, display

    elif mode == "STATION_ID":
        callsign = random.choice(CALLSIGNS)
        loc = random.choice(LOCATIONS)
        text = f"The time is {now}. You are locked onto {callsign}, broadcasting from {loc}."
        return mode, "88.9 AM", text, text

    elif mode == "NUMBERS_STATION":
        phonetics = ["ALPHA", "BRAVO", "DELTA", "ECHO", "FOXTROT", "KILO", "NOVEMBER", "OSCAR", "SIERRA", "UNIFORM", "VICTOR", "X-RAY", "ZULU"]
        groups = [f"{random.choice(phonetics)}-{random.randint(10, 99)}-{random.choice(phonetics)}" for _ in range(4)]
        text = "Attention all field units. Sequence begins now. " + " ... ".join(groups) + ". End of transmission."
        return mode, "4625 kHz USB", text, text

    elif mode == "MIDNIGHT_REPORT":
        text = f"Midnight dispatch update at {now}. {random.choice(ANOMALIES)}"
        return mode, "91.7 SHORTWAVE", text, text

    else:
        msg = "[CARRIER WAVE / SUB-BASS TELEMETRY DRONE]"
        return "SYNTH_DRONE", "104.3 FM GHOST", msg, msg

def generate_drone_wav(filename: str, duration: float = 8.0):
    sample_rate = 22050
    num_samples = int(sample_rate * duration)
    base_freq = random.choice([55.0, 61.74, 65.41])
    os.makedirs(os.path.dirname(filename), exist_ok=True)
    with wave.open(filename, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(num_samples):
            t = i / sample_rate
            lfo = math.sin(2 * math.pi * 0.25 * t)
            s1 = math.sin(2 * math.pi * base_freq * t)
            s2 = 0.5 * math.sin(2 * math.pi * (base_freq * 1.498 + lfo * 1.5) * t)
            noise = random.uniform(-0.08, 0.08)
            env = min(1.0, t / 1.5) * min(1.0, (duration - t) / 1.5)
            val = int(max(-1.0, min(1.0, (s1 + s2 + noise) * 0.35 * env)) * 32767)
            frames.extend(struct.pack("<h", val))
        wf.writeframes(frames)

async def synthesize_voice_raw(text: str, mode: str, raw_path: str):
    if shutil.which("flite"):
        voice_flag = "rms" if mode in ("MIDNIGHT_REPORT", "STATION_ID") else "kal16"
        subprocess.run(["flite", "-voice", voice_flag, "-t", text, "-o", raw_path], check=False)
    elif shutil.which("espeak-ng"):
        subprocess.run(["espeak-ng", "-s", "135", "-p", "32", "-w", raw_path, text], check=False)

def apply_shortwave_fx(raw_path: str, final_mp3: str):
    filter_complex = (
        "[0:a]highpass=f=320,lowpass=f=2700,acompressor=threshold=-18dB:ratio=4,volume=1.4[voice];"
        "anoisesrc=c=pink:r=22050:a=0.035[static];"
        "[voice][static]amix=inputs=2:duration=first:dropout_transition=0.5[out]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-i", raw_path,
        "-filter_complex", filter_complex,
        "-map", "[out]", "-b:a", "64k", final_mp3
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)

async def broadcast_loop():
    seq = 0
    while True:
      try:
        seq += 1
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        mode, freq, spoken_text, display_text = generate_segment_script()
        raw_wav = os.path.join(OUTPUT_DIR, f"raw_{seq}.wav")
        final_mp3 = os.path.join(OUTPUT_DIR, f"seg_{seq}.mp3")

        if mode == "SYNTH_DRONE":
            generate_drone_wav(raw_wav, duration=9.0)
        elif mode == "WILD_SIGNAL":
            generate_wild_wav(raw_wav, duration=8.0)
        elif mode == "MORSE_BEACON":
            generate_morse_wav(raw_wav, display_text.replace("[CW MORSE] ", ""))
        else:
            await synthesize_voice_raw(spoken_text, mode, raw_wav)

        if os.path.exists(raw_wav):
            apply_shortwave_fx(raw_wav, final_mp3)
            os.remove(raw_wav)

        old_mp3 = os.path.join(OUTPUT_DIR, f"seg_{seq - 3}.mp3")
        if os.path.exists(old_mp3):
            os.remove(old_mp3)

        CURRENT_BROADCAST.update({
            "freq": freq,
            "segment_type": mode.replace("_", " "),
            "transcript": display_text,
            "audio_file": f"/audio/seg_{seq}.mp3",
            "seq": seq,
            "timestamp": datetime.datetime.now().strftime("%H:%M:%S"),
            "messages": MESSAGES[-25:]
        })
        if "[HEX PACKET]" in display_text or "[CW MORSE]" in display_text:
            clean_payload = display_text.replace("[HEX PACKET]", "").replace("[CW MORSE]", "").strip()
            with STATE_LOCK:
                PACKET_HISTORY.insert(0, {
                    "ts": CURRENT_BROADCAST["timestamp"],
                    "freq": freq.split()[0],
                    "snr_db": random.randint(12, 24),
                    "hex": clean_payload
                })
                del PACKET_HISTORY[25:]
        print(f"[{CURRENT_BROADCAST['timestamp']}] [{freq}] ({mode}) {display_text}")
        await asyncio.sleep(14)
      except Exception as loop_err:
        print(f"[LOOP RECOVERED] {loop_err}")
        await asyncio.sleep(2)

HTML_PAGE = r"""<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>A-CIPHER // DEAD-DROP TUNER</title>
<style>
  body { background:#0a0c0a; color:#33ff66; font-family:'Courier New',monospace; display:flex; justify-content:center; align-items:center; min-height:100vh; margin:0; padding:16px; }
  .radio { border:2px solid #1f5c2e; background:#0d120e; padding:24px; max-width:540px; width:100%; box-shadow:0 0 25px rgba(51,255,102,0.12); }
  .header { display:flex; justify-content:space-between; border-bottom:1px solid #1f5c2e; padding-bottom:10px; margin-bottom:16px; font-size:13px; }
  .dial { background:#050806; border:1px solid #267339; padding:14px; text-align:center; margin-bottom:16px; }
  .freq { font-size:28px; font-weight:bold; letter-spacing:2px; text-shadow:0 0 10px #33ff66; }
  .mode { font-size:12px; color:#88cc99; margin-top:4px; letter-spacing:2px; }
  .transcript { background:#070a08; border-left:3px solid #33ff66; padding:12px; min-height:70px; font-size:14px; line-height:1.5; margin-bottom:16px; word-break:break-word; }
  button { background:#143d1f; color:#33ff66; border:1px solid #33ff66; padding:12px 20px; font-family:inherit; font-size:14px; cursor:pointer; width:100%; letter-spacing:2px; }
  button:hover { background:#33ff66; color:#0a0c0a; }
  #mem-bar, #pin-btn, #export-btn, #tx-mode-btn, button[onclick*="pinDrop"], button[onclick*="exportDossier"], button[onclick*="toggleTxMode"] { display: none !important; }
  .radio { max-width: 580px !important; }
  .section-hint { font-size: 11px; color: #558866; margin-bottom: 6px; }
  #freq-bar { display: none !important; }
  button[id*="export"], button[id*="dossier"], .dossier-btn { display: none !important; }
  * { box-sizing: border-box; max-width: 100%; }
  html, body { overflow-x: hidden; width: 100%; padding: 8px !important; }
  .radio { padding: 14px !important; width: 100% !important; max-width: 100% !important; }
  .header, #rf-scope > div:first-child { flex-wrap: wrap; gap: 6px; font-size: 11px !important; }
  .transcript, #msg-log, #pkt-list, #hex-output { word-break: break-word; overflow-wrap: anywhere; }
  @media (max-width: 600px) {
    .freq { font-size: 22px !important; letter-spacing: 1px !important; }
    .dial { padding: 10px !important; }
    form { flex-direction: column !important; align-items: stretch !important; }
    form input, form select, form button, #callsign, #msg-input, #drop-kind, #drop-input, #hex-input, #dec-mode, #xor-key {
      width: 100% !important;
      min-width: 0 !important;
      font-size: 16px !important;
      padding: 10px !important;
    }
    button { min-height: 42px; font-size: 14px !important; }
  }
  html, body {
    overflow-x: hidden !important;
    overflow-y: auto !important;
    -webkit-overflow-scrolling: touch;
    height: auto !important;
    min-height: 100dvh !important;
    display: block !important;
    padding: 10px 8px 36px 8px !important;
  }
  .radio {
    margin: 0 auto !important;
    width: 100% !important;
    max-width: 580px !important;
  }
</style>
<script>
new MutationObserver(() => {
  document.querySelectorAll('button').forEach(b => {
    if ((b.innerText || '').includes('EXPORT DOSSIER') || (b.innerText || '').includes('PIN DROP') || (b.innerText || '').includes('TX:')) {
      b.style.display = 'none';
    }
  });
}).observe(document.documentElement, { childList: true, subtree: true });
</script>
<script>
setInterval(() => {
  const hexIn = document.getElementById('hex-input');
  if (hexIn && hexIn.parentElement) {
    hexIn.parentElement.style.display = 'block';
    hexIn.parentElement.style.visibility = 'visible';
    hexIn.parentElement.style.opacity = '1';
  }
}, 250);
</script>
<script>
setInterval(() => {
  const tx = (document.getElementById('transcript')?.innerText || '').trim();
  if (!tx || tx === window._lastLiveDecode) return;
  const morseMatch = tx.match(/\[CW MORSE\]\s*([.\-\/\s]+)/i);
  const hexMatch = tx.match(/\[HEX PACKET\]\s*([0-9A-Fa-f\s]+)/i);
  const payload = morseMatch ? morseMatch[1].trim() : (hexMatch ? hexMatch[1].trim() : '');
  if (payload) {
    window._lastLiveDecode = tx;
    const hexIn = document.getElementById('hex-input');
    if (hexIn) {
      hexIn.value = payload;
      if (typeof decodeHexString === 'function') decodeHexString();
    }
  }
}, 400);
</script>
<script>
const _MREV = {'.-':'A','-...':'B','-.-.':'C','-..':'D','.':'E','..-.':'F','--.':'G','....':'H','..':'I','.---':'J','-.-':'K','.-..':'L','--':'M','-.':'N','---':'O','.--.':'P','--.-':'Q','.-.':'R','...':'S','-':'T','..-':'U','...-':'V','.--':'W','-..-':'X','-.--':'Y','--..':'Z','-----':'0','.----':'1','..---':'2','...--':'3','....-':'4','.....':'5','-....':'6','--...':'7','---..':'8','----.':'9','/':' '};
setInterval(() => {
  const tx = (document.getElementById('transcript')?.innerText || '').trim();
  const outBar = document.getElementById('live-decode-text');
  if (!tx || !outBar) return;
  let result = '';
  const mMorse = tx.match(/\[CW MORSE\]\s*([.\-\/\s]+)/i);
  const mHex = tx.match(/\[HEX PACKET\]\s*([0-9A-Fa-f\s]+)/i);
  const mCaesar = tx.match(/\[CAESAR\s*\+(\d+)\]\s*(.+)/i);
  if (mMorse) {
    const mDec = mMorse[1].trim().split(/\s+/).map(t => _MREV[t] || '').join('');
    document.querySelectorAll('div, span').forEach(el => { if ((el.innerText||'').startsWith('[AUTO-LOCK') || (el.innerText||'').startsWith('[BUFFER LOCKED')) el.innerText = '[AUTO-LOCK // MORSE] ' + mDec; });
    const mDec = mMorse[1].trim().split(/\s+/).map(t => _MREV[t] || '').join('');
    document.querySelectorAll('div, span').forEach(el => { if ((el.innerText||'').startsWith('[AUTO-LOCK') || (el.innerText||'').startsWith('[BUFFER LOCKED')) el.innerText = '[AUTO-LOCK // MORSE] ' + mDec; });
    result = '[MORSE] ' + mMorse[1].trim().split(/\s+/).map(t => _MREV[t] || '').join('');
  } else if (mHex) {
    const bytes = mHex[1].replace(/[^0-9A-Fa-f]/g, '').match(/.{1,2}/g) || [];
    result = '[HEX] ' + bytes.map(b => String.fromCharCode(parseInt(b, 16))).join('');
  } else if (mCaesar) {
    const s = parseInt(mCaesar[1], 10) % 26;
    result = '[CAESAR -' + s + '] ' + mCaesar[2].replace(/[A-Za-z]/g, c => {
      const base = c <= 'Z' ? 65 : 97;
      return String.fromCharCode(((c.charCodeAt(0) - base - s + 26) % 26) + base);
    });
  } else {
    result = 'CLEAR DISPATCH (NO CIPHER)';
  }
  if (outBar.innerText !== result) outBar.innerText = result;
}, 300);
</script>
</head>
<body>
<div class="radio">
  <div class="header"><span>NODE: A-CIPHER-LOCAL // RX: <b id="rx-count">1</b></span><span style="display:flex;align-items:center;gap:10px;"><span id="cw-lamp" style="display:inline-flex;align-items:center;gap:5px;font-size:11px;color:#558866;border:1px solid #1f5c2e;padding:2px 6px;"><span id="cw-dot" style="width:7px;height:7px;border-radius:50%;background:#143d1f;display:inline-block;"></span>CW IDLE</span><span id="clock">--:--:--</span></span></div>
  <div class="dial">
    <div class="freq" id="freq">7325 kHz CIPHER</div>
    <div class="mode" id="mode">STANDBY</div>
  </div>
  
  <div id="rf-scope" style="background:#040705;border:1px solid #1f5c2e;padding:8px;margin-bottom:14px;">
    <div style="display:flex;justify-content:space-between;font-size:11px;color:#88cc99;margin-bottom:6px;letter-spacing:1px;">
      <span>SIG: <b id="s-meter" style="color:#33ff66;">S9 +12dB</b></span>
      <span id="drift-readout">DRIFT: +0.00 kHz</span>
      <span>BW: 2.8 kHz USB</span>
    </div>
    <canvas id="waterfall-canvas" width="480" height="64" style="width:100%;height:64px;display:block;background:#020403;border:1px solid #143d1f;"></canvas>
  </div>

  <div id="live-decode-bar" style="background:#040805;border-left:3px solid #33ff66;padding:6px 10px;margin:8px 0;font-size:12px;color:#88cc99;">// LIVE TRANSLATION: <b id="live-decode-text" style="color:#33ff66;">STANDBY FOR ENCRYPTED SIGNAL...</b></div>
  <div class="transcript" id="transcript">Press [ POWER ON RECEIVER ] once — auto-tunes all bands, plays live audio, and cracks every cipher automatically.</div>
  <button id="btn" onclick="startRadio()">[ POWER ON RECEIVER ]</button>
  <div id="freq-bar" style="margin:12px 0;display:flex;gap:8px;flex-wrap:wrap;">
  <button type="button" style="width:auto;flex:1;padding:8px;" onclick="tuneFreq('7325')">7325 kHz CIPHER</button>
  <button type="button" style="width:auto;flex:1;padding:8px;" onclick="tuneFreq('4625')">4625 kHz BUZZER</button>
  <button type="button" style="width:auto;flex:1;padding:8px;" onclick="tuneFreq('11420')">11420 kHz BURST</button>
  <button type="button" style="width:auto;flex:1;padding:8px;" onclick="tuneFreq('5195')">5195 kHz CW</button>
</div>
  <audio id="player"></audio>
</div>
  <div style="margin-top:18px;border-top:1px solid #1f5c2e;padding-top:14px;">
    <div style="font-size:12px;color:#88cc99;margin-bottom:8px;letter-spacing:1px;">// 1. LIVE CHAT & FIELD LOG<div class='section-hint'>Type a callsign and message below to chat live with other listeners.</div></div>
    <form onsubmit="sendReply(event)" style="display:flex;gap:6px;margin-bottom:10px;flex-wrap:wrap;">
      <input id="callsign" maxlength="20" placeholder="CALLSIGN" style="background:#050806;color:#33ff66;border:1px solid #267339;padding:8px;font-family:inherit;width:110px;">
      <input id="msg-input" maxlength="200" placeholder="Transmit reply or decoded key..." style="background:#050806;color:#33ff66;border:1px solid #267339;padding:8px;font-family:inherit;flex:1;min-width:160px;">
      <button type="submit" style="width:auto;padding:8px 14px;cursor:pointer;">TX</button>
    </form>
    <div id="msg-log" style="background:#050806;border:1px solid #1f5c2e;padding:10px;max-height:160px;overflow-y:auto;font-size:12px;">
      <div style="color:#558866;">Power on receiver or transmit to sync log...</div>
    </div>
  </div>
  <div style="margin-top:14px;border-top:1px solid #1f5c2e;padding-top:12px;">
    <div style="font-size:12px;color:#88cc99;margin-bottom:6px;letter-spacing:1px;">// 2. BROADCAST A SECRET MESSAGE<div class='section-hint'>Pick a cipher, type a secret message, and hit BROADCAST to play it on the air in ~14 seconds.</div></div>
    <form onsubmit="queueDrop(event)" style="display:flex;gap:6px;flex-wrap:wrap;">
      <select id="drop-kind" style="background:#050806;color:#33ff66;border:1px solid #267339;padding:8px;font-family:inherit;">
        <option value="CAESAR">CAESAR</option>
        <option value="HEX">HEX</option>
        <option value="MORSE">5195 CW</option>
      </select>
      <input id="drop-input" maxlength="120" placeholder="Secret payload for next live broadcast..." style="background:#050806;color:#33ff66;border:1px solid #267339;padding:8px;font-family:inherit;flex:1;min-width:160px;">
      <button type="submit" style="width:auto;padding:8px 14px;cursor:pointer;">BROADCAST</button>
    </form>
    <div id="drop-status" style="font-size:11px;color:#558866;margin-top:4px;"></div>
  </div>
<script>
async function queueDrop(e) {
  e.preventDefault();
  const inp = document.getElementById('drop-input');
  const kind = document.getElementById('drop-kind').value;
  const st = document.getElementById('drop-status');
  const txt = (inp.value || '').trim();
  if (!txt) return;
  rxChirp();
  await fetch('/drop', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ text: txt, kind }) });
  inp.value = '';
  st.textContent = '[QUEUED] Payload scheduled for next carrier cycle (' + kind + ').';
}
  // Keep UI clean, hide EXPORT DOSSIER, and highlight active frequency button
  setInterval(() => {
    document.querySelectorAll('button, div, span').forEach(el => {
      const t = (el.innerText || '').trim();
      if (/^(M[1-4]:|MEM:|\[PIN DROP\]|\[EXPORT DOSSIER|\[TX:)/.test(t) && el.children.length === 0) {
        if (el.parentElement && el.parentElement.innerText.startsWith('MEM:')) el.parentElement.style.display = 'none';
        el.style.display = 'none';
      }
      if (/^(7325|4625|11420|5195) kHz/.test(t) && el.tagName === 'BUTTON') {
        const isCurrent = t.startsWith(typeof activeBand !== 'undefined' ? activeBand : '7325');
        el.style.background = isCurrent ? '#1f5c2e' : '#0a0f0b';
        el.style.color = isCurrent ? '#ffffff' : '#33ff66';
        el.style.border = isCurrent ? '1px solid #33ff66' : '1px solid #1f5c2e';
      }
    });
  }, 300);
</script>
<script>
let lastSeq = -1;
let lastMsgSig = '';
function rxChirp() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(1750, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(1150, ctx.currentTime + 0.09);
    gain.gain.setValueAtTime(0.06, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.09);
    osc.connect(gain); gain.connect(ctx.destination);
    osc.start(); osc.stop(ctx.currentTime + 0.09);
  } catch (e) {}
}
let powered = false;
const player = document.getElementById('player');

function startRadio() {
  powered = true;
  document.getElementById('btn').innerText = '[ RECEIVER LOCKED // SCANNING ]';
  poll();
}

async function poll() {
  if (!powered) return;
  try {
    const res = await fetch('/status');
    const data = await res.json();
    document.getElementById('clock').innerText = data.timestamp;
    if (data.listeners !== undefined) document.getElementById('rx-count').innerText = data.listeners;
    document.getElementById('freq').innerText = data.freq;
    document.getElementById('mode').innerText = '// ' + data.segment_type;
    document.getElementById('transcript').innerText = data.transcript;
    if (data.seq !== lastSeq && data.audio_file) {
      lastSeq = data.seq;
      player.src = data.audio_file;
      player.play().catch(() => {});
    }
  if (data.messages) {
      const log = document.getElementById('msg-log');
      log.innerHTML = data.messages.slice().reverse().map(m =>
        `<div style="margin-bottom:6px;border-bottom:1px dashed #1f5c2e;padding-bottom:4px;">` +
        `<span style="color:#88cc99;">[${m.time}] &lt;${m.callsign}&gt;</span> ${m.text}</div>`
      ).join('') || '<div style="color:#558866;">No incoming field transmissions yet...</div>';
    }
  } catch (e) {}
  setTimeout(poll, 2500);
}

async function sendReply(e) {
  e.preventDefault();
  const callsign = document.getElementById('callsign').value.trim() || 'ANON-LISTENER';
  const msgInput = document.getElementById('msg-input');
  const text = msgInput.value.trim();
  if (!text) return;
  msgInput.value = '';
  await fetch('/reply', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({callsign, text})
  });
  if (!powered) startRadio();
  else poll();
}
</script>


<script>
let activeBand = '7325';
const origPoll = poll;
poll = async function() {
  if (!powered) return;
  if (activeBand === '7325') {
    return origPoll();
  }
  try {
    const res = await fetch('/status?freq=' + encodeURIComponent(activeBand));
    const data = await res.json();
    document.getElementById('freq').innerText = data.band || (activeBand + ' kHz');
    document.getElementById('mode').innerText = '// ' + (data.mode || 'LIVE STREAM').toUpperCase();
  } catch (e) {}
  setTimeout(poll, 2500);
};

async function tuneFreq(freq) {
  rxChirp();
  activeBand = freq;
  const res = await fetch('/tune?freq=' + encodeURIComponent(freq));
  const data = await res.json();
  document.getElementById('freq').innerText = data.band;
  if (!powered) {
    powered = true;
    document.getElementById('btn').innerText = '[ RECEIVER LOCKED // SCANNING ]';
  }
  if (freq === '7325') {
    lastSeq = -1;
    poll();
  } else {
    document.getElementById('mode').innerText = freq === '4625' ? '// MARKER TONE' : '// FSK DATA BURST';
    document.getElementById('transcript').innerText = 'Locked onto ' + data.band + ' live carrier...';
    player.src = '/stream?freq=' + encodeURIComponent(freq) + '&t=' + Date.now();
    player.play().catch(() => {});
  }
}
</script>

<div id="hex-decoder" style="margin-top:14px;border-top:1px solid #1f5c2e;padding-top:12px;">
  <div style="font-size:12px;letter-spacing:1px;margin-bottom:8px;">// LIVE HEX &amp; CIPHER DECODER</div>
  <div style="display:flex;gap:8px;margin-bottom:8px;flex-wrap:wrap;">
    <select id="dec-mode" style="background:#050806;color:#33ff66;border:1px solid #267339;padding:6px;font-family:inherit;">
      <option value="ascii">HEX -&gt; ASCII</option>
      <option value="rot13">HEX -&gt; ASCII + ROT13</option>
      <option value="xor">HEX -&gt; XOR KEY</option>
    </select>
    <input id="xor-key" type="number" min="0" max="255" value="0" placeholder="XOR 0-255" style="width:90px;background:#050806;color:#33ff66;border:1px solid #267339;padding:6px;font-family:inherit;">
    <button type="button" onclick="decodeHexString(); refreshPackets();" style="width:auto;padding:6px 12px;font-size:12px;">DECODE / SYNC</button><button type="button" style="width:auto;padding:8px 12px;cursor:pointer;" onclick="navigator.clipboard?.writeText(document.getElementById('hex-output')?.innerText||'');this.innerText='COPIED!';setTimeout(()=>this.innerText='COPY DECODED',1200);">COPY DECODED</button>
  </div>
  <input id="hex-input" type="text" placeholder="Paste hex bytes (e.g. 48 45 4C 4C 4F) or click a packet..." style="width:100%;box-sizing:border-box;background:#050806;color:#33ff66;border:1px solid #267339;padding:8px;font-family:inherit;margin-bottom:8px;">
  <div id="hex-output" style="background:#050806;border-left:3px solid #33ff66;padding:8px;font-size:13px;min-height:28px;margin-bottom:8px;">Decoded output appears here...</div>
  <div id="pkt-list" style="max-height:150px;overflow-y:auto;font-size:11px;background:#050806;border:1px solid #1f5c2e;padding:8px;">Loading packets...</div>
</div>
<script>
function rot13Str(s) {
  return s.replace(/[a-zA-Z]/g, c => {
    const base = c <= 'Z' ? 65 : 97;
    return String.fromCharCode(((c.charCodeAt(0) - base + 13) % 26) + base);
  });
}
const MORSE_REV = {
  '.-':'A','-...':'B','-.-.':'C','-..':'D','.':'E','..-.':'F',
  '--.':'G','....':'H','..':'I','.---':'J','-.-':'K','.-..':'L',
  '--':'M','-.':'N','---':'O','.--.':'P','--.-':'Q','.-.':'R',
  '...':'S','-':'T','..-':'U','...-':'V','.--':'W','-..-':'X',
  '-.--':'Y','--..':'Z','-----':'0','.----':'1','..---':'2',
  '...--':'3','....-':'4','.....':'5','-....':'6','--...':'7',
  '---..':'8','----.':'9','/':' '
};
function decodeMorseStr(s) {
  return s.replace(/\[CW MORSE\]/gi, '').trim().split(/\s+/).map(t => MORSE_REV[t] || '').join('');
}
function decodeHexString() {
  const raw = (document.getElementById('hex-input')?.value || '').trim();
  const mode = document.getElementById('dec-mode')?.value || 'ascii';
  const xorVal = parseInt(document.getElementById('xor-key')?.value || '0', 10) & 255;
  const outEl = document.getElementById('hex-output');
  if (!outEl) return;
  if (/^[.\-\/\s]+$/.test(raw.replace(/\[CW MORSE\]/gi, '').trim()) && raw.includes('.')) {
    outEl.textContent = '[CW DECODED] ' + decodeMorseStr(raw);
    return;
  }
  const tokens = raw.replace(/0x/gi, '').split(/[^0-9a-fA-F]+/).filter(Boolean);
  if (!tokens.length) { outEl.textContent = 'Enter hex bytes to decode.'; return; }
  let bytes = [];
  for (const t of tokens) {
    const cleanHex = t.length % 2 === 1 ? '0' + t : t;
    for (let i = 0; i < cleanHex.length; i += 2) {
      const val = parseInt(cleanHex.slice(i, i + 2), 16);
      if (!Number.isNaN(val)) bytes.push(mode === 'xor' ? (val ^ xorVal) : val);
    }
  }
  let text = bytes.map(b => (b >= 32 && b <= 126) || b === 10 || b === 9 ? String.fromCharCode(b) : '.').join('');
  if (mode === 'rot13') text = rot13Str(text);
  outEl.textContent = text;
}
async function refreshPackets() {
  try {
    const r = await fetch('/packets', { cache: 'no-store' });
    const d = await r.json();
    const listEl = document.getElementById('pkt-list');
    if (!listEl) return;
    const pkts = d.packets || [];
    if (!pkts.length) { listEl.textContent = 'No packets captured yet.'; return; }
    listEl.innerHTML = pkts.map(p =>
      `<div style="padding:4px 0;border-bottom:1px solid #132919;cursor:pointer;" onclick="loadHexPacket('${p.hex.replace(/'/g, '')}')">` +
      `<b>[${p.ts}]</b> ${p.freq} kHz (${p.snr_db} dB): <span>${p.hex}</span></div>`
    ).join('');
    const hexIn = document.getElementById('hex-input');
    if (hexIn && !hexIn.value.trim() && pkts[0]?.hex) {
      hexIn.value = pkts[0].hex;
      decodeHexString();
    }
  } catch (e) {}
}
function loadHexPacket(hexStr) {
  const hexIn = document.getElementById('hex-input');
  if (hexIn) { hexIn.value = hexStr; decodeHexString(); }
}
document.addEventListener('DOMContentLoaded', () => {
  ['hex-input', 'dec-mode', 'xor-key'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('input', decodeHexString);
    if (el) el.addEventListener('change', decodeHexString);
  });
  refreshPackets();
  setInterval(refreshPackets, 5000);
});
</script>

<script>
(function() {
  let lastAutoHex = '';

  function scoreEnglish(str) {
    if (!str) return -999;
    let score = 0;
    for (let i = 0; i < str.length; i++) {
      const c = str.charCodeAt(i);
      if ((c >= 65 && c <= 90) || (c >= 97 && c <= 122) || c === 32) score += 2;
      else if (c >= 48 && c <= 57 || c === 45 || c === 47 || c === 46) score += 1;
      else if (c < 32 || c > 126) score -= 10;
      else score -= 1;
    }
    return score / str.length;
  }

  function crackHexBytes(hexInput) {
    const tokens = (hexInput || '').trim().split(/\s+/).filter(Boolean);
    const bytes = [];
    for (const t of tokens) {
      if (/^[0-9a-fA-F]{2}$/.test(t)) bytes.push(parseInt(t, 16));
    }
    if (!bytes.length) return null;

    let best = { method: 'RAW ASCII', text: '', score: -999 };

    // 1. Plain ASCII
    const plain = String.fromCharCode(...bytes);
    best = { method: 'ASCII', text: plain, score: scoreEnglish(plain) };

    // 2. Single-byte XOR brute force (0x01..0xFF)
    for (let k = 1; k <= 255; k++) {
      const xored = String.fromCharCode(...bytes.map(b => b ^ k));
      const sc = scoreEnglish(xored);
      if (sc > best.score + 0.15) {
        best = { method: 'XOR 0x' + k.toString(16).toUpperCase().padStart(2, '0'), text: xored, score: sc };
      }
    }

    // 3. ROT-13 check if plain ASCII looks scrambled
    const rot13 = plain.replace(/[a-zA-Z]/g, ch => {
      const base = ch <= 'Z' ? 65 : 97;
      return String.fromCharCode(((ch.charCodeAt(0) - base + 13) % 26) + base);
    });
    if (scoreEnglish(rot13) > best.score + 0.15) {
      best = { method: 'ROT-13', text: rot13, score: scoreEnglish(rot13) };
    }

    return best;
  }

  function autoFillAndCrack(hexStr) {
    const cleanHex = (hexStr || '').trim();
    if (!cleanHex || cleanHex === lastAutoHex) return;
    lastAutoHex = cleanHex;

    // Find the hex input/textarea and output element dynamically
    const inputs = Array.from(document.querySelectorAll('textarea, input[type="text"], input:not([type])'));
    const hexBox = inputs.find(el => (el.placeholder || '').toLowerCase().includes('hex') || (el.id || '').toLowerCase().includes('hex'));
    if (hexBox) {
      hexBox.value = cleanHex;
      hexBox.dispatchEvent(new Event('input', { bubbles: true }));
    }

    const res = crackHexBytes(cleanHex);
    if (!res) return;

    // Update decoder output box if present
    const allEls = Array.from(document.querySelectorAll('div, pre, p, span'));
    const outBox = allEls.find(el =>
      (el.id || '').toLowerCase().includes('decode') ||
      (el.innerText || '').includes('Decoded output appears here')
    );
    if (outBox) {
      outBox.innerHTML = `<span style="color:#88cc99;">[AUTO-LOCK // ${res.method}]</span> <b style="color:#33ff66;">${res.text}</b>`;
    }

    // Append cracked drop to incoming field transmissions log
    const msgLog = document.getElementById('msg-log');
    if (msgLog) {
      const now = new Date().toTimeString().slice(0, 8);
      const entry = document.createElement('div');
      entry.style.cssText = 'margin-bottom:6px;border-bottom:1px dashed #1f5c2e;padding-bottom:4px;';
      entry.innerHTML = `<span style="color:#88cc99;">[${now}] &lt;AUTO-CRACK:${res.method}&gt;</span> ${res.text}`;
      if (msgLog.innerText.includes('No incoming field transmissions') || msgLog.innerText.includes('Power on receiver')) {
        msgLog.innerHTML = '';
      }
      msgLog.prepend(entry);
    }
  }

  // Watch the transcript box for [HEX PACKET] drops and poll /packets automatically
  setInterval(async () => {
    const txEl = document.getElementById('transcript');
    if (txEl) {
      const m = txEl.innerText.match(/\[HEX PACKET\]\s*([0-9A-Fa-f]{2}(?:\s+[0-9A-Fa-f]{2})+)/);
      if (m) autoFillAndCrack(m[1]);
      const cm = txEl.innerText.match(/\[CAESAR\s*\+(\d+)\]\s*(.+)/);
      if (cm && window._lastCaesar !== txEl.innerText) {
        window._lastCaesar = txEl.innerText;
        const shift = parseInt(cm[1], 10) % 26;
        const decoded = cm[2].replace(/[A-Za-z]/g, c => {
          const base = c <= 'Z' ? 65 : 97;
          return String.fromCharCode(((c.charCodeAt(0) - base - shift + 26) % 26) + base);
        });
        const msgLog = document.getElementById('msg-log');
        if (msgLog) {
          const now = new Date().toTimeString().slice(0, 8);
          const entry = document.createElement('div');
          entry.style.padding = '3px 0';
          entry.innerHTML = `<span style="color:#88cc99;">[${now}] &lt;AUTO-CRACK:CAESAR-${shift}&gt;</span> ${decoded}`;
          if (msgLog.innerText.includes('No incoming field transmissions') || msgLog.innerText.includes('Power on receiver')) msgLog.innerHTML = '';
          msgLog.prepend(entry);
        }
      }
    }
    try {
      const r = await fetch('/packets');
      if (r.ok) {
        const d = await r.json();
        if (d.packets && d.packets.length > 0 && d.packets[0].hex) {
          autoFillAndCrack(d.packets[0].hex);
        }
      }
    } catch (e) {}
  }, 2000);
})();
</script>


<script>
(function() {
  const canvas = document.getElementById('waterfall-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const w = canvas.width;
  const h = canvas.height;
  ctx.fillStyle = '#020403';
  ctx.fillRect(0, 0, w, h);

  let analyser = null;
  let freqData = null;
  const player = document.getElementById('player');

  function initAudioAnalyser() {
    if (analyser || !player) return;
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const aCtx = new AudioCtx();
      const srcNode = aCtx.createMediaElementSource(player);
      analyser = aCtx.createAnalyser();
      analyser.fftSize = 128;
      freqData = new Uint8Array(analyser.frequencyBinCount);
      srcNode.connect(analyser);
      analyser.connect(aCtx.destination);
    } catch (e) {}
  }

  if (player) {
    player.addEventListener('play', initAudioAnalyser, { once: true });
  }

  let tick = 0;
  setInterval(() => {
    tick++;
    // Shift waterfall down by 1px
    const img = ctx.getImageData(0, 0, w, h - 1);
    ctx.putImageData(img, 0, 1);

    const freqText = (document.getElementById('freq')?.innerText || '').toUpperCase();
    const isBuzzer = freqText.includes('4625');
    const isBurst = freqText.includes('11420');
    const nowSec = performance.now() / 1000;

    if (analyser && freqData) {
      try { analyser.getByteFrequencyData(freqData); } catch (e) {}
    }

    let peakEnergy = 0;
    for (let x = 0; x < w; x++) {
      const norm = x / w;
      let val = 10 + Math.random() * 18; // noise floor

      if (isBuzzer) {
        // Rhythmic marker carrier spike every 1.4s
        const pulse = (nowSec % 1.4) < 0.35 ? 1 : 0.15;
        const dist = Math.abs(norm - 0.36);
        if (dist < 0.03) val += (220 * pulse) * (1 - dist / 0.03);
      } else if (isBurst) {
        // Wide FSK telemetry block bursts every 3.0s
        const burstOn = (nowSec % 3.0) < 1.8;
        if (burstOn && norm > 0.25 && norm < 0.75) {
          val += 150 + Math.sin(x * 0.4 + tick) * 55;
        }
      } else {
        // 7325 kHz narrow voice-band carrier
        const dist = Math.abs(norm - 0.5);
        if (dist < 0.14) {
          const bin = freqData ? freqData[Math.floor((dist / 0.14) * (freqData.length - 1))] : (90 + Math.sin(tick * 0.5 + x * 0.1) * 60);
          val += bin * (1 - dist / 0.14);
        }
      }

      if (val > peakEnergy) peakEnergy = val;
      const g = Math.min(255, Math.floor(val));
      const r = val > 210 ? Math.floor((val - 210) * 3) : 0;
      ctx.fillStyle = `rgb(${r},${g},${Math.floor(g * 0.35)})`;
      ctx.fillRect(x, 0, 1, 1);
    }

    // Update S-Meter and subtle oscillator drift
    const sEl = document.getElementById('s-meter');
    const dEl = document.getElementById('drift-readout');
    if (sEl) {
      const db = Math.min(30, Math.max(0, Math.floor((peakEnergy - 60) / 6)));
      sEl.innerText = peakEnergy > 80 ? `S9 +${db}dB` : 'S5 +0dB';
    }
    if (dEl && tick % 8 === 0) {
      const drift = ((Math.sin(nowSec * 0.3) * 0.04)).toFixed(2);
      dEl.innerText = `DRIFT: ${drift >= 0 ? '+' : ''}${drift} kHz`;
    }
  }, 60);
})();
</script>


<script>
(function() {
  // 1. Outbound DTMF / FSK Uplink Burst on TX submit
  function playTxBurst(text) {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const ctx = new AudioCtx();
      const dtmfPairs = [, [697, 1336], [697, 1477],
, [770, 1336], [770, 1477],
, [852, 1336], [852, 1477],
        [941, 1336]
      ];
      const steps = Math.min(8, Math.max(4, (text || 'TX').length));
      for (let i = 0; i < steps; i++) {
        const ch = (text || 'A').charCodeAt(i % (text || 'A').length);
        const pair = dtmfPairs[ch % dtmfPairs.length];
        const start = ctx.currentTime + i * 0.085;
        const stop = start + 0.065;
        pair.forEach(freq => {
          const osc = ctx.createOscillator();
          const gain = ctx.createGain();
          osc.type = 'sine';
          osc.frequency.setValueAtTime(freq, start);
          gain.gain.setValueAtTime(0.05, start);
          gain.gain.exponentialRampToValueAtTime(0.001, stop);
          osc.connect(gain);
          gain.connect(ctx.destination);
          osc.start(start);
          osc.stop(stop);
        });
      }
    } catch (e) {}
  }

  const txForm = document.querySelector('form[onsubmit*="sendReply"]');
  if (txForm) {
    txForm.addEventListener('submit', () => {
      const val = document.getElementById('msg-input')?.value || '';
      if (val.trim()) playTxBurst(val.trim());
    }, true);
  }

  // 2. Burn-After-Reading Self-Destruct Countdown on Auto-Cracked Drops
  let activeBurnTimer = null;
  let lastBurnSig = '';
  const glyphs = '#%&@!$*?01X-=/';

  setInterval(() => {
    const allEls = Array.from(document.querySelectorAll('div, pre, p, span'));
    const outBox = allEls.find(el =>
      (el.id || '').toLowerCase().includes('decode') ||
      (el.innerText || '').includes('[AUTO-LOCK //')
    );
    if (!outBox) return;
    const txt = outBox.innerText || '';
    if (!txt.includes('[AUTO-LOCK //') || txt.includes('[BURN IN') || txt.includes('[PURGED')) return;
    if (txt === lastBurnSig) return;
    lastBurnSig = txt;

    if (activeBurnTimer) clearInterval(activeBurnTimer);
    let secs = 15;
    const baseHtml = outBox.innerHTML;
    const plainMatch = txt.split(']');
    const secretText = (plainMatch[1] || txt).trim();

    activeBurnTimer = setInterval(() => {
      secs--;
      if (secs > 0) {
        outBox.innerHTML = `${baseHtml} <span style="color:#ff5555;font-size:11px;margin-left:6px;">[BURN IN ${secs}s]</span>`;
      } else {
        clearInterval(activeBurnTimer);
        activeBurnTimer = null;
        let frame = 0;
        const scramble = setInterval(() => {
          frame++;
          if (frame < 12) {
            const garbled = Array.from(secretText).map(c =>
              c === ' ' ? ' ' : glyphs[Math.floor(Math.random() * glyphs.length)]
            ).join('');
            outBox.innerHTML = `<span style="color:#ff5555;">[SCRAMBLING CARRIER...]</span> <span style="color:#88cc99;">${garbled}</span>`;
          } else {
            clearInterval(scramble);
            outBox.innerHTML = `<span style="color:#558866;">[BUFFER LOCKED // READY]</span>`;
          }
        }, 70);
      }
    }, 1000);
  }, 800);
})();
</script>


<script>
(function() {
  const MORSE = {
    A:'.-',B:'-...',C:'-.-.',D:'-..',E:'.',F:'..-.',G:'--.',H:'....',I:'..',
    J:'.---',K:'-.-',L:'.-..',M:'--',N:'-.',O:'---',P:'.--.',Q:'--.-',R:'.-.',
    S:'...',T:'-',U:'..-',V:'...-',W:'.--',X:'-..-',Y:'-.--',Z:'--..',
    '0':'-----','1':'.----','2':'..---','3':'...--','4':'....-','5':'.....',
    '6':'-....','7':'--...','8':'---..','9':'----.'
  };

  let cwQueue = [];
  let cwRunning = false;
  let lastCwText = '';

  function setLamp(on, charLabel) {
    const lamp = document.getElementById('cw-lamp');
    const dot = document.getElementById('cw-dot');
    if (!lamp || !dot) return;
    if (on) {
      lamp.style.color = '#33ff66';
      lamp.style.borderColor = '#33ff66';
      dot.style.background = '#33ff66';
      dot.style.boxShadow = '0 0 8px #33ff66';
      lamp.lastChild.textContent = 'CW TX: ' + (charLabel || '*');
    } else {
      lamp.style.color = '#558866';
      lamp.style.borderColor = '#1f5c2e';
      dot.style.background = '#143d1f';
      dot.style.boxShadow = 'none';
      if (!cwRunning) lamp.lastChild.textContent = 'CW IDLE';
    }
  }

  function beepCw(ms) {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(680, ctx.currentTime);
      gain.gain.setValueAtTime(0.025, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + ms / 1000);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + ms / 1000);
    } catch (e) {}
  }

  async function processCwQueue() {
    if (cwRunning) return;
    cwRunning = true;
    const dit = 65;
    while (cwQueue.length > 0) {
      const ch = cwQueue.shift();
      const code = MORSE[ch];
      if (!code) {
        await new Promise(r => setTimeout(r, dit * 3));
        continue;
      }
      for (let i = 0; i < code.length; i++) {
        const dur = code[i] === '-' ? dit * 3 : dit;
        setLamp(true, ch);
        beepCw(dur);
        await new Promise(r => setTimeout(r, dur));
        setLamp(false, ch);
        await new Promise(r => setTimeout(r, dit));
      }
      await new Promise(r => setTimeout(r, dit * 2));
    }
    cwRunning = false;
    setLamp(false);
  }

  function enqueueMorse(text) {
    const clean = (text || '').toUpperCase().replace(/[^A-Z0-9 ]/g, '').trim().slice(0, 24);
    if (!clean || clean === lastCwText) return;
    lastCwText = clean;
    cwQueue = clean.split('');
    processCwQueue();
  }

  setInterval(() => {
    if (typeof powered !== 'undefined' && !powered) return;
    const txEl = document.getElementById('transcript');
    if (txEl && txEl.innerText && !txEl.innerText.includes('Click POWER ON')) {
      enqueueMorse(txEl.innerText);
    }
  }, 1500);
})();
</script>


<script>
(function() {
  let xorTxEnabled = false;
  const XOR_KEY = 0x2A;

  // 1. Add Encrypt TX toggle & Vault bar right after the reply form
  const txForm = document.querySelector('form[onsubmit*="sendReply"]');
  if (txForm && !document.getElementById('cipher-ops-bar')) {
    const bar = document.createElement('div');
    bar.id = 'cipher-ops-bar';
    bar.style.cssText = 'display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px;align-items:center;';
    bar.innerHTML = `
      <button type="button" id="xor-toggle-btn" style="width:auto;padding:6px 10px;font-size:11px;border-color:#267339;color:#88cc99;">[TX: PLAIN]</button>
      <button type="button" id="save-drop-btn" style="width:auto;padding:6px 10px;font-size:11px;border-color:#267339;color:#88cc99;">[PIN DROP]</button>
      <button type="button" id="export-vault-btn" style="width:auto;padding:6px 10px;font-size:11px;border-color:#267339;color:#88cc99;">[EXPORT DOSSIER (<span id="vault-count">0</span>)]</button>
    `;
    txForm.parentNode.insertBefore(bar, txForm.nextSibling);

    const toggleBtn = document.getElementById('xor-toggle-btn');
    toggleBtn.addEventListener('click', () => {
      xorTxEnabled = !xorTxEnabled;
      toggleBtn.textContent = xorTxEnabled ? '[TX: XOR-HEX 0x2A]' : '[TX: PLAIN]';
      toggleBtn.style.color = xorTxEnabled ? '#33ff66' : '#88cc99';
      toggleBtn.style.borderColor = xorTxEnabled ? '#33ff66' : '#267339';
    });

    // Intercept form submit in capture phase to XOR-encode msg-input when enabled
    txForm.addEventListener('submit', () => {
      if (!xorTxEnabled) return;
      const msgInput = document.getElementById('msg-input');
      if (!msgInput || !msgInput.value.trim()) return;
      const raw = msgInput.value.trim();
      if (raw.startsWith('[HEX PACKET]')) return;
      const hexBytes = Array.from(new TextEncoder().encode(raw))
        .map(b => (b ^ XOR_KEY).toString(16).toUpperCase().padStart(2, '0'))
        .join(' ');
      msgInput.value = '[HEX PACKET] ' + hexBytes;
    }, true);

    // 2. Intercept Vault (localStorage persistence + .txt dossier export)
    const VAULT_KEY = 'a_cipher_vault_v1';
    function loadVault() {
      try { return JSON.parse(localStorage.getItem(VAULT_KEY) || '[]'); } catch (e) { return []; }
    }
    function saveVault(items) {
      localStorage.setItem(VAULT_KEY, JSON.stringify(items.slice(0, 50)));
      const c = document.getElementById('vault-count');
      if (c) c.textContent = String(items.length);
    }
    saveVault(loadVault());

    document.getElementById('save-drop-btn').addEventListener('click', () => {
      const freq = document.getElementById('freq')?.innerText || 'UNKNOWN';
      const tx = document.getElementById('transcript')?.innerText || '';
      if (!tx) return;
      const items = loadVault();
      items.unshift({
        time: new Date().toISOString(),
        freq,
        transcript: tx
      });
      saveVault(items);
      const btn = document.getElementById('save-drop-btn');
      btn.textContent = '[PINNED OK]';
      setTimeout(() => { btn.textContent = '[PIN DROP]'; }, 1200);
    });

    document.getElementById('export-vault-btn').addEventListener('click', () => {
      const items = loadVault();
      const lines = [
        '=== A-CIPHER-LOCAL // INTERCEPT DOSSIER ===',
        'EXPORTED: ' + new Date().toISOString(),
        'TOTAL DROPS: ' + items.length,
        '-------------------------------------------',
        ...items.map((it, idx) => `#${idx + 1} [${it.time}] (${it.freq})\n${it.transcript}\n`)
      ];
      const blob = new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'a-cipher-dossier-' + Date.now() + '.txt';
      a.click();
    });
  }
})();
</script>


<script>
(function() {
  const freqBar = document.getElementById('freq-bar');
  if (!freqBar || document.getElementById('mem-bank-bar')) return;

  const MEM_KEY = 'a_cipher_mem_banks_v1';
  const defaults = {
    M1: { freq: '7325', label: 'M1: 7325 CIPHER' },
    M2: { freq: '4625', label: 'M2: 4625 BUZZER' },
    M3: { freq: '11420', label: 'M3: 11420 BURST' },
    M4: { freq: '7325', label: 'M4: GUARD CH' }
  };

  function loadMem() {
    try { return Object.assign({}, defaults, JSON.parse(localStorage.getItem(MEM_KEY) || '{}')); }
    catch (e) { return Object.assign({}, defaults); }
  }
  function saveMem(mem) {
    localStorage.setItem(MEM_KEY, JSON.stringify(mem));
  }

  const memBar = document.createElement('div');
  memBar.id = 'mem-bank-bar';
  memBar.style.cssText = 'display:flex;gap:6px;flex-wrap:wrap;margin:8px 0 12px 0;align-items:center;';
  freqBar.parentNode.insertBefore(memBar, freqBar.nextSibling);

  function renderMemBar() {
    const mem = loadMem();
    memBar.innerHTML = '<span style="font-size:11px;color:#88cc99;letter-spacing:1px;">MEM:</span>';
    ['M1', 'M2', 'M3', 'M4'].forEach(slot => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.style.cssText = 'width:auto;flex:1;padding:6px 8px;font-size:11px;border-color:#267339;color:#33ff66;';
      btn.textContent = mem[slot].label;
      btn.title = 'Click to recall ' + slot + ' | Shift+Click to store current frequency';
      btn.addEventListener('click', (e) => {
        if (e.shiftKey) {
          const curTxt = document.getElementById('freq')?.innerText || '7325 kHz';
          const matchedFreq = curTxt.includes('4625') ? '4625' : (curTxt.includes('11420') ? '11420' : (curTxt.includes('5195') ? '5195' : '7325'));
          const updated = loadMem();
          updated[slot] = { freq: matchedFreq, label: slot + ': ' + curTxt.slice(0, 14) };
          saveMem(updated);
          renderMemBar();
          return;
        }
        if (typeof tuneFreq === 'function') tuneFreq(mem[slot].freq);
      });
      memBar.appendChild(btn);
    });
  }

  renderMemBar();
})();
</script>

</body>
</html>"""

FREQ_BANDS = {
    "7325": {"label": "7325 kHz CIPHER", "mode": "cipher", "voice": "kal"},
    "4625": {"label": "4625 kHz BUZZER", "mode": "buzzer", "voice": "rms"},
    "11420": {"label": "11420 kHz BURST", "mode": "burst", "voice": "slt"},
    "5195": {"label": "5195 kHz CW", "mode": "cw", "voice": "kal"},
}
CURRENT_FREQ = "7325"

def parse_freq(path_str):
    if "?" not in path_str:
        return CURRENT_FREQ
    qs = path_str.split("?", 1)[1]
    for part in qs.split("&"):
        if part.startswith("freq="):
            val = part.split("=", 1)[1].strip()
            if val in FREQ_BANDS:
                return val
    return "7325"


def build_band_audio_args(freq_key):
    band = FREQ_BANDS.get(freq_key, FREQ_BANDS["7325"])
    mode = band["mode"]
    voice = band["voice"]
    if mode == "buzzer":
        expr = "0.14*sin(2*3.14159265*780*t)*if(lt(mod(t,1.4),0.35),1,0)+0.05*sin(2*3.14159265*260*t)*if(lt(mod(t,1.4),0.35),1,0)"
        return [
            "-f", "lavfi", "-i", f"aevalsrc={expr}:s=22050:d=20",
            "-af", "highpass=f=220,lowpass=f=2800",
            "-c:a", "libmp3lame", "-ac", "1", "-b:a", "48k", "-f", "mp3", "pipe:1"
        ]
    if mode == "burst":
        expr = "0.065*sin(2*3.14159265*(1150+350*sin(2*3.14159265*3.5*t))*t)*if(lt(mod(t,3.0),1.8),1,0.1)"
        return [
            "-f", "lavfi", "-i", f"aevalsrc={expr}:s=22050:d=20",
            "-af", "highpass=f=350,lowpass=f=2200",
            "-c:a", "libmp3lame", "-ac", "1", "-b:a", "48k", "-f", "mp3", "pipe:1"
        ]
    if mode == "cw":
        expr = "0.12*sin(2*3.14159265*680*t)*(if(lt(mod(t,1.6),0.12),1,0)+if(between(mod(t,1.6),0.24,0.60),1,0)+if(between(mod(t,1.6),0.72,0.84),1,0)+if(between(mod(t,1.6),0.96,1.08),1,0))"
        return [
            "-f", "lavfi", "-i", f"aevalsrc={expr}:s=22050:d=20",
            "-af", "highpass=f=300,lowpass=f=2400",
            "-c:a", "libmp3lame", "-ac", "1", "-b:a", "48k", "-f", "mp3", "pipe:1"
        ]
    return voice


class RadioHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        route = self.path.split("?", 1)[0]
        if route == "/packets":
            items = list(PACKET_HISTORY)
            payload = (json.dumps({"count": len(items), "packets": items}) + "\n").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if route == "/stream":
            import subprocess
            f_key = parse_freq(self.path)
            _src_txt = CURRENT_BROADCAST.get("transcript", "") if "CURRENT_BROADCAST" in globals() else ""
            record_packet(f_key, _src_txt)
            f_info = FREQ_BANDS[f_key]
            audio_spec = build_band_audio_args(f_key)
            if isinstance(audio_spec, list):
                cmd = ["ffmpeg", "-nostdin", "-loglevel", "error"] + audio_spec
            else:
                msg = f"{f_info['label']} station active. Transmission nominal."
                cmd = [
                    "/bin/sh", "-c",
                    f'flite -t "{msg}" -o /tmp/cipher_band.wav 2>/dev/null && ffmpeg -nostdin -loglevel error -re -i /tmp/cipher_band.wav -c:a libmp3lame -b:a 64k -f mp3 pipe:1 || ffmpeg -nostdin -loglevel error -f lavfi -i "sine=frequency=660:duration=4" -c:a libmp3lame -b:a 64k -f mp3 pipe:1'
                ]
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                while True:
                    chunk = proc.stdout.read(4096)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                proc.kill()
                proc.wait()
            return
        if route == "/stream":
            import subprocess
            f_key = parse_freq(self.path)
            f_info = FREQ_BANDS[f_key]
            audio_spec = build_band_audio_args(f_key)
            if isinstance(audio_spec, list):
                cmd = ["ffmpeg", "-nostdin", "-loglevel", "error"] + audio_spec
            else:
                # Speak a short band callsign via flite + ffmpeg mp3 pipe
                msg = f"{f_info['label']} station active. Transmission nominal."
                cmd = [
                    "/bin/sh", "-c",
                    f'flite -t "{msg}" -o /tmp/cipher_band.wav 2>/dev/null && ffmpeg -nostdin -loglevel error -re -i /tmp/cipher_band.wav -c:a libmp3lame -b:a 64k -f mp3 pipe:1 || ffmpeg -nostdin -loglevel error -f lavfi -i "sine=frequency=660:duration=4" -c:a libmp3lame -b:a 64k -f mp3 pipe:1'
                ]
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                while True:
                    chunk = proc.stdout.read(4096)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except Exception:
                    proc.kill()
            return
        if route == "/tune":
            global CURRENT_FREQ
            requested = parse_freq(self.path)
            CURRENT_FREQ = requested
            band_label = FREQ_BANDS[CURRENT_FREQ]["label"]
            payload = (json.dumps({"freq": CURRENT_FREQ, "band": band_label}) + "\n").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        if self.path.split("?", 1)[0] == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"ok")
            return
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(HTML_PAGE.encode("utf-8"))
        elif self.path == "/status":
            client_ip = self.headers.get("CF-Connecting-IP", self.client_address[0])
            now_ts = time.time()
            with STATE_LOCK:
                ACTIVE_CLIENTS[client_ip] = now_ts
                stale = [ip for ip, t in ACTIVE_CLIENTS.items() if now_ts - t > 10]
                for ip in stale:
                    del ACTIVE_CLIENTS[ip]
                CURRENT_BROADCAST["listeners"] = max(1, len(ACTIVE_CLIENTS))
                payload = json.dumps(CURRENT_BROADCAST).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)
        elif self.path.startswith("/audio/"):
            fname = os.path.basename(self.path)
            fpath = os.path.join(OUTPUT_DIR, fname)
            if os.path.exists(fpath):
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.end_headers()
                with open(fpath, "rb") as f:
                    self.wfile.write(f.read())
            else:
                self.send_error(404)
        elif self.path == "/drop":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                payload = json.loads(raw)
                secret = str(payload.get("text", "")).strip()[:120]
                kind = str(payload.get("kind", "CAESAR")).upper()
                if kind not in ("CAESAR", "HEX", "MORSE"):
                    kind = "CAESAR"
                if secret:
                    with STATE_LOCK:
                        if len(CUSTOM_DROPS) < 20:
                            CUSTOM_DROPS.append((secret, kind))
                    print(f"[DROP QUEUED] ({kind}) {secret}")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            except Exception:
                self.send_error(400)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == "/reply":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                payload = json.loads(raw)
                callsign = html.escape(str(payload.get("callsign", "ANON"))[:20]) or "ANON"
                msg_text = html.escape(str(payload.get("text", ""))[:200])
                client_ip = self.headers.get("CF-Connecting-IP", self.client_address[0])
                now_ts = time.time()
                with STATE_LOCK:
                    if msg_text and (now_ts - LAST_POST.get(client_ip, 0) >= 2.0):
                        LAST_POST[client_ip] = now_ts
                        entry = {
                            "time": datetime.datetime.now().strftime("%H:%M:%S"),
                            "callsign": callsign,
                            "text": msg_text
                        }
                        MESSAGES.append(entry)
                        del MESSAGES[:-25]
                        CURRENT_BROADCAST["messages"] = MESSAGES[-25:]
                        with open(MSG_FILE, "w", encoding="utf-8") as f:
                            json.dump(MESSAGES, f, indent=2)
                        print(f"[RX] <{callsign}> {msg_text}")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            except Exception:
                self.send_error(400)
        else:
            self.send_error(404)


def run_server():
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("0.0.0.0", PORT), RadioHandler) as httpd:
        print(f"=== A-CIPHER RADIO TUNER LIVE AT http://127.0.0.1:{PORT} ===")
        httpd.serve_forever()

if __name__ == "__main__":
    threading.Thread(target=run_server, daemon=True).start()
    asyncio.run(broadcast_loop())
