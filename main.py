"""Start the application:  python main.py

The three MVC parts are created here and wired together:
    Project (state) <- Controller -> MainWindow (view)
"""
import sys

from PyQt6.QtWidgets import QApplication

from controllers.controller import Controller
from controllers.project import Project
from ui.main_window import MainWindow

qt_app = QApplication(sys.argv)
qt_app.setStyle("Fusion")                # the same look on every system (the stylesheet in ui/theme.py builds on it)
window = MainWindow()
controller = Controller(Project(), window)
window.set_controller(controller)       # buttons -> controller methods
controller.start()                      # builds the table and loads the default installation
window.show()
sys.exit(qt_app.exec())
