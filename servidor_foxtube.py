from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
from urllib.parse import urlparse, parse_qs
import json, subprocess, urllib.request, os, tempfile, threading, glob

class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True

en_proceso = set()
fallidos = set()

COOKIE_FILE = os.path.join(tempfile.gettempdir(), "yt_cookies.txt")
if os.environ.get("YT_COOKIES"):
    with open(COOKIE_FILE, "w", encoding="utf-8") as cf:
        cf.write(os.environ.get("YT_COOKIES"))

def limpiar_id(vid):
    if vid.startswith("RD") and len(vid) >= 13:
        return vid[2:13]
    return vid

def limpiar_cache_viejo(temp_dir):
    try:
        archivos = sorted(glob.glob(os.path.join(temp_dir, "pocket_*.mp4")), key=os.path.getmtime)
        while len(archivos) > 25:
            os.remove(archivos.pop(0))
    except Exception:
        pass

def descargar_crudo(vid_real, raw_pattern):
    yt_url = "https://" + "www." + "youtube" + ".com/watch?v=" + vid_real
    estrategias = [
        ["yt-dlp", "--no-part", "--no-playlist", "--extractor-args", "youtube:player_client=android_vr", "-f", "18/worst[ext=mp4]/worst", "-o", raw_pattern, yt_url],
        ["yt-dlp", "--no-part", "--no-playlist", "--extractor-args", "youtube:player_client=ios", "-f", "18/worst[ext=mp4]/worst", "-o", raw_pattern, yt_url],
        ["yt-dlp", "--no-part", "--no-playlist", "--js-runtimes", "node", "--remote-components", "ejs:github", "--extractor-args", "youtube:player_client=mweb", "-f", "18/worst[ext=mp4]/worst", "-o", raw_pattern, yt_url]
    ]
    for cmd in estrategias:
        if os.path.exists(COOKIE_FILE):
            cmd.insert(1, "--cookies")
            cmd.insert(2, COOKIE_FILE)
        subprocess.call(cmd)
        encontrados = glob.glob(raw_pattern.replace("%(ext)s", "*"))
        validos = [f for f in encontrados if os.path.getsize(f) > 10000]
        if validos:
            return validos[0]
    return None

def convertir_en_segundo_plano(vid):
    vid_real = limpiar_id(vid)
    temp_dir = tempfile.gettempdir()
    limpiar_cache_viejo(temp_dir)
    raw_pattern = os.path.join(temp_dir, f"raw_{vid_real}.%(ext)s")
    tmp_file = os.path.join(temp_dir, f"tmp_{vid_real}.mp4")
    out_file = os.path.join(temp_dir, f"pocket_{vid_real}.mp4")

    try:
        archivo_crudo = descargar_crudo(vid_real, raw_pattern)
        if archivo_crudo:
            res = subprocess.call([
                "ffmpeg", "-y", "-i", archivo_crudo,
                "-t", "1800",
                "-vf", "scale=320:180", "-r", "20",
                "-c:v", "libx264", "-preset", "ultrafast",
                "-profile:v", "baseline", "-level", "1.3", "-pix_fmt", "yuv420p", "-b:v", "220k",
                "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "48k", "-ac", "1", "-ar", "22050",
                "-movflags", "+faststart", tmp_file
            ])
            for f in glob.glob(os.path.join(temp_dir, f"raw_{vid_real}.*")):
                try: os.remove(f)
                except Exception: pass
            if res == 0 and os.path.exists(tmp_file) and os.path.getsize(tmp_file) > 10000:
                os.replace(tmp_file, out_file)
            else:
                fallidos.add(vid_real)
        else:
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
            self.responder_json({"status": "FoxTube Cookies+AndroidVR Online"})

        elif parsed.path == "/search":
            q = params.get("q", ["musica"])[0]
            try:
                cmd = ["yt-dlp", f"ytsearch12:{q}", "--dump-single-json", "--flat-playlist", "--no-warnings"]
                if os.path.exists(COOKIE_FILE):
                    cmd.insert(1, "--cookies")
                    cmd.insert(2, COOKIE_FILE)
                res = subprocess.check_output(cmd).decode("utf-8", errors="ignore")
                data = json.loads(res)
                videos = []
                for e in data.get("entries", []):
                    eid = e.get("id", "")
                    if len(eid) != 11:
                        continue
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
print(f"Servidor FoxTube COOKIES+ANDROID_VR corriendo en puerto {puerto}...")
ThreadedHTTPServer(("0.0.0.0", puerto), FoxTubeHandler).serve_forever()
