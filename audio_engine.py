import asyncio, os, re, subprocess, time
import edge_tts
import imageio_ffmpeg
from project_manager import get_dossier_actif

# Catalogue de 14 voix francophones (France, Canada, Suisse, Belgique)
VOIX_DISPONIBLES = {
    "henri": ("fr-FR-HenriNeural", "Henri (FR - Homme Grave)"),
    "denise": ("fr-FR-DeniseNeural", "Denise (FR - Femme Claire)"),
    "remy": ("fr-FR-RemyMultilingualNeural", "Rémy (FR - Homme Moderne)"),
    "vivienne": ("fr-FR-VivienneMultilingualNeural", "Vivienne (FR - Femme Douce)"),
    "alain": ("fr-FR-AlainNeural", "Alain (FR - Homme Posé)"),
    "celeste": ("fr-FR-CelesteNeural", "Céleste (FR - Femme Jeune)"),
    "claude": ("fr-FR-ClaudeNeural", "Claude (FR - Homme Narrateur)"),
    "coralie": ("fr-FR-CoralieNeural", "Coralie (FR - Femme Expressive)"),
    "eloise": ("fr-FR-EloiseNeural", "Éloïse (FR - Voix Enfant/Jeune)"),
    "jerome": ("fr-FR-JeromeNeural", "Jérôme (FR - Homme Énergique)"),
    "josephine": ("fr-FR-JosephineNeural", "Joséphine (FR - Femme Chaleureuse)"),
    "maurice": ("fr-FR-MauriceNeural", "Maurice (FR - Homme Mature)"),
    "yves": ("fr-FR-YvesNeural", "Yves (FR - Homme Dramatique)"),
    "yvette": ("fr-FR-YvetteNeural", "Yvette (FR - Femme Mature)"),
    "antoine": ("fr-CA-AntoineNeural", "Antoine (CA - Homme Posé)"),
    "sylvie": ("fr-CA-SylvieNeural", "Sylvie (CA - Femme Naturelle)"),
    "charline": ("fr-BE-CharlineNeural", "Charline (BE - Femme Douce)"),
    "ariane": ("fr-CH-ArianeNeural", "Ariane (CH - Femme Claire)"),
}

# Réglages prosodiques (débit, hauteur de voix, volume) pour simuler chaque émotion
EMOTIONS = {
    "neutre": ("+0%", "+0Hz", "+0%"),
    "epique": ("-8%", "-4Hz", "+5%"),
    "colere": ("+14%", "+6Hz", "+18%"),
    "joie": ("+10%", "+5Hz", "+8%"),
    "rire": ("+12%", "+7Hz", "+5%"),
    "pleurs": ("-16%", "-5Hz", "-12%"),
    "amour": ("-10%", "-3Hz", "-10%"),
    "chuchotement": ("-12%", "-4Hz", "-25%"),
}

VOIX_ACTUELLE = "henri"
EMOTION_ACTUELLE = "neutre"

def definir_voix(cle: str) -> str:
    global VOIX_ACTUELLE
    if cle in VOIX_DISPONIBLES:
        VOIX_ACTUELLE = cle
    return VOIX_ACTUELLE

def definir_emotion(emo: str) -> str:
    global EMOTION_ACTUELLE
    if emo in EMOTIONS:
        EMOTION_ACTUELLE = emo
    return EMOTION_ACTUELLE

def _preparer_texte_emotion(texte: str, emotion: str) -> str:
    t = texte.strip()
    if emotion == "rire":
        t = f"Haha ! {t} Hahaha !"
    elif emotion == "pleurs":
        t = t.replace(",", "... ").replace(".", "... ")
    elif emotion == "colere":
        if not t.endswith("!"):
            t = t.rstrip(".") + " !"
    return t

async def _generer_segment(texte: str, chemin_mp3: str, cle_voix: str, emotion: str):
    voix_id = VOIX_DISPONIBLES.get(cle_voix, VOIX_DISPONIBLES["henri"])[0]
    rate, pitch, volume = EMOTIONS.get(emotion, EMOTIONS["neutre"])
    texte_modifie = _preparer_texte_emotion(texte, emotion)
    communicate = edge_tts.Communicate(texte_modifie, voix_id, rate=rate, pitch=pitch, volume=volume)
    await communicate.save(chemin_mp3)

def generer_voix_off(texte_francais: str, nom_fichier: str, medias_crees: list, emotion: str = None) -> str:
    dossier = get_dossier_actif()
    emo = emotion if (emotion and emotion in EMOTIONS) else EMOTION_ACTUELLE
    print(f"🎙️ [Voix Off | {VOIX_ACTUELLE} | {emo}] : '{texte_francais[:45]}...'")
    try:
        nom_propre = re.sub(r"[^a-zA-Z0-9_-]", "_", nom_fichier)
        if not nom_propre.endswith(".mp3"):
            nom_propre += f"_{int(time.time())}.mp3"
        chemin_mp3 = os.path.join(dossier, nom_propre)
        asyncio.run(_generer_segment(texte_francais, chemin_mp3, VOIX_ACTUELLE, emo))
        medias_crees.append({"type": "audio", "url": f"/media/{nom_propre}", "nom": nom_propre})
        return f"Succès : voix off ({VOIX_ACTUELLE}, émotion {emo}) enregistrée sous '{nom_propre}'"
    except Exception as e:
        return f"Erreur voix off : {e}"

def generer_dialogue_personnages(repliques: list, nom_fichier: str, medias_crees: list) -> str:
    dossier = get_dossier_actif()
    print(f"🎭 [Dialogue Expressif] Génération de {len(repliques)} répliques...")
    try:
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        fichiers_temp = []

        for idx, rep in enumerate(repliques):
            texte = str(rep.get("texte", "")).strip()
            voix = str(rep.get("voix", "henri")).lower().strip()
            emo = str(rep.get("emotion", "neutre")).lower().strip()
            if voix not in VOIX_DISPONIBLES:
                voix = "denise" if idx % 2 == 1 else "henri"
            if emo not in EMOTIONS:
                emo = "neutre"
            if not texte:
                continue

            seg_mp3 = os.path.join(dossier, f"_temp_rep_{idx}.mp3")
            seg_wav = os.path.join(dossier, f"_temp_rep_{idx}.wav")
            asyncio.run(_generer_segment(texte, seg_mp3, voix, emo))
            subprocess.run([ffmpeg_bin, "-y", "-i", seg_mp3, "-ar", "44100", "-ac", "2", seg_wav], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            fichiers_temp.append((seg_mp3, seg_wav))

        if not fichiers_temp:
            return "Erreur : aucune réplique valide."

        nom_propre = "dialogue_" + re.sub(r"[^a-zA-Z0-9_-]", "_", nom_fichier)
        if not nom_propre.endswith(".mp4") and not nom_propre.endswith(".mp3"):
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
        return f"Succès : dialogue expressif enregistré sous '{nom_propre}'"
    except Exception as e:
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
