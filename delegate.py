from PySide6.QtWidgets import QStyledItemDelegate, QComboBox, QLineEdit, QApplication
from PySide6.QtCore import Qt, QModelIndex


class ValueDelegate(QStyledItemDelegate):
    """Type-aware editor for the Value column."""

    def createEditor(self, parent, option, index):
        node = index.internalPointer()
        if node is None:
            return super().createEditor(parent, option, index)
        t = node.type_name
        if t == "boolean":
            box = QComboBox(parent)
            box.addItems(["true", "false"])
            return box
        if t == "null":
            return None
        editor = QLineEdit(parent)
        editor.setFrame(False)
        return editor

    def setEditorData(self, editor, index):
        value = index.data(Qt.EditRole)
        if isinstance(editor, QComboBox):
            txt = "true" if value else "false"
            i = editor.findText(txt)
            if i >= 0:
                editor.setCurrentIndex(i)
        elif isinstance(editor, QLineEdit):
            editor.setText(str(value) if value is not None else "")
            editor.selectAll()

    def setModelData(self, editor, model, index):
        if isinstance(editor, QComboBox):
            model.setData(index, editor.currentText() == "true", Qt.EditRole)
        elif isinstance(editor, QLineEdit):
            model.setData(index, editor.text(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)


class TypeDelegate(QStyledItemDelegate):
    """Combobox editor for the Type column."""

    TYPES = ["string", "number", "boolean", "null", "object", "array"]

    def createEditor(self, parent, option, index):
        box = QComboBox(parent)
        box.addItems(self.TYPES)
        return box

    def setEditorData(self, editor, index):
        current = index.data(Qt.EditRole)
        i = self.TYPES.index(current) if current in self.TYPES else 0
        editor.setCurrentIndex(i)
        editor.showPopup()

    def setModelData(self, editor, model, index):
        model.setData(index, editor.currentText(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)
