# Checklist du projet

## Fait
- [x] Moteur de calcul : charges, câbles, chute de tension, puissances, phaseurs, compensation, `analyze()`
- [x] Preset data center (28 circuits) avec hypothèses documentées
- [x] Tests automatiques et démo console
- [x] Architecture MVC ; ouverture/enregistrement JSON ; ouverture Excel
- [x] Interface (4 onglets, tableau éditable, diagrammes de phaseurs), lancée et confirmée
- [x] Classeur de données pour l'équipe analyse/données + importateur Excel
- [x] Courants par charge : un phaseur par circuit, chaînés sur chaque phase (somme vectorielle graphique), avec infobulles au survol (nom, |I|, angle, cos φ, part du courant de la phase, batterie de condensateurs, neutre)
- [x] Équilibrage des phases : proposition (recherche locale + redémarrages, optimum exact retrouvé sur les petits cas), confirmation, application, recalcul automatique
- [x] Dialogue « ajouter une charge » par type (moteurs mono/tri avec couplage étoile/triangle déduit, lampes LED/classiques, prises avec Ku, divers)

## Reste à faire, NON bloqué par l'équipe (dans l'ordre conseillé)
- [ ] 1. Graphiques de résultats : sections, chutes de tension vs limite, puissances par tableau, courants par phase (le sujet demande « tableaux et/ou graphiques »)
- [ ] 2. Zoom / mise à l'échelle des diagrammes de phaseurs (molette, réinitialiser la vue) — idée à faire plus tard
- [ ] 3. Moteur branché sur la structure normative (mode de pose, température, groupement) avec valeurs PROVISOIRES, prêt à recevoir les vraies tables
- [ ] 4. Squelette de la facture MT (tranches horaires, énergie réactive, pertes du transformateur) avec tarifs PROVISOIRES
- [ ] 5. Export des résultats (PDF / Excel) pour le rapport et la présentation
- [ ] 6. HOW_IT_WORKS.md + questions/réponses pour l'oral

## Bloqué : attend l'équipe analyse / données
- [ ] Tableaux normatifs vérifiés (feuilles Intensités admissibles, Facteurs, Hypothèses) → remplacent les valeurs provisoires du point 3
- [ ] Vrais tarifs MT, tranches, transformateur → remplacent les valeurs provisoires du point 4
- [ ] Installation du centre commercial (Source + Circuits) → onglet de comparaison
- [ ] Cas de référence calculés à la main → tests automatiques de conformité
- [ ] Factures réelles → vérification du calcul de facture

## Dernier point
- [ ] **Design global et esthétique** (palette, typographie, espacements, icônes, graphiques cohérents, finitions)
