# Checklist du projet

## Fait
- [x] Moteur de calcul : charges, câbles, chute de tension, puissances, phaseurs, compensation, `analyze()`
- [x] Preset data center (28 circuits) avec hypothèses documentées
- [x] Tests automatiques et démo console
- [x] Architecture MVC ; ouverture/enregistrement JSON ; ouverture Excel
- [x] Interface (4 onglets, tableau éditable, diagrammes de phaseurs), lancée et confirmée
- [x] Classeur de données pour l'équipe analyse/données + importateur Excel
- [x] Dialogue « ajouter une charge » par type (moteurs mono/tri avec couplage étoile/triangle déduit, lampes LED/classiques, prises avec Ku, divers)

## Reste à faire, NON bloqué par l'équipe (dans l'ordre conseillé)
- [ ] 1. Courants par charge : un phaseur par circuit (le sujet demande « la représentation vectorielle des courants associés à chaque charge »)
- [ ] 2. Infobulles au survol du diagramme de phaseurs (nom du circuit, |I|, angle, part du courant de la phase) — dépend de 1
- [ ] 3. Graphiques de résultats : sections, chutes de tension vs limite, puissances par tableau, courants par phase (le sujet demande « tableaux et/ou graphiques »)
- [ ] 4. Équilibrage des phases (réduction du courant de neutre) — la « touche personnelle »
- [ ] 5. Moteur branché sur la structure normative (mode de pose, température, groupement) avec valeurs PROVISOIRES, prêt à recevoir les vraies tables
- [ ] 6. Squelette de la facture MT (tranches horaires, énergie réactive, pertes du transformateur) avec tarifs PROVISOIRES
- [ ] 7. Export des résultats (PDF / Excel) pour le rapport et la présentation
- [ ] 8. HOW_IT_WORKS.md + questions/réponses pour l'oral

## Bloqué : attend l'équipe analyse / données
- [ ] Tableaux normatifs vérifiés (feuilles Intensités admissibles, Facteurs, Hypothèses) → remplacent les valeurs provisoires du point 5
- [ ] Vrais tarifs MT, tranches, transformateur → remplacent les valeurs provisoires du point 6
- [ ] Installation du centre commercial (Source + Circuits) → onglet de comparaison
- [ ] Cas de référence calculés à la main → tests automatiques de conformité
- [ ] Factures réelles → vérification du calcul de facture

## Dernier point
- [ ] **Design global et esthétique** (palette, typographie, espacements, icônes, graphiques cohérents, finitions)
