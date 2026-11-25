from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from colayout_lite.circuit.codec import native_path
from colayout_lite.circuit.models import NativeBinding
from colayout_lite.clone_identity import plan_repairs, repair_for_refresh
from colayout_lite.model import LiteError


def path(name):
    return [['L', 'A', 'schematic', name, 0, 0, 0]]


def native(handle, kind, x):
    return [handle, kind, [[str(x), '0'], [str(x + 1), '1']],
            ['met1', 'drawing'] if kind == 'path' else None, None, [],
            [['points', [[str(x), '0'], [str(x + 1), '1']]]]]


def row(uid, handle, kind, x, group=None, binding=None):
    return [uid, native(handle, kind, x), group, [path(binding)] if binding else None,
            True, 'native-binding-' + binding if binding else None]


def workspace(*, existing_group=False):
    objects = {uid: SimpleNamespace(kind='inst', shape=None, mpp=None)
               for uid in ('p1', 'n1', 'p2', 'n2')}
    objects['wire'] = SimpleNamespace(kind='path', shape=object(), mpp=None,
                                      native_row=native('old-wire', 'path', 0))
    group = SimpleNamespace(uid='group', members=('p1', 'n1', 'wire'))
    baseline = SimpleNamespace(library='L', cell='A', objects=objects,
                               fig_groups={'group':group} if existing_group else {})
    circuit = SimpleNamespace(
        source=SimpleNamespace(library='L', cell='A', view='schematic'),
        bindings=[NativeBinding(layout_uid=uid, schematic_paths=(native_path(path(uid)),))
                  for uid in ('p1', 'n1', 'p2', 'n2')])
    return SimpleNamespace(baseline=baseline, circuit=circuit)


def clone_rows():
    # The source has moved since import. The target copied all custom IDs.
    return [
        row('p1', 'ip2', 'inst', 20, 'g2', 'p2'),
        row('wire', 'w2', 'path', 20, 'g2'),
        row('n1', 'in1', 'inst', 10, 'g1', 'n1'),
        row('p1', 'ip1', 'inst', 10, 'g1', 'p1'),
        row('wire', 'w1', 'path', 10, 'g1'),
        row('n1', 'in2', 'inst', 20, 'g2', 'n2'),
    ]


def clone_groups(duplicate_group_id=False):
    return [
        ['g1', 'group', 'syncClone', [['ip1', 'p1'], ['in1', 'n1'], ['w1', 'wire']], True],
        ['g2', 'group' if duplicate_group_id else 'group2', 'syncClone',
         [['ip2', 'p1'], ['in2', 'n1'], ['w2', 'wire']], True],
    ]


@pytest.mark.parametrize('duplicate_group_id', [False, True])
def test_moved_clone_recovers_device_ids_and_new_wire_id(duplicate_group_id):
    w = workspace(existing_group=duplicate_group_id)
    repairs = plan_repairs(w, clone_rows(), clone_groups(duplicate_group_id))
    changes = {handle: (prop, old, new) for handle, prop, old, new in repairs}
    assert changes['ip2'] == ('colayoutObjectId', 'p1', 'p2')
    assert changes['in2'] == ('colayoutObjectId', 'n1', 'n2')
    assert changes['w2'][:2] == ('colayoutObjectId', 'wire')
    assert changes['w2'][2] not in w.baseline.objects
    assert set(changes) == ({'ip2','in2','w2','g2'} if duplicate_group_id else {'ip2','in2','w2'})
    if duplicate_group_id:
        assert changes['g2'][:2] == ('colayoutReferenceId', 'group')
        assert changes['g2'][2] != changes['w2'][2]


def test_plain_copy_uses_unique_exact_native_geometry():
    rows = [row('wire','copy','path',11), row('wire','original','path',0)]
    repair, = plan_repairs(workspace(), rows, [])
    assert repair[:3] == ['copy','colayoutObjectId','wire']


@pytest.mark.parametrize('positions', [(1, 2), (0, 0)])
def test_ambiguous_copy_does_not_guess_original(positions):
    rows = [row('wire','a','path',positions[0]), row('wire','b','path',positions[1])]
    with pytest.raises(LiteError, match='CLONE_IDENTITY_AMBIGUOUS'):
        plan_repairs(workspace(), rows, [])


def test_native_binding_must_distinguish_devices():
    rows = clone_rows()
    rows[0][3] = [path('p1')]
    with pytest.raises(LiteError, match='CLONE_IDENTITY_AMBIGUOUS'):
        plan_repairs(workspace(), rows, clone_groups())


def test_refresh_inspects_and_applies_one_guarded_plan():
    native = Mock()
    rows = clone_rows()
    native.inspect_clone_uids.return_value = ['35', None, ['L','A','schematic'], rows, clone_groups()]
    native.repair_clone_uids.return_value = '3'
    assert repair_for_refresh(native, workspace()) == {'object_ids':3, 'group_ids':0}
    native.inspect_clone_uids.assert_called_once_with('L','A')
    lib, cell, counter, source, bindings, plan = native.repair_clone_uids.call_args.args
    assert (lib, cell, counter, source) == ('L','A','35',['L','A','schematic'])
    assert len(plan)==3 and len(bindings)==4
    assert native.repair_clone_uids.call_count == 1


def test_clean_refresh_does_not_write_identity_metadata():
    native = Mock()
    native.inspect_clone_uids.return_value = None
    assert repair_for_refresh(native, workspace()) is None
    native.inspect_clone_uids.assert_called_once_with('L','A')
    native.repair_clone_uids.assert_not_called()


@pytest.mark.parametrize('dirty,reference,code', [
    (True, ['L','A','schematic'], 'CLONE_SAVE_REQUIRED'),
    (None, ['L','B','schematic'], 'NATIVE_SOURCE_REFERENCE_MISMATCH'),
])
def test_clone_repair_requires_saved_layout_and_same_source(dirty,reference,code):
    native = Mock()
    native.inspect_clone_uids.return_value = ['35',dirty,reference,clone_rows(),clone_groups()]
    with pytest.raises(LiteError, match=code):
        repair_for_refresh(native,workspace())
    native.inspect_clone_uids.assert_called_once_with('L','A')
    native.repair_clone_uids.assert_not_called()
