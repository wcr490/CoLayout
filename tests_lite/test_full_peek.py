import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QGraphicsItem

from colayout_lite.editor import Editor
from colayout_lite.inspection_data import build_scope_graph, scope_pins
from colayout_lite.regions.actions import RegionActions
from colayout_lite.view_scope import FULL_PEEK, visible_geometry
from tools.smoke_layout_client import fixture


@pytest.fixture
def hierarchy():
    workspace, profile, _, (left, right) = fixture()
    editor = Editor(workspace, profile)
    actions = RegionActions(editor)
    leaf = actions.create((-500, -500, 2000, 2000), 'Leaf', parent_id=left)
    middle = actions.create((-2000, -2000, 8000, 5000), 'Middle')
    outer = actions.create((-3000, -3000, 9000, 6000), 'Outer')
    return editor.w, profile, (outer, middle, left, leaf, right)


@pytest.mark.parametrize('mode,expected', [(0, set()), (1, {'C', 'D'}), (2, {'C', 'D'}),
                                          (FULL_PEEK, {'A', 'B', 'C', 'D'})])
def test_peek_geometry_and_network_projection(hierarchy, mode, expected):
    workspace, profile, (outer, middle, left, leaf, right) = hierarchy
    original = workspace.model_dump_json()
    view, visible, _ = visible_geometry(workspace, profile, None, mode)
    assert visible == expected
    assert {row.id for row in view.direct_regions} == {outer, right}
    nested = {row.id for row in view.nested_regions}
    assert nested == ({middle, left, leaf} if mode == FULL_PEEK else {middle} if mode else set())
    pins, _ = scope_pins(workspace, profile, None, mode)
    assert {pin['owner'] for pin in pins if not pin['local']} == expected
    assert all(pin['preview'] for pin in pins)
    graph = build_scope_graph(workspace, profile, None, mode)
    assert {node['owner_uid'] for node in graph['nodes']} == expected
    assert workspace.model_dump_json() == original


def test_full_peek_is_relative_to_current_scope(hierarchy):
    workspace, profile, (outer, middle, left, leaf, right) = hierarchy
    view, visible, _ = visible_geometry(workspace, profile, outer, FULL_PEEK)
    assert visible == {'A', 'B'}
    assert view.open_scopes == {outer, middle, left, leaf}
    assert right not in view.open_scopes


def test_full_peek_toolbar_and_wheel_display_deep_regions_read_only(hierarchy, tmp_path, monkeypatch):
    from colayout_lite.document import save_document
    from colayout_lite.studio_window import StudioWindow
    from colayout_lite.workspace_overlay import LocalFrame
    from colayout_lite.workspace_storage import WorkspaceStorage

    app = QApplication.instance() or QApplication([])
    workspace, profile, (outer, middle, left, leaf, right) = hierarchy
    monkeypatch.setattr('colayout_lite.process_library.ROOT', tmp_path)
    document = tmp_path / 'test.colayout.json'
    save_document(document, workspace, profile)
    window = StudioWindow(document, shortcut_path=tmp_path / 'keys.json',
                          storage=WorkspaceStorage(tmp_path / 'runtime'))
    window.resize(1050, 700)
    window.show()
    app.processEvents()
    before = window.editor.w
    try:
        actions = window.studio.peek_actions
        assert actions[FULL_PEEK].text() == '全部透视'
        actions[2].trigger()
        assert window._displayed_uids == {'C', 'D'}
        assert all(row['pin']['owner'] != 'A' for row in window.inspection.records)

        actions[FULL_PEEK].trigger()
        assert actions[FULL_PEEK].isChecked()
        assert window._displayed_uids == {'A', 'B', 'C', 'D'}
        assert set(window._displayed_regions) == {outer, middle, left, leaf, right}
        assert any(row['pin']['owner'] == 'A' and row['pin']['preview'] for row in window.inspection.records)
        frames = {item.data(0):item for item in window._workspace_overlay_items
                  if isinstance(item, LocalFrame) and item.filled}
        assert all(frame.brush().color().alpha() == 0 for frame in frames.values())
        flag = QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
        assert frames[outer].flags() & flag
        assert not frames[leaf].flags() & flag
        assert all(part.isVisible() and not part.flags() & flag for part in window.groups['A'].parts.values())

        viewport = window.canvas.viewport()
        point = QPoint(100, 100)
        def wheel(delta):
            event = QWheelEvent(QPointF(point), QPointF(viewport.mapToGlobal(point)), QPoint(),
                                QPoint(0, delta), Qt.MouseButton.NoButton, window.canvas.peek_modifiers,
                                Qt.ScrollPhase.NoScrollPhase, False)
            QApplication.sendEvent(viewport, event)

        wheel(120)
        assert actions[2].isChecked() and 'A' not in window._displayed_uids
        assert all(row['pin']['owner'] != 'A' for row in window.inspection.records)
        assert all(item.brush().color().alpha() == 255 for item in window._workspace_overlay_items
                   if isinstance(item, LocalFrame) and item.filled and item.data(0) == middle)
        wheel(-120)
        assert actions[FULL_PEEK].isChecked() and 'A' in window._displayed_uids
        assert window.editor.w is before
    finally:
        window.close()
