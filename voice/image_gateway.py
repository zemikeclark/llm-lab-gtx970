"""Image gateway for Open WebUI (OpenAI images API) in front of stable-diffusion.cpp's sd-server.
Before each picture it makes room in VRAM: if a big chat model (Qwen 4B or the 35B) is loaded, it asks the
llama-server router to unload it (Gemma and the 0.5B models can stay). Then it forwards the request and keeps a
32x20 thumbnail of the newest picture in /var/lib/llm-lab/office/art for the pixel office's wall painting.
127.0.0.1 only, Bearer key required; one picture at a time."""
import base64, json, os, subprocess, threading, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
KEY = open("/etc/llm-lab/api-key").read().strip()
SD = "http://127.0.0.1:8085"; LLM = "http://127.0.0.1:8080"; ART = "/var/lib/llm-lab/office/art"
SMALL = {"gemma-4-e2b-fast", "office-intern", "qwen0.5b-base"}
lock = threading.Lock()
def call(url, body=None, timeout=600):
    r = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None,
                               {"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=timeout))
def make_room():
    try:
        for m in call(LLM + "/models")["data"]:
            if m.get("status", {}).get("value") == "loaded" and m["id"] not in SMALL:
                call(LLM + "/models/unload", {"model": m["id"]})
    except Exception: pass
def thumb(b64):
    try:
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "-", "-vf", "scale=32:20", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             input=base64.b64decode(b64), capture_output=True, check=True).stdout
        with open(ART + "/.latest.rgb", "wb") as f: f.write(raw)
        os.replace(ART + "/.latest.rgb", ART + "/latest.rgb")
    except Exception: pass
class H(BaseHTTPRequestHandler):
    def _send(self, code, body):
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
    def _ok(self):
        if self.headers.get("Authorization", "") == "Bearer " + KEY: return True
        self._send(401, b'{"error":"bad key"}'); return False
    def do_GET(self):
        if not self._ok(): return
        self._send(200, json.dumps({"data": [{"id": "sd-turbo", "object": "model"}]}).encode())
    def do_POST(self):
        if not self._ok(): return
        if not self.path.rstrip("/").endswith("/images/generations"): return self._send(404, b"{}")
        try:
            req = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 100_000)))
            body = {"prompt": str(req.get("prompt", ""))[:1000], "n": 1, "size": "512x512", "response_format": "b64_json"}
            with lock:
                make_room()
                res = call(SD + "/v1/images/generations", body, timeout=900)
            if res.get("data") and res["data"][0].get("b64_json"): thumb(res["data"][0]["b64_json"])
            self._send(200, json.dumps(res).encode())
        except Exception as e:
            self._send(500, json.dumps({"error": str(e)[:300]}).encode())
    def log_message(self, *a): pass
ThreadingHTTPServer(("127.0.0.1", 8084), H).serve_forever()
