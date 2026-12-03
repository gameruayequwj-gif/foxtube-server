from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.parse import urlparse, parse_qs
import json, subprocess, urllib.request, os, tempfile, glob

class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True

def preparar_video(vid):
    temp_dir = tempfile.gettempdir()
    raw_pattern = os.path.join(temp_dir, f"raw_{vid}.%(ext)s")
    tmp_file = os.path.join(temp_dir, f"tmp_{vid}.mp4")
    ready_file = os.path.join(temp_dir, f"pocket_{vid}.mp4")
    yt_base = "https://" + "www." + "youtube" + ".com/watch?v="

    if not os.path.exists(ready_file):
        subprocess.call([
            "yt-dlp", "--no-part",
            "--extractor-args", "youtube:player_client=android,ios,web",
            "-f", "18/worst[ext=mp4]/worst",
            "-o", raw_pattern, yt_base + vid
        ])
        archivos = glob.glob(os.path.join(temp_dir, f"raw_{vid}.*"))
        if archivos:
            res = subprocess.call([
                "ffmpeg", "-y", "-i", archivos[0],
                "-vf", "scale=320:180", "-r", "24",
                "-c:v", "libx264", "-preset", "ultrafast", "-profile:v", "baseline", "-level", "1.3", "-pix_fmt", "yuv420p", "-b:v", "280k",
                "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "64k", "-ac", "2", "-ar", "44100",
                "-movflags", "+faststart", tmp_file
            ])
            if res == 0 and os.path.exists(tmp_file):
                os.replace(tmp_file, ready_file)
    return ready_file if os.path.exists(ready_file) else None

class FoxTubeHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        if parsed.path == "/":
            self.responder_json({"status": "FoxTube Server Online"})

        elif parsed.path == "/search":
            q = params.get("q", ["musica"])[0]
            cmd = ["yt-dlp", f"ytsearch10:{q}", "--dump-single-json", "--flat-playlist", "--no-warnings"]
            res = subprocess.check_output(cmd).decode("utf-8", errors="ignore")
            data = json.loads(res)
            videos = []
            for e in data.get("entries", []):
                videos.append({
                    "id": e.get("id", ""),
                    "title": e.get("title", "Sin titulo"),
                    "author": e.get("uploader", "YouTube"),
                    "views": str(e.get("view_count") or 0) + " vistas"
                })
            self.responder_json(videos)

        elif parsed.path == "/prepare":
            vid = params.get("id", [""])[0]
            archivo = preparar_video(vid)
            self.responder_json({"ok": archivo is not None})

        elif parsed.path == "/stream":
            vid = params.get("id", [""])[0]
            ready_file = preparar_video(vid)
            if ready_file:
                size = os.path.getsize(ready_file)
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                with open(ready_file, "rb") as f:
                    self.wfile.write(f.read())

        elif parsed.path == "/thumb":
            vid = params.get("id", [""])[0]
            url_img = "https://" + "i." + "ytimg" + ".com/vi/" + vid + "/mqdefault.jpg"
            img = urllib.request.urlopen(url_img).read()
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(img)))
            self.end_headers()
            self.wfile.write(img)

    def responder_json(self, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

puerto = int(os.environ.get("PORT", 10000))
print(f"Servidor FoxTube Nube corriendo en puerto {puerto}...")
ThreadedHTTPServer(("0.0.0.0", puerto), FoxTubeHandler).serve_forever()
