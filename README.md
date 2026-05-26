# pyJsonEditor

A JSON editor that looks and feels like a spreadsheet, built with Python and PySide6.

Nested objects and arrays expand in-place as indented sub-tables. All edits are
reflected immediately in the underlying JSON structure and can be saved back to disk.

## Screenshot

```
┌─────────────────────────────────────────────────────────────────┐
│ Key              │ Value                    │ Type              │
├─────────────────────────────────────────────────────────────────┤
│ ▶ user           │ {  2 keys  }             │ object            │
│   name           │ Alice                    │ string            │
│   age            │                       30 │ number            │
│ ▶ tags           │ [  3 items  ]            │ array             │
│   0              │ admin                    │ string            │
│   1              │ editor                   │ string            │
│ active           │ true                     │ boolean           │
│ note             │ null                     │ null              │
└─────────────────────────────────────────────────────────────────┘
```

## Features

- **Spreadsheet layout** — Key, Value, and Type columns with alternating row colours
- **Inline nesting** — objects and arrays expand in-place; children indent like Excel row groups
- **Type-aware editing** — booleans show a true/false dropdown; the Type column lets you convert any value to any type (string, number, boolean, null, object, array)
- **Live search** — filter rows by key or value as you type
- **Breadcrumb status bar** — shows the full path to the selected cell (`users › 0 › name`)
- **Row operations** — add sibling, add child, duplicate, delete (toolbar + right-click menu)
- **Open / Save / Save As** with unsaved-changes guard
- **CLI file argument** — `python main.py data.json` opens the file directly
- **Handles large JSON** — 1 000+ line files load instantly; only visible rows are rendered

## Requirements

- Python 3.10+
- PySide6 6.5+

```
pip install -r requirements.txt
```

## Running

```
python main.py
python main.py path/to/file.json
```

## Keyboard shortcuts

| Action | Shortcut |
|--------|----------|
| New | `Ctrl+N` |
| Open | `Ctrl+O` |
| Save | `Ctrl+S` |
| Save As | `Ctrl+Shift+S` |
| Add row (sibling) | `Ctrl+Enter` |
| Add child row | `Ctrl+Shift+Enter` |
| Delete row | `Del` |
| Duplicate row | `Ctrl+D` |
| Expand all | `Ctrl+E` |
| Collapse all | `Ctrl+Shift+E` |
| Expand 1 level | `Ctrl+1` |
| Start editing cell | `F2` or double-click or start typing |

## Building an executable

Requires [PyInstaller](https://pyinstaller.org):

```
pip install pyinstaller
pyinstaller pyJsonEditor.spec
```

The standalone executable is written to `dist/pyJsonEditor.exe`. No Python installation
is required on the target machine.

## Project structure

```
pyJsonEditor/
├── main.py              # Entry point
├── model.py             # JsonNode tree + JsonModel (QAbstractItemModel)
├── delegate.py          # Type-aware cell editors
├── window.py            # Main window, menus, toolbar, search
├── requirements.txt
└── pyJsonEditor.spec    # PyInstaller build spec
```
