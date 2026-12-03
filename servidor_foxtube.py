from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.parse import urlparse, parse_qs, quote
import json, subprocess, urllib.request, os, tempfile, threading, glob

class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True

en_proceso = set()
fallidos = set()

PIPED_INSTANCES = [
    "https://kavin.rocks",
    "https://adminforge.de",
    "https://private.coffee",
    "https://ducks.party",
    "https://tokhmi.xyz"
]

def limpiar_id(vid):
    if vid.startswith("RD") and len(vid) >= 13:
        return vid[2:13]
    return vid

def limpiar_cache_viejo(temp_dir):
    try:
        archivos = sorted(glob.glob(os.path.join(temp_dir, "pocket_*.mp4")), key=os.path.getmtime)
        while len(archivos) > 40:
            os.remove(archivos.pop(0))
    except Exception:
        pass

def obtener_url_piped(vid_real):
    for base in PIPED_INSTANCES:
        try:
            req = urllib.request.Request(f"{base}/streams/{vid_real}", headers={"User-Agent": "Mozilla/5.0"})
            raw = urllib.request.urlopen(req, timeout=8).read().decode("utf-8", errors="ignore")
            data = json.loads(raw)
            for s in data.get("videoStreams", []):
                if not s.get("videoOnly") and "mp4" in s.get("mimeType", ""):
                    return s.get("url")
            for s in data.get("videoStreams", []):
                if "mp4" in s.get("mimeType", "") and s.get("height", 999) <= 360:
                    audios = data.get("audioStreams", [])
                    if audios:
                        return (s.get("url"), audios[0].get("url"))
        except Exception:
            continue
    return None

def convertir_en_segundo_plano(vid):
    vid_real = limpiar_id(vid)
    temp_dir = tempfile.gettempdir()
    limpiar_cache_viejo(temp_dir)
    tmp_file = os.path.join(temp_dir, f"tmp_{vid_real}.mp4")
    out_file = os.path.join(temp_dir, f"pocket_{vid_real}.mp4")

    try:
        fuente = obtener_url_piped(vid_real)
        if fuente:
            if isinstance(fuente, tuple):
                v_url, a_url = fuente
                cmd = [
                    "ffmpeg", "-y", "-i", v_url, "-i", a_url,
                    "-t", "1800", "-vf", "scale=320:180", "-r", "20",
                    "-c:v", "libx264", "-preset", "ultrafast",
                    "-profile:v", "baseline", "-level", "1.3", "-pix_fmt", "yuv420p", "-b:v", "220k",
                    "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "48k", "-ac", "1", "-ar", "22050",
                    "-movflags", "+faststart", tmp_file
                ]
            else:
                cmd = [
                    "ffmpeg", "-y", "-i", fuente,
                    "-t", "1800", "-vf", "scale=320:180", "-r", "20",
                    "-c:v", "libx264", "-preset", "ultrafast",
                    "-profile:v", "baseline", "-level", "1.3", "-pix_fmt", "yuv420p", "-b:v", "220k",
                    "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "48k", "-ac", "1", "-ar", "22050",
                    "-movflags", "+faststart", tmp_file
                ]
            res = subprocess.call(cmd)
            if res == 0 and os.path.exists(tmp_file) and os.path.getsize(tmp_file) > 10000:
                os.replace(tmp_file, out_file)
                return

        yt_url = "https://" + "www." + "youtube" + ".com/watch?v=" + vid_real
        raw_mp4 = os.path.join(temp_dir, f"raw_{vid_real}.mp4")
        subprocess.call(["yt-dlp", "--no-part", "--no-playlist", "-f", "18/worst[ext=mp4]/worst", "-o", raw_mp4, yt_url])
        if os.path.exists(raw_mp4) and os.path.getsize(raw_mp4) > 10000:
            res = subprocess.call([
                "ffmpeg", "-y", "-i", raw_mp4,
                "-t", "1800", "-vf", "scale=320:180", "-r", "20",
                "-c:v", "libx264", "-preset", "ultrafast",
                "-profile:v", "baseline", "-level", "1.3", "-pix_fmt", "yuv420p", "-b:v", "220k",
                "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "48k", "-ac", "1", "-ar", "22050",
                "-movflags", "+faststart", tmp_file
            ])
            try: os.remove(raw_mp4)
            except Exception: pass
            if res == 0 and os.path.exists(tmp_file) and os.path.getsize(tmp_file) > 10000:
                os.replace(tmp_file, out_file)
                return

        fallidos.add(vid_real)
    except Exception:
        fallidos.add(vid_real)
    finally:
        en_proceso.discard(vid_real)

class FoxTubeHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)

        if parsed.path == "/":
            self.responder_json({"status": "FoxTube Piped+YTDLP Hybrid Online"})

        elif parsed.path == "/search":
            q = params.get("q", ["musica"])[0]
            for base in PIPED_INSTANCES:
                try:
                    req = urllib.request.Request(f"{base}/search?q={quote(q)}&filter=videos", headers={"User-Agent": "Mozilla/5.0"})
                    raw = urllib.request.urlopen(req, timeout=6).read().decode("utf-8", errors="ignore")
                    data = json.loads(raw)
                    videos = []
                    for item in data.get("items", []):
                        url_v = item.get("url", "")
                        if "v=" in url_v:
                            eid = url_v.split("v=")[-1][:11]
                            if len(eid) == 11:
                                videos.append({
                                    "id": eid,
                                    "title": item.get("title", "Sin titulo"),
                                    "author": item.get("uploaderName", "YouTube"),
                                    "views": str(item.get("views") or 0) + " vistas"
                                })
                    if videos:
                        self.responder_json(videos[:12])
                        return
                except Exception:
                    continue

            try:
                cmd = ["yt-dlp", f"ytsearch12:{q}", "--dump-single-json", "--flat-playlist", "--no-warnings"]
                res = subprocess.check_output(cmd).decode("utf-8", errors="ignore")
                data = json.loads(res)
                videos = []
                for e in data.get("entries", []):
                    eid = e.get("id", "")
                    if len(eid) == 11:
                        videos.append({
                            "id": eid,
                            "title": e.get("title", "Sin titulo"),
                            "author": e.get("uploader", "YouTube"),
                            "views": str(e.get("view_count") or 0) + " vistas"
                        })
                self.responder_json(videos)
            except Exception:
                self.responder_json([])

        elif parsed.path == "/prepare":
            vid_real = limpiar_id(params.get("id", [""])[0])
            out_file = os.path.join(tempfile.gettempdir(), f"pocket_{vid_real}.mp4")

            if os.path.exists(out_file) and os.path.getsize(out_file) > 10000:
                self.responder_json({"status": "ready"})
            elif vid_real in fallidos:
                fallidos.discard(vid_real)
                self.responder_json({"status": "error"})
            else:
                if vid_real not in en_proceso:
                    en_proceso.add(vid_real)
                    threading.Thread(target=convertir_en_segundo_plano, args=(vid_real,), daemon=True).start()
                self.responder_json({"status": "working"})

        elif parsed.path == "/stream":
            vid_real = limpiar_id(params.get("id", [""])[0])
            out_file = os.path.join(tempfile.gettempdir(), f"pocket_{vid_real}.mp4")
            if os.path.exists(out_file):
                size = os.path.getsize(out_file)
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Content-Length", str(size))
                self.end_headers()
                with open(out_file, "rb") as f:
                    self.wfile.write(f.read())

        elif parsed.path == "/thumb":
            vid_real = limpiar_id(params.get("id", [""])[0])
            try:
                url_img = "https://" + "i." + "ytimg" + ".com/vi/" + vid_real + "/mqdefault.jpg"
                img = urllib.request.urlopen(url_img, timeout=10).read()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(img)))
                self.end_headers()
                self.wfile.write(img)
            except Exception:
                self.send_response(404)
                self.end_headers()

    def responder_json(self, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

puerto = int(os.environ.get("PORT", 10000))
print(f"Servidor FoxTube HIBRIDO PIPED+YTDLP corriendo en puerto {puerto}...")
ThreadedHTTPServer(("0.0.0.0", puerto), FoxTubeHandler).serve_forever()
