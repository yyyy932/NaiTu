"""System tray actions and application lifecycle integration."""

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget


class TrayService:
    """Own the tray icon and expose show, history, and quit actions."""

    def __init__(self, app: QApplication, main_window: QWidget, history_window: QWidget) -> None:
        self.app = app
        self.main_window = main_window
        self.history_window = history_window
        icon = app.windowIcon()
        if icon.isNull():
            icon = app.style().standardIcon(app.style().StandardPixmap.SP_ComputerIcon)
        self.icon = QSystemTrayIcon(icon, app)
        self.icon.setToolTip("奶图")
        self.menu = QMenu()
        self.show_action = QAction("打开奶图", self.menu)
        self.history_action = QAction("历史记录", self.menu)
        self.quit_action = QAction("退出", self.menu)
        self.menu.addAction(self.show_action)
        self.menu.addAction(self.history_action)
        self.menu.addSeparator()
        self.menu.addAction(self.quit_action)
        self.icon.setContextMenu(self.menu)
        self.show_action.triggered.connect(self.show_main)
        self.history_action.triggered.connect(self.show_history)
        self.quit_action.triggered.connect(self.app.quit)
        self.icon.activated.connect(self._on_activated)
        self.icon.show()

    def show_main(self) -> None:
        """Restore and activate the main window."""
        self.main_window.show()
        self.main_window.raise_()
        self.main_window.activateWindow()

    def show_history(self) -> None:
        """Refresh and activate screenshot history."""
        refresh = getattr(self.history_window, "refresh", None)
        if refresh:
            refresh()
        self.history_window.show()
        self.history_window.raise_()
        self.history_window.activateWindow()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_main()

    def close(self) -> None:
        """Remove the tray icon during application shutdown."""
        self.icon.hide()
