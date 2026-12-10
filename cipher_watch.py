#!/usr/bin/env python3
import json
import re
import time
import urllib.request

URL = "http://127.0.0.1:8765/status"

def caesar_decode(text: str, shift: int) -> str:
    out = []
    for ch in text:
        if "A" <= ch <= "Z":
            out.append(chr((ord(ch) - ord("A") - shift) % 26 + ord("A")))
        elif "a" <= ch <= "z":
            out.append(chr((ord(ch) - ord("a") - shift) % 26 + ord("a")))
        else:
            out.append(ch)
    return "".join(out)

last_seq = None
while True:
    try:
        with urllib.request.urlopen(URL, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        seq = data.get("seq")
        if seq and seq != last_seq:
            last_seq = seq
            transcript = data.get("transcript", "")
            print(f"[{data.get('timestamp')}] ({data.get('freq')}) {transcript}")
            m_caesar = re.search(r"\[CAESAR \+(\d+)\]\s+(.+)", transcript)
            if m_caesar:
                shift = int(m_caesar.group(1))
                print(f"   -> DECODED: {caesar_decode(m_caesar.group(2), shift)}")
            m_hex = re.search(r"\[HEX PACKET\]\s+([0-9A-F ]+)", transcript)
            if m_hex:
                raw_bytes = bytes(int(h, 16) for h in m_hex.group(1).split())
                print(f"   -> ASCII: {raw_bytes.decode('utf-8', errors='replace')}")
    except Exception:
        pass
    time.sleep(2)
