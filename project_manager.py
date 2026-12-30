import os, re

RACINE_SCENES = os.path.expanduser("~/mes_scenes")
os.makedirs(RACINE_SCENES, exist_ok=True)
FICHIER_ETAT = os.path.expanduser("~/.studio_projet_actif.txt")

def nettoyer_nom(nom: str) -> str:
    propre = re.sub(r"[^a-zA-Z0-9_-]", "_", nom.strip())
    return propre if propre else "Projet_Sans_Nom"

def lister_projets() -> list:
    dossiers = [
        d for d in os.listdir(RACINE_SCENES)
        if os.path.isdir(os.path.join(RACINE_SCENES, d)) and not d.startswith(".")
    ]
    if not dossiers:
        os.makedirs(os.path.join(RACINE_SCENES, "Projet_Principal"), exist_ok=True)
        dossiers = ["Projet_Principal"]
    return sorted(dossiers)

def get_projet_actif() -> str:
    projets = lister_projets()
    if os.path.exists(FICHIER_ETAT):
        with open(FICHIER_ETAT, "r") as f:
            nom = f.read().strip()
        if nom in projets:
            return nom
    set_projet_actif(projets[0])
    return projets[0]

def set_projet_actif(nom: str) -> str:
    propre = nettoyer_nom(nom)
    chemin = os.path.join(RACINE_SCENES, propre)
    os.makedirs(chemin, exist_ok=True)
    with open(FICHIER_ETAT, "w") as f:
        f.write(propre)
    return propre

def get_dossier_actif() -> str:
    return os.path.join(RACINE_SCENES, get_projet_actif())

def renommer_projet_actif(nouveau_nom: str) -> str:
    ancien = get_projet_actif()
    nouveau = nettoyer_nom(nouveau_nom)
    if ancien == nouveau:
        return ancien
    chemin_ancien = os.path.join(RACINE_SCENES, ancien)
    chemin_nouveau = os.path.join(RACINE_SCENES, nouveau)
    if os.path.exists(chemin_nouveau):
        nouveau = f"{nouveau}_{len(lister_projets()) + 1}"
        chemin_nouveau = os.path.join(RACINE_SCENES, nouveau)
    os.rename(chemin_ancien, chemin_nouveau)
    return set_projet_actif(nouveau)

def lister_medias_projet() -> list:
    dossier = get_dossier_actif()
    medias = []
    for f in sorted(os.listdir(dossier), key=lambda x: os.path.getmtime(os.path.join(dossier, x))):
        ext = f.lower()
        if ext.endswith((".jpg", ".jpeg", ".png", ".webp")):
            medias.append({"type": "image", "url": f"/media/{f}", "nom": f})
        elif ext.endswith((".mp4", ".mov", ".webm")):
            medias.append({"type": "video", "url": f"/media/{f}", "nom": f})
        elif ext.endswith((".mp3", ".wav", ".m4a", ".ogg")):
            medias.append({"type": "audio", "url": f"/media/{f}", "nom": f})
    return medias
