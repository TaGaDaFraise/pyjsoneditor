import sys
import os
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon

from window import JsonEditorWindow


def main():
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("pyJsonEditor")
    app.setApplicationDisplayName("pyJsonEditor")

    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    app.setWindowIcon(QIcon(os.path.join(base, "fujilla_icon.ico")))

    window = JsonEditorWindow()
    window.show()

    # Open a file passed on the command line
    if len(sys.argv) > 1:
        window._load_path(sys.argv[1])

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
