# -*- coding: utf-8 -*-
"""Construit le paquet Windows de RAMI, depuis Linux, sans Windows.

Le paquet est un dossier autonome, zippé :

    RAMI/
      Lancer RAMI.bat                         double-clic : ouvre RAMI dans le navigateur
      Lancer RAMI (diagnostic).bat            même chose avec une fenêtre qui montre les erreurs
      Créer un raccourci sur le bureau.bat
      LISEZ-MOI.txt
      app/                                    le programme (remplaçable à chaque mise à jour)
      python/                                 Python officiel « embarquable » + bibliothèques
      Livres/                                 les livres de l'auteur (jamais touché par une mise à jour)

Python embarquable (python.org) : un Python complet dans un dossier, sans
installation ni droits d'administrateur. Les bibliothèques sont des « roues »
Windows officielles (pip download --platform win_amd64), décompressées dans
python/Lib/site-packages : rien n'est compilé ici.

Usage :
  python construire_windows.py                 paquet complet (première installation)
  python construire_windows.py --mise-a-jour   mise à jour légère, app/ seul (après avoir monté
                                               la version dans app/version.json)
Sortie : dist/RAMI-windows-<date>.zip ou dist/RAMI-mise-a-jour-<version>-<date>.zip,
jamais par-dessus un fichier existant.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from datetime import date

ICI = os.path.dirname(os.path.abspath(__file__))
PYTHON_VERSION = "3.14.4"
PYTHON_COURT = "314"
URL_PYTHON = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/python-{PYTHON_VERSION}-embed-amd64.zip"
CONSTRUCTION = os.path.join(ICI, "construction")
DIST = os.path.join(ICI, "dist")

BAT_LANCER = r"""@echo off
rem Lance RAMI sans fenetre noire : le navigateur s'ouvre tout seul.
cd /d "%~dp0"
start "" "%~dp0python\pythonw.exe" "%~dp0app\rami.py"
"""

BAT_DIAGNOSTIC = r"""@echo off
rem Meme chose que « Lancer RAMI », mais la fenetre reste ouverte et montre les erreurs.
cd /d "%~dp0"
"%~dp0python\python.exe" "%~dp0app\rami.py"
echo.
echo RAMI s'est arrete. Le detail des erreurs est aussi dans rami.log.
pause
"""

BAT_RACCOURCI = r"""@echo off
rem Cree sur le bureau un raccourci « RAMI » vers « Lancer RAMI.bat ».
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$s = (New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop') + '\RAMI.lnk');" ^
  "$s.TargetPath = '%~dp0Lancer RAMI.bat';" ^
  "$s.WorkingDirectory = '%~dp0';" ^
  "$s.IconLocation = '%~dp0python\pythonw.exe,0';" ^
  "$s.WindowStyle = 7;" ^
  "$s.Save()"
echo Raccourci RAMI cree sur le bureau.
pause
"""

LISEZ_MOI = """RAMI, atelier de mise en page de livres
=======================================

Tout fonctionne sur cet ordinateur : aucun compte, aucune connexion internet
nécessaire (sauf pour les aides DeepSeek, facultatives).


INSTALLER
---------
1. Décompressez ce dossier dans « Documents » (clic droit sur le zip,
   « Extraire tout… »). Évitez « Program Files » : RAMI doit pouvoir écrire
   dans son dossier.
2. Double-cliquez sur « Créer un raccourci sur le bureau.bat » (une seule fois).
3. Double-cliquez sur le raccourci RAMI : votre navigateur s'ouvre sur l'atelier.

Si Windows affiche « Windows a protégé votre ordinateur », cliquez sur
« Informations complémentaires », puis « Exécuter quand même ».


UTILISER
--------
Suivez les onglets dans l'ordre : Fiche, Texte, Illustrations, Aperçu,
Couverture, Fichiers KDP. L'onglet Guide donne toutes les tailles d'images et
les étapes d'envoi sur Amazon KDP.

Pour fermer RAMI : bouton « Quitter » en haut à droite.


ÉCRIRE ET ORGANISER
-------------------
Collez votre texte tel quel, y compris depuis ChatGPT ou Claude : les titres
(# et ##), le gras, l'italique, les listes et les tableaux sont compris.
L'onglet Texte a trois vues : « Ce chapitre » (un chapitre à la fois, avec son
résumé et son état), « Tout le livre », et « Tableau de liège » (une fiche par
chapitre). Glissez les chapitres pour changer leur ordre.
L'onglet Prompts IA donne des consignes prêtes à copier dans ChatGPT ou Claude
pour chaque étape du livre.
« Ma biographie » (dans la bibliothèque) : votre bio en français et en anglais,
imprimée à la fin de chaque livre dans sa langue.
L'onglet Formulaire KDP suit les pages de KDP champ par champ : catégories,
mots-clés, prix et redevance.


VOS LIVRES
----------
Ils sont dans le dossier « Livres », à côté de ce fichier : un dossier par
livre, avec le texte, les images et les fichiers fabriqués (sous-dossier
« sorties », un dossier par date). Rien n'est jamais effacé ni remplacé.


SAUVEGARDER (IMPORTANT)
-----------------------
Un livre, ce sont des mois de travail. Gardez-en toujours deux copies, à deux
endroits différents :
1. Dans RAMI, « Réglages » : indiquez comme second dossier une clé USB, un
   disque externe ou un dossier OneDrive.
2. À la fin de chaque séance, bouton « Sauvegarder » en haut de l'écran.
   Chaque sauvegarde est faite dans « Sauvegardes » (à côté de ce fichier) ET
   dans le second dossier. RAMI vous le rappelle après 7 jours sans
   sauvegarde, et quand vous quittez.
3. Rangez la clé ailleurs que l'ordinateur.
Pour retrouver un livre : « Réglages », « Restaurer une sauvegarde ».


METTRE À JOUR RAMI
------------------
Vous recevrez un petit fichier « RAMI-mise-a-jour-….zip ». Ne le décompressez
pas : dans RAMI, « Réglages », puis « Installer une mise à jour… », et
choisissez-le. RAMI sauvegarde d'abord vos livres, remplace seulement le
programme, garde l'ancienne version (« Revenir à la version précédente ») et
redémarre. Vos livres ne sont jamais touchés.

Ne décompressez JAMAIS une nouvelle version complète dans un autre dossier :
vous ouvririez un RAMI vide (vos livres restent dans l'ancien dossier).


EN CAS DE PROBLÈME
------------------
Lancez « Lancer RAMI (diagnostic).bat » : une fenêtre montre ce qui se passe.
Le fichier « rami.log » garde le détail des erreurs : envoyez-le à Guillaume.
"""


def etape(texte):
    print(f"\n=== {texte}")


def telecharger(url, cible):
    if os.path.isfile(cible):
        return cible
    print(f"Téléchargement de {url}")
    tmp = cible + ".part"
    with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    os.replace(tmp, cible)
    return cible


def version_programme():
    """app/version.json, tenu à jour : l'empreinte des bibliothèques dit si une mise à jour
    légère suffit (même Python, mêmes bibliothèques) ou s'il faut le paquet complet."""
    chemin = os.path.join(ICI, "app", "version.json")
    with open(chemin, encoding="utf-8") as f:
        v = json.load(f)
    with open(os.path.join(ICI, "requirements.txt"), "rb") as f:
        v["bibliotheques"] = hashlib.sha256(f.read()).hexdigest()[:16]
    v["python"] = PYTHON_VERSION
    with open(chemin, "w", encoding="utf-8") as f:
        json.dump(v, f, indent=2)
    return v


LISEZ_MOI_MAJ = """Mise à jour de RAMI, version {version}
=====================================

1. Ouvrez RAMI comme d'habitude.
2. En haut à droite : « Réglages », puis « Installer une mise à jour… ».
3. Choisissez ce fichier zip, tel quel (sans le décompresser).

RAMI sauvegarde d'abord tous vos livres, remplace seulement le programme, garde
l'ancienne version (Réglages, « Revenir à la version précédente »), puis redémarre.
Vos livres, vos sauvegardes et vos réglages ne sont jamais touchés.
"""


def construire_mise_a_jour(v):
    """Zip léger : seulement app/ (quelques Mo), à installer depuis les Réglages de RAMI.

    Refusé si un paquet de cette même version existe déjà dans dist/ : une mise à jour
    qui n'apporte pas de nouvelle version ne servirait à rien (et embrouillerait).
    """
    os.makedirs(DIST, exist_ok=True)
    deja = [f for f in os.listdir(DIST) if f.startswith(f"RAMI-windows-") or
            f.startswith(f"RAMI-mise-a-jour-{v['version']}-")]
    meme_version = [f for f in deja if f.startswith(f"RAMI-mise-a-jour-{v['version']}-")]
    # même version que celle d'un paquet complet déjà livré ? (lue dans le zip lui-même)
    for f in deja:
        if f.startswith("RAMI-windows-"):
            try:
                with zipfile.ZipFile(os.path.join(DIST, f)) as z:
                    if json.loads(z.read("RAMI/app/version.json")).get("version") == v["version"]:
                        meme_version.append(f)
            except (KeyError, zipfile.BadZipFile, ValueError):
                pass
    if meme_version:
        sys.exit(f"La version {v['version']} est déjà livrée ({meme_version[-1]}) : cette mise à jour "
                 "ne servirait à rien. Montez « version » dans app/version.json avant de livrer.")
    base = f"RAMI-mise-a-jour-{v['version']}-{date.today().isoformat()}"
    cible = os.path.join(DIST, base + ".zip")
    k = 2
    while os.path.exists(cible):
        cible = os.path.join(DIST, f"{base}-{k}.zip")
        k += 1
    app = os.path.join(ICI, "app")
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for dossier, sous, fichiers in os.walk(app):
            sous[:] = [d for d in sous if d != "__pycache__"]
            for f in fichiers:
                if f.endswith(".pyc"):
                    continue
                p = os.path.join(dossier, f)
                z.write(p, os.path.join("RAMI-mise-a-jour", "app", os.path.relpath(p, app)))
        z.writestr("RAMI-mise-a-jour/LISEZ-MOI-mise-a-jour.txt",
                   ("\ufeff" + LISEZ_MOI_MAJ.format(version=v["version"])).replace("\n", "\r\n"))
    print(f"Mise à jour légère : {cible} ({os.path.getsize(cible) / 1048576:.1f} Mo)")
    return cible


def construire():
    v = version_programme()
    cache = os.path.join(CONSTRUCTION, "_telechargements")
    racine = os.path.join(CONSTRUCTION, "RAMI")
    if os.path.isdir(racine):
        shutil.rmtree(racine)  # dossier de construction, recréé à chaque fois
    os.makedirs(cache, exist_ok=True)
    os.makedirs(racine)

    etape(f"Python {PYTHON_VERSION} embarquable (Windows 64 bits)")
    zip_py = telecharger(URL_PYTHON, os.path.join(cache, os.path.basename(URL_PYTHON)))
    dossier_py = os.path.join(racine, "python")
    with zipfile.ZipFile(zip_py) as z:
        z.extractall(dossier_py)
    # Le fichier ._pth fixe les chemins de recherche : on y ajoute site-packages.
    pth = os.path.join(dossier_py, f"python{PYTHON_COURT}._pth")
    with open(pth, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(f"python{PYTHON_COURT}.zip\n.\nLib\\site-packages\nimport site\n")

    etape("Bibliothèques (roues Windows officielles)")
    roues = os.path.join(cache, "roues")
    os.makedirs(roues, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "--quiet", "--only-binary=:all:",
                    "--platform", "win_amd64", "--python-version", PYTHON_VERSION.rsplit(".", 1)[0],
                    "--implementation", "cp", "-d", roues, "-r", os.path.join(ICI, "requirements.txt")],
                   check=True)
    site = os.path.join(dossier_py, "Lib", "site-packages")
    os.makedirs(site)
    for nom in sorted(os.listdir(roues)):
        if nom.endswith(".whl"):
            print("  ", nom)
            with zipfile.ZipFile(os.path.join(roues, nom)) as z:
                z.extractall(site)

    etape("Programme RAMI")
    shutil.copytree(os.path.join(ICI, "app"), os.path.join(racine, "app"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    os.makedirs(os.path.join(racine, "Livres"))
    os.makedirs(os.path.join(racine, "Sauvegardes"))
    for nom, contenu in (("Lancer RAMI.bat", BAT_LANCER), ("Lancer RAMI (diagnostic).bat", BAT_DIAGNOSTIC),
                         ("Créer un raccourci sur le bureau.bat", BAT_RACCOURCI)):
        # Les .bat se lisent en page de code Windows : on reste en ASCII dans les commandes.
        with open(os.path.join(racine, nom), "w", encoding="cp1252", newline="\r\n") as f:
            f.write(contenu)
    with open(os.path.join(racine, "LISEZ-MOI.txt"), "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write(LISEZ_MOI)

    etape("Archive")
    os.makedirs(DIST, exist_ok=True)
    base = f"RAMI-windows-{date.today().isoformat()}"
    cible = os.path.join(DIST, base + ".zip")
    k = 2
    while os.path.exists(cible):  # jamais par-dessus un paquet déjà livré
        cible = os.path.join(DIST, f"{base}-{k}.zip")
        k += 1
    with zipfile.ZipFile(cible, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for dossier, _, fichiers in os.walk(racine):
            for f in fichiers:
                p = os.path.join(dossier, f)
                z.write(p, os.path.join("RAMI", os.path.relpath(p, racine)))
    taille = os.path.getsize(cible) / 1048576
    print(f"\nPaquet prêt : {cible} ({taille:.0f} Mo)")
    return cible


if __name__ == "__main__":
    if "--mise-a-jour" in sys.argv:
        construire_mise_a_jour(version_programme())
    else:
        construire()
