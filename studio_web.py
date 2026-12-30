import urllib.error
from audio_engine import generer_voix_off, mixer_audio_sur_video
from video_engine import produire_video_intelligente
import base64, json, os, re, ssl, subprocess, time, traceback, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import imageio_ffmpeg
from ddgs import DDGS
from cles_cf import CF_ACCOUNT_ID, CF_API_TOKEN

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

messages_historique = [{
    "role": "system",
    "content": (
        "Tu es un réalisateur et monteur IA. Tu écris des scénarios, fais des recherches web (rechercher_sur_web), "
        "génères des images (generer_image), crées des clips MP4 (creer_clip_video) et assembles les clips en un film complet (assembler_film). "
        "Réponds toujours clairement en français."
    )
}]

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
        return f"Succès : image enregistrée sous '{nom}'"
    except Exception as e:
        return f"Erreur image : {e}"

def creer_clip_video(nom_image_source, duree_secondes, mouvement, medias_crees):
    print(f"🎥 [Vidéo] {nom_image_source} ({duree_secondes}s)...")
    try:
        nom_img = os.path.basename(nom_image_source)
        chemin_img = os.path.join(DOSSIER_MEDIA, nom_img)
        if not os.path.exists(chemin_img):
            return f"Erreur : '{nom_img}' introuvable."
        duree = max(2, min(15, int(duree_secondes)))
        frames = duree * 25
        nom_vid = nom_img.rsplit(".", 1)[0] + ".mp4"
        chemin_vid = os.path.join(DOSSIER_MEDIA, nom_vid)
        filtre = (
            f"scale=1920:1080,zoompan=z='1.15':x='iw/2-(iw/zoom/2)+on*1.5':y='ih/2-(ih/zoom/2)':d={frames}:s=1280x720:fps=25"
            if mouvement == "panoramique" else
            f"scale=1920:1080,zoompan=z='min(zoom+0.0015,1.25)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1280x720:fps=25"
        )
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([ffmpeg_bin, "-y", "-loop", "1", "-i", chemin_img, "-vf", filtre, "-c:v", "libx264", "-t", str(duree), "-pix_fmt", "yuv420p", chemin_vid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        medias_crees.append({"type": "video", "url": f"/media/{nom_vid}"})
        return f"Succès : clip vidéo généré sous '{nom_vid}'"
    except Exception as e:
        return f"Erreur vidéo : {e}"

def assembler_film(nom_film, medias_crees):
    print("🎞️ [Montage] Assemblage de tous les clips MP4...")
    try:
        clips = sorted([
            f for f in os.listdir(DOSSIER_MEDIA)
            if f.endswith(".mp4") and not f.startswith("film_")
        ], key=lambda x: os.path.getmtime(os.path.join(DOSSIER_MEDIA, x)))
        if len(clips) < 2:
            return f"Erreur : il faut au moins 2 clips MP4 dans {DOSSIER_MEDIA} (trouvé : {len(clips)})."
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
        print(f"🏆 Film complet exporté : {nom_propre}")
        return f"Succès : {len(clips)} clips assemblés dans le film complet '{nom_propre}'"
    except Exception as e:
        return f"Erreur montage : {e}"


def generer_video_ia(nom_image_source, prompt_mouvement_anglais, medias_crees):
    try:
        nom_img = os.path.basename(nom_image_source)
        chemin_img = os.path.join(DOSSIER_MEDIA, nom_img)
        if not os.path.exists(chemin_img):
            return f"Erreur : image '{nom_img}' introuvable."
        nom_vid = nom_img.rsplit(".", 1)[0] + "_ia.mp4"
        chemin_vid = os.path.join(DOSSIER_MEDIA, nom_vid)
        statut = produire_video_intelligente(chemin_img, chemin_vid, prompt_mouvement_anglais)
        medias_crees.append({"type": "video", "url": f"/media/{nom_vid}"})
        return f"{statut} : enregistré sous '{nom_vid}'"
    except Exception as e:
        return f"Erreur vidéo IA : {e}"

TOOLS = [
    {"type": "function", "function": {"name": "rechercher_sur_web", "description": "Recherche des informations sur Internet.", "parameters": {"type": "object", "properties": {"requete": {"type": "string"}}, "required": ["requete"]}}},
    {"type": "function", "function": {"name": "generer_image", "description": "Genere une image haute qualite.", "parameters": {"type": "object", "properties": {"prompt_anglais": {"type": "string"}, "nom_fichier": {"type": "string"}}, "required": ["prompt_anglais", "nom_fichier"]}}},
    {"type": "function", "function": {"name": "creer_clip_video", "description": "Anime une image en clip video MP4.", "parameters": {"type": "object", "properties": {"nom_image_source": {"type": "string"}, "duree_secondes": {"type": "integer"}, "mouvement": {"type": "string", "enum": ["zoom_avant", "panoramique"]}}, "required": ["nom_image_source", "duree_secondes", "mouvement"]}}},
    {"type": "function", "function": {"name": "assembler_film", "description": "Assemble tous les clips MP4 du dossier en un film complet.", "parameters": {"type": "object", "properties": {"nom_film": {"type": "string"}}, "required": ["nom_film"]}}},
    {"type": "function", "function": {"name": "generer_video_ia", "description": "Anime reellement une image avec une IA video generative.", "parameters": {"type": "object", "properties": {"nom_image_source": {"type": "string"}, "prompt_mouvement_anglais": {"type": "string"}}, "required": ["nom_image_source", "prompt_mouvement_anglais"]}}},
    {"type": "function", "function": {"name": "generer_voix_off", "description": "Genere un fichier audio MP3 de voix off en francais.", "parameters": {"type": "object", "properties": {"texte_francais": {"type": "string"}, "nom_fichier": {"type": "string"}}, "required": ["texte_francais", "nom_fichier"]}}},
    {"type": "function", "function": {"name": "mixer_audio_sur_video", "description": "Mixe un fichier audio sur une video MP4.", "parameters": {"type": "object", "properties": {"nom_video": {"type": "string"}, "nom_audio": {"type": "string"}}, "required": ["nom_video", "nom_audio"]}}}
]

def appeler_cf(msgs):
    if len(msgs) > 12:
        msgs = [msgs[0]] + msgs[-8:]
        while len(msgs) > 1 and msgs[1].get("role") == "tool":
            msgs.pop(1)
    req = urllib.request.Request(f"{CF_BASE}/{MODELE_TEXTE}", data=json.dumps({"messages": msgs, "tools": TOOLS}).encode(), headers=HEADERS)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=45) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        print("⚠️ Détail Cloudflare :", e.read().decode())
        raise

class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            with open("index.html", "rb") as f:
                self.wfile.write(f.read())
        elif self.path.startswith("/media/"):
            chemin = os.path.join(DOSSIER_MEDIA, os.path.basename(self.path))
            if os.path.exists(chemin):
                self.send_response(200)
                self.send_header("Content-Type", "video/mp4" if chemin.endswith(".mp4") else "audio/mpeg" if chemin.endswith((".mp3", ".wav", ".m4a")) else "image/png" if chemin.endswith(".png") else "image/jpeg")
                self.end_headers()
                with open(chemin, "rb") as f:
                    self.wfile.write(f.read())
            else:
                self.send_error(404)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == "/api/reset":
            del messages_historique[1:]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b"{\"ok\":true}")
            return
        if self.path == "/api/upload":
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length).decode())
            nom_orig = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(body["filename"]))
            chemin = os.path.join(DOSSIER_MEDIA, nom_orig)
            raw_b64 = body["data_url"].split(",", 1)[1]
            contenu_bytes = base64.b64decode(raw_b64)
            with open(chemin, "wb") as f:
                f.write(contenu_bytes)

            ext = nom_orig.lower()
            media_obj = None
            if ext.endswith((".jpg", ".jpeg", ".png", ".webp")):
                media_obj = {"type": "image", "url": f"/media/{nom_orig}"}
                note = f"Photo '{nom_orig}' enregistrée dans mes_scenes. Tu peux maintenant me demander de l'animer ou de l'utiliser !"
                messages_historique.append({"role": "user", "content": f"[Système : L'utilisateur vient d'importer l'image '{nom_orig}' dans mes_scenes.]"})
            elif ext.endswith((".mp4", ".mov", ".webm")):
                media_obj = {"type": "video", "url": f"/media/{nom_orig}"}
                note = f"Vidéo '{nom_orig}' enregistrée dans mes_scenes. Elle est prête pour le montage !"
                messages_historique.append({"role": "user", "content": f"[Système : L'utilisateur vient d'importer la vidéo '{nom_orig}' dans mes_scenes.]"})
            elif ext.endswith((".mp3", ".wav", ".m4a", ".ogg")):
                media_obj = {"type": "audio", "url": f"/media/{nom_orig}"}
                note = f"Fichier audio '{nom_orig}' enregistré dans mes_scenes."
                messages_historique.append({"role": "user", "content": f"[Système : L'utilisateur vient d'importer le fichier audio '{nom_orig}' dans mes_scenes.]"})
            else:
                texte_lu = contenu_bytes.decode("utf-8", errors="ignore")[:8000]
                note = f"Document texte '{nom_orig}' lu et transmis à l'agent ({len(texte_lu)} caractères). Que dois-je en faire ?"
                messages_historique.append({"role": "user", "content": f"Voici le contenu du fichier '{nom_orig}' que j'ai importé :\n\n{texte_lu}"})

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

                for _ in range(15):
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
                            elif n == "generer_video_ia":
                                out = generer_video_ia(a.get("nom_image_source", ""), a.get("prompt_mouvement_anglais", ""), medias)
                            else:
                                out = f"Outil inconnu : {n}"
                            messages_historique.append({"role": "tool", "tool_call_id": fc["id"], "content": out})
                    else:
                        reply = res.get("response", "")
                        messages_historique.append({"role": "assistant", "content": reply})
                        break
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", errors="ignore")
                del messages_historique[1:]
                reply = f"❌ Erreur API ({e.code}) : {detail}"
            except Exception as e:
                traceback.print_exc()
                del messages_historique[1:]
                reply = f"❌ Erreur interne : {e}"

            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"reply": reply, "medias": medias}).encode())

PORT = 8080
print(f"🌐 Studio Web complet lancé sur : http://localhost:{PORT}")
webbrowser.open(f"http://localhost:{PORT}")
ThreadingHTTPServer(("127.0.0.1", PORT), StudioHandler).serve_forever()
