import json
import os
import hashlib
from PySide6.QtWidgets import (
    QMainWindow, QTreeView, QToolBar, QFileDialog, QMessageBox,
    QMenu, QHeaderView, QAbstractItemView, QWidget, QVBoxLayout,
    QHBoxLayout, QLineEdit, QLabel, QStatusBar, QSizePolicy,
    QSplitter, QTableView, QPushButton, QStackedWidget,
)
from PySide6.QtCore import Qt, QModelIndex, QTimer, QSettings
from PySide6.QtGui import QAction, QKeySequence, QFont

from model import JsonModel, JsonNode
from delegate import ValueDelegate, TypeDelegate
from spreadsheet_model import SpreadsheetModel, SpreadsheetDelegate


TREE_STYLE = """
QTreeView {
    font-family: 'Fira Code', Consolas, monospace;
    font-size: 13px;
    background-color: #1E1E1E;
    alternate-background-color: #252526;
    color: #D4D4D4;
    border: none;
    show-decoration-selected: 1;
}
QTreeView::item {
    padding: 3px 4px;
    border-bottom: 1px solid #2D2D2D;
}
QTreeView::item:selected {
    background: #264F78;
    color: #D4D4D4;
}
QTreeView::item:hover:!selected {
    background: #2A2D2E;
}
QHeaderView::section {
    background: #252526;
    color: #CCCCCC;
    padding: 5px 8px;
    font-weight: bold;
    font-size: 12px;
    border: none;
    border-bottom: 2px solid #007ACC;
    border-right: 1px solid #3C3C3C;
}
QHeaderView::section:hover {
    background: #2D2D2D;
}
"""

TABLE_STYLE = """
QTableView {
    font-family: 'Fira Code', Consolas, monospace;
    font-size: 13px;
    background-color: #1E1E1E;
    alternate-background-color: #252526;
    color: #D4D4D4;
    gridline-color: #3C3C3C;
    border: none;
}
QTableView::item {
    padding: 3px 6px;
}
QTableView::item:selected {
    background: #264F78;
    color: #D4D4D4;
}
QTableView::item:hover:!selected {
    background: #2A2D2E;
}
QHeaderView::section {
    background: #252526;
    color: #CCCCCC;
    padding: 5px 8px;
    font-weight: bold;
    font-size: 12px;
    border: none;
    border-bottom: 2px solid #007ACC;
    border-right: 1px solid #3C3C3C;
}
"""


def _spreadsheet_mode(node: JsonNode | None) -> bool:
    """Use flat table/KV when no grandchild is a container; otherwise use a tree."""
    if node is None or not node.has_children:
        return True
    return not any(
        sub.has_children
        for c in (node._children or [])
        for sub in (c._children or [])
    )


WINDOW_STYLE = """
QMainWindow, QWidget {
    background-color: #1E1E1E;
    color: #D4D4D4;
}
QMenuBar {
    background-color: #3C3C3C;
    color: #CCCCCC;
}
QMenuBar::item:selected { background-color: #094771; }
QMenu {
    background-color: #252526;
    color: #CCCCCC;
    border: 1px solid #3C3C3C;
}
QMenu::item:selected { background-color: #094771; }
QToolBar {
    background-color: #3C3C3C;
    border: none;
    spacing: 2px;
}
QToolButton, QToolBar QAction {
    background-color: transparent;
    color: #CCCCCC;
    padding: 3px 6px;
    border: none;
}
QToolButton:hover { background-color: #505050; }
QStatusBar {
    background-color: #007ACC;
    color: #FFFFFF;
}
QStatusBar QLabel { color: #FFFFFF; }
QLabel { color: #D4D4D4; }
QLineEdit {
    background-color: #3C3C3C;
    color: #D4D4D4;
    border: 1px solid #555555;
    padding: 3px;
    selection-background-color: #264F78;
}
QLineEdit:focus { border: 1px solid #007ACC; }
QPushButton {
    background-color: #3C3C3C;
    color: #CCCCCC;
    border: 1px solid #555555;
    padding: 3px 8px;
}
QPushButton:hover { background-color: #505050; }
QPushButton:disabled { color: #555555; }
QScrollBar:vertical {
    background: #252526;
    width: 12px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #424242;
    min-height: 20px;
    border-radius: 2px;
}
QScrollBar::handle:vertical:hover { background: #616161; }
QScrollBar:horizontal {
    background: #252526;
    height: 12px;
    margin: 0;
}
QScrollBar::handle:horizontal {
    background: #424242;
    min-width: 20px;
    border-radius: 2px;
}
QScrollBar::handle:horizontal:hover { background: #616161; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QSplitter::handle { background: #3C3C3C; }
"""


class SpreadsheetPanel(QWidget):
    """
    Bottom panel: shows children of the selected tree node as a table.

    Table mode — children are objects:
        columns = union of all keys, rows = one per child object.
        Example: an array of user records → name | age | email …

    KV mode — children are primitives / mixed:
        columns = Key | Value | Type, one row per child.

    Double-clicking a cell that is an object/array drills into it.
    The "↑ Up" button navigates back up the stack.
    """

    def __init__(self, json_model: JsonModel, parent=None):
        super().__init__(parent)
        self._json_model = json_model
        self._ss_model = SpreadsheetModel()
        self._sub_model = JsonModel()
        self._nav_stack: list[tuple[JsonNode | None, str]] = []
        self._current_node: JsonNode | None = None

        self._ss_model.data_modified.connect(self._on_data_modified)
        self._sub_model.dataChanged.connect(lambda *_: self._on_data_modified())
        self._build_ui()

    # ── UI ───────────────────────────────────────────────────────────────────

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header bar
        bar = QWidget()
        bar.setFixedHeight(32)
        bar.setStyleSheet("background:#252526; border-bottom:1px solid #3C3C3C;")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(6, 0, 6, 0)
        bl.setSpacing(6)

        self._up_btn = QPushButton("↑ Up")
        self._up_btn.setFixedWidth(64)
        self._up_btn.setEnabled(False)
        self._up_btn.setToolTip("Navigate to parent")
        self._up_btn.clicked.connect(self._go_up)
        bl.addWidget(self._up_btn)

        self._add_btn = QPushButton("+ Child")
        self._add_btn.setFixedWidth(72)
        self._add_btn.setEnabled(False)
        self._add_btn.setToolTip("Add a child row to the current node")
        self._add_btn.clicked.connect(self._add_child_here)
        bl.addWidget(self._add_btn)

        sep = QLabel("|")
        sep.setStyleSheet("color:#3C3C3C;")
        bl.addWidget(sep)

        self._path_lbl = QLabel("—")
        self._path_lbl.setFont(QFont("Consolas", 10))
        bl.addWidget(self._path_lbl, 1)

        self._info_lbl = QLabel()
        self._info_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._info_lbl.setStyleSheet("color:#858585; font-size:11px;")
        bl.addWidget(self._info_lbl)

        layout.addWidget(bar)

        # Table
        self._table = QTableView()
        self._table.setModel(self._ss_model)
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QAbstractItemView.SelectItems)
        self._table.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.AnyKeyPressed
        )
        self._table.setShowGrid(True)
        self._table.setStyleSheet(TABLE_STYLE)
        self._table.setItemDelegate(SpreadsheetDelegate(self._table))

        hh = self._table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Interactive)
        hh.setStretchLastSection(True)
        hh.setMinimumSectionSize(60)

        self._table.verticalHeader().setDefaultSectionSize(26)

        self._table.doubleClicked.connect(self._on_double_click)

        # ── Subtree tree view (page 1)
        self._sub_tree = QTreeView()
        self._sub_tree.setModel(self._sub_model)
        self._sub_tree.setAlternatingRowColors(True)
        self._sub_tree.setUniformRowHeights(True)
        self._sub_tree.setAnimated(True)
        self._sub_tree.setStyleSheet(TREE_STYLE)
        self._sub_tree.setItemDelegateForColumn(1, ValueDelegate(self._sub_tree))
        self._sub_tree.setItemDelegateForColumn(2, TypeDelegate(self._sub_tree))
        sh = self._sub_tree.header()
        sh.setSectionResizeMode(0, QHeaderView.Interactive)
        sh.setSectionResizeMode(1, QHeaderView.Stretch)
        sh.setSectionResizeMode(2, QHeaderView.Fixed)
        self._sub_tree.setColumnWidth(0, 220)
        self._sub_tree.setColumnWidth(2, 80)

        # ── Stack: page 0 = table, page 1 = subtree
        self._stack = QStackedWidget()
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._sub_tree)
        layout.addWidget(self._stack)

    # ── Public ───────────────────────────────────────────────────────────────

    def show_node(self, node: JsonNode | None, path: str = ""):
        """Called from the main window when tree selection changes."""
        self._nav_stack.clear()
        self._load(node, path)

    # ── Navigation ───────────────────────────────────────────────────────────

    def _load(self, node: JsonNode | None, path: str):
        self._current_node = node
        self._path_lbl.setText(path or "—")
        self._up_btn.setEnabled(bool(self._nav_stack))
        self._add_btn.setEnabled(node is not None and node.has_children)

        if _spreadsheet_mode(node):
            self._ss_model.load_node(node)
            self._stack.setCurrentIndex(0)
            rows = self._ss_model.rowCount()
            cols = self._ss_model.columnCount()
            if rows:
                mode = "table" if self._ss_model._mode == "table" else "key-value"
                self._info_lbl.setText(f"{rows} rows × {cols} cols  [{mode}]")
            else:
                self._info_lbl.setText("(no children)")
        else:
            self._sub_model.load_subtree(node)
            self._stack.setCurrentIndex(1)
            self._sub_tree.expandToDepth(0)
            n = node.child_count if node else 0
            self._info_lbl.setText(f"{n} children  [tree]")

    def _go_up(self):
        if self._nav_stack:
            node, path = self._nav_stack.pop()
            self._load(node, path)

    def _on_double_click(self, index: QModelIndex):
        node = self._ss_model.node_at(index)
        if node and node.has_children:
            # Push current state, drill in
            self._nav_stack.append((self._ss_model.current_node, self._path_lbl.text()))
            key = str(node.key)
            parent_path = self._path_lbl.text()
            new_path = f"{parent_path} › {key}" if parent_path and parent_path != "—" else key
            self._load(node, new_path)

    # ── Add child from spreadsheet ───────────────────────────────────────────

    def _add_child_here(self):
        node = self._current_node
        if node is None:
            return
        qidx = self._json_model.index_for_node(node)
        new_idx = self._json_model.add_child(qidx)
        if not new_idx.isValid():
            return
        self._load(node, self._path_lbl.text())
        QTimer.singleShot(0, self._edit_last_row)

    def _edit_last_row(self):
        """Focus and start editing the last row after adding a child."""
        if self._stack.currentIndex() != 0:
            return
        last = self._ss_model.rowCount() - 1
        if last < 0:
            return
        col = 0 if self._ss_model._mode == "table" else 1
        idx = self._ss_model.index(last, col)
        self._table.scrollTo(idx)
        self._table.setCurrentIndex(idx)
        self._table.edit(idx)

    # ── Sync back to tree ────────────────────────────────────────────────────

    def _on_data_modified(self):
        self._json_model._modified = True
        # Repaint the tree so edited values are reflected there too
        # (both views share the same JsonNode objects)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self._json_model.layoutChanged.emit)


class JsonEditorWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("pyJsonEditor")
        self.resize(1200, 800)
        self.setStyleSheet(WINDOW_STYLE)
        self._current_file = ""
        self._model = JsonModel()
        self._search_timer = QTimer(singleShot=True, interval=300)
        self._search_timer.timeout.connect(self._do_search)

        self._build_ui()
        self._build_menus()
        self._build_toolbar()
        self._connect_signals()

        self._model.load({})

    # ── UI construction ──────────────────────────────────────────────────────

    def _build_ui(self):
        root_widget = QWidget()
        self.setCentralWidget(root_widget)
        outer = QVBoxLayout(root_widget)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Search bar (above the splitter)
        search_row = QWidget()
        search_row.setFixedHeight(36)
        sl = QHBoxLayout(search_row)
        sl.setContentsMargins(6, 4, 6, 4)
        sl.addWidget(QLabel("Search:"))
        self._search_box = QLineEdit(placeholderText="Filter keys or values…")
        self._search_box.setClearButtonEnabled(True)
        sl.addWidget(self._search_box)
        outer.addWidget(search_row)

        # ── Vertical splitter: tree (top) / spreadsheet (bottom)
        self._splitter = QSplitter(Qt.Vertical)
        self._splitter.setChildrenCollapsible(False)

        # ── Tree pane
        tree_pane = QWidget()
        tl = QVBoxLayout(tree_pane)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)

        self._tree = QTreeView()
        self._tree.setModel(self._model)
        self._tree.setAlternatingRowColors(True)
        self._tree.setUniformRowHeights(True)
        self._tree.setAnimated(True)
        self._tree.setSelectionBehavior(QAbstractItemView.SelectRows)
        self._tree.setEditTriggers(
            QAbstractItemView.DoubleClicked
            | QAbstractItemView.EditKeyPressed
            | QAbstractItemView.AnyKeyPressed
        )
        self._tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self._tree.setStyleSheet(TREE_STYLE)
        self._tree.setItemDelegateForColumn(1, ValueDelegate(self._tree))
        self._tree.setItemDelegateForColumn(2, TypeDelegate(self._tree))

        header = self._tree.header()
        header.setSectionResizeMode(0, QHeaderView.Interactive)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setDefaultSectionSize(100)
        self._tree.setColumnWidth(0, 220)
        self._tree.setColumnWidth(2, 80)
        header.setSortIndicatorShown(False)

        tl.addWidget(self._tree)
        self._splitter.addWidget(tree_pane)

        # ── Spreadsheet pane
        self._ss_panel = SpreadsheetPanel(self._model)
        self._splitter.addWidget(self._ss_panel)

        # Default split: 55% tree / 45% spreadsheet
        self._splitter.setSizes([440, 360])

        outer.addWidget(self._splitter, 1)

        # ── Status bar
        self._status = QStatusBar()
        self.setStatusBar(self._status)
        self._path_label = QLabel()
        self._path_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._status.addWidget(self._path_label, 1)
        self._count_label = QLabel()
        self._status.addPermanentWidget(self._count_label)

    def _build_menus(self):
        mb = self.menuBar()

        fm = mb.addMenu("&File")
        self._add_action(fm, "&New",       QKeySequence.New,    self._new_file)
        self._add_action(fm, "&Open…",     QKeySequence.Open,   self._open_file)
        self._recent_menu = fm.addMenu("Open &Recent")
        self._recent_menu.aboutToShow.connect(self._populate_recent_menu)
        fm.addSeparator()
        self._add_action(fm, "&Save",      QKeySequence.Save,   self._save_file)
        self._add_action(fm, "Save &As…",  QKeySequence.SaveAs, self._save_file_as)
        fm.addSeparator()
        self._add_action(fm, "E&xit",      QKeySequence.Quit,   self.close)

        em = mb.addMenu("&Edit")
        self._add_action(em, "Add &Row",    "Ctrl+Return",       self._add_sibling)
        self._add_action(em, "Add &Child",  "Ctrl+Shift+Return", self._add_child)
        self._add_action(em, "&Delete Row", QKeySequence.Delete, self._delete_row)
        em.addSeparator()
        self._add_action(em, "D&uplicate",  "Ctrl+D",            self._duplicate_row)

        vm = mb.addMenu("&View")
        self._add_action(vm, "&Expand All",    "Ctrl+E",       self._tree.expandAll)
        self._add_action(vm, "&Collapse All",  "Ctrl+Shift+E", self._tree.collapseAll)
        self._add_action(vm, "Expand &1 Level","Ctrl+1",
                         lambda: self._tree.expandToDepth(0))
        vm.addSeparator()
        self._ss_act = QAction("&Spreadsheet Panel", self)
        self._ss_act.setCheckable(True)
        self._ss_act.setChecked(True)
        self._ss_act.setShortcut("Ctrl+Shift+P")
        self._ss_act.triggered.connect(self._toggle_spreadsheet)
        vm.addAction(self._ss_act)

    def _add_action(self, menu, label, shortcut, slot) -> QAction:
        act = QAction(label, self)
        act.setShortcut(shortcut)
        act.triggered.connect(slot)
        menu.addAction(act)
        return act

    def _build_toolbar(self):
        tb = QToolBar("Main")
        tb.setMovable(False)
        self.addToolBar(tb)
        style = self.style()
        SP = style.StandardPixmap

        def btn(label, icon_id, tip, slot):
            a = QAction(label, self)
            a.setIcon(style.standardIcon(icon_id))
            a.setToolTip(tip)
            a.triggered.connect(slot)
            tb.addAction(a)

        btn("New",  SP.SP_FileIcon,         "New (Ctrl+N)",  self._new_file)
        btn("Open", SP.SP_DialogOpenButton, "Open (Ctrl+O)", self._open_file)
        btn("Save", SP.SP_DialogSaveButton, "Save (Ctrl+S)", self._save_file)
        tb.addSeparator()

        for label, tip, slot in [
            ("+ Row",    "Add sibling row  (Ctrl+Enter)",      self._add_sibling),
            ("+ Child",  "Add child row  (Ctrl+Shift+Enter)",  self._add_child),
            ("− Delete", "Delete selected row  (Del)",         self._delete_row),
            ("Copy",     "Duplicate row  (Ctrl+D)",            self._duplicate_row),
        ]:
            a = QAction(label, self)
            a.setToolTip(tip)
            a.triggered.connect(slot)
            tb.addAction(a)

        tb.addSeparator()
        exp = QAction("Expand All", self)
        exp.triggered.connect(self._tree.expandAll)
        tb.addAction(exp)
        coll = QAction("Collapse", self)
        coll.triggered.connect(self._tree.collapseAll)
        tb.addAction(coll)

    def _connect_signals(self):
        self._model.dataChanged.connect(self._refresh_status)
        self._model.rowsInserted.connect(self._refresh_status)
        self._model.rowsRemoved.connect(self._refresh_status)
        self._model.modelReset.connect(self._on_model_reset)
        self._tree.customContextMenuRequested.connect(self._context_menu)
        self._tree.selectionModel().currentChanged.connect(self._on_selection)
        self._search_box.textChanged.connect(self._search_timer.start)

    # ── Status / selection ───────────────────────────────────────────────────

    def _on_model_reset(self):
        self._tree.expandToDepth(0)
        self._refresh_status()
        self._ss_panel.show_node(None)

    def _refresh_status(self, *_args):
        filename = os.path.basename(self._current_file) if self._current_file else "Untitled"
        mod = " [Modified]" if self._model.modified else ""
        self.setWindowTitle(f"{filename}{mod} — pyJsonEditor")
        self._count_label.setText(f"{self._model.rowCount()} top-level items")

    def _on_selection(self, current: QModelIndex, _prev: QModelIndex):
        if not current.isValid():
            self._path_label.setText("")
            self._ss_panel.show_node(None)
            return

        # Build breadcrumb path
        parts: list[str] = []
        idx = current.sibling(current.row(), 0)
        while idx.isValid():
            parts.insert(0, str(self._model.data(idx, Qt.DisplayRole)))
            idx = self._model.parent(idx)
        path = "  ›  ".join(parts)
        self._path_label.setText(path)

        # Update spreadsheet: show the selected node's children
        node: JsonNode = current.internalPointer()
        if node and node.has_children:
            self._ss_panel.show_node(node, path)
        else:
            # Show siblings (parent node's children) so you always see the table context
            parent_idx = self._model.parent(current)
            if parent_idx.isValid():
                parent_node: JsonNode = parent_idx.internalPointer()
                parent_parts = parts[:-1]
                self._ss_panel.show_node(parent_node, "  ›  ".join(parent_parts))
            else:
                # Top level — show root children
                self._ss_panel.show_node(self._model._root, "root")

    # ── Search ───────────────────────────────────────────────────────────────

    def _do_search(self):
        text = self._search_box.text().lower().strip()
        if not text:
            self._tree.collapseAll()
            self._tree.expandToDepth(0)
            return
        self._tree.expandAll()
        self._tree.selectionModel().clearSelection()
        self._search_recurse(text, QModelIndex(), first_hit=[None])
        if self._tree.selectionModel().hasSelection():
            self._tree.scrollTo(self._tree.selectionModel().currentIndex())

    def _search_recurse(self, text: str, parent: QModelIndex, first_hit: list):
        for row in range(self._model.rowCount(parent)):
            idx0 = self._model.index(row, 0, parent)
            idx1 = self._model.index(row, 1, parent)
            key = (self._model.data(idx0) or "").lower()
            val = (self._model.data(idx1) or "").lower()
            if text in key or text in val:
                self._tree.selectionModel().select(
                    idx0,
                    self._tree.selectionModel().SelectionFlag.Select
                    | self._tree.selectionModel().SelectionFlag.Rows,
                )
                if first_hit[0] is None:
                    first_hit[0] = idx0
                    self._tree.setCurrentIndex(idx0)
            self._search_recurse(text, idx0, first_hit)

    # ── File operations ──────────────────────────────────────────────────────

    def _check_unsaved(self) -> bool:
        if not self._model.modified:
            return True
        reply = QMessageBox.question(
            self, "Unsaved Changes", "Save changes before continuing?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        )
        if reply == QMessageBox.Save:
            return self._save_file()
        return reply == QMessageBox.Discard

    def _new_file(self):
        if not self._check_unsaved():
            return
        self._save_view_state()
        self._current_file = ""
        self._model.load({})

    def _open_file(self):
        if not self._check_unsaved():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Open JSON", "", "JSON Files (*.json);;All Files (*)"
        )
        if path:
            self._load_path(path)

    def _load_path(self, path: str):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self._save_view_state()
            self._current_file = path
            self._model.load(data)
            self._push_recent(path)
            self._restore_view_state(path)
            self._status.showMessage(f"Opened {path}", 3000)
        except (json.JSONDecodeError, OSError) as exc:
            QMessageBox.critical(self, "Error", f"Could not open file:\n{exc}")

    def _save_file(self) -> bool:
        return self._write(self._current_file) if self._current_file else self._save_file_as()

    def _save_file_as(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save JSON", self._current_file or "",
            "JSON Files (*.json);;All Files (*)"
        )
        if not path:
            return False
        if not path.lower().endswith(".json"):
            path += ".json"
        self._current_file = path
        return self._write(path)

    def _write(self, path: str) -> bool:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self._model.to_json(), f, indent=2, ensure_ascii=False)
            self._model.mark_saved()
            self._refresh_status()
            self._push_recent(path)
            self._status.showMessage(f"Saved  {path}", 3000)
            return True
        except OSError as exc:
            QMessageBox.critical(self, "Error", f"Could not save file:\n{exc}")
            return False

    # ── Recent files ─────────────────────────────────────────────────────────

    _MAX_RECENT = 10

    def _settings(self) -> QSettings:
        return QSettings("pyJsonEditor", "pyJsonEditor")

    def _get_recent(self) -> list[str]:
        val = self._settings().value("recentFiles", [])
        if isinstance(val, str):
            return [val]
        return list(val) if val else []

    def _push_recent(self, path: str):
        recent = self._get_recent()
        if path in recent:
            recent.remove(path)
        recent.insert(0, path)
        self._settings().setValue("recentFiles", recent[:self._MAX_RECENT])

    def _populate_recent_menu(self):
        self._recent_menu.clear()
        recent = self._get_recent()
        if not recent:
            act = self._recent_menu.addAction("(none)")
            act.setEnabled(False)
            return
        for i, path in enumerate(recent):
            label = f"&{i + 1}  {os.path.basename(path)}  —  {os.path.dirname(path)}"
            act = self._recent_menu.addAction(label)
            act.triggered.connect(lambda checked, p=path: self._open_recent(p))
        self._recent_menu.addSeparator()
        self._recent_menu.addAction("Clear Recent Files", self._clear_recent)

    def _open_recent(self, path: str):
        if not self._check_unsaved():
            return
        if not os.path.exists(path):
            QMessageBox.warning(self, "File Not Found", f"File no longer exists:\n{path}")
            recent = self._get_recent()
            recent.remove(path)
            self._settings().setValue("recentFiles", recent)
            return
        self._load_path(path)

    def _clear_recent(self):
        self._settings().setValue("recentFiles", [])

    # ── Spreadsheet panel toggle ──────────────────────────────────────────────

    def _toggle_spreadsheet(self, checked: bool):
        self._ss_panel.setVisible(checked)

    # ── Per-file view state ───────────────────────────────────────────────────

    def _path_key(self, path: str) -> str:
        """Stable, filesystem-safe settings key derived from the file path."""
        normalized = os.path.normcase(os.path.normpath(path))
        return hashlib.md5(normalized.encode()).hexdigest()

    def _save_view_state(self):
        if not self._current_file:
            return
        s = self._settings()
        s.beginGroup(f"view/{self._path_key(self._current_file)}")
        s.setValue("splitter",    self._splitter.sizes())
        s.setValue("col0_width",  self._tree.columnWidth(0))
        s.setValue("col2_width",  self._tree.columnWidth(2))
        s.setValue("ss_visible",  self._ss_act.isChecked())
        s.setValue("selected",    json.dumps(self._get_selected_path()))
        s.setValue("expanded",    json.dumps(self._get_expanded_paths()))
        # Spreadsheet column widths — keyed by header name so they survive reordering
        hh = self._ss_panel._table.horizontalHeader()
        ss_widths = {
            self._ss_panel._ss_model.headerData(c, Qt.Horizontal): hh.sectionSize(c)
            for c in range(hh.count())
        }
        s.setValue("ss_col_widths", json.dumps(ss_widths))
        s.endGroup()

    def _restore_view_state(self, path: str):
        s = self._settings()
        s.beginGroup(f"view/{self._path_key(path)}")
        splitter      = s.value("splitter")
        col0          = s.value("col0_width")
        col2          = s.value("col2_width")
        ss_vis        = s.value("ss_visible")
        selected      = s.value("selected")
        expanded      = s.value("expanded")
        ss_col_widths = s.value("ss_col_widths")
        s.endGroup()

        if all(v is None for v in (splitter, col0, col2, ss_vis, selected, expanded, ss_col_widths)):
            return  # first time opening this file — keep defaults

        self._tree.setUpdatesEnabled(False)
        try:
            if splitter:
                self._splitter.setSizes([int(x) for x in splitter])
            if col0 is not None:
                self._tree.setColumnWidth(0, int(col0))
            if col2 is not None:
                self._tree.setColumnWidth(2, int(col2))
            if ss_vis is not None:
                visible = str(ss_vis).lower() not in ("false", "0", "")
                self._ss_act.setChecked(visible)
                self._ss_panel.setVisible(visible)
            if expanded:
                exp_paths = json.loads(expanded)
                self._tree.collapseAll()
                for p in exp_paths:
                    idx = self._find_index_by_path(p)
                    if idx.isValid():
                        self._tree.expand(idx)
            if selected:
                idx = self._find_index_by_path(json.loads(selected))
                if idx.isValid():
                    self._tree.setCurrentIndex(idx)
                    self._tree.scrollTo(idx)
        finally:
            self._tree.setUpdatesEnabled(True)

        # Spreadsheet header reset fires during setCurrentIndex → apply widths after
        if ss_col_widths:
            widths: dict[str, int] = json.loads(ss_col_widths)
            hh = self._ss_panel._table.horizontalHeader()
            ss_model = self._ss_panel._ss_model
            for col in range(hh.count()):
                name = ss_model.headerData(col, Qt.Horizontal)
                if name in widths:
                    hh.resizeSection(col, widths[name])

    def _get_selected_path(self) -> list[str]:
        idx = self._tree.currentIndex()
        if not idx.isValid():
            return []
        parts: list[str] = []
        i = idx.sibling(idx.row(), 0)
        while i.isValid():
            parts.insert(0, str(i.internalPointer().key))
            i = self._model.parent(i)
        return parts

    def _get_expanded_paths(self) -> list[list[str]]:
        paths: list[list[str]] = []
        def _collect(parent: QModelIndex, path: list[str]):
            for row in range(self._model.rowCount(parent)):
                child = self._model.index(row, 0, parent)
                if self._tree.isExpanded(child):
                    node_path = path + [str(child.internalPointer().key)]
                    paths.append(node_path)
                    _collect(child, node_path)
        _collect(QModelIndex(), [])
        return paths

    def _find_index_by_path(self, path: list[str]) -> QModelIndex:
        idx = QModelIndex()
        for key in path:
            found = QModelIndex()
            for row in range(self._model.rowCount(idx)):
                child = self._model.index(row, 0, idx)
                if str(child.internalPointer().key) == key:
                    found = child
                    break
            if not found.isValid():
                return QModelIndex()
            idx = found
        return idx

    # ── Edit operations ──────────────────────────────────────────────────────

    def _selected(self) -> QModelIndex:
        rows = self._tree.selectionModel().selectedRows()
        return rows[0] if rows else QModelIndex()

    def _add_sibling(self):
        idx = self._selected()
        new_idx = self._model.add_sibling(idx)
        if new_idx.isValid():
            self._tree.setCurrentIndex(new_idx)
            self._tree.edit(new_idx)

    def _add_child(self):
        idx = self._selected()
        if idx.isValid():
            node = idx.internalPointer()
            if not node.has_children:
                QMessageBox.information(
                    self, "Add Child",
                    "The selected item is not an object or array.\n"
                    'Change its Type to "object" or "array" first.',
                )
                return
        new_idx = self._model.add_child(idx)
        if new_idx.isValid():
            self._tree.expand(idx)
            self._tree.setCurrentIndex(new_idx)
            # Array keys are numeric and never editable — only edit key for object children
            pnode = idx.internalPointer() if idx.isValid() else self._model._root
            if not pnode or pnode._type == "object":
                self._tree.edit(new_idx)

    def _delete_row(self):
        idx = self._selected()
        if not idx.isValid():
            return
        node = idx.internalPointer()
        if QMessageBox.question(
            self, "Delete",
            f'Delete "{node.key}"' + (" and all its children?" if node.has_children else "?"),
            QMessageBox.Yes | QMessageBox.No,
        ) == QMessageBox.Yes:
            self._model.remove_row(idx)

    def _duplicate_row(self):
        idx = self._selected()
        new_idx = self._model.duplicate_row(idx)
        if new_idx.isValid():
            self._tree.setCurrentIndex(new_idx)

    # ── Context menu ─────────────────────────────────────────────────────────

    def _context_menu(self, pos):
        idx = self._tree.indexAt(pos)
        menu = QMenu(self)
        if idx.isValid():
            node = idx.internalPointer()
            menu.addAction("Add Row After", self._add_sibling)
            if node.has_children:
                menu.addAction("Add Child",  self._add_child)
            menu.addSeparator()
            menu.addAction("Duplicate",      self._duplicate_row)
            menu.addSeparator()
            menu.addAction("Delete",         self._delete_row)
        else:
            menu.addAction("Add Row",        self._add_sibling)
        menu.exec(self._tree.viewport().mapToGlobal(pos))

    # ── Close guard ──────────────────────────────────────────────────────────

    def closeEvent(self, event):
        if self._check_unsaved():
            self._save_view_state()
            event.accept()
        else:
            event.ignore()
