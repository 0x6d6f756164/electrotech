# Ce que nous attendons de l'équipe : quoi, pourquoi, et où cela apparaît dans l'application

Tout se remplit dans **`donnees_projet_template.xlsx`** (cases jaunes, une feuille par sujet).
Règles : ne pas renommer les feuilles ni les colonnes · case inconnue = vide (pas 0) · **toujours écrire la source** (norme + n° de tableau + page, ou document + date).

## Vue d'ensemble

| # | Ce qu'il faut | Feuille(s) | Pourquoi | Où on le voit dans l'application |
|---|---------------|-----------|----------|----------------------------------|
| 1 | Tableaux de la norme NF C 15-100 / UTE C 15-105 : courants admissibles, facteurs de température et de groupement | Intensités admissibles, Facteur température, Facteur groupement | Aujourd'hui ces valeurs sont des **approximations de départ**. Tant qu'elles ne sont pas vérifiées, aucune section de câble ni aucun calibre n'est fiable | Onglet **Câbles et chutes de tension** (colonnes Section, Iz corrigé, k température, k groupement, **Tables : provisoires**) · graphique « Sections des câbles » · avertissement rouge dans la barre d'état |
| 2 | Hypothèses retenues, justifiées | Hypothèses | Choix de modélisation que l'application ne peut pas deviner (température, mode de pose, limites de chute de tension, cos φ par défaut, Ku, Ks) | Onglet **Installation** (température, mode de pose, isolant, cos φ souhaité) · fenêtre **Ajouter une charge** (valeurs par défaut) · colonne « Limite (%) » et lignes rouges des Câbles |
| 3 | Tarif MT officiel : prime fixe, prix du kWh par tranche et par saison, TVA, **règle de l'énergie réactive** | Tarif MT, Tranches | La facture est calculée avec un tarif **provisoire** | Onglet **Facture MT** · graphique « Facture MT par poste » · lignes « Facture » de la Comparaison · pages Facture du PDF |
| 4 | Transformateur du client MT : Sn, pertes à vide P0, pertes en charge Pcc (en watts) | Transformateur | Le sujet demande d'ajouter les pertes du transformateur à la facture. Sinon le programme les estime | Onglet **Facture MT**, ligne « Pertes du transformateur » et phrase « Transformateur utilisé » |
| 5 | **L'installation du centre commercial** : circuits (tableau, mono/tri, S en kVA, cos φ, longueur, matériau, heures de fonctionnement, profil horaire, facteur de charge), type de source, **surface en m²** | Source, Circuits | C'est la valeur ajoutée demandée par le professeur : comparer deux installations réelles | Onglet **Installation** (tableau) · onglet **Comparaison** (côté B, « Fichier… ») · surface → lignes « par m² » |
| 6 | Calculs **faits à la main** (3 à 5 câbles, 1 à 3 compensations) | Cas de référence câbles / global | Prouver que le programme calcule juste : l'outil compare vos résultats aux siens | Pas d'écran : rapport de vérification (`python tools/intake.py check`), à citer dans le rapport |
| 7 | Factures d'électricité réelles (6 à 12 mois) | Factures | Vérifier que la facture calculée a le bon ordre de grandeur | Rapport (comparaison calculé / réel) ; pas encore branché dans l'application |
| 8 | Réponses de l'entreprise du data center | (questions ci-dessous) | Le schéma se contredit et ne donne pas tout : les résultats du data center reposent sur des hypothèses | Tous les onglets, sur l'installation d'exemple chargée au lancement |
| 9 | Partie rédigée : hypothèses, méthodes de calcul, interprétation des résultats | (rapport) | Livrable du projet : l'application calcule, mais ne commente pas | Rapport + présentation (utilisez les exports PDF/Excel et les captures) |

## Précisions sur les points délicats
- **Points 1 et 2** : indiquer pour chaque ligne le tableau de la norme. Les valeurs doivent croître avec la section ; le facteur vaut 1 à 30 °C et pour 1 circuit. Les modes de pose sont des lettres (B, C, E, F…).
- **Point 3** : les heures sont à l'heure près (22:00, pas 21:30) et les tranches doivent couvrir les **24 heures**, en hiver et en été, sans trou ni chevauchement. Si la prime fixe est donnée par kVA et par an, notez l'unité exacte dans la colonne « Source / remarque » : je m'adapte. La **règle de l'énergie réactive** (seuil de cos φ, prix ou pénalité) est la donnée la plus importante à confirmer.
- **Point 5** : si une ligne regroupe plusieurs appareils identiques, S est la puissance **totale** du circuit. Un fichier Excel, LibreOffice ou CSV convient.
- **Point 6** : calcul indépendant du programme, avec la norme, pas une copie de ses résultats.

## Questions à poser à l'entreprise du data center
1. Le schéma liste 70,4 kVA par tableau onduleur mais annonce 41 kVA ; le tableau de climatisation liste 44,4 kVA mais annonce 3 kVA. Quels sont les vrais appels de puissance (facteur d'utilisation) ?
2. Longueurs des câbles, mode de pose, nombre de circuits qui partagent un cheminement, température ambiante.
3. cos φ des serveurs et des climatiseurs, heures de fonctionnement.

## Pour le centre commercial (à demander à l'administration)
Schémas unifilaires ou liste des départs avec puissances et sections · puissance souscrite et contrat MT · plaque du transformateur · 6 à 12 mois de factures · longueurs de câbles et mode de pose · horaires d'ouverture · **surface en m²**.

## Vérifier avant de rendre le classeur
`python tools/intake.py check donnees_projet.xlsx` : liste ce qui est rempli, signale chaque erreur (feuille + ligne) et compare le programme à vos calculs. Il faut **PRÊT À IMPORTER** et les cas de référence **conformes**. Si le programme et votre calcul à la main divergent, on cherche ensemble : l'un des deux a tort.

## Ce que l'équipe peut aussi faire tout de suite
- **Tester l'application** et noter ce qui est confus ou faux (captures d'écran + ce qui était attendu).
- **Relire le guide** (onglet Aide) et les libellés : une relecture en français technique est utile.
- Proposer des **scénarios** à comparer dans l'onglet Comparaison (« que se passe-t-il si… ? »).

## Répartition conseillée (10 personnes)
2 sur la norme et les hypothèses (1-2) · 2 sur le tarif et le transformateur (3-4) · 2 à 3 sur le centre commercial et ses factures (5, 7) · 2 sur les calculs à la main (6) · le reste sur le rapport et la présentation (9).

## Ordre d'urgence
1 et 2 d'abord (ils débloquent des câbles fiables), puis 3-4 (facture), 5 (comparaison avec le centre commercial), 6, puis 7-9.
