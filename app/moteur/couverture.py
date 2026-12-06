# -*- coding: utf-8 -*-
"""Couverture : planche KDP, image ebook, gabarit à dessiner, pages du PDF auteur.

Deux façons de fournir sa couverture :

  - « 1re + 4e » : une image de 1re (avec ou sans titre dessus), et une 4e
    composée par l'outil (couleur ou image de fond, accroche, texte) ;
  - « planche complète » : une seule image déjà dessinée aux dimensions du
    gabarit (4e + tranche + 1re), posée telle quelle.

Règle reprise du pipeline Allbird Press : une image ne se recadre jamais. Elle
se pose entière, centrée, et le manque se comble avec la couleur moyenne de ses
propres bords. Rien de ce que l'auteur a dessiné ne disparaît à la coupe.

Les repères (coupe, tranche, zones de sécurité, code-barres) n'apparaissent que
dans l'aperçu et le gabarit, jamais dans le PDF envoyé à KDP.
"""
import hashlib
import os
import re

from fpdf import FPDF
from PIL import Image, ImageDraw, ImageFont, ImageStat

from . import gabarits as G

POLICES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "polices")
PT = 0.3528


def hex_rgb(valeur, defaut=(29, 36, 51)):
    try:
        v = valeur.strip().lstrip("#")
        if len(v) == 3:
            v = "".join(c * 2 for c in v)
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return defaut


def balisage_fpdf(texte):
    """Balisage RAMI (*italique*, **gras**) vers celui de fpdf2 (__italique__, **gras**).

    fpdf2 lit aussi `--` comme un soulignement : on le neutralise.
    """
    texte = texte.replace("--", "–").replace("__", "_")
    return re.sub(r"(?<!\*)\*(?!\*)([^*]+?)(?<!\*)\*(?!\*)", r"__\1__", texte)


def rgb_hex(rgb):
    return "#%02x%02x%02x" % tuple(int(c) for c in rgb)


def couleur_bords(img):
    """Couleur moyenne des bords d'une image (pour combler sans recadrer)."""
    img = img.convert("RGB")
    w, h = img.size
    e = max(2, min(w, h) // 40)
    bandes = [img.crop((0, 0, w, e)), img.crop((0, h - e, w, h)),
              img.crop((0, 0, e, h)), img.crop((w - e, 0, w, h))]
    sommes = [0, 0, 0]
    n = 0
    for b in bandes:
        m = ImageStat.Stat(b).mean
        px = b.size[0] * b.size[1]
        for i in range(3):
            sommes[i] += m[i] * px
        n += px
    return tuple(int(s / n) for s in sommes)


def poser_contenue(img, largeur_px, hauteur_px, fond=None):
    """Image entière, centrée, sans recadrage ; le manque prend la couleur des bords."""
    img = img.convert("RGB")
    fond = fond or couleur_bords(img)
    toile = Image.new("RGB", (largeur_px, hauteur_px), fond)
    ratio = min(largeur_px / img.size[0], hauteur_px / img.size[1])
    taille = (max(1, round(img.size[0] * ratio)), max(1, round(img.size[1] * ratio)))
    img = img.resize(taille, Image.LANCZOS)
    toile.paste(img, ((largeur_px - taille[0]) // 2, (hauteur_px - taille[1]) // 2))
    return toile


class Couverture:
    def __init__(self, livre, dossier, pages):
        self.livre = livre
        self.dossier = dossier
        self.pages = max(int(pages or G.PAGES_MIN), 1)
        self.format = livre.get("format", G.FORMAT_DEFAUT)
        self.papier = livre.get("papier", G.PAPIER_DEFAUT)
        f = G.FORMATS[self.format]
        self.W, self.H = f["largeur"], f["hauteur"]
        self.dims = G.planche_couverture(self.format, self.pages, self.papier)
        self.c = livre.get("couverture") or {}
        self.cache = os.path.join(dossier, ".cache")
        self.alertes = []
        os.makedirs(self.cache, exist_ok=True)

    # --- Fichiers sources -------------------------------------------------------

    def chemin(self, nom):
        if not nom:
            return None
        p = os.path.join(self.dossier, "couverture", nom)
        return p if os.path.isfile(p) else None

    def image_premiere(self):
        return self.chemin(self.c.get("premiere"))

    def image_quatrieme(self):
        return self.chemin(self.c.get("image_4e")) if self.c.get("fond_4e") == "image" else None

    def image_planche(self):
        return self.chemin(self.c.get("planche")) if self.c.get("mode") == "planche" else None

    def couleur_fond(self):
        if self.c.get("couleur_4e"):
            return hex_rgb(self.c["couleur_4e"])
        p = self.image_premiere()
        if p:
            with Image.open(p) as img:
                r, g, b = couleur_bords(img)
            return (int(r * 0.55), int(g * 0.55), int(b * 0.55))
        return (29, 36, 51)

    def couleur_texte(self):
        if self.c.get("couleur_texte"):
            return hex_rgb(self.c["couleur_texte"])
        r, g, b = self.couleur_fond()
        clair = (0.299 * r + 0.587 * g + 0.114 * b) > 150
        return (25, 22, 20) if clair else (246, 241, 232)

    def raster(self, source, largeur_mm, hauteur_mm, cle, fond=None):
        """Image posée entière dans un rectangle, à 300 dpi, en JPEG de cache."""
        lpx, hpx = G.mm_en_px(largeur_mm), G.mm_en_px(hauteur_mm)
        st = os.stat(source)
        empreinte = hashlib.sha1(f"{source}|{st.st_mtime}|{st.st_size}|{lpx}|{hpx}|{fond}".encode()).hexdigest()[:16]
        sortie = os.path.join(self.cache, f"couv_{cle}_{empreinte}.jpg")
        with Image.open(source) as img:
            px = img.size
            if not os.path.isfile(sortie):
                poser_contenue(img, lpx, hpx, fond).save(sortie, "JPEG", quality=93, dpi=(300, 300))
        return sortie, px

    # --- Dessin -------------------------------------------------------------------

    def nouveau_pdf(self, largeur, hauteur):
        pdf = FPDF(unit="mm", format=(largeur, hauteur))
        pdf.set_auto_page_break(False)
        pdf.set_margins(0, 0, 0)
        pdf.add_font("Garamond", "", os.path.join(POLICES, "EBGaramond-Regular.ttf"))
        pdf.add_font("Garamond", "I", os.path.join(POLICES, "EBGaramond-Italic.ttf"))
        pdf.add_font("Garamond", "B", os.path.join(POLICES, "EBGaramond-SemiBold.ttf"))
        pdf.add_font("Garamond", "BI", os.path.join(POLICES, "EBGaramond-Italic.ttf"))
        pdf.add_font("GaramondM", "", os.path.join(POLICES, "EBGaramond-Medium.ttf"))
        pdf.set_title(self.livre.get("titre", ""))
        pdf.set_author(self.livre.get("auteur", ""))
        pdf.set_creator("RAMI")
        pdf.add_page()
        return pdf

    def dessiner_premiere(self, pdf, x, y, w, h, coupe, cle="premiere"):
        """1re de couverture dans le rectangle (x, y, w, h) ; `coupe` = rectangle fini."""
        src = self.image_premiere()
        if src:
            jpg, px = self.raster(src, w, h, cle)
            pdf.image(jpg, x=x, y=y, w=w, h=h)
            dpi = G.dpi_effectif(px[0], w)
            if dpi < 250:
                self.alertes.append({"niveau": "rouge" if dpi < 200 else "orange",
                                     "message": f"Image de 1re : {round(dpi)} dpi. Il faut "
                                                f"{G.mm_en_px(w)} × {G.mm_en_px(h)} px pour 300 dpi."})
        else:
            pdf.set_fill_color(*self.couleur_fond())
            pdf.rect(x, y, w, h, style="F")
            self.alertes.append({"niveau": "rouge", "message": "Aucune image de 1re de couverture."})
        if self.c.get("titre_sur_premiere") or not src:
            self.titre_sur_premiere(pdf, coupe)

    def titre_sur_premiere(self, pdf, coupe):
        """Titre et auteur posés sur la 1re, sur un voile sombre pour rester lisibles."""
        cx, cy, cw, ch = coupe
        s = G.MARGE_SECURITE_COUV + 4
        largeur = cw - 2 * s
        titre = self.livre.get("titre") or ""
        sous_titre = self.livre.get("sous_titre") or ""
        auteur = self.livre.get("auteur") or ""
        couleur = hex_rgb(self.c.get("couleur_titre") or "#ffffff")
        # voile dégradé en haut et en bas, pour que le texte reste lisible sur toute image
        bandes = 24
        pdf.set_fill_color(0, 0, 0)
        haut_voile = ch * 0.34 + 6
        bas_voile = ch * 0.18 + 6
        for k in range(bandes):
            opacite = 0.5 * (1 - k / bandes)
            with pdf.local_context(fill_opacity=opacite):
                pdf.rect(cx - 6, cy - 6 + haut_voile * k / bandes, cw + 12, haut_voile / bandes + 0.05, style="F")
                pdf.rect(cx - 6, cy + ch + 6 - bas_voile * (k + 1) / bandes, cw + 12, bas_voile / bandes + 0.05,
                         style="F")
        pdf.set_text_color(*couleur)
        taille = 34.0
        pdf.set_font("GaramondM", "", taille)
        while taille > 16 and self.hauteur_texte(pdf, titre, largeur, taille, "GaramondM") > ch * 0.2:
            taille -= 1
        pdf.set_xy(cx + s, cy + s + 6)
        pdf.set_font("GaramondM", "", taille)
        pdf.multi_cell(largeur, taille * PT * 1.15, titre, align="C")
        if sous_titre:
            pdf.set_x(cx + s)
            pdf.set_font("Garamond", "I", 14)
            pdf.multi_cell(largeur, 14 * PT * 1.3, sous_titre, align="C")
        if auteur:
            pdf.set_font("GaramondM", "", 15)
            pdf.set_char_spacing(1.0)
            pdf.set_xy(cx + s, cy + ch * 0.905)
            pdf.cell(largeur, 8, auteur.upper(), align="C")
            pdf.set_char_spacing(0)
        pdf.set_text_color(0)

    def hauteur_texte(self, pdf, texte, largeur, taille, famille="Garamond", style="", interligne=1.15):
        pdf.set_font(famille, style, taille)
        lignes = pdf.multi_cell(largeur, taille * PT * interligne, balisage_fpdf(texte), dry_run=True, output="LINES",
                                markdown=True)
        return len(lignes) * taille * PT * interligne

    def dessiner_quatrieme(self, pdf, x, y, w, h, coupe):
        """4e : fond (couleur ou image), accroche, texte, en évitant le pavé du code-barres."""
        fond = self.couleur_fond()
        src = self.image_quatrieme()
        if src:
            jpg, _ = self.raster(src, w, h, "quatrieme")
            pdf.image(jpg, x=x, y=y, w=w, h=h)
        else:
            pdf.set_fill_color(*fond)
            pdf.rect(x, y, w, h, style="F")
        cx, cy, cw, ch = coupe
        s = G.MARGE_SECURITE_COUV + 6
        largeur = cw - 2 * s
        haut = cy + s + 4
        # Le texte s'arrête au-dessus du pavé code-barres (en bas à droite, 50,8 × 30,5 mm).
        bas = cy + ch - G.CODE_BARRES_GARDE - G.CODE_BARRES[1] - 6
        accroche = (self.c.get("accroche") or "").strip()
        texte = (self.c.get("texte_4e") or "").strip()
        if not accroche and not texte:
            return
        couleur = self.couleur_texte()
        taille_corps = 12.5
        taille_acc = 16.0
        while True:
            h_acc = self.hauteur_texte(pdf, accroche, largeur, taille_acc, "Garamond", "B", 1.2) if accroche else 0
            h_txt = 0
            for para in texte.splitlines():
                if para.strip():
                    h_txt += self.hauteur_texte(pdf, para.strip(), largeur, taille_corps, "Garamond", "", 1.32) + 1.6
            total = h_acc + (6 if accroche and texte else 0) + h_txt
            if haut + total <= bas or taille_corps <= 9.5:
                break
            taille_corps -= 0.5
            taille_acc = max(12.0, taille_acc - 0.5)
        if haut + total > bas:
            self.alertes.append({"niveau": "rouge", "message": "Le texte de 4e est trop long : il déborde "
                                 "sur la zone du code-barres. Raccourcissez-le."})
        elif taille_corps < 11:
            self.alertes.append({"niveau": "orange", "message": f"Texte de 4e réduit à {taille_corps} pt "
                                 "pour tenir : un texte plus court se lira mieux."})
        # centré verticalement dans l'espace disponible, sans descendre sous le code-barres
        y_txt = haut + max(0.0, (bas - haut - total) * 0.35)
        pdf.set_text_color(*couleur)
        if accroche:
            pdf.set_xy(cx + s, y_txt)
            pdf.set_font("Garamond", "B", taille_acc)
            pdf.multi_cell(largeur, taille_acc * PT * 1.2, balisage_fpdf(accroche), align="C", markdown=True)
            y_txt = pdf.get_y() + 6
        for para in texte.splitlines():
            if not para.strip():
                continue
            pdf.set_xy(cx + s, y_txt)
            pdf.set_font("Garamond", "", taille_corps)
            pdf.multi_cell(largeur, taille_corps * PT * 1.32, balisage_fpdf(para.strip()), align="J", markdown=True)
            y_txt = pdf.get_y() + 1.6
        pdf.set_text_color(0)

    def dessiner_tranche(self, pdf, x, largeur, hauteur):
        fond = hex_rgb(self.c["couleur_tranche"]) if self.c.get("couleur_tranche") else self.couleur_fond()
        pdf.set_fill_color(*fond)
        pdf.rect(x, 0, largeur, hauteur, style="F")
        if not self.dims["texte_tranche"]:
            return
        utile = largeur - 2 * G.MARGE_TRANCHE
        titre = self.livre.get("titre") or ""
        auteur = self.livre.get("auteur") or ""
        texte = f"{titre}   ·   {auteur}" if auteur else titre
        taille = min(14.0, utile / PT * 0.62)
        longueur_max = hauteur - 2 * (G.FOND_PERDU + G.MARGE_SECURITE_COUV + 6)
        pdf.set_font("GaramondM", "", taille)
        while taille > 5 and pdf.get_string_width(texte) > longueur_max:
            taille -= 0.25
            pdf.set_font("GaramondM", "", taille)
        if taille < 6:
            self.alertes.append({"niveau": "orange", "message": "Tranche étroite : le titre y est très petit."})
        couleur = self.couleur_texte() if not self.c.get("couleur_tranche") else (
            (25, 22, 20) if sum(fond) / 3 > 150 else (246, 241, 232))
        pdf.set_text_color(*couleur)
        lt = pdf.get_string_width(texte)
        cx = x + largeur / 2
        cy = hauteur / 2
        hauteur_lettres = taille * PT * 0.68
        # Français : se lit de bas en haut ; anglais : de haut en bas.
        angle = 90 if self.livre.get("langue", "fr") == "fr" else -90
        with pdf.rotation(angle, cx, cy):
            pdf.text(cx - lt / 2, cy + hauteur_lettres / 2, texte)
        pdf.set_text_color(0)

    # --- Sorties --------------------------------------------------------------------

    def planche(self, sortie_pdf):
        d = self.dims
        L, Hh = d["largeur_mm"], d["hauteur_mm"]
        b = G.FOND_PERDU
        t = d["tranche_mm"]
        pdf = self.nouveau_pdf(L, Hh)
        src = self.image_planche()
        if src:
            jpg, px = self.raster(src, L, Hh, "planche")
            pdf.image(jpg, x=0, y=0, w=L, h=Hh)
            ratio_attendu = L / Hh
            ratio = px[0] / px[1]
            if abs(ratio - ratio_attendu) / ratio_attendu > 0.015:
                self.alertes.append({"niveau": "rouge", "message":
                                     f"La planche fait {px[0]} × {px[1]} px ; pour {self.pages} pages il faut "
                                     f"{d['largeur_px']} × {d['hauteur_px']} px. Elle a été posée entière, "
                                     "mais la tranche ne tombera pas au bon endroit."})
            elif px[0] < d["largeur_px"] * 0.83:
                self.alertes.append({"niveau": "orange", "message":
                                     f"Planche en {px[0]} px de large : il en faut {d['largeur_px']} pour 300 dpi."})
        else:
            # 4e à gauche, tranche au milieu, 1re à droite
            self.dessiner_quatrieme(pdf, 0, 0, b + self.W, Hh, (b, b, self.W, self.H))
            self.dessiner_tranche(pdf, b + self.W, t, Hh)
            x1 = b + self.W + t
            self.dessiner_premiere(pdf, x1, 0, self.W + b, Hh, (x1, b, self.W, self.H))
        os.makedirs(os.path.dirname(sortie_pdf), exist_ok=True)
        pdf.output(sortie_pdf)
        return {"fichier": sortie_pdf, "dims": d, "alertes": self.alertes}

    def page_premiere_seule(self, sortie_pdf):
        """1re au format fini (pour le PDF auteur)."""
        pdf = self.nouveau_pdf(self.W, self.H)
        src = self.image_planche()
        if src:
            self._decouper_planche(pdf, src, cote="premiere")
        else:
            self.dessiner_premiere(pdf, 0, 0, self.W, self.H, (0, 0, self.W, self.H), cle="premiere_fini")
        pdf.output(sortie_pdf)

    def page_quatrieme_seule(self, sortie_pdf):
        pdf = self.nouveau_pdf(self.W, self.H)
        src = self.image_planche()
        if src:
            self._decouper_planche(pdf, src, cote="quatrieme")
        else:
            self.dessiner_quatrieme(pdf, 0, 0, self.W, self.H, (0, 0, self.W, self.H))
        pdf.output(sortie_pdf)

    def _decouper_planche(self, pdf, src, cote):
        d = self.dims
        jpg, _ = self.raster(src, d["largeur_mm"], d["hauteur_mm"], "planche")
        b = G.FOND_PERDU
        x = -b if cote == "quatrieme" else -(b + self.W + d["tranche_mm"])
        pdf.image(jpg, x=x, y=-b, w=d["largeur_mm"], h=d["hauteur_mm"])

    def ebook(self, sortie_jpg):
        """JPG 1600 × 2560 px pour l'ebook Kindle."""
        import pymupdf
        lw, lh = G.EBOOK_PX
        w_mm = 100.0
        h_mm = w_mm * lh / lw
        tmp = os.path.join(self.cache, "ebook_tmp.pdf")
        pdf = self.nouveau_pdf(w_mm, h_mm)
        src = self.image_planche()
        if src:
            # ebook tiré de la 1re de la planche
            premiere = os.path.join(self.cache, "ebook_premiere.pdf")
            self.page_premiere_seule(premiere)
            doc = pymupdf.open(premiere)
            pix = doc[0].get_pixmap(dpi=400)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            poser_contenue(img, lw, lh).save(sortie_jpg, "JPEG", quality=92)
            return sortie_jpg
        self.dessiner_premiere(pdf, 0, 0, w_mm, h_mm, (0, 0, w_mm, h_mm), cle="ebook")
        pdf.output(tmp)
        doc = pymupdf.open(tmp)
        pix = doc[0].get_pixmap(dpi=int(lw / (w_mm / 25.4)) + 1)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        if img.size != (lw, lh):
            img = img.resize((lw, lh), Image.LANCZOS)
        img.save(sortie_jpg, "JPEG", quality=92)
        return sortie_jpg

    # --- Repères (aperçu et gabarit, jamais dans le PDF KDP) -----------------------------

    def zones_px(self, dpi):
        d = self.dims
        k = dpi / G.MM_PAR_POUCE
        b = G.FOND_PERDU
        t = d["tranche_mm"]
        s = G.MARGE_SECURITE_COUV
        cb_w, cb_h = G.CODE_BARRES
        g = G.CODE_BARRES_GARDE

        def r(x, y, w, h):
            return [round(x * k), round(y * k), round((x + w) * k), round((y + h) * k)]

        return {
            "coupe_4e": r(b, b, self.W, self.H),
            "coupe_1re": r(b + self.W + t, b, self.W, self.H),
            "tranche": r(b + self.W, 0, t, d["hauteur_mm"]),
            "securite_4e": r(b + s, b + s, self.W - 2 * s, self.H - 2 * s),
            "securite_1re": r(b + self.W + t + s, b + s, self.W - 2 * s, self.H - 2 * s),
            "code_barres": r(b + self.W - g - cb_w, b + self.H - g - cb_h, cb_w, cb_h),
            "taille": (round(d["largeur_mm"] * k), round(d["hauteur_mm"] * k)),
        }

    def dessiner_reperes(self, img, dpi, legendes=False):
        z = self.zones_px(dpi)
        d = ImageDraw.Draw(img, "RGBA")
        e = max(1, round(dpi / 100))
        d.rectangle(z["coupe_4e"], outline=(220, 30, 30, 255), width=e)
        d.rectangle(z["coupe_1re"], outline=(220, 30, 30, 255), width=e)
        d.rectangle(z["tranche"], outline=(30, 120, 220, 255), width=e)
        for cle in ("securite_4e", "securite_1re"):
            x0, y0, x1, y1 = z[cle]
            pas = 6 * e
            for x in range(x0, x1, pas * 2):
                d.line([(x, y0), (min(x + pas, x1), y0)], fill=(30, 160, 60, 255), width=e)
                d.line([(x, y1), (min(x + pas, x1), y1)], fill=(30, 160, 60, 255), width=e)
            for y in range(y0, y1, pas * 2):
                d.line([(x0, y), (x0, min(y + pas, y1))], fill=(30, 160, 60, 255), width=e)
                d.line([(x1, y), (x1, min(y + pas, y1))], fill=(30, 160, 60, 255), width=e)
        d.rectangle(z["code_barres"], fill=(255, 255, 255, 215), outline=(90, 90, 90, 255), width=e)
        if legendes:
            try:
                police = ImageFont.truetype(os.path.join(POLICES, "EBGaramond-Medium.ttf"), max(14, dpi // 7))
                petite = ImageFont.truetype(os.path.join(POLICES, "EBGaramond-Regular.ttf"), max(11, dpi // 11))
            except Exception:
                police = petite = ImageFont.load_default()
            x0, y0, x1, y1 = z["code_barres"]
            d.text(((x0 + x1) / 2, (y0 + y1) / 2), "Code-barres\n(laissé vide)", fill=(60, 60, 60, 255),
                   font=petite, anchor="mm", align="center")
            for cle, nom in (("coupe_4e", "4e DE COUVERTURE"), ("coupe_1re", "1re DE COUVERTURE")):
                x0, y0, x1, y1 = z[cle]
                d.text(((x0 + x1) / 2, (y0 + y1) / 2), nom, fill=(120, 120, 120, 255), font=police, anchor="mm")
        else:
            x0, y0, x1, y1 = z["code_barres"]
            try:
                petite = ImageFont.truetype(os.path.join(POLICES, "EBGaramond-Regular.ttf"), max(9, dpi // 6))
                d.text(((x0 + x1) / 2, (y0 + y1) / 2), "code-barres", fill=(90, 90, 90, 255),
                       font=petite, anchor="mm")
            except Exception:
                pass
        return img

    def apercu(self, planche_pdf, sortie_png, dpi=60, reperes=True):
        import pymupdf
        doc = pymupdf.open(planche_pdf)
        pix = doc[0].get_pixmap(dpi=dpi)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        if reperes:
            img = self.dessiner_reperes(img, dpi)
        img.save(sortie_png)
        return sortie_png

    def gabarit_png(self, sortie_png, dpi=300):
        """Gabarit vierge à la bonne taille, avec les zones, pour dessiner sa couverture."""
        z = self.zones_px(dpi)
        img = Image.new("RGB", z["taille"], (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, z["taille"][0] - 1, z["taille"][1] - 1], fill=(250, 232, 232))
        d.rectangle(z["coupe_4e"], fill=(255, 255, 255))
        d.rectangle(z["coupe_1re"], fill=(255, 255, 255))
        d.rectangle(z["tranche"], fill=(225, 236, 250))
        img = self.dessiner_reperes(img, dpi, legendes=True)
        try:
            police = ImageFont.truetype(os.path.join(POLICES, "EBGaramond-Regular.ttf"), max(12, dpi // 9))
        except Exception:
            police = ImageFont.load_default()
        d = ImageDraw.Draw(img)
        dims = self.dims
        info = (f"{G.FORMATS[self.format]['nom']} · {self.pages} pages · papier "
                f"{G.PAPIERS[self.papier]['nom'].lower()} · tranche {G.fr(dims['tranche_mm'], 2)} mm · "
                f"{dims['largeur_px']} × {dims['hauteur_px']} px à 300 dpi")
        d.text((z["taille"][0] / 2, z["coupe_1re"][1] / 2), info, fill=(150, 40, 40), font=police, anchor="mm")
        d.text((z["taille"][0] / 2, (z["coupe_1re"][3] + z["taille"][1]) / 2),
               "Rouge : fond perdu, coupé à l'impression · Vert : zone de sécurité du texte · Bleu : tranche",
               fill=(150, 40, 40), font=police, anchor="mm")
        img.save(sortie_png, dpi=(dpi, dpi))
        return sortie_png
