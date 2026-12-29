from PySide6.QtCore import QRectF

CELL_PX = 128


class LabelPlacer:
    """Finds the labels on screen that do not overlap; earlier ones win. A grid keeps the number
    of comparisons small."""

    def __init__(self):
        self._placed: dict[tuple[int, int], list[QRectF]] = {}

    def place(self, rect: QRectF) -> bool:
        """Whether the rectangle is free of the labels placed so far; then it is placed."""

        columns = range(int(rect.left() // CELL_PX), int(rect.right() // CELL_PX) + 1)
        rows = range(int(rect.top() // CELL_PX), int(rect.bottom() // CELL_PX) + 1)
        cells = [self._placed.setdefault((x, y), []) for x in columns for y in rows]

        if any(rect.intersects(other) for cell in cells for other in cell):
            return False

        for cell in cells:
            cell.append(rect)

        return True
