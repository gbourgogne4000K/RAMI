# -*- coding: utf-8 -*-
"""Bibliothèque : un dossier par livre, des fichiers lisibles, rien d'effacé.

    Livres/
      <identifiant>/
        livre.json       la fiche (titre, format, options, couverture…)
        texte.md         le texte, seule source du livre
        historique/      copies datées du texte, une toutes les 10 minutes de travail
        images/          illustrations intérieures, telles que fournies
        couverture/      images de couverture, telles que fournies
        sorties/<date>/  un dossier par génération : jamais rien d'écrasé
        .cache/          fichiers de travail (aperçu, images en gris), recréés à volonté

Un livre « archivé » est déplacé dans Livres/_archives/, jamais supprimé.
"""
import json
import os
import re
import shutil
import sys
import time
import unicodedata
from datetime import datetime

from . import gabarits as G
from . import kdp as K
from .texte import images_utilisees, plan

RACINE_APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RACINE = os.path.dirname(RACINE_APP)  # dossier RAMI (à côté de app/)
DONNEES = os.environ.get("RAMI_LIVRES") or os.path.join(RACINE, "Livres")
REGLAGES = os.environ.get("RAMI_REGLAGES") or os.path.join(RACINE, "reglages.json")

CHAMPS_FICHE = ("titre", "sous_titre", "auteur", "langue", "format", "papier", "isbn", "annee",
                "dedicace", "mentions", "bio", "autres_titres", "options", "couverture", "etat", "notes",
                "description", "mots_cles", "kdp")
ETATS = ("brouillon", "relecture", "maquette", "couverture", "pret", "publie")
EXT_IMAGES = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp")
INTERVALLE_HISTORIQUE = 600  # secondes entre deux copies du texte


class ErreurLivre(Exception):
    pass


def lire_json(chemin, defaut=None):
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defaut


def ecrire_json(chemin, donnees):
    """Écriture atomique : un fichier à moitié écrit ne remplace jamais le bon."""
    tmp = chemin + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=2)
    os.replace(tmp, chemin)


def nom_sur(texte, defaut="livre"):
    """Nom de fichier ou de dossier valable sous Windows : sans accents ni caractères interdits."""
    t = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode("ascii")
    t = re.sub(r"[^A-Za-z0-9._-]+", "-", t).strip("-._").lower()
    t = re.sub(r"-{2,}", "-", t)
    reserves = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
    if not t or t in reserves:
        t = defaut
    return t[:60]


def nom_fichier_libre(dossier, nom):
    """`carte.jpg` -> `carte-2.jpg` si `carte.jpg` existe déjà : on n'écrase rien."""
    base, ext = os.path.splitext(nom)
    candidat = nom
    k = 2
    while os.path.exists(os.path.join(dossier, candidat)):
        candidat = f"{base}-{k}{ext}"
        k += 1
    return candidat


def horodatage():
    return datetime.now().strftime("%Y-%m-%d_%Hh%M")


def dossier(id_livre):
    if not id_livre or "/" in id_livre or "\\" in id_livre or id_livre.startswith((".", "_")):
        raise ErreurLivre("Identifiant de livre invalide.")
    d = os.path.join(DONNEES, id_livre)
    if not os.path.isfile(os.path.join(d, "livre.json")):
        raise ErreurLivre("Ce livre n'existe pas (ou plus).")
    return d


def fiche_par_defaut(titre, auteur="", langue="fr", format_=G.FORMAT_DEFAUT, papier=G.PAPIER_DEFAUT):
    maintenant = datetime.now().isoformat(timespec="seconds")
    return {
        "titre": titre,
        "sous_titre": "",
        "auteur": auteur,
        "langue": langue if langue in ("fr", "en") else "fr",
        "format": format_ if format_ in G.FORMATS else G.FORMAT_DEFAUT,
        "papier": papier if papier in G.PAPIERS else G.PAPIER_DEFAUT,
        "isbn": "",
        "annee": datetime.now().year,
        "dedicace": "",
        "mentions": "",
        "bio": "",
        "autres_titres": "",
        "notes": "",
        "description": "",
        "mots_cles": "",
        "etat": "brouillon",
        "options": {"sommaire": "debut", "chapitre_recto": True, "titres_courants": True, "cesure": True,
                    "taille_corps": None, "bio_source": "commune"},
        "couverture": {"mode": "images", "premiere": "", "titre_sur_premiere": False, "fond_4e": "couleur",
                       "couleur_4e": "", "image_4e": "", "couleur_texte": "", "couleur_tranche": "",
                       "accroche": "", "texte_4e": "", "planche": ""},
        "cree": maintenant,
        "modifie": maintenant,
        "pages": None,
        "derniere_sortie": None,
    }


def creer(titre, auteur="", langue="fr", format_=G.FORMAT_DEFAUT, papier=G.PAPIER_DEFAUT, texte=""):
    titre = (titre or "").strip() or "Nouveau livre"
    os.makedirs(DONNEES, exist_ok=True)
    base = nom_sur(titre)
    ident = base
    k = 2
    while os.path.exists(os.path.join(DONNEES, ident)):
        ident = f"{base}-{k}"
        k += 1
    d = os.path.join(DONNEES, ident)
    for sous in ("images", "couverture", "sorties", "historique"):
        os.makedirs(os.path.join(d, sous), exist_ok=True)
    ecrire_json(os.path.join(d, "livre.json"), fiche_par_defaut(titre, auteur, langue, format_, papier))
    with open(os.path.join(d, "texte.md"), "w", encoding="utf-8") as f:
        f.write(texte or "")
    return ident


def lire(id_livre):
    d = dossier(id_livre)
    fiche = lire_json(os.path.join(d, "livre.json"), {})
    defaut = fiche_par_defaut(fiche.get("titre", ""))
    for cle, valeur in defaut.items():
        fiche.setdefault(cle, valeur)
    for cle in ("options", "couverture"):
        for k, v in defaut[cle].items():
            fiche[cle].setdefault(k, v)
    fiche.setdefault("kdp", {})
    for k, v in K.fiche_par_defaut(fiche).items():
        fiche["kdp"].setdefault(k, v)
    fiche["id"] = id_livre
    return fiche


def enregistrer_fiche(id_livre, donnees):
    d = dossier(id_livre)
    fiche = lire(id_livre)
    for cle in CHAMPS_FICHE:
        if cle in donnees:
            valeur = donnees[cle]
            if cle in ("options", "couverture", "kdp") and isinstance(valeur, dict):
                fiche[cle].update(valeur)
            else:
                fiche[cle] = valeur
    if fiche["format"] not in G.FORMATS:
        fiche["format"] = G.FORMAT_DEFAUT
    if fiche["papier"] not in G.PAPIERS:
        fiche["papier"] = G.PAPIER_DEFAUT
    if fiche["langue"] not in ("fr", "en"):
        fiche["langue"] = "fr"
    fiche["modifie"] = datetime.now().isoformat(timespec="seconds")
    fiche.pop("id", None)
    ecrire_json(os.path.join(d, "livre.json"), fiche)
    return lire(id_livre)


def maj_interne(id_livre, **champs):
    """Champs tenus par l'outil lui-même (pages, dernière sortie)."""
    d = dossier(id_livre)
    fiche = lire_json(os.path.join(d, "livre.json"), {})
    fiche.update(champs)
    ecrire_json(os.path.join(d, "livre.json"), fiche)


def lire_texte(id_livre):
    p = os.path.join(dossier(id_livre), "texte.md")
    try:
        with open(p, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def enregistrer_texte(id_livre, texte, forcer_copie=False):
    """Enregistre le texte ; garde une copie datée de l'ancien toutes les 10 minutes.

    `forcer_copie` : copie immédiate, quel que soit le délai (avant de restaurer une
    version ou de remplacer tout le texte par un texte collé).
    """
    d = dossier(id_livre)
    p = os.path.join(d, "texte.md")
    ancien = lire_texte(id_livre)
    if ancien == texte and not forcer_copie:
        return {"inchange": True}
    hist = os.path.join(d, "historique")
    os.makedirs(hist, exist_ok=True)
    copies = sorted(f for f in os.listdir(hist) if f.endswith(".md"))
    derniere = os.path.getmtime(os.path.join(hist, copies[-1])) if copies else 0
    if ancien.strip() and (forcer_copie or time.time() - derniere > INTERVALLE_HISTORIQUE):
        nom = datetime.now().strftime("texte_%Y-%m-%d_%Hh%M%S.md")
        with open(os.path.join(hist, nom), "w", encoding="utf-8") as f:
            f.write(ancien)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(texte)
    os.replace(tmp, p)
    maj_interne(id_livre, modifie=datetime.now().isoformat(timespec="seconds"))
    return {"inchange": False}


def historique(id_livre):
    hist = os.path.join(dossier(id_livre), "historique")
    if not os.path.isdir(hist):
        return []
    sortie = []
    for f in sorted(os.listdir(hist), reverse=True):
        if f.endswith(".md"):
            p = os.path.join(hist, f)
            sortie.append({"nom": f, "taille": os.path.getsize(p),
                           "date": datetime.fromtimestamp(os.path.getmtime(p)).strftime("%d/%m/%Y %H:%M")})
    return sortie


def lire_historique(id_livre, nom):
    if "/" in nom or "\\" in nom or not nom.endswith(".md"):
        raise ErreurLivre("Nom de version invalide.")
    with open(os.path.join(dossier(id_livre), "historique", nom), encoding="utf-8") as f:
        return f.read()


def resume(id_livre):
    fiche = lire(id_livre)
    texte = lire_texte(id_livre)
    p = plan(texte)
    d = dossier(id_livre)
    sorties = lister_sorties(id_livre)
    premiere = fiche["couverture"].get("premiere") or fiche["couverture"].get("planche")
    return {
        "id": id_livre,
        "titre": fiche.get("titre"),
        "sous_titre": fiche.get("sous_titre"),
        "auteur": fiche.get("auteur"),
        "format": fiche.get("format"),
        "papier": fiche.get("papier"),
        "langue": fiche.get("langue"),
        "etat": fiche.get("etat"),
        "mots": p["mots"],
        "chapitres": sum(1 for e in p["entrees"] if e["type"] == "chapitre"),
        "pages": fiche.get("pages"),
        "modifie": fiche.get("modifie"),
        "miniature": f"/fichiers/{id_livre}/couverture/{premiere}" if premiere and os.path.isfile(
            os.path.join(d, "couverture", premiere)) else None,
        "sorties": len(sorties),
    }


def lister():
    if not os.path.isdir(DONNEES):
        return []
    livres = []
    for nom in os.listdir(DONNEES):
        if nom.startswith((".", "_")):
            continue
        if os.path.isfile(os.path.join(DONNEES, nom, "livre.json")):
            try:
                livres.append(resume(nom))
            except Exception:
                continue
    livres.sort(key=lambda l: l.get("modifie") or "", reverse=True)
    return livres


def dupliquer(id_livre):
    d = dossier(id_livre)
    fiche = lire(id_livre)
    nouveau = creer(f"{fiche['titre']} (copie)")
    d2 = os.path.join(DONNEES, nouveau)
    for sous in ("images", "couverture"):
        src = os.path.join(d, sous)
        if os.path.isdir(src):
            for f in os.listdir(src):
                shutil.copy2(os.path.join(src, f), os.path.join(d2, sous, f))
    shutil.copy2(os.path.join(d, "texte.md"), os.path.join(d2, "texte.md"))
    fiche["titre"] = f"{fiche['titre']} (copie)"
    fiche["pages"] = None
    fiche["derniere_sortie"] = None
    fiche["etat"] = "brouillon"
    fiche.pop("id", None)
    fiche["cree"] = fiche["modifie"] = datetime.now().isoformat(timespec="seconds")
    ecrire_json(os.path.join(d2, "livre.json"), fiche)
    return nouveau


def archiver(id_livre):
    d = dossier(id_livre)
    arch = os.path.join(DONNEES, "_archives")
    os.makedirs(arch, exist_ok=True)
    cible = os.path.join(arch, f"{id_livre}_{horodatage()}")
    shutil.move(d, cible)
    return cible


def lister_archives():
    arch = os.path.join(DONNEES, "_archives")
    if not os.path.isdir(arch):
        return []
    sortie = []
    for nom in sorted(os.listdir(arch), reverse=True):
        fiche = lire_json(os.path.join(arch, nom, "livre.json"), {})
        sortie.append({"nom": nom, "titre": fiche.get("titre", nom)})
    return sortie


def restaurer(nom_archive):
    if "/" in nom_archive or "\\" in nom_archive or nom_archive.startswith("."):
        raise ErreurLivre("Archive invalide.")
    src = os.path.join(DONNEES, "_archives", nom_archive)
    if not os.path.isdir(src):
        raise ErreurLivre("Archive introuvable.")
    base = re.sub(r"_\d{4}-\d{2}-\d{2}_\d{2}h\d{2}$", "", nom_archive)
    ident = base
    k = 2
    while os.path.exists(os.path.join(DONNEES, ident)):
        ident = f"{base}-{k}"
        k += 1
    shutil.move(src, os.path.join(DONNEES, ident))
    return ident


# --- Fichiers ------------------------------------------------------------------

def ajouter_fichier(id_livre, sous_dossier, nom, contenu):
    """Enregistre un fichier envoyé, sans jamais en écraser un autre. Renvoie son nom final."""
    d = os.path.join(dossier(id_livre), sous_dossier)
    os.makedirs(d, exist_ok=True)
    base, ext = os.path.splitext(nom or "image")
    ext = ext.lower()
    if ext not in EXT_IMAGES:
        raise ErreurLivre("Format d'image non pris en charge (JPG, PNG, TIFF, WEBP).")
    if ext == ".jpeg":
        ext = ".jpg"
    final = nom_fichier_libre(d, nom_sur(base, "image") + ext)
    with open(os.path.join(d, final), "wb") as f:
        f.write(contenu)
    return final


def info_image(chemin):
    from PIL import Image
    try:
        with Image.open(chemin) as img:
            return {"px": img.size, "mode": img.mode}
    except Exception:
        return None


def lister_images(id_livre):
    fiche = lire(id_livre)
    d = os.path.join(dossier(id_livre), "images")
    utilisees = images_utilisees(lire_texte(id_livre))
    tailles = G.tailles_images(fiche["format"], fiche.get("pages") or 200)
    sortie = []
    if not os.path.isdir(d):
        return sortie
    for f in sorted(os.listdir(d)):
        if os.path.splitext(f)[1].lower() not in EXT_IMAGES:
            continue
        info = info_image(os.path.join(d, f))
        if not info:
            continue
        w, h = info["px"]
        dpi = {cle: round(G.dpi_effectif(w, tailles[cle]["largeur_mm"])) for cle in ("pleine", "demi", "page")}
        # pleine page : l'image est limitée par la hauteur si elle est plus haute que le bloc
        lt, ht = tailles["page"]["largeur_mm"], tailles["page"]["hauteur_mm"]
        if h / w > ht / lt:
            dpi["page"] = round(G.dpi_effectif(h, ht))
        sortie.append({"nom": f, "px": [w, h], "couleur": info["mode"] not in ("L", "1"),
                       "dpi": dpi, "utilisee": utilisees.count(f), "url": f"/fichiers/{id_livre}/images/{f}"})
    return sortie


def lister_sorties(id_livre):
    d = os.path.join(dossier(id_livre), "sorties")
    if not os.path.isdir(d):
        return []
    sortie = []
    for nom in sorted(os.listdir(d), reverse=True):
        p = os.path.join(d, nom)
        if not os.path.isdir(p):
            continue
        fichiers = [f for f in sorted(os.listdir(p)) if not f.startswith(".")]
        rapport = lire_json(os.path.join(p, "rapport.json"), {})
        sortie.append({"nom": nom, "fichiers": [{"nom": f, "url": f"/fichiers/{id_livre}/sorties/{nom}/{f}",
                                                   "taille": os.path.getsize(os.path.join(p, f))}
                                                  for f in fichiers if f != "rapport.json"],
                       "pages": rapport.get("pages"), "controles": rapport.get("controles", [])})
    return sortie


def chemin_fichier_livre(id_livre, chemin_relatif):
    """Chemin absolu d'un fichier du livre, en refusant toute sortie du dossier."""
    d = os.path.realpath(dossier(id_livre))
    p = os.path.realpath(os.path.join(d, chemin_relatif))
    if not (p == d or p.startswith(d + os.sep)):
        raise ErreurLivre("Chemin refusé.")
    return p


# --- Réglages (clé DeepSeek) -------------------------------------------------------

def lire_reglages():
    return lire_json(REGLAGES, {}) or {}


def ecrire_reglages(reglages):
    ecrire_json(REGLAGES, reglages)


def ouvrir_dans_explorateur(chemin):
    import subprocess
    if sys.platform.startswith("win"):
        os.startfile(chemin)  # noqa: S606 (Windows uniquement)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", chemin])
    else:
        subprocess.Popen(["xdg-open", chemin])


# --- Sauvegardes -------------------------------------------------------------------
#
# Une sauvegarde est un zip daté de tout le dossier Livres (archives comprises, sans les
# caches). Elle s'écrit toujours dans RAMI/Sauvegardes, et EN DOUBLE dans le dossier choisi
# dans les Réglages (une clé USB, un autre disque) s'il y en a un. Aucune sauvegarde n'est
# jamais effacée ni remplacée.

SAUVEGARDES = os.environ.get("RAMI_SAUVEGARDES") or os.path.join(RACINE, "Sauvegardes")
JOURS_RAPPEL = 7


def _zipper_livres(cible):
    import zipfile
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for dossier_courant, sous, fichiers in os.walk(DONNEES):
            sous[:] = [s for s in sous if s != ".cache"]
            for f in fichiers:
                if f.endswith(".tmp"):
                    continue
                p = os.path.join(dossier_courant, f)
                z.write(p, os.path.join("Livres", os.path.relpath(p, DONNEES)))


def sauvegarder():
    """Écrit une sauvegarde datée, en double si un second dossier est réglé. Renvoie le compte rendu."""
    os.makedirs(DONNEES, exist_ok=True)
    os.makedirs(SAUVEGARDES, exist_ok=True)
    nom = f"RAMI-sauvegarde-{horodatage()}.zip"
    principal = os.path.join(SAUVEGARDES, nom_fichier_libre(SAUVEGARDES, nom))
    _zipper_livres(principal)
    ecrits = [principal]
    erreurs = []
    reg = lire_reglages()
    second = (reg.get("dossier_sauvegarde") or "").strip()
    if second:
        try:
            os.makedirs(second, exist_ok=True)
            copie = os.path.join(second, nom_fichier_libre(second, nom))
            shutil.copy2(principal, copie)
            ecrits.append(copie)
        except OSError as e:
            erreurs.append(f"Copie impossible dans « {second} » ({e.strerror or e}). "
                           "La clé USB ou le disque est-il branché ?")
    reg["derniere_sauvegarde"] = datetime.now().isoformat(timespec="seconds")
    ecrire_reglages(reg)
    return {"fichiers": ecrits, "taille": os.path.getsize(principal), "erreurs": erreurs,
            "date": reg["derniere_sauvegarde"]}


def etat_sauvegarde():
    reg = lire_reglages()
    derniere = reg.get("derniere_sauvegarde")
    jours = None
    if derniere:
        try:
            jours = (datetime.now() - datetime.fromisoformat(derniere)).days
        except ValueError:
            jours = None
    a_des_livres = bool(lister())
    return {"derniere": derniere, "jours": jours, "dossier_principal": SAUVEGARDES,
            "dossier_second": reg.get("dossier_sauvegarde") or "",
            "rappel": a_des_livres and (jours is None or jours >= JOURS_RAPPEL)}


def importer_sauvegarde(contenu):
    """Restaure les livres d'un zip de sauvegarde, sans jamais écraser un livre existant.

    Un livre déjà présent sous le même nom revient à côté, avec « -restaure » dans son nom.
    """
    import io
    import zipfile
    try:
        z = zipfile.ZipFile(io.BytesIO(contenu))
    except zipfile.BadZipFile as e:
        raise ErreurLivre("Ce fichier n'est pas une sauvegarde RAMI (zip illisible).") from e
    noms = z.namelist()
    racines = sorted({n.split("/")[1] for n in noms if n.startswith("Livres/") and n.count("/") >= 2
                      and n.split("/")[1] and not n.split("/")[1].startswith((".", "_"))})
    if not racines:
        raise ErreurLivre("Aucun livre trouvé dans cette sauvegarde.")
    os.makedirs(DONNEES, exist_ok=True)
    restaures = []
    # « Mes prompts » : repris seulement s'il n'y en a pas déjà ici.
    if "Livres/_mes-prompts.json" in noms and not os.path.exists(os.path.join(DONNEES, "_mes-prompts.json")):
        with z.open("Livres/_mes-prompts.json") as src, open(os.path.join(DONNEES, "_mes-prompts.json"), "wb") as out:
            shutil.copyfileobj(src, out)
    for livre in racines:
        if f"Livres/{livre}/livre.json" not in noms:
            continue
        cible_id = livre
        if os.path.exists(os.path.join(DONNEES, cible_id)):
            base = f"{livre}-restaure"
            cible_id = base
            k = 2
            while os.path.exists(os.path.join(DONNEES, cible_id)):
                cible_id = f"{base}-{k}"
                k += 1
        cible = os.path.realpath(os.path.join(DONNEES, cible_id))
        for n in noms:
            if not n.startswith(f"Livres/{livre}/") or n.endswith("/"):
                continue
            rel = n[len(f"Livres/{livre}/"):]
            dest = os.path.realpath(os.path.join(cible, rel))
            if not dest.startswith(cible + os.sep):  # protection contre les chemins piégés
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(n) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
        if cible_id != livre:
            fiche = lire_json(os.path.join(cible, "livre.json"), {})
            fiche["titre"] = f"{fiche.get('titre', livre)} (restauré)"
            ecrire_json(os.path.join(cible, "livre.json"), fiche)
        restaures.append(cible_id)
    return restaures


# --- Fiche auteur (commune à tous les livres) -----------------------------------------
#
# Une seule biographie, en français et en anglais, avec une photo facultative : la page
# « À propos de l'auteur » de chaque livre la reprend dans la langue du livre, sauf si le
# livre a sa propre bio ou n'en veut pas. Vit dans Livres/ : elle part dans les sauvegardes.

AUTEUR = os.path.join(DONNEES, "_auteur.json")
DOSSIER_AUTEUR = os.path.join(DONNEES, "_auteur")


def lire_auteur():
    a = lire_json(AUTEUR, {}) or {}
    for cle in ("nom", "bio_fr", "bio_en", "site", "photo"):
        a.setdefault(cle, "")
    if a["photo"] and not os.path.isfile(os.path.join(DOSSIER_AUTEUR, a["photo"])):
        a["photo"] = ""
    return a


def enregistrer_auteur(donnees):
    a = lire_auteur()
    for cle in ("nom", "bio_fr", "bio_en", "site"):
        if cle in donnees:
            a[cle] = (donnees[cle] or "").strip()
    os.makedirs(DONNEES, exist_ok=True)
    ecrire_json(AUTEUR, a)
    return a


def photo_auteur(nom, contenu):
    os.makedirs(DOSSIER_AUTEUR, exist_ok=True)
    base, ext = os.path.splitext(nom or "photo.jpg")
    ext = ext.lower() if ext.lower() in EXT_IMAGES else ".jpg"
    final = nom_fichier_libre(DOSSIER_AUTEUR, f"photo-{horodatage()}{ext}")
    with open(os.path.join(DOSSIER_AUTEUR, final), "wb") as f:
        f.write(contenu)
    a = lire_auteur()
    a["photo"] = final
    ecrire_json(AUTEUR, a)
    return a


def bio_effective(fiche):
    """(texte de la bio, chemin de la photo ou None) pour la page de fin de CE livre."""
    source = (fiche.get("options") or {}).get("bio_source", "commune")
    if source == "aucune":
        return "", None
    if source == "livre":
        return (fiche.get("bio") or "").strip(), None
    a = lire_auteur()
    langue = fiche.get("langue", "fr")
    texte = a.get("bio_en" if langue == "en" else "bio_fr") or ""
    if not texte.strip():
        texte = fiche.get("bio") or ""  # repli : la bio propre au livre, s'il y en a une
    photo = os.path.join(DOSSIER_AUTEUR, a["photo"]) if a.get("photo") else None
    return texte.strip(), photo


# --- Mises à jour du programme ------------------------------------------------------------
#
# Une mise à jour est un zip qui ne contient QUE le dossier app/ (le programme). Elle :
#   1. vérifie que c'est bien une mise à jour RAMI et qu'elle va avec le Python installé ;
#   2. fait une sauvegarde complète des livres (comme le bouton « Sauvegarder ») ;
#   3. range l'ancien app/ dans anciennes-versions/ (jamais effacé, retour possible) ;
#   4. installe le nouveau app/. En cas d'échec, l'ancien est remis en place.
# Livres/, Sauvegardes/, reglages.json et python/ ne sont jamais touchés.

ANCIENNES = os.path.join(RACINE, "anciennes-versions")


def versions_precedentes():
    if not os.path.isdir(ANCIENNES):
        return []
    # la plus récemment rangée d'abord, d'après la date dans le nom (pas l'ordre alphabétique)
    def date(nom):
        m = re.search(r"(\d{4}-\d{2}-\d{2}_\d{2}h\d{2})(?:-(\d+))?$", nom)
        return (m.group(1), int(m.group(2) or 1)) if m else ("", 0)
    return sorted((d for d in os.listdir(ANCIENNES) if d.startswith("app-")), key=date, reverse=True)


def installer_mise_a_jour(contenu, version_actuelle):
    import io
    import zipfile
    try:
        z = zipfile.ZipFile(io.BytesIO(contenu))
    except zipfile.BadZipFile as e:
        raise ErreurLivre("Ce fichier n'est pas une mise à jour RAMI (zip illisible).") from e
    noms = z.namelist()
    # Le dossier app/ peut être à la racine du zip ou sous un dossier (RAMI-mise-a-jour/app/…).
    racine_zip = next((n[: -len("app/rami.py")] for n in noms if n.endswith("app/rami.py")), None)
    if racine_zip is None or f"{racine_zip}app/version.json" not in noms:
        raise ErreurLivre("Ce zip n'est pas une mise à jour RAMI : il n'y a pas de dossier « app » complet.")
    if any(n[len(racine_zip):].startswith(("Livres/", "Sauvegardes/")) for n in noms if n.startswith(racine_zip)):
        raise ErreurLivre("Ce zip contient des livres : ce n'est pas une mise à jour du programme. Rien n'a été touché.")
    nouvelle = json.loads(z.read(f"{racine_zip}app/version.json").decode("utf-8"))
    if nouvelle.get("bibliotheques") != version_actuelle.get("bibliotheques") or \
            nouvelle.get("python") != version_actuelle.get("python"):
        raise ErreurLivre("Cette mise à jour demande de nouvelles bibliothèques : il faut le paquet complet "
                          "(demandez-le). Rien n'a été touché.")
    sauvegarde = sauvegarder()  # d'abord les livres, toujours
    os.makedirs(ANCIENNES, exist_ok=True)
    rangee = os.path.join(ANCIENNES, f"app-{version_actuelle.get('version', 'x')}-{horodatage()}")
    k = 2
    while os.path.exists(rangee):
        rangee = f"{rangee}-{k}"
        k += 1
    tmp = os.path.join(RACINE, "app-nouvelle")
    if os.path.exists(tmp):
        shutil.move(tmp, os.path.join(ANCIENNES, f"app-nouvelle-abandonnee-{horodatage()}"))
    # 1) extraire à côté, 2) échanger les dossiers : l'ancien app/ n'est déplacé qu'une fois le nouveau complet
    os.makedirs(tmp)
    cible = os.path.realpath(tmp)
    for n in noms:
        if not n.startswith(f"{racine_zip}app/") or n.endswith("/"):
            continue
        dest = os.path.realpath(os.path.join(tmp, n[len(f"{racine_zip}app/"):]))
        if not dest.startswith(cible + os.sep):
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with z.open(n) as src, open(dest, "wb") as out:
            shutil.copyfileobj(src, out)
    shutil.move(RACINE_APP, rangee)
    try:
        shutil.move(tmp, RACINE_APP)
    except OSError:
        shutil.move(rangee, RACINE_APP)  # échec : l'ancienne version reprend sa place
        raise
    return {"ancienne": version_actuelle.get("version"), "nouvelle": nouvelle.get("version"),
            "rangee": rangee, "sauvegarde": sauvegarde["fichiers"]}


def revenir_version_precedente(version_actuelle):
    precedentes = versions_precedentes()
    if not precedentes:
        raise ErreurLivre("Aucune version précédente à remettre.")
    source = os.path.join(ANCIENNES, precedentes[0])
    sauvegarder()
    rangee = os.path.join(ANCIENNES, f"app-{version_actuelle.get('version', 'x')}-retiree-{horodatage()}")
    shutil.move(RACINE_APP, rangee)
    shutil.move(source, RACINE_APP)
    ancienne = lire_json(os.path.join(RACINE_APP, "version.json"), {}) or {}
    return {"version": ancienne.get("version", "?"), "rangee": rangee}
