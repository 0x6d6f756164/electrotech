"""Graphiques de résultats"""
from math import nan

from matplotlib import rc_context

from ui import theme

BAR_LABEL_SIZE = 7


def small_font(n):
    """Réduit la taille des étiquettes lorsque le nombre de circuits est élevé afin d'éviter les chevauchements."""
    return 8 if n <= 20 else 6.5


def draw_sections(ax, project):
    # Compare les sections calculées aux sections déjà installées sur site lorsqu'elles sont renseignées.
    p = theme.palette()
    rows = project.result.rows
    n = len(rows)
    names = [r.circuit.name for r in rows]
    computed = [r.sizing.section_mm2 if r.sizing else 0 for r in rows]
    installed = [r.circuit.installed_section_mm2 if r.circuit.installed_section_mm2 is not None else nan for r in rows]
    has_installed = any(v == v for v in installed)
    h = 0.4 if has_installed else 0.7
    y = list(range(n))
    ax.barh([i - (h / 2 if has_installed else 0) for i in y], computed, h, color=p["series"][0], label="Calculée par le programme")
    if has_installed:
        ax.barh([i + h / 2 for i in y], [0 if v != v else v for v in installed], h, color=p["series"][1], label="Installée (schéma réel)")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=small_font(n))
    ax.invert_yaxis()
    ax.set_xlabel("Section (mm²)")
    ax.set_title("Section des câbles par circuit")
    ax.legend(loc="lower right", fontsize=8)


def draw_voltage_drops(ax, project):
    # Trace la chute de tension totale par circuit et repère la limite maximale autorisée par un marqueur vertical.
    p = theme.palette()
    rows = [r for r in project.result.rows if r.sizing]
    n = len(rows)
    y = list(range(n))
    colors = [p["series"][0] if r.sizing.ok else p["danger"] for r in rows]
    ax.barh(y, [r.sizing.total_pct for r in rows], 0.7, color=colors)
    ax.plot([r.circuit.max_drop_pct for r in rows], y, ls="none", marker="|", color=p["text"], ms=12, mew=2, label="Limite du circuit")
    ax.set_yticks(y)
    ax.set_yticklabels([r.circuit.name for r in rows], fontsize=small_font(n))
    ax.invert_yaxis()
    ax.set_xlabel("Chute de tension (%)")
    ax.set_title("Chute de tension par circuit (rouge = au-dessus de la limite)")
    ax.legend(loc="lower right", fontsize=8)


def draw_powers(ax, project):
    # Représente P, Q et S par tableau, sur l'ensemble de l'installation, puis après compensation réactive.
    colors = theme.palette()["series"]
    totals, after = project.result.totals, project.result.compensation.after
    groups = [("TOTAL" if board == "ALL" else board, p) for board, p in totals.items()] + [("TOTAL après compensation", after)]
    series = [("P (kW)", [p.p_kw for _, p in groups]), ("Q (kvar)", [p.q_kvar for _, p in groups]), ("S (kVA)", [p.s_kva for _, p in groups])]
    width = 0.27
    for k, (label, values) in enumerate(series):
        bars = ax.bar([i + (k - 1) * width for i in range(len(groups))], values, width, label=label, color=colors[k])
        ax.bar_label(bars, fmt="%.0f", fontsize=BAR_LABEL_SIZE)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels([name for name, _ in groups], fontsize=8)
    ax.set_title("Puissances active, réactive et apparente par tableau")
    ax.legend(fontsize=8)


def draw_currents(ax, project):
    # Compare l'amplitude efficace des courants par conducteur avant et après compensation.
    colors = theme.palette()["series"]
    names = ["L1", "L2", "L3", "N"] if project.source.phases == 3 else ["L1", "N"]
    before, after = project.result.currents_before, project.result.currents_after
    width = 0.38
    for k, (label, currents) in enumerate((("Avant compensation", before), ("Après compensation", after))):
        bars = ax.bar([i + (k - 0.5) * width for i in range(len(names))], [abs(currents[n]) for n in names], width, label=label, color=colors[k])
        ax.bar_label(bars, fmt="%.0f", fontsize=BAR_LABEL_SIZE + 1)
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names)
    ax.set_ylabel("Courant efficace (A)")
    ax.set_title("Courants fournis par la source, par conducteur")
    ax.legend(fontsize=8)


def draw_billing(ax, project):
    # Compare les postes mensuels moyens hors taxes de la facture MT avant et après compensation.
    colors = theme.palette()["series"]
    billing = project.result.billing
    if billing is None:
        ax.text(0.5, 0.5, f"Facture indisponible :\n{project.result.billing_error}", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        ax.set_title("Facture MT")
        return

    def monthly(which, part):
        # Moyenne mensuelle annuelle hors taxes (DH/mois) calculée sur les saisons disponibles.
        return sum(part(getattr(billing, which)[s]) for s in billing.before) / len(billing.before)

    items = [("Prime fixe", lambda b: b.fixed_dh), ("Énergie des charges", lambda b: b.energy_ht),
             ("Pertes transformateur", lambda b: b.losses_ht), ("Énergie réactive", lambda b: b.reactive_dh)]
    width = 0.38
    for k, (label, which) in enumerate((("Avant compensation", "before"), ("Après compensation", "after"))):
        bars = ax.bar([i + (k - 0.5) * width for i in range(len(items))], [monthly(which, part) for _, part in items], width, label=label, color=colors[k])
        ax.bar_label(bars, fmt="%.0f", fontsize=BAR_LABEL_SIZE)
    ax.set_xticks(range(len(items)))
    ax.set_xticklabels([name for name, _ in items], fontsize=8)
    ax.set_ylabel("DH par mois (HT, moyenne annuelle)")
    ax.set_title("Facture MT par poste, avant et après compensation" + (" (tarif provisoire)" if billing.provisional else ""))
    ax.legend(fontsize=8)


CHARTS = {
    "Sections des câbles": draw_sections,
    "Chutes de tension": draw_voltage_drops,
    "Puissances par tableau": draw_powers,
    "Courants par phase": draw_currents,
    "Facture MT par poste": draw_billing,
}
CHART_NAMES = list(CHARTS)
HORIZONTAL_BARS = ("Sections des câbles", "Chutes de tension")


def draw_chart(fig, name, project):
    """Efface la figure puis trace le graphique `name` à partir de project.result avec la palette du thème actif."""
    with rc_context(theme.mpl_rc()):
        fig.clear()
        fig.set_facecolor(theme.palette()["surface"])
        ax = fig.add_subplot(1, 1, 1)
        CHARTS[name](ax, project)
        ax.grid(axis="x" if name in HORIZONTAL_BARS else "y", alpha=0.5)
        ax.set_axisbelow(True)
        fig.tight_layout()


# ---------------------------------------------------------------- comparaison de deux installations (A et B)
def short(name, n=34):
    # Tronque un libellé trop long pour préserver la lisibilité de la légende.
    return name if len(name) <= n else name[:n - 1] + "…"


def grouped_bars(ax, comparison, categories, values_a, values_b, fmt="%.0f"):
    # Trace des barres groupées côte à côte pour comparer les installations A et B sur chaque catégorie.
    colors = theme.palette()["series"]
    width = 0.38
    for k, (slot, values) in enumerate(((comparison.a, values_a), (comparison.b, values_b))):
        bars = ax.bar([i + (k - 0.5) * width for i in range(len(categories))], values, width, label=f"{'AB'[k]}", color=colors[k])
        ax.bar_label(bars, fmt=fmt, fontsize=BAR_LABEL_SIZE + 1)
    ax.set_xticks(range(len(categories)))
    ax.set_xticklabels(categories, fontsize=8)
    ax.legend(fontsize=8)


def message(ax, title, text):
    # Affiche un message centré à la place d'un graphique lorsqu'une donnée est manquante ou indisponible.
    ax.text(0.5, 0.5, text, ha="center", va="center", transform=ax.transAxes)
    ax.set_axis_off()
    ax.set_title(title)


def compare_powers(ax, c):
    # Compare les puissances totales P, Q et S entre les installations A et B.
    keys = (("p_kw", "P (kW)"), ("q_kvar", "Q (kvar)"), ("s_kva", "S (kVA)"))
    grouped_bars(ax, c, [label for _, label in keys], [c.values_a[k] for k, _ in keys], [c.values_b[k] for k, _ in keys])
    ax.set_title("Puissances totales")


def compare_currents(ax, c):
    # Compare les courants efficaces par conducteur après compensation entre A et B.
    three = c.a.project.source.phases == 3 or c.b.project.source.phases == 3
    names = ["L1", "L2", "L3", "N"] if three else ["L1", "N"]
    grab = lambda slot: [abs(slot.project.result.currents_after.get(n, 0)) if slot.project.source.phases == 3 or n in ("L1", "N") else 0 for n in names]
    grouped_bars(ax, c, names, grab(c.a), grab(c.b))
    ax.set_ylabel("Courant efficace après compensation (A)")
    ax.set_title("Courants par conducteur")


def compare_bill(ax, c):
    # Compare les coûts annuels hors taxes par poste (avec compensation) entre les deux installations.
    if c.a.project.result.billing is None or c.b.project.result.billing is None:
        return message(ax, "Facture annuelle par poste", "Facture indisponible pour l'une des installations\n(voir l'onglet Facture MT)")
    items = (("Prime fixe", lambda b: b.fixed_dh), ("Énergie des charges", lambda b: b.energy_ht),
             ("Pertes transformateur", lambda b: b.losses_ht), ("Énergie réactive", lambda b: b.reactive_dh))
    annual = lambda slot, part: 6 * sum(part(bill) for bill in slot.project.result.billing.after.values())
    grouped_bars(ax, c, [name for name, _ in items], [annual(c.a, part) for _, part in items], [annual(c.b, part) for _, part in items])
    ax.set_ylabel("DH par an (HT, avec compensation)")
    ax.set_title("Facture annuelle par poste")


def compare_per_m2(ax, c):
    # Compare les ratios surfaciques de puissance, d'énergie et de coût lorsque la surface est renseignée.
    keys = (("w_m2", "W/m²"), ("kwh_m2", "kWh/m²/an"), ("cost_m2", "DH/m²/an"))
    if any(c.values_a[k] is None or c.values_b[k] is None for k, _ in keys):
        return message(ax, "Indicateurs par m²", "Renseignez la surface (m²) de A et de B\npour comparer des installations de tailles différentes")
    grouped_bars(ax, c, [label for _, label in keys], [c.values_a[k] for k, _ in keys], [c.values_b[k] for k, _ in keys], fmt="%.1f")
    ax.set_title("Indicateurs ramenés à la surface")


COMPARISON_CHARTS = {"Puissances": compare_powers, "Courants par conducteur": compare_currents,
                     "Facture annuelle par poste": compare_bill, "Indicateurs par m²": compare_per_m2}
COMPARISON_CHART_NAMES = list(COMPARISON_CHARTS)


def draw_comparison_chart(fig, name, comparison):
    # Efface la figure puis dessine le graphique comparatif demandé avec les couleurs du thème courant.
    with rc_context(theme.mpl_rc()):
        fig.clear()
        fig.set_facecolor(theme.palette()["surface"])
        ax = fig.add_subplot(1, 1, 1)
        COMPARISON_CHARTS[name](ax, comparison)
        ax.grid(axis="y", alpha=0.5)
        ax.set_axisbelow(True)
        fig.tight_layout()