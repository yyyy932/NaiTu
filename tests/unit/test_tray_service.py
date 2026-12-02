from PySide6.QtWidgets import QApplication, QWidget

from snapfloat.services.tray_service import TrayService


class FakeHistory(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.refreshed = 0

    def refresh(self) -> None:
        self.refreshed += 1


def test_tray_actions_restore_windows_and_refresh_history(qtbot) -> None:
    app = QApplication.instance()
    main = QWidget()
    history = FakeHistory()
    qtbot.addWidget(main)
    qtbot.addWidget(history)
    tray = TrayService(app, main, history)

    tray.show_action.trigger()
    assert main.isVisible()
    tray.history_action.trigger()
    assert history.isVisible()
    assert history.refreshed == 1

    tray.close()
    main.close()
    history.close()


def test_tray_menu_has_explicit_quit_action(qtbot) -> None:
    app = QApplication.instance()
    tray = TrayService(app, QWidget(), QWidget())
    assert tray.quit_action.text() == "退出"
    tray.close()
