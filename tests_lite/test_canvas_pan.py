import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QContextMenuEvent, QFocusEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGraphicsScene

from colayout_lite.presentation.canvas import Canvas


@pytest.fixture
def canvas():
    app = QApplication.instance() or QApplication([])
    scene = QGraphicsScene()
    scene.setSceneRect(-500, -500, 1000, 1000)
    view = Canvas(scene)
    view.setMouseTracking(True)
    view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    view.resize(320, 240)
    view.show()
    app.processEvents()
    try:
        yield view
    finally:
        view.close()


def move(canvas, pos, buttons=Qt.MouseButton.NoButton):
    viewport = canvas.viewport()
    event = QMouseEvent(QEvent.Type.MouseMove, QPointF(pos), QPointF(viewport.mapToGlobal(pos)),
                        Qt.MouseButton.NoButton, buttons, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(viewport, event)


def context_menu(canvas, pos, reason):
    viewport = canvas.viewport()
    QApplication.sendEvent(viewport, QContextMenuEvent(reason, pos, viewport.mapToGlobal(pos)))


def test_right_click_opens_one_menu_after_release(canvas):
    pos = QPoint(90, 90)
    menus = []
    canvas.customContextMenuRequested.connect(menus.append)
    QTest.mousePress(canvas.viewport(), Qt.MouseButton.RightButton, pos=pos)
    context_menu(canvas, pos, QContextMenuEvent.Reason.Mouse)
    assert menus == []
    QTest.mouseRelease(canvas.viewport(), Qt.MouseButton.RightButton, pos=pos)
    context_menu(canvas, pos, QContextMenuEvent.Reason.Mouse)
    assert menus == [pos]
    context_menu(canvas, pos, QContextMenuEvent.Reason.Keyboard)
    assert menus == [pos, pos]


@pytest.mark.parametrize('button', [Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton])
def test_pan_ends_when_button_is_no_longer_held(canvas, button):
    start, end = QPoint(90, 90), QPoint(145, 125)
    menus = []
    canvas.customContextMenuRequested.connect(menus.append)
    initial = canvas.viewportTransform()
    QTest.mousePress(canvas.viewport(), button, pos=start)
    try:
        move(canvas, end, button)
        assert canvas.cursor().shape() == Qt.CursorShape.ClosedHandCursor
        after_drag = canvas.viewportTransform()
        assert after_drag != initial
        # A popup or window switch can consume the release. The next move
        # reports the actual button state even without a matching release.
        move(canvas, end + QPoint(30, 20))
        assert canvas.viewportTransform() == after_drag
        assert canvas.cursor().shape() == Qt.CursorShape.ArrowCursor
    finally:
        QTest.mouseRelease(canvas.viewport(), button, pos=end)
    assert menus == []


@pytest.mark.parametrize('stop', ['release', 'escape', 'ungrab', 'focus_out'])
def test_pan_restores_box_crosshair_after_end_or_cancel(canvas, stop):
    start, end = QPoint(90, 90), QPoint(145, 125)
    canvas.region_select = True
    canvas.setCursor(Qt.CursorShape.CrossCursor)
    button = Qt.MouseButton.RightButton
    menus = []
    canvas.customContextMenuRequested.connect(menus.append)
    QTest.mousePress(canvas.viewport(), button, pos=start)
    try:
        move(canvas, end, button)
        assert canvas.cursor().shape() == Qt.CursorShape.ClosedHandCursor
        if stop == 'release':
            QTest.mouseRelease(canvas.viewport(), button, pos=end)
        elif stop == 'escape':
            QTest.keyClick(canvas, Qt.Key.Key_Escape)
        elif stop == 'ungrab':
            QApplication.sendEvent(canvas.viewport(), QEvent(QEvent.Type.UngrabMouse))
        else:
            QApplication.sendEvent(canvas, QFocusEvent(QEvent.Type.FocusOut))
        assert canvas.region_select
        assert canvas.cursor().shape() == Qt.CursorShape.CrossCursor
    finally:
        if stop != 'release':
            QTest.mouseRelease(canvas.viewport(), button, pos=end)
    assert menus == []
