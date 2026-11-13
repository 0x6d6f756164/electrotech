"""Everything the user reads to learn the application: the in-app guide (tab "Aide"), the tooltips and the step-by-step
hint of the comparison tab. Pure Python, no Qt. Lists (file formats, scenarios, load types, columns...) are taken from the
code itself, so the guide cannot get out of date; tests/test_help.py also checks it mentions every tab and every column.
"""
from html import escape as _escape

from app.fields import FIELDS
from app.load_types import LOAD_TYPES
from app.readers import EXTENSIONS
from app.scenarios import SCENARIOS
from engine.billing import PROFILES

def escape(text):
    return _escape(text, quote=False)                    # apostrophes and quotes are fine in Qt rich text; only < > & must be escaped


FIELD_HELP = {
    "Circuit": "Nom du circuit (libre).",
    "Tableau": "Tableau de distribution qui l'alimente : sert aux totaux par tableau et à l'équilibrage des phases.",
    "Phases": "1 = monophasé, 3 = triphasé.",
    "S (kVA)": "Puissance apparente TOTALE du circuit (tous ses récepteurs ensemble).",
    "cos φ": "Facteur de puissance, entre 0 (exclu) et 1.",
    "Phase": "L1, L2 ou L3 : phase d'un circuit monophasé (sans effet pour un circuit triphasé).",
    "Longueur (m)": "Longueur du câble entre la source et la charge.",
    "Matériau": "Cu (cuivre) ou Al (aluminium).",
    "Chute max (%)": "Limite de chute de tension du circuit (3 % pour l'éclairage, 5 % pour les autres usages par défaut).",
    "Heures/mois": "Durée de fonctionnement par mois : sert au calcul de la facture.",
    "Profil horaire": "À quelles heures de la journée le circuit fonctionne (voir plus bas).",
    "Facteur de charge": "Part de la puissance nominale réellement appelée, entre 0 et 1 : sert à la facture.",
    "Mode de pose": "Lettre du mode de pose du câble (vide = valeur par défaut de l'installation).",
    "Isolant": "PVC ou PR (vide = valeur par défaut de l'installation).",
    "Groupés": "Nombre de circuits qui partagent le même cheminement : plus il y en a, plus la capacité du câble diminue.",
    "Section installée (mm²)": "Section réelle de l'installation, si on la connaît : sert à la comparer avec le calcul.",
    "Calibre installé (A)": "Calibre réel du disjoncteur, si on le connaît.",
    "Remarque": "Texte libre (le couplage d'un moteur y est noté automatiquement).",
}

SURFACE_HELP = ("Facultatif. Surface du bâtiment en m². Elle sert uniquement aux lignes « par m² » du tableau (W/m², kWh/m²/an, DH/m²/an), "
                "pour comparer des bâtiments de tailles différentes. Laissez « inconnue » si vous ne la connaissez pas.")

TOOLTIPS = {
    "openButton": "Ouvre une installation : JSON, Excel, LibreOffice, CSV…",
    "saveButton": "Enregistre l'installation en .json (tout) ou en .csv (tableau des circuits).",
    "addLoadButton": "Ajoute une charge à partir de sa plaque signalétique (moteur, lampe, prise de courant…).",
    "addRowButton": "Ajoute une ligne vide au tableau des circuits.",
    "removeRowButton": "Supprime le circuit sélectionné dans le tableau.",
    "balanceButton": "Propose une répartition des circuits monophasés sur L1, L2 et L3 pour réduire le courant de neutre.",
    "exportButton": "Exporte les résultats en rapport PDF ou en classeur Excel (calculés automatiquement si besoin).",
    "calculateButton": "Lance tous les calculs avec les données de cet onglet.",
    "targetCosSpin": "Facteur de puissance visé : il sert à dimensionner la batterie de condensateurs.",
    "stepSpin": "Taille d'un gradin de la batterie de condensateurs. 0 = valeur exacte, sans gradins.",
    "ambientSpin": "Température ambiante de l'air autour des câbles : elle réduit leur capacité quand elle augmente.",
    "methodCombo": "Mode de pose par défaut (lettre de la norme). Chaque circuit peut avoir le sien dans le tableau.",
    "insulationCombo": "Isolant par défaut des câbles (PVC ou PR). Chaque circuit peut avoir le sien.",
    "useCurrentAButton": "Prend l'installation de l'onglet Installation comme référence A. Elle est calculée automatiquement si besoin.",
    "useCurrentBButton": "Prend l'installation de l'onglet Installation comme installation comparée B (elle est calculée automatiquement si besoin).",
    "loadFileAButton": "Ouvre un fichier d'installation (JSON, Excel, LibreOffice, CSV…) comme référence A.",
    "loadFileBButton": "Ouvre un fichier d'installation (JSON, Excel, LibreOffice, CSV…) comme installation comparée B.",
    "scenarioCombo": "Variante de l'installation A à comparer : phases équilibrées, aluminium, température, compensation…",
    "applyScenarioButton": "Crée B en appliquant le scénario choisi à une copie de A (A doit être choisie d'abord).",
    "surfaceASpin": SURFACE_HELP,
    "surfaceBSpin": SURFACE_HELP,
    "surfaceALabel": SURFACE_HELP,
    "surfaceBLabel": SURFACE_HELP,
    "comparisonChartCombo": "Choisit le graphique de comparaison entre A et B.",
    "chartCombo": "Choisit le graphique des résultats de l'installation.",
    "seasonCombo": "Mois d'hiver ou d'été : les tranches horaires du tarif ne sont pas les mêmes.",
    "themeCombo": "Apparence de l'application : clair ou sombre (mémorisée).",
    "helpButton": "Ouvre le guide d'utilisation.",
}


def comparison_hint(slot_a, slot_b):
    """The sentence shown at the top of the comparison tab: it tells the user the next step."""
    if slot_a is None and slot_b is None:
        return ("Étape 1 sur 3 : choisissez l'installation de référence (A). « Installation actuelle » prend celle de l'onglet Installation "
                "(elle est calculée automatiquement), « Fichier… » en ouvre une autre.")
    if slot_a is None:
        return "Choisissez aussi la référence A : « Installation actuelle » ou « Fichier… »."
    if slot_b is None:
        return ("Étape 2 sur 3 : choisissez B, l'installation à comparer à A : « Fichier… », « Installation actuelle », "
                "ou un scénario (liste déroulante puis « Scénario → B ») qui modifie une copie de A.")
    text = "Étape 3 sur 3 : lisez le tableau. Vert = B est meilleur que A, rouge = moins bon, sans couleur = simple information."
    if not slot_a.surface_m2 or not slot_b.surface_m2:
        text += " Renseignez la surface (m²) de A et de B pour voir aussi les valeurs par m²."
    return text


# ---------------------------------------------------------------- the guide
def profile_text(hours):
    if len(hours) == 24:
        return "toute la journée"
    return f"{hours[0]}h à {(hours[-1] + 1) % 24}h"


def li(items):
    return "<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>"


def help_sections():
    """[(anchor, title, html body)] in reading order."""
    scenarios = li(f"<b>{escape(label)}</b>" for label, _ in SCENARIOS.values())
    types = li(f"<b>{escape(t.label)}</b>" for t in LOAD_TYPES)
    columns = li(f"<b>{escape(f.header)}</b> : {escape(FIELD_HELP[f.header])}" for f in FIELDS)
    profiles = li(f"<b>{name}</b> : {profile_text(hours)}" for name, hours in PROFILES.items())
    formats = ", ".join(["<b>.json</b>"] + [f"<b>{e}</b>" for e in EXTENSIONS])
    return [
        ("demarrage", "Démarrage rapide", li([
            "Au lancement, l'installation d'exemple (un data center) est déjà chargée : vous pouvez tout essayer tout de suite.",
            "Pour travailler sur la vôtre, cliquez sur <b>Ouvrir un fichier…</b> (formats : " + formats + ") ou modifiez le tableau.",
            "Réglez la <b>source</b> (triphasée ou monophasée, tension, fréquence), le <b>cos φ souhaité</b> et les conditions d'installation.",
            "Ajoutez des circuits avec <b>Ajouter une charge…</b> (par type d'appareil) ou directement dans le tableau.",
            "Cliquez sur <b>Calculer</b> : tous les onglets de résultats se remplissent.",
            "Ensuite : <b>Équilibrer les phases…</b>, <b>Comparer</b> deux installations, <b>Exporter les résultats…</b> en PDF ou Excel."])),
        ("onglets", "Que montre chaque onglet ?", li([
            "<b>Installation</b> : les données (source, circuits) et les boutons d'action.",
            "<b>Câbles et chutes de tension</b> : pour chaque circuit, le calibre du disjoncteur, la section du câble, la chute de tension "
            "et la conformité. Une ligne rouge = chute de tension au-dessus de la limite.",
            "<b>Puissances et compensation</b> : puissances active, réactive et apparente par tableau, et la batterie de condensateurs nécessaire.",
            "<b>Courants</b> : les courants de chaque phase et du neutre, avant et après compensation, en diagramme de phaseurs.",
            "<b>Facture MT</b> : la facture d'électricité moyenne tension (énergie par tranche horaire, prime fixe, énergie réactive, "
            "pertes du transformateur), avant et après compensation.",
            "<b>Graphiques</b> : les résultats sous forme de graphiques (...)."])
         + "<p>Le bouton <b>? Aide</b>, en haut à droite, rouvre ce guide dans une fenêtre à tout moment.</p>"),
        ("donnees", "Saisir ou importer les données", "<p>Le tableau des circuits (onglet Installation) se modifie directement, cellule par "
         "cellule. Une valeur refusée est expliquée dans la barre d'état en bas. Colonnes :</p>" + columns +
         "<p><b>Profils horaires</b> (colonne « Profil horaire ») :</p>" + profiles +
         "<p>Un fichier peut être un tableau Excel, LibreOffice ou CSV avec les mêmes titres de colonnes (majuscules, accents et espaces "
         "n'ont pas d'importance). Le CSV peut commencer par des lignes <tt># Tension simple (V);230</tt> pour donner la source ; "
         "sans elles, la source de l'écran est conservée.</p>"),
        ("charges", "Ajouter une charge par type", "<p>Le bouton <b>Ajouter une charge…</b> demande les données de la plaque signalétique et "
         "crée le circuit. Types disponibles :</p>" + types +
         "<p>Pour un moteur, le couplage étoile ou triangle est déduit de la tension des enroulements et de celle du réseau ; "
         "une tension incompatible est refusée avec une explication. Les valeurs par défaut marquées « provisoires » viennent des hypothèses "
         "de l'équipe analyse.</p>"),
        ("resultats", "Lire les résultats", li([
            "<b>Section</b> : la plus petite section qui respecte à la fois la capacité du câble (après correction de température et de "
            "groupement) et la limite de chute de tension. La colonne « Section imposée par » dit laquelle des deux a décidé.",
            "<b>Installée</b> : la section réelle de votre installation, si vous l'avez saisie, pour la comparer au calcul.",
            "<b>Tables « provisoires »</b> : tant que les tables de câbles et le tarif sont des valeurs de départ, les résultats sont signalés "
            "ainsi et ne doivent pas servir pour une installation réelle.",
            "<b>Facture indisponible</b> : généralement des heures de fonctionnement impossibles pour le profil choisi ; le message "
            "indique le circuit concerné. Le reste du calcul fonctionne quand même."])),
        ("equilibrage", "Équilibrer les phases", "<p>Les circuits monophasés mal répartis entre L1, L2 et L3 font circuler du courant "
         "dans le neutre et chargent une phase plus que les autres. <b>Équilibrer les phases…</b> propose une meilleure répartition, "
         "montre le gain (courant de neutre, écart entre phases) et la liste des circuits déplacés, puis demande confirmation. "
         "Il n'y a pas d'annulation : enregistrez l'installation avant si vous voulez pouvoir revenir en arrière.</p>"),
        ("comparaison", "Comparer deux installations", "<p>Trois étapes, indiquées en haut de l'onglet Comparaison :</p>" + li([
            "<b>A</b> = la référence : <i>Installation actuelle</i> (calculée automatiquement si besoin) ou <i>Fichier…</i>.",
            "<b>B</b> = l'installation comparée : un autre fichier, l'installation actuelle, ou un <b>scénario</b> appliqué à une copie de A :"
            + scenarios,
            "Lisez le tableau : colonne « Écart (B − A) ». <b>Vert</b> = B meilleur que A, <b>rouge</b> = moins bon, sans couleur = simple information."]) +
         "<p><b>Surface (facultatif)</b> : la surface du bâtiment en m². Elle ne sert qu'aux lignes « par m² » (W/m², kWh/m²/an, DH/m²/an), "
         "pour comparer des bâtiments de tailles différentes, par exemple un data center et un centre commercial. Sans surface, ces lignes "
         "sont simplement absentes ; tout le reste de la comparaison fonctionne.</p>"
         "<p>A et B sont des <b>copies</b> figées au moment où vous les choisissez : modifier ensuite l'installation de l'écran ne change pas "
         "la comparaison.</p>"),
        ("export", "Enregistrer et exporter", li([
            "<b>Enregistrer…</b> : en <b>.json</b> (tout est conservé) ou en <b>.csv</b> (source et circuits, lisible dans Excel).",
            "<b>Exporter les résultats…</b> : un <b>rapport PDF</b> (résumé, tableaux, diagrammes, graphiques, facture) ou un "
            "<b>classeur Excel</b> (une feuille par onglet). Le calcul est fait automatiquement s'il manque. Si une comparaison est "
            "choisie, elle est ajoutée au fichier."])),
        ("souris", "Zoom, déplacement et survol", li([
            "<b>Molette</b> : zoom autour du pointeur. <b>Ctrl + molette</b> : zoom horizontal seulement, <b>Maj + molette</b> : vertical seulement "
            "(les diagrammes de phaseurs gardent leurs proportions).",
            "<b>Glisser</b> avec le bouton gauche : déplacer la vue. <b>Double-clic</b> ou « Réinitialiser la vue » : vue complète.",
            "<b>Survol</b> d'une flèche dans l'onglet Courants : détails du circuit (courant, angle, cos φ, part du courant de la phase)."])),
        ("apparence", "Apparence", "<p>Le sélecteur <b>Thème</b> (en haut à droite) bascule entre clair et sombre ; le choix est mémorisé. "
         "Les rapports PDF restent toujours clairs, pour l'impression.</p>"),
        ("problemes", "Messages fréquents", li([
            "<b>Format non pris en charge</b> : l'extension du fichier n'est pas dans la liste du démarrage rapide.",
            "<b>Ligne 3, cos φ : doit être compris entre 0 et 1</b> : un fichier ou une cellule contient une valeur impossible ; "
            "le message donne la ligne et la colonne.",
            "<b>Une source monophasée ne peut pas alimenter de circuits triphasés</b> : changez le type de source ou les circuits.",
            "<b>Aucune installation choisie</b> dans la comparaison : cliquez sur « Installation actuelle » ou « Fichier… »."])),
    ]


def help_html(palette):
    """The whole guide as Qt rich text, colored for the given theme palette."""
    heading = f'style="color:{palette["accent"]}"'
    sections = help_sections()
    toc = " · ".join(f'<a href="#{anchor}">{escape(title)}</a>' for anchor, title, _ in sections)
    body = "".join(f'<a name="{anchor}"></a><h2 {heading}>{escape(title)}</h2>{content}' for anchor, title, content in sections)
    return (f'<h1 {heading}>Guide d\'utilisation</h1>'
            f'<p>Cette application dimensionne l\'installation électrique basse tension d\'un bâtiment (câbles, chutes de tension, puissances, '
            f'compensation, courants) et calcule sa facture d\'électricité moyenne tension.</p><p><b>Sommaire :</b> {toc}</p>{body}')
