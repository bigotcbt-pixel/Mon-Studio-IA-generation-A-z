import certifi
from image_engine import produire_image_intelligente, definir_moteur_image
import base64, json, os, re, ssl, subprocess, time, traceback, urllib.error, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import imageio_ffmpeg
from ddgs import DDGS
from cles_cf import CF_ACCOUNT_ID, CF_API_TOKEN, AGNES_KEY
from video_engine import produire_video_intelligente
from audio_engine import generer_voix_off, mixer_audio_sur_video, definir_voix, definir_emotion, generer_dialogue_personnages
from project_manager import get_dossier_actif, get_projet_actif, set_projet_actif, lister_projets, renommer_projet_actif, lister_medias_projet, RACINE_SCENES

CF_DOMAIN = "api.cloudflare." + "com"
CF_BASE = f"https://{CF_DOMAIN}/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run"
MODELE_TEXTE = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
MODELE_IMAGE = "@cf/black-forest-labs/flux-1-schnell"

ctx = ssl.create_default_context(cafile=certifi.where())
HEADERS = {"Authorization": f"Bearer {CF_API_TOKEN}", "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}

def creer_system_prompt():
    projet = get_projet_actif()
    fichiers = [m["nom"] for m in lister_medias_projet()]
    liste_str = ", ".join(fichiers) if fichiers else "aucun fichier"
    return (
        f"Tu es un realisateur et monteur IA. Dossier projet actif : '{projet}'. "
        f"Fichiers presents : {liste_str}. "
        "Outils : rechercher_sur_web, generer_image, creer_clip_video, assembler_film, generer_voix_off, mixer_audio_sur_video. "
        "Reponds toujours en francais."
    )

messages_historique = [{"role": "system", "content": creer_system_prompt()}]
TOUTES_LES_CLES = {}
IMAGE_REF_ACTIVE = ""
FOURNISSEUR_ACTIF = "cloudflare"

ENDPOINTS_OPENAI = {
    "agnes": ("https://apihub.agnes-ai." + "com/v1/chat/completions", "agnes-3.0-flash"),
    "groq": ("https://api.groq." + "com/openai/v1/chat/completions", "llama-3.3-70b-versatile"),
    "openrouter": ("https://openrouter." + "ai/api/v1/chat/completions", "meta-llama/llama-3.3-70b-instruct:free"),
    "deepseek": ("https://api.deepseek." + "com/chat/completions", "deepseek-chat"),
    "google": ("https://generativelanguage.googleapis." + "com/v1beta/openai/chat/completions", "gemini-3.5-flash-lite"),
}

TOOLS = [
    {"type": "function", "function": {"name": "rechercher_sur_web", "description": "Recherche sur Internet.", "parameters": {"type": "object", "properties": {"requete": {"type": "string"}}, "required": ["requete"]}}},
    {"type": "function", "function": {"name": "generer_image", "description": "Genere une image cinema.", "parameters": {"type": "object", "properties": {"prompt_anglais": {"type": "string"}, "nom_fichier": {"type": "string"}, "image_reference": {"type": "string", "description": "Nom du fichier image de reference deja dans le dossier pour garder les memes personnages dans la suite."}}, "required": ["prompt_anglais", "nom_fichier"]}}},
    {"type": "function", "function": {"name": "creer_clip_video", "description": "Anime une image en clip video MP4.", "parameters": {"type": "object", "properties": {"nom_image_source": {"type": "string"}, "duree_secondes": {"type": "integer"}, "mouvement": {"type": "string", "description": "Description en anglais de l action et du mouvement de camera."}}, "required": ["nom_image_source"]}}},
    {"type": "function", "function": {"name": "assembler_film", "description": "Assemble les clips MP4 du projet en un film.", "parameters": {"type": "object", "properties": {"nom_film": {"type": "string"}}, "required": ["nom_film"]}}},
    {"type": "function", "function": {"name": "generer_voix_off", "description": "Genere un fichier audio MP3 de voix off en francais.", "parameters": {"type": "object", "properties": {"texte_francais": {"type": "string"}, "nom_fichier": {"type": "string"}, "emotion": {"type": "string", "enum": ["neutre", "epique", "colere", "joie", "rire", "pleurs", "amour", "chuchotement"]}}, "required": ["texte_francais", "nom_fichier"]}}},
    {"type": "function", "function": {"name": "generer_dialogue_personnages", "description": "Genere une conversation audio MP3 multi-personnages.", "parameters": {"type": "object", "properties": {"nom_fichier": {"type": "string"}, "repliques": {"type": "array", "items": {"type": "object", "properties": {"personnage": {"type": "string"}, "voix": {"type": "string"}, "emotion": {"type": "string"}, "texte": {"type": "string"}}, "required": ["personnage", "voix", "texte"]}}}, "required": ["nom_fichier", "repliques"]}}},
    {"type": "function", "function": {"name": "mixer_audio_sur_video", "description": "Mixe un fichier audio sur une video MP4.", "parameters": {"type": "object", "properties": {"nom_video": {"type": "string"}, "nom_audio": {"type": "string"}}, "required": ["nom_video", "nom_audio"]}}}
]

def _adapter_historique(msgs, google):
    resultat = []
    for m in msgs:
        if m.get("tool_calls"):
            appels = []
            for i, c in enumerate(m["tool_calls"]):
                c = dict(c)
                if not google:
                    c.pop("extra_content", None)
                elif i == 0 and not c.get("extra_content"):
                    c["extra_content"] = {"google": {"thought_signature": "skip_thought_signature_validator"}}
                appels.append(c)
            m = {**m, "tool_calls": appels}
        resultat.append(m)
    return resultat

def _appeler_openai_compat(url, modele, cle, msgs):
    headers = {"Authorization": f"Bearer {cle.strip()}", "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    for avec_outils in (True, False):
        corps = {"model": modele, "messages": _adapter_historique(msgs, "googleapis" in url)}
        if avec_outils:
            corps["tools"] = TOOLS
        req = urllib.request.Request(url, data=json.dumps(corps).encode("utf-8"), headers=headers)
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                msg = data["choices"][0]["message"]
                return {"success": True, "result": {"response": msg.get("content") or "", "tool_calls": msg.get("tool_calls") or []}}
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="ignore")
            print(f"⚠️ Détail HTTP {e.code} sur {url} (tools={avec_outils}) : {detail[:250]}")
            if not avec_outils:
                raise
    raise RuntimeError("Échec appel fournisseur")

def appeler_cf(msgs):
    if FOURNISSEUR_ACTIF in ENDPOINTS_OPENAI and TOUTES_LES_CLES.get(FOURNISSEUR_ACTIF):
        url, mod = ENDPOINTS_OPENAI[FOURNISSEUR_ACTIF]
        try:
            return _appeler_openai_compat(url, mod, TOUTES_LES_CLES[FOURNISSEUR_ACTIF], msgs)
        except Exception as e:
            print(f"⚠️ Relais depuis {FOURNISSEUR_ACTIF} ({e})...")

    try:
        req = urllib.request.Request(f"{CF_BASE}/{MODELE_TEXTE}", data=json.dumps({"messages": _adapter_historique(msgs, False), "tools": TOOLS}).encode(), headers=HEADERS)
        with urllib.request.urlopen(req, context=ctx, timeout=45) as resp:
            return json.loads(resp.read().decode())
    except Exception as e:
        print(f"⚠️ Cloudflare indisponible ({e}), bascule sur vos autres clés...")

    ordre_secours = ["groq", "google", "agnes", "openrouter", "deepseek"]
    for prov in ordre_secours:
        cle = TOUTES_LES_CLES.get(prov) or (AGNES_KEY if prov == "agnes" and "AGNES_KEY" in globals() else "")
        if cle and prov in ENDPOINTS_OPENAI:
            url, mod = ENDPOINTS_OPENAI[prov]
            try:
                print(f"🔄 Utilisation automatique de votre clé : {prov}")
                return _appeler_openai_compat(url, mod, cle, msgs)
            except Exception as err:
                print(f"⚠️ {prov} a échoué ({err})")
    raise RuntimeError("Aucun fournisseur n a pu répondre. Vérifiez vos clés API.")


def rechercher_sur_web(requete):
    try:
        return json.dumps(DDGS().text(requete, max_results=5), ensure_ascii=False)
    except Exception as e:
        return f"Erreur : {e}"

GARDER_PERSOS = True

def generer_image(prompt_anglais, nom_fichier, medias_crees, image_reference=""):
    global IMAGE_REF_ACTIVE
    dossier = get_dossier_actif()
    try:
        nom = re.sub(r"[^a-zA-Z0-9_-]", "_", nom_fichier)
        if not nom.endswith(".jpg"):
            nom += f"_{int(time.time())}.jpg"
        chemin = os.path.join(dossier, nom)
        ref = os.path.join(dossier, os.path.basename(image_reference)) if image_reference else IMAGE_REF_ACTIVE
        if not GARDER_PERSOS:
            ref = ""
        statut = produire_image_intelligente(prompt_anglais, chemin, TOUTES_LES_CLES, ref)
        IMAGE_REF_ACTIVE = chemin
        medias_crees.append({"type": "image", "url": f"/media/{nom}", "nom": nom})
        return f"{statut} : image enregistree sous '{nom}'"
    except Exception as e:
        return f"Erreur image : {e}"

def creer_clip_video(nom_image_source, duree_secondes, mouvement, medias_crees):
    dossier = get_dossier_actif()
    try:
        nom_img = os.path.basename(nom_image_source)
        chemin_img = os.path.join(dossier, nom_img)
        if not os.path.exists(chemin_img):
            return f"Erreur : '{nom_img}' introuvable."
        nom_vid = nom_img.rsplit(".", 1)[0] + ".mp4"
        chemin_vid = os.path.join(dossier, nom_vid)
        statut = produire_video_intelligente(chemin_img, chemin_vid, mouvement)
        medias_crees.append({"type": "video", "url": f"/media/{nom_vid}", "nom": nom_vid})
        return f"{statut} : '{nom_vid}'"
    except Exception as e:
        return f"Erreur video : {e}"

def assembler_film(nom_film, medias_crees):
    dossier = get_dossier_actif()
    try:
        clips = sorted([f for f in os.listdir(dossier) if f.endswith(".mp4") and not f.startswith("film_")], key=lambda x: os.path.getmtime(os.path.join(dossier, x)))
        # si une version sonorisee existe, on ignore le clip muet d origine
        clips = [c for c in clips if c[:-4] + "_sonorise.mp4" not in clips]
        if len(clips) < 2:
            return f"Erreur : il faut au moins 2 clips MP4 (trouve : {len(clips)})."
        nom_propre = "film_" + re.sub(r"[^a-zA-Z0-9_-]", "_", nom_film)
        if not nom_propre.endswith(".mp4"):
            nom_propre += f"_{int(time.time())}.mp4"
        chemin_film = os.path.join(dossier, nom_propre)
        liste_txt = os.path.join(dossier, "liste_montage.txt")
        with open(liste_txt, "w") as lf:
            for c in clips:
                lf.write(f"file '{os.path.join(dossier, c)}'\n")
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", liste_txt, "-c:v", "libx264", "-pix_fmt", "yuv420p", chemin_film], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        medias_crees.append({"type": "video", "url": f"/media/{nom_propre}", "nom": nom_propre})
        return f"Succes : {len(clips)} clips assembles dans '{nom_propre}'"
    except Exception as e:
        return f"Erreur montage : {e}"

class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _repondre_json(self, data):
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def do_GET(self):
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html"), "rb") as f:
                self.wfile.write(f.read())
        elif self.path == "/api/projects":
            self._repondre_json({"actif": get_projet_actif(), "projets": lister_projets(), "medias": lister_medias_projet()})
        elif self.path.startswith("/media/"):
            chemin = os.path.join(get_dossier_actif(), os.path.basename(self.path))
            if not os.path.exists(chemin):
                self.send_error(404)
                return
            ctype = "video/mp4" if chemin.endswith(".mp4") else "audio/mpeg" if chemin.endswith((".mp3", ".wav", ".m4a")) else "image/png" if chemin.endswith(".png") else "image/jpeg"
            taille = os.path.getsize(chemin)
            range_header = self.headers.get("Range")
            try:
                if range_header:
                    m = re.match(r"bytes=(\d+)-(\d*)", range_header)
                    debut, fin = int(m.group(1)), int(m.group(2)) if m.group(2) else taille - 1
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
        global IMAGE_REF_ACTIVE
        origine = self.headers.get("Origin")
        if origine and origine not in (f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"):
            self.send_error(403)
            return
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length).decode()) if length else {}

        if self.path == "/api/delete_media":
            nom = os.path.basename(body.get("nom", ""))
            chemin = os.path.join(get_dossier_actif(), nom)
            if nom and os.path.exists(chemin):
                os.remove(chemin)
            messages_historique[0] = {"role": "system", "content": creer_system_prompt()}
            self._repondre_json({"ok": True, "count": len(lister_medias_projet())})
            return

        if self.path == "/api/delete_text":
            txt = body.get("text", "")
            messages_historique[:] = [
                m for idx, m in enumerate(messages_historique)
                if idx == 0 or m.get("content") != txt
            ]
            self._repondre_json({"ok": True})
            return

        if self.path == "/api/projects/create":
            nom_saisi = body.get("nom", "").strip() or f"Projet_{len(lister_projets()) + 1}_{int(time.time()) % 1000}"
            IMAGE_REF_ACTIVE = ""
            actif = set_projet_actif(nom_saisi)
            messages_historique[:] = [{"role": "system", "content": creer_system_prompt()}]
            self._repondre_json({"actif": actif, "projets": lister_projets(), "medias": lister_medias_projet()})
            return

        if self.path == "/api/projects/select":
            IMAGE_REF_ACTIVE = ""
            actif = set_projet_actif(body.get("nom", ""))
            messages_historique[:] = [{"role": "system", "content": creer_system_prompt()}]
            self._repondre_json({"actif": actif, "projets": lister_projets(), "medias": lister_medias_projet()})
            return

        if self.path == "/api/projects/rename":
            IMAGE_REF_ACTIVE = ""
            actif = renommer_projet_actif(body.get("nouveau_nom", ""))
            messages_historique[:] = [{"role": "system", "content": creer_system_prompt()}]
            self._repondre_json({"actif": actif, "projets": lister_projets(), "medias": lister_medias_projet()})
            return

        if self.path == "/api/projects/delete":
            IMAGE_REF_ACTIVE = ""
            # deplace le projet dans une corbeille cachee (recuperable)
            corbeille = os.path.join(RACINE_SCENES, ".corbeille")
            os.makedirs(corbeille, exist_ok=True)
            os.rename(get_dossier_actif(), os.path.join(corbeille, f"{get_projet_actif()}_{int(time.time())}"))
            actif = get_projet_actif()
            messages_historique[:] = [{"role": "system", "content": creer_system_prompt()}]
            self._repondre_json({"actif": actif, "projets": lister_projets(), "medias": lister_medias_projet()})
            return

        if self.path == "/api/voice":
            self._repondre_json({"voix": definir_voix(body.get("genre", "henri"))})
            return

        if self.path == "/api/emotion":
            self._repondre_json({"emotion": definir_emotion(body.get("emotion", "neutre"))})
            return

        if self.path == "/api/img_engine":
            self._repondre_json({"moteur": definir_moteur_image(body.get("moteur", "auto"))})
            return

        if self.path == "/api/upload":
            dossier = get_dossier_actif()
            nom_orig = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(body["filename"]))
            chemin = os.path.join(dossier, nom_orig)
            contenu_bytes = base64.b64decode(body["data_url"].split(",", 1)[1])
            with open(chemin, "wb") as f:
                f.write(contenu_bytes)
            ext = nom_orig.lower()
            media_obj = None
            if ext.endswith((".jpg", ".jpeg", ".png", ".webp")):
                IMAGE_REF_ACTIVE = chemin
                media_obj = {"type": "image", "url": f"/media/{nom_orig}", "nom": nom_orig}
                note = f"Photo '{nom_orig}' importee."
            elif ext.endswith((".mp4", ".mov", ".webm")):
                media_obj = {"type": "video", "url": f"/media/{nom_orig}", "nom": nom_orig}
                note = f"Video '{nom_orig}' importee."
            elif ext.endswith((".mp3", ".wav", ".m4a", ".ogg")):
                media_obj = {"type": "audio", "url": f"/media/{nom_orig}", "nom": nom_orig}
                note = f"Audio '{nom_orig}' importe."
            else:
                texte_lu = contenu_bytes.decode("utf-8", errors="ignore")[:6000]
                note = f"Document '{nom_orig}' lu ({len(texte_lu)} caracteres)."
                messages_historique.append({"role": "user", "content": f"Contenu du fichier '{nom_orig}' :\n{texte_lu}"})
                messages_historique[0] = {"role": "system", "content": creer_system_prompt()}
            self._repondre_json({"filename": nom_orig, "media": media_obj, "bot_note": note})
            return

        if self.path == "/api/chat":
            global TOUTES_LES_CLES, FOURNISSEUR_ACTIF, GARDER_PERSOS
            GARDER_PERSOS = bool(body.get("garder_persos", True))
            FOURNISSEUR_ACTIF = body.get("fournisseur", "cloudflare").lower()
            TOUTES_LES_CLES = body.get("cles") or {}
            if not TOUTES_LES_CLES.get("agnes") and "AGNES_KEY" in globals() and AGNES_KEY:
                TOUTES_LES_CLES["agnes"] = AGNES_KEY
            global FORCER_AGNES_KEY
            fourn = body.get("fournisseur", "").lower()
            cle_nav = (body.get("cle_api") or "").strip()
            FORCER_AGNES_KEY = cle_nav if fourn == "agnes" and cle_nav else (AGNES_KEY if fourn == "agnes" and "AGNES_KEY" in globals() else "")
            medias, reply = [], ""
            debut_demande = len(messages_historique)
            try:
                messages_historique[0] = {"role": "system", "content": creer_system_prompt()}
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
                            if c.get("extra_content"):
                                fcalls[-1]["extra_content"] = c["extra_content"]
                        messages_historique.append({"role": "assistant", "content": res.get("response") or "", "tool_calls": fcalls})
                        for fc in fcalls:
                            n = fc["function"]["name"]
                            a = json.loads(fc["function"]["arguments"])
                            if n == "rechercher_sur_web":
                                out = rechercher_sur_web(a.get("requete", ""))
                            elif n == "generer_image":
                                out = generer_image(a.get("prompt_anglais", ""), a.get("nom_fichier", "scene"), medias, a.get("image_reference", ""))
                            elif n == "creer_clip_video":
                                out = creer_clip_video(a.get("nom_image_source", ""), a.get("duree_secondes", 4), a.get("mouvement") or "slow cinematic zoom in", medias)
                            elif n == "assembler_film":
                                out = assembler_film(a.get("nom_film", "montage_final"), medias)
                            elif n == "generer_voix_off":
                                out = generer_voix_off(a.get("texte_francais", ""), a.get("nom_fichier", "voix_off"), medias, a.get("emotion"))
                            elif n == "mixer_audio_sur_video":
                                out = mixer_audio_sur_video(a.get("nom_video", ""), a.get("nom_audio", ""), medias)
                            elif n == "generer_dialogue_personnages":
                                out = generer_dialogue_personnages(a.get("repliques", []), a.get("nom_fichier", "scene"), medias)
                            else:
                                out = f"Outil inconnu : {n}"
                            messages_historique.append({"role": "tool", "tool_call_id": fc["id"], "content": out})
                    else:
                        reply = res.get("response", "")
                        # Filet de sécurité : si l utilisateur a demandé une image mais que le LLM a juste répondu en texte
                        msg_low = body["message"].lower()
                        if not medias and any(m in msg_low for m in ["génère une image", "genere une image", "génère un portrait", "genere un portrait", "crée une image", "cree une image"]):
                            out = generer_image(body["message"], "scene_ia", medias)
                            reply = f"{out}\n\n{reply}"
                        messages_historique.append({"role": "assistant", "content": reply})
                        break
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", errors="ignore")
                del messages_historique[debut_demande:]
                reply = f"❌ Erreur API ({e.code}) : {detail}"
            except Exception as e:
                traceback.print_exc()
                del messages_historique[debut_demande:]
                reply = f"❌ Erreur interne : {e}"
            self._repondre_json({"reply": reply, "medias": medias})

PORT = 8080
print(f"🌐 Studio Web avec gestion de projets lance sur : http://localhost:{PORT}")
__import__("threading").Timer(1, webbrowser.open, [f"http://localhost:{PORT}"]).start()
ThreadingHTTPServer(("127.0.0.1", PORT), StudioHandler).serve_forever()
