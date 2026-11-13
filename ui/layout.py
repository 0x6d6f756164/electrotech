"""Column layout rule for the tables (pure Python, tested).

Each column is first sized to its content; if the table is wider than the sum of those widths, the spare room is shared
EVENLY between all the columns (so no single column, like the last one, looks stretched). If the table is too narrow
nothing changes and the horizontal scroll bar appears.
"""


def spread(widths, available):
    """widths = content width of each column (pixels), available = width of the table's visible area. Returns the new widths."""
    free = available - sum(widths)
    if not widths or free <= 0:
        return list(widths)
    extra, remainder = divmod(free, len(widths))                 # the remainder pixels go one by one to the first columns
    return [w + extra + (1 if i < remainder else 0) for i, w in enumerate(widths)]
