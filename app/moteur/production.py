# -*- coding: utf-8 -*-
"""Fabrication des fichiers d'un livre et contrôles avant KDP.

Chaque génération écrit dans un nouveau dossier daté `sorties/<AAAA-MM-JJ_HHhMM>/` :
une version précédente n'est jamais remplacée. L'aperçu, lui, travaille dans
`.cache/apercu/`, qui n'est qu'un brouillon recréé à chaque mise à jour.
"""
import glob
import os
import threading
import time

from pypdf import PdfReader, PdfWriter

from . import gabarits as G
from . import livres as B
from . import epub
from .couverture import Couverture
from .interieur import composer

VERROU = threading.Lock()  # une composition à la fois : fpdf et le disque ne s'en portent que mieux


def fiche_pour_composer(fiche):
    """La fiche telle que le moteur la lit : biographie résolue (commune FR/EN ou propre au livre)."""
    from .nettoyage import nettoyer
    f = dict(fiche)
    bio, f["photo_auteur"] = B.bio_effective(fiche)
    # même typographie que le livre (guillemets, apostrophes, espaces insécables)
    f["bio"] = nettoyer(bio, f.get("langue", "fr"), chapitres=False)[0].strip() if bio else ""
    source = (fiche.get("options") or {}).get("bio_source", "commune")
    f["site_auteur"] = B.lire_auteur().get("site", "") if (bio and source == "commune") else ""
    return f


def _nom_base(fiche):
    return B.nom_sur(fiche.get("titre"), "livre")[:40]


def dossier_sortie(id_livre):
    d = os.path.join(B.dossier(id_livre), "sorties")
    nom = B.horodatage()
    cible = os.path.join(d, nom)
    k = 2
    while os.path.exists(cible):
        cible = os.path.join(d, f"{nom}-{k}")
        k += 1
    os.makedirs(cible)
    return cible


def polices_incorporees(pdf):
    import pymupdf
    doc = pymupdf.open(pdf)
    manquantes = set()
    for page in doc:
        for f in page.get_fonts():
            # (xref, ext, type, basefont, name, encoding) ; ext "n/a" = police non incorporée
            if f[1] == "n/a":
                manquantes.add(f[3])
    return sorted(manquantes)


def taille_pages(pdf):
    r = PdfReader(pdf)
    boite = r.pages[0].mediabox
    return float(boite.width) * 25.4 / 72, float(boite.height) * 25.4 / 72, len(r.pages)


def controler(fiche, rapport_int=None, rapport_couv=None, pdf_int=None, pages_couv=None):
    """Contrôles avant KDP : liste de {niveau: ok|orange|rouge, titre, detail}."""
    c = []

    def ajoute(niveau, titre, detail=""):
        c.append({"niveau": niveau, "titre": titre, "detail": detail})

    if fiche.get("titre") and fiche.get("auteur"):
        ajoute("ok", "Titre et auteur renseignés")
    else:
        ajoute("rouge", "Titre ou auteur manquant", "À remplir dans l'onglet Fiche.")
    fmt = fiche.get("format")
    if fmt in G.FORMATS:
        ajoute("ok", f"Format {G.FORMATS[fmt]['nom']}")
    else:
        ajoute("rouge", "Format non autorisé")
    if rapport_int:
        pages = rapport_int["pages"]
        pmax = G.PAPIERS[fiche.get("papier", "creme")]["pages_max"]
        if pages < G.PAGES_MIN:
            ajoute("rouge", f"{pages} pages : trop peu", f"KDP exige au moins {G.PAGES_MIN} pages.")
        elif pages > pmax:
            ajoute("rouge", f"{pages} pages : trop", f"Maximum {pmax} pages en papier {fiche.get('papier')}.")
        else:
            ajoute("ok", f"{pages} pages", f"Entre {G.PAGES_MIN} et {pmax}, accepté par KDP.")
        if rapport_int["gouttiere"] >= G.gouttiere_kdp(pages):
            ajoute("ok", "Marge intérieure (gouttière) conforme",
                   f"{G.fr(rapport_int['gouttiere'])} mm appliqués, minimum KDP {G.fr(G.gouttiere_kdp(pages))} mm.")
        else:
            ajoute("rouge", "Gouttière trop étroite")
        rouges = [a for a in rapport_int["alertes"] if a["niveau"] == "rouge"]
        oranges = [a for a in rapport_int["alertes"] if a["niveau"] == "orange"]
        nb_img = len(rapport_int["images"])
        if not nb_img:
            ajoute("ok", "Aucune illustration intérieure")
        elif rouges:
            ajoute("rouge", f"{len(rouges)} illustration(s) à corriger", " · ".join(a["message"] for a in rouges))
        elif oranges:
            ajoute("orange", f"{len(oranges)} illustration(s) un peu justes",
                   " · ".join(a["message"] for a in oranges))
        else:
            ajoute("ok", f"{nb_img} illustration(s) à 300 dpi ou plus",
                   "Converties en niveaux de gris : l'intérieur est imprimé en noir et blanc.")
        if pdf_int:
            manquantes = polices_incorporees(pdf_int)
            if manquantes:
                ajoute("rouge", "Polices non incorporées", ", ".join(manquantes))
            else:
                ajoute("ok", "Polices incorporées au PDF")
            w, h, _ = taille_pages(pdf_int)
            f = G.FORMATS[fmt]
            if abs(w - f["largeur"]) < 0.3 and abs(h - f["hauteur"]) < 0.3:
                ajoute("ok", "Taille des pages exacte", f"{G.fr(w)} × {G.fr(h)} mm, sans fond perdu.")
            else:
                ajoute("rouge", "Taille des pages inattendue", f"{G.fr(w)} × {G.fr(h)} mm")
    if rapport_couv is not None:
        rouges = [a for a in rapport_couv["alertes"] if a["niveau"] == "rouge"]
        oranges = [a for a in rapport_couv["alertes"] if a["niveau"] == "orange"]
        if rouges:
            ajoute("rouge", "Couverture à corriger", " · ".join(a["message"] for a in rouges))
        elif oranges:
            ajoute("orange", "Couverture : points à vérifier", " · ".join(a["message"] for a in oranges))
        else:
            ajoute("ok", "Couverture conforme",
                   f"Planche {G.fr(rapport_couv['dims']['largeur_mm'])} × {G.fr(rapport_couv['dims']['hauteur_mm'])} mm, "
                   f"tranche {G.fr(rapport_couv['dims']['tranche_mm'], 2)} mm.")
        if rapport_int and pages_couv and pages_couv != rapport_int["pages"]:
            ajoute("rouge", "Couverture calculée sur une autre pagination",
                   f"Couverture pour {pages_couv} pages, manuscrit de {rapport_int['pages']} pages.")
        if not rapport_couv["dims"]["texte_tranche"]:
            ajoute("ok", "Tranche sans texte", f"Moins de {G.PAGES_MIN_TEXTE_TRANCHE} pages : KDP l'interdit.")
        couv = fiche.get("couverture") or {}
        if couv.get("mode") != "planche" and not (couv.get("texte_4e") or couv.get("accroche")):
            ajoute("orange", "4e de couverture vide", "Ajoutez une accroche et un texte (onglet Couverture).")
    return c


def niveau_global(controles):
    niveaux = [x["niveau"] for x in controles]
    if "rouge" in niveaux:
        return "rouge"
    if "orange" in niveaux:
        return "orange"
    return "ok"


def generer(id_livre, quoi=("manuscrit", "couverture", "auteur", "ebook", "epub")):
    """Fabrique les fichiers demandés dans un nouveau dossier daté. Renvoie le rapport."""
    with VERROU:
        fiche = fiche_pour_composer(B.lire(id_livre))
        d = B.dossier(id_livre)
        texte = B.lire_texte(id_livre)
        sortie = dossier_sortie(id_livre)
        base = _nom_base(fiche)
        langue = (fiche.get("langue") or "fr").upper()
        rapport = {"dossier": os.path.basename(sortie), "fichiers": [], "debut": time.time()}
        r_int = None
        pdf_int = None
        if "manuscrit" in quoi or "auteur" in quoi or "couverture" in quoi:
            pdf_int = os.path.join(sortie, f"{base}_{langue}_manuscrit_KDP.pdf")
            r_int = composer(fiche, texte, d, pdf_int)
            rapport["pages"] = r_int["pages"]
            rapport["interieur"] = {k: r_int[k] for k in ("pages", "gouttiere", "chapitres", "images", "alertes")}
            if "manuscrit" in quoi:
                rapport["fichiers"].append(os.path.basename(pdf_int))
            B.maj_interne(id_livre, pages=r_int["pages"])
        pages = r_int["pages"] if r_int else (fiche.get("pages") or G.PAGES_MIN)
        r_couv = None
        if "couverture" in quoi or "auteur" in quoi or "ebook" in quoi or "epub" in quoi:
            couv = Couverture(fiche, d, pages)
            if "couverture" in quoi:
                pdf_couv = os.path.join(sortie, f"{base}_{langue}_couverture_KDP.pdf")
                r_couv = couv.planche(pdf_couv)
                rapport["fichiers"].append(os.path.basename(pdf_couv))
            if "ebook" in quoi or "epub" in quoi:
                jpg = os.path.join(sortie if "ebook" in quoi else os.path.join(d, ".cache"),
                                   f"{base}_{langue}_couverture_ebook.jpg")
                couv.ebook(jpg)
                if "ebook" in quoi:
                    rapport["fichiers"].append(os.path.basename(jpg))
            if "epub" in quoi:
                fichier_epub = os.path.join(sortie, f"{base}_{langue}_ebook_Kindle.epub")
                r_epub = epub.generer(fiche, texte, d, fichier_epub, couverture_jpg=jpg)
                rapport["fichiers"].append(os.path.basename(fichier_epub))
                rapport["epub"] = r_epub
            if "auteur" in quoi and pdf_int:
                pdf_aut = os.path.join(sortie, f"{base}_{langue}_PDF_auteur.pdf")
                premiere = os.path.join(d, ".cache", "auteur_1re.pdf")
                quatrieme = os.path.join(d, ".cache", "auteur_4e.pdf")
                couv.page_premiere_seule(premiere)
                couv.page_quatrieme_seule(quatrieme)
                w = PdfWriter()
                for src in (premiere, pdf_int, quatrieme):
                    w.append(src)
                w.add_metadata({"/Title": fiche.get("titre", ""), "/Author": fiche.get("auteur", ""),
                                "/Creator": "RAMI"})
                with open(pdf_aut, "wb") as f:
                    w.write(f)
                rapport["fichiers"].append(os.path.basename(pdf_aut))
                if r_couv is None:
                    r_couv = {"alertes": couv.alertes, "dims": couv.dims}
        # Le manuscrit n'a servi qu'à paginer : on ne le garde que s'il est demandé.
        if pdf_int and "manuscrit" not in quoi and os.path.isfile(pdf_int):
            os.replace(pdf_int, os.path.join(d, ".cache", "pagination.pdf"))
            pdf_int_ctrl = os.path.join(d, ".cache", "pagination.pdf")
        else:
            pdf_int_ctrl = pdf_int
        rapport["controles"] = controler(fiche, r_int, r_couv, pdf_int_ctrl, pages_couv=pages)
        rapport["niveau"] = niveau_global(rapport["controles"])
        rapport["duree"] = round(time.time() - rapport.pop("debut"), 1)
        B.ecrire_json(os.path.join(sortie, "rapport.json"), rapport)
        B.maj_interne(id_livre, derniere_sortie=os.path.basename(sortie))
        return rapport


# --- Aperçu -------------------------------------------------------------------------

def dossier_apercu(id_livre):
    d = os.path.join(B.dossier(id_livre), ".cache", "apercu")
    os.makedirs(d, exist_ok=True)
    return d


def apercu_interieur(id_livre):
    """Compose le livre dans le cache et renvoie le rapport ; les pages se rendent à la demande."""
    with VERROU:
        fiche = fiche_pour_composer(B.lire(id_livre))
        d = B.dossier(id_livre)
        ap = dossier_apercu(id_livre)
        for png in glob.glob(os.path.join(ap, "page-*.png")):
            os.remove(png)
        pdf = os.path.join(ap, "manuscrit.pdf")
        r = composer(fiche, B.lire_texte(id_livre), d, pdf)
        B.maj_interne(id_livre, pages=r["pages"])
        r["version"] = int(time.time())
        r.pop("fichier", None)
        return r


def page_apercu(id_livre, numero, dpi=96):
    """PNG d'une page de l'aperçu, rendue la première fois qu'on la demande."""
    import pymupdf
    ap = dossier_apercu(id_livre)
    png = os.path.join(ap, f"page-{numero:04d}-{dpi}.png")
    if not os.path.isfile(png):
        pdf = os.path.join(ap, "manuscrit.pdf")
        if not os.path.isfile(pdf):
            return None
        doc = pymupdf.open(pdf)
        if not 1 <= numero <= len(doc):
            return None
        doc[numero - 1].get_pixmap(dpi=dpi).save(png)
    return png


def apercu_couverture(id_livre):
    with VERROU:
        fiche = B.lire(id_livre)
        d = B.dossier(id_livre)
        ap = dossier_apercu(id_livre)
        pages = fiche.get("pages") or G.PAGES_MIN
        c = Couverture(fiche, d, pages)
        pdf = os.path.join(ap, "couverture.pdf")
        r = c.planche(pdf)
        png = os.path.join(ap, "couverture.png")
        c.apercu(pdf, png, dpi=72, reperes=True)
        return {"png": png, "dims": r["dims"], "alertes": r["alertes"], "pages": pages,
                "pages_connues": bool(fiche.get("pages")), "version": int(time.time())}


def gabarit_couverture(id_livre):
    fiche = B.lire(id_livre)
    d = B.dossier(id_livre)
    pages = fiche.get("pages") or G.PAGES_MIN
    c = Couverture(fiche, d, pages)
    sortie = os.path.join(dossier_apercu(id_livre), f"gabarit-couverture-{fiche['format']}-{pages}p.png")
    c.gabarit_png(sortie)
    return sortie
