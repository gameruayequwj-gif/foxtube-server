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

def get_cookie_args():
    if os.path.exists("/etc/secrets/cookies.txt"):
        return ["--cookies", "/etc/secrets/cookies.txt"]
    if os.path.exists("cookies.txt"):
        return ["--cookies", "cookies.txt"]
    return []

def descargar_en_fondo(video_id, salida_mp4):
    if video_id in en_proceso:
        return
    en_proceso.add(video_id)
    fallidos.discard(video_id)
    try:
        url = "https://" + "www." + "youtube" + ".com/watch?v=" + video_id"
        cmd = [
            "yt-dlp",
            *get_cookie_args(),
            "--no-playlist",
            "--no-warnings",
            "-f", "18/best[ext=mp4][acodec!=none][vcodec!=none]/best[ext=mp4]",
            "-o", salida_mp4,
            url
        ]
        subprocess.run(cmd, check=True, timeout=180)
    except Exception as e:
        print("Error descargando:", e)
        fallidos.add(video_id)
    finally:
        en_proceso.discard(video_id)

class FoxTubeHandler(BaseHTTPRequestHandler):
    def send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_cors()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)

        if parsed.path == "/search":
            q = qs.get("q", ["popular"])[0]
            resultados = []
            try:
                cmd = [
                    "yt-dlp",
                    *get_cookie_args(),
                    "--flat-playlist",
                    "--dump-single-json",
                    "--no-warnings",
                    f"ytsearch16:{q}"
                ]
                out = subprocess.check_output(cmd, timeout=25).decode("utf-8", errors="ignore")
                data = json.loads(out)
                for entry in data.get("entries", []):
                    vid = entry.get("id")
                    if not vid:
                        continue
                    vistas = entry.get("view_count") or 0
                    resultados.append({
                        "id": vid,
                        "title": entry.get("title") or "Video",
                        "author": entry.get("uploader") or entry.get("channel") or "Canal",
                        "views": f"{vistas:,} vistas" if vistas else "FoxTube"
                    })
            except Exception as e:
                print("Error search:", e)

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps(resultados).encode("utf-8"))
            return

        if parsed.path == "/thumb":
            vid = qs.get("id", [""])[0]
            thumb_url = f"https://ytimg.com{vid}/hqdefault.jpg"
            try:
                req = urllib.request.Request(thumb_url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=10) as resp:
                    img_bytes = resp.read()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_cors()
                self.end_headers()
                self.wfile.write(img_bytes)
            except Exception:
                self.send_response(404)
                self.end_headers()
            return

        if parsed.path == "/prepare":
            vid = qs.get("id", [""])[0]
            salida = os.path.join(tempfile.gettempdir(), f"fox_{vid}.mp4")
            if os.path.exists(salida) and os.path.getsize(salida) > 10000:
                estado = "ready"
            elif vid in fallidos:
                estado = "error"
            else:
                if vid not in en_proceso:
                    threading.Thread(target=descargar_en_fondo, args=(vid, salida), daemon=True).start()
                estado = "preparing"

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_cors()
            self.end_headers()
            self.wfile.write(json.dumps({"status": estado}).encode("utf-8"))
            return

        if parsed.path == "/stream":
            vid = qs.get("id", [""])[0]
            salida = os.path.join(tempfile.gettempdir(), f"fox_{vid}.mp4")
            if not os.path.exists(salida) or os.path.getsize(salida) < 10000:
                descargar_en_fondo(vid, salida)

            if os.path.exists(salida) and os.path.getsize(salida) > 10000:
                file_size = os.path.getsize(salida)
                range_header = self.headers.get("Range")
                if range_header:
                    byte1, byte2 = 0, None
                    m = range_header.replace("bytes=", "").split("-")
                    if m[0]:
                        byte1 = int(m[0])
                    if len(m) > 1 and m[1]:
                        byte2 = int(m[1])
                    if byte2 is None or byte2 >= file_size:
                        byte2 = file_size - 1
                    length = byte2 - byte1 + 1

                    self.send_response(206)
                    self.send_header("Content-Type", "video/mp4")
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {byte1}-{byte2}/{file_size}")
                    self.send_header("Content-Length", str(length))
                    self.send_cors()
                    self.end_headers()
                    with open(salida, "rb") as f:
                        f.seek(byte1)
                        self.wfile.write(f.read(length))
                else:
                    self.send_response(200)
                    self.send_header("Content-Type", "video/mp4")
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Length", str(file_size))
                    self.send_cors()
                    self.end_headers()
                    with open(salida, "rb") as f:
                        self.wfile.write(f.read())
            else:
                self.send_response(404)
                self.send_cors()
                self.end_headers()
            return

        self.send_response(200)
        self.send_cors()
        self.end_headers()
        self.wfile.write(b"FoxTube Server OK")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    print(f"Servidor FoxTube escuchando en puerto {port}")
    ThreadedHTTPServer(("0.0.0.0", port), FoxTubeHandler).serve_forever()
