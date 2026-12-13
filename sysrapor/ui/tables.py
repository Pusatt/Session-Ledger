"""Tablo modelleri ve çizim yardımcıları."""
from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, QSortFilterProxyModel, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

SORT_ROLE = Qt.ItemDataRole.UserRole
FRACTION_ROLE = Qt.ItemDataRole.UserRole + 1
SEARCH_ROLE = Qt.ItemDataRole.UserRole + 2

_TR_FOLD = str.maketrans({"İ": "i", "I": "ı", "ı": "i"})


def fold(text: str) -> str:
    """Türkçe karakterlere duyarlı, büyük/küçük harf ve ı/i farkını yok sayan arama anahtarı."""
    return text.translate(_TR_FOLD).casefold().replace("i̇", "i")


class Cell:
    __slots__ = ("text", "sort", "align", "tooltip", "fraction", "muted")

    def __init__(self, text: str, sort=None, align: str = "left", tooltip: str = "",
                 fraction: float | None = None, muted: bool = False):
        self.text = text
        self.sort = text if sort is None else sort
        self.align = align
        self.tooltip = tooltip
        self.fraction = fraction
        self.muted = muted


class RowsModel(QAbstractTableModel):
    def __init__(self, headers: list[str], right_cols: tuple[int, ...] = (), parent=None):
        super().__init__(parent)
        self.headers = headers
        self.right_cols = set(right_cols)
        self.rows: list[list[Cell]] = []
        self._search: list[str] = []
        self.muted_color = QColor("#888888")

    def set_rows(self, rows: list[list[Cell]]) -> None:
        self.beginResetModel()
        self.rows = rows
        self._search = [fold(" ".join(c.text for c in r)) for r in rows]
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):  # noqa: N802
        return 0 if parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if orientation == Qt.Orientation.Horizontal:
            if role == Qt.ItemDataRole.DisplayRole:
                return self.headers[section]
            if role == Qt.ItemDataRole.TextAlignmentRole:
                h = Qt.AlignmentFlag.AlignRight if section in self.right_cols else Qt.AlignmentFlag.AlignLeft
                return int(h | Qt.AlignmentFlag.AlignVCenter)
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        cell = self.rows[index.row()][index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            return cell.text
        if role == SORT_ROLE:
            return cell.sort
        if role == FRACTION_ROLE:
            return cell.fraction
        if role == SEARCH_ROLE:
            return self._search[index.row()]
        if role == Qt.ItemDataRole.ToolTipRole:
            return cell.tooltip or None
        if role == Qt.ItemDataRole.ForegroundRole and cell.muted:
            return self.muted_color
        if role == Qt.ItemDataRole.TextAlignmentRole:
            h = Qt.AlignmentFlag.AlignRight if cell.align == "right" else Qt.AlignmentFlag.AlignLeft
            return int(h | Qt.AlignmentFlag.AlignVCenter)
        return None


class SearchProxy(QSortFilterProxyModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSortRole(SORT_ROLE)
        self._tokens: list[str] = []

    def set_query(self, text: str) -> None:
        self._tokens = [t for t in fold(text).split() if t]
        self.invalidateFilter() if hasattr(self, "invalidateFilter") else self.invalidate()

    def filterAcceptsRow(self, row, parent):  # noqa: N802
        if not self._tokens:
            return True
        idx = self.sourceModel().index(row, 0, parent)
        hay = self.sourceModel().data(idx, SEARCH_ROLE) or ""
        return all(t in hay for t in self._tokens)

    def lessThan(self, left, right):  # noqa: N802
        a, b = left.data(SORT_ROLE), right.data(SORT_ROLE)
        try:
            return a < b
        except TypeError:
            return str(a) < str(b)


class BarDelegate(QStyledItemDelegate):
    """Oranı ince yatay çubuk olarak çizer, yanında metni gösterir."""

    def __init__(self, bar: str, track: str, parent=None):
        super().__init__(parent)
        self.set_colors(bar, track)

    def set_colors(self, bar: str, track: str) -> None:
        self.bar, self.track = QColor(bar), QColor(track)

    def paint(self, painter: QPainter, option, index):
        frac = index.data(FRACTION_ROLE)
        if frac is None:
            return super().paint(painter, option, index)
        painter.save()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, option.palette.highlight())
        r = option.rect.adjusted(10, 0, -10, 0)
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        fm = option.fontMetrics
        text_w = fm.horizontalAdvance("100 %") + 10
        bar_w = max(10, r.width() - text_w)
        h = 6
        y = r.center().y() - h / 2 + 1
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self.track)
        painter.drawRoundedRect(QRectF(r.left(), y, bar_w, h), 3, 3)
        if frac > 0:
            painter.setBrush(self.bar)
            painter.drawRoundedRect(QRectF(r.left(), y, max(h, bar_w * min(1.0, frac)), h), 3, 3)
        painter.setPen(option.palette.text().color())
        painter.drawText(r.adjusted(bar_w + 10, 0, 0, 0),
                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), text)
        painter.restore()
