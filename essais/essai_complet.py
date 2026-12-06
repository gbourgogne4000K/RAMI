# -*- coding: utf-8 -*-
"""Essai de bout en bout, sans navigateur : à lancer après toute modification du moteur.

    .venv/bin/python essais/essai_complet.py

Crée deux livres dans un dossier temporaire (français en 6×9, anglais en
170×244), colle un texte brut, ajoute des images (une nette, une trop petite,
une absente), compose, fabrique les cinq fichiers et vérifie ce qui doit l'être.
Rien n'est écrit dans le vrai dossier Livres.
"""
import os
import sys
import tempfile
import zipfile

ICI = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="rami-essai-")
os.environ["RAMI_LIVRES"] = os.path.join(TMP, "Livres")
os.environ["RAMI_REGLAGES"] = os.path.join(TMP, "reglages.json")
os.environ["RAMI_SAUVEGARDES"] = os.path.join(TMP, "Sauvegardes")
sys.path.insert(0, os.path.join(os.path.dirname(ICI), "app"))

from PIL import Image, ImageDraw  # noqa: E402
from pypdf import PdfReader  # noqa: E402

from moteur import gabarits as G  # noqa: E402
from moteur import livres as B  # noqa: E402
from moteur import production as P  # noqa: E402
from moteur.nettoyage import nettoyer  # noqa: E402
from moteur.texte import blocs, sections  # noqa: E402

ECHECS = []


def verifier(condition, message):
    print(("  ok    " if condition else "  ÉCHEC ") + message)
    if not condition:
        ECHECS.append(message)


def texte_brut(langue):
    phrase = ("Il marchait le long du port, regardant les bateaux se balancer dans l'eau grise. "
              "Le vent portait l'odeur du sel... \"Tu viens ?\" demanda-t-elle ; il ne répondit pas.")
    if langue == "en":
        phrase = ("He walked along the harbour wall , watching the boats rock in the grey water. "
                  "\"Are you coming?\" she asked ; he did not answer...")
    morceaux = ["PROLOGUE" if langue == "fr" else "Prologue", phrase]
    for c in range(1, 7):
        morceaux += [f"CHAPITRE {c}" if langue == "fr" else f"Chapter {c}", f"Titre {c}", ""]
        morceaux += [phrase] * 40
        morceaux.insert(len(morceaux) - 20, "* * *")
    return "\n".join(morceaux)


def image(chemin, taille, couleur):
    img = Image.new("RGB", taille, couleur)
    d = ImageDraw.Draw(img)
    for x in range(0, taille[0], 60):
        d.line([(x, 0), (taille[0] - x, taille[1])], fill=(20, 30, 90), width=5)
    img.save(chemin)


def essai(langue, format_):
    print(f"\n[{langue} · {format_}]")
    ident = B.creer(f"Essai {langue}", "Rami Essai", langue, format_, "creme")
    propre, rapport = nettoyer(texte_brut(langue), langue)
    verifier(len(rapport["chapitres"]) == 7, f"7 titres repérés ({len(rapport['chapitres'])})")
    if langue == "fr":
        verifier(" ?" in propre and "« " in propre, "espaces insécables et guillemets français")
    else:
        verifier("“Are you coming?”" in propre and " ;" not in propre, "guillemets anglais, pas d'espace avant ;")
    d = B.dossier(ident)
    image(os.path.join(TMP, "grande.jpg"), (2400, 1500), (200, 120, 60))
    image(os.path.join(TMP, "petite.png"), (300, 200), (60, 160, 60))
    for nom in ("grande.jpg", "petite.png"):
        with open(os.path.join(TMP, nom), "rb") as f:
            B.ajouter_fichier(ident, "images", nom, f.read())
    lignes = propre.split("\n")
    lignes.insert(12, "[[image: grande.jpg | pleine | Une légende *en italique*]]")
    lignes.insert(30, "[[image: petite.png | demi | Trop petite]]")
    lignes.insert(50, "[[image: absente.jpg | pleine]]")
    lignes.insert(70, "[[image: grande.jpg | page | Pleine page]]")
    B.enregistrer_texte(ident, "\n".join(lignes))
    image(os.path.join(TMP, "premiere.jpg"), G.planche_couverture(format_, 120, "creme")["premiere_px"], (40, 70, 110))
    with open(os.path.join(TMP, "premiere.jpg"), "rb") as f:
        nom = B.ajouter_fichier(ident, "couverture", "premiere.jpg", f.read())
    B.enregistrer_fiche(ident, {"dedicace": "Pour toi.", "bio": "Né quelque part.",
                                "couverture": {"premiere": nom, "accroche": "Une nuit.", "texte_4e": "Texte de 4e."}})

    r = P.generer(ident)
    verifier(len(r["fichiers"]) == 5, f"5 fichiers fabriqués ({', '.join(r['fichiers'])})")
    sortie = os.path.join(d, "sorties", r["dossier"])
    manuscrit = next(os.path.join(sortie, f) for f in r["fichiers"] if f.endswith("_manuscrit_KDP.pdf"))
    pdf = PdfReader(manuscrit)
    w = float(pdf.pages[0].mediabox.width) * 25.4 / 72
    verifier(abs(w - G.FORMATS[format_]["largeur"]) < 0.3, f"largeur de page {w:.1f} mm")
    verifier(len(pdf.pages) % 2 == 0, f"nombre de pages pair ({len(pdf.pages)})")
    verifier(len(pdf.pages) >= G.PAGES_MIN, "au moins 24 pages")
    alertes = " ".join(a["message"] for a in r["interieur"]["alertes"])
    verifier("petite.png" in alertes and "absente.jpg" in alertes, "image floue et image absente signalées")
    verifier("grande.jpg" not in alertes, "image nette non signalée")
    verifier(r["niveau"] == "rouge", "contrôles en rouge à cause des images")
    couverture = next(os.path.join(sortie, f) for f in r["fichiers"] if f.endswith("_couverture_KDP.pdf"))
    cw = float(PdfReader(couverture).pages[0].mediabox.width) * 25.4 / 72
    attendu = G.planche_couverture(format_, len(pdf.pages), "creme")["largeur_mm"]
    verifier(abs(cw - attendu) < 0.3, f"largeur de planche {cw:.1f} mm (attendu {attendu:.1f})")
    auteur = next(os.path.join(sortie, f) for f in r["fichiers"] if f.endswith("_PDF_auteur.pdf"))
    verifier(len(PdfReader(auteur).pages) == len(pdf.pages) + 2, "PDF auteur = 1re + intérieur + 4e")
    jpg = next(os.path.join(sortie, f) for f in r["fichiers"] if f.endswith(".jpg"))
    verifier(Image.open(jpg).size == G.EBOOK_PX, "couverture ebook 1600 × 2560")
    epub = next(os.path.join(sortie, f) for f in r["fichiers"] if f.endswith(".epub"))
    with zipfile.ZipFile(epub) as z:
        verifier(z.namelist()[0] == "mimetype" and z.infolist()[0].compress_type == zipfile.ZIP_STORED,
                 "EPUB : mimetype en tête, non compressé")
    r2 = P.generer(ident, ("manuscrit",))
    verifier(r2["dossier"] != r["dossier"], "deuxième fabrication dans un nouveau dossier")


MARKDOWN_IA = """# Le titre général
## Chapitre 1 : Partir
Un texte avec du **gras**, de l'*italique*, un [lien](https://exemple.fr) et un émoji 🙂.
### Trois idées
Les voici :
- **Une** : la première
- **Deux** : la seconde
  - un sous-point
1. Premier
2. Second
| Colonne | Valeur |
|---|---|
| A | 1 |
---
- Tu viens ? demanda-t-elle.
- Non, répondit-il.
## Chapitre 2 : Revenir
**Une ligne en gras seule**
Fin.
"""


def essai_markdown():
    print("\n[Markdown d'IA]")
    propre, rapport = nettoyer(MARKDOWN_IA, "fr")
    verifier(rapport["titres_decales"] and len(rapport["chapitres"]) == 2, "## remontés en chapitres")
    verifier(rapport["emojis"] == 1 and "🙂" not in propre, "émoji retiré")
    types = [b["type"] for b in blocs(propre)]
    verifier(types.count("chapitre") == 2, "deux chapitres")
    verifier("liste" in types and "tableau" in types, "liste et tableau reconnus")
    dialogues = [b for b in blocs(propre) if b.get("dialogue")]
    verifier(len(dialogues) == 2, "les répliques « - » restent du dialogue")
    sous = [it for b in blocs(propre) if b["type"] == "liste" for it in b["items"] if it["niveau"] == 2]
    verifier(len(sous) == 1, "sous-point de liste gardé")
    verifier(len([s for s in sections(propre) if s["type"] == "chapitre"]) == 2, "classeur : deux sections")
    ident = B.creer("Essai markdown", "Rami", "fr")
    B.enregistrer_texte(ident, propre)
    r = P.generer(ident, ("manuscrit", "epub"))
    verifier(len(r["fichiers"]) == 2 and not [a for a in r["interieur"]["alertes"] if a["niveau"] == "rouge"],
             "PDF et EPUB fabriqués sans alerte")


def essai_sauvegarde():
    print("\n[Sauvegarde]")
    B.ecrire_reglages({"dossier_sauvegarde": os.path.join(TMP, "cle")})
    r = B.sauvegarder()
    verifier(len(r["fichiers"]) == 2 and all(os.path.isfile(f) for f in r["fichiers"]), "sauvegarde écrite en double")
    with zipfile.ZipFile(r["fichiers"][0]) as z:
        verifier(not any("/.cache/" in n for n in z.namelist()), "caches exclus de la sauvegarde")
        contenu = open(r["fichiers"][0], "rb").read()
    avant = len(B.lister())
    restaures = B.importer_sauvegarde(contenu)
    verifier(len(restaures) == avant and len(B.lister()) == 2 * avant, "restauration à côté, rien d'écrasé")
    verifier(not B.etat_sauvegarde()["rappel"], "plus de rappel juste après une sauvegarde")


def essai_bio_kdp():
    print("\n[Biographie et KDP]")
    from moteur import kdp
    B.enregistrer_auteur({"bio_fr": "Il est né au bord de la mer. Il écrit sur l'exil.", "bio_en": "He was born by the sea.",
                          "site": "www.exemple.fr"})
    ident = B.creer("Essai bio", "Rami", "en")
    B.enregistrer_texte(ident, "# One\nText.\n# Two\nMore text.")
    f = P.fiche_pour_composer(B.lire(ident))
    verifier(f["bio"].startswith("He was born"), "livre anglais : bio commune en anglais")
    f2 = P.fiche_pour_composer(B.lire(B.creer("Essai bio fr", "Rami", "fr")))
    verifier("l’exil" in f2["bio"], "bio française en typographie française")
    B.enregistrer_fiche(ident, {"options": {"bio_source": "aucune"}})
    verifier(P.fiche_pour_composer(B.lire(ident))["bio"] == "", "option « aucune bio » respectée")
    verifier(kdp.valider_categorie("Livres > Mystère et suspense > Thrillers > Crime et enquête") is None,
             "catégorie réelle acceptée")
    verifier(kdp.valider_categorie("Livres > Histoire") is not None, "niveau 1 seul refusé")
    verifier(kdp.valider_categorie("Livres > Inventée > Pas là") is not None, "catégorie inventée refusée")
    r = kdp.redevance_broche(8.90, 3.15)
    verifier(r["taux"] == 0.5 and abs(r["redevance"] - 1.07) < 0.01, "redevance broché sous le seuil (1,07 €)")
    verifier(kdp.redevance_broche(14.90, 3.15)["taux"] == 0.6, "palier 60 % au-dessus de 9,99 €")


def essai_mise_a_jour():
    """Installation simulée dans un dossier à part : la mise à jour ne touche jamais aux livres."""
    print("\n[Mise à jour du programme]")
    import json
    import shutil
    racine = os.path.join(TMP, "installation")
    app = os.path.join(racine, "app")
    shutil.copytree(os.path.join(os.path.dirname(ICI), "app"), app, ignore=shutil.ignore_patterns("__pycache__"))
    anciens = (B.RACINE, B.RACINE_APP, B.ANCIENNES)
    B.RACINE, B.RACINE_APP, B.ANCIENNES = racine, app, os.path.join(racine, "anciennes-versions")
    try:
        version = json.load(open(os.path.join(app, "version.json"), encoding="utf-8"))
        avant = {l["id"]: B.lire_texte(l["id"]) for l in B.lister()}
        tampon = os.path.join(TMP, "maj.zip")
        with zipfile.ZipFile(tampon, "w") as z:
            for d, _, fs in os.walk(app):
                for f in fs:
                    p = os.path.join(d, f)
                    rel = os.path.relpath(p, app)
                    if rel == "version.json":
                        z.writestr("RAMI-mise-a-jour/app/version.json", json.dumps({**version, "version": "9.9"}))
                    else:
                        z.write(p, os.path.join("RAMI-mise-a-jour", "app", rel))
        r = B.installer_mise_a_jour(open(tampon, "rb").read(), version)
        nouvelle = json.load(open(os.path.join(app, "version.json"), encoding="utf-8"))
        verifier(nouvelle["version"] == "9.9" and os.path.isdir(r["rangee"]), "nouvelle version installée, ancienne rangée")
        verifier({l["id"]: B.lire_texte(l["id"]) for l in B.lister()} == avant, "tous les livres identiques après la mise à jour")
        verifier(len(r["sauvegarde"]) >= 1 and os.path.isfile(r["sauvegarde"][0]), "sauvegarde faite avant la mise à jour")
        try:
            B.installer_mise_a_jour(open(r["sauvegarde"][0], "rb").read(), version)
            verifier(False, "un zip de sauvegarde est refusé comme mise à jour")
        except B.ErreurLivre:
            verifier(True, "un zip de sauvegarde est refusé comme mise à jour")
        B.revenir_version_precedente(nouvelle)
        verifier(json.load(open(os.path.join(app, "version.json"), encoding="utf-8"))["version"] == version["version"],
                 "retour à la version précédente")
    finally:
        B.RACINE, B.RACINE_APP, B.ANCIENNES = anciens


if __name__ == "__main__":
    essai_bio_kdp()
    essai("fr", "6x9")
    essai("en", "170x244")
    essai_markdown()
    essai_sauvegarde()
    essai_mise_a_jour()
    print(f"\nDossier d'essai : {TMP}")
    if ECHECS:
        print(f"{len(ECHECS)} échec(s).")
        sys.exit(1)
    print("Tout est bon.")
