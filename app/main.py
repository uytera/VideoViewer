from app.ui.main_window import MainWindow
from PyQt6.QtWidgets import QApplication
import sys


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
