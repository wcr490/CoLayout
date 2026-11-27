import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from colayout_lite.document import save_document
from colayout_lite.studio_window import StudioWindow
from colayout_lite.workspace_storage import WorkspaceStorage
from tools.smoke_layout_client import fixture


def test_studio_menus_open_once_after_click_without_blocking(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    if app.platformName().startswith('wayland'):
        pytest.skip('Synthetic Qt mouse events cannot provide a Wayland compositor input serial')
    workspace, profile, _, _ = fixture()
    monkeypatch.setattr('colayout_lite.process_library.ROOT', tmp_path)
    document = tmp_path / 'menu.colayout.json'
    save_document(document, workspace, profile)
    window = StudioWindow(document, shortcut_path=tmp_path / 'keys.json',
                          storage=WorkspaceStorage(tmp_path / 'runtime'))
    window.resize(1300, 740)
    window.show()
    app.processEvents()
    try:
        for menu in (*window.studio.menus.values(), window.studio.location_menu):
            button = menu.parentWidget()
            shown = []
            menu.aboutToShow.connect(lambda: shown.append(True))
            # Bound the old InstantPopup nested event loop on regressions.
            deadline = QTimer()
            deadline.setSingleShot(True)
            deadline.timeout.connect(menu.close)
            deadline.start(500)
            QTest.mousePress(button, Qt.MouseButton.LeftButton, pos=button.rect().center())
            deadline.stop()
            assert shown == [] and not menu.isVisible()
            QTest.mouseRelease(button, Qt.MouseButton.LeftButton, pos=button.rect().center())
            assert shown == [True] and menu.isVisible()
            assert app.activePopupWidget() is menu
            QTest.keyClick(menu, Qt.Key.Key_Escape)
            assert not menu.isVisible()
    finally:
        window.close()
