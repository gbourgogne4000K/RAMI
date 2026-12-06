# -*- coding: utf-8 -*-
"""Lecture du texte d'un livre (texte.md) en une suite de blocs.

Le balisage est celui du Markdown, tel que ChatGPT, Claude ou un traitement de
texte l'écrivent, plus quatre balises propres à RAMI. Tout texte collé depuis
une IA se met donc en page sans retouche :

    # Titre                         chapitre (page de droite)
    # Chapitre 1 | L'arrivée        chapitre avec étiquette au-dessus du titre
    ## Intertitre / ### Sous-titre  titres dans un chapitre (deux niveaux)
    ***  ---  ___  * * *  ⁂         saut de scène
    - point, * point, • point       liste à puces (indentation = sous-liste)
    1. point, 2) point              liste numérotée
    | a | b |                       tableau (ligne |---| facultative : en-tête)
    > texte                         citation en retrait
    *italique* _italique_ **gras** __gras__ ***gras italique***
    `code` [lien](url) ~~barré~~    gardés en texte simple (le livre est imprimé)
    %% note                         note pour soi, jamais imprimée
    [[partie: Titre]]  [[saut de page]]  [[image: f.jpg | pleine | Légende]]

Une ligne = un paragraphe ; les lignes vides ne comptent pas. Les émojis sont
retirés à l'impression : aucune police de livre ne les contient.

Les lignes `%% résumé : …` et `%% état : …` placées sous un titre de chapitre
appartiennent au classeur de l'interface (résumé et état du chapitre).
"""
import re

RE_TITRE = re.compile(r"^(#{1,6})(?!#)\s*(.+?)\s*#*\s*$")
RE_CHAPITRE = re.compile(r"^#(?!#)\s*(.+?)\s*$")
RE_INTERTITRE = re.compile(r"^#{2,6}\s*(.+?)\s*$")
RE_PARTIE = re.compile(r"^\[\[\s*partie\s*:\s*(.+?)\s*\]\]$", re.I)
RE_SAUT_PAGE = re.compile(r"^\[\[\s*saut de page\s*\]\]$", re.I)
RE_IMAGE = re.compile(r"^\[\[\s*image\s*:\s*(.+?)\s*\]\]$", re.I)
RE_SCENE = re.compile(r"^(\*\s*){3,}$|^(-\s*){3,}$|^(_\s*){3,}$|^⁂$|^(#\s*){3,}$|^(~\s*){3,}$|^(•\s*){3,}$")
RE_CITATION = re.compile(r"^>\s?(.*)$")
RE_NOTE = re.compile(r"^%%")
RE_PUCE = re.compile(r"^([-*+•▪◦‣])\s+(.+)$")
RE_NUMERO = re.compile(r"^(\d{1,3})[.)]\s+(.+)$")
RE_TABLEAU = re.compile(r"^\|.*\|$")
RE_SEPARATEUR_TABLEAU = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?$")

TAILLES = ("pleine", "demi", "page")


def lire_image(contenu):
    """`carte.jpg | pleine | Légende` -> (fichier, taille, légende)."""
    morceaux = [m.strip() for m in contenu.split("|")]
    fichier = morceaux[0]
    taille = "pleine"
    legende = ""
    if len(morceaux) >= 2 and morceaux[1].lower() in TAILLES:
        taille = morceaux[1].lower()
        legende = " | ".join(morceaux[2:]).strip()
    elif len(morceaux) >= 2:
        legende = " | ".join(morceaux[1:]).strip()
    return fichier, taille, legende


def lire_titre_chapitre(contenu):
    """`Chapitre 1 | L'arrivée` -> ("Chapitre 1", "L'arrivée") ; sans barre -> ("", titre)."""
    contenu = sans_balises(contenu)
    if "|" in contenu:
        etiquette, titre = contenu.split("|", 1)
        return etiquette.strip(), titre.strip()
    return "", contenu.strip()


def cellules(ligne):
    ligne = ligne.strip()
    if ligne.startswith("|"):
        ligne = ligne[1:]
    if ligne.endswith("|"):
        ligne = ligne[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", ligne)]


def _est_dialogue(items, precedent):
    """Une suite de lignes « - … » : liste à puces ou répliques de dialogue ?

    Les romans français écrivent souvent leurs dialogues avec un tiret simple.
    C'est une liste si le paragraphe d'avant annonce une énumération (« : »),
    si un élément contient du gras, ou si les éléments sont courts et sans
    ponctuation de réplique ; sinon ce sont des répliques.
    """
    if precedent and precedent.rstrip().endswith(":"):
        return False
    if any("**" in t for t in items):
        return False
    moyenne = sum(len(t) for t in items) / max(1, len(items))
    replique = sum(1 for t in items if re.search(r"[?!…»]|,\s*(dit|demanda|répondit|fit|lança)", t))
    return moyenne >= 90 or replique >= max(1, len(items) // 2)


def blocs(texte, tirets="auto"):
    """Découpe le texte en blocs typés, dans l'ordre de lecture.

    Chaque bloc porte `ligne` (numéro dans texte.md, à partir de 1) pour que
    l'interface ramène l'auteur au passage concerné. `tirets` : "auto",
    "liste" ou "dialogue", pour les lignes qui commencent par « - ».
    """
    resultat = []
    lignes = texte.splitlines()
    i = 0
    n = len(lignes)
    while i < n:
        brute = lignes[i]
        ligne = brute.strip()
        numero = i + 1
        if not ligne or RE_NOTE.match(ligne):
            i += 1
            continue
        # Citation : lignes « > » consécutives
        if RE_CITATION.match(ligne):
            contenu = []
            while i < n and RE_CITATION.match(lignes[i].strip()):
                t = RE_CITATION.match(lignes[i].strip()).group(1).strip()
                if t:
                    contenu.append(t)
                i += 1
            resultat.append({"type": "citation", "lignes": contenu, "ligne": numero})
            continue
        m = RE_PARTIE.match(ligne)
        if m:
            resultat.append({"type": "partie", "titre": sans_balises(m.group(1)), "ligne": numero})
            i += 1
            continue
        if RE_SAUT_PAGE.match(ligne):
            resultat.append({"type": "saut_page", "ligne": numero})
            i += 1
            continue
        m = RE_IMAGE.match(ligne)
        if m:
            fichier, taille, legende = lire_image(m.group(1))
            resultat.append({"type": "image", "fichier": fichier, "taille": taille,
                             "legende": legende, "ligne": numero})
            i += 1
            continue
        if RE_SCENE.match(ligne):
            resultat.append({"type": "scene", "ligne": numero})
            i += 1
            continue
        m = RE_TITRE.match(ligne)
        if m and m.group(2).strip():
            niveau = len(m.group(1))
            if niveau == 1:
                etiquette, titre = lire_titre_chapitre(m.group(2))
                resultat.append({"type": "chapitre", "etiquette": etiquette, "titre": titre, "ligne": numero})
            else:
                resultat.append({"type": "intertitre", "titre": sans_balises(m.group(2)),
                                 "niveau": 2 if niveau == 2 else 3, "ligne": numero})
            i += 1
            continue
        # Tableau : lignes « | … | » consécutives
        if RE_TABLEAU.match(ligne):
            rangs = []
            entete = False
            while i < n and RE_TABLEAU.match(lignes[i].strip()):
                l = lignes[i].strip()
                if RE_SEPARATEUR_TABLEAU.match(l):
                    entete = len(rangs) == 1
                else:
                    rangs.append(cellules(l))
                i += 1
            largeur = max(len(r) for r in rangs) if rangs else 0
            rangs = [r + [""] * (largeur - len(r)) for r in rangs]
            if rangs:
                resultat.append({"type": "tableau", "rangs": rangs, "entete": entete, "ligne": numero})
            continue
        # Listes
        if RE_PUCE.match(ligne) or RE_NUMERO.match(ligne):
            items = []
            debut = i
            while i < n:
                b = lignes[i]
                s = b.strip()
                mp = RE_PUCE.match(s)
                mn = RE_NUMERO.match(s)
                if not (mp or mn) or RE_SCENE.match(s):
                    break
                retrait = len(b) - len(b.lstrip(" \t"))
                niveau = 1 + min(2, (retrait + 1) // 3)
                items.append({"texte": (mp or mn).group(2).strip(), "numero": mn.group(1) if mn else None,
                              "niveau": niveau, "marque": mp.group(1) if mp else None, "ligne": i + 1})
                i += 1
            tous_tirets = all(it["marque"] == "-" for it in items)
            # Seul le paragraphe juste avant compte (un « : » qui annonce la liste).
            precedent = resultat[-1]["texte"] if resultat and resultat[-1]["type"] == "paragraphe" else ""
            dialogue = tous_tirets and (tirets == "dialogue" or (
                tirets == "auto" and _est_dialogue([it["texte"] for it in items], precedent)))
            if dialogue:
                for it in items:
                    resultat.append({"type": "paragraphe", "texte": "– " + it["texte"], "ligne": it["ligne"],
                                     "dialogue": True})
            else:
                resultat.append({"type": "liste", "items": items, "ordonnee": items[0]["numero"] is not None,
                                 "ligne": debut + 1})
            continue
        resultat.append({"type": "paragraphe", "texte": ligne, "ligne": numero})
        i += 1
    return resultat


def plan(texte):
    """Parties, chapitres et intertitres, pour le panneau de gauche de l'éditeur."""
    sortie = []
    mots = 0
    for b in blocs(texte):
        if b["type"] in ("partie", "chapitre", "intertitre"):
            entree = dict(b)
            entree["mots"] = 0
            sortie.append(entree)
            continue
        if b["type"] == "paragraphe":
            contenu = b["texte"]
        elif b["type"] == "citation":
            contenu = " ".join(b["lignes"])
        elif b["type"] == "liste":
            contenu = " ".join(it["texte"] for it in b["items"])
        elif b["type"] == "tableau":
            contenu = " ".join(" ".join(r) for r in b["rangs"])
        else:
            continue
        n = len(contenu.split())
        mots += n
        for e in reversed(sortie):
            if e["type"] in ("chapitre", "partie"):
                e["mots"] += n
                break
    return {"entrees": sortie, "mots": mots}


def images_utilisees(texte):
    return [b["fichier"] for b in blocs(texte) if b["type"] == "image"]


# --- Texte dans une ligne ----------------------------------------------------------

RE_EMOJI = re.compile("[\U0001F000-\U0001FAFF\U00002600-\U000026FF\U00002700-\U000027BF"
                      "\U0001F1E6-\U0001F1FF️‍⭐⭕⌚-⌛⏩-⏺]")
RE_LIEN = re.compile(r"!?\[([^\]]*)\]\(([^)\s]*)(?:\s+\"[^\"]*\")?\)")
RE_STYLE = re.compile(r"(\*\*\*.+?\*\*\*|___.+?___|\*\*.+?\*\*|__.+?__|\*[^*\s][^*]*?\*|(?<![\w])_[^_\s][^_]*?_(?![\w]))")


def simplifier(texte):
    """Ce que l'impression ne peut pas rendre : liens, code, barré, émojis, échappements."""
    t = RE_LIEN.sub(lambda m: m.group(1) or m.group(2), texte)
    t = re.sub(r"`+([^`]*)`+", r"\1", t)
    t = re.sub(r"~~(.+?)~~", r"\1", t)
    t = re.sub(r"<br\s*/?>", " ", t, flags=re.I)
    t = re.sub(r"</?(b|i|em|strong|u|span|sup|sub)[^>]*>", "", t, flags=re.I)
    t = RE_EMOJI.sub("", t)
    t = re.sub(r"  +", " ", t)
    return t


ECHAPPE = ""


def segments_styles(texte):
    """`Il dit *non* et **partit**` -> [("Il dit ", ""), ("non", "I"), (" et ", ""), ("partit", "B")]."""
    texte = simplifier(texte).replace("\\*", ECHAPPE).replace("\\_", "")
    sortie = []
    pos = 0
    for m in RE_STYLE.finditer(texte):
        if m.start() > pos:
            sortie.append((texte[pos:m.start()], ""))
        brut = m.group(0)
        if brut.startswith(("***", "___")):
            sortie.append((brut[3:-3], "BI"))
        elif brut.startswith(("**", "__")):
            sortie.append((brut[2:-2], "B"))
        else:
            sortie.append((brut[1:-1], "I"))
        pos = m.end()
    if pos < len(texte):
        sortie.append((texte[pos:], ""))
    return [(s.replace(ECHAPPE, "*").replace("", "_"), st) for s, st in sortie if s]


def sans_balises(texte):
    return "".join(s for s, _ in segments_styles(texte))


# --- Sections (classeur de l'interface) ------------------------------------------------

def sections(texte):
    """Découpe le texte en sections : début, parties, chapitres.

    Chaque section va de sa ligne de titre (comprise) à la ligne avant le titre
    suivant. L'interface édite une section à la fois et recolle le tout.
    """
    lignes = texte.split("\n")
    debuts = []
    for k, l in enumerate(lignes):
        s = l.strip()
        if RE_PARTIE.match(s) or (RE_CHAPITRE.match(s) and not RE_SCENE.match(s)):
            debuts.append(k)
    morceaux = []
    if not debuts or debuts[0] > 0:
        morceaux.append((0, debuts[0] if debuts else len(lignes)))
    for j, d in enumerate(debuts):
        morceaux.append((d, debuts[j + 1] if j + 1 < len(debuts) else len(lignes)))
    sortie = []
    for a, b in morceaux:
        contenu = "\n".join(lignes[a:b])
        tete = lignes[a].strip() if a < len(lignes) else ""
        if RE_PARTIE.match(tete):
            type_, titre = "partie", RE_PARTIE.match(tete).group(1)
        elif RE_CHAPITRE.match(tete) and not RE_SCENE.match(tete):
            type_, titre = "chapitre", RE_CHAPITRE.match(tete).group(1)
        else:
            type_, titre = "debut", ""
        resume, etat = "", ""
        for l in lignes[a + 1:b]:
            s = l.strip()
            m = re.match(r"^%%\s*résumé\s*:\s*(.*)$", s, re.I)
            if m:
                resume = m.group(1)
            m = re.match(r"^%%\s*état\s*:\s*(.*)$", s, re.I)
            if m:
                etat = m.group(1).strip().lower()
        corps = [b2 for b2 in blocs(contenu) if b2["type"] not in ("chapitre", "partie")]
        mots = 0
        for b2 in corps:
            if b2["type"] == "paragraphe":
                mots += len(b2["texte"].split())
            elif b2["type"] == "citation":
                mots += len(" ".join(b2["lignes"]).split())
            elif b2["type"] == "liste":
                mots += sum(len(it["texte"].split()) for it in b2["items"])
        sortie.append({"type": type_, "titre": sans_balises(titre), "ligne": a + 1, "fin": b,
                       "resume": resume, "etat": etat, "mots": mots,
                       "intertitres": [{"titre": x["titre"], "niveau": x.get("niveau", 2),
                                        "ligne": a + x["ligne"]} for x in corps if x["type"] == "intertitre"]})
    return sortie
