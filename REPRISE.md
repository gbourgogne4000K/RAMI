# RAMI : point de reprise

À lire en premier à chaque nouvelle session sur ce dossier. Le plan d'origine est dans
[PLAN.md](PLAN.md), la documentation technique de l'outil construit dans [README.md](README.md).

## Le projet en une phrase

Un outil de mise en page et de gestion de livres, **100 % local**, pour Rami, un ami de
Guillaume : il colle son texte, l'outil le met en page, il voit le livre, insère ses
illustrations et leurs légendes, et sort le PDF manuscrit KDP, le PDF auteur et la
couverture, guidé sur toutes les tailles exigées par Amazon KDP.

Attention au nom : **Rami**, pas « Ramzi ». Le dossier s'est d'abord appelé `RAMZI` par
erreur, renommé `RAMI` le 12/10/2026.

## Journal

### 12/10/2026, session 1 : cadrage

1. Demande de Guillaume : créer dans l'atelier (`presses-atelier/`) un dossier pour cet
   outil et proposer un plan, sans encore coder.
2. Lecture de l'existant du pipeline, pour savoir ce qui se réutilise :
   - `PIPELINE/scripts/TEMPLATE_KDP_6x9.py` (3888 lignes) et `TEMPLATE_KDP_170x244.py`
     (4886 lignes) : moteurs fpdf2 + Pillow. Les fichiers du même nom dans `scripts-py/`
     ne sont que des redirections vers `PIPELINE/scripts/`.
     Fonction d'entrée : `generate_book(project_dir, livre_dir, file_order, toc_entries,
     part_titles, ...)`. Marges du 6×9 : gouttière 20 mm, extérieur 13 mm, haut et bas 18 mm.
   - `scripts-py/moteurs/couverture_kdp.py` : constantes KDP (fond perdu 3,175 mm,
     épaisseur par page crème 0,0635 mm et blanc 0,0572 mm, formats, réserve du code-barres
     38 mm, tailles de la 4e).
   - `scripts-py/moteurs/edition_auteur.py` : assemblage 1re + manuscrit + 4e avec pypdf.
   - `scripts-py/moteurs/couverture_ebook.py` : JPG ebook, mode « contenir » sans recadrage.
   - Polices : `scripts-py/fonts/` (EB Garamond, licence OFL, rediffusable).
3. Constat : ces moteurs dépendent de Supabase (identité du livre), du dépôt
   `LIVRES-01-pdf-auteur-kdp`, de la page « Un mot de l'éditeur » Blackbird et des bios
   du catalogue. Ils ne peuvent pas partir tels quels chez Rami : il faut en extraire une
   **copie autonome**.
4. Écriture de [PLAN.md](PLAN.md) : fonctionnement vu par Rami, architecture (Python +
   fpdf2 + PyMuPDF pour l'aperçu + FastAPI sur 127.0.0.1 + interface HTML sans build,
   un dossier par livre), tableaux des tailles KDP, contrôles avant KDP, 8 phases.
5. Correction du nom : `RAMZI` devient `RAMI` (dossier et texte du plan).
6. Questions transmises à Rami par Guillaume. Première réponse reçue : formats.
7. Commit et push sur `main` et sur `presses-atelier-v2`.
8. Réponses de Rami : Windows, livres en français et en anglais (pas d'arabe), intérieur
   noir et blanc. Conséquences détaillées dans PLAN.md § 6.

### 12/10/2026, session 1 (suite) : construction complète

Réponses finales : pas d'éditeur ; l'outil reste ici jusqu'à ce qu'il soit fini, puis dépôt
séparé ; complet sans IA, avec une clé DeepSeek facultative pour des aides bonus.

Construit et vérifié le jour même :

- moteur intérieur autonome (fpdf2) : lignes composées par l'outil (veuves, orphelines,
  italique justifié, césure pyphen), pages liminaires, sommaire, parties, chapitres en page
  de droite, titres courants, folios, citations, sauts de scène, images en gris flottantes,
  gouttière ajustée aux paliers KDP par passes successives ;
- couverture : planche KDP (4e composée, tranche, 1re jamais recadrée, titre facultatif sur
  l'image), mode « planche complète », gabarit PNG à dessiner, JPG ebook ;
- PDF auteur, EPUB 3 Kindle, contrôles avant KDP ;
- bibliothèque (créer, dupliquer, archiver, restaurer), historique du texte, images ;
- interface en sept onglets (Fiche, Texte, Illustrations, Aperçu, Couverture, Fichiers KDP,
  Guide), réglages DeepSeek, boîtes de dialogue maison ;
- paquet Windows construit depuis Linux : `dist/RAMI-windows-2026-10-12-2.zip` (43 Mo ; le `-2` ajoute la licence des polices, le premier zip reste à côté).

Vérifications faites : `essais/essai_complet.py` (28 contrôles, FR 6×9 et EN 170×244, tous
verts) ; parcours complet dans un navigateur (Playwright) : création, collage, plan, aperçu,
couverture, fabrication, insertion d'image, réglages ; trois aides DeepSeek testées contre un
faux serveur local (aucune dépense) et refus d'une fausse clé par le vrai DeepSeek ; gros
livre de 144 000 mots composé en 3,5 s (418 pages).

**Pas vérifié** : le paquet Windows n'a pas tourné sur un vrai Windows (aucun Windows ici).

### 12/10/2026, session 1 (suite 3) : mises à jour sans risque, dépôt séparé

- Mise à jour intégrée (Réglages, « Installer une mise à jour ») : sauvegarde des livres
  d'abord, programme seul remplacé, ancienne version gardée, redémarrage automatique, retour
  arrière ; refus d'un faux paquet ou d'un paquet qui demanderait d'autres bibliothèques.
  Testé sur une installation simulée (1.1 -> 1.2 -> 1.1, livres identiques).
- Dépôt GitHub privé `gbourgogne4000K/RAMI`, README complet, CLAUDE.md.

### 12/10/2026, session 1 (suite 2) : demandes de Guillaume après essai

- **Markdown de ChatGPT intégré d'office** : `###`, listes (et sous-listes), tableaux (jamais
  de mot coupé, règle du 24/09/2026), `---`, gras italique, liens et code en texte simple,
  émojis retirés ; `##` remontés en chapitres quand l'IA a mis un `#` unique pour le titre.
  Répliques « - … » de roman distinguées des listes.
- **Classeur façon Scrivener** dans l'onglet Texte : un chapitre à la fois, tout le livre, ou
  tableau de liège ; glisser-déposer, scinder, fusionner, supprimer, résumé et état par chapitre.
- **Aperçu « Toutes les pages »** : le livre entier en doubles pages miniatures.
- **Sommaire** : déjà automatique ; ajout du sommaire détaillé (avec les intertitres).
- **Sauvegarde en double** : bouton permanent, second dossier (clé USB), rappel après 7 jours
  et en quittant, téléchargement, restauration sans écrasement.
- **Bibliothèque de prompts** pour ChatGPT / Claude, tirée de la méthode et du pipeline de
  Guillaume, sans rien de ses maisons ni de ses plumes : onglet « Prompts IA », prompts
  remplis avec la fiche du livre, et « Mes prompts » modifiables par Rami.

- **Biographie de l'auteur** commune, en français et en anglais, avec photo, imprimée à la fin
  dans la langue du livre (ou bio propre au livre, ou aucune), traduction DeepSeek en option.
- **Onglet Formulaire KDP** : tout ce qu'il faut remplir sur KDP (broché, ebook, Author
  Central), catégories choisies dans l'arbre réel d'amazon.fr (4 607 chemins tirés du pipeline),
  trois meilleures selon DeepSeek avec garde-fou, calcul de la redevance.
- Bibliothèque de prompts : 22 étapes, 59 prompts, écrits par un agent à partir des étapes,
  doctrines, guides de style et modules de prompts du pipeline ; relus (aucune maison, plume ni
  tiret cadratin) et raccordés aux onglets de RAMI.

## Décisions prises

| Date | Décision | Source |
|---|---|---|
| 12/10/2026 | Deux formats seulement : 6×9 et 170×244, aucun autre ni dans le menu ni dans le moteur | Rami, via Guillaume |
| 12/10/2026 | Windows : dossier autonome PyInstaller, raccourci « Lancer RAMI », rien à installer | Rami, via Guillaume |
| 12/10/2026 | Livres en français et en anglais, pas d'arabe ; langue choisie par livre ; interface en français | Rami, via Guillaume |
| 12/10/2026 | Intérieur noir et blanc seulement, images passées en gris ; couverture en couleur | Rami, via Guillaume |
| 12/10/2026 | Aucun nom d'éditeur | Rami, via Guillaume |
| 12/10/2026 | Reste dans `presses-atelier/RAMI/` jusqu'à la fin du développement, puis dépôt séparé | Guillaume |
| 12/10/2026 | Complet sans IA ; clé DeepSeek facultative pour des aides bonus | Guillaume |
| 12/10/2026 | Paquet Windows par Python embarquable, construit depuis Linux (pas PyInstaller) | conception |
| 12/10/2026 | Ajout de l'ebook Kindle (EPUB + couverture JPG) | conception |
| 12/10/2026 | Outil 100 % local : aucun internet, aucun compte, aucune base distante | demande de Guillaume |
| 12/10/2026 | Moteur = copie autonome des moteurs du pipeline, sans Supabase, sans page Blackbird | conception |
| 12/10/2026 | Chaque génération va dans un dossier daté, jamais par-dessus la précédente | règle de Guillaume |

## Questions en attente

Aucune.

## Prochaine étape

1. Essayer `dist/RAMI-windows-2026-10-12-3.zip` (le plus récent : classeur, KDP, prompts, sauvegarde) sur un PC Windows : décompresser dans Documents,
   « Créer un raccourci sur le bureau.bat », lancer, faire un livre de bout en bout. En cas de
   souci : « Lancer RAMI (diagnostic).bat » et `rami.log`.
2. Remettre le zip à Rami, avec son `LISEZ-MOI.txt`.
3. Quand l'outil sera stabilisé : le sortir dans son propre dépôt.

## État git

Depuis le 12/10/2026, RAMI a son propre dépôt **privé** : https://github.com/gbourgogne4000K/RAMI
(branche `main`), cloné dans `~/Documents/production-livres/GIT-RAMI`. L'historique d'origine
(7 commits faits dans `GIT-allbirdpress-global/presses-atelier/RAMI`) y a été repris tel quel
(`git subtree split`). La copie restée dans l'atelier Allbird Press est figée : on ne travaille
plus que dans ce dépôt.

Non versionnés (`.gitignore`) : `.venv/`, `Livres/`, `Sauvegardes/`, `reglages.json`, `rami.log`,
`anciennes-versions/`, `app-nouvelle/`, `construction/`, `dist/`.
