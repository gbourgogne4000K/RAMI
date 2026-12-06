# -*- coding: utf-8 -*-
"""Composition du PDF intérieur KDP (manuscrit), 6×9 ou 170×244, noir et blanc.

Le moteur compose lui-même ses lignes au lieu de confier les paragraphes à
`multi_cell` de fpdf2, pour trois raisons qui se voient à l'impression :

  - veuves et orphelines : une ligne seule en bas ou en haut de page est
    repoussée, ce que `multi_cell` ne sait pas faire ;
  - italique et gras au milieu d'une ligne justifiée ;
  - césure (pyphen), sans laquelle une colonne de 6 pouces justifiée se
    troue de grands blancs.

Le livre se compose en plusieurs passes : la gouttière dépend du nombre de
pages (règle KDP) et le sommaire des numéros de page ; on recompose jusqu'à ce
que les deux ne bougent plus.
"""
import hashlib
import os

from fpdf import FPDF
from PIL import Image

from . import gabarits as G
from .texte import blocs as lire_blocs, segments_styles

try:
    import pyphen
except ImportError:  # la césure est un confort, pas une condition
    pyphen = None

POLICES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "polices")
NBSP = " "
FINE = " "
PT = 0.3528  # millimètres par point

LIBELLES = {
    "fr": {
        "sommaire": "Table des matières",
        "droits": "Tous droits réservés.",
        "loi": ("Toute représentation ou reproduction intégrale ou partielle faite sans le "
                "consentement de l’auteur est illicite (Code de la propriété intellectuelle, "
                "art. L.122-4)."),
        "a_propos": "À propos de l’auteur",
        "du_meme": "Du même auteur",
        "image_absente": "Image introuvable",
    },
    "en": {
        "sommaire": "Contents",
        "droits": "All rights reserved.",
        "loi": ("No part of this book may be reproduced in any form without written "
                "permission from the author, except for brief quotations in a review."),
        "a_propos": "About the author",
        "du_meme": "Also by the author",
        "image_absente": "Missing image",
    },
}


class PDFLivre(FPDF):
    """FPDF qui sait dessiner folio et titre courant selon le type de page."""

    def __init__(self, compositeur, largeur, hauteur):
        super().__init__(unit="mm", format=(largeur, hauteur))
        self.c = compositeur
        self.types_pages = {}

    def footer(self):
        self.c.dessiner_pied(self.page_no(), self.types_pages.get(self.page_no(), "corps"))


class Compositeur:
    def __init__(self, livre, dossier_livre, gouttiere, numeros_sommaire=None, cache=None):
        self.livre = livre
        self.dossier = dossier_livre
        self.format = livre.get("format", G.FORMAT_DEFAUT)
        f = G.FORMATS[self.format]
        self.W, self.H = f["largeur"], f["hauteur"]
        self.langue = livre.get("langue", "fr")
        self.L = LIBELLES.get(self.langue, LIBELLES["fr"])
        opts = livre.get("options", {}) or {}
        self.taille = float(opts.get("taille_corps") or (11.0 if self.format == "6x9" else 11.5))
        self.interligne = float(opts.get("interligne") or 1.38)
        self.lh = self.taille * PT * self.interligne
        self.retrait = 5.0
        self.chapitre_recto = opts.get("chapitre_recto", True)
        self.titres_courants = opts.get("titres_courants", True)
        self.sommaire = opts.get("sommaire", "debut")
        self.cesure = opts.get("cesure", True) and pyphen is not None
        self.gouttiere = gouttiere
        self.ext = G.MARGE_EXTERIEURE
        self.haut = G.MARGE_HAUTE
        self.bas = G.MARGE_BASSE
        self.largeur = self.W - self.gouttiere - self.ext
        self.y_max = self.H - self.bas
        self.numeros_sommaire = numeros_sommaire or {}
        self.cache = cache or os.path.join(dossier_livre, ".cache")
        self.mesures = {}
        self.chapitres = []      # (clé, libellé, page)
        self.images = []         # rapport par image
        self.alertes = []
        self.ouvertures = set()  # pages qui ouvrent un chapitre : pas de titre courant
        self.flottantes = []     # images repoussées en haut de la page suivante
        self.k_inter = 0         # compteur des intertitres (clés du sommaire détaillé)
        self.sommaire_detail = (livre.get("options") or {}).get("sommaire_detail", "chapitres")
        self.dico = None
        if self.cesure:
            try:
                self.dico = pyphen.Pyphen(lang="fr_FR" if self.langue == "fr" else "en_US")
            except Exception:
                self.dico = None
        self.pdf = PDFLivre(self, self.W, self.H)
        self.pdf.set_auto_page_break(False)
        self.pdf.set_margins(0, 0, 0)
        self.pdf.set_title(livre.get("titre", ""))
        self.pdf.set_author(livre.get("auteur", ""))
        self.pdf.set_creator("RAMI")
        p = POLICES
        self.pdf.add_font("Garamond", "", os.path.join(p, "EBGaramond-Regular.ttf"))
        self.pdf.add_font("Garamond", "I", os.path.join(p, "EBGaramond-Italic.ttf"))
        self.pdf.add_font("Garamond", "B", os.path.join(p, "EBGaramond-SemiBold.ttf"))
        self.pdf.add_font("Garamond", "BI", os.path.join(p, "EBGaramond-Italic.ttf"))
        self.pdf.add_font("GaramondM", "", os.path.join(p, "EBGaramond-Medium.ttf"))
        self.y = self.haut

    # --- Pages ----------------------------------------------------------------

    @property
    def page(self):
        return self.pdf.page_no()

    def x0(self, page=None):
        page = page or self.page
        return self.gouttiere if page % 2 == 1 else self.ext

    def nouvelle_page(self, type_page="corps"):
        self.pdf.add_page()
        self.pdf.types_pages[self.page] = type_page
        self.y = self.haut

    def saut_flux(self):
        """Page suivante dans le cours du texte : les images en attente s'y posent en haut."""
        self.nouvelle_page("corps")
        while self.flottantes:
            spec = self.flottantes.pop(0)
            if spec["taille"] == "page":
                if not self.page_vierge():
                    self.flottantes.insert(0, spec)
                    self.nouvelle_page("corps")
                    continue
                self.y = self.haut + (self.y_max - self.haut - spec["haut"] - spec["h_leg"]) / 2
                self.ouvertures.add(self.page)  # pas de titre courant sur une planche pleine page
                self.poser_image(spec)
                self.nouvelle_page("corps")
                continue
            if self.y + spec["besoin"] > self.y_max and not self.page_vierge():
                self.flottantes.insert(0, spec)
                self.nouvelle_page("corps")
                continue
            self.poser_image(spec)

    def vider_flottantes(self):
        if self.flottantes:
            self.saut_flux()

    def page_vierge(self):
        return self.y <= self.haut + 0.01

    def aller_recto(self):
        """Ouvre une page de droite (impaire), en laissant une page blanche si besoin."""
        self.vider_flottantes()
        self.nouvelle_page("corps")
        if self.page % 2 == 0:
            self.pdf.types_pages[self.page] = "vide"
            self.nouvelle_page("corps")

    def dessiner_pied(self, numero, type_page):
        if type_page != "corps":
            return
        pdf = self.pdf
        pdf.set_text_color(0)
        pdf.set_font("Garamond", "", 9.5)
        folio = str(numero)
        larg = pdf.get_string_width(folio)
        x = self.x0(numero) + (self.largeur - larg) / 2
        pdf.text(x, self.H - G.MARGE_BASSE + 9.5, folio)
        if self.titres_courants and numero not in self.ouvertures:
            texte = (self.livre.get("auteur") if numero % 2 == 0 else self.livre.get("titre")) or ""
            texte = texte.upper()
            pdf.set_font("GaramondM", "", 7.5)
            pdf.set_char_spacing(0.6)
            larg = pdf.get_string_width(texte)
            if larg > self.largeur:
                texte = texte[: int(len(texte) * self.largeur / larg) - 2] + "…"
                larg = pdf.get_string_width(texte)
            pdf.text(self.x0(numero) + (self.largeur - larg) / 2, self.haut - 7, texte)
            pdf.set_char_spacing(0)

    # --- Mesure ---------------------------------------------------------------

    def police(self, style, taille, famille="Garamond"):
        self.pdf.set_font(famille, style, taille)

    def largeur_texte(self, texte, style, taille, famille="Garamond"):
        cle = (texte, style, taille, famille)
        w = self.mesures.get(cle)
        if w is None:
            self.pdf.set_font(famille, style, taille)
            w = self.pdf.get_string_width(texte.replace(FINE, NBSP))
            self.mesures[cle] = w
        return w

    def mots(self, texte, style_base=""):
        """Texte balisé -> liste de mots, chaque mot = liste de (fragment, style)."""
        mots, courant = [], []
        for morceau, style in segments_styles(texte):
            style = "".join(sorted(set(style_base + style), key="BI".index)) if (style_base or style) else ""
            parties = morceau.split(" ")
            for k, partie in enumerate(parties):
                if k > 0:
                    if courant:
                        mots.append(courant)
                    courant = []
                if partie:
                    courant.append((partie, style))
        if courant:
            mots.append(courant)
        return mots

    def largeur_mot(self, mot, taille, famille):
        return sum(self.largeur_texte(t, s, taille, famille) for t, s in mot)

    def couper_mot(self, mot, place, taille, famille):
        """Coupe un mot pour qu'il tienne dans `place` mm. Renvoie (début, fin) ou None."""
        if len(mot) != 1:
            return None
        texte, style = mot[0]
        candidats = []
        # Mots composés : coupure après le trait d'union existant, sans en ajouter.
        for i, c in enumerate(texte[:-1]):
            if c == "-" and i >= 2:
                candidats.append((texte[: i + 1], texte[i + 1:]))
        if self.dico is not None:
            # Seulement la partie alphabétique après une élision (l’arrivée -> arrivée).
            prefixe, coeur = "", texte
            if "’" in texte[:3]:
                k = texte.index("’") + 1
                prefixe, coeur = texte[:k], texte[k:]
            fin_ponct = ""
            while coeur and not coeur[-1].isalpha():
                fin_ponct = coeur[-1] + fin_ponct
                coeur = coeur[:-1]
            if len(coeur) >= 6 and coeur.isalpha():
                for pos in self.dico.positions(coeur):
                    if 2 <= pos <= len(coeur) - 3:
                        candidats.append((prefixe + coeur[:pos] + "-", coeur[pos:] + fin_ponct))
        meilleur = None
        for debut, fin in candidats:
            w = self.largeur_texte(debut, style, taille, famille)
            if w <= place and (meilleur is None or len(debut) > len(meilleur[0])):
                meilleur = (debut, fin)
        if meilleur is None:
            return None
        return [(meilleur[0], style)], [(meilleur[1], style)]

    def couper_lignes(self, mots, largeur, taille, retrait=0.0, famille="Garamond", cesure=True):
        """Coupe une liste de mots en lignes. Renvoie [(mots_de_la_ligne, est_derniere)]."""
        espace = self.largeur_texte(" ", "", taille, famille)
        lignes, ligne, w = [], [], 0.0
        place = largeur - retrait
        coupures_suivies = 0
        file = list(mots)
        while file:
            mot = file.pop(0)
            wm = self.largeur_mot(mot, taille, famille)
            besoin = wm + (espace if ligne else 0)
            if w + besoin <= place + 0.01:
                ligne.append(mot)
                w += besoin
                continue
            if not ligne:
                # Mot plus long que la ligne : on le pose tel quel.
                lignes.append((ligne + [mot], False))
                ligne, w, place = [], 0.0, largeur
                continue
            reste = place - w - espace
            coupe = None
            if cesure and coupures_suivies < 2 and reste > 6:
                coupe = self.couper_mot(mot, reste, taille, famille)
            if coupe:
                ligne.append(coupe[0])
                file.insert(0, coupe[1])
                coupures_suivies += 1
            else:
                file.insert(0, mot)
                coupures_suivies = 0
            lignes.append((ligne, False))
            ligne, w, place = [], 0.0, largeur
        if ligne:
            lignes.append((ligne, True))
        if lignes:
            lignes[-1] = (lignes[-1][0], True)
        return lignes

    def dessiner_ligne(self, mots, x, y, largeur, taille, aligne="J", derniere=False, famille="Garamond"):
        """Dessine une ligne de mots. `y` est le haut de la ligne."""
        pdf = self.pdf
        espace = self.largeur_texte(" ", "", taille, famille)
        largeurs = [self.largeur_mot(m, taille, famille) for m in mots]
        total = sum(largeurs) + espace * (len(mots) - 1)
        gap = espace
        if aligne == "J" and not derniere and len(mots) > 1:
            gap = espace + (largeur - total) / (len(mots) - 1)
            if gap > espace * 3.2:  # ligne trop creuse : on renonce à la justifier
                gap = espace
        elif aligne == "C":
            x += (largeur - total) / 2
        elif aligne == "R":
            x += largeur - total
        base = y + self.lh_pour(taille) * 0.74
        cx = x
        for mot, wm in zip(mots, largeurs):
            for t, s in mot:
                pdf.set_font(famille, s, taille)
                pdf.text(cx, base, t.replace(FINE, NBSP))
                cx += self.largeur_texte(t, s, taille, famille)
            cx += gap

    def lh_pour(self, taille):
        return taille * PT * self.interligne

    # --- Blocs ----------------------------------------------------------------

    def paragraphe(self, texte, retrait=True, taille=None, style="", marge_g=0.0, marge_d=0.0, aligne="J",
                   marque=None):
        taille = taille or self.taille
        lh = self.lh_pour(taille)
        largeur = self.largeur - marge_g - marge_d
        r = self.retrait if retrait else 0.0
        lignes = self.couper_lignes(self.mots(texte, style), largeur, taille, r)
        i = 0
        n = len(lignes)
        while i < n:
            place = int((self.y_max - self.y) / lh + 1e-6)
            reste = n - i
            if reste <= place:
                prendre = reste
            elif place <= 1:
                # orpheline : la première ligne ne reste pas seule en bas de page
                if self.page_vierge():
                    prendre = max(1, place)
                else:
                    self.saut_flux()
                    continue
            else:
                prendre = place
                if reste - prendre == 1:  # veuve : jamais une ligne seule en haut de page
                    prendre -= 1
                if prendre < 2 and i == 0 and not self.page_vierge():
                    self.saut_flux()
                    continue
            for k in range(prendre):
                mots, derniere = lignes[i + k]
                dec = r if (i + k) == 0 else 0.0
                if marque and (i + k) == 0:
                    # puce ou numéro, calé à droite juste avant le texte
                    wm = self.largeur_texte(marque, "", taille)
                    self.pdf.set_font("Garamond", "", taille)
                    self.pdf.text(self.x0() + marge_g - wm - 1.8, self.y + lh * 0.74, marque)
                self.dessiner_ligne(mots, self.x0() + marge_g + dec, self.y, largeur - dec, taille,
                                    aligne=aligne, derniere=derniere)
                self.y += lh
            i += prendre
            if i < n:
                self.saut_flux()

    def texte_centre(self, texte, taille, style="", famille="Garamond", interligne=None, largeur=None):
        """Bloc centré, renvoie la hauteur dessinée."""
        largeur = largeur or self.largeur
        lh = taille * PT * (interligne or 1.25)
        lignes = self.couper_lignes(self.mots(texte, style), largeur, taille, famille=famille)
        for mots, _ in lignes:
            ancien = self.interligne
            self.interligne = interligne or 1.25
            self.dessiner_ligne(mots, self.x0() + (self.W - self.gouttiere - self.ext - largeur) / 2,
                                self.y, largeur, taille, aligne="C", famille=famille)
            self.interligne = ancien
            self.y += lh
        return lh * len(lignes)

    def ouverture_chapitre(self, bloc, cle):
        if self.chapitre_recto:
            self.aller_recto()
        else:
            self.nouvelle_page()
        self.ouvertures.add(self.page)
        self.y = self.haut + (self.y_max - self.haut) * 0.22
        if bloc["etiquette"]:
            self.pdf.set_char_spacing(1.2)
            self.texte_centre(bloc["etiquette"].upper(), 9.5, famille="GaramondM")
            self.pdf.set_char_spacing(0)
            self.y += 3
        self.texte_centre(bloc["titre"], 19 if self.format == "6x9" else 21, famille="GaramondM", interligne=1.2)
        self.y += 5
        self.pdf.set_draw_color(0)
        self.pdf.set_line_width(0.25)
        milieu = self.x0() + self.largeur / 2
        self.pdf.line(milieu - 7, self.y, milieu + 7, self.y)
        self.y += 12
        libelle = " : ".join(x for x in (bloc["etiquette"], bloc["titre"]) if x) if self.langue == "fr" \
            else ": ".join(x for x in (bloc["etiquette"], bloc["titre"]) if x)
        self.chapitres.append({"cle": cle, "libelle": libelle, "page": self.page, "type": "chapitre",
                               "ligne": bloc["ligne"]})

    def page_partie(self, bloc, cle):
        self.aller_recto()
        self.pdf.types_pages[self.page] = "partie"
        self.y = self.haut + (self.y_max - self.haut) * 0.36
        titre = bloc["titre"]
        etiquette = ""
        for sep in ("|", " : ", ": "):
            if sep in titre:
                etiquette, titre = [t.strip() for t in titre.split(sep, 1)]
                break
        if etiquette:
            self.pdf.set_char_spacing(1.4)
            self.texte_centre(etiquette.upper(), 11, famille="GaramondM")
            self.pdf.set_char_spacing(0)
            self.y += 4
        self.texte_centre(titre, 22, famille="GaramondM", interligne=1.2)
        self.chapitres.append({"cle": cle, "libelle": bloc["titre"], "page": self.page, "type": "partie",
                               "ligne": bloc["ligne"]})
        # verso blanc : le chapitre suivant ouvrira sur une page de droite
        self.nouvelle_page("vide")

    def intertitre(self, bloc):
        besoin = self.lh * 4.5
        if self.y + besoin > self.y_max and not self.page_vierge():
            self.saut_flux()
        if not self.page_vierge():
            self.y += self.lh
        # Niveau 2 : gras, un point plus grand ; niveau 3 : italique, taille du texte.
        niveau3 = bloc.get("niveau", 2) == 3
        if not niveau3:
            self.chapitres.append({"cle": f"intertitre-{self.k_inter}", "libelle": bloc["titre"],
                                   "page": self.page, "type": "intertitre", "ligne": bloc["ligne"]})
            self.k_inter += 1
        taille = self.taille if niveau3 else self.taille + 1
        mots = self.mots(bloc["titre"], "I" if niveau3 else "B")
        for ligne, _ in self.couper_lignes(mots, self.largeur, taille):
            self.dessiner_ligne(ligne, self.x0(), self.y, self.largeur, taille, aligne="L")
            self.y += self.lh_pour(taille)
        self.y += self.lh * 0.4

    def liste(self, bloc):
        """Liste à puces ou numérotée : marque dans la marge, texte en retrait suspendu."""
        if not self.page_vierge():
            self.y += self.lh * 0.3
        for it in bloc["items"]:
            retrait = 6.0 * it["niveau"]
            marque = f"{it['numero']}." if it["numero"] else ("•" if it["niveau"] == 1 else "–")
            self.paragraphe(it["texte"], retrait=False, marge_g=retrait, aligne="J", marque=marque)
        self.y += self.lh * 0.3

    def tableau(self, bloc):
        """Tableau simple, texte aligné à gauche, jamais un mot coupé dans une cellule.

        Largeur minimale d'une colonne = son mot le plus long + les marges de la
        cellule ; le reste se répartit selon la longueur du contenu. Si même les
        minima ne tiennent pas, on réduit la taille ; en dessous de 8 pt, on
        signale un tableau trop large plutôt que de couper des mots.
        """
        rangs = bloc["rangs"]
        ncol = len(rangs[0])
        pad = 1.6
        taille = self.taille - 1.5
        while True:
            minima = []
            poids = []
            for c in range(ncol):
                mots_col = [w for r in rangs for w in self.mots(r[c], "B" if (bloc["entete"] and r is rangs[0]) else "")]
                plus_long = max((self.largeur_mot(w, taille, "Garamond") for w in mots_col), default=4)
                minima.append(plus_long + 2 * pad + 0.5)
                poids.append(max(1.0, sum(len(r[c]) for r in rangs)))
            if sum(minima) <= self.largeur or taille <= 8:
                break
            taille -= 0.5
        if sum(minima) > self.largeur:
            self.alertes.append({"niveau": "rouge", "ligne": bloc["ligne"],
                                 "message": f"Tableau trop large ({ncol} colonnes) : des mots ne tiennent pas "
                                            "dans leur colonne. Réduisez le nombre de colonnes."})
        reste = max(0.0, self.largeur - sum(minima))
        total = sum(poids)
        larg = [m + reste * p / total for m, p in zip(minima, poids)]
        lh = self.lh_pour(taille) * 0.95
        if not self.page_vierge():
            self.y += self.lh * 0.5

        def rang_cellules(r, gras):
            return [self.couper_lignes(self.mots(r[c], "B" if gras else ""), larg[c] - 2 * pad, taille,
                                       cesure=False) for c in range(ncol)]

        def dessiner_rang(r, gras):
            cell = rang_cellules(r, gras)
            h = max(len(x) for x in cell) * lh + 2 * pad
            if self.y + h > self.y_max and not self.page_vierge():
                self.saut_flux()
                if bloc["entete"] and r is not rangs[0]:
                    dessiner_rang(rangs[0], True)  # l'en-tête se répète en haut de page
            x = self.x0()
            if gras:
                self.pdf.set_fill_color(235)
                self.pdf.rect(x, self.y, sum(larg), h, style="F")
            self.pdf.set_draw_color(120)
            self.pdf.set_line_width(0.2)
            for c in range(ncol):
                yy = self.y + pad
                for mots, _ in cell[c]:
                    self.dessiner_ligne(mots, x + pad, yy, larg[c] - 2 * pad, taille, aligne="L")
                    yy += lh
                self.pdf.rect(x, self.y, larg[c], h)
                x += larg[c]
            self.y += h

        for k, r in enumerate(rangs):
            dessiner_rang(r, bloc["entete"] and k == 0)
        self.y += self.lh * 0.6

    def scene(self):
        if self.y + self.lh * 3 > self.y_max:
            self.saut_flux()
        if not self.page_vierge():
            self.y += self.lh * 0.5
        self.texte_centre("*   *   *", self.taille)
        self.y += self.lh * 0.5

    def citation(self, bloc):
        if not self.page_vierge():
            self.y += self.lh * 0.5
        taille = self.taille - 1
        for ligne in bloc["lignes"]:
            self.paragraphe(ligne, retrait=False, taille=taille, style="I", marge_g=8, marge_d=8)
        self.y += self.lh * 0.5

    def preparer_image(self, fichier):
        """Ouvre l'image, la passe en niveaux de gris (intérieur N&B), la met en cache."""
        chemin = os.path.join(self.dossier, "images", fichier)
        if not os.path.isfile(chemin):
            return None
        stat = os.stat(chemin)
        empreinte = hashlib.sha1(f"{chemin}|{stat.st_mtime}|{stat.st_size}".encode()).hexdigest()[:16]
        os.makedirs(self.cache, exist_ok=True)
        sortie = os.path.join(self.cache, f"gris_{empreinte}.jpg")
        with Image.open(chemin) as img:
            px = img.size
            if not os.path.isfile(sortie):
                if img.mode in ("RGBA", "LA", "P"):
                    img = img.convert("RGBA")
                    fond = Image.new("RGBA", img.size, (255, 255, 255, 255))
                    fond.alpha_composite(img)
                    img = fond
                gris = img.convert("L")
                gris.save(sortie, "JPEG", quality=92, dpi=(300, 300))
        return sortie, px

    def image(self, bloc):
        """Prépare l'illustration, puis la pose ici ou en haut de la page suivante."""
        prep = self.preparer_image(bloc["fichier"])
        taille_leg = self.taille - 1.5
        lh_leg = self.lh_pour(taille_leg)
        leg_lignes = []
        if bloc["legende"]:
            leg_lignes = self.couper_lignes(self.mots(bloc["legende"], "I"), self.largeur * 0.9, taille_leg)
        h_leg = (len(leg_lignes) * lh_leg + 2.5) if leg_lignes else 0
        hauteur_bloc = self.y_max - self.haut
        if prep is None:
            self.alertes.append({"niveau": "rouge", "ligne": bloc["ligne"],
                                 "message": f"{self.L['image_absente']} : {bloc['fichier']}"})
            self.images.append({"fichier": bloc["fichier"], "absente": True, "ligne": bloc["ligne"]})
            larg, haut = self.largeur * 0.6, 30.0
            chemin = None
        else:
            chemin, px = prep
            ratio = px[1] / px[0]
            if bloc["taille"] == "page":
                larg = self.largeur
                haut = larg * ratio
                if haut > hauteur_bloc - h_leg:
                    haut = hauteur_bloc - h_leg
                    larg = haut / ratio
            else:
                larg = self.largeur * (0.5 if bloc["taille"] == "demi" else 1.0)
                haut = larg * ratio
                limite = hauteur_bloc - h_leg - 4
                if haut > limite:
                    haut = limite
                    larg = haut / ratio
            dpi = G.dpi_effectif(px[0], larg)
            self.images.append({"fichier": bloc["fichier"], "taille": bloc["taille"], "px": px,
                                "largeur_mm": round(larg, 1), "hauteur_mm": round(haut, 1),
                                "dpi": round(dpi), "ligne": bloc["ligne"]})
            if dpi < 200:
                self.alertes.append({"niveau": "rouge", "ligne": bloc["ligne"],
                                     "message": f"{bloc['fichier']} : {round(dpi)} dpi à l'impression, "
                                                f"floue. Il faut au moins {G.mm_en_px(larg)} px de large."})
            elif dpi < 290:
                self.alertes.append({"niveau": "orange", "ligne": bloc["ligne"],
                                     "message": f"{bloc['fichier']} : {round(dpi)} dpi, un peu juste "
                                                f"(idéal : {G.mm_en_px(larg)} px de large)."})
        spec = {"chemin": chemin, "fichier": bloc["fichier"], "larg": larg, "haut": haut,
                "leg": leg_lignes, "taille_leg": taille_leg, "lh_leg": lh_leg, "h_leg": h_leg,
                "taille": bloc["taille"], "besoin": haut + h_leg + self.lh * 0.6}
        if bloc["taille"] == "page":
            if not self.page_vierge():
                # Le texte remplit la page en cours ; l'image prendra la suivante entière.
                self.flottantes.append(spec)
                return False
            self.y = self.haut + (hauteur_bloc - haut - h_leg) / 2
            self.ouvertures.add(self.page)
            self.poser_image(spec)
            self.nouvelle_page()
            return True
        if self.y + spec["besoin"] + (self.lh * 0.6 if not self.page_vierge() else 0) > self.y_max \
                and not self.page_vierge():
            # Ne tient pas : le texte continue, l'image ouvrira la page suivante.
            self.flottantes.append(spec)
            return False
        if not self.page_vierge():
            self.y += self.lh * 0.6
        self.poser_image(spec)
        return True

    def poser_image(self, spec):
        larg, haut = spec["larg"], spec["haut"]
        x = self.x0() + (self.largeur - larg) / 2
        if spec["chemin"]:
            self.pdf.image(spec["chemin"], x=x, y=self.y, w=larg, h=haut)
        else:
            self.pdf.set_draw_color(120)
            self.pdf.set_fill_color(230)
            self.pdf.rect(x, self.y, larg, haut, style="DF")
            self.pdf.set_font("Garamond", "I", 9)
            self.pdf.set_text_color(60)
            msg = f"{self.L['image_absente']} : {spec['fichier']}"
            self.pdf.text(x + 3, self.y + haut / 2, msg[:60])
            self.pdf.set_text_color(0)
        self.y += haut
        if spec["leg"]:
            self.y += 2.5
            for mots, _ in spec["leg"]:
                self.dessiner_ligne(mots, self.x0() + self.largeur * 0.05, self.y, self.largeur * 0.9,
                                    spec["taille_leg"], aligne="C")
                self.y += spec["lh_leg"]
        if spec["taille"] != "page":
            self.y += self.lh * 0.6

    # --- Pages liminaires et finales -------------------------------------------

    def page_titre(self):
        L = self.livre
        self.nouvelle_page("liminaire")
        self.y = self.haut + (self.y_max - self.haut) * 0.26
        self.texte_centre(L.get("titre") or "Sans titre", 24 if self.format == "6x9" else 26,
                          famille="GaramondM", interligne=1.15)
        if L.get("sous_titre"):
            self.y += 5
            self.texte_centre(L["sous_titre"], 13, style="I", interligne=1.25)
        self.y = self.haut + (self.y_max - self.haut) * 0.62
        if L.get("auteur"):
            self.pdf.set_char_spacing(0.8)
            self.texte_centre(L["auteur"].upper(), 12, famille="GaramondM")
            self.pdf.set_char_spacing(0)

    def page_droits(self):
        L = self.livre
        self.nouvelle_page("liminaire")
        lignes = []
        annee = str(L.get("annee") or "")
        lignes.append(f"© {annee} {L.get('auteur', '')}".strip())
        lignes.append(self.L["droits"])
        if L.get("isbn"):
            lignes.append(f"ISBN : {L['isbn']}" if self.langue == "fr" else f"ISBN: {L['isbn']}")
        for m in (L.get("mentions") or "").splitlines():
            if m.strip():
                lignes.append(m.strip())
        lignes.append("")
        lignes.append(self.L["loi"])
        taille = 8.5
        lh = taille * PT * 1.35
        coupees = []
        for l in lignes:
            if not l:
                coupees.append(None)
                continue
            coupees.extend(self.couper_lignes(self.mots(l), self.largeur, taille))
        self.y = self.y_max - lh * len(coupees)
        ancien = self.interligne
        self.interligne = 1.35
        for item in coupees:
            if item is None:
                self.y += lh
                continue
            mots, _ = item
            self.dessiner_ligne(mots, self.x0(), self.y, self.largeur, taille, aligne="L")
            self.y += lh
        self.interligne = ancien

    def page_dedicace(self):
        texte = (self.livre.get("dedicace") or "").strip()
        if not texte:
            return
        self.aller_recto()
        self.pdf.types_pages[self.page] = "liminaire"
        self.y = self.haut + (self.y_max - self.haut) * 0.3
        for l in texte.splitlines():
            if l.strip():
                self.texte_centre(l.strip(), 11.5, style="I", interligne=1.4, largeur=self.largeur * 0.8)

    def page_sommaire(self):
        entrees = [b for b in self.blocs if b["type"] in ("chapitre", "partie")]
        if self.sommaire == "aucun" or len(entrees) < 2:
            return
        if self.sommaire_detail == "intertitres":
            entrees = [b for b in self.blocs if b["type"] in ("chapitre", "partie")
                       or (b["type"] == "intertitre" and b.get("niveau", 2) == 2)]
        self.aller_recto()
        self.pdf.types_pages[self.page] = "liminaire"
        self.y = self.haut + 14
        self.texte_centre(self.L["sommaire"], 16, famille="GaramondM")
        self.y += 8
        taille = self.taille - 0.5
        lh = self.lh_pour(taille) * 1.15
        k_toc = k_int = 0
        for b in entrees:
            if b["type"] == "intertitre":
                cle = f"intertitre-{k_int}"
                k_int += 1
            else:
                cle = f"{b['type']}-{k_toc}"
                k_toc += 1
            if self.y + lh > self.y_max:
                self.nouvelle_page("liminaire")
                self.y = self.haut + 6
            numero = str(self.numeros_sommaire.get(cle, "000"))
            retrait_toc = 0.0
            if b["type"] == "partie":
                self.y += lh * 0.4
                texte = b["titre"]
                style = "B"
            elif b["type"] == "intertitre":
                texte = b["titre"]
                style = "I"
                retrait_toc = 6.0
            else:
                texte = " : ".join(x for x in (b["etiquette"], b["titre"]) if x) if self.langue == "fr" \
                    else ": ".join(x for x in (b["etiquette"], b["titre"]) if x)
                style = ""
            wn = self.largeur_texte(numero, "", taille)
            larg_dispo = self.largeur - wn - 6 - retrait_toc
            lignes = self.couper_lignes(self.mots(texte, style), larg_dispo, taille)
            for j, (mots, _) in enumerate(lignes):
                self.dessiner_ligne(mots, self.x0() + retrait_toc, self.y, larg_dispo, taille, aligne="L")
                if j == len(lignes) - 1:
                    fin = self.x0() + retrait_toc + self.largeur_mot_liste(mots, taille) + 1.5
                    self.pdf.set_font("Garamond", "", taille)
                    debut_num = self.x0() + self.largeur - wn
                    point = self.largeur_texte(".", "", taille) + 0.9
                    xp = fin
                    while xp + point < debut_num - 1:
                        self.pdf.text(xp, self.y + lh / 1.15 * 0.74, ".")
                        xp += point
                    self.pdf.text(debut_num, self.y + lh / 1.15 * 0.74, numero)
                self.y += lh

    def largeur_mot_liste(self, mots, taille):
        espace = self.largeur_texte(" ", "", taille)
        return sum(self.largeur_mot(m, taille, "Garamond") for m in mots) + espace * (len(mots) - 1)

    def pages_finales(self):
        bio = (self.livre.get("bio") or "").strip()
        autres = (self.livre.get("autres_titres") or "").strip()
        if autres:
            self.aller_recto()
            self.ouvertures.add(self.page)
            self.y = self.haut + 20
            self.texte_centre(self.L["du_meme"], 15, famille="GaramondM")
            self.y += 8
            for l in autres.splitlines():
                if l.strip():
                    self.texte_centre(l.strip(), self.taille, style="I")
                    self.y += 1.5
        if bio:
            self.aller_recto()
            self.ouvertures.add(self.page)
            self.y = self.haut + 20
            self.texte_centre(self.L["a_propos"], 15, famille="GaramondM")
            self.y += 8
            photo = self.livre.get("photo_auteur")
            if photo and os.path.isfile(photo):
                # portrait en niveaux de gris (intérieur N&B), 32 mm de large au plus
                with Image.open(photo) as img:
                    gris = img.convert("L")
                    os.makedirs(self.cache, exist_ok=True)
                    tmp = os.path.join(self.cache, "photo_auteur_gris.jpg")
                    gris.save(tmp, "JPEG", quality=92)
                    w, h = gris.size
                larg = 32.0
                haut = larg * h / w
                if haut > 42:
                    haut, larg = 42.0, 42.0 * w / h
                self.pdf.image(tmp, x=self.x0() + (self.largeur - larg) / 2, y=self.y, w=larg, h=haut)
                self.y += haut + 8
            premier = True
            for l in bio.splitlines():
                if l.strip():
                    self.paragraphe(l.strip(), retrait=not premier)
                    premier = False
            if self.livre.get("site_auteur"):
                self.y += self.lh
                self.texte_centre(self.livre["site_auteur"], self.taille - 0.5, style="I")

    # --- Ensemble --------------------------------------------------------------

    def composer(self, texte):
        self.blocs = lire_blocs(texte, tirets=(self.livre.get("options") or {}).get("tirets", "auto"))
        self.page_titre()
        self.page_droits()
        self.page_dedicace()
        if self.sommaire == "debut":
            self.page_sommaire()
        apres_titre = True
        compteur = {"chapitre": 0, "partie": 0}
        k_toc = 0
        premier_corps = True
        for b in self.blocs:
            t = b["type"]
            if t in ("chapitre", "partie"):
                cle = f"{t}-{k_toc}"
                k_toc += 1
                compteur[t] += 1
                if t == "chapitre":
                    self.ouverture_chapitre(b, cle)
                else:
                    self.page_partie(b, cle)
                apres_titre = True
                premier_corps = False
                continue
            if premier_corps:
                # Texte sans aucun chapitre au début : il commence sur une page de droite.
                self.aller_recto()
                premier_corps = False
            if t == "paragraphe":
                # Une réplique de dialogue garde toujours son retrait, même en tête de scène.
                self.paragraphe(b["texte"], retrait=b.get("dialogue") or not apres_titre)
                apres_titre = False
            elif t == "intertitre":
                self.intertitre(b)
                apres_titre = True
            elif t == "scene":
                self.scene()
                apres_titre = True
            elif t == "liste":
                self.liste(b)
                apres_titre = True
            elif t == "tableau":
                self.tableau(b)
                apres_titre = True
            elif t == "citation":
                self.citation(b)
                apres_titre = True
            elif t == "image":
                # Une image repoussée à la page suivante ne coupe pas le fil du texte.
                if self.image(b):
                    apres_titre = True
            elif t == "saut_page":
                if not self.page_vierge():
                    self.saut_flux()
                apres_titre = True
        self.vider_flottantes()
        if self.sommaire == "fin":
            self.page_sommaire()
        self.pages_finales()
        # Nombre de pages pair : la dernière feuille a deux faces.
        if self.page % 2 == 1:
            self.nouvelle_page("vide")
        return self


def composer(livre, texte, dossier_livre, sortie_pdf):
    """Compose le manuscrit, en passes successives jusqu'à pagination stable.

    Renvoie le rapport : pages, gouttière, chapitres (avec page), images (dpi),
    alertes.
    """
    mots = len(texte.split())
    pages_estimees = max(G.PAGES_MIN, int(mots / 280) + 12)
    gouttiere = G.gouttiere_appliquee(pages_estimees)
    numeros = {}
    c = None
    for _ in range(5):
        c = Compositeur(livre, dossier_livre, gouttiere, numeros_sommaire=numeros).composer(texte)
        pages = c.page
        nouveaux = {ch["cle"]: ch["page"] for ch in c.chapitres}
        bonne_gouttiere = G.gouttiere_appliquee(pages)
        if nouveaux == numeros and bonne_gouttiere == gouttiere:
            break
        numeros = nouveaux
        gouttiere = bonne_gouttiere
    os.makedirs(os.path.dirname(sortie_pdf), exist_ok=True)
    c.pdf.output(sortie_pdf)
    return {
        "pages": c.page,
        "gouttiere": c.gouttiere,
        "gouttiere_kdp": G.gouttiere_kdp(c.page),
        "chapitres": c.chapitres,
        "images": c.images,
        "alertes": c.alertes,
        "format": c.format,
        "fichier": sortie_pdf,
    }
