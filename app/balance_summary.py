def summary(balance, max_lines=12):
    # Indique qu'aucun déplacement n'est nécessaire si l'équilibrage est déjà optimal.
    if not balance.moves:
        return "Les phases sont déjà aussi équilibrées que possible : aucun circuit à déplacer."

    # Prépare l'en-tête avec le nombre de déplacements et l'évolution globale sur l'installation.
    lines = [f"{len(balance.moves)} circuit(s) monophasé(s) changeraient de phase.", "",
             f"Courant de neutre (installation) : {balance.neutral_before:.1f} A → {balance.neutral_after:.1f} A",
             f"Écart entre phases (installation) : {balance.spread_before:.1f} A → {balance.spread_after:.1f} A", "", "Par tableau :"]

    # Ajoute l'impact avant/après équilibrage pour chaque tableau électrique.
    for board, s in balance.boards.items():
        lines.append(f"  {board} : neutre {s.neutral_before:.1f} → {s.neutral_after:.1f} A, écart {s.spread_before:.1f} → {s.spread_after:.1f} A")

    # Liste les circuits à permuter, en tronquant si le nombre dépasse max_lines.
    lines += ["", "Circuits déplacés :"]
    lines += [f"  {name} : {old} → {new}" for _, name, old, new in balance.moves[:max_lines]]
    if len(balance.moves) > max_lines:
        lines.append(f"  … et {len(balance.moves) - max_lines} autre(s)")

    # Ajoute une demande de confirmation avec rappel de sauvegarde avant application.
    lines += ["", "Appliquer ? (enregistrez d'abord l'installation si vous voulez pouvoir revenir en arrière)"]
    return "\n".join(lines)