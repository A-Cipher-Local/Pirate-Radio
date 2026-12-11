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

def generate_segment_script():
    now = datetime.datetime.now().strftime("%I:%M %p")
    mode = random.choices(
        ["CIPHER_DROP", "NUMBERS_STATION", "MIDNIGHT_REPORT", "STATION_ID", "SYNTH_DRONE"],
        weights=[30, 20, 20, 15, 15]
    )[0]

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
        seq += 1
        mode, freq, spoken_text, display_text = generate_segment_script()
        raw_wav = os.path.join(OUTPUT_DIR, f"raw_{seq}.wav")
        final_mp3 = os.path.join(OUTPUT_DIR, f"seg_{seq}.mp3")

        if mode == "SYNTH_DRONE":
            generate_drone_wav(raw_wav, duration=9.0)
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
        print(f"[{CURRENT_BROADCAST['timestamp']}] [{freq}] ({mode}) {display_text}")
        await asyncio.sleep(14)

HTML_PAGE = """<!DOCTYPE html>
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
</style>
</head>
<body>
<div class="radio">
  <div class="header"><span>NODE: A-CIPHER-LOCAL // RX: <b id="rx-count">1</b></span><span id="clock">--:--:--</span></div>
  <div class="dial">
    <div class="freq" id="freq">7325 kHz CIPHER</div>
    <div class="mode" id="mode">STANDBY</div>
  </div>
  <div class="transcript" id="transcript">Click POWER ON RECEIVER to lock onto the cipher stream...</div>
  <button id="btn" onclick="startRadio()">[ POWER ON RECEIVER ]</button>
  <audio id="player"></audio>
</div>
  <div style="margin-top:18px;border-top:1px solid #1f5c2e;padding-top:14px;">
    <div style="font-size:12px;color:#88cc99;margin-bottom:8px;letter-spacing:1px;">// INCOMING FIELD TRANSMISSIONS</div>
    <form onsubmit="sendReply(event)" style="display:flex;gap:6px;margin-bottom:10px;flex-wrap:wrap;">
      <input id="callsign" maxlength="20" placeholder="CALLSIGN" style="background:#050806;color:#33ff66;border:1px solid #267339;padding:8px;font-family:inherit;width:110px;">
      <input id="msg-input" maxlength="200" placeholder="Transmit reply or decoded key..." style="background:#050806;color:#33ff66;border:1px solid #267339;padding:8px;font-family:inherit;flex:1;min-width:160px;">
      <button type="submit" style="width:auto;padding:8px 14px;cursor:pointer;">TX</button>
    </form>
    <div id="msg-log" style="background:#050806;border:1px solid #1f5c2e;padding:10px;max-height:160px;overflow-y:auto;font-size:12px;">
      <div style="color:#558866;">Power on receiver or transmit to sync log...</div>
    </div>
  </div>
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
</body>
</html>
"""

class RadioHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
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

    def do_POST(self):
        if self.path == "/reply":
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                payload = json.loads(raw)
                callsign = html.escape(str(payload.get("callsign", "ANON"))[:20]) or "ANON"
                msg_text = html.escape(str(payload.get("text", ""))[:200])
                if msg_text:
                    entry = {
                        "time": datetime.datetime.now().strftime("%H:%M:%S"),
                        "callsign": callsign,
                        "text": msg_text
                    }
                    MESSAGES.append(entry)
                    del MESSAGES[:-25]
                    CURRENT_BROADCAST["messages"] = MESSAGES[-25:]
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
