from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QStyledItemDelegate, QLineEdit, QComboBox

from model import JsonNode, TYPE_COLOR


class SpreadsheetModel(QAbstractTableModel):
    """
    Displays a JsonNode's children as a 2-D table.

    Table mode  (children are objects):
        columns = union of all keys across child objects
        rows    = one per child object
        Example: array of user objects → name | age | email …

    KV mode (children are primitives / mixed):
        columns = Key | Value | Type
        rows    = one per child
    """

    data_modified = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._node: JsonNode | None = None
        self._columns: list[str] = []
        self._rows: list[JsonNode] = []
        self._mode: str = "kv"   # "table" | "kv"

    # ── Public API ───────────────────────────────────────────────────────────

    def load_node(self, node: JsonNode | None):
        self.beginResetModel()
        self._node = node
        self._columns = []
        self._rows = []
        self._mode = "kv"

        if node is not None and node.has_children:
            children = node._children or []
            if any(c._type == "object" for c in children):
                # Table mode: union of keys across all object children
                self._mode = "table"
                seen: dict[str, bool] = {}
                for c in children:
                    if c._type == "object":
                        for sub in (c._children or []):
                            seen.setdefault(str(sub.key), True)
                self._columns = list(seen.keys())
                self._rows = children
            else:
                # KV mode
                self._mode = "kv"
                label = "Index" if node._type == "array" else "Key"
                self._columns = [label, "Value", "Type"]
                self._rows = children

        self.endResetModel()

    @property
    def current_node(self) -> JsonNode | None:
        return self._node

    def node_at(self, index: QModelIndex) -> JsonNode | None:
        """Return the JsonNode for a cell — used for drill-in on double-click."""
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        row_node = self._rows[index.row()]
        return self._resolve(row_node, index.column())

    # ── QAbstractTableModel ──────────────────────────────────────────────────

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self._columns)

    def headerData(self, section: int, orientation: Qt.Orientation,
                   role: int = Qt.DisplayRole):
        if role == Qt.DisplayRole:
            if orientation == Qt.Horizontal and section < len(self._columns):
                return self._columns[section]
            if orientation == Qt.Vertical and section < len(self._rows):
                return str(self._rows[section].key)
        return None

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid():
            return None
        row_node = self._rows[index.row()]
        col = index.column()

        if self._mode == "table":
            cell = self._resolve(row_node, col)
            if role == Qt.DisplayRole:
                return cell.display_value() if cell else ""
            if role == Qt.EditRole:
                return cell.get_edit_value() if (cell and not cell.has_children) else None
            if role == Qt.ForegroundRole and cell:
                h = TYPE_COLOR.get(cell.type_name)
                return QBrush(QColor(h)) if h else None
            if role == Qt.TextAlignmentRole and cell:
                if cell.type_name == "number":
                    return int(Qt.AlignRight | Qt.AlignVCenter)
                return int(Qt.AlignLeft | Qt.AlignVCenter)
            if role == Qt.UserRole:
                return cell
        else:
            # KV mode
            if role == Qt.DisplayRole:
                if col == 0: return str(row_node.key)
                if col == 1: return row_node.display_value()
                if col == 2: return row_node.type_name
            if role == Qt.EditRole:
                if col == 1 and not row_node.has_children:
                    return row_node.get_edit_value()
            if role == Qt.ForegroundRole and col in (1, 2):
                h = TYPE_COLOR.get(row_node.type_name)
                return QBrush(QColor(h)) if h else None
            if role == Qt.TextAlignmentRole:
                if col == 1 and row_node.type_name == "number":
                    return int(Qt.AlignRight | Qt.AlignVCenter)
                return int(Qt.AlignLeft | Qt.AlignVCenter)
            if role == Qt.UserRole:
                return row_node if col == 1 else None

        return None

    def setData(self, index: QModelIndex, value, role: int = Qt.EditRole) -> bool:
        if not index.isValid() or role != Qt.EditRole:
            return False
        row_node = self._rows[index.row()]
        col = index.column()

        if self._mode == "table":
            cell = self._resolve(row_node, col)
        else:
            cell = row_node if col == 1 else None

        if cell is None or cell.has_children or cell.type_name == "null":
            return False

        try:
            t = cell.type_name
            if t == "boolean":
                new_val: object = value if isinstance(value, bool) else str(value).lower() in ("true", "1", "yes", "on")
            elif t == "number":
                s = str(value).strip()
                try:
                    new_val = int(s)
                except ValueError:
                    new_val = float(s)
            else:
                new_val = str(value)
        except (ValueError, TypeError):
            return False

        cell.set_primitive(new_val)
        self.dataChanged.emit(index, index, [Qt.DisplayRole, Qt.EditRole])
        self.data_modified.emit()
        return True

    def flags(self, index: QModelIndex) -> Qt.ItemFlags:
        if not index.isValid():
            return Qt.NoItemFlags
        row_node = self._rows[index.row()]
        col = index.column()
        base = Qt.ItemIsEnabled | Qt.ItemIsSelectable

        if self._mode == "table":
            cell = self._resolve(row_node, col)
            if cell and not cell.has_children and cell.type_name != "null":
                return base | Qt.ItemIsEditable
        else:
            if col == 1 and not row_node.has_children and row_node.type_name != "null":
                return base | Qt.ItemIsEditable

        return base

    # ── Internal ─────────────────────────────────────────────────────────────

    def _resolve(self, row_node: JsonNode, col: int) -> JsonNode | None:
        """Find the sub-node for (row, col) in table mode."""
        if col >= len(self._columns):
            return None
        key = self._columns[col]
        if row_node._type == "object":
            for child in (row_node._children or []):
                if str(child.key) == key:
                    return child
        return None


# ── Delegate ─────────────────────────────────────────────────────────────────

class SpreadsheetDelegate(QStyledItemDelegate):
    """Type-aware editor for the spreadsheet table."""

    def createEditor(self, parent, option, index):
        node: JsonNode | None = index.data(Qt.UserRole)
        if node is None or node.has_children or node.type_name == "null":
            return None
        if node.type_name == "boolean":
            box = QComboBox(parent)
            box.addItems(["true", "false"])
            return box
        editor = QLineEdit(parent)
        editor.setFrame(False)
        return editor

    def setEditorData(self, editor, index):
        node: JsonNode | None = index.data(Qt.UserRole)
        if isinstance(editor, QComboBox):
            val = node._value if node else False
            editor.setCurrentIndex(0 if val else 1)
        elif isinstance(editor, QLineEdit):
            val = index.data(Qt.EditRole)
            editor.setText(str(val) if val is not None else "")
            editor.selectAll()

    def setModelData(self, editor, model, index):
        if isinstance(editor, QComboBox):
            model.setData(index, editor.currentText() == "true", Qt.EditRole)
        elif isinstance(editor, QLineEdit):
            model.setData(index, editor.text(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)
