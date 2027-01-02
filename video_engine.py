import certifi
import base64, json, os, re, ssl, subprocess, time, urllib.error, urllib.request
import imageio_ffmpeg
from cles_cf import AGNES_KEY

ctx = ssl.create_default_context(cafile=certifi.where())

def _extraire_url_video(data):
    texte = json.dumps(data)
    m = re.search(r"https?://[^\s\"'\\]+\.mp4[^\s\"'\\]*", texte)
    if m:
        return m.group(0)
    if isinstance(data, dict):
        for cle in ["url", "video_url", "output"]:
            if isinstance(data.get(cle), str) and data[cle].startswith("http"):
                return data[cle]
    return None

def _animer_agnes(data_uri, prompt):
    if not AGNES_KEY or "VOTRE_CLE" in AGNES_KEY or len(AGNES_KEY.strip()) < 10:
        return None
    agnes_domain = "apihub.agnes-ai." + "com"
    base_url = f"https://{agnes_domain}/v1/videos"
    headers = {
        "Authorization": f"Bearer {AGNES_KEY.strip()}",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0"
    }

    variantes = [
        {"model": "agnes-video-2.5-flash", "mode": "image_to_video", "prompt": prompt, "image": data_uri},
        {"model": "agnes-video-2.5-flash", "mode": "i2v", "prompt": prompt, "image": data_uri},
        {"model": "agnes-video-2.5-flash", "mode": "text_to_video", "prompt": prompt}
    ]

    for payload in variantes:
        mode_teste = payload["mode"]
        print(f"🎬 [Vidéo IA Agnes] Lancement en mode '{mode_teste}'...")
        try:
            req = urllib.request.Request(base_url, data=json.dumps(payload).encode("utf-8"), headers=headers)
            with urllib.request.urlopen(req, context=ctx, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                print(f"ℹ️ Réponse Agnes : {str(data)[:300]}")

                url_directe = _extraire_url_video(data)
                if url_directe:
                    return url_directe

                task_id = data.get("id") or data.get("task_id") or (data.get("data") or {}).get("id")
                if task_id:
                    for _ in range(45):
                        time.sleep(5)
                        req_st = urllib.request.Request(f"{base_url}/{task_id}", headers=headers)
                        with urllib.request.urlopen(req_st, context=ctx, timeout=30) as r:
                            st = json.loads(r.read().decode("utf-8"))
                            statut = str(st.get("status", "")).lower()
                            print(f"⏳ Statut vidéo Agnes ({task_id}) : {statut}...")
                            url_prete = _extraire_url_video(st)
                            if url_prete:
                                return url_prete
                            if statut in ["failed", "error", "canceled"]:
                                print(f"❌ Échec tâche Agnes : {st}")
                                return None
                break
        except urllib.error.HTTPError as e:
            err_txt = e.read().decode()
            print(f"⚠️ Refus mode '{mode_teste}' ({e.code}) : {err_txt[:220]}")
        except Exception as e:
            print(f"⚠️ Erreur Agnes : {e}")
    return None

def produire_video_intelligente(chemin_img, chemin_vid, prompt):
    with open(chemin_img, "rb") as f:
        data_uri = "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()

    url_vid = _animer_agnes(data_uri, prompt)
    if url_vid:
        req_dl = urllib.request.Request(url_vid, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req_dl, context=ctx, timeout=60) as resp, open(chemin_vid, "wb") as out:
            out.write(resp.read())
        return "Succès (Vraie vidéo IA générée via Agnes AI 2.5 Flash)"

    print("🎥 [Vidéo - Secours] Animation caméra FFmpeg local...")
    ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
    filtre = "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,zoompan=z='min(zoom+0.0015,1.25)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=100:s=1280x720:fps=25"
    subprocess.run([ffmpeg_bin, "-y", "-loop", "1", "-i", chemin_img, "-vf", filtre, "-c:v", "libx264", "-t", "4", "-pix_fmt", "yuv420p", chemin_vid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return "Succès (Secours FFmpeg caméra fluide)"
