# -*- coding: utf-8 -*-
"""Fabrique le PDF « Installer et lancer RAMI », pour Rami (Windows, non technicien).

    .venv/bin/python documentation/guide_installation.py

Sortie : dist/RAMI - Installer et lancer.pdf (jamais par-dessus un fichier existant).
Le texte est ici, en clair, pour être relu et corrigé facilement à chaque version.
"""
import json
import os

from fpdf import FPDF

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
POLICES = os.path.join(RACINE, "app", "polices")
CAPTURES = os.path.join(ICI, "captures")
VERSION = json.load(open(os.path.join(RACINE, "app", "version.json"), encoding="utf-8"))["version"]

ENCRE = (34, 37, 43)
DOUX = (93, 99, 112)
ACCENT = (43, 58, 85)
FOND_ENCADRE = (230, 234, 242)
FOND_ATTENTION = (252, 240, 220)
PAQUET = "RAMI-windows-2026-10-12.zip"


class Guide(FPDF):
    def __init__(self):
        super().__init__(unit="mm", format="A4")
        self.set_margins(22, 20, 22)
        self.set_auto_page_break(True, 20)
        self.add_font("G", "", os.path.join(POLICES, "EBGaramond-Regular.ttf"))
        self.add_font("G", "I", os.path.join(POLICES, "EBGaramond-Italic.ttf"))
        self.add_font("G", "B", os.path.join(POLICES, "EBGaramond-SemiBold.ttf"))
        self.add_font("G", "BI", os.path.join(POLICES, "EBGaramond-Italic.ttf"))
        self.add_font("GM", "", os.path.join(POLICES, "EBGaramond-Medium.ttf"))
        self.set_title("RAMI : installer et lancer le logiciel")
        self.set_author("Guillaume Bourgogne")
        self.set_creator("RAMI")

    def multi_cell(self, w, h=None, text="", *args, **kwargs):
        # Typographie française : jamais un guillemet ou un deux-points seul en bord de ligne.
        for avant, apres in (("« ", "«\u00a0"), (" »", "\u00a0»"), (" :", "\u00a0:"), (" ;", "\u00a0;"),
                             (" !", "\u00a0!"), (" ?", "\u00a0?")):
            text = text.replace(avant, apres)
        return super().multi_cell(w, h, text, *args, **kwargs)

    @property
    def largeur(self):
        return self.w - self.l_margin - self.r_margin

    def footer(self):
        if self.page_no() == 1:
            return
        self.set_y(-13)
        self.set_font("G", "", 9)
        self.set_text_color(*DOUX)
        self.cell(0, 5, f"RAMI {VERSION} · Installer et lancer · page {self.page_no()}", align="C")
        self.set_text_color(*ENCRE)

    # --- briques ---------------------------------------------------------------------

    def titre(self, texte):
        if self.get_y() > 230:
            self.add_page()
        self.ln(4)
        self.set_font("GM", "", 19)
        self.set_text_color(*ACCENT)
        self.multi_cell(0, 9, texte)
        self.set_draw_color(*ACCENT)
        self.set_line_width(0.4)
        self.line(self.l_margin, self.get_y() + 1, self.l_margin + 30, self.get_y() + 1)
        self.ln(5)
        self.set_text_color(*ENCRE)

    def para(self, texte, taille=12.5, apres=2.5, style=""):
        self.set_font("G", style, taille)
        self.multi_cell(0, taille * 0.47, texte, markdown=True)
        self.ln(apres)

    def etapes(self, liste, depart=1):
        for k, texte in enumerate(liste, start=depart):
            y = self.get_y()
            if y > 262:
                self.add_page()
                y = self.get_y()
            # pastille numérotée
            self.set_fill_color(*ACCENT)
            self.ellipse(self.l_margin, y + 0.6, 6.5, 6.5, style="F")
            self.set_text_color(255, 255, 255)
            self.set_font("GM", "", 11)
            self.set_xy(self.l_margin, y + 1.1)
            self.cell(6.5, 5.5, str(k), align="C")
            self.set_text_color(*ENCRE)
            self.set_xy(self.l_margin + 10, y)
            self.set_font("G", "", 12.5)
            self.multi_cell(self.largeur - 10, 5.9, texte, markdown=True)
            self.ln(2.2)

    def puces(self, liste):
        for texte in liste:
            y = self.get_y()
            self.set_font("G", "", 12.5)
            self.set_xy(self.l_margin + 3, y)
            self.cell(5, 5.9, "•")
            self.set_xy(self.l_margin + 9, y)
            self.multi_cell(self.largeur - 9, 5.9, texte, markdown=True)
            self.ln(1.2)

    def encadre(self, texte, fond=FOND_ENCADRE, titre=None):
        self.set_font("G", "", 12)
        lignes = self.multi_cell(self.largeur - 12, 5.6, texte, markdown=True, dry_run=True, output="LINES")
        h = len(lignes) * 5.6 + 10 + (7 if titre else 0)
        if self.get_y() + h > self.h - 20:
            self.add_page()
        x, y = self.l_margin, self.get_y()
        self.set_fill_color(*fond)
        self.rect(x, y, self.largeur, h, style="F", round_corners=True, corner_radius=2.5)
        self.set_xy(x + 6, y + 5)
        if titre:
            self.set_font("GM", "", 13)
            self.cell(0, 6, titre)
            self.set_xy(x + 6, y + 12)
        self.set_font("G", "", 12)
        self.multi_cell(self.largeur - 12, 5.6, texte, markdown=True)
        self.set_y(y + h + 4)

    def capture(self, nom, legende, largeur=None):
        chemin = os.path.join(CAPTURES, nom)
        largeur = largeur or self.largeur
        from PIL import Image
        with Image.open(chemin) as im:
            hauteur = largeur * im.height / im.width
        if self.get_y() + hauteur + 10 > self.h - 20:
            self.add_page()
        x = self.l_margin + (self.largeur - largeur) / 2
        y = self.get_y()
        self.image(chemin, x=x, y=y, w=largeur, h=hauteur)
        self.set_draw_color(200, 196, 188)
        self.set_line_width(0.2)
        self.rect(x, y, largeur, hauteur)
        self.set_y(y + hauteur + 2)
        self.set_font("G", "I", 10.5)
        self.set_text_color(*DOUX)
        self.multi_cell(0, 5, legende, align="C")
        self.set_text_color(*ENCRE)
        self.ln(4)

    def tableau(self, rangs, largeurs):
        """Deux colonnes, texte à gauche, aucun mot coupé (colonnes larges, texte court)."""
        self.set_font("G", "", 11.5)
        for k, (a, b) in enumerate(rangs):
            hauteurs = []
            for texte, w in ((a, largeurs[0]), (b, largeurs[1])):
                lignes = self.multi_cell(w - 6, 5.4, texte, markdown=True, dry_run=True, output="LINES")
                hauteurs.append(len(lignes) * 5.4 + 5)
            h = max(hauteurs)
            if self.get_y() + h > self.h - 20:
                self.add_page()
            y = self.get_y()
            x = self.l_margin
            fond = (243, 240, 234) if k == 0 else (255, 255, 255)
            for i, (texte, w) in enumerate(((a, largeurs[0]), (b, largeurs[1]))):
                self.set_fill_color(*fond)
                self.set_draw_color(215, 210, 200)
                self.rect(x, y, w, h, style="DF")
                self.set_xy(x + 3, y + 2.5)
                self.set_font("G", "B" if k == 0 or i == 0 else "", 11.5)
                self.multi_cell(w - 6, 5.4, texte, markdown=True, align="L")  # jamais justifié
                x += w
            self.set_y(y + h)
        self.ln(4)


def fabriquer():
    pdf = Guide()

    # --- Couverture -------------------------------------------------------------------
    pdf.add_page()
    pdf.set_fill_color(*ACCENT)
    pdf.rect(0, 0, pdf.w, 95, style="F")
    pdf.set_xy(22, 30)
    pdf.set_text_color(246, 241, 232)
    pdf.set_font("GM", "", 44)
    pdf.cell(0, 18, "RAMI")
    pdf.set_xy(22, 50)
    pdf.set_font("G", "I", 18)
    pdf.cell(0, 10, "votre atelier de livres")
    pdf.set_xy(22, 70)
    pdf.set_font("G", "", 14)
    pdf.cell(0, 8, "Installer et lancer le logiciel, pas à pas")
    pdf.set_text_color(*ENCRE)
    pdf.set_y(110)
    pdf.para("Bonjour Rami,", 14)
    pdf.para("RAMI met en page vos livres pour Amazon KDP. Vous collez votre texte, RAMI en fait un "
             "vrai livre : vous le feuilletez page par page, vous ajoutez vos illustrations, vous "
             "composez la couverture, puis RAMI fabrique tous les fichiers à envoyer sur KDP.", 13)
    pdf.para("**Tout se passe sur votre ordinateur** : pas de compte, pas d'abonnement, pas besoin "
             "d'internet. Vos livres restent chez vous.", 13)
    pdf.para("Ce guide vous accompagne pour l'installer (deux minutes, une seule fois) et le lancer. "
             "Gardez-le sous la main.", 13, apres=8)
    pdf.encadre("**Ce qu'il vous faut**\n"
                "• un ordinateur sous **Windows 10 ou 11** ;\n"
                "• environ **300 Mo** de place libre ;\n"
                "• un navigateur internet (Edge est déjà installé sur Windows ; Chrome ou Firefox "
                "conviennent aussi) ;\n"
                f"• le fichier **{PAQUET}** que vous avez reçu.\n"
                "Rien d'autre à installer : tout est dans le fichier.")

    # --- Installer --------------------------------------------------------------------
    pdf.add_page()
    pdf.titre("1. Installer RAMI (une seule fois)")
    pdf.etapes([
        f"Enregistrez le fichier **{PAQUET}** sur votre ordinateur. En général il arrive dans le "
        "dossier **Téléchargements**.",
        "Faites un **clic droit** sur le fichier, puis choisissez **« Extraire tout… »**.",
        "Dans la fenêtre qui s'ouvre, cliquez sur **« Parcourir… »**, choisissez le dossier "
        "**Documents**, puis cliquez sur **« Sélectionner un dossier »**. La ligne de destination "
        "doit maintenant se terminer par **Documents**.",
        "Cliquez sur **« Extraire »**. Windows copie RAMI dans vos Documents (quelques secondes).",
        "Ouvrez le dossier **Documents**, puis le dossier **RAMI**. Vous y voyez notamment : "
        "« Lancer RAMI », « Créer un raccourci sur le bureau » et « LISEZ-MOI ».",
        "Double-cliquez sur **« Créer un raccourci sur le bureau »**. Une petite fenêtre noire "
        "confirme que le raccourci est créé ; appuyez sur une touche pour la fermer. Une icône "
        "**RAMI** apparaît sur votre bureau.",
    ])
    pdf.encadre("**N'ouvrez pas RAMI directement depuis le fichier zip** sans l'avoir extrait : "
                "il ne fonctionnerait pas. Et **n'installez pas RAMI dans « Program Files »** : "
                "RAMI doit pouvoir écrire dans son dossier, Documents est le bon endroit.",
                fond=FOND_ATTENTION, titre="Deux erreurs à éviter")

    # --- Lancer -------------------------------------------------------------------------
    pdf.titre("2. Lancer RAMI")
    pdf.etapes([
        "Double-cliquez sur l'icône **RAMI** du bureau.",
        "Attendez quelques secondes : votre navigateur s'ouvre tout seul sur RAMI. Ce n'est pas "
        "un site internet : RAMI fonctionne sur votre ordinateur, le navigateur sert seulement "
        "d'écran.",
    ])
    pdf.encadre("La toute première fois, Windows peut afficher une fenêtre bleue **« Windows a "
                "protégé votre ordinateur »**. C'est normal pour un logiciel qui ne vient pas d'un "
                "magasin d'applications. Cliquez sur **« Informations complémentaires »**, puis "
                "sur **« Exécuter quand même »**. Windows ne le demandera plus.",
                titre="Si Windows affiche un avertissement")
    pdf.para("L'adresse de RAMI dans le navigateur est **http://127.0.0.1:8770** . Si vous fermez "
             "l'onglet par erreur, relancez simplement l'icône RAMI : il rouvre la page.")
    pdf.capture("guide-1-bibliotheque.png", "La bibliothèque : vos livres, « + Nouveau livre », et en "
                "haut les boutons Sauvegarder, Réglages et Quitter.")

    # --- Premiers pas -----------------------------------------------------------------
    pdf.titre("3. Vos premiers pas")
    pdf.etapes([
        "Cliquez sur **« + Nouveau livre »** : titre, auteur, format (6 × 9 pouces ou "
        "17 × 24,4 cm), langue, papier.",
        "La fenêtre **« Coller un texte »** s'ouvre : collez votre texte (Word, LibreOffice, "
        "ChatGPT…). RAMI repère les chapitres et corrige la typographie.",
        "Suivez ensuite les **onglets dans l'ordre** : Fiche, Texte, Illustrations, Aperçu, "
        "Couverture, Fichiers, Formulaire KDP. L'onglet **Guide** donne toutes les tailles "
        "d'images et les étapes d'envoi sur Amazon.",
    ])
    pdf.capture("guide-2-texte.png", "L'onglet Texte : à gauche le classeur (vos chapitres, à glisser "
                "pour changer l'ordre), à droite le chapitre ouvert.")
    pdf.capture("guide-3-apercu.png", "L'onglet Aperçu : votre livre tel qu'il sera imprimé.")
    pdf.para("Tout s'enregistre **au fur et à mesure**, comme dans un traitement de texte moderne : "
             "il n'y a pas de bouton « Enregistrer ».")

    # --- Quitter, sauvegarder ---------------------------------------------------------
    pdf.titre("4. Quitter et sauvegarder")
    pdf.para("Pour fermer RAMI, cliquez sur **« Quitter »** en haut à droite. (Fermer l'onglet du "
             "navigateur ne suffit pas tout à fait : RAMI continuerait de tourner discrètement.)")
    pdf.para("Vos livres sont dans **Documents > RAMI > Livres**. Un livre, ce sont des mois de "
             "travail : gardez-en toujours **une copie ailleurs**.")
    pdf.etapes([
        "Une fois pour toutes : **Réglages**, puis « Second dossier de sauvegarde » : indiquez une "
        "**clé USB** ou un disque externe (par exemple E:\\Sauvegardes RAMI).",
        "À la fin de chaque séance : bouton **« Sauvegarder »** en haut de l'écran. RAMI copie tous "
        "vos livres, en double : sur l'ordinateur et sur la clé.",
    ])
    pdf.para("RAMI vous le rappelle s'il n'y a pas eu de sauvegarde depuis 7 jours, et quand vous "
             "quittez. Pour retrouver un livre : **Réglages**, « Restaurer une sauvegarde ».")
    pdf.encadre("Ne déplacez pas et ne supprimez pas le dossier **Documents > RAMI** : vos livres "
                "sont dedans. Si vous changez d'ordinateur, faites une sauvegarde, installez RAMI sur "
                "le nouveau, puis « Restaurer une sauvegarde ».", fond=FOND_ATTENTION)

    # --- Mises à jour -----------------------------------------------------------------
    pdf.titre("5. Mettre à jour RAMI")
    pdf.para("Quand une nouvelle version sera prête, vous recevrez un petit fichier "
             "**RAMI-mise-a-jour-….zip**.")
    pdf.etapes([
        "Enregistrez-le, **sans le décompresser**.",
        "Dans RAMI : **Réglages**, puis **« Installer une mise à jour… »**, et choisissez le fichier.",
        "RAMI sauvegarde d'abord tous vos livres, installe la nouvelle version et redémarre tout "
        "seul. **Vos livres ne sont jamais touchés.**",
    ])
    pdf.para("Si quelque chose vous déplaît après une mise à jour : **Réglages**, « Revenir à la "
             "version précédente ».")
    pdf.encadre("Si un jour vous recevez à nouveau un **paquet complet** (gros fichier "
                "« RAMI-windows-… »), ne l'extrayez **jamais dans un autre dossier** : vous "
                "ouvririez un RAMI vide, vos livres étant restés dans l'ancien. Demandez plutôt "
                "à Guillaume.", fond=FOND_ATTENTION)

    # --- Problèmes ----------------------------------------------------------------------
    pdf.titre("6. En cas de problème")
    pdf.tableau([
        ("Ce que vous voyez", "Ce qu'il faut faire"),
        ("Rien ne s'ouvre après le double-clic", "Attendez 10 secondes. Puis ouvrez votre "
         "navigateur à l'adresse http://127.0.0.1:8770 . Toujours rien : double-cliquez sur "
         "« Lancer RAMI (diagnostic) » dans Documents > RAMI ; une fenêtre montre ce qui se passe."),
        ("« Windows a protégé votre ordinateur »", "« Informations complémentaires », puis "
         "« Exécuter quand même » (voir partie 2)."),
        ("L'antivirus bloque RAMI", "Autorisez le dossier Documents > RAMI. RAMI ne va pas sur "
         "internet, sauf pour l'aide DeepSeek si vous l'activez."),
        ("La page dit « RAMI ne répond plus »", "RAMI a été fermé : relancez l'icône RAMI du bureau."),
        ("Autre souci", "Envoyez à Guillaume le fichier **rami.log** (dans Documents > RAMI) et une "
         "capture d'écran."),
    ], (62, pdf.largeur - 62))

    # --- DeepSeek -----------------------------------------------------------------------
    pdf.titre("7. En bonus : l'aide DeepSeek (facultative)")
    pdf.para("RAMI fonctionne entièrement sans intelligence artificielle. Si vous le souhaitez, "
             "une clé **DeepSeek** (à créer sur platform.deepseek.com, avec quelques euros de "
             "crédit) ajoute des aides : relecture orthographique, propositions de 4e de couverture, "
             "description Amazon, mots-clés, catégories KDP, traduction de votre biographie. "
             "La clé se colle dans **Réglages**. Rien n'est envoyé sans votre clic, et rien n'est "
             "modifié sans votre accord.")
    pdf.para("L'onglet **Prompts IA** propose aussi des consignes prêtes à copier dans ChatGPT ou "
             "Claude, pour chaque étape d'un livre.")
    pdf.ln(6)
    pdf.para("Bonne écriture !", 14, style="I")

    os.makedirs(os.path.join(RACINE, "dist"), exist_ok=True)
    base = os.path.join(RACINE, "dist", "RAMI - Installer et lancer")
    cible = base + ".pdf"
    k = 2
    while os.path.exists(cible):
        cible = f"{base} ({k}).pdf"
        k += 1
    pdf.output(cible)
    print(f"{cible} ({pdf.page_no()} pages)")
    return cible


if __name__ == "__main__":
    fabriquer()
