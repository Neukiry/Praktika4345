import sys
from idlelib import window

from PySide6.QtWidgets import QApplication
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import QFile

app = QApplication(sys.argv)

file = QFile("untitled.ui")
file.open(QFile.ReadOnly)

ui = QUiLoader()
design = ui.load(file)

file.close()

design.show()
sys.exit(app.exec_())