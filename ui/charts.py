"""The result charts (matplotlib only, no Qt). One function per chart; draw_chart() picks one by its name.

The brief asks for "tables and/or charts that make it easy to compare sections, powers, currents and voltage drops".
"""
from math import nan

OK_COLOR, BAD_COLOR = "tab:blue", "tab:red"
BAR_LABEL_SIZE = 7


def small_font(n):
    """Fewer pixels per bar when there are many circuits: shrink the labels."""
    return 8 if n <= 20 else 6.5


def draw_sections(ax, project):
    rows = project.result.rows
    n = len(rows)
    names = [r.circuit.name for r in rows]
    computed = [r.sizing.section_mm2 if r.sizing else 0 for r in rows]
    installed = [r.circuit.installed_section_mm2 if r.circuit.installed_section_mm2 is not None else nan for r in rows]
    has_installed = any(v == v for v in installed)                        # nan != nan
    h = 0.4 if has_installed else 0.7
    y = list(range(n))
    ax.barh([i - (h / 2 if has_installed else 0) for i in y], computed, h, color=OK_COLOR, label="Calculée par le programme")
    if has_installed:
        ax.barh([i + h / 2 for i in y], [0 if v != v else v for v in installed], h, color="tab:gray", label="Installée (schéma réel)")
    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=small_font(n))
    ax.invert_yaxis()
    ax.set_xlabel("Section (mm²)")
    ax.set_title("Section des câbles par circuit")
    ax.legend(loc="lower right", fontsize=8)


def draw_voltage_drops(ax, project):
    rows = [r for r in project.result.rows if r.sizing]
    n = len(rows)
    y = list(range(n))
    colors = [OK_COLOR if r.sizing.ok else BAD_COLOR for r in rows]
    ax.barh(y, [r.sizing.drop_pct for r in rows], 0.7, color=colors)
    ax.plot([r.circuit.max_drop_pct for r in rows], y, ls="none", marker="|", color="black", ms=12, mew=2, label="Limite du circuit")
    ax.set_yticks(y)
    ax.set_yticklabels([r.circuit.name for r in rows], fontsize=small_font(n))
    ax.invert_yaxis()
    ax.set_xlabel("Chute de tension (%)")
    ax.set_title("Chute de tension par circuit (rouge = au-dessus de la limite)")
    ax.legend(loc="lower right", fontsize=8)


def draw_powers(ax, project):
    totals, after = project.result.totals, project.result.compensation.after
    groups = [("TOTAL" if board == "ALL" else board, p) for board, p in totals.items()] + [("TOTAL après compensation", after)]
    series = [("P (kW)", [p.p_kw for _, p in groups]), ("Q (kvar)", [p.q_kvar for _, p in groups]), ("S (kVA)", [p.s_kva for _, p in groups])]
    width = 0.27
    for k, (label, values) in enumerate(series):
        bars = ax.bar([i + (k - 1) * width for i in range(len(groups))], values, width, label=label)
        ax.bar_label(bars, fmt="%.0f", fontsize=BAR_LABEL_SIZE)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels([name for name, _ in groups], fontsize=8)
    ax.set_title("Puissances active, réactive et apparente par tableau")
    ax.legend(fontsize=8)


def draw_currents(ax, project):
    names = ["L1", "L2", "L3", "N"] if project.source.phases == 3 else ["L1", "N"]
    before, after = project.result.currents_before, project.result.currents_after
    width = 0.38
    for k, (label, currents) in enumerate((("Avant compensation", before), ("Après compensation", after))):
        bars = ax.bar([i + (k - 0.5) * width for i in range(len(names))], [abs(currents[n]) for n in names], width, label=label)
        ax.bar_label(bars, fmt="%.0f", fontsize=BAR_LABEL_SIZE + 1)
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(names)
    ax.set_ylabel("Courant efficace (A)")
    ax.set_title("Courants fournis par la source, par conducteur")
    ax.legend(fontsize=8)


def draw_billing(ax, project):
    billing = project.result.billing
    if billing is None:
        ax.text(0.5, 0.5, f"Facture indisponible :\n{project.result.billing_error}", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        ax.set_title("Facture MT")
        return

    def monthly(which, part):                                    # average month of the year, in DH excl. VAT
        return sum(part(getattr(billing, which)[s]) for s in billing.before) / len(billing.before)
    items = [("Prime fixe", lambda b: b.fixed_dh), ("Énergie des charges", lambda b: b.energy_ht),
             ("Pertes transformateur", lambda b: b.losses_ht), ("Énergie réactive", lambda b: b.reactive_dh)]
    width = 0.38
    for k, (label, which) in enumerate((("Avant compensation", "before"), ("Après compensation", "after"))):
        bars = ax.bar([i + (k - 0.5) * width for i in range(len(items))], [monthly(which, part) for _, part in items], width, label=label)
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


def draw_chart(fig, name, project):
    """Clear the figure and draw the chart called `name` from project.result."""
    fig.clear()
    ax = fig.add_subplot(1, 1, 1)
    CHARTS[name](ax, project)
    ax.grid(axis="x" if name in ("Sections des câbles", "Chutes de tension") else "y", alpha=0.3)
    ax.set_axisbelow(True)
    fig.tight_layout()
