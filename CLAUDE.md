# RAMI : consignes de travail

Outil local de mise en page de livres KDP pour Rami (ami de Guillaume ; **Rami**, pas « Ramzi »).
Tout est documenté dans [README.md](README.md) ; le journal et les décisions dans [REPRISE.md](REPRISE.md).
Lire les deux avant toute modification.

## Règles

- Dépôt **public** `gbourgogne4000K/RAMI` (depuis le 06/12/2026, licence MIT), on travaille et on pousse directement sur `main`.
- Dépôt public : jamais de clé, de livre réel de Rami, d'adresse mail ou de chemin personnel dans un commit. Commits signés avec l'adresse anonyme GitHub (`git config user.email` du dépôt).
- Après toute modification : `.venv/bin/python essais/essai_complet.py` doit finir par « Tout est bon. »,
  puis contrôle visuel (rendu PNG des pages). On ne livre jamais sur un essai rouge.
- Livrer : première installation `construire_windows.py` ; nouvelle version : monter `version` dans
  `app/version.json`, puis `construire_windows.py --mise-a-jour` (zip léger, installé par Rami depuis Réglages).
  Les zips de `dist/` ne s'écrasent jamais (suffixe `-2`, `-3`…).
- Compatibilité des données de Rami : ne jamais renommer ni supprimer un champ de `livre.json` ni une
  balise du texte ; seulement ajouter, avec une valeur par défaut.
- Changer `requirements.txt` oblige à livrer le paquet complet (la mise à jour légère sera refusée).
- DeepSeek : tester avec un faux serveur local (`RAMI_DEEPSEEK_URL`), jamais avec la clé d'un autre projet.
- Aucun tiret cadratin dans les textes (interface, prompts, documentation).
- Jamais de fenêtre du navigateur (`alert`, `confirm`, `prompt`) : la fonction `boite()` de `app.js`.
- Tableaux imprimés : jamais un mot coupé dans une cellule.
- Le paquet Windows n'a pas encore été essayé sur un vrai PC Windows : le dire tant que ce n'est pas fait.
