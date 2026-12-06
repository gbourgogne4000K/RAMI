# -*- coding: utf-8 -*-
"""Tous les chiffres d'impression Amazon KDP, en un seul endroit.

Aucun autre module ne doit coder en dur une taille, une marge ou une épaisseur :
ils lisent tout ici. Le guide de l'interface affiche ces mêmes valeurs, calculées
pour le livre ouvert, si bien que ce que Rami lit et ce que le moteur applique
ne peuvent pas diverger.

Sources : règles d'impression KDP (broché, intérieur noir et blanc), reprises
du moteur `couverture_kdp.py` du pipeline Allbird Press.
"""

MM_PAR_POUCE = 25.4
DPI = 300  # résolution exigée par KDP pour toute image imprimée

# Deux formats seulement, décision de Rami du 12/10/2026.
FORMATS = {
    "6x9": {"nom": "6 × 9 pouces (15,24 × 22,86 cm)", "largeur": 152.4, "hauteur": 228.6},
    "170x244": {"nom": "17 × 24,4 cm", "largeur": 170.0, "hauteur": 244.0},
}
FORMAT_DEFAUT = "6x9"

# Intérieur noir et blanc seulement (décision du 12/10/2026). Épaisseur d'une
# page en millimètres, table officielle KDP.
PAPIERS = {
    "creme": {"nom": "Crème", "epaisseur": 0.0635, "pages_max": 776},
    "blanc": {"nom": "Blanc", "epaisseur": 0.0572, "pages_max": 828},
}
PAPIER_DEFAUT = "creme"
PAGES_MIN = 24

FOND_PERDU = 3.175          # 0,125 pouce, sur les bords extérieurs de la couverture
MARGE_SECURITE_COUV = 6.35  # texte important à au moins 0,25 pouce du bord fini
MARGE_TRANCHE = 1.6         # 0,0625 pouce de chaque côté du texte de tranche
PAGES_MIN_TEXTE_TRANCHE = 80  # KDP refuse le texte de tranche en dessous
CODE_BARRES = (50.8, 30.5)  # pavé réservé par KDP en bas à droite de la 4e (mm)
CODE_BARRES_GARDE = 6.35    # distance du pavé aux bords de coupe

EBOOK_PX = (1600, 2560)     # couverture ebook recommandée par KDP (largeur, hauteur)

# Gouttière minimale exigée par KDP selon la pagination (pages max incluses, mm).
GOUTTIERE_KDP = [
    (150, 9.6),
    (300, 12.7),
    (500, 15.9),
    (700, 19.1),
    (828, 22.3),
]
MARGE_EXTERIEURE_KDP = 6.4  # haut, bas, extérieur, sans fond perdu

# Marges réellement appliquées : confortables, au-dessus des minima KDP.
MARGE_HAUTE = 18.0
MARGE_BASSE = 20.0
MARGE_EXTERIEURE = 14.0
SUPPLEMENT_GOUTTIERE = 7.0  # ajouté au minimum KDP pour que le texte ne file pas dans la reliure


def gouttiere_kdp(pages):
    """Gouttière minimale KDP pour ce nombre de pages."""
    for plafond, marge in GOUTTIERE_KDP:
        if pages <= plafond:
            return marge
    return GOUTTIERE_KDP[-1][1]


def gouttiere_appliquee(pages):
    """Gouttière que le moteur applique : le minimum KDP plus une réserve, jamais moins de 17 mm."""
    return max(17.0, gouttiere_kdp(pages) + SUPPLEMENT_GOUTTIERE)


def fr(nombre, decimales=1):
    """12.7 -> « 12,7 » : les nombres affichés à l'auteur suivent l'usage français."""
    return f"{nombre:.{decimales}f}".replace(".", ",")


def mm_en_px(mm, dpi=DPI):
    return int(round(mm / MM_PAR_POUCE * dpi))


def dpi_effectif(px, mm):
    """Résolution obtenue quand `px` pixels s'impriment sur `mm` millimètres."""
    if mm <= 0:
        return 0
    return px / (mm / MM_PAR_POUCE)


def largeur_texte(format_, pages=200):
    f = FORMATS[format_]
    return f["largeur"] - gouttiere_appliquee(pages) - MARGE_EXTERIEURE


def hauteur_texte(format_):
    return FORMATS[format_]["hauteur"] - MARGE_HAUTE - MARGE_BASSE


# Tailles d'illustration proposées dans le texte : part de la largeur du texte.
TAILLES_IMAGE = {
    "pleine": {"nom": "Pleine largeur", "part": 1.0},
    "demi": {"nom": "Demi-largeur", "part": 0.5},
    "page": {"nom": "Page entière", "part": None},  # occupe tout le bloc de texte, seule sur sa page
}


def tranche(pages, papier):
    return pages * PAPIERS[papier]["epaisseur"]


def planche_couverture(format_, pages, papier):
    """Dimensions de la planche de couverture (4e + tranche + 1re, fond perdu compris)."""
    f = FORMATS[format_]
    t = tranche(pages, papier)
    largeur = FOND_PERDU + f["largeur"] + t + f["largeur"] + FOND_PERDU
    hauteur = FOND_PERDU + f["hauteur"] + FOND_PERDU
    return {
        "tranche_mm": t,
        "largeur_mm": largeur,
        "hauteur_mm": hauteur,
        "largeur_px": mm_en_px(largeur),
        "hauteur_px": mm_en_px(hauteur),
        # L'image de 1re seule, fond perdu compris (haut, bas, extérieur).
        "premiere_mm": (f["largeur"] + FOND_PERDU, hauteur),
        "premiere_px": (mm_en_px(f["largeur"] + FOND_PERDU), mm_en_px(hauteur)),
        "texte_tranche": pages >= PAGES_MIN_TEXTE_TRANCHE,
    }


def tailles_images(format_, pages=200):
    """Pixels minimaux de chaque taille d'illustration intérieure, à 300 dpi."""
    lt = largeur_texte(format_, pages)
    ht = hauteur_texte(format_)
    f = FORMATS[format_]
    return {
        "pleine": {"largeur_mm": lt, "largeur_px": mm_en_px(lt)},
        "demi": {"largeur_mm": lt / 2, "largeur_px": mm_en_px(lt / 2)},
        "page": {"largeur_mm": lt, "hauteur_mm": ht,
                 "largeur_px": mm_en_px(lt), "hauteur_px": mm_en_px(ht)},
        "page_finie_px": (mm_en_px(f["largeur"]), mm_en_px(f["hauteur"])),
    }


def resume(format_=FORMAT_DEFAUT, papier=PAPIER_DEFAUT, pages=200):
    """Tout ce que le guide affiche pour un livre donné."""
    f = FORMATS[format_]
    return {
        "format": format_,
        "format_nom": f["nom"],
        "page_mm": (f["largeur"], f["hauteur"]),
        "papier": papier,
        "papier_nom": PAPIERS[papier]["nom"],
        "pages": pages,
        "pages_min": PAGES_MIN,
        "pages_max": PAPIERS[papier]["pages_max"],
        "gouttiere_kdp": gouttiere_kdp(pages),
        "gouttiere_appliquee": gouttiere_appliquee(pages),
        "marge_exterieure": MARGE_EXTERIEURE,
        "marge_haute": MARGE_HAUTE,
        "marge_basse": MARGE_BASSE,
        "marge_exterieure_kdp": MARGE_EXTERIEURE_KDP,
        "gouttieres_kdp": GOUTTIERE_KDP,
        "images": tailles_images(format_, pages),
        "couverture": planche_couverture(format_, pages, papier),
        "code_barres_mm": CODE_BARRES,
        "fond_perdu_mm": FOND_PERDU,
        "marge_securite_couv_mm": MARGE_SECURITE_COUV,
        "ebook_px": EBOOK_PX,
        "dpi": DPI,
    }
