import base64, json, os, re, ssl, subprocess, time, traceback, urllib.error, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import imageio_ffmpeg
from ddgs import DDGS
from cles_cf import CF_ACCOUNT_ID, CF_API_TOKEN
from video_engine import produire_video_intelligente
from audio_engine import generer_voix_off, mixer_audio_sur_video, definir_voix

CF_DOMAIN = "api.cloudflare." + "com"
CF_BASE = f"https://{CF_DOMAIN}/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run"
MODELE_TEXTE = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
MODELE_IMAGE = "@cf/black-forest-labs/flux-1-schnell"
DOSSIER_MEDIA = os.path.expanduser("~/mes_scenes")
os.makedirs(DOSSIER_MEDIA, exist_ok=True)

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
HEADERS = {"Authorization": f"Bearer {CF_API_TOKEN}", "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}

SYSTEM_PROMPT = (
    "Tu es un realisateur et monteur IA. Tu ecris des scenarios, cherches sur le web (rechercher_sur_web), "
    "generes des images (generer_image), animes des videos (creer_clip_video), assembles des films (assembler_film), "
    "crees des voix off en francais (generer_voix_off) et mixes l audio sur la video (mixer_audio_sur_video). "
    "Reponds toujours en francais."
)

messages_historique = [{"role": "system", "content": SYSTEM_PROMPT}]

def rechercher_sur_web(requete):
    print(f"🔎 [Web] {requete}")
    try:
        return json.dumps(DDGS().text(requete, max_results=5), ensure_ascii=False)
    except Exception as e:
        return f"Erreur : {e}"

def generer_image(prompt_anglais, nom_fichier, medias_crees):
    print(f"🎨 {prompt_anglais[:50]}...")
    try:
        nom = re.sub(r"[^a-zA-Z0-9_-]", "_", nom_fichier)
        if not nom.endswith(".jpg"):
            nom += f"_{int(time.time())}.jpg"
        chemin = os.path.join(DOSSIER_MEDIA, nom)
        req = urllib.request.Request(f"{CF_BASE}/{MODELE_IMAGE}", data=json.dumps({"prompt": prompt_anglais, "steps": 4}).encode(), headers=HEADERS)
        with urllib.request.urlopen(req, context=ctx, timeout=45) as resp:
            img_b64 = json.loads(resp.read().decode())["result"]["image"]
            with open(chemin, "wb") as f:
                f.write(base64.b64decode(img_b64))
        medias_crees.append({"type": "image", "url": f"/media/{nom}"})
        return f"Succes : image enregistree sous '{nom}'"
    except Exception as e:
        return f"Erreur image : {e}"

def creer_clip_video(nom_image_source, duree_secondes, mouvement, medias_crees):
    try:
        nom_img = os.path.basename(nom_image_source)
        chemin_img = os.path.join(DOSSIER_MEDIA, nom_img)
        if not os.path.exists(chemin_img):
            return f"Erreur : '{nom_img}' introuvable."
        nom_vid = nom_img.rsplit(".", 1)[0] + ".mp4"
        chemin_vid = os.path.join(DOSSIER_MEDIA, nom_vid)
        statut = produire_video_intelligente(chemin_img, chemin_vid, mouvement)
        medias_crees.append({"type": "video", "url": f"/media/{nom_vid}"})
        return f"{statut} : '{nom_vid}'"
    except Exception as e:
        return f"Erreur video : {e}"

def assembler_film(nom_film, medias_crees):
    print("🎞️ [Montage] Assemblage...")
    try:
        clips = sorted([
            f for f in os.listdir(DOSSIER_MEDIA)
            if f.endswith(".mp4") and not f.startswith("film_")
        ], key=lambda x: os.path.getmtime(os.path.join(DOSSIER_MEDIA, x)))
        if len(clips) < 2:
            return f"Erreur : il faut au moins 2 clips MP4 (trouve : {len(clips)})."
        nom_propre = "film_" + re.sub(r"[^a-zA-Z0-9_-]", "_", nom_film)
        if not nom_propre.endswith(".mp4"):
            nom_propre += f"_{int(time.time())}.mp4"
        chemin_film = os.path.join(DOSSIER_MEDIA, nom_propre)
        liste_txt = os.path.join(DOSSIER_MEDIA, "liste_montage.txt")
        with open(liste_txt, "w") as lf:
            for c in clips:
                lf.write(f"file '{os.path.join(DOSSIER_MEDIA, c)}'\n")
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", liste_txt, "-c:v", "libx264", "-pix_fmt", "yuv420p", chemin_film], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        medias_crees.append({"type": "video", "url": f"/media/{nom_propre}"})
        return f"Succes : {len(clips)} clips assembles dans '{nom_propre}'"
    except Exception as e:
        return f"Erreur montage : {e}"

TOOLS = [
    {"type": "function", "function": {"name": "rechercher_sur_web", "description": "Recherche sur Internet.", "parameters": {"type": "object", "properties": {"requete": {"type": "string"}}, "required": ["requete"]}}},
    {"type": "function", "function": {"name": "generer_image", "description": "Genere une image cinema.", "parameters": {"type": "object", "properties": {"prompt_anglais": {"type": "string"}, "nom_fichier": {"type": "string"}}, "required": ["prompt_anglais", "nom_fichier"]}}},
    {"type": "function", "function": {"name": "creer_clip_video", "description": "Anime une image en clip video MP4.", "parameters": {"type": "object", "properties": {"nom_image_source": {"type": "string"}, "duree_secondes": {"type": "integer"}, "mouvement": {"type": "string"}}, "required": ["nom_image_source"]}}},
    {"type": "function", "function": {"name": "assembler_film", "description": "Assemble les clips MP4 du dossier en un film.", "parameters": {"type": "object", "properties": {"nom_film": {"type": "string"}}, "required": ["nom_film"]}}},
    {"type": "function", "function": {"name": "generer_voix_off", "description": "Genere un fichier audio MP3 de voix off en francais.", "parameters": {"type": "object", "properties": {"texte_francais": {"type": "string"}, "nom_fichier": {"type": "string"}}, "required": ["texte_francais", "nom_fichier"]}}},
    {"type": "function", "function": {"name": "mixer_audio_sur_video", "description": "Mixe un fichier audio sur une video MP4.", "parameters": {"type": "object", "properties": {"nom_video": {"type": "string"}, "nom_audio": {"type": "string"}}, "required": ["nom_video", "nom_audio"]}}}
]

def appeler_cf(msgs):
    req = urllib.request.Request(f"{CF_BASE}/{MODELE_TEXTE}", data=json.dumps({"messages": msgs, "tools": TOOLS}).encode(), headers=HEADERS)
    with urllib.request.urlopen(req, context=ctx, timeout=45) as resp:
        return json.loads(resp.read().decode())

class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            with open(os.path.expanduser("~/index.html"), "rb") as f:
                self.wfile.write(f.read())
        elif self.path.startswith("/media/"):
            chemin = os.path.join(DOSSIER_MEDIA, os.path.basename(self.path))
            if not os.path.exists(chemin):
                self.send_error(404)
                return
            ctype = "video/mp4" if chemin.endswith(".mp4") else "audio/mpeg" if chemin.endswith((".mp3", ".wav", ".m4a")) else "image/png" if chemin.endswith(".png") else "image/jpeg"
            taille = os.path.getsize(chemin)
            range_header = self.headers.get("Range")
            try:
                if range_header:
                    m = re.match(r"bytes=(\d+)-(\d*)", range_header)
                    debut = int(m.group(1))
                    fin = int(m.group(2)) if m.group(2) else taille - 1
                    longueur = fin - debut + 1
                    self.send_response(206)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {debut}-{fin}/{taille}")
                    self.send_header("Content-Length", str(longueur))
                    self.end_headers()
                    with open(chemin, "rb") as f:
                        f.seek(debut)
                        self.wfile.write(f.read(longueur))
                else:
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Length", str(taille))
                    self.end_headers()
                    with open(chemin, "rb") as f:
                        self.wfile.write(f.read())
            except BrokenPipeError:
                pass
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == "/api/voice":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length).decode())
            nom_voix = definir_voix(body.get("genre", "homme"))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"voix": nom_voix}).encode())
            return

        if self.path == "/api/reset":
            messages_historique[:] = [{"role": "system", "content": SYSTEM_PROMPT}]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok":true}')
            return

        if self.path == "/api/upload":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length).decode())
            nom_orig = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(body["filename"]))
            chemin = os.path.join(DOSSIER_MEDIA, nom_orig)
            contenu_bytes = base64.b64decode(body["data_url"].split(",", 1)[1])
            with open(chemin, "wb") as f:
                f.write(contenu_bytes)
            ext = nom_orig.lower()
            media_obj = None
            if ext.endswith((".jpg", ".jpeg", ".png", ".webp")):
                media_obj = {"type": "image", "url": f"/media/{nom_orig}"}
                note = f"Photo '{nom_orig}' importee dans mes_scenes."
            elif ext.endswith((".mp4", ".mov", ".webm")):
                media_obj = {"type": "video", "url": f"/media/{nom_orig}"}
                note = f"Video '{nom_orig}' importee dans mes_scenes."
            elif ext.endswith((".mp3", ".wav", ".m4a", ".ogg")):
                media_obj = {"type": "audio", "url": f"/media/{nom_orig}"}
                note = f"Audio '{nom_orig}' importe dans mes_scenes."
            else:
                texte_lu = contenu_bytes.decode("utf-8", errors="ignore")[:6000]
                note = f"Document '{nom_orig}' lu ({len(texte_lu)} caracteres)."
                messages_historique.append({"role": "user", "content": f"Contenu du fichier '{nom_orig}' :\n{texte_lu}"})
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"filename": nom_orig, "media": media_obj, "bot_note": note}).encode())
            return

        if self.path == "/api/chat":
            medias, reply = [], ""
            try:
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length).decode())
                messages_historique.append({"role": "user", "content": body["message"]})

                for _ in range(12):
                    rep = appeler_cf(messages_historique)
                    if not rep or not rep.get("success"):
                        reply = f"⚠️ Erreur Cloudflare : {rep}"
                        break
                    res = rep["result"]
                    calls = res.get("tool_calls") or []
                    if calls:
                        fcalls = []
                        for i, c in enumerate(calls):
                            cid = c.get("id") or f"call_{int(time.time())}_{i}"
                            nom = c.get("name") or c.get("function", {}).get("name")
                            args = c.get("arguments") if "arguments" in c else c.get("function", {}).get("arguments", "{}")
                            fcalls.append({"id": cid, "type": "function", "function": {"name": nom, "arguments": args if isinstance(args, str) else json.dumps(args)}})
                        messages_historique.append({"role": "assistant", "content": res.get("response") or "", "tool_calls": fcalls})
                        for fc in fcalls:
                            n = fc["function"]["name"]
                            a = json.loads(fc["function"]["arguments"])
                            if n == "rechercher_sur_web":
                                out = rechercher_sur_web(a.get("requete", ""))
                            elif n == "generer_image":
                                out = generer_image(a.get("prompt_anglais", ""), a.get("nom_fichier", "scene"), medias)
                            elif n == "creer_clip_video":
                                out = creer_clip_video(a.get("nom_image_source", ""), a.get("duree_secondes", 4), a.get("mouvement", "zoom_avant"), medias)
                            elif n == "assembler_film":
                                out = assembler_film(a.get("nom_film", "montage_final"), medias)
                            elif n == "generer_voix_off":
                                out = generer_voix_off(a.get("texte_francais", ""), a.get("nom_fichier", "voix_off"), medias)
                            elif n == "mixer_audio_sur_video":
                                out = mixer_audio_sur_video(a.get("nom_video", ""), a.get("nom_audio", ""), medias)
                            else:
                                out = f"Outil inconnu : {n}"
                            messages_historique.append({"role": "tool", "tool_call_id": fc["id"], "content": out})
                    else:
                        reply = res.get("response", "")
                        messages_historique.append({"role": "assistant", "content": reply})
                        break
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", errors="ignore")
                print(f"⚠️ Detail HTTP {e.code} : {detail}")
                messages_historique[:] = [{"role": "system", "content": SYSTEM_PROMPT}]
                reply = f"❌ Erreur API ({e.code}) : {detail}"
            except Exception as e:
                traceback.print_exc()
                messages_historique[:] = [{"role": "system", "content": SYSTEM_PROMPT}]
                reply = f"❌ Erreur interne : {e}"

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"reply": reply, "medias": medias}).encode())

PORT = 8080
print(f"🌐 Studio Web propre lance sur : http://localhost:{PORT}")
webbrowser.open(f"http://localhost:{PORT}")
ThreadingHTTPServer(("127.0.0.1", PORT), StudioHandler).serve_forever()
