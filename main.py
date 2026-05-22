import sys
from PySide6.QtWidgets import QApplication
from loguru import logger
from gui import MainWindow

def main():
    logger.add("app.log", rotation="1 MB")
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()