from snapfloat.services.hotkey_service import HotkeyService


def test_shortcuts_are_short_and_unique() -> None:
    shortcuts = [entry[1] for entry in HotkeyService._HOTKEYS.values()]
    assert shortcuts == ["Ctrl+Alt+X", "Ctrl+Alt+F", "Ctrl+Alt+H", "Ctrl+Alt+W", "Ctrl+K"]
    assert len(set(shortcuts)) == len(shortcuts)


def test_custom_shortcuts_and_duplicate_rejection(monkeypatch) -> None:
    import pytest
    from snapfloat.services.hotkey_service import HotkeyError
    service = HotkeyService()
    monkeypatch.setattr(service, "start", lambda: None)
    service.configure(["Ctrl+Shift+A", "Alt+S", "F8"])
    assert service.labels() == ["Ctrl+Shift+A", "Alt+S", "F8", "Ctrl+Alt+W", "Ctrl+K"]
    assert service._modifiers == {1: 6, 2: 1, 3: 0, 4: 3, 5: 2}
    with pytest.raises(HotkeyError):
        service.configure(["Ctrl+A", "Ctrl+A", "F8"])
    assert service.labels() == ["Ctrl+Shift+A", "Alt+S", "F8", "Ctrl+Alt+W", "Ctrl+K"]


def test_registration_failure_restores_configuration(monkeypatch) -> None:
    import pytest
    from snapfloat.services.hotkey_service import HotkeyError
    service = HotkeyService()
    previous = service.labels()
    def fail():
        raise HotkeyError("occupied")
    monkeypatch.setattr(service, "start", fail)
    with pytest.raises(HotkeyError):
        service.configure(["Ctrl+A", "Ctrl+S", "Ctrl+D"])
    assert service.labels() == previous
