"""Tableaux et textes de résultats, construits une seule fois et affichés à trois endroits : dans la fenêtre, dans l'export Excel et dans le rapport PDF.
"""
from cmath import phase
from math import degrees

from engine.billing import SEASONS

DECIDED_BY = {"current capacity": "courant admissible", "voltage drop": "chute de tension"}
CABLE_HEADERS = ["Circuit", "S (kVA)", "Ib (A)", "Calibre (A)", "Section (mm²)", "Installée (mm²)", "Chute (%)", "Limite (%)",
                 "Conformité", "Section imposée par", "Iz corrigé (A)", "k température", "k groupement"]
POWER_HEADERS = ["Tableau", "P (kW)", "Q (kvar)", "S (kVA)", "cos φ"]
CURRENT_HEADERS = ["Conducteur", "|I| avant (A)", "Angle avant (°)", "|I| après (A)", "Angle après (°)"]
BILLING_HEADERS = ["Poste (DH)", "Avant : quantité", "Avant : montant", "Après : quantité", "Après : montant"]
COMPARISON_HEADERS = ["Indicateur", "A", "B", "Écart (B − A)", "Écart (%)"]


def dh(x):
    # Formate un montant en dirhams à l'entier le plus proche avec des espaces comme séparateurs de milliers.
    return f"{x:,.0f}".replace(",", " ")


def cable_table(result):
    """Construit le tableau de dimensionnement des câbles et retourne (en-têtes, lignes, indices des lignes en erreur)."""
    rows, red = [], []
    for r, row in enumerate(result.rows):
        c, s = row.circuit, row.sizing
        installed = "" if c.installed_section_mm2 is None else f"{c.installed_section_mm2:g}"
        # Affiche le message d'erreur et marque la ligne en rouge si le circuit n'a pas pu être dimensionné.
        if s is None:
            rows.append([c.name, f"{c.power.s_kva:.1f}", f"{row.ib:.1f}", "", "", installed, "", "", row.error, "", "", "", "", ""])
            red.append(r)
            continue
        # Remplit les résultats de calcul et signale en rouge toute chute de tension dépassant la limite autorisée.
        rows.append([c.name, f"{c.power.s_kva:.1f}", f"{s.ib:.1f}", s.breaker_a, f"{s.section_mm2:g}", installed,
                     f"{s.total_pct:.2f}", f"{c.max_drop_pct:g}", "OK" if s.ok else "Chute de tension trop élevée", DECIDED_BY[s.limited_by],
                     f"{s.iz_a:.0f}", f"{s.k_temperature:.2f}", f"{s.k_grouping:.2f}"])
        if not s.ok:
            red.append(r)
    return CABLE_HEADERS, rows, red


def power_table(result):
    # Rassemble le bilan des puissances par tableau puis ajoute la ligne globale après compensation.
    rows = [[board, f"{p.p_kw:.1f}", f"{p.q_kvar:.1f}", f"{p.s_kva:.1f}", f"{p.cos_phi:.3f}"] for board, p in result.totals.items()]
    a = result.compensation.after
    rows.append(["TOTAL après compensation", f"{a.p_kw:.1f}", f"{a.q_kvar:.1f}", f"{a.s_kva:.1f}", f"{a.cos_phi:.3f}"])
    return POWER_HEADERS, rows


def compensation_text(project):
    # Rédige la phrase de synthèse sur la batterie de condensateurs requise et les capacités par branche.
    comp = project.result.compensation
    if project.source.phases == 3:
        caps = f"{comp.c_delta_uf:.0f} µF par condensateur en triangle ({comp.c_star_uf:.0f} µF en étoile)"
    else:
        caps = f"{comp.c_star_uf:.0f} µF (un seul condensateur)"
    return (f"Pour atteindre cos φ = {project.target_cos:.2f} : Qc nécessaire = {comp.qc_needed_kvar:.1f} kvar, "
            f"batterie installée = {comp.qc_installed_kvar:.0f} kvar, soit {caps}. cos φ obtenu = {comp.after.cos_phi:.3f}.")


def current_table(result):
    # Présente l'amplitude et l'angle de phase de chaque conducteur avant et après compensation.
    before, after = result.currents_before, result.currents_after
    rows = [[name, f"{abs(before[name]):.1f}", f"{degrees(phase(before[name])):.1f}", f"{abs(after[name]):.1f}", f"{degrees(phase(after[name])):.1f}"]
            for name in ("L1", "L2", "L3", "N")]
    return CURRENT_HEADERS, rows


def billing_table(result, season):
    """Construit le détail de la facture moyenne tension pour la saison donnée, ou retourne None si indisponible."""
    b = result.billing
    if b is None:
        return None
    before, after = b.before[season], b.after[season]
    # Ajoute la prime fixe, chaque tranche horaire d'énergie active, les pertes transformateur, le réactif et les totaux.
    rows = [[f"Prime fixe (puissance souscrite {before.subscribed_kw:g} kW)", "", dh(before.fixed_dh), "", dh(after.fixed_dh)]]
    for slot in before.kwh_load:
        rows.append([f"Énergie des charges, {slot}", f"{dh(before.kwh_load[slot])} kWh", dh(before.dh_load[slot]),
                     f"{dh(after.kwh_load[slot])} kWh", dh(after.dh_load[slot])])
    rows.append(["Pertes du transformateur (toutes tranches)", f"{dh(sum(before.kwh_loss.values()))} kWh", dh(before.losses_ht),
                 f"{dh(sum(after.kwh_loss.values()))} kWh", dh(after.losses_ht)])
    rows.append(["Énergie réactive facturée", f"{dh(before.excess_kvarh)} kvarh", dh(before.reactive_dh), f"{dh(after.excess_kvarh)} kvarh", dh(after.reactive_dh)])
    rows.append(["TOTAL HT", "", dh(before.total_ht), "", dh(after.total_ht)])
    rows.append(["TVA", "", dh(before.vat), "", dh(after.vat)])
    rows.append(["TOTAL TTC", "", dh(before.total_ttc), "", dh(after.total_ttc)])
    return BILLING_HEADERS, rows


def billing_text(result, season=SEASONS[0]):
    # Résume le coût annuel estimé, l'économie générée par la compensation et les caractéristiques du transformateur.
    b = result.billing
    if b is None:
        return f"Facture indisponible : {result.billing_error}"
    before, after = b.before[season], b.after[season]
    sn, p0, pcc = b.transformer
    text = (f"Facture annuelle estimée : {dh(b.annual_ttc('before'))} DH TTC avant compensation, {dh(b.annual_ttc('after'))} DH après "
            f"(économie : {dh(b.saving_year_ttc)} DH par an avec une batterie de {b.qc_kvar:.0f} kvar). "
            f"cos φ facturé : {before.cos_phi:.3f} → {after.cos_phi:.3f}. "
            f"Transformateur utilisé : {sn:g} kVA, pertes à vide {p0:.0f} W, en charge {pcc:.0f} W.")
    if sum(before.kwh_load.values()) == 0:
        text += " Aucune énergie : renseignez « Heures/mois » dans le tableau des circuits."
    if b.provisional:
        text += "  ATTENTION : tarif et transformateur PROVISOIRES (data/tariff.json, data/transformer.json)."
    return text


def summary_lines(project):
    """Prépare les couples (libellé, valeur) affichés sur la page de garde du rapport PDF et la feuille « Résumé »."""
    result, source, d = project.result, project.source, project.defaults
    total = result.totals["ALL"]
    failing = sum(1 for r in result.rows if r.sizing is None or not r.sizing.ok)
    provisional = any(r.sizing and r.sizing.provisional for r in result.rows)
    lines = [
        ("Installation", project.meta.get("name", "Installation sans nom")),
        ("Source", f"{'triphasée' if source.phases == 3 else 'monophasée'}, {source.v_phase:g} V simple, {source.freq_hz:g} Hz"),
        ("Conditions d'installation par défaut", f"mode de pose {d.method}, isolant {d.insulation}, {d.ambient_c:g} °C"),
        ("Nombre de circuits", str(len(result.rows))),
        ("Puissances totales", f"P = {total.p_kw:.1f} kW, Q = {total.q_kvar:.1f} kvar, S = {total.s_kva:.1f} kVA, cos φ = {total.cos_phi:.3f}"),
        ("Compensation", compensation_text(project)),
        ("Courants (avant compensation)", ", ".join(f"{n} = {abs(result.currents_before[n]):.0f} A" for n in ("L1", "L2", "L3", "N") if source.phases == 3 or n in ("L1", "N"))),
        ("Circuits non conformes", f"{failing} sur {len(result.rows)}"),
        ("Facture", billing_text(result)),
    ]
    if provisional:
        lines.append(("ATTENTION", "Les tables de câbles utilisées sont PROVISOIRES : résultats à ne pas utiliser pour une installation réelle."))
    return lines


def format_value(value, indicator):
    # Formate la valeur d'un indicateur selon sa précision décimale, ou affiche un tiret si elle est absente.
    return "—" if value is None else f"{value:,.{indicator.decimals}f}".replace(",", " ")


def comparison_table(comparison):
    """Construit le tableau comparatif et retourne (en-têtes, lignes, verdicts) pour B par rapport à A."""
    rows, verdicts = [], []
    for r in comparison.rows:
        ind = r.indicator
        label = f"{ind.label} ({ind.unit})" if ind.unit else ind.label
        delta = "—" if r.delta is None else f"{r.delta:+,.{ind.decimals}f}".replace(",", " ")
        pct = "—" if r.pct is None else f"{r.pct:+.1f} %"
        rows.append([label, format_value(r.a, ind), format_value(r.b, ind), delta, pct])
        verdicts.append(r.verdict)
    return COMPARISON_HEADERS, rows, verdicts