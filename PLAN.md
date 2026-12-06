# RAMI : atelier de mise en page de livres, 100 % local

Plan de conception, 12/10/2026. **Réalisé le jour même** : la documentation technique de ce qui a été construit est dans [README.md](README.md). Les écarts entre ce plan et la réalisation sont listés au § 6.

## 1. Ce que l'outil fait (vu par Rami)

1. Il ouvre l'outil (double-clic sur « Lancer RAMI »). Une page s'ouvre dans son navigateur,
   servie par son propre ordinateur. Aucune connexion internet, aucun compte, aucune base distante.
2. **Bibliothèque** : la liste de ses livres (couverture miniature, titre, format, nombre de
   pages, état : brouillon / maquette / couverture / prêt pour KDP). Créer, dupliquer, archiver.
3. **Fiche du livre** : titre, sous-titre, auteur, format (**6×9 ou 170×244, rien d'autre**),
   papier (crème ou blanc), ISBN facultatif, dédicace, mentions de copyright, langue.
4. **Texte** : il colle son texte brut (Word, LibreOffice, mail). L'outil nettoie
   (typographie française, espaces insécables, guillemets « », apostrophes, points de
   suspension, lignes vides en trop) et détecte les chapitres (« Chapitre 1 », « I. », lignes
   courtes isolées). Il corrige ou valide le découpage dans un plan à gauche.
5. **Illustrations** : il place le curseur, clique « Insérer une image », choisit le fichier,
   tape la légende, choisit la taille (pleine largeur, demi-largeur, pleine page). L'outil
   contrôle la résolution **immédiatement** (vert / orange / rouge) et dit combien de pixels
   il faudrait.
6. **Aperçu** : le livre affiché en doubles pages, tel qu'il sortira (c'est le vrai PDF
   rendu en images, pas une imitation). Il feuillette, repère un problème, retourne au texte.
7. **Couverture** : un assistant qui calcule tout à partir du format, du papier et du nombre
   de pages réel : dimensions de la planche, largeur de tranche, pixels exigés, zone du
   code-barres. Il téléverse son image de 1re, écrit sa 4e, l'outil compose la planche.
8. **Sorties**, toujours en nouveaux fichiers datés, jamais par-dessus les précédents :
   - PDF manuscrit KDP (intérieur à téléverser chez Amazon) ;
   - PDF couverture KDP (planche 1re + tranche + 4e) ;
   - PDF auteur (1re + intérieur + 4e en un seul fichier, pour relire ou imprimer chez soi) ;
   - JPG couverture ebook (1600 × 2560 px).
9. **Vérification avant KDP** : une liste de contrôles automatiques, chacun vert ou rouge
   avec l'explication en clair.

## 2. Architecture recommandée

| Couche | Choix | Pourquoi |
|---|---|---|
| Moteur de mise en page | **Python + fpdf2 + Pillow** | C'est la technologie des moteurs `TEMPLATE_KDP_6x9.py` et `TEMPLATE_KDP_170x244.py` : des mois de corrections KDP déjà payées (veuves, orphelines, chapitres en recto, notes, tableaux sans mots coupés, légendes). |
| Aperçu | **PyMuPDF** : PDF → PNG par page | L'aperçu est le PDF réel, donc zéro écart entre ce qu'il voit et ce qu'il envoie. |
| Assemblage PDF auteur | **pypdf** | Même méthode que `scripts-py/moteurs/edition_auteur.py`. |
| Serveur local | **http.server** (bibliothèque standard) sur `127.0.0.1` uniquement | Inaccessible depuis le réseau, et une dépendance de moins à embarquer (FastAPI prévu au départ, abandonné). |
| Interface | **HTML + JS simple** (pas de build Node) | Rien à compiler chez Rami ; une seule installation (Python). |
| Stockage | **Un dossier par livre**, fichiers lisibles | Il peut sauvegarder sur clé USB, copier, m'envoyer un livre en ZIP. Pas de base de données à corrompre. |
| Polices | EB Garamond (licence OFL, déjà dans `scripts-py/fonts/`) | Libre de diffusion, rendu livre. |

### Pourquoi une copie autonome du moteur, pas un lien vers le pipeline

Les moteurs actuels lisent l'identité dans Supabase, écrivent dans le dépôt
`LIVRES-01-pdf-auteur-kdp`, ajoutent la page « Un mot de l'éditeur » Blackbird et la bio
du catalogue. Rien de cela ne doit exister chez Rami. On extrait donc dans `RAMI/moteur/`
une **version autonome** : mêmes règles de composition, entrées lues dans `livre.json`,
aucune maison d'édition, aucune base. Les deux moteurs vivront ensuite séparément ; une
correction importante faite d'un côté se reporte à la main de l'autre.

### Arborescence prévue (la réelle est dans README.md)

```
RAMI/
  PLAN.md                  (ce fichier)
  Lancer-RAMI.(sh|bat|command)
  app/
    serveur.py             API locale (FastAPI)
    moteur/
      interieur.py         composition du PDF manuscrit (6×9 et 170×244)
      couverture.py        planche KDP + JPG ebook
      edition_auteur.py    assemblage 1re + intérieur + 4e
      gabarits.py          TOUS les chiffres KDP, une seule source
      nettoyage.py         typographie, détection des chapitres
      controles.py         vérifications avant KDP
    interface/             index.html, styles, scripts
    polices/
  Livres/                  (chez Rami, à côté de l'outil)
    <titre-du-livre>/
      livre.json           fiche : titre, format, papier, chapitres, réglages
      texte.md             le texte, une seule source
      images/              illustrations originales, jamais retouchées
      couverture/          image de 1re, fond de 4e éventuel
      sorties/2026-10-12_14h05/   un dossier daté par génération
```

## 3. Les gabarits (chiffres intégrés à l'outil et affichés dans le guide)

Source : règles d'impression Amazon KDP, déjà appliquées par `couverture_kdp.py`.
Résolution exigée partout : **300 dpi**.

### Formats intérieurs

| | 6×9 | 170×244 |
|---|---|---|
| Page finie | 152,4 × 228,6 mm | 170 × 244 mm |
| Page avec fond perdu (image jusqu'au bord) | 155,6 × 235 mm | 173,2 × 250,4 mm |
| Image pleine page, sans fond perdu | 1800 × 2700 px | 2008 × 2882 px |
| Image pleine page, avec fond perdu | 1838 × 2775 px | 2045 × 2957 px |
| Image pleine largeur de texte (minimum) | ≈ 1450 px de large | ≈ 1650 px de large |
| Image demi-largeur (minimum) | ≈ 725 px de large | ≈ 825 px de large |

### Marges intérieures (gouttière) selon le nombre de pages

| Pages | Gouttière minimum KDP |
|---|---|
| 24 à 150 | 9,6 mm |
| 151 à 300 | 12,7 mm |
| 301 à 500 | 15,9 mm |
| 501 à 700 | 19,1 mm |
| 701 à 828 | 22,3 mm |

Marge extérieure, haut et bas : 6,4 mm minimum sans fond perdu, 9,6 mm avec. L'outil prend
des marges confortables au-dessus de ces minima (le moteur actuel : 20 mm de gouttière,
13 mm à l'extérieur), et refait le calcul si la pagination franchit un seuil.

Pagination autorisée : 24 pages minimum ; maximum 828 en papier blanc, 776 en crème.

### Couverture imprimée

- Épaisseur par page : crème 0,0635 mm, blanc 0,0572 mm. Tranche = pages × épaisseur.
- Largeur de la planche = 3,175 + 4e + tranche + 1re + 3,175 mm ; hauteur = page + 6,35 mm.
- Texte sur la tranche seulement à partir de 80 pages (règle KDP), titre seul.
- Code-barres : KDP réserve 50,8 × 30,5 mm en bas à droite de la 4e ; rien d'important dessous.
- Exemple 6×9, 200 pages crème : tranche 12,7 mm, planche 323,9 × 235 mm =
  **3825 × 2775 px**. Image de 1re seule : **1838 × 2775 px**.
- Exemple 170×244, 200 pages crème : planche 359,1 × 250,4 mm = **4241 × 2957 px**.
  Image de 1re seule : **2045 × 2957 px**.
- Une couverture ne se recadre jamais : elle se pose entière, le manque comblé par la
  couleur de ses bords (règle COVER-FIT-NO-CROP du pipeline, reprise telle quelle).

### Couverture ebook

JPG 1600 × 2560 px (rapport 1,6), RVB.

Le **guide intégré** reprend ces tableaux, mais calculés pour son livre : il voit « pour
votre livre de 212 pages en crème, il faut une image de 1re de 1838 × 2775 px ; la vôtre
fait 1024 × 1536, soit 170 dpi : trop faible, elle sera floue ».

## 4. Contrôles automatiques avant KDP

- format et papier dans la liste autorisée ;
- pagination entre 24 et le maximum du papier ;
- gouttière conforme au nombre de pages réel ;
- chaque image ≥ 300 dpi à sa taille imprimée (sinon : nom de l'image, dpi réel, pixels requis) ;
- images intérieures converties en niveaux de gris (intérieur noir et blanc) ;
- polices incorporées au PDF ;
- aucun mot coupé dans une cellule de tableau (règle du 24/09/2026) ;
- chapitres qui commencent en page impaire, pas de page blanche en fin de chapitre de trop ;
- tranche : texte présent seulement à partir de 80 pages ;
- rien de lisible dans la zone du code-barres ;
- couverture calculée sur la **pagination réelle** du dernier PDF manuscrit (sinon la tranche
  est fausse : alerte rouge si le manuscrit a été régénéré après la couverture).

## 5. Phases de réalisation

Chaque phase se termine par un outil utilisable et vérifié (rendu PNG des pages contrôlé).

| Phase | Contenu | Résultat |
|---|---|---|
| 1. Socle | arborescence, `gabarits.py`, serveur local, lanceur, stockage par dossier | l'outil s'ouvre, crée et liste des livres |
| 2. Moteur intérieur | extraction autonome du moteur 6×9 et 170×244 : page de titre, copyright, dédicace, sommaire, chapitres, folios, en-têtes | PDF manuscrit KDP conforme depuis un `texte.md` |
| 3. Saisie | coller, nettoyer, détecter et ajuster les chapitres, sauvegarde automatique | le texte collé devient un livre |
| 4. Aperçu | rendu PNG en doubles pages, régénération en quelques secondes, retour au passage du texte | il voit son livre |
| 5. Illustrations | insertion au curseur, légende, trois tailles, contrôle dpi en direct, passage en gris | livres illustrés |
| 6. Couverture | assistant de gabarit, téléversement 1re, saisie 4e, tranche auto, PDF planche + JPG ebook | couverture prête KDP |
| 7. PDF auteur et contrôles | assemblage 1re + intérieur + 4e, panneau de vérification | les quatre sorties + feu vert |
| 8. Guide et livraison | guide intégré (tailles, documents, pas à pas KDP), mode d'emploi, paquet pour son système | outil remis à Rami |

Les phases 1 et 2 sont le cœur : avec elles seules on sort déjà un PDF KDP valable.

## 6. Décisions prises

- **12/10/2026, formats** : confirmé par Rami, deux formats seulement, **6×9 et 170×244**.
  Aucun autre format dans l'outil, ni dans le menu ni dans le moteur.
- **12/10/2026, système** : **Windows**. Livraison en dossier autonome construit avec
  PyInstaller (Python embarqué, rien à installer chez lui), lancé par un raccourci
  « Lancer RAMI » qui ouvre le navigateur. Conséquences : chemins avec `pathlib` partout
  (jamais de `/` codé en dur), noms de fichiers sans caractères interdits sous Windows
  (`< > : " / \ | ? *`), encodage UTF-8 explicite à chaque lecture et écriture, port local
  choisi automatiquement s'il est occupé. Développé et testé sous Linux, puis construit et
  essayé sous Windows avant remise.
- **12/10/2026, langues** : livres en **français et en anglais**, **pas d'arabe**. La langue
  se choisit par livre dans sa fiche et décide :
  - la typographie du nettoyage : en français espaces insécables avant `: ; ! ?`, guillemets
    « » ; en anglais pas d'espace avant la ponctuation, guillemets “ ” ;
  - les libellés imprimés : « Chapitre / Chapter », « Table des matières / Contents »,
    « Tous droits réservés / All rights reserved », page de copyright ;
  - la césure, si elle est activée, selon la langue.
  L'interface de l'outil reste en français.
- **12/10/2026, intérieur** : **noir et blanc seulement** (papier crème ou blanc). Toute
  illustration intérieure est convertie en niveaux de gris à la composition ; l'aperçu
  la montre déjà en gris pour qu'il n'ait pas de surprise. La couverture reste en couleur.

- **12/10/2026, éditeur** : **aucun nom d'éditeur**. La page de copyright porte le nom de
  l'auteur, « Tous droits réservés », l'ISBN s'il y en a un et des mentions libres.
- **12/10/2026, emplacement** : l'outil reste dans `presses-atelier/RAMI/` tant qu'il est en
  développement ; il deviendra un dépôt séparé quand il sera entièrement terminé.
- **12/10/2026, IA** : **sans IA de base**, avec une clé DeepSeek facultative pour quatre
  aides : relecture orthographique, 4e de couverture, description Amazon, mots-clés.
- **12/10/2026, emballage Windows** : Python officiel « embarquable » + roues Windows
  décompressées, construit depuis Linux par `construire_windows.py`, au lieu de PyInstaller
  (qui ne sait construire un .exe Windows que sous Windows).
- **12/10/2026, ajout** : l'ebook Kindle (EPUB 3) et sa couverture JPG, pour que la chaîne
  couvre aussi l'ebook.

## 7. À TRANCHER

Rien en suspens au 12/10/2026. Reste à faire : essayer le paquet sur un vrai Windows avant
de le remettre à Rami (voir REPRISE.md).
