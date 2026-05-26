import json
from typing import Any, Optional
from PySide6.QtCore import QAbstractItemModel, QModelIndex, Qt
from PySide6.QtGui import QBrush, QColor, QFont


class JsonNode:
    def __init__(self, key: Any, value: Any, parent: Optional["JsonNode"] = None):
        self.key = key
        self.parent = parent
        self._type = self._detect_type(value)
        self._value: Any = None
        self._children: Optional[list["JsonNode"]] = None

        if self._type == "object":
            self._children = [JsonNode(k, v, self) for k, v in value.items()]
        elif self._type == "array":
            self._children = [JsonNode(i, v, self) for i, v in enumerate(value)]
        else:
            self._value = value

    @staticmethod
    def _detect_type(value: Any) -> str:
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, dict):
            return "object"
        if isinstance(value, list):
            return "array"
        if isinstance(value, (int, float)):
            return "number"
        if isinstance(value, str):
            return "string"
        if value is None:
            return "null"
        return "string"

    @property
    def type_name(self) -> str:
        return self._type

    @property
    def has_children(self) -> bool:
        return self._type in ("object", "array")

    @property
    def child_count(self) -> int:
        return len(self._children) if self._children is not None else 0

    def child(self, row: int) -> Optional["JsonNode"]:
        if self._children and 0 <= row < len(self._children):
            return self._children[row]
        return None

    def row(self) -> int:
        if self.parent and self.parent._children:
            try:
                return self.parent._children.index(self)
            except ValueError:
                pass
        return 0

    def display_value(self) -> str:
        if self._type == "object":
            n = len(self._children) if self._children else 0
            return f"{{  {n} {'key' if n == 1 else 'keys'}  }}"
        if self._type == "array":
            n = len(self._children) if self._children else 0
            return f"[  {n} {'item' if n == 1 else 'items'}  ]"
        if self._type == "null":
            return "null"
        if self._type == "boolean":
            return "true" if self._value else "false"
        s = str(self._value)
        return s[:120] + "…" if len(s) > 120 else s

    def get_edit_value(self) -> Any:
        if self._type == "boolean":
            return self._value
        if self._type == "null":
            return ""
        return str(self._value) if self._value is not None else ""

    def set_primitive(self, value: Any):
        self._type = self._detect_type(value)
        self._value = value
        self._children = None

    def convert_to(self, new_type: str):
        if new_type == self._type:
            return
        if new_type == "null":
            self._type, self._value, self._children = "null", None, None
        elif new_type == "boolean":
            if self._type == "string":
                v = self._value.lower() not in ("", "false", "0", "null", "no")
            elif self._type == "number":
                v = bool(self._value)
            elif self._type in ("object", "array"):
                v = True
            else:
                v = False
            self._type, self._value, self._children = "boolean", v, None
        elif new_type == "number":
            try:
                raw = float(str(self._value or 0))
                v: Any = int(raw) if raw == int(raw) else raw
            except (ValueError, TypeError):
                v = 0
            self._type, self._value, self._children = "number", v, None
        elif new_type == "string":
            if self._type in ("object", "array"):
                s = json.dumps(self.to_json(), ensure_ascii=False)
            elif self._type == "null":
                s = ""
            elif self._type == "boolean":
                s = "true" if self._value else "false"
            else:
                s = str(self._value) if self._value is not None else ""
            self._type, self._value, self._children = "string", s, None
        elif new_type == "object":
            self._type, self._value, self._children = "object", None, []
        elif new_type == "array":
            self._type, self._value, self._children = "array", None, []

    def to_json(self) -> Any:
        if self._type == "object":
            return {c.key: c.to_json() for c in (self._children or [])}
        if self._type == "array":
            return [c.to_json() for c in (self._children or [])]
        if self._type == "null":
            return None
        if self._type == "boolean":
            return bool(self._value)
        return self._value


# ─── Colour palette — VS Code Default Dark Modern ───────────────────────────
TYPE_COLOR = {
    "string":  "#CE9178",  # string literal (salmon)
    "number":  "#B5CEA8",  # numeric literal (soft green)
    "boolean": "#569CD6",  # keyword blue
    "null":    "#808080",  # muted grey
    "object":  "#4EC9B0",  # teal (class/type)
    "array":   "#C586C0",  # purple (function/macro)
}
KEY_COLOR = "#9CDCFE"     # property / variable (light blue)


class JsonModel(QAbstractItemModel):
    HEADERS = ["Key", "Value", "Type"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._root = JsonNode("root", {})
        self._modified = False

    def load(self, data: Any):
        self.beginResetModel()
        self._root = JsonNode("root", data)
        self._modified = False
        self.endResetModel()

    def to_json(self) -> Any:
        return self._root.to_json()

    @property
    def modified(self) -> bool:
        return self._modified

    def mark_saved(self):
        self._modified = False

    def load_subtree(self, node: "JsonNode"):
        """Root this model at an existing node (no copy — edits share state)."""
        self.beginResetModel()
        self._root = node
        self._modified = False
        self.endResetModel()

    # ── QAbstractItemModel overrides ────────────────────────────────────────

    def index(self, row: int, col: int, parent: QModelIndex = QModelIndex()) -> QModelIndex:
        if not self.hasIndex(row, col, parent):
            return QModelIndex()
        pnode = self._root if not parent.isValid() else parent.internalPointer()
        child = pnode.child(row)
        return self.createIndex(row, col, child) if child else QModelIndex()

    def parent(self, index: QModelIndex) -> QModelIndex:  # type: ignore[override]
        if not index.isValid():
            return QModelIndex()
        node: JsonNode = index.internalPointer()
        pnode = node.parent
        if pnode is None or pnode is self._root:
            return QModelIndex()
        return self.createIndex(pnode.row(), 0, pnode)

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.column() > 0:
            return 0
        pnode = self._root if not parent.isValid() else parent.internalPointer()
        return pnode.child_count

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 3

    def headerData(self, section: int, orientation: Qt.Orientation,
                   role: int = Qt.DisplayRole) -> Any:
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole) -> Any:
        if not index.isValid():
            return None
        node: JsonNode = index.internalPointer()
        col = index.column()

        if role == Qt.DisplayRole:
            if col == 0:
                return str(node.key)
            if col == 1:
                return node.display_value()
            if col == 2:
                return node.type_name

        elif role == Qt.EditRole:
            if col == 0:
                return str(node.key)
            if col == 1 and not node.has_children:
                return node.get_edit_value()
            if col == 2:
                return node.type_name

        elif role == Qt.ForegroundRole:
            if col == 0:
                return QBrush(QColor(KEY_COLOR))
            if col in (1, 2):
                hex_color = TYPE_COLOR.get(node.type_name)
                if hex_color:
                    return QBrush(QColor(hex_color))

        elif role == Qt.FontRole:
            font = QFont("Fira Code", 10)
            if col == 0 and node.has_children:
                font.setBold(True)
            if col == 2:
                font.setItalic(True)
                font.setPointSize(9)
            return font

        elif role == Qt.TextAlignmentRole:
            if col == 1 and node.type_name == "number":
                return int(Qt.AlignRight | Qt.AlignVCenter)
            return int(Qt.AlignLeft | Qt.AlignVCenter)

        elif role == Qt.ToolTipRole:
            if col == 1 and node.type_name == "string":
                return str(node._value)

        return None

    def setData(self, index: QModelIndex, value: Any, role: int = Qt.EditRole) -> bool:
        if not index.isValid() or role != Qt.EditRole:
            return False
        node: JsonNode = index.internalPointer()
        col = index.column()

        if col == 0:
            new_key = str(value).strip()
            if not new_key:
                return False
            if node.parent and node.parent._type == "object":
                siblings = [c.key for c in node.parent._children if c is not node]
                if new_key in siblings:
                    return False
            node.key = new_key
            self._modified = True
            self.dataChanged.emit(index, index, [Qt.DisplayRole, Qt.EditRole])
            return True

        if col == 1 and not node.has_children:
            t = node.type_name
            try:
                if t == "boolean":
                    if isinstance(value, bool):
                        new_val: Any = value
                    else:
                        new_val = str(value).strip().lower() in ("true", "1", "yes", "on")
                elif t == "number":
                    s = str(value).strip()
                    try:
                        new_val = int(s)
                    except ValueError:
                        new_val = float(s)
                elif t == "null":
                    return False
                else:
                    new_val = str(value)
            except (ValueError, TypeError):
                return False
            node.set_primitive(new_val)
            self._modified = True
            self.dataChanged.emit(index, index, [Qt.DisplayRole, Qt.EditRole])
            return True

        if col == 2:
            new_type = str(value)
            if new_type not in ("string", "number", "boolean", "null", "object", "array"):
                return False
            parent_qidx = self.parent(index)
            row = node.row()
            col0 = self.index(row, 0, parent_qidx)

            old_count = node.child_count
            converting_away = node.has_children and new_type not in ("object", "array")

            if converting_away and old_count > 0:
                self.beginRemoveRows(col0, 0, old_count - 1)
                node.convert_to(new_type)
                self.endRemoveRows()
            else:
                node.convert_to(new_type)

            self._modified = True
            self.dataChanged.emit(
                self.index(row, 0, parent_qidx),
                self.index(row, 2, parent_qidx),
            )
            return True

        return False

    def flags(self, index: QModelIndex) -> Qt.ItemFlags:
        if not index.isValid():
            return Qt.NoItemFlags
        node: JsonNode = index.internalPointer()
        col = index.column()
        base = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if col == 0 and node.parent and node.parent._type == "object":
            return base | Qt.ItemIsEditable
        if col == 1 and not node.has_children and node.type_name != "null":
            return base | Qt.ItemIsEditable
        if col == 2:
            return base | Qt.ItemIsEditable
        return base

    def index_for_node(self, node: "JsonNode") -> QModelIndex:
        """Return the QModelIndex for an existing node (col 0), or invalid for root."""
        if node is self._root:
            return QModelIndex()
        return self.createIndex(node.row(), 0, node)

    # ── Structural mutations ────────────────────────────────────────────────

    def _unique_key(self, parent_node: JsonNode, base: str = "new_key") -> str:
        existing = {c.key for c in (parent_node._children or [])}
        key, i = base, 1
        while key in existing:
            key = f"{base}_{i}"
            i += 1
        return key

    def _default_child_value(self, pnode: JsonNode) -> Any:
        """Return a sensible default value for a new child of pnode.

        For an array whose existing children are all objects, returns a dict
        with the same keys as the first sibling (values zeroed/emptied by type)
        so the new row is immediately editable in spreadsheet table mode.
        """
        if (pnode._type == "array" and pnode._children
                and all(c._type == "object" for c in pnode._children)):
            template = pnode._children[0]
            return {
                str(c.key): (
                    0     if c._type == "number"  else
                    False if c._type == "boolean" else
                    None  if c._type == "null"    else
                    []    if c._type == "array"   else
                    {}    if c._type == "object"  else ""
                )
                for c in (template._children or [])
            }
        return ""

    def add_child(self, parent_qidx: QModelIndex) -> QModelIndex:
        pnode = self._root if not parent_qidx.isValid() else parent_qidx.internalPointer()
        if not pnode.has_children:
            return QModelIndex()
        row = pnode.child_count
        self.beginInsertRows(parent_qidx, row, row)
        if pnode._type == "object":
            key: Any = self._unique_key(pnode)
        else:
            key = row
        new_node = JsonNode(key, self._default_child_value(pnode), pnode)
        pnode._children.append(new_node)
        self.endInsertRows()
        self._modified = True
        self._refresh_parent_display(parent_qidx)
        return self.index(row, 0, parent_qidx)

    def add_sibling(self, index: QModelIndex) -> QModelIndex:
        if not index.isValid():
            return self.add_child(QModelIndex())
        node: JsonNode = index.internalPointer()
        pnode = node.parent or self._root
        parent_qidx = self.parent(index)
        if not pnode.has_children:
            return QModelIndex()
        row = node.row() + 1
        self.beginInsertRows(parent_qidx, row, row)
        if pnode._type == "object":
            key: Any = self._unique_key(pnode)
        else:
            key = row
        new_node = JsonNode(key, self._default_child_value(pnode), pnode)
        pnode._children.insert(row, new_node)
        if pnode._type == "array":
            for i, c in enumerate(pnode._children):
                c.key = i
        self.endInsertRows()
        self._modified = True
        return self.index(row, 0, parent_qidx)

    def remove_row(self, index: QModelIndex) -> bool:
        if not index.isValid():
            return False
        node: JsonNode = index.internalPointer()
        pnode = node.parent or self._root
        parent_qidx = self.parent(index)
        row = node.row()
        self.beginRemoveRows(parent_qidx, row, row)
        pnode._children.remove(node)
        if pnode._type == "array":
            for i, c in enumerate(pnode._children):
                c.key = i
        self.endRemoveRows()
        self._modified = True
        self._refresh_parent_display(parent_qidx)
        return True

    def duplicate_row(self, index: QModelIndex) -> QModelIndex:
        if not index.isValid():
            return QModelIndex()
        node: JsonNode = index.internalPointer()
        pnode = node.parent or self._root
        parent_qidx = self.parent(index)
        row = node.row() + 1
        dup_value = json.loads(json.dumps(node.to_json()))
        self.beginInsertRows(parent_qidx, row, row)
        if pnode._type == "object":
            key: Any = self._unique_key(pnode, str(node.key))
        else:
            key = row
        new_node = JsonNode(key, dup_value, pnode)
        pnode._children.insert(row, new_node)
        if pnode._type == "array":
            for i, c in enumerate(pnode._children):
                c.key = i
        self.endInsertRows()
        self._modified = True
        return self.index(row, 0, parent_qidx)

    def _refresh_parent_display(self, parent_qidx: QModelIndex):
        if parent_qidx.isValid():
            row = parent_qidx.row()
            gp = self.parent(parent_qidx)
            self.dataChanged.emit(
                self.index(row, 1, gp),
                self.index(row, 1, gp),
            )
