"""The French text of the confirmation box shown before phases are changed (no Qt)."""


def summary(balance, max_lines=12):
    if not balance.moves:
        return "Les phases sont déjà aussi équilibrées que possible : aucun circuit à déplacer."
    lines = [f"{len(balance.moves)} circuit(s) monophasé(s) changeraient de phase.", "",
             f"Courant de neutre (installation) : {balance.neutral_before:.1f} A → {balance.neutral_after:.1f} A",
             f"Écart entre phases (installation) : {balance.spread_before:.1f} A → {balance.spread_after:.1f} A", "", "Par tableau :"]
    for board, s in balance.boards.items():
        lines.append(f"  {board} : neutre {s.neutral_before:.1f} → {s.neutral_after:.1f} A, écart {s.spread_before:.1f} → {s.spread_after:.1f} A")
    lines += ["", "Circuits déplacés :"]
    lines += [f"  {name} : {old} → {new}" for _, name, old, new in balance.moves[:max_lines]]
    if len(balance.moves) > max_lines:
        lines.append(f"  … et {len(balance.moves) - max_lines} autre(s)")
    lines += ["", "Appliquer ? (enregistrez d'abord l'installation si vous voulez pouvoir revenir en arrière)"]
    return "\n".join(lines)
