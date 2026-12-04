"""Rapport PDF des résultats """
import textwrap
from datetime import datetime

from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure

from controllers import tables
from models.billing import SEASONS
from ui import theme
from ui.charts import CHART_NAMES, COMPARISON_CHART_NAMES, draw_chart, draw_comparison_chart
from ui.plots import PhasorPlot

# Format paysage A4 en pouces et nombre maximal de lignes de tableau par page.
PAGE = (11.69, 8.27)
ROWS_PER_PAGE = 20
HEADER_COLOR, RED_COLOR = theme.palette("clair")["header_bg"], theme.palette("clair")["danger_bg"]


def new_page(title):
    # Crée une figure au format de la page et affiche le titre en haut à gauche.
    fig = Figure(figsize=PAGE)
    FigureCanvasAgg(fig)
    fig.text(0.04, 0.95, title, fontsize=15, fontweight="bold", va="top")
    return fig


def footer(fig, number):
    # Ajoute la mention de génération et la pagination dans le bandeau inférieur.
    fig.text(0.04, 0.02, f"Mini-projet de dimensionnement électrique — généré le {datetime.now():%d/%m/%Y}", fontsize=7, color="0.4")
    fig.text(0.96, 0.02, f"Page {number}", fontsize=7, color="0.4", ha="right")


def summary_page(project):
    # Compose la page de synthèse à partir des paires (libellé, valeur) préparées pour le rapport.
    fig = new_page("Rapport de dimensionnement électrique")
    y = 0.86
    for label, value in tables.summary_lines(project):
        wrapped = textwrap.fill(value, 105).split("\n")
        fig.text(0.04, y, label, fontsize=9, fontweight="bold", va="top", color="#B00020" if label == "ATTENTION" else "black")
        fig.text(0.27, y, "\n".join(wrapped), fontsize=9, va="top")
        y -= 0.034 * len(wrapped) + 0.02
    return [fig]


def draw_table(ax, headers, rows, red_rows=(), font=7.5):
    """Dessine un tableau dimensionné proportionnellement à la longueur maximale de chaque colonne."""
    ax.axis("off")
    if not rows:
        return
    lengths = [max([len(str(h))] + [len(str(r[c])) for r in rows]) + 2 for c, h in enumerate(headers)]
    lengths = [n + 1 for n in lengths]
    table = ax.table(cellText=[[str(v) for v in r] for r in rows], colLabels=headers, colWidths=[n / sum(lengths) for n in lengths],
                     loc="upper center", cellLoc="center")
    table.auto_set_font_size(False)
    table.set_fontsize(font if len(headers) > 8 else font + 1)
    table.scale(1, 1.5)
    # Met en forme la ligne d'en-tête et surligne les lignes signalées sur la page courante.
    for col in range(len(headers)):
        cell = table[0, col]
        cell.set_facecolor(HEADER_COLOR)
        cell.set_text_props(color="white", fontweight="bold")
    for r in set(red_rows):
        if 0 <= r < len(rows):
            for col in range(len(headers)):
                table[r + 1, col].set_facecolor(RED_COLOR)


def table_pages(title, headers, rows, red_rows=(), note=""):
    # Découpe les grandes tables en pages de ROWS_PER_PAGE lignes avec numérotation automatique si nécessaire.
    pages, red_rows = [], set(red_rows)
    for start in range(0, max(len(rows), 1), ROWS_PER_PAGE):
        chunk = rows[start:start + ROWS_PER_PAGE]
        fig = new_page(title + (f" ({start // ROWS_PER_PAGE + 1})" if len(rows) > ROWS_PER_PAGE else ""))
        draw_table(fig.add_axes([0.03, 0.12 if note else 0.06, 0.94, 0.78]), headers, chunk, {r - start for r in red_rows})
        if note:
            fig.text(0.04, 0.10, textwrap.fill(note, 170), fontsize=8, va="top")
        pages.append(fig)
    return pages


def powers_and_currents_page(project):
    """Regroupe sur une même page le bilan des puissances, la synthèse de compensation et le tableau des courants."""
    fig = new_page("Puissances, compensation et courants")
    draw_table(fig.add_axes([0.03, 0.56, 0.94, 0.30]), *tables.power_table(project.result))
    fig.text(0.04, 0.52, textwrap.fill(tables.compensation_text(project), 170), fontsize=9, va="top")
    draw_table(fig.add_axes([0.03, 0.12, 0.94, 0.28]), *tables.current_table(project.result))
    return fig


def chart_page(project, name):
    """Trace un graphique unique occupant la page tout en réservant l'espace du pied de page."""
    fig = Figure(figsize=PAGE)
    FigureCanvasAgg(fig)
    draw_chart(fig, name, project)
    fig.tight_layout(rect=(0, 0.045, 1, 1))
    return fig


def pages(project, comparison=None):
    # Assemble la séquence complète des pages : synthèse, câbles, puissances/courants, phaseurs, graphiques, facture et comparaison.
    result = project.result
    out = summary_page(project)
    out += table_pages("Câbles et chutes de tension", *tables.cable_table(result))
    out.append(powers_and_currents_page(project))

    # Ajoute le diagramme vectoriel des courants de phase avant et après compensation.
    fig = Figure(figsize=PAGE)
    FigureCanvasAgg(fig)
    PhasorPlot(fig).draw(*project.arrows)
    fig.suptitle("Courants de phase avant et après compensation (chaque circuit est une flèche, chaînées sur chaque phase)", fontsize=11)
    fig.tight_layout(rect=(0, 0.045, 1, 0.95))
    out.append(fig)

    out += [chart_page(project, name) for name in CHART_NAMES]

    # Ajoute les tableaux et commentaires de facturation moyenne tension par saison, ou le message explicatif si indisponible.
    if result.billing is not None:
        for season in SEASONS:
            out += table_pages(f"Facture MT : mois d'{season}", *tables.billing_table(result, season), note=tables.billing_text(result, season))
    else:
        fig = new_page("Facture MT")
        fig.text(0.04, 0.85, textwrap.fill(tables.billing_text(result), 120), fontsize=10, va="top")
        out.append(fig)

    # Ajoute les tableaux et graphiques comparatifs lorsqu'une variante ou seconde installation est fournie.
    if comparison is not None:
        headers, rows, verdicts = tables.comparison_table(comparison)
        note = f"A : {comparison.a.name}.   B : {comparison.b.name}.   Rouge : B est moins bon que A pour cet indicateur."
        out += table_pages("Comparaison de deux installations", headers, rows, [i for i, v in enumerate(verdicts) if v == "worse"], note=note)
        for name in COMPARISON_CHART_NAMES:
            fig = Figure(figsize=PAGE)
            FigureCanvasAgg(fig)
            draw_comparison_chart(fig, name, comparison)
            fig.tight_layout(rect=(0, 0.045, 1, 1))
            out.append(fig)
    return out


def export_pdf(project, path, comparison=None):
    """Exporte le rapport PDF en forçant le thème clair pour garantir la lisibilité à l'impression."""
    with theme.using("clair"), rc_context(theme.mpl_rc("clair")), PdfPages(path, metadata={"Title": "Rapport de dimensionnement électrique", "Creator": "Mini-projet électrotechnique"}) as pdf:
        for number, fig in enumerate(pages(project, comparison), start=1):
            footer(fig, number)
            pdf.savefig(fig)