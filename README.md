# RAMI : atelier de livres pour Amazon KDP

> **English summary.** RAMI is a free, 100 % local book layout and management tool for
> self-published authors on Amazon KDP (Windows package, no install, no account, no database).
> Paste your text, RAMI typesets it like a real book, shows it page by page, builds the cover
> with the exact KDP spine width, and produces everything KDP asks for: interior PDF, cover PDF,
> Kindle EPUB and ebook cover. Optional AI helpers (DeepSeek key) for proofreading, back cover,
> Amazon description, keywords and categories. Interface and documentation in French.

![La bibliothèque de RAMI](documentation/captures/readme/1-bibliotheque.png)

## En images

Captures faites sur des livres de démonstration fictifs.

| | |
|---|---|
| **Le texte.** On colle son texte : RAMI repère les chapitres, corrige la typographie (espaces insécables, guillemets) et range tout dans un classeur à glisser. | **L'aperçu.** Le livre tel qu'il sera imprimé, en double page, avec les contrôles KDP (marges, nombre de pages, images trop petites). |
| ![Onglet Texte](documentation/captures/readme/2-texte.png) | ![Onglet Aperçu](documentation/captures/readme/4-apercu.png) |
| **La couverture.** Tranche calculée sur le vrai nombre de pages, fond perdu, zone du code-barres : la planche est conforme avant l'envoi. | **Les fichiers.** Un clic fabrique le PDF intérieur, le PDF de couverture, l'EPUB Kindle, sa couverture et un PDF pour relire. Chaque fabrication est gardée dans un dossier daté. |
| ![Onglet Couverture](documentation/captures/readme/5-couverture.png) | ![Onglet Fichiers](documentation/captures/readme/6-fichiers.png) |
| **Le formulaire KDP.** Chaque champ du site d'Amazon, dans l'ordre, avec un bouton « Copier » et une case « fait ». | **La fiche et le guide.** Titre, format, papier, pages de début et de fin ; puis un guide calculé pour ce livre précis. |
| ![Onglet Formulaire KDP](documentation/captures/readme/7-kdp.png) | ![Onglet Fiche](documentation/captures/readme/3-fiche.png) |

RAMI est un logiciel **local** de mise en page et de gestion de livres, fait pour Rami, un
auteur indépendant sous Windows. Il colle son texte (Word, LibreOffice, ChatGPT, Claude),
RAMI le met en page comme un vrai livre. Il voit le livre page par page, place ses
illustrations, compose sa couverture, puis fabrique tout ce qu'Amazon KDP demande : le PDF
intérieur, le PDF de couverture, l'ebook Kindle et sa couverture. Le PDF « auteur » sert à
relire.

- **100 % local** : aucun compte, aucun serveur, aucune base de données. Les livres sont des
  dossiers de fichiers lisibles sur son ordinateur.
- **Rien à installer** sous Windows : le paquet embarque Python et ses bibliothèques.
- **Sans IA de base.** Avec une clé DeepSeek facultative, six aides apparaissent : relecture,
  4e de couverture, description Amazon et mots-clés, catégories KDP, traduction de la
  biographie.
- **Rien ne s'efface jamais** : chaque fabrication, sauvegarde ou mise à jour s'écrit dans un
  nouveau fichier daté.

Décisions de Rami, prises le 12/10/2026 :
- **deux formats** seulement, 6 × 9 pouces et 17 × 24,4 cm ;
- **intérieur en noir et blanc**, sur papier crème ou blanc ;
- **livres en français et en anglais** ;
- **pas de nom d'éditeur**.

Sommaire :
1. [Ce que fait RAMI](#1-ce-que-fait-rami)
2. [Installer chez Rami (Windows)](#2-installer-chez-rami-windows)
3. [Sauvegarde et mises à jour : les garanties](#3-sauvegarde-et-mises-à-jour--les-garanties)
4. [Développer RAMI (Linux)](#4-développer-rami-linux)
5. [Livrer une version](#5-livrer-une-version)
6. [Architecture](#6-architecture)
7. [Le texte : balisage et Markdown d'IA](#7-le-texte--balisage-et-markdown-dia)
8. [Le moteur de mise en page](#8-le-moteur-de-mise-en-page)
9. [La couverture](#9-la-couverture)
10. [Le formulaire KDP, les catégories, les redevances](#10-le-formulaire-kdp-les-catégories-les-redevances)
11. [DeepSeek (facultatif)](#11-deepseek-facultatif)
12. [Les prompts IA](#12-les-prompts-ia)
13. [Les données sur le disque](#13-les-données-sur-le-disque)
14. [L'API locale](#14-lapi-locale)
15. [Limites connues](#15-limites-connues)
16. [Origine, licences, historique](#16-origine-licences-historique)

---

## 1. Ce que fait RAMI

Une page web servie par le programme lui-même, sur `http://127.0.0.1:8770/`, invisible
depuis le réseau. Toutes les fenêtres de dialogue sont propres à RAMI : aucune
`alert`, `confirm` ni `prompt` du navigateur.

**Bibliothèque** : la liste des livres, avec leur couverture, leur format, le nombre de mots
et de pages, et leur état (brouillon, relecture… publié). On peut créer, dupliquer, archiver
ou restaurer un livre ; un livre archivé est déplacé, jamais effacé. On y trouve aussi « Ma
biographie », le bandeau de rappel de sauvegarde et le dossier des livres.

**Un livre, neuf onglets :**

| Onglet | Rôle |
|---|---|
| 1 · Fiche | Titre, sous-titre, auteur, langue, format, papier, ISBN, dédicace, mentions de copyright. Choix de la bio de fin (« Ma biographie », bio propre au livre, ou aucune), « Du même auteur », description Amazon, mots-clés, notes. Réglages : table des matières au début ou à la fin, avec ou sans les intertitres ; taille du texte ; chapitres sur page de droite ; titres courants ; césure ; lecture des lignes « - » (dialogue ou liste). |
| 2 · Texte | Classeur à la Scrivener, avec trois vues : **Ce chapitre** (un chapitre à la fois, avec titre, étiquette, état, résumé, Scinder, Fusionner, Supprimer), **Tout le livre**, **Tableau de liège** (une fiche par chapitre). Les chapitres se déplacent au glisser-déposer. « Coller un texte… » nettoie la typographie, repère les chapitres et comprend le Markdown d'IA. Barre d'outils : intertitre, scène, saut de page, citation, image, italique, gras, typographie, versions (copie du texte toutes les 10 min), mémo, relecture DeepSeek. |
| 3 · Illustrations | Ajout d'images par glisser-déposer. Pixels conseillés pour ce livre, et résolution à chaque taille (pleine largeur, demi-largeur, page entière) en vert, orange ou rouge. Chaque image dit si elle est déjà placée dans le texte. |
| 4 · Aperçu | Le vrai PDF, rendu page par page : double page, une page, ou **Toutes les pages** en miniatures. Saut direct à un chapitre. Liste des problèmes, avec un lien vers la ligne fautive du texte. |
| 5 · Couverture | Dimensions calculées sur la pagination réelle, et gabarit PNG à télécharger. Deux modes : « image de 1re + 4e composée » (titre posé sur l'image si besoin, accroche et texte de 4e, couleurs automatiques ou choisies) ou « planche complète » dessinée sur le gabarit. Aperçu avec les repères de coupe, de tranche, de sécurité et du code-barres. |
| 6 · Fichiers | « Fabriquer » : manuscrit KDP, couverture KDP, PDF auteur, couverture ebook JPG, EPUB Kindle, dans un dossier daté. Contrôles avant KDP en vert, orange ou rouge. Historique des fabrications. |
| 7 · Formulaire KDP | Les pages de KDP champ par champ (détails, contenu, prix), l'ebook et Author Central, avec Copier et une case « fait » sur chaque ligne. Sélecteur des catégories réelles d'amazon.fr, calcul de la redevance. |
| 8 · Guide | Tous les chiffres du livre (formats, marges, pixels, couverture), le pas-à-pas KDP pour le broché et l'ebook, les conseils de sauvegarde, le mémo du balisage. |
| 9 · Prompts IA | 59 consignes prêtes à copier dans ChatGPT ou Claude, sur 22 étapes du livre, remplies avec la fiche du livre. « Mes prompts » permet de les adapter ou d'en écrire. |

En haut de l'écran, toujours visibles : **Sauvegarder** (avec un point rouge si la sauvegarde
est en retard), **Réglages** (clé DeepSeek, second dossier de sauvegarde, restauration, mise
à jour du programme) et **Quitter** (qui propose de sauvegarder avant).

## 2. Installer chez Rami (Windows)

Le paquet `RAMI-windows-<date>.zip` (environ 43 Mo) contient :

```text
RAMI/
  Lancer RAMI.bat                        ouvre RAMI dans le navigateur, sans fenêtre noire
  Lancer RAMI (diagnostic).bat           même chose, avec une fenêtre qui montre les erreurs
  Créer un raccourci sur le bureau.bat
  LISEZ-MOI.txt                          mode d'emploi pour Rami
  app/                                   le programme
  python/                                Python 3.14 officiel « embarquable » + bibliothèques
```

1. Décompresser dans **Documents** (pas dans Program Files : RAMI doit pouvoir écrire dans
   son dossier).
2. « Créer un raccourci sur le bureau.bat », une seule fois.
3. Lancer depuis le raccourci. Si SmartScreen affiche « Windows a protégé votre ordinateur » :
   « Informations complémentaires », puis « Exécuter quand même ».

`Livres/`, `Sauvegardes/` et `reglages.json` se créent au premier lancement, à côté de `app/`.
En cas de problème, « Lancer RAMI (diagnostic) », et le fichier `rami.log` du dossier.

## 3. Sauvegarde et mises à jour : les garanties

**Le programme et les données sont séparés.** Les livres (`Livres/`), les sauvegardes
(`Sauvegardes/`) et les réglages (`reglages.json`) sont à côté de `app/`. Aucun zip livré ne
contient ces dossiers.

**Sauvegarde** (bouton en haut, ou bandeau de la bibliothèque) :
- un zip daté de tout `Livres/` (sans les caches), écrit dans `Sauvegardes/` ;
- **en double** dans un second dossier choisi dans les Réglages : clé USB, disque externe ou
  OneDrive ;
- un rappel après 7 jours sans sauvegarde, et une proposition en quittant ;
- un téléchargement possible depuis le navigateur ;
- la restauration (Réglages, « Restaurer une sauvegarde ») remet les livres à côté de
  l'existant, avec « (restauré) » dans le titre, sans jamais rien écraser ;
- « Mes prompts », la biographie et sa photo font partie de la sauvegarde.

**Mise à jour du programme** (Réglages, « Installer une mise à jour… »), avec le petit zip
`RAMI-mise-a-jour-<version>-<date>.zip` d'environ 1 Mo :
1. RAMI vérifie que c'est une mise à jour RAMI compatible : même Python et mêmes
   bibliothèques, d'après l'empreinte de `requirements.txt` dans `app/version.json`. Sinon il
   refuse et dit qu'il faut le paquet complet. Un zip de sauvegarde, ou un zip qui contient
   `Livres/`, est refusé sans rien toucher.
2. Il **sauvegarde tous les livres**.
3. Il extrait la nouvelle version dans `app-nouvelle/`, range l'ancien `app/` dans
   `anciennes-versions/app-<version>-<date>/` (jamais effacé), puis installe le nouveau. En
   cas d'échec, l'ancien reprend sa place.
4. Il **redémarre seul** : la page attend le nouveau serveur, puis se recharge.
5. « Revenir à la version précédente » remet la dernière version rangée, après une sauvegarde.

Le piège à éviter, écrit dans le LISEZ-MOI : décompresser un paquet **complet** dans un
**autre** dossier. Rami ouvrirait alors un RAMI vide, ses livres étant restés dans l'ancien
dossier.

**Règle de compatibilité pour toute version future** :
- ne jamais renommer ni supprimer un champ de `livre.json`, ni une balise du texte ;
- seulement en ajouter, avec une valeur par défaut : `livres.lire()` complète les anciennes
  fiches, et `kdp.fiche_par_defaut()` fait de même pour le bloc KDP ;
- monter `version` dans `app/version.json` à chaque livraison.

Ces garanties sont vérifiées par l'essai automatique (§ 4) : livres identiques après une
mise à jour, sauvegarde faite avant, refus d'un faux paquet, retour arrière.

## 4. Développer RAMI (Linux)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python app/rami.py                       # ouvre http://127.0.0.1:8770/
.venv/bin/python app/rami.py --sans-navigateur --port=8799
.venv/bin/python essais/essai_complet.py           # doit finir par « Tout est bon. »
```

`essais/essai_complet.py` rejoue toute la chaîne dans un dossier temporaire, sans toucher
au vrai `Livres/` :
- livres en français (6 × 9) et en anglais (17 × 24,4) ;
- collage d'un texte brut et d'un Markdown d'IA ;
- images nette, floue et absente ;
- les cinq fichiers fabriqués (dimensions, pagination paire, EPUB valide) ;
- biographie FR/EN, catégories KDP, redevances ;
- sauvegarde et restauration, mise à jour et retour arrière.

Variables d'environnement, pour les essais :

| Variable | Rôle |
|---|---|
| `RAMI_LIVRES` | dossier des livres (défaut : `Livres/` à côté de `app/`) |
| `RAMI_REGLAGES` | fichier de réglages (défaut : `reglages.json`) |
| `RAMI_SAUVEGARDES` | dossier des sauvegardes (défaut : `Sauvegardes/`) |
| `RAMI_DEEPSEEK_URL` | URL d'un **faux serveur DeepSeek local**, pour tester les aides sans dépenser |

Ne jamais tester DeepSeek avec la clé d'un autre projet. Pour les essais, utiliser un faux
serveur compatible `/chat/completions` qui renvoie du JSON.

Après toute modification : l'essai complet, puis un coup d'œil aux pages rendues en PNG
(Aperçu). Une composition ne se juge pas au journal.

## 5. Livrer une version

```bash
.venv/bin/python essais/essai_complet.py
.venv/bin/python construire_windows.py                 # paquet complet (première installation)

# plus tard, pour une nouvelle version :
#   monter "version" dans app/version.json (ex. 1.1 -> 1.2), puis
.venv/bin/python construire_windows.py --mise-a-jour   # mise à jour légère, app/ seul
```

La mise à jour légère est refusée si la version n'a pas été montée : un paquet de la même
version que ce que Rami a déjà ne servirait à rien.

Le script construit **depuis Linux**, sans Windows ni PyInstaller (qui ne fabrique un `.exe`
que sous Windows) :
- il télécharge le Python officiel embarquable (`python-3.14.4-embed-amd64.zip`) ;
- il télécharge les roues Windows officielles des bibliothèques (`pip download --platform
  win_amd64`), aux versions figées dans `requirements.txt`, et les décompresse dans
  `python/Lib/site-packages` ;
- il réécrit `python314._pth` pour que `site-packages` soit lu ;
- il écrit les lanceurs `.bat` (CRLF, cp1252) et le LISEZ-MOI (UTF-8 avec BOM) ;
- il met à jour l'empreinte des bibliothèques dans `app/version.json`.

Selon l'option, il produit dans `dist/` (jamais par-dessus un fichier existant : suffixe `-2`, `-3`…) :
- `RAMI-windows-<date>.zip` : le paquet complet, pour une première installation ou un
  changement de bibliothèques ;
- `RAMI-mise-a-jour-<version>-<date>.zip` : seulement `app/`, à installer depuis les
  Réglages.

`dist/` et `construction/` ne sont pas versionnés.

## 6. Architecture

```text
app/
  rami.py                  serveur local (http.server de la bibliothèque standard), 127.0.0.1 seulement ;
                           lancement, relance après mise à jour, journal rami.log
  version.json             version du programme + empreinte des bibliothèques
  interface/               index.html, app.js, style.css : une page, sans compilation ni framework
  polices/                 EB Garamond (licence OFL)
  prompts/bibliotheque.json   59 prompts, 22 étapes
  kdp/categories-amazon-fr.json   4 607 chemins du sélecteur KDP amazon.fr
  moteur/
    gabarits.py            TOUS les chiffres KDP : formats, papiers, marges, tranche, pixels, ebook
    texte.py               lecture du balisage en blocs ; découpage en sections ; styles en ligne
    nettoyage.py           texte collé : typographie FR/EN, chapitres, Markdown d'IA, lignes coupées
    interieur.py           composition du PDF intérieur (fpdf2)
    couverture.py          planche KDP, image ebook, gabarit PNG, pages du PDF auteur
    epub.py                ebook EPUB 3
    production.py          fabrication datée, aperçu, contrôles avant KDP, résolution de la bio
    livres.py              bibliothèque, historique, images, sauvegardes, biographie, mises à jour
    kdp.py                 catégories (validation), mots-clés, redevances, champs du formulaire
    ia.py                  aides DeepSeek (urllib)
essais/essai_complet.py    essai de bout en bout
construire_windows.py      paquets Windows (complet et mise à jour)
requirements.txt           fpdf2, Pillow, pypdf, PyMuPDF, pyphen (+ fonttools, defusedxml), versions figées
PLAN.md, REPRISE.md        plan d'origine, journal et décisions
```

**Bibliothèques** :
- fpdf2 compose les PDF ;
- Pillow traite les images ;
- pypdf assemble le PDF auteur ;
- PyMuPDF rend l'aperçu en PNG et contrôle les polices ;
- pyphen fournit la césure française et anglaise.

Le serveur et l'appel à DeepSeek n'utilisent que la bibliothèque standard.

**Principes** :
- `gabarits.py` est la seule source des chiffres : le guide affiche ce que le moteur applique.
- Le texte d'un livre est **un seul fichier** (`texte.md`). Le classeur le découpe dans
  l'interface (`decouper` / `assembler` dans `app.js`) sans jamais créer d'autre source.
- Toute écriture de JSON est atomique (fichier `.tmp` puis renommage).
- Les opérations lourdes (scinder, fusionner, supprimer, déplacer, coller en remplacement,
  restaurer une version) forcent une copie du texte dans l'historique.

## 7. Le texte : balisage et Markdown d'IA

Une ligne = un paragraphe ; les lignes vides ne comptent pas.

| Écrit | Résultat |
|---|---|
| `# Titre` | chapitre, sur une nouvelle page (de droite par défaut) |
| `# Chapitre 3 \| Le retour` | chapitre avec étiquette en petites capitales au-dessus du titre |
| `## Intertitre` / `### Sous-titre` | intertitre en gras / sous-titre en italique |
| `[[partie: Première partie : L'ombre]]` | page de partie, seule sur sa page de droite |
| `***` `---` `___` `* * *` `⁂` | saut de scène |
| `[[saut de page]]` | page suivante |
| `[[image: carte.jpg \| pleine\|demi\|page \| Légende]]` | illustration (bouton « Image… ») |
| `> texte` | citation en retrait, italique |
| `- point`, `* point`, `1. point` | listes ; deux espaces devant = sous-liste |
| `\| a \| b \|` (+ `\|---\|` sous la 1re ligne) | tableau (avec en-tête) |
| `*i*` `_i_` `**g**` `__g__` `***gi***` | italique, gras, gras italique |
| `[texte](url)`, `` `code` ``, `~~barré~~` | deviennent du texte simple (livre imprimé) |
| `%% note` | jamais imprimé ; `%% résumé : …` et `%% état : …` sous un titre = fiche du classeur |

**Collage depuis ChatGPT ou Claude** (`nettoyage.normaliser_titres`) :
- si l'IA a mis un seul `#` (le titre du livre) puis des `##` qui ressemblent à des chapitres,
  les `##` deviennent les chapitres et le `#` devient une note `%% titre d'origine` ;
- une ligne entièrement en gras devient un titre ;
- les émojis sont retirés et comptés, car aucune police de livre ne les contient ;
- typographie : en français, guillemets « », espaces insécables avant `: ; ! ?` et
  apostrophes ’ ; en anglais, guillemets “ ” et aucune espace avant la ponctuation ;
- « … » partout ; les tirets de dialogue de l'auteur ne sont pas touchés.

**Liste ou dialogue ?** Les romans français écrivent leurs répliques avec « - ». Une suite de
lignes « - … » est une **liste** si le paragraphe juste avant finit par « : » ou si un
élément contient du gras. Sinon, ce sont des **répliques** : éléments longs, ou ponctuation de
réplique (`? ! … »`, « dit-il »). Le choix se force dans la Fiche.

**Détection des chapitres** dans un texte brut : « Chapitre 1 », « CHAPITRE II »,
« Chapter 3 », « Prologue », « Épilogue », « Partie 1 », un numéro seul. Un titre posé sur la
ligne suivante est rattaché (`# Chapitre 1 | L'arrivée`).

## 8. Le moteur de mise en page

`interieur.py` compose lui-même chaque ligne, au lieu de laisser faire `multi_cell` de
fpdf2. C'est ce qui permet trois choses :
- **veuves et orphelines** : jamais une ligne seule en haut ou en bas de page ;
- l'**italique et le gras** au milieu d'une ligne justifiée ;
- la **césure** (pyphen), deux coupures de suite au plus, et les mots composés coupés à leur
  trait d'union.

Les mesures de texte sont en cache : un roman de 144 000 mots (418 pages) se compose en
3,5 s, toutes passes comprises.

- **Pages** :
  - titre, puis copyright (« © année auteur », « Tous droits réservés », ISBN, mentions,
    rappel légal) ;
  - dédicace ;
  - table des matières, avec les vrais numéros de page, et les intertitres en option ;
  - parties et chapitres sur page de droite, avec un verso blanc si besoin ;
  - « Du même auteur », puis « À propos de l'auteur » (bio, photo en gris, site) ;
  - nombre de pages total toujours pair.
- **Passes successives** : la gouttière dépend du nombre de pages (paliers KDP 150, 300,
  500, 700), et le sommaire dépend des numéros de page. Le moteur recompose jusqu'à ce que
  les deux ne bougent plus (5 passes au plus).
- **Marges** :
  - haut 18 mm, bas 20 mm, extérieur 14 mm ;
  - gouttière = minimum KDP + 7 mm, et au moins 17 mm ;
  - aucun fond perdu à l'intérieur.
- **Images** :
  - toujours passées en niveaux de gris (l'intérieur est noir et blanc), en cache ;
  - une image qui ne tient pas en bas de page part **en haut de la suivante**, et le texte
    continue ;
  - « page entière » prend la page suivante, sans titre courant ;
  - alerte sous 290 dpi (orange) et sous 200 dpi (rouge).
- **Tableaux** : texte aligné à gauche, jamais un mot coupé dans une cellule. Une colonne est
  au moins aussi large que son mot le plus long. La taille descend jusqu'à 8 pt ; au-delà,
  alerte « tableau trop large ». L'en-tête se répète en haut de page.
- **Typographie** : EB Garamond, 11 pt en 6 × 9 et 11,5 pt en 17 × 24,4, interligne 1,38 ;
  retrait de première ligne de 5 mm, sauf après un titre.
- **Titres courants** : l'auteur sur les pages de gauche, le titre sur les pages de droite,
  folio en bas ; absents des ouvertures de chapitre.

**Chiffres KDP** (`gabarits.py`) :

| | 6 × 9 | 17 × 24,4 |
|---|---|---|
| Page | 152,4 × 228,6 mm | 170 × 244 mm |
| Image pleine page | 1 800 × 2 700 px | 2 008 × 2 882 px |
| Pages | 24 à 776 (crème), 24 à 828 (blanc) | idem |

Gouttière minimum KDP : 9,6 mm jusqu'à 150 pages, puis 12,7 / 15,9 / 19,1 / 22,3 mm aux
paliers de 300, 500, 700 et 828 pages.

## 9. La couverture

`couverture.py` :
- **Planche** = fond perdu 3,175 mm + 4e + tranche + 1re + fond perdu 3,175 mm.
- **Tranche** = pages × 0,0635 mm (crème) ou 0,0572 mm (blanc).
- **Texte de tranche** à partir de 80 pages seulement (règle KDP) : il se lit de bas en haut
  en français, de haut en bas en anglais.
- Exemple, 6 × 9, 200 pages, crème : 3 825 × 2 775 px ; image de 1re seule :
  1 838 × 2 775 px.
- **Jamais de recadrage** : l'image se pose entière, centrée, et le manque prend la couleur
  moyenne de ses bords.
- **4e** :
  - zone de sécurité de 6,35 mm ;
  - le texte s'arrête au-dessus du pavé du code-barres (50,8 × 30,5 mm, en bas à droite),
    et se réduit jusqu'à 9,5 pt avant de signaler un débordement ;
  - aucun nom d'éditeur.
- **Titre sur la 1re** (option) : sur un voile dégradé, pour rester lisible sur n'importe
  quelle image.
- **Repères** (coupe, tranche, sécurité, code-barres) : dans l'aperçu et le gabarit PNG
  seulement, **jamais** dans le PDF envoyé à KDP.
- **Couverture ebook** : 1 600 × 2 560 px, en JPG. **PDF auteur** : 1re + intérieur + 4e,
  assemblés par pypdf.

## 10. Le formulaire KDP, les catégories, les redevances

`kdp.py` et l'onglet 7, d'après les étapes 08 et 10 bis de la méthode Allbird Press :

- **Catégories** :
  - trois par livre : une précise, un voisinage, un angle ; jamais une rubrique seule ;
  - on ne peut ajouter qu'un chemin qui existe dans `kdp/categories-amazon-fr.json`
    (sélecteur KDP 2024+, relevé du 30/07/2026) ;
  - DeepSeek choisit d'abord trois rubriques parmi 56, puis trois chemins dans les seuls
    chemins de ces rubriques ; tout chemin inventé est **écarté et compté** ;
  - livre anglais (amazon.com) : RAMI n'a pas l'arbre, les propositions sont marquées
    « non vérifiées ».
- **Mots-clés** : 7 au plus, 50 caractères au plus ; RAMI signale ceux qui répètent le titre.
- **Déclaration d'IA** (textes, images, traduction) : les cinq niveaux de KDP, à remplir
  honnêtement.
- **Redevance broché** = prix hors TVA livre (5,5 % en France) × taux − coût d'impression
  (recopié depuis KDP).
  - Taux : 60 % à partir de 9,99 € / 9,99 $ / 7,99 £, sinon 50 %.
  - Le prix minimum tient compte du changement de palier.
  - Exemple : 8,90 € TTC et 3,15 € d'impression donnent 1,07 €.
- **Ebook** : 70 % entre 2,99 et 12,99 (moins la livraison, environ 0,12 €/Mo), sinon 35 %.

Ces seuils ont été relevés le 12/08/2026. KDP les change parfois : l'écran dit de les
revérifier.

## 11. DeepSeek (facultatif)

- Clé à saisir dans les Réglages, enregistrée dans `reglages.json`, jamais affichée en
  entier. Modèle par défaut : `deepseek-chat`.
- Rien n'est envoyé sans clic et confirmation, et rien n'est appliqué sans le choix de
  l'auteur :
  - les corrections de relecture se cochent une à une ;
  - la 4e se choisit parmi trois propositions ;
  - les catégories se gardent ou non.
- Les six aides :
  - relecture orthographique, d'une sélection ou d'un chapitre, par morceaux d'environ
    1 800 mots ;
  - trois propositions de 4e de couverture ;
  - description Amazon, 7 mots-clés et 3 catégories ;
  - trois catégories KDP vérifiées ;
  - traduction de la biographie, du français vers l'anglais ou l'inverse.
- Erreurs traduites en clair : clé refusée, compte sans crédit, service saturé, pas
  d'internet.

## 12. Les prompts IA

`app/prompts/bibliotheque.json` contient 22 étapes et 59 prompts, de 190 à 730 mots, en
français, qui demandent la réponse dans la langue du livre. Les étapes :
1. cadrage
2. titre
3. recherche documentaire
4. personnages, lieux et chronologie
5. plan
6. guide de style et voix
7. rédaction
8. enrichir sans délayer
9. relecture de fond
10. vérification des faits
11. continuité
12. tics d'écriture d'IA
13. correction
14. 4e de couverture
15. description Amazon
16. catégories, mots-clés et formulaire KDP
17. prompt d'image de couverture
18. illustrations noir et blanc
19. traduction
20. audit final
21. promotion
22. après la publication

Ils sont tirés de la méthode et du pipeline Allbird Press (étapes, doctrines, guides de
style, modules de prompts), **sans** rien de propre aux maisons d'édition ni aux noms de
plume, et sans tiret cadratin. Les prompts de rédaction et de traduction rappellent le
balisage RAMI.

Schéma :
- `{"etapes": [{"id", "titre", "objectif", "prompts": [{"id", "titre", "quand", "texte",
  "apres"}]}]}` ;
- variables remplies depuis la fiche : `{titre}` `{sous_titre}` `{auteur}` `{langue}`
  `{format}` `{mots}` `{accroche}` `{texte_4e}` `{description}` ;
- ce que l'auteur doit fournir s'écrit `[À COMPLÉTER : …]` et apparaît surligné.

« Mes prompts » de l'auteur vivent dans `Livres/_mes-prompts.json`, et partent donc dans
les sauvegardes.

## 13. Les données sur le disque

```text
Livres/
  <identifiant>/
    livre.json            fiche (voir ci-dessous)
    texte.md              le texte, seule source du livre
    historique/           texte_<date>.md, une copie toutes les 10 minutes de travail + copies forcées
    images/               illustrations telles que fournies (jamais retouchées)
    couverture/           images de couverture telles que fournies (premiere-<date>.jpg…)
    sorties/<date>/       fichiers fabriqués + rapport.json (contrôles)
    .cache/               aperçu, images en gris : recréés à volonté
  _archives/<id>_<date>/  livres archivés
  _auteur.json, _auteur/  biographie FR/EN, site, photo
  _mes-prompts.json       prompts de l'auteur
Sauvegardes/              RAMI-sauvegarde-<date>.zip
anciennes-versions/       app-<version>-<date>/ (programme d'avant chaque mise à jour)
reglages.json             clé DeepSeek, modèle, second dossier de sauvegarde, date de dernière sauvegarde
rami.log                  journal (erreurs détaillées)
```

`livre.json` contient :
- **identité** : `titre`, `sous_titre`, `auteur`, `langue` (`fr`|`en`), `format`
  (`6x9`|`170x244`), `papier` (`creme`|`blanc`), `isbn`, `annee` ;
- **pages de début et de fin** : `dedicace`, `mentions`, `bio`, `autres_titres` ;
- **Amazon** : `description`, `mots_cles` (un par ligne) ;
- **suivi** : `notes`, `etat`, `pages` (dernière pagination), `derniere_sortie`, `cree`,
  `modifie` ;
- **`options`** : `sommaire`, `sommaire_detail`, `chapitre_recto`, `titres_courants`,
  `cesure`, `taille_corps`, `tirets`, `bio_source` ;
- **`couverture`** : `mode`, `premiere`, `titre_sur_premiere`, `fond_4e`, `couleur_4e`,
  `image_4e`, `couleur_texte`, `couleur_tranche`, `accroche`, `texte_4e`, `planche` ;
- **`kdp`** : `serie`, `numero_serie`, `numero_edition`, `droits`, `adulte`, `marche`,
  `categories`, `isbn_source`, `finition`, les champs `ia_*`, `prix_broche`,
  `cout_impression`, `prix_ebook`, `kdp_select`, `faits`.

Les fichiers fabriqués se nomment `<titre>_<FR|EN>_manuscrit_KDP.pdf`,
`…_couverture_KDP.pdf`, `…_PDF_auteur.pdf`, `…_couverture_ebook.jpg` et
`…_ebook_Kindle.epub`.

## 14. L'API locale

Tout passe par `http://127.0.0.1:<port>/api/…`, en JSON. Les envois de fichiers sont le
corps brut de la requête, avec l'en-tête `X-Nom`.

| Domaine | Routes |
|---|---|
| Général | `GET ping`, `GET version`, `POST quitter`, `POST redemarrer`, `GET gabarits?format=&papier=&pages=`, `GET formats` |
| Texte | `POST nettoyer`, `POST plan` |
| Bibliothèque | `GET/POST livres`, `GET archives`, `POST archives/<nom>/restaurer`, `POST ouvrir-bibliotheque` |
| Un livre | `GET livres/<id>`, `POST …/fiche`, `POST …/texte` (`forcer_copie`), `POST …/dupliquer`, `POST …/archiver`, `GET …/historique[/<nom>]`, `GET/POST …/images`, `POST …/couverture/<premiere\|image_4e\|planche>`, `POST …/couverture/apercu`, `GET …/couverture/apercu.png`, `GET …/couverture/gabarit.png`, `POST …/apercu`, `GET …/apercu/page/<n>.png?dpi=`, `GET …/apercu/manuscrit.pdf`, `POST …/generer` (`quoi`), `GET …/sorties`, `POST …/ouvrir`, `POST …/ia/<quatrieme\|amazon\|categories>` |
| Fichiers | `GET /fichiers/<id>/<chemin>` (refuse toute sortie du dossier du livre) |
| Auteur | `GET/POST auteur`, `GET/POST auteur/photo` |
| KDP | `GET kdp/rubriques`, `GET kdp/categories?q=`, `POST kdp/valider`, `POST kdp/redevance` |
| IA | `POST ia/relire`, `POST ia/traduire`, `GET/POST reglages`, `POST reglages/tester` |
| Prompts | `GET/POST prompts` |
| Sauvegarde | `POST sauvegarder`, `GET sauvegarde.zip`, `POST importer`, `POST ouvrir-sauvegardes` |
| Mise à jour | `POST mise-a-jour`, `POST revenir-version` |

## 15. Limites connues

- **Le paquet Windows n'a pas encore tourné sur un vrai PC Windows** : il a été construit et
  testé sous Linux. À essayer sur une machine Windows avant de le remettre.
- Pas d'arbre des catégories d'amazon.com : les livres anglais n'ont pas de validation des
  catégories.
- Les seuils de prix et de redevance datent de l'été 2026 et sont à revérifier sur KDP.
- Intérieur noir et blanc seulement (décision de Rami). Pas de fond perdu intérieur. Pas de
  livre relié.
- Pas de notes de bas de page ni d'index.
- L'aperçu se recompose à la demande (bouton « Mettre à jour »), pas à chaque frappe.

## 16. Origine, licences, historique

RAMI a été conçu le 12/10/2026 dans l'atelier Allbird Press de Guillaume Bourgogne,
puis sorti dans ce dépôt avec son historique. Il **reprend les règles** du pipeline Allbird Press, mais **pas son code** :
couverture jamais recadrée, épaisseurs KDP, réserve du code-barres, tableaux sans mot coupé,
méthode des catégories, prompts. Il ne dépend ni de Supabase, ni des maisons d'édition, ni
des scripts du pipeline. Une correction faite d'un côté se reporte à la main de l'autre.

Licence du code : MIT, voir [LICENSE](LICENSE).

Polices : EB Garamond (Georg Duffner, Octavio Pardo), SIL Open Font License 1.1, voir
`app/polices/LICENCE-POLICES.txt`.

Journal détaillé et décisions : [REPRISE.md](REPRISE.md). Plan d'origine : [PLAN.md](PLAN.md).
