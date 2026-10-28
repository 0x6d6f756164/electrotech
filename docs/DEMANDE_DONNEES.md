# Demande de données et d'analyse — mini-projet électrotechnique

Fichier à remplir : **`donnees_projet_template.xlsx`** (un seul classeur, une feuille par sujet, cases jaunes à remplir).
Règle d'or : pour chaque valeur, **écrivez la source** (norme + n° de tableau + page, ou document + date).
Cellule inconnue : laissez vide, ne mettez pas 0.

## Par ordre de priorité

| # | Feuilles | Ce que c'est | Ce que ça débloque |
|---|----------|--------------|--------------------|
| 1 | Intensités admissibles, Facteur température, Facteur groupement, Hypothèses | Tableaux **NF C 15-100 / UTE C 15-105** : courant admissible par section, isolant (PVC/PR), mode de pose, Cu/Al ; facteurs de correction ; chutes de tension max ; choix de pose et de température ; cos φ par défaut par type de charge ; facteurs Ku/Ks | Sections de câbles fiables (aujourd'hui : valeurs **provisoires**) |
| 2 | Tarif MT, Tranches | Grille tarifaire MT (ONEE) : prime fixe, prix du kWh par tranche horaire et par saison, règle de l'énergie réactive, TVA | Facture d'électricité |
| 3 | Transformateur | Puissance, pertes à vide P0, pertes en charge Pcc, ucc (plaque ou fiche constructeur ; à défaut, valeurs de catalogue avec la référence) | Pertes du transformateur client MT |
| 4 | Source, Circuits | Installation du centre commercial : un circuit par ligne (nom, tableau, mono/tri, S en kVA, cos φ, longueur, matériau, section et calibre installés si connus, heures de fonctionnement par mois) | Fonction de comparaison |
| 5 | Factures | Factures réelles (kWh par tranche, kvarh, puissance max, montant) | Vérifier le calcul de facture |
| 6 | Cas de référence câbles / global | 3 à 5 calculs **faits à la main** (entrées + résultats + méthode) | Deviennent des tests automatiques : le programme doit retrouver vos résultats |

## Pour le centre commercial (à demander à l'administration)
- Schémas unifilaires (comme celui du data center) ou liste des départs avec puissances et sections
- Puissance souscrite et type de contrat MT
- Plaque signalétique du transformateur
- 6 à 12 mois de factures
- Longueurs de câbles approximatives et mode de pose (chemins de câbles, fourreaux...)

## Ce que le programmeur fait avec ça
Feuilles **Source** et **Circuits** : le programme les ouvre déjà directement (bouton « Ouvrir un fichier », format .xlsx).
Les autres feuilles : je les branche dès qu'elles sont remplies. Si vous changez un titre de colonne, prévenez-moi.

## Nouvelles colonnes de la feuille Circuits (facultatives)
« Mode de pose », « Isolant », « Groupés » (nombre de circuits qui partagent le même cheminement). Vide = valeur par défaut de l'installation
(température ambiante, mode de pose et isolant par défaut sont réglés dans l'écran principal). Le programme applique déjà les facteurs de
correction de température et de groupement ; il lui manque seulement les **vraies valeurs** (feuilles Intensités admissibles, Facteur température, Facteur groupement).

## Pour la facture : deux colonnes de plus dans la feuille Circuits
« Profil horaire » (24h, jour, commerce, soir, nuit : à quelles heures de la journée le circuit fonctionne) et « Facteur de charge » (part de la puissance nominale réellement appelée, entre 0 et 1).
« Heures/mois » doit être renseigné : sans lui, la facture ne contient que la prime fixe.
Pour le tarif : la **règle de l'énergie réactive** (seuil de cos φ, prix par kvarh ou majoration en %) est la donnée la plus importante à confirmer ; le programme gère aujourd'hui « kvarh facturés au-dessus du seuil ».

## Vérifier le classeur avant de me l'envoyer
`python tools/intake.py check donnees_projet.xlsx` : liste ce qui est rempli, signale chaque erreur (feuille + ligne), et compare le programme à vos
calculs faits à la main (feuilles « Cas de référence »). Il faut que ce soit « PRÊT À IMPORTER » et que les cas de référence soient « conformes ».
Colonnes facultatives ajoutées à droite des cas de référence câbles : Isolant, Température ambiante, Circuits groupés (sinon : les hypothèses retenues).
Heures : à l'heure près (22:00, pas 21:30) ; un tarif doit couvrir les 24 heures de l'hiver et de l'été, sans trou ni chevauchement.
