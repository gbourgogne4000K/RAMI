# -*- coding: utf-8 -*-
"""Fonctions bonus par DeepSeek, seulement si une clé est enregistrée.

L'outil marche entièrement sans IA. Avec une clé DeepSeek (Réglages), quatre
boutons apparaissent : relecture d'un chapitre, proposition de 4e de
couverture, description Amazon, mots-clés KDP. Rien ne part sans un clic de
l'auteur, et rien n'est appliqué au livre sans sa validation : l'IA propose,
l'auteur choisit.

Appel HTTP direct (urllib), pour ne dépendre d'aucune bibliothèque de plus.
"""
import json
import os
import urllib.error
import urllib.request

from . import livres as B

# RAMI_DEEPSEEK_URL : seulement pour les essais (faux serveur local), jamais chez l'auteur.
URL = os.environ.get("RAMI_DEEPSEEK_URL") or "https://api.deepseek.com/chat/completions"
MODELE_DEFAUT = "deepseek-chat"
DELAI = 180


class ErreurIA(Exception):
    pass


def reglages():
    r = B.lire_reglages()
    return (r.get("deepseek_cle") or "").strip(), (r.get("deepseek_modele") or MODELE_DEFAUT).strip()


def active():
    return bool(reglages()[0])


def appeler(systeme, utilisateur, json_attendu=True, temperature=0.3, cle=None):
    cle_reg, modele = reglages()
    cle = cle or cle_reg
    if not cle:
        raise ErreurIA("Aucune clé DeepSeek enregistrée (onglet Réglages).")
    corps = {
        "model": modele,
        "messages": [{"role": "system", "content": systeme}, {"role": "user", "content": utilisateur}],
        "temperature": temperature,
        "stream": False,
    }
    if json_attendu:
        corps["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(URL, data=json.dumps(corps).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {cle}"})
    try:
        with urllib.request.urlopen(req, timeout=DELAI) as rep:
            donnees = json.loads(rep.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise ErreurIA("Clé DeepSeek refusée : vérifiez-la dans Réglages.") from e
        if e.code == 402:
            raise ErreurIA("Compte DeepSeek sans crédit : rechargez-le sur platform.deepseek.com.") from e
        if e.code == 429:
            raise ErreurIA("DeepSeek est saturé ou la limite est atteinte : réessayez dans une minute.") from e
        raise ErreurIA(f"DeepSeek a répondu une erreur {e.code}.") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise ErreurIA("Impossible de joindre DeepSeek : vérifiez la connexion internet.") from e
    contenu = donnees["choices"][0]["message"]["content"]
    if not json_attendu:
        return contenu
    try:
        return json.loads(contenu)
    except ValueError as e:
        raise ErreurIA("Réponse de DeepSeek illisible, réessayez.") from e


def tester(cle):
    r = appeler("Réponds en JSON.", 'Renvoie {"ok": true}.', cle=cle)
    return bool(r.get("ok"))


def _langue(langue):
    return "français" if langue == "fr" else "anglais"


def relire(texte, langue="fr"):
    """Corrections d'orthographe, de grammaire et de ponctuation, sans toucher au style."""
    systeme = (
        f"Tu es correcteur d'édition en {_langue(langue)}. Tu corriges UNIQUEMENT les fautes "
        "d'orthographe, de grammaire, d'accord, de conjugaison et de ponctuation. Tu ne réécris "
        "jamais une phrase pour le style, tu ne changes pas le vocabulaire de l'auteur, tu ne "
        "supprimes rien, tu n'ajoutes rien. Tu gardes intactes les lignes de balisage qui "
        "commencent par #, >, %%, [[ ou ***. Réponds en JSON : "
        '{"corrections": [{"avant": "extrait fautif exact (quelques mots)", '
        '"apres": "extrait corrigé", "raison": "explication courte"}]}. '
        "Si le texte est correct, renvoie une liste vide."
    )
    morceaux = []
    courant = []
    taille = 0
    for ligne in texte.splitlines():
        courant.append(ligne)
        taille += len(ligne.split())
        if taille > 1800:
            morceaux.append("\n".join(courant))
            courant, taille = [], 0
    if courant:
        morceaux.append("\n".join(courant))
    corrections = []
    for m in morceaux:
        if not m.strip():
            continue
        r = appeler(systeme, m, temperature=0.1)
        for c in r.get("corrections", []):
            if c.get("avant") and c.get("apres") is not None and c["avant"] != c["apres"] and c["avant"] in m:
                corrections.append({"avant": c["avant"], "apres": c["apres"], "raison": c.get("raison", "")})
    return corrections


def extrait(texte, mots=6000):
    """Début du livre, pour donner le ton sans tout envoyer."""
    morceau = texte.split()
    return " ".join(morceau[:mots])


def quatrieme(fiche, texte):
    langue = fiche.get("langue", "fr")
    systeme = (
        f"Tu écris des 4es de couverture de romans et d'essais en {_langue(langue)}. Une 4e fait "
        "acheter : une accroche courte et forte, puis 2 ou 3 paragraphes concrets (personnages, "
        "situation, enjeu), sans dévoiler la fin, sans superlatifs creux, sans parler de "
        "l'auteur ni de l'éditeur. 120 à 170 mots en tout. N'utilise jamais de tiret cadratin. "
        'Réponds en JSON : {"accroche": "...", "texte": "paragraphe 1\\n\\nparagraphe 2"}. '
        "Propose trois versions différentes : "
        '{"propositions": [{"accroche": "...", "texte": "..."}, ...]}.'
    )
    u = (f"Titre : {fiche.get('titre')}\nSous-titre : {fiche.get('sous_titre')}\n"
         f"Notes de l'auteur : {fiche.get('notes', '')}\n\nDébut du livre :\n{extrait(texte)}")
    return appeler(systeme, u, temperature=0.8).get("propositions", [])


def fiche_amazon(fiche, texte):
    langue = fiche.get("langue", "fr")
    systeme = (
        f"Tu prépares la fiche Amazon KDP d'un livre en {_langue(langue)}. Donne : une description "
        "de 150 à 250 mots qui fait acheter (paragraphes courts, sans dévoiler la fin, sans "
        "tiret cadratin), 7 mots-clés KDP (expressions que les lecteurs tapent dans la recherche "
        "Amazon, sans répéter le titre, sans nom d'auteur ni de marque), et 3 catégories KDP "
        "plausibles (chemin complet, par exemple « Fiction > Littérature > Contemporaine »). "
        'Réponds en JSON : {"description": "...", "mots_cles": ["..."], "categories": ["..."]}.'
    )
    u = (f"Titre : {fiche.get('titre')}\nSous-titre : {fiche.get('sous_titre')}\n"
         f"4e de couverture : {(fiche.get('couverture') or {}).get('texte_4e', '')}\n"
         f"Notes de l'auteur : {fiche.get('notes', '')}\n\nDébut du livre :\n{extrait(texte)}")
    return appeler(systeme, u, temperature=0.6)


def categories_kdp(fiche, texte):
    """Trois catégories KDP, choisies PAR DeepSeek mais SEULEMENT dans le vrai sélecteur.

    Deux temps, pour ne pas envoyer 4 600 chemins d'un coup : DeepSeek choisit d'abord
    les rubriques, puis les catégories dans les chemins de ces rubriques. Tout chemin
    proposé qui n'existe pas dans l'arbre est écarté (garde-fou contre l'invention).
    Pour un livre anglais (amazon.com), l'arbre français ne s'applique pas : DeepSeek
    propose des pistes, marquées non vérifiées.
    """
    from . import kdp
    langue = fiche.get("langue", "fr")
    resume = (f"Titre : {fiche.get('titre')}\nSous-titre : {fiche.get('sous_titre')}\n"
              f"4e de couverture : {(fiche.get('couverture') or {}).get('texte_4e', '')}\n"
              f"Description : {fiche.get('description', '')}\nNotes de l'auteur : {fiche.get('notes', '')}\n\n"
              f"Début du livre :\n{extrait(texte, 2500)}")
    if langue != "fr":
        r = appeler(
            "Tu es expert du référencement des livres sur Amazon KDP (amazon.com). Propose 3 catégories "
            "du sélecteur KDP 2024+ d'amazon.com pour ce livre : une très précise, un voisinage, un angle "
            "alternatif ; chemins complets en anglais (\"Books > … > …\"), niveau 3 ou plus. "
            'Réponds en JSON : {"categories": [{"chemin": "...", "pourquoi": "..."}]}.', resume)
        return {"verifiees": False, "categories": r.get("categories", [])[:3]}
    rubs = kdp.rubriques()
    r1 = appeler(
        "Tu classes des livres dans les rubriques d'amazon.fr. Choisis les 3 rubriques de la liste où ce "
        "livre a le plus de chances d'être trouvé par ses lecteurs (une évidente, deux voisines). Recopie "
        'les noms EXACTEMENT. Réponds en JSON : {"rubriques": ["...", "...", "..."]}.\n\nListe :\n'
        + "\n".join(rubs), resume)
    choisies = [x for x in r1.get("rubriques", []) if x in rubs][:4] or rubs[:0]
    if not choisies:
        raise ErreurIA("DeepSeek n'a pas su choisir de rubrique, réessayez.")
    candidats = [c for c in kdp.categories() if c.split(" > ")[1] in choisies and c.count(" > ") >= 2]
    r2 = appeler(
        "Tu choisis les 3 meilleures catégories KDP amazon.fr pour ce livre, UNIQUEMENT dans la liste "
        "fournie, recopiées caractère pour caractère. Règle : 1) la plus précise, là où le livre est "
        "exactement attendu (niveau 3 ou 4 si possible) ; 2) un voisinage thématique ; 3) un angle "
        "alternatif qui touche d'autres lecteurs. Pas trois sous-catégories de la même branche. "
        'Réponds en JSON : {"categories": [{"chemin": "...", "role": "précise|voisinage|angle", '
        '"pourquoi": "une phrase"}]}.\n\nListe :\n' + "\n".join(candidats), resume, temperature=0.2)
    retenues = []
    ecartees = []
    for c in r2.get("categories", []):
        chemin = (c.get("chemin") or "").strip()
        if kdp.valider_categorie(chemin) is None:
            retenues.append({"chemin": chemin, "role": c.get("role", ""), "pourquoi": c.get("pourquoi", "")})
        elif chemin:
            ecartees.append(chemin)
    return {"verifiees": True, "categories": retenues[:3], "ecartees": ecartees, "rubriques": choisies}


def traduire(texte, vers="en"):
    """Traduction fidèle d'un texte court (biographie, 4e), sans rien ajouter."""
    cible = "anglais" if vers == "en" else "français"
    r = appeler(
        f"Tu traduis en {cible} naturel et soigné, comme un traducteur d'édition. Garde le sens, le ton, "
        "les noms propres et les paragraphes ; n'ajoute ni ne retire rien ; pas de tiret cadratin. "
        'Réponds en JSON : {"traduction": "..."}.', texte, temperature=0.3)
    return r.get("traduction", "")
