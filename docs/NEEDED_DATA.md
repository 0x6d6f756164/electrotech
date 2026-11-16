## Vue d'ensemble

| # | Ce qu'il faut | Feuille(s) | Pourquoi |
|---|---------------|-----------|----------|
| 1 | Tableaux de la norme NF C 15-100 / UTE C 15-105 : courants admissibles, facteurs de température et de groupement | Intensités admissibles, Facteur température, Facteur groupement | Aujourd'hui ces valeurs sont des **approximations de départ**. Tant qu'elles ne sont pas vérifiées, aucune section de câble ni aucun calibre n'est fiable |
| 2 | Hypothèses retenues, justifiées | Hypothèses | Choix de modélisation que l'application ne peut pas deviner (température, mode de pose, limites de chute de tension, cos φ par défaut, Ku, Ks) |
| 3 | Tarif MT officiel : prime fixe, prix du kWh par tranche et par saison, TVA, **règle de l'énergie réactive** | Tarif MT, Tranches | La facture est calculée avec un tarif **provisoire** |
| 4 | Transformateur du client MT : Sn, pertes à vide P0, pertes en charge Pcc (en watts) | Transformateur | Le sujet demande d'ajouter les pertes du transformateur à la facture. Sinon le programme les estime |
| 5 | **L'installation du centre commercial** : circuits (tableau, mono/tri, S en kVA, cos φ, longueur, matériau, heures de fonctionnement, profil horaire, facteur de charge), type de source, **surface en m²** | Source, Circuits | C'est la valeur ajoutée demandée par le professeur : comparer deux installations réelles |
| 6 | Calculs **faits à la main** (3 à 5 câbles, 1 à 3 compensations) | Cas de référence câbles / global | Prouver que le programme calcule juste : l'outil compare vos résultats aux siens | 
| 7 | Factures d'électricité réelles (6 à 12 mois) | Factures | Vérifier que la facture calculée a le bon ordre de grandeur | Rapport (comparaison calculé / réel) ; pas encore branché dans l'application |
| 8 | Réponses de l'entreprise du data center | (questions ci-dessous) | Le schéma se contredit et ne donne pas tout : les résultats du data center reposent sur des hypothèses |
| 9 | Partie rédigée : hypothèses, méthodes de calcul, interprétation des résultats | (rapport) | Livrable du projet : l'application calcule, mais ne commente pas |



## data in the Excel file
SVP had data li ghadi tkhrjo mn analyse 7ttohom f fichier excel provided bach ykon dakchi organized o bach n9dr directement n copyhom l project through a script (NB: matbdlouch les noms des cases wla d les feuilles dyal fichier, seulement remplir les cases jaunes. ila makanch 3ndkom data khliw la case khawya o mat3mrohach bchi 7aja comme "NULL" "FALSE" "0" etc...)

## Ce que l'équipe peut aussi faire tout de suite
- **Tester l'application** et noter ce qui est confus ou faux (captures d'écran + ce qui était attendu).
- **Relire le guide** (onglet Aide) et les libellés : une relecture en français technique est utile.
- Proposer des **scénarios** à comparer dans l'onglet Comparaison (« que se passe-t-il si… ? »).

