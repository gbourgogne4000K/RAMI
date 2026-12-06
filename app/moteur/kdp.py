# -*- coding: utf-8 -*-
"""Formulaire KDP : catégories, champs, redevances.

Règles reprises de la méthode Allbird Press (étapes 08 et 10 bis du pipeline) :

  - trois catégories, choisies dans le sélecteur KDP 2024+ : une précise, un
    voisinage, un angle ; jamais un niveau 1 seul ;
  - un chemin n'est valable que s'il existe tel quel dans l'arbre relevé
    (`app/kdp/categories-amazon-fr.json`) : un chemin « qu'on croit connaître »
    rend le livre introuvable ;
  - pour un livre vendu d'abord hors d'amazon.fr (anglais : amazon.com), cet
    arbre ne s'applique pas : RAMI ne valide rien, l'auteur choisit dans le
    sélecteur de KDP lui-même ;
  - sept mots-clés, 50 caractères au plus chacun, sans répéter le titre.

Les seuils de prix et de redevance ont été relevés le 12/08/2026 : KDP les change
parfois, l'interface dit de les revérifier.
"""
import json
import os
import re

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FICHIER_CATEGORIES = os.path.join(ICI, "kdp", "categories-amazon-fr.json")
_CACHE = {}

MOTS_CLES_MAX = 7
MOT_CLE_LONGUEUR_MAX = 50
DESCRIPTION_MAX = 4000

# Seuil du palier 60 % en broché (en dessous : 50 %), relevé du 12/08/2026.
SEUIL_60 = {"EUR": 9.99, "USD": 9.99, "GBP": 7.99, "CAD": 13.99, "AUD": 13.99}
# TVA incluse dans le prix affiché sur les marchés européens (livres) : le calcul se fait hors taxe.
TVA_LIVRE = {"amazon.fr": 0.055, "amazon.de": 0.07, "amazon.es": 0.04, "amazon.it": 0.04,
             "amazon.co.uk": 0.0, "amazon.com": 0.0, "amazon.ca": 0.0}
DEVISE = {"amazon.fr": "EUR", "amazon.de": "EUR", "amazon.es": "EUR", "amazon.it": "EUR",
          "amazon.co.uk": "GBP", "amazon.com": "USD", "amazon.ca": "CAD"}
EBOOK_70 = (2.99, 12.99)  # fourchette du palier 70 % (sinon 35 %), relevée du 12/08/2026

# Déclaration d'IA demandée par KDP (texte, images, traduction).
IA_NIVEAUX = {
    "aucun": "Non, aucun contenu généré par IA",
    "quelques_peu": "Quelques sections, avec peu ou pas de retouches",
    "quelques_beaucoup": "Quelques sections, avec beaucoup de retouches",
    "ensemble_peu": "L'ouvrage entier, avec peu ou pas de retouches",
    "ensemble_beaucoup": "L'ouvrage entier, avec beaucoup de retouches",
}


def categories():
    if "fr" not in _CACHE:
        with open(FICHIER_CATEGORIES, encoding="utf-8") as f:
            _CACHE["fr"] = json.load(f)["chemins"]
        _CACHE["set"] = set(_CACHE["fr"])
    return _CACHE["fr"]


def valider_categorie(chemin):
    """None si le chemin est bon, sinon la raison du refus."""
    categories()
    if chemin not in _CACHE["set"]:
        return "Ce chemin n'existe pas dans le sélecteur KDP d'amazon.fr."
    if chemin.count(" > ") < 2:
        return "Trop large : une rubrique seule noie le livre. Choisissez un niveau plus précis."
    return None


def chercher(requete, limite=60):
    """Recherche plein texte, insensible aux accents et à la casse ; les plus précis d'abord."""
    import unicodedata

    def plat(t):
        return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()

    mots = [m for m in plat(requete).split() if m]
    if not mots:
        return []
    trouves = [c for c in categories() if all(m in plat(c) for m in mots) and c.count(" > ") >= 2]
    trouves.sort(key=lambda c: (-sum(plat(c.split(" > ")[-1]).count(m) for m in mots), -c.count(" > "), c))
    return trouves[:limite]


def rubriques():
    return sorted({c.split(" > ")[1] for c in categories()})


def marche_principal(langue):
    return "amazon.fr" if langue == "fr" else "amazon.com"


def controler_mots_cles(texte, titre=""):
    """Liste de mots-clés (un par ligne) -> (mots, remarques)."""
    mots = [m.strip() for m in (texte or "").splitlines() if m.strip()]
    remarques = []
    if len(mots) > MOTS_CLES_MAX:
        remarques.append(f"{len(mots)} mots-clés : KDP n'en prend que {MOTS_CLES_MAX}.")
    for m in mots:
        if len(m) > MOT_CLE_LONGUEUR_MAX:
            remarques.append(f"« {m[:30]}… » dépasse {MOT_CLE_LONGUEUR_MAX} caractères.")
        if titre and m.lower() in titre.lower():
            remarques.append(f"« {m} » répète le titre : inutile, le titre est déjà indexé.")
    return mots[:MOTS_CLES_MAX], remarques


def redevance_broche(prix_ttc, cout_impression, marche="amazon.fr"):
    """Redevance d'un broché : 60 % au-dessus du seuil, 50 % en dessous, moins l'impression."""
    devise = DEVISE.get(marche, "EUR")
    tva = TVA_LIVRE.get(marche, 0.0)
    ht = prix_ttc / (1 + tva)
    taux = 0.60 if prix_ttc >= SEUIL_60.get(devise, 9.99) else 0.50
    gain = ht * taux - cout_impression
    # Prix minimum accepté par KDP : celui où la redevance tombe à zéro, en tenant compte
    # du changement de palier au seuil (50 % en dessous, 60 % au-dessus).
    seuil = SEUIL_60.get(devise, 9.99)
    min50 = cout_impression / 0.50 * (1 + tva)
    minimum = min50 if min50 < seuil else max(seuil, cout_impression / 0.60 * (1 + tva))
    return {"devise": devise, "taux": taux, "prix_ht": round(ht, 2), "redevance": round(gain, 2),
            "prix_minimum": round(minimum + 0.005, 2), "seuil_60": SEUIL_60.get(devise, 9.99)}


def redevance_ebook(prix, marche="amazon.fr", taille_mo=1.0):
    tva = TVA_LIVRE.get(marche, 0.0)
    ht = prix / (1 + tva)
    if EBOOK_70[0] <= prix <= EBOOK_70[1]:
        # 70 % moins les frais de livraison (environ 0,12 € par Mo sur amazon.fr)
        gain = ht * 0.70 - 0.12 * taille_mo
        taux = 0.70
    else:
        gain = ht * 0.35
        taux = 0.35
    return {"taux": taux, "redevance": round(gain, 2), "fourchette_70": EBOOK_70}


def fiche_par_defaut(fiche):
    """Valeurs du formulaire KDP que l'outil peut proposer seul (l'auteur relit tout)."""
    return {
        "serie": "", "numero_serie": "", "numero_edition": "",
        "droits": "proprietaire", "adulte": False, "age_min": "", "age_max": "",
        "marche": marche_principal(fiche.get("langue", "fr")),
        "categories": [], "isbn_source": "kdp_gratuit", "finition": "mat",
        "ia_texte": "", "ia_texte_outils": "", "ia_images": "", "ia_images_outils": "",
        "ia_traduction": "aucun", "ia_traduction_outils": "",
        "date_parution": "", "prix_broche": "", "cout_impression": "", "prix_ebook": "",
        "kdp_select": False, "faits": {},
    }


def extraire_json_categories(texte):
    """Garde-fou : ne retient d'une réponse d'IA que les chemins qui existent vraiment."""
    trouves = []
    for ligne in re.split(r"[\n\"]", texte or ""):
        c = ligne.strip().strip(",").strip()
        if c.startswith("Livres > ") and valider_categorie(c) is None and c not in trouves:
            trouves.append(c)
    return trouves
