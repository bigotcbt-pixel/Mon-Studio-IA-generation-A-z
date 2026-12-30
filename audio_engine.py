import os, re, subprocess, time
import imageio_ffmpeg

DOSSIER_MEDIA = os.path.expanduser("~/mes_scenes")

def generer_voix_off(texte_francais: str, nom_fichier: str, medias_crees: list) -> str:
    print(f"🎙️ [Voix Off] Génération audio : '{texte_francais[:50]}...'")
    try:
        nom_propre = re.sub(r"[^a-zA-Z0-9_-]", "_", nom_fichier)
        if not nom_propre.endswith(".mp3"):
            nom_propre += f"_{int(time.time())}.mp3"
        chemin_mp3 = os.path.join(DOSSIER_MEDIA, nom_propre)
        chemin_aiff = chemin_mp3.replace(".mp3", ".aiff")

        # Utilise la voix française par défaut du Mac (sans forcer Thomas s'il n'est pas installé)
        subprocess.run(["say", "-o", chemin_aiff, texte_francais], check=True)
        ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([ffmpeg_bin, "-y", "-i", chemin_aiff, "-codec:a", "libmp3lame", "-b:a", "192k", chemin_mp3], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        if os.path.exists(chemin_aiff):
            os.remove(chemin_aiff)

        medias_crees.append({"type": "audio", "url": f"/media/{nom_propre}"})
        print(f"🔊 Audio enregistré : {nom_propre}")
        return f"Succès : voix off enregistrée sous '{nom_propre}'"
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
        # Mixage propre sans couper la vidéo si l'audio est plus court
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
