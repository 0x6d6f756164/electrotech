"""Règle de mise en page des colonnes pour les tableaux"""

def spread(widths, available):
    """Répartit l'espace libre (`available - sum(widths)`) entre `widths` (en pixels) et retourne les nouvelles largeurs."""
    free = available - sum(widths)
    if not widths or free <= 0:
        return list(widths)
    # Distribue la part entière puis répartit le reste pixel par pixel sur les premières colonnes.
    extra, remainder = divmod(free, len(widths))
    return [w + extra + (1 if i < remainder else 0) for i, w in enumerate(widths)]