"""Console demo of the engine on the data center preset. Run:  python demo.py"""
from engine.analysis import analyze
from engine.balancing import balance_phases
from engine.installation import PRESETS_DIR, load_preset

source, circuits, raw = load_preset(PRESETS_DIR / "data_center.json")
a = analyze(source, circuits, target_cos=0.95)

print(f"=== {raw['name']} ===\n")
print(f"{'circuit':<14}{'S kVA':>7}{'Ib A':>7}{'In A':>6}{'section':>9}{'installed':>10}{'drop %':>8}  decided by")
for row in a.rows:
    c, s = row.circuit, row.sizing
    if s is None:
        print(f"{c.name:<14}{c.power.s_kva:>7.1f}{row.ib:>7.1f}  !! {row.error}")
        continue
    print(f"{c.name:<14}{c.power.s_kva:>7.1f}{s.ib:>7.1f}{s.breaker_a:>6}{s.section_mm2:>9}"
          f"{str(c.installed_section_mm2):>10}{s.drop_pct:>8.2f}  {s.limited_by}{'' if s.ok else '  !! FAILS'}")

print("\n--- Totals (nameplate sum, no diversity factor) ---")
for board, t in a.totals.items():
    declared = raw["boards"].get(board, {}).get("declared_kva", "-")
    print(f"{board:<5} P={t.p_kw:7.1f} kW  Q={t.q_kvar:7.1f} kvar  S={t.s_kva:7.1f} kVA  "
          f"cos_phi={t.cos_phi:.3f}   (schema declares: {declared} kVA)")

comp = a.compensation
print(f"\n--- Compensation to cos_phi 0.95 ---")
print(f"Qc needed {comp.qc_needed_kvar:.1f} kvar -> bank {comp.qc_installed_kvar:.0f} kvar | "
      f"C = {comp.c_delta_uf:.0f} uF (delta) | cos_phi after = {comp.after.cos_phi:.3f}")

print("\n--- Phase currents (A) ---")
for ph in ("L1", "L2", "L3", "N"):
    print(f"{ph}: before {abs(a.currents_before[ph]):7.1f}   after {abs(a.currents_after[ph]):7.1f}")

b = balance_phases(circuits, source)
print(f"\n--- Phase balancing ({len(b.moves)} circuits would change phase) ---")
print(f"neutral {b.neutral_before:.1f} -> {b.neutral_after:.1f} A | spread between phases {b.spread_before:.1f} -> {b.spread_after:.1f} A")
