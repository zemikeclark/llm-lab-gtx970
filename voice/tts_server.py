"""Tiny OpenAI-compatible text-to-speech server for Open WebUI: POST /v1/audio/speech -> MP3.
Piper (local, CPU) makes the speech; ffmpeg turns WAV into MP3. 127.0.0.1 only, Bearer key required."""
import io, json, os, subprocess, sys, threading, wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from piper_tts import PiperVoice
KEY = open(os.environ.get("KEY_FILE", "/etc/llm-lab/api-key")).read().strip()
VOICES = {"lessac": "/srv/models/piper/en_US-lessac-medium.onnx"}
loaded = {n: PiperVoice.load(p) for n, p in VOICES.items()}
lock = threading.Lock()

class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def _auth(self):
        if self.headers.get("Authorization", "") != "Bearer " + KEY:
            self._send(401, b'{"error":"bad key"}'); return False
        return True
    def do_GET(self):
        if not self._auth(): return
        if self.path.startswith("/v1/models"): self._send(200, json.dumps({"data": [{"id": "piper"}]}).encode())
        elif self.path.startswith("/v1/audio/voices"): self._send(200, json.dumps({"voices": [{"id": v, "name": v} for v in VOICES]}).encode())
        else: self._send(404, b"{}")
    def do_POST(self):
        if not self._auth(): return
        if not self.path.startswith("/v1/audio/speech"): return self._send(404, b"{}")
        try:
            req = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 200_000)))
            text = str(req.get("input", ""))[:4000].strip()
            if not text: return self._send(400, b'{"error":"empty input"}')
            v = loaded.get(req.get("voice"), loaded["lessac"])
            buf = io.BytesIO()
            with lock, wave.open(buf, "wb") as w: v.synthesize_wav(text, w)
            mp3 = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "wav", "-i", "-", "-f", "mp3", "-b:a", "96k", "-"],
                                 input=buf.getvalue(), capture_output=True, check=True).stdout
            self._send(200, mp3, "audio/mpeg")
        except Exception as e:
            self._send(500, json.dumps({"error": str(e)[:200]}).encode())
    def log_message(self, *a): pass

ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8083), H).serve_forever()
