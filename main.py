import sys
from PyQt5 import QtWidgets
from ui import MainWindow


def main():
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Dahua Camera Viewer")

    window = MainWindow()

    screen = app.primaryScreen().geometry()
    window.setGeometry(screen)

    window.show()
    window.showFullScreen()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()