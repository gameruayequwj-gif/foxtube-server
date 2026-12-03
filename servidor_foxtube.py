from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.parse import urlparse, parse_qs
import json, subprocess, urllib.request, os

class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True

class FoxTubeHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        yt_base = "https://" + "www." + "youtube" + ".com/watch?v="

        if parsed.path == "/":
            self.responder_json({"status": "FoxTube Live Stream Online"})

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

        elif parsed.path == "/stream":
            vid = params.get("id", [""])[0]
            # 1. Obtiene la URL directa del flujo ligero de YouTube en 1 segundo
            url_cmd = [
                "yt-dlp", "-g",
                "--extractor-args", "youtube:player_client=android,ios",
                "-f", "18/worst[ext=mp4]/worst",
                yt_base + vid
            ]
            stream_url = subprocess.check_output(url_cmd).decode("utf-8").splitlines()[0].strip()

            # 2. Hace streaming en vivo con FFmpeg a 3GP 320x180 (igual que notPipe)
            self.send_response(200)
            self.send_header("Content-Type", "video/3gpp")
            self.end_headers()

            ff_cmd = [
                "ffmpeg", "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5",
                "-i", stream_url,
                "-vf", "scale=320:180", "-r", "20",
                "-c:v", "mpeg4", "-b:v", "260k",
                "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "22050",
                "-f", "3gp", "pipe:1"
            ]
            proc = subprocess.Popen(ff_cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                while True:
                    chunk = proc.stdout.read(16384)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
            except Exception:
                pass
            finally:
                proc.kill()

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
print(f"Servidor FoxTube STREAMING EN VIVO corriendo en puerto {puerto}...")
ThreadedHTTPServer(("0.0.0.0", puerto), FoxTubeHandler).serve_forever()
