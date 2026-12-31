import asyncio, os, re, subprocess, time
import edge_tts
import imageio_ffmpeg
from project_manager import get_dossier_actif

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

async def _generer_segment(texte, chemin_mp3, cle_voix):
    voix_id, rate, pitch = VOIX_DISPONIBLES.get(cle_voix, VOIX_DISPONIBLES["henri"])
    communicate = edge_tts.Communicate(texte, voix_id, rate=rate, pitch=pitch)
    await communicate.save(chemin_mp3)

def generer_voix_off(texte_francais: str, nom_fichier: str, medias_crees: list) -> str:
    dossier = get_dossier_actif()
    print(f"🎙️ [Voix Off] Génération : '{texte_francais[:45]}...'")
    try:
        nom_propre = re.sub(r"[^a-zA-Z0-9_-]", "_", nom_fichier)
        if not nom_propre.endswith(".mp3"):
            nom_propre += f"_{int(time.time())}.mp3"
        chemin_mp3 = os.path.join(dossier, nom_propre)
        asyncio.run(_generer_segment(texte_francais, chemin_mp3, VOIX_ACTUELLE))
        medias_crees.append({"type": "audio", "url": f"/media/{nom_propre}", "nom": nom_propre})
        return f"Succès : voix off enregistrée sous '{nom_propre}'"
    except Exception as e:
        return f"Erreur voix off : {e}"

def generer_dialogue_personnages(repliques: list, nom_fichier: str, medias_crees: list) -> str:
    """repliques: liste de dicts [{'personnage': 'Drake', 'voix': 'henri', 'texte': '...'}, ...]"""
    dossier = get_dossier_actif()
    print(f"🎭 [Dialogue Autonome] Génération de {len(repliques)} répliques...")
    try:
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        fichiers_temp = []

        for idx, rep in enumerate(repliques):
            texte = str(rep.get("texte", "")).strip()
            voix = str(rep.get("voix", "henri")).lower().strip()
            if voix not in VOIX_DISPONIBLES:
                voix = "denise" if idx % 2 == 1 else "henri"
            if not texte:
                continue

            seg_mp3 = os.path.join(dossier, f"_temp_rep_{idx}.mp3")
            seg_wav = os.path.join(dossier, f"_temp_rep_{idx}.wav")
            asyncio.run(_generer_segment(texte, seg_mp3, voix))
            # Normalisation audio uniforme (44100Hz stereo) pour un assemblage sans coupure
            subprocess.run([ffmpeg_bin, "-y", "-i", seg_mp3, "-ar", "44100", "-ac", "2", seg_wav], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            fichiers_temp.append((seg_mp3, seg_wav))

        if not fichiers_temp:
            return "Erreur : aucune réplique valide fournie."

        nom_propre = "dialogue_" + re.sub(r"[^a-zA-Z0-9_-]", "_", nom_fichier)
        if not nom_propre.endswith(".mp3"):
            nom_propre += f"_{int(time.time())}.mp3"
        chemin_final = os.path.join(dossier, nom_propre)

        liste_concat = os.path.join(dossier, "_liste_dialogue.txt")
        with open(liste_concat, "w") as lf:
            for _, wav in fichiers_temp:
                lf.write(f"file '{wav}'\n")

        subprocess.run([
            ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", liste_concat,
            "-codec:a", "libmp3lame", "-b:a", "192k", chemin_final
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        for mp3, wav in fichiers_temp:
            for p in (mp3, wav):
                if os.path.exists(p): os.remove(p)
        if os.path.exists(liste_concat): os.remove(liste_concat)

        medias_crees.append({"type": "audio", "url": f"/media/{nom_propre}", "nom": nom_propre})
        print(f"🏆 Dialogue multi-voix prêt : {nom_propre}")
        return f"Succès : dialogue multi-personnages enregistré sous '{nom_propre}'"
    except Exception as e:
        print(f"❌ Erreur dialogue : {e}")
        return f"Erreur dialogue : {e}"

def mixer_audio_sur_video(nom_video: str, nom_audio: str, medias_crees: list) -> str:
    dossier = get_dossier_actif()
    try:
        chemin_vid = os.path.join(dossier, os.path.basename(nom_video))
        chemin_aud = os.path.join(dossier, os.path.basename(nom_audio))
        if not os.path.exists(chemin_vid) or not os.path.exists(chemin_aud):
            return "Erreur : vidéo ou audio introuvable dans le projet actif."
        nom_final = os.path.basename(nom_video).rsplit(".", 1)[0] + "_sonorise.mp4"
        chemin_final = os.path.join(dossier, nom_final)
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([
            ffmpeg_bin, "-y", "-i", chemin_vid, "-i", chemin_aud,
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-map", "0:v:0", "-map", "1:a:0", chemin_final
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        medias_crees.append({"type": "video", "url": f"/media/{nom_final}", "nom": nom_final})
        return f"Succès : film sonorisé généré sous '{nom_final}'"
    except Exception as e:
        return f"Erreur mixage : {e}"
