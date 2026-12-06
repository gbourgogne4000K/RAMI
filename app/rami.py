# -*- coding: utf-8 -*-
"""RAMI : serveur local de l'atelier de mise en page.

Lancement : `python rami.py` (sous Windows, le raccourci « Lancer RAMI » le fait).
Le serveur n'écoute que sur 127.0.0.1 : il est invisible depuis le réseau. Il
ouvre le navigateur sur l'interface, et s'arrête par le bouton « Quitter ».

Bibliothèque standard seulement pour le serveur (http.server) : rien à
installer de plus que les moteurs (fpdf2, Pillow, pypdf, PyMuPDF, pyphen).
"""
import json
import logging
import mimetypes
import os
import sys
import threading
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)

from moteur import gabarits as G  # noqa: E402
from moteur import ia  # noqa: E402
from moteur import kdp as K  # noqa: E402
from moteur import livres as B  # noqa: E402
from moteur import production as P  # noqa: E402
from moteur.nettoyage import nettoyer  # noqa: E402
from moteur.texte import plan  # noqa: E402

# Version du programme : app/version.json, seule source (écrit aussi par construire_windows.py).
VERSION_INFO = json.load(open(os.path.join(ICI, "version.json"), encoding="utf-8"))
VERSION = VERSION_INFO["version"]
INTERFACE = os.path.join(ICI, "interface")
PORT_DEFAUT = 8770
TAILLE_MAX = 250 * 1024 * 1024
JOURNAL = os.path.join(B.RACINE, "rami.log")
# Les prompts personnels vivent avec les livres : ils partent dans les sauvegardes.
MES_PROMPTS = os.path.join(B.DONNEES, "_mes-prompts.json")

logging.basicConfig(filename=JOURNAL, level=logging.INFO, encoding="utf-8",
                    format="%(asctime)s %(levelname)s %(message)s")
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")


class Reponse(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class Gestionnaire(BaseHTTPRequestHandler):
    server_version = "RAMI/" + VERSION

    def log_message(self, fmt, *args):  # pas de bruit dans la console
        logging.debug(fmt, *args)

    # --- Réponses ---------------------------------------------------------------

    def envoyer_json(self, donnees, code=200):
        corps = json.dumps(donnees, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corps)

    def envoyer_fichier(self, chemin, telecharger=False, cache=False):
        if not chemin or not os.path.isfile(chemin):
            raise Reponse(404, "Fichier introuvable.")
        type_ = mimetypes.guess_type(chemin)[0] or "application/octet-stream"
        taille = os.path.getsize(chemin)
        self.send_response(200)
        self.send_header("Content-Type", type_)
        self.send_header("Content-Length", str(taille))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-cache")
        if telecharger:
            nom = urllib.parse.quote(os.path.basename(chemin))
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{nom}")
        self.end_headers()
        with open(chemin, "rb") as f:
            while True:
                bloc = f.read(1 << 16)
                if not bloc:
                    break
                self.wfile.write(bloc)

    def lire_corps(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > TAILLE_MAX:
            raise Reponse(413, "Fichier trop gros (250 Mo au plus).")
        return self.rfile.read(n) if n else b""

    def lire_json(self):
        brut = self.lire_corps()
        if not brut:
            return {}
        try:
            return json.loads(brut.decode("utf-8"))
        except ValueError as e:
            raise Reponse(400, "Requête illisible.") from e

    # --- Aiguillage -------------------------------------------------------------------

    def do_GET(self):
        self.traiter("GET")

    def do_POST(self):
        self.traiter("POST")

    def traiter(self, methode):
        url = urllib.parse.urlparse(self.path)
        chemin = urllib.parse.unquote(url.path)
        requete = urllib.parse.parse_qs(url.query)
        morceaux = [m for m in chemin.split("/") if m]
        try:
            if chemin.startswith("/api/"):
                self.api(methode, morceaux[1:], requete)
            elif chemin.startswith("/fichiers/") and methode == "GET":
                id_livre = morceaux[1]
                rel = "/".join(morceaux[2:])
                self.envoyer_fichier(B.chemin_fichier_livre(id_livre, rel), telecharger="dl" in requete)
            elif chemin.startswith("/polices/") and methode == "GET":
                nom = os.path.basename(chemin)
                self.envoyer_fichier(os.path.join(ICI, "polices", nom), cache=True)
            elif methode == "GET":
                rel = "index.html" if chemin in ("/", "") else chemin.lstrip("/")
                p = os.path.realpath(os.path.join(INTERFACE, rel))
                if not p.startswith(os.path.realpath(INTERFACE)):
                    raise Reponse(403, "Refusé.")
                self.envoyer_fichier(p)
            else:
                raise Reponse(404, "Adresse inconnue.")
        except Reponse as r:
            self.envoyer_json({"erreur": r.message}, r.code)
        except (B.ErreurLivre, ia.ErreurIA) as e:
            self.envoyer_json({"erreur": str(e)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:  # une erreur ne doit jamais faire tomber l'atelier
            logging.error("%s %s\n%s", methode, self.path, traceback.format_exc())
            try:
                self.envoyer_json({"erreur": f"Erreur inattendue : {e}. Le détail est dans rami.log."}, 500)
            except Exception:
                pass

    def api(self, m, p, q):
        # --- Général
        if p == ["ping"]:
            return self.envoyer_json({"rami": True, "version": VERSION})
        if p == ["quitter"] and m == "POST":
            self.envoyer_json({"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if p == ["gabarits"]:
            fmt = (q.get("format") or [G.FORMAT_DEFAUT])[0]
            pap = (q.get("papier") or [G.PAPIER_DEFAUT])[0]
            pages = int((q.get("pages") or [200])[0] or 200)
            if fmt not in G.FORMATS or pap not in G.PAPIERS:
                raise Reponse(400, "Format ou papier inconnu.")
            return self.envoyer_json(G.resume(fmt, pap, max(1, pages)))
        if p == ["formats"]:
            return self.envoyer_json({"formats": G.FORMATS, "papiers": G.PAPIERS})
        if p == ["nettoyer"] and m == "POST":
            d = self.lire_json()
            texte, rapport = nettoyer(d.get("texte", ""), d.get("langue", "fr"),
                                      typographie=d.get("typographie", True),
                                      chapitres=d.get("chapitres", True), recoller=d.get("recoller", False))
            return self.envoyer_json({"texte": texte, "rapport": rapport})
        if p == ["plan"] and m == "POST":
            return self.envoyer_json(plan(self.lire_json().get("texte", "")))
        if p == ["reglages"]:
            if m == "POST":
                d = self.lire_json()
                r = B.lire_reglages()
                if "deepseek_cle" in d:
                    r["deepseek_cle"] = (d["deepseek_cle"] or "").strip()
                if "deepseek_modele" in d:
                    r["deepseek_modele"] = (d["deepseek_modele"] or "").strip() or ia.MODELE_DEFAUT
                if "dossier_sauvegarde" in d:
                    dossier = (d["dossier_sauvegarde"] or "").strip().strip('"')
                    if dossier and not os.path.isdir(dossier):
                        try:
                            os.makedirs(dossier, exist_ok=True)
                        except OSError as e:
                            raise Reponse(400, f"Dossier de sauvegarde inaccessible : {dossier}") from e
                    r["dossier_sauvegarde"] = dossier
                B.ecrire_reglages(r)
            r = B.lire_reglages()
            cle = r.get("deepseek_cle") or ""
            return self.envoyer_json({"ia": bool(cle), "cle_masquee": (cle[:5] + "…" + cle[-4:]) if cle else "",
                                      "modele": r.get("deepseek_modele") or ia.MODELE_DEFAUT,
                                      "dossier_livres": B.DONNEES, "sauvegarde": B.etat_sauvegarde()})
        if p == ["reglages", "tester"] and m == "POST":
            d = self.lire_json()
            cle = (d.get("deepseek_cle") or "").strip() or ia.reglages()[0]
            return self.envoyer_json({"ok": ia.tester(cle)})
        if p == ["ia", "relire"] and m == "POST":
            d = self.lire_json()
            return self.envoyer_json({"corrections": ia.relire(d.get("texte", ""), d.get("langue", "fr"))})
        # --- Fiche auteur (biographie commune FR/EN, photo)
        if p == ["auteur"]:
            if m == "POST":
                return self.envoyer_json(B.enregistrer_auteur(self.lire_json()))
            return self.envoyer_json(B.lire_auteur())
        if p == ["auteur", "photo"]:
            if m == "POST":
                nom = urllib.parse.unquote(self.headers.get("X-Nom") or "photo.jpg")
                return self.envoyer_json(B.photo_auteur(nom, self.lire_corps()))
            a = B.lire_auteur()
            return self.envoyer_fichier(os.path.join(B.DOSSIER_AUTEUR, a["photo"]) if a["photo"] else None)
        if p == ["ia", "traduire"] and m == "POST":
            d = self.lire_json()
            return self.envoyer_json({"traduction": ia.traduire(d.get("texte", ""), d.get("vers", "en"))})
        # --- KDP
        if p == ["kdp", "rubriques"]:
            return self.envoyer_json({"rubriques": K.rubriques(), "ia_niveaux": K.IA_NIVEAUX})
        if p == ["kdp", "categories"]:
            return self.envoyer_json({"chemins": K.chercher((q.get("q") or [""])[0])})
        if p == ["kdp", "valider"] and m == "POST":
            d = self.lire_json()
            return self.envoyer_json({
                "categories": [{"chemin": c, "erreur": K.valider_categorie(c)} for c in d.get("categories", [])],
                "mots_cles": K.controler_mots_cles(d.get("mots_cles", ""), d.get("titre", ""))[1]})
        if p == ["kdp", "redevance"] and m == "POST":
            d = self.lire_json()
            try:
                prix = float(str(d.get("prix") or 0).replace(",", "."))
                cout = float(str(d.get("cout") or 0).replace(",", "."))
            except ValueError as e:
                raise Reponse(400, "Prix ou coût illisible.") from e
            if d.get("type") == "ebook":
                return self.envoyer_json(K.redevance_ebook(prix, d.get("marche", "amazon.fr")))
            return self.envoyer_json(K.redevance_broche(prix, cout, d.get("marche", "amazon.fr")))
        if p == ["prompts"]:
            if m == "POST":
                # « Mes prompts » : ceux que l'auteur écrit ou adapte lui-même
                d = self.lire_json()
                B.ecrire_json(MES_PROMPTS, {"prompts": d.get("prompts", [])})
            biblio = B.lire_json(os.path.join(ICI, "prompts", "bibliotheque.json"), {"etapes": []})
            biblio["mes_prompts"] = (B.lire_json(MES_PROMPTS, {}) or {}).get("prompts", [])
            return self.envoyer_json(biblio)
        # --- Mises à jour du programme (les livres ne sont jamais touchés)
        if p == ["version"]:
            return self.envoyer_json({"version": VERSION, "precedentes": B.versions_precedentes()})
        if p == ["mise-a-jour"] and m == "POST":
            return self.envoyer_json(B.installer_mise_a_jour(self.lire_corps(), VERSION_INFO))
        if p == ["revenir-version"] and m == "POST":
            return self.envoyer_json(B.revenir_version_precedente(VERSION_INFO))
        if p == ["redemarrer"] and m == "POST":
            self.envoyer_json({"ok": True})
            # Le fil principal relance après l'arrêt (voir demarrer) : un fil secondaire
            # mourrait avec le processus avant d'avoir lancé la nouvelle version.
            self.server.relancer = True
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        if p == ["sauvegarder"] and m == "POST":
            return self.envoyer_json(B.sauvegarder())
        if p == ["sauvegarde.zip"]:
            r = B.sauvegarder()
            return self.envoyer_fichier(r["fichiers"][0], telecharger=True)
        if p == ["importer"] and m == "POST":
            return self.envoyer_json({"livres": B.importer_sauvegarde(self.lire_corps())})
        if p == ["ouvrir-sauvegardes"] and m == "POST":
            os.makedirs(B.SAUVEGARDES, exist_ok=True)
            B.ouvrir_dans_explorateur(B.SAUVEGARDES)
            return self.envoyer_json({"ok": True})
        if p == ["ouvrir-bibliotheque"] and m == "POST":
            os.makedirs(B.DONNEES, exist_ok=True)
            B.ouvrir_dans_explorateur(B.DONNEES)
            return self.envoyer_json({"ok": True})
        # --- Bibliothèque
        if p == ["livres"]:
            if m == "POST":
                d = self.lire_json()
                ident = B.creer(d.get("titre"), d.get("auteur", ""), d.get("langue", "fr"),
                                d.get("format", G.FORMAT_DEFAUT), d.get("papier", G.PAPIER_DEFAUT))
                return self.envoyer_json({"id": ident})
            return self.envoyer_json({"livres": B.lister()})
        if p == ["archives"]:
            return self.envoyer_json({"archives": B.lister_archives()})
        if len(p) == 3 and p[0] == "archives" and p[2] == "restaurer" and m == "POST":
            return self.envoyer_json({"id": B.restaurer(p[1])})
        if len(p) >= 2 and p[0] == "livres":
            return self.api_livre(m, p[1], p[2:], q)
        raise Reponse(404, "Adresse inconnue.")

    def api_livre(self, m, ident, p, q):
        if not p:
            fiche = B.lire(ident)
            texte = B.lire_texte(ident)
            return self.envoyer_json({"fiche": fiche, "texte": texte, "plan": plan(texte)})
        action = p[0]
        if action == "fiche" and m == "POST":
            return self.envoyer_json({"fiche": B.enregistrer_fiche(ident, self.lire_json())})
        if action == "texte" and m == "POST":
            d = self.lire_json()
            r = B.enregistrer_texte(ident, d.get("texte", ""), forcer_copie=bool(d.get("forcer_copie")))
            r["plan"] = plan(d.get("texte", ""))
            return self.envoyer_json(r)
        if action == "dupliquer" and m == "POST":
            return self.envoyer_json({"id": B.dupliquer(ident)})
        if action == "archiver" and m == "POST":
            B.archiver(ident)
            return self.envoyer_json({"ok": True})
        if action == "historique":
            if len(p) == 2:
                return self.envoyer_json({"texte": B.lire_historique(ident, p[1])})
            return self.envoyer_json({"versions": B.historique(ident)})
        if action == "images":
            if m == "POST":
                nom = urllib.parse.unquote(self.headers.get("X-Nom") or "image.jpg")
                final = B.ajouter_fichier(ident, "images", nom, self.lire_corps())
                return self.envoyer_json({"nom": final, "images": B.lister_images(ident)})
            return self.envoyer_json({"images": B.lister_images(ident)})
        if action == "couverture":
            sous = p[1] if len(p) > 1 else ""
            if sous in ("premiere", "image_4e", "planche") and m == "POST":
                nom = urllib.parse.unquote(self.headers.get("X-Nom") or "couverture.jpg")
                base, ext = os.path.splitext(nom)
                final = B.ajouter_fichier(ident, "couverture", f"{sous}-{B.horodatage()}{ext}", self.lire_corps())
                maj = {sous: final}
                if sous == "planche":
                    maj["mode"] = "planche"
                elif sous == "premiere":
                    maj["mode"] = "images"
                elif sous == "image_4e":
                    maj["fond_4e"] = "image"
                fiche = B.enregistrer_fiche(ident, {"couverture": maj})
                info = B.info_image(os.path.join(B.dossier(ident), "couverture", final))
                return self.envoyer_json({"nom": final, "px": info["px"] if info else None, "fiche": fiche})
            if sous == "apercu" and m == "POST":
                r = P.apercu_couverture(ident)
                r.pop("png", None)
                return self.envoyer_json(r)
            if sous == "apercu.png":
                return self.envoyer_fichier(os.path.join(P.dossier_apercu(ident), "couverture.png"))
            if sous == "gabarit.png":
                return self.envoyer_fichier(P.gabarit_couverture(ident), telecharger=True)
        if action == "apercu":
            if m == "POST":
                return self.envoyer_json(P.apercu_interieur(ident))
            if len(p) == 3 and p[1] == "page":
                numero = int(p[2].split(".")[0])
                dpi = int((q.get("dpi") or [96])[0])
                dpi = max(40, min(dpi, 200))
                return self.envoyer_fichier(P.page_apercu(ident, numero, dpi), cache=True)
            if len(p) == 2 and p[1] == "manuscrit.pdf":
                return self.envoyer_fichier(os.path.join(P.dossier_apercu(ident), "manuscrit.pdf"))
        if action == "generer" and m == "POST":
            quoi = self.lire_json().get("quoi") or ["manuscrit", "couverture", "auteur", "ebook", "epub"]
            return self.envoyer_json(P.generer(ident, tuple(quoi)))
        if action == "sorties":
            return self.envoyer_json({"sorties": B.lister_sorties(ident)})
        if action == "ouvrir" and m == "POST":
            d = self.lire_json()
            cible = B.dossier(ident)
            if d.get("sortie"):
                cible = B.chemin_fichier_livre(ident, os.path.join("sorties", d["sortie"]))
            elif d.get("quoi") == "sorties":
                cible = os.path.join(cible, "sorties")
            B.ouvrir_dans_explorateur(cible)
            return self.envoyer_json({"ok": True})
        if action == "ia" and m == "POST" and len(p) == 2:
            fiche = B.lire(ident)
            texte = B.lire_texte(ident)
            if p[1] == "quatrieme":
                return self.envoyer_json({"propositions": ia.quatrieme(fiche, texte)})
            if p[1] == "amazon":
                return self.envoyer_json(ia.fiche_amazon(fiche, texte))
            if p[1] == "categories":
                return self.envoyer_json(ia.categories_kdp(fiche, texte))
        raise Reponse(404, "Adresse inconnue.")


def redemarrer(serveur):
    """Relance RAMI après une mise à jour : nouveau processus sur le nouveau code, puis sortie.

    Appelé par le fil principal, une fois le serveur arrêté et le port libéré.
    L'onglet du navigateur attend /api/ping puis se recharge tout seul.
    """
    import subprocess
    port = serveur.server_address[1]
    serveur.server_close()
    script = os.path.join(B.RACINE_APP, "rami.py")  # le dossier app/ fraîchement installé
    options = {}
    if sys.platform.startswith("win"):
        options["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([sys.executable, script, "--sans-navigateur", f"--port={port}"],
                     cwd=B.RACINE, close_fds=True, **options)
    os._exit(0)


def rami_deja_lance(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1.5) as r:
            return json.loads(r.read().decode("utf-8")).get("rami") is True
    except Exception:
        return False


def demarrer(port=PORT_DEFAUT, navigateur=True):
    for essai in range(port, port + 20):
        if rami_deja_lance(essai):
            if navigateur:
                webbrowser.open(f"http://127.0.0.1:{essai}/")
            print(f"RAMI tourne déjà : http://127.0.0.1:{essai}/")
            return None
        try:
            serveur = ThreadingHTTPServer(("127.0.0.1", essai), Gestionnaire)
        except OSError:
            continue
        serveur.daemon_threads = True
        url = f"http://127.0.0.1:{essai}/"
        logging.info("RAMI %s démarré sur %s, livres dans %s", VERSION, url, B.DONNEES)
        print(f"RAMI est ouvert : {url}")
        print("Fermez avec le bouton « Quitter » de l'interface.")
        os.makedirs(B.DONNEES, exist_ok=True)
        if navigateur:
            threading.Timer(0.8, lambda: webbrowser.open(url)).start()
        serveur.serve_forever()
        logging.info("RAMI arrêté")
        if getattr(serveur, "relancer", False):
            logging.info("Relance après mise à jour")
            redemarrer(serveur)
        return serveur
    print("Aucun port libre entre 8770 et 8789.")
    return None


if __name__ == "__main__":
    port = PORT_DEFAUT
    sans_nav = "--sans-navigateur" in sys.argv
    for a in sys.argv[1:]:
        if a.startswith("--port="):
            port = int(a.split("=", 1)[1])
    demarrer(port, navigateur=not sans_nav)
