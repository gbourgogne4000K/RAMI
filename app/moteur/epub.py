# -*- coding: utf-8 -*-
"""Ebook Kindle au format EPUB 3, tiré du même texte que le livre imprimé.

KDP accepte l'EPUB comme manuscrit d'ebook. Le livre numérique n'a ni pages ni
marges : on garde la structure (chapitres, parties, intertitres, citations,
illustrations en couleur et leurs légendes), et la liseuse fait le reste.
"""
import html
import io
import os
import uuid
import zipfile
from datetime import datetime, timezone

from PIL import Image

from .texte import blocs as lire_blocs, segments_styles

LIBELLES = {
    "fr": {"sommaire": "Table des matières", "droits": "Tous droits réservés.", "couverture": "Couverture",
           "a_propos": "À propos de l’auteur", "du_meme": "Du même auteur", "titre": "Page de titre"},
    "en": {"sommaire": "Contents", "droits": "All rights reserved.", "couverture": "Cover",
           "a_propos": "About the author", "du_meme": "Also by the author", "titre": "Title page"},
}

CSS = """
body { font-family: serif; line-height: 1.45; margin: 0 4%; }
p { margin: 0; text-indent: 1.4em; text-align: justify; }
p.premier, p.centre, p.scene, blockquote p { text-indent: 0; }
p.scene { text-align: center; margin: 1em 0; letter-spacing: .5em; }
p.centre { text-align: center; }
h1 { font-weight: normal; text-align: center; margin: 3em 0 1.6em; font-size: 1.6em; line-height: 1.2; }
h1 .etiquette { display: block; font-size: .55em; letter-spacing: .15em; text-transform: uppercase; margin-bottom: .6em; }
h1.partie { margin-top: 30%; font-size: 1.9em; }
h2 { font-size: 1.1em; margin: 1.6em 0 .6em; }
h3 { font-size: 1em; font-style: italic; font-weight: normal; margin: 1.2em 0 .4em; }
ul, ol { margin: .6em 0 .6em 1.2em; padding-left: 1em; }
li { margin: .2em 0; }
table { border-collapse: collapse; margin: 1em 0; font-size: .9em; }
th, td { border: 1px solid #888; padding: .3em .5em; text-align: left; vertical-align: top; }
th { background: #eee; }
blockquote { margin: 1em 2em; font-style: italic; }
figure { margin: 1.2em 0; text-align: center; page-break-inside: avoid; }
figure img { max-width: 100%; }
figure.demi img { max-width: 50%; }
figcaption { font-style: italic; font-size: .85em; margin-top: .4em; text-align: center; }
.titre-livre { text-align: center; margin-top: 25%; }
.titre-livre .t { font-size: 2em; margin-bottom: .4em; }
.titre-livre .st { font-style: italic; margin-bottom: 3em; }
.titre-livre .a { letter-spacing: .1em; text-transform: uppercase; }
.droits { margin-top: 3em; font-size: .8em; }
.droits p { text-indent: 0; text-align: left; margin-bottom: .4em; }
.dedicace { margin-top: 30%; text-align: center; font-style: italic; }
.dedicace p { text-indent: 0; text-align: center; }
nav ol { list-style: none; padding-left: 0; }
nav li { margin: .3em 0; }
img.couverture { width: 100%; }
"""


def inline(texte):
    sortie = []
    for morceau, style in segments_styles(texte):
        e = html.escape(morceau, quote=False)
        if style == "I":
            e = f"<em>{e}</em>"
        elif style == "B":
            e = f"<strong>{e}</strong>"
        sortie.append(e)
    return "".join(sortie)


def page(titre, corps, langue, nav=False):
    attr = ' xmlns:epub="http://www.idpf.org/2007/ops"'
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml"{attr} xml:lang="{langue}" lang="{langue}">\n'
            f'<head><meta charset="utf-8"/><title>{html.escape(titre)}</title>'
            f'<link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
            f'<body>\n{corps}\n</body>\n</html>\n')


def generer(fiche, texte, dossier_livre, sortie_epub, couverture_jpg=None):
    langue = fiche.get("langue", "fr")
    L = LIBELLES.get(langue, LIBELLES["fr"])
    titre = fiche.get("titre") or "Sans titre"
    auteur = fiche.get("auteur") or ""
    ident = fiche.get("uuid") or str(uuid.uuid5(uuid.NAMESPACE_URL, f"rami:{fiche.get('cree')}:{titre}"))
    fichiers = []   # (nom, contenu, media-type, propriétés)
    lecture = []    # ordre de lecture
    toc = []        # (libellé, fichier, est_partie)
    images = {}
    alertes = []

    def ajoute_page(nom, titre_page, corps, dans_lecture=True):
        fichiers.append((nom, page(titre_page, corps, langue).encode("utf-8"), "application/xhtml+xml", ""))
        if dans_lecture:
            lecture.append(nom)

    if couverture_jpg and os.path.isfile(couverture_jpg):
        with open(couverture_jpg, "rb") as f:
            fichiers.append(("images/couverture.jpg", f.read(), "image/jpeg", "cover-image"))
        ajoute_page("couverture.xhtml", L["couverture"],
                    f'<div><img class="couverture" src="images/couverture.jpg" alt="{html.escape(titre)}"/></div>')

    st = f'<div class="st">{html.escape(fiche["sous_titre"])}</div>' if fiche.get("sous_titre") else ""
    droits = [f"© {fiche.get('annee', '')} {html.escape(auteur)}", L["droits"]]
    if fiche.get("isbn"):
        droits.append(f"ISBN : {html.escape(fiche['isbn'])}")
    droits += [html.escape(m.strip()) for m in (fiche.get("mentions") or "").splitlines() if m.strip()]
    ajoute_page("titre.xhtml", L["titre"],
                f'<div class="titre-livre"><div class="t">{html.escape(titre)}</div>{st}'
                f'<div class="a">{html.escape(auteur)}</div></div>'
                f'<div class="droits">{"".join(f"<p>{d}</p>" for d in droits)}</div>')
    if (fiche.get("dedicace") or "").strip():
        lignes = "".join(f"<p>{inline(l.strip())}</p>" for l in fiche["dedicace"].splitlines() if l.strip())
        ajoute_page("dedicace.xhtml", "Dédicace", f'<div class="dedicace">{lignes}</div>')

    # Le corps : un fichier par chapitre ou par partie.
    courant = []
    nom_courant = None
    titre_courant = titre
    k = 0
    premier = True

    def fermer():
        nonlocal courant, nom_courant
        if courant:
            ajoute_page(nom_courant or "debut.xhtml", titre_courant, "\n".join(courant))
        courant = []

    for b in lire_blocs(texte, tirets=(fiche.get("options") or {}).get("tirets", "auto")):
        t = b["type"]
        if t in ("chapitre", "partie"):
            fermer()
            k += 1
            nom_courant = f"ch{k:03d}.xhtml"
            if t == "partie":
                titre_courant = b["titre"]
                courant.append(f'<h1 class="partie">{inline(b["titre"])}</h1>')
                toc.append((b["titre"], nom_courant, True))
            else:
                titre_courant = " : ".join(x for x in (b["etiquette"], b["titre"]) if x)
                etiq = f'<span class="etiquette">{inline(b["etiquette"])}</span>' if b["etiquette"] else ""
                courant.append(f"<h1>{etiq}{inline(b['titre'])}</h1>")
                toc.append((titre_courant, nom_courant, False))
            premier = True
        elif t == "paragraphe":
            classe = ' class="premier"' if premier and not b.get("dialogue") else ""
            courant.append(f"<p{classe}>{inline(b['texte'])}</p>")
            premier = False
        elif t == "intertitre":
            h = "h3" if b.get("niveau", 2) == 3 else "h2"
            courant.append(f"<{h}>{inline(b['titre'])}</{h}>")
            premier = True
        elif t == "liste":
            balise = "ol" if b["ordonnee"] else "ul"
            html_liste = []
            niveau = 0
            for it in b["items"]:
                while niveau < it["niveau"]:
                    html_liste.append(f"<{balise}>")
                    niveau += 1
                while niveau > it["niveau"]:
                    html_liste.append(f"</{balise}>")
                    niveau -= 1
                html_liste.append(f"<li>{inline(it['texte'])}</li>")
            html_liste.append(f"</{balise}>" * niveau)
            courant.append("".join(html_liste))
            premier = True
        elif t == "tableau":
            rangs = []
            for k2, r in enumerate(b["rangs"]):
                c = "th" if (b["entete"] and k2 == 0) else "td"
                rangs.append("<tr>" + "".join(f"<{c}>{inline(x)}</{c}>" for x in r) + "</tr>")
            courant.append(f"<table>{''.join(rangs)}</table>")
            premier = True
        elif t == "scene":
            courant.append('<p class="scene">* * *</p>')
            premier = True
        elif t == "citation":
            courant.append("<blockquote>" + "".join(f"<p>{inline(l)}</p>" for l in b["lignes"]) + "</blockquote>")
            premier = True
        elif t == "image":
            src = os.path.join(dossier_livre, "images", b["fichier"])
            if not os.path.isfile(src):
                alertes.append(f"Image introuvable : {b['fichier']}")
                continue
            if b["fichier"] not in images:
                nom_img = f"images/img{len(images) + 1:03d}.jpg"
                with Image.open(src) as img:
                    if img.mode in ("RGBA", "LA", "P"):
                        img = img.convert("RGBA")
                        fond = Image.new("RGBA", img.size, (255, 255, 255, 255))
                        fond.alpha_composite(img)
                        img = fond
                    img = img.convert("RGB")
                    if img.width > 1600:
                        img = img.resize((1600, round(img.height * 1600 / img.width)), Image.LANCZOS)
                    tampon = io.BytesIO()
                    img.save(tampon, "JPEG", quality=85)
                fichiers.append((nom_img, tampon.getvalue(), "image/jpeg", ""))
                images[b["fichier"]] = nom_img
            classe = ' class="demi"' if b["taille"] == "demi" else ""
            leg = f"<figcaption>{inline(b['legende'])}</figcaption>" if b["legende"] else ""
            alt = html.escape(b["legende"] or b["fichier"])
            courant.append(f'<figure{classe}><img src="{images[b["fichier"]]}" alt="{alt}"/>{leg}</figure>')
            premier = True
    fermer()

    for cle, libelle, nom in (("autres_titres", L["du_meme"], "du-meme.xhtml"), ("bio", L["a_propos"], "a-propos.xhtml")):
        contenu = (fiche.get(cle) or "").strip()
        if contenu:
            paras = [l.strip() for l in contenu.splitlines() if l.strip()]
            corps = f"<h1>{html.escape(libelle)}</h1>" + "".join(
                f'<p class="{"centre" if cle == "autres_titres" else ("premier" if i == 0 else "")}">{inline(p)}</p>'
                for i, p in enumerate(paras))
            if cle == "bio" and fiche.get("site_auteur"):
                corps += f'<p class="centre"><em>{html.escape(fiche["site_auteur"])}</em></p>'
            ajoute_page(nom, libelle, corps)
            toc.append((libelle, nom, False))

    # Table des matières (nav EPUB 3 + NCX pour les vieilles liseuses).
    items = "".join(f'<li><a href="{f}">{html.escape(t)}</a></li>' for t, f, _ in toc) or \
        f'<li><a href="{lecture[0]}">{html.escape(titre)}</a></li>'
    nav = (f'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
           f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" '
           f'xml:lang="{langue}" lang="{langue}"><head><meta charset="utf-8"/><title>{L["sommaire"]}</title>'
           f'<link rel="stylesheet" type="text/css" href="style.css"/></head><body>'
           f'<nav epub:type="toc" id="toc"><h1>{L["sommaire"]}</h1><ol>{items}</ol></nav>'
           f'<nav epub:type="landmarks" hidden=""><ol>'
           f'<li><a epub:type="bodymatter" href="{(toc[0][1] if toc else lecture[-1])}">{html.escape(titre)}</a></li>'
           f'</ol></nav></body></html>\n')
    fichiers.append(("nav.xhtml", nav.encode("utf-8"), "application/xhtml+xml", "nav"))
    points = "".join(
        f'<navPoint id="np{i}" playOrder="{i}"><navLabel><text>{html.escape(t)}</text></navLabel>'
        f'<content src="{f}"/></navPoint>' for i, (t, f, _) in enumerate(toc, start=1))
    ncx = (f'<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
           f'<head><meta name="dtb:uid" content="urn:uuid:{ident}"/></head>'
           f'<docTitle><text>{html.escape(titre)}</text></docTitle><navMap>{points}</navMap></ncx>\n')
    fichiers.append(("toc.ncx", ncx.encode("utf-8"), "application/x-dtbncx+xml", ""))
    fichiers.append(("style.css", CSS.encode("utf-8"), "text/css", ""))

    manifeste = []
    for i, (nom, _, media, props) in enumerate(fichiers):
        p = f' properties="{props}"' if props else ""
        manifeste.append(f'<item id="f{i}" href="{nom}" media-type="{media}"{p}/>')
    ids = {nom: f"f{i}" for i, (nom, *_rest) in enumerate(fichiers)}
    spine = "".join(f'<itemref idref="{ids[n]}"/>' for n in lecture)
    maintenant = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    opf = (f'<?xml version="1.0" encoding="utf-8"?>\n'
           f'<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid" xml:lang="{langue}">'
           f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
           f'<dc:identifier id="uid">urn:uuid:{ident}</dc:identifier>'
           f'<dc:title>{html.escape(titre)}</dc:title><dc:creator>{html.escape(auteur)}</dc:creator>'
           f'<dc:language>{langue}</dc:language><meta property="dcterms:modified">{maintenant}</meta>'
           + (f'<meta name="cover" content="{ids["images/couverture.jpg"]}"/>' if "images/couverture.jpg" in ids else "")
           + f'</metadata><manifest>{"".join(manifeste)}</manifest>'
           f'<spine toc="{ids["toc.ncx"]}">{spine}</spine></package>\n')
    conteneur = ('<?xml version="1.0" encoding="utf-8"?>\n<container version="1.0" '
                 'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
                 '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
                 '</rootfiles></container>\n')
    os.makedirs(os.path.dirname(sortie_epub), exist_ok=True)
    with zipfile.ZipFile(sortie_epub, "w") as z:
        # « mimetype » d'abord et non compressé : exigence du format EPUB.
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", conteneur, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        for nom, contenu, _, _ in fichiers:
            z.writestr("OEBPS/" + nom, contenu, compress_type=zipfile.ZIP_DEFLATED)
    return {"fichier": sortie_epub, "chapitres": len(toc), "images": len(images), "alertes": alertes}
