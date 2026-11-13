# Checklist du projet

## Fait
- [x] Moteur de calcul : charges, câbles, chute de tension, puissances, phaseurs, compensation, `analyze()`
- [x] Preset data center (28 circuits) avec hypothèses documentées
- [x] Tests automatiques et démo console
- [x] Architecture MVC ; ouverture/enregistrement JSON ; ouverture Excel
- [x] Interface (4 onglets, tableau éditable, diagrammes de phaseurs), lancée et confirmée
- [x] Classeur de données pour l'équipe analyse/données + importateur Excel
- [x] Courants par charge : un phaseur par circuit, chaînés sur chaque phase (somme vectorielle graphique), avec infobulles au survol (nom, |I|, angle, cos φ, part du courant de la phase, batterie de condensateurs, neutre)
- [x] Onglet Graphiques : sections (calculée vs installée), chutes de tension vs limites, puissances par tableau, courants par phase avant/après compensation
- [x] Moteur branché sur les conditions d'installation (mode de pose, isolant, température ambiante, circuits groupés, nombre de conducteurs chargés) ; valeurs PROVISOIRES signalées partout, remplaçables par les vraies tables sans toucher au code
- [x] Facture MT (squelette complet) : énergie par tranche horaire et saison, prime fixe, énergie réactive, pertes du transformateur client, avant/après compensation, économie annuelle ; onglet Facture MT + graphique ; tarif et transformateur PROVISOIRES
- [x] Chaîne d'import des données : `python tools/intake.py check|apply classeur.xlsx` vérifie le classeur de l'équipe (erreurs par feuille et ligne), compare le programme aux calculs faits à la main, puis écrit data/*.json (sauvegarde des anciens fichiers)
- [x] Export des résultats : rapport PDF (résumé, tableaux, diagrammes, graphiques, facture) et classeur Excel, mêmes chiffres que l'écran
- [x] Zoom et déplacement sur les diagrammes de phaseurs et les graphiques : molette (Ctrl = horizontal, Maj = vertical), glisser, double-clic et bouton « Réinitialiser la vue » ; les infobulles suivent la zone visible
- [x] Import d'installations depuis plusieurs formats : .json, Excel (.xlsx .xlsm), LibreOffice (.ods), ancien Excel (.xls, avec la bibliothèque facultative xlrd), texte (.csv .tsv .txt, séparateur et encodage détectés) ; enregistrement en .json ou .csv ; en-têtes tolérants (majuscules, accents, espaces)
- [x] Onglet Comparaison : deux installations (A et B) côte à côte, depuis l'installation actuelle ou n'importe quel fichier, ou B = scénario de A (phases équilibrées, aluminium, cuivre, +10 °C, sans compensation, cos φ 0,98) ; 27 indicateurs avec écart et verdict (mieux / moins bien), indicateurs par m² si la surface est connue, 4 graphiques, ajouté aux exports PDF et Excel
- [x] Aide à l'utilisation : onglet Aide (guide généré à partir du code : onglets, colonnes, formats, types de charges, scénarios), bouton « ? Aide », ouverture sur le guide au premier lancement, infobulles sur tous les boutons, étapes guidées dans l'onglet Comparaison ; « Installation actuelle » et l'export calculent automatiquement
- [x] Équilibrage des phases : proposition (recherche locale + redémarrages, optimum exact retrouvé sur les petits cas), confirmation, application, recalcul automatique
- [x] Dialogue « ajouter une charge » par type (moteurs mono/tri avec couplage étoile/triangle déduit, lampes LED/classiques, prises avec Ku, divers)

## Reste à faire, NON bloqué par l'équipe (dans l'ordre conseillé)
- [ ] 1. HOW_IT_WORKS.md + questions/réponses pour l'oral

## Bloqué : les données sont arrivées mais l'équipe analyse doit encore les traiter
(à la livraison du classeur rempli : `python tools/intake.py check`, corriger les erreurs signalées, puis `apply`)
- [ ] Tableaux normatifs vérifiés (feuilles Intensités admissibles, Facteurs, Hypothèses) → remplacent les valeurs provisoires de `data/cables.json` (lignes `iz_tables`, `k_temperature`, `k_grouping` : le moteur est prêt)
- [ ] Vrais tarifs MT, tranches, transformateur → remplacent `data/tariff.json` et `data/transformer.json` (le moteur de facture est prêt ; lecture directe des feuilles Excel à brancher à la réception)
- [ ] Installation du centre commercial (Source + Circuits) → onglet de comparaison
- [ ] Cas de référence calculés à la main → tests automatiques de conformité
- [ ] Factures réelles → vérification du calcul de facture

## Design (fait, à valider à l'écran)
- [x] **Design global et esthétique** : thèmes clair/sombre (ui/theme.py, une seule source des couleurs), feuille de style Qt, graphiques et diagrammes aux mêmes couleurs, couleurs de phase conformes aux usages (L1 brun, L2 noir, L3 gris, N bleu), contrastes vérifiés (WCAG AA), choix du thème mémorisé ; reste à valider à l'écran (captures d'écran à envoyer)
