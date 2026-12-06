# -*- coding: utf-8 -*-
"""Nettoyage d'un texte collé : typographie, chapitres, lignes coupées.

Le texte arrive de Word, de LibreOffice, d'un mail ou d'un PDF. Ce module le
remet d'aplomb sans jamais réécrire une phrase : il ne touche qu'aux espaces,
aux guillemets, aux apostrophes, aux points de suspension, et repère les
titres de chapitre pour les baliser. Chaque transformation est comptée, pour
que l'interface dise exactement ce qui a changé.

Les tirets de dialogue ne sont pas convertis : l'auteur garde les siens.
"""
import re

from .texte import (RE_CHAPITRE, RE_EMOJI, RE_IMAGE, RE_INTERTITRE, RE_NOTE, RE_NUMERO, RE_PARTIE, RE_PUCE,
                    RE_SAUT_PAGE, RE_SCENE, RE_SEPARATEUR_TABLEAU, RE_TABLEAU, RE_TITRE)

NBSP = " "   # espace insécable (avant les deux-points, dans les guillemets)
FINE = " "   # espace fine insécable (avant ; ! ?)

ROMAINS = r"[IVXLC]{1,7}"
NOMBRES_LETTRES = (r"un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|"
                   r"treize|quatorze|quinze|seize|premier|one|two|three|four|five|six|"
                   r"seven|eight|nine|ten|eleven|twelve")
RE_DETECT_CHAPITRE = re.compile(
    rf"^(chapitre|chapter|chap\.)\s+(\d+|{ROMAINS}|{NOMBRES_LETTRES})\b\s*[.:–-]?\s*(.*)$", re.I)
RE_DETECT_SPECIAL = re.compile(
    r"^(prologue|épilogue|epilogue|prélude|prelude|introduction|conclusion|avant-propos|"
    r"préface|preface|postface|foreword|afterword|interlude|remerciements|acknowledgments|"
    r"acknowledgements)\s*[.:–-]?\s*(.*)$", re.I)
RE_DETECT_PARTIE = re.compile(
    rf"^(partie|part|livre|book)\s+(\d+|{ROMAINS}|{NOMBRES_LETTRES})\b\s*[.:–-]?\s*(.*)$", re.I)
RE_DETECT_NUMERO_SEUL = re.compile(rf"^({ROMAINS}|\d{{1,3}})\s*\.?$")
RE_DETECT_SCENE = re.compile(r"^([*#~•·°+=_-]\s*){3,}$|^[*#~•]$|^⁂$")
FIN_DE_PHRASE = tuple(".!?:;…»\")”’")


def _est_balise(ligne):
    return bool(RE_CHAPITRE.match(ligne) or RE_INTERTITRE.match(ligne) or RE_IMAGE.match(ligne)
                or RE_PARTIE.match(ligne) or RE_SAUT_PAGE.match(ligne) or RE_NOTE.match(ligne)
                or ligne.startswith(">") or bool(RE_PUCE.match(ligne)) or bool(RE_NUMERO.match(ligne))
                or bool(RE_TABLEAU.match(ligne)) or bool(RE_SCENE.match(ligne)))


def normaliser(texte):
    texte = texte.replace("\r\n", "\n").replace("\r", "\n")
    texte = texte.replace("\t", "    ")
    for invisible in ("​", "‌", "‍", "﻿", "­"):
        texte = texte.replace(invisible, "")
    texte = texte.replace(NBSP, " ").replace(FINE, " ").replace(" ", " ")
    lignes = []
    for l in texte.split("\n"):
        propre = re.sub(r" {2,}", " ", l.strip())
        # Le retrait d'un élément de liste dit son niveau (sous-liste) : on le garde.
        if RE_PUCE.match(propre) or RE_NUMERO.match(propre):
            retrait = len(l) - len(l.lstrip(" "))
            propre = " " * min(retrait, 8) + propre
        lignes.append(propre)
    # Plus de deux lignes vides de suite ne veulent rien dire : une seule suffit.
    sortie = []
    for l in lignes:
        if not l and sortie and not sortie[-1]:
            continue
        sortie.append(l)
    return "\n".join(sortie).strip() + "\n"


def recoller_lignes(lignes):
    """Recolle les paragraphes coupés en fin de ligne (texte copié d'un PDF ou d'un mail).

    Une ligne est recollée à la suivante seulement si elle ne finit pas une
    phrase ET si la suivante commence par une minuscule : une ligne courte qui
    finit par un point reste un paragraphe.
    """
    sortie = []
    recollees = 0
    for ligne in lignes:
        if (sortie and sortie[-1] and ligne and not _est_balise(ligne) and not _est_balise(sortie[-1])
                and not sortie[-1].endswith(FIN_DE_PHRASE) and ligne[0].islower()):
            if sortie[-1].endswith("-") and not sortie[-1].endswith(" -"):
                sortie[-1] = sortie[-1][:-1] + ligne  # mot coupé en fin de ligne
            else:
                sortie[-1] = sortie[-1] + " " + ligne
            recollees += 1
        else:
            sortie.append(ligne)
    return sortie, recollees


RE_GRAS_SEUL = re.compile(r"^\*\*([^*]{2,90})\*\*$|^__([^_]{2,90})__$")
RE_ALLURE_CHAPITRE = re.compile(rf"^(chapitre|chapter|partie|part|prologue|épilogue|epilogue|introduction|conclusion|"
                                rf"{ROMAINS}\b|\d{{1,3}}\s*[.):–-])", re.I)


def normaliser_titres(lignes):
    """Titres Markdown d'une IA : choisir le niveau qui fait les chapitres.

    ChatGPT écrit souvent `# Titre du livre` une fois, puis `## Chapitre 1`,
    `## Chapitre 2`… Dans ce cas les `##` sont les chapitres : on remonte tous
    les titres d'un niveau, et le `#` unique devient une note non imprimée
    (rien n'est perdu). Si les `##` ne ressemblent pas à des chapitres (une
    note découpée en sections), on ne touche à rien. Une ligne entièrement en
    gras devient un titre : chapitre si elle en a l'allure, intertitre sinon.
    """
    titres = [(k, len(m.group(1)), m.group(2)) for k, l in enumerate(lignes)
              for m in [RE_TITRE.match(l.strip())] if m and m.group(2).strip()]
    niv1 = [t for t in titres if t[1] == 1]
    niv2 = [t for t in titres if t[1] == 2]
    premiere = next((k for k, l in enumerate(lignes) if l.strip()), -1)
    decale = False
    titre_general = ""
    if len(niv2) >= 2 and (not niv1 or (len(niv1) == 1 and niv1[0][0] == premiere)):
        allure = sum(1 for t in niv2 if RE_ALLURE_CHAPITRE.match(t[2].strip()))
        if not niv1 or allure >= max(2, len(niv2) // 2):
            decale = True
    sortie = []
    for k, l in enumerate(lignes):
        s = l.strip()
        m = RE_TITRE.match(s)
        if decale and m and m.group(2).strip():
            n = len(m.group(1))
            if n == 1:
                titre_general = m.group(2)
                sortie.append(f"%% titre d'origine : {m.group(2)}")
            else:
                sortie.append("#" * (n - 1) + " " + m.group(2))
            continue
        g = RE_GRAS_SEUL.match(s)
        if g and not s.endswith((".", ",", ";")):
            contenu = (g.group(1) or g.group(2)).strip()
            sortie.append(("# " if RE_ALLURE_CHAPITRE.match(contenu) else "## ") + contenu)
            continue
        sortie.append(l)
    return sortie, decale, titre_general


def detecter_structure(lignes):
    """Balise les titres de chapitre, de partie et les sauts de scène reconnus."""
    sortie = []
    chapitres = []
    i = 0
    while i < len(lignes):
        ligne = lignes[i]
        if not ligne or _est_balise(ligne) or len(ligne) > 90:
            sortie.append(ligne)
            i += 1
            continue
        if RE_DETECT_SCENE.match(ligne):
            sortie.append("***")
            i += 1
            continue
        m = RE_DETECT_PARTIE.match(ligne)
        if m:
            sortie.append(f"[[partie: {ligne}]]")
            chapitres.append(ligne)
            i += 1
            continue
        m = RE_DETECT_CHAPITRE.match(ligne) or RE_DETECT_SPECIAL.match(ligne)
        numero_seul = RE_DETECT_NUMERO_SEUL.match(ligne)
        if m or numero_seul:
            etiquette = ligne
            titre = ""
            reste = m.group(m.lastindex).strip() if m else ""
            if reste:
                etiquette = ligne[: len(ligne) - len(reste)].rstrip(" .:–-")
                titre = reste
            else:
                # Titre posé sur la ligne suivante : court, sans ponctuation de fin.
                j = i + 1
                while j < len(lignes) and not lignes[j]:
                    j += 1
                if (j < len(lignes) and 0 < len(lignes[j]) <= 70 and not _est_balise(lignes[j])
                        and not lignes[j].endswith((".", ",", ";", "…", "!", "?"))):
                    titre = lignes[j]
                    i = j
            ligne_titre = f"# {etiquette} | {titre}" if titre else f"# {etiquette}"
            sortie.append(ligne_titre)
            chapitres.append(f"{etiquette} {titre}".strip())
            i += 1
            continue
        sortie.append(ligne)
        i += 1
    return sortie, chapitres


# --- Typographie --------------------------------------------------------------

def _guillemets_droits(ligne, ouvrant, fermant, espace):
    """Remplace les " droits en alternant ouvrant / fermant, selon le contexte."""
    resultat = []
    ouvert = False
    for k, c in enumerate(ligne):
        if c != '"':
            resultat.append(c)
            continue
        avant = ligne[k - 1] if k > 0 else " "
        if not ouvert and (avant.isspace() or avant in "([{—–-/" or k == 0):
            resultat.append(ouvrant + espace)
            ouvert = True
        elif ouvert:
            # retirer l'espace qui précédait le guillemet fermant
            while resultat and resultat[-1] == " ":
                resultat.pop()
            resultat.append(espace + fermant)
            ouvert = False
        else:
            resultat.append(ouvrant + espace)
            ouvert = True
    sortie = "".join(resultat)
    if espace:
        sortie = re.sub(re.escape(ouvrant + espace) + r"\s+", ouvrant + espace, sortie)
    return sortie


def typo_fr(ligne):
    if "://" in ligne or ligne.startswith("[["):
        return ligne
    l = ligne.replace("...", "…").replace(". . .", "…")
    l = l.replace("--", "–")
    l = re.sub(r"(\w)'", r"\1’", l)
    l = l.replace("'", "’")
    l = _guillemets_droits(l, "«", "»", NBSP)
    # Guillemets déjà typographiques : espace insécable à l'intérieur.
    l = re.sub(r"«\s*", "«" + NBSP, l)
    l = re.sub(r"\s*»", NBSP + "»", l)
    # Ponctuation haute : fine insécable avant ; ! ?, insécable avant les deux-points.
    l = re.sub(r"\s*([;!?])", lambda m: FINE + m.group(1), l)
    l = re.sub(r"(?<=\S)\s*:(?!//)", NBSP + ":", l)
    # Pas d'espace avant « ?! » répété, ni en début de ligne.
    l = re.sub(FINE + r"([!?])" + FINE + r"([!?])", r"\1\2", l)
    l = re.sub("^[" + FINE + NBSP + r"]+", "", l)
    l = re.sub(r"([!?])" + FINE + r"(?=[!?])", r"\1", l)
    l = re.sub(r"\s+([,.…])", r"\1", l)
    return l


def typo_en(ligne):
    if "://" in ligne or ligne.startswith("[["):
        return ligne
    l = ligne.replace("...", "…").replace(". . .", "…")
    l = l.replace("--", "–")
    l = _guillemets_droits(l, "“", "”", "")
    l = re.sub(r"(^|[\s(\[“—–])'(?=\w)", r"\1‘", l)
    l = l.replace("'", "’")
    l = re.sub(r"\s+([;:!?,.…])", r"\1", l)
    return l


def nettoyer(texte, langue="fr", typographie=True, chapitres=True, recoller=False):
    """Nettoie un texte collé. Renvoie (texte, rapport)."""
    propre = normaliser(texte)
    lignes = propre.split("\n")
    rapport = {"lignes_recollees": 0, "chapitres": [], "corrections_typo": 0, "emojis": 0,
               "titres_decales": False, "titre_general": ""}
    emojis = sum(len(RE_EMOJI.findall(l)) for l in lignes)
    if emojis:
        # seulement les lignes qui en ont, et sans toucher au retrait (niveau de liste)
        lignes = [(l[:len(l) - len(l.lstrip())] + re.sub(r"  +", " ", RE_EMOJI.sub("", l.lstrip())).strip())
                  if RE_EMOJI.search(l) else l for l in lignes]
        rapport["emojis"] = emojis
    if recoller:
        lignes, rapport["lignes_recollees"] = recoller_lignes(lignes)
    if chapitres:
        lignes, rapport["titres_decales"], rapport["titre_general"] = normaliser_titres(lignes)
        lignes, rapport["chapitres"] = detecter_structure(lignes)
        rapport["chapitres"] = [m.group(1) for l in lignes for m in [RE_CHAPITRE.match(l.strip())]
                                if m and not RE_SCENE.match(l.strip())] + \
            [m.group(1) for l in lignes for m in [RE_PARTIE.match(l.strip())] if m]
    if typographie:
        fonction = typo_fr if langue == "fr" else typo_en
        sortie = []
        for l in lignes:
            if (not l or RE_IMAGE.match(l) or RE_PARTIE.match(l) or RE_SAUT_PAGE.match(l) or RE_NOTE.match(l)
                    or RE_SEPARATEUR_TABLEAU.match(l.strip())):
                sortie.append(l)
                continue
            nouvelle = fonction(l)
            if nouvelle != l:
                rapport["corrections_typo"] += 1
            sortie.append(nouvelle)
        lignes = sortie
    resultat = "\n".join(lignes).strip() + "\n"
    return resultat, rapport


def appliquer_typo(texte, langue="fr"):
    """Repasse la typographie sur un texte déjà balisé (bouton « Corriger la typographie »)."""
    return nettoyer(texte, langue, typographie=True, chapitres=False, recoller=False)
