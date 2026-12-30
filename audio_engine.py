import asyncio, os, re, subprocess, time
import edge_tts
import imageio_ffmpeg

DOSSIER_MEDIA = os.path.expanduser("~/mes_scenes")

VOIX_DISPONIBLES = {
    "henri": ("fr-FR-HenriNeural", "-5%", "-2Hz"),
    "denise": ("fr-FR-DeniseNeural", "-5%", "+0Hz"),
    "remy": ("fr-FR-RemyMultilingualNeural", "-3%", "-1Hz"),
    "vivienne": ("fr-FR-VivienneMultilingualNeural", "-4%", "+0Hz"),
    "antoine": ("fr-CA-AntoineNeural", "-5%", "-2Hz"),
    "sylvie": ("fr-CA-SylvieNeural", "-4%", "+0Hz"),
}

VOIX_ACTUELLE = "henri"

def definir_voix(cle: str) -> str:
    global VOIX_ACTUELLE
    if cle in VOIX_DISPONIBLES:
        VOIX_ACTUELLE = cle
    return VOIX_ACTUELLE

async def _generer_mp3_neural(texte, chemin_mp3):
    voix_id, rate, pitch = VOIX_DISPONIBLES.get(VOIX_ACTUELLE, VOIX_DISPONIBLES["henri"])
    communicate = edge_tts.Communicate(texte, voix_id, rate=rate, pitch=pitch)
    await communicate.save(chemin_mp3)

def generer_voix_off(texte_francais: str, nom_fichier: str, medias_crees: list) -> str:
    voix_id = VOIX_DISPONIBLES.get(VOIX_ACTUELLE, VOIX_DISPONIBLES["henri"])[0]
    print(f"🎙️ [Voix Off - {voix_id}] Génération : '{texte_francais[:50]}...'")
    try:
        nom_propre = re.sub(r"[^a-zA-Z0-9_-]", "_", nom_fichier)
        if not nom_propre.endswith(".mp3"):
            nom_propre += f"_{int(time.time())}.mp3"
        chemin_mp3 = os.path.join(DOSSIER_MEDIA, nom_propre)

        asyncio.run(_generer_mp3_neural(texte_francais, chemin_mp3))

        medias_crees.append({"type": "audio", "url": f"/media/{nom_propre}"})
        print(f"🔊 Voix off HD enregistrée : {nom_propre}")
        return f"Succès : voix off enregistrée sous '{nom_propre}' avec {voix_id}"
    except Exception as e:
        print(f"❌ Erreur voix off : {e}")
        return f"Erreur voix off : {e}"

def mixer_audio_sur_video(nom_video: str, nom_audio: str, medias_crees: list) -> str:
    print(f"🎬🔊 [Mixage] Fusion de '{nom_audio}' sur '{nom_video}'...")
    try:
        chemin_vid = os.path.join(DOSSIER_MEDIA, os.path.basename(nom_video))
        chemin_aud = os.path.join(DOSSIER_MEDIA, os.path.basename(nom_audio))
        if not os.path.exists(chemin_vid):
            return f"Erreur : vidéo '{nom_video}' introuvable."
        if not os.path.exists(chemin_aud):
            return f"Erreur : audio '{nom_audio}' introuvable."

        nom_final = os.path.basename(nom_video).rsplit(".", 1)[0] + "_sonorise.mp4"
        chemin_final = os.path.join(DOSSIER_MEDIA, nom_final)

        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([
            ffmpeg_bin, "-y", "-i", chemin_vid, "-i", chemin_aud,
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-map", "0:v:0", "-map", "1:a:0", chemin_final
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        medias_crees.append({"type": "video", "url": f"/media/{nom_final}"})
        print(f"🏆 Film sonorisé prêt : {nom_final}")
        return f"Succès : film sonorisé généré sous '{nom_final}'"
    except Exception as e:
        print(f"❌ Erreur mixage : {e}")
        return f"Erreur mixage : {e}"
