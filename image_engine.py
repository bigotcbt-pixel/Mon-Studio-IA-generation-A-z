import base64, json, os, ssl, urllib.parse, urllib.request
from cles_cf import CF_ACCOUNT_ID, CF_API_TOKEN

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

CF_DOMAIN = "api.cloudflare." + "com"
CF_IMG_URL = f"https://{CF_DOMAIN}/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/black-forest-labs/flux-1-schnell"
CF_IMG2IMG_URL = f"https://{CF_DOMAIN}/client/v4/accounts/{CF_ACCOUNT_ID}/ai/run/@cf/runwayml/stable-diffusion-v1-5-img2img"
CF_HEADERS = {"Authorization": f"Bearer {CF_API_TOKEN}", "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}

MODELES_HF = {
    "hf_schnell": ("black-forest-labs/FLUX.1-schnell", "Hugging Face FLUX.1 Schnell"),
    "hf_dev": ("black-forest-labs/FLUX.1-dev", "Hugging Face FLUX.1 Dev (Cinéma)"),
    "hf_sdxl": ("stabilityai/stable-diffusion-xl-base-1.0", "Hugging Face Stable Diffusion XL"),
}

MOTEUR_IMAGE_ACTIF = "auto"

def definir_moteur_image(moteur: str) -> str:
    global MOTEUR_IMAGE_ACTIF
    MOTEUR_IMAGE_ACTIF = moteur if moteur in ["auto", "hf_schnell", "hf_dev", "hf_sdxl"] else "auto"
    return MOTEUR_IMAGE_ACTIF

def _appeler_hf_t2i(repo_id: str, prompt_anglais: str, hf_key: str, chemin_sortie: str):
    hf_domain = "router.huggingface." + "co"
    hf_url = f"https://{hf_domain}/hf-inference/models/{repo_id}"
    params = {"num_inference_steps": 28, "guidance_scale": 3.5} if "dev" in repo_id else {"num_inference_steps": 4}
    req_hf = urllib.request.Request(
        hf_url,
        data=json.dumps({"inputs": prompt_anglais, "parameters": params}).encode("utf-8"),
        headers={"Authorization": f"Bearer {hf_key}", "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(req_hf, context=ctx, timeout=90) as resp_hf:
        with open(chemin_sortie, "wb") as f:
            f.write(resp_hf.read())

def _appeler_hf_i2i(chemin_ref: str, prompt_anglais: str, hf_key: str, chemin_sortie: str):
    hf_domain = "router.huggingface." + "co"
    # Utilise FLUX.1 Kontext Dev (spécialisé pour garder le même personnage dans une nouvelle scène)
    hf_url = f"https://{hf_domain}/hf-inference/models/black-forest-labs/FLUX.1-Kontext-dev"
    with open(chemin_ref, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode("utf-8")
    payload = {
        "inputs": img_b64,
        "parameters": {"prompt": prompt_anglais, "num_inference_steps": 24, "guidance_scale": 2.5}
    }
    req_hf = urllib.request.Request(
        hf_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {hf_key}", "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    )
    with urllib.request.urlopen(req_hf, context=ctx, timeout=90) as resp_hf:
        with open(chemin_sortie, "wb") as f:
            f.write(resp_hf.read())

def produire_image_intelligente(prompt_anglais: str, chemin_sortie: str, cles_navigateur: dict, chemin_image_ref: str = None) -> str:
    hf_key = (cles_navigateur.get("huggingface") or cles_navigateur.get("hf") or "").strip()

    # MODE SUITE LOGIQUE (Image de référence fournie)
    if chemin_image_ref and os.path.exists(chemin_image_ref):
        print(f"🧬 [Image-to-Image] Suite logique basée sur : {os.path.basename(chemin_image_ref)}")
        if hf_key:
            try:
                _appeler_hf_i2i(chemin_image_ref, prompt_anglais, hf_key, chemin_sortie)
                return "Succès (Suite logique FLUX.1 Kontext — Même personnage)"
            except Exception as e:
                print(f"⚠️ Kontext indisponible ({e}), essai secours img2img...")

        try:
            with open(chemin_image_ref, "rb") as f:
                arr_bytes = list(f.read())
            req_cf = urllib.request.Request(
                CF_IMG2IMG_URL,
                data=json.dumps({"prompt": prompt_anglais, "image": arr_bytes, "strength": 0.55}).encode("utf-8"),
                headers=CF_HEADERS
            )
            with urllib.request.urlopen(req_cf, context=ctx, timeout=60) as resp:
                with open(chemin_sortie, "wb") as f:
                    f.write(resp.read())
                return "Succès (Suite logique Cloudflare Img2Img)"
        except Exception as e:
            print(f"⚠️ Cloudflare Img2Img indisponible ({e}), passage en génération guidée...")

    # MODE TEXTE-VERS-IMAGE CLASSIQUE
    if MOTEUR_IMAGE_ACTIF in MODELES_HF and hf_key:
        repo_id, label = MODELES_HF[MOTEUR_IMAGE_ACTIF]
        try:
            print(f"🎨 [Image - Choix direct] Génération via {label}...")
            _appeler_hf_t2i(repo_id, prompt_anglais, hf_key, chemin_sortie)
            return f"Succès ({label})"
        except Exception as e:
            print(f"⚠️ {label} indisponible ({e}), bascule automatique...")

    try:
        print("🎨 [Image - Niveau 1] Tentative Cloudflare FLUX.1...")
        req = urllib.request.Request(CF_IMG_URL, data=json.dumps({"prompt": prompt_anglais, "steps": 4}).encode("utf-8"), headers=CF_HEADERS)
        with urllib.request.urlopen(req, context=ctx, timeout=45) as resp:
            img_b64 = json.loads(resp.read().decode("utf-8"))["result"]["image"]
            with open(chemin_sortie, "wb") as f:
                f.write(base64.b64decode(img_b64))
            return "Succès (Cloudflare FLUX.1)"
    except Exception as e:
        print(f"⚠️ Cloudflare Image indisponible ({e}), passage au niveau suivant...")

    if hf_key:
        try:
            print("🎨 [Image - Niveau 2] Relais Hugging Face FLUX.1...")
            _appeler_hf_t2i("black-forest-labs/FLUX.1-schnell", prompt_anglais, hf_key, chemin_sortie)
            return "Succès (Hugging Face FLUX.1)"
        except Exception as e:
            print(f"⚠️ Hugging Face indisponible ({e}), passage au secours illimité...")

    print("🎨 [Image - Niveau 3 Secours] Génération via Pollinations FLUX...")
    poll_domain = "image.pollinations." + "ai"
    prompt_enc = urllib.parse.quote(prompt_anglais)
    url_poll = f"https://{poll_domain}/prompt/{prompt_enc}?width=1280&height=720&nologo=true&model=flux"
    req_poll = urllib.request.Request(url_poll, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req_poll, context=ctx, timeout=60) as resp_poll:
        with open(chemin_sortie, "wb") as f:
            f.write(resp_poll.read())
    return "Succès (Secours Pollinations FLUX)"
