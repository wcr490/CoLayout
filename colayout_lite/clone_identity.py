"""Recover copied native object IDs from a previously paired workspace."""

from collections import defaultdict
from uuid import uuid4

from .circuit.codec import native_path
from .model import LiteError


def _binding_key(paths):
    return frozenset(tuple((p.library, p.cell, p.view, p.instance, p.member, p.row, p.column)
                           for p in path) for path in paths)


def _ambiguous(uid):
    raise LiteError(
        'CLONE_IDENTITY_AMBIGUOUS',
        '无法唯一识别复制前的对象，已保留现有编号。请核对 Virtuoso 的原理图绑定和复制组。',
        uid=uid,
    )


def _shape_key(row):
    # Native DBU geometry, excluding session handles, properties and net names.
    return row[1:4], row[6]


def plan_repairs(workspace, duplicate_rows, groups):
    """Return [native handle, property, old ID, new ID] rows.

    Device correspondence comes from the native Binder path set. For copied
    shapes, prefer existing group membership, then the proven original clone
    group, then a unique unchanged geometric occurrence. Never pick by order.
    """
    circuit = workspace.circuit
    old = workspace.baseline
    if circuit is None:
        raise LiteError('NATIVE_CONTEXT_REQUIRED', '复制编号恢复需要已配对的原工作区。')
    by_binding = defaultdict(list)
    for binding in circuit.bindings:
        by_binding[_binding_key(binding.schematic_paths)].append(binding.layout_uid)
    by_uid = defaultdict(list)
    for row in duplicate_rows or []:
        # uid, native row, group handle, paths, eligibility, binding signature
        by_uid[row[0]].append(row)
        if not row[4]:
            _ambiguous(row[0])

    group_by_handle = {g[0]:g for g in groups or []}
    original_groups = defaultdict(set)
    plan = []
    resulting_uids = {}
    occupied_baseline = set(old.objects) | set(old.fig_groups or {})

    def fresh_uid():
        uid = str(uuid4())
        while uid in occupied_baseline:
            uid = str(uuid4())
        occupied_baseline.add(uid)
        return uid

    for uid, rows in by_uid.items():
        if rows[0][1][1] != 'inst':
            continue
        if uid not in old.objects or old.objects[uid].kind != 'inst':
            _ambiguous(uid)
        destinations = set()
        for _, native, group, paths, _, _ in rows:
            if native[1] != 'inst' or not paths:
                _ambiguous(uid)
            matched = by_binding[_binding_key(native_path(path) for path in paths)]
            if len(matched) != 1:
                _ambiguous(uid)
            wanted = matched[0]
            if wanted in destinations or old.objects[wanted].kind != 'inst':
                _ambiguous(uid)
            destinations.add(wanted)
            resulting_uids[native[0]] = wanted
            if group is not None:
                original_groups[group].add(wanted == uid)
            if wanted != uid:
                plan.append([native[0], 'colayoutObjectId', uid, wanted])
        if uid not in destinations:
            _ambiguous(uid)

    for uid, rows in by_uid.items():
        if rows[0][1][1] == 'inst':
            continue
        previous = old.objects.get(uid)
        if previous is None or previous.shape is None or previous.mpp:
            _ambiguous(uid)
        if any(row[1][1] != previous.kind for row in rows):
            _ambiguous(uid)

        old_group_ids = {g.uid for g in (old.fig_groups or {}).values() if uid in g.members}
        candidates = [row for row in rows if row[2] in group_by_handle
                      and group_by_handle[row[2]][1] in old_group_ids]
        if len(candidates) != 1:
            candidates = [row for row in rows if row[2] in group_by_handle
                          and group_by_handle[row[2]][2] == 'syncClone'
                          and original_groups[row[2]] == {True}]
            if len(candidates) != 1 or any(
                row is not candidates[0] and (
                    row[2] not in group_by_handle
                    or group_by_handle[row[2]][2] != 'syncClone'
                    or original_groups[row[2]] != {False})
                for row in rows
            ):
                candidates = [row for row in rows if previous.native_row
                              and _shape_key(row[1]) == _shape_key(previous.native_row)]
        if len(candidates) != 1:
            _ambiguous(uid)
        original = candidates[0]
        for row in rows:
            wanted = uid if row is original else fresh_uid()
            resulting_uids[row[1][0]] = wanted
            if wanted != uid:
                plan.append([row[1][0], 'colayoutObjectId', uid, wanted])

    # Imported SynchronousClone groups may copy their reference ID as well.
    grouped = defaultdict(list)
    for group in groups or []:
        if group[1]:
            grouped[group[1]].append(group)
    for uid, copies in grouped.items():
        if len(copies) < 2:
            continue
        previous = (old.fig_groups or {}).get(uid)
        if previous is None or any(g[2] != 'syncClone' or not g[4] for g in copies):
            _ambiguous(uid)
        originals = [g for g in copies if
                     {resulting_uids.get(handle, member_uid) for handle, member_uid in g[3] or []}
                     == set(previous.members)]
        if len(originals) != 1:
            _ambiguous(uid)
        for group in copies:
            if group is not originals[0]:
                plan.append([group[0], 'colayoutReferenceId', uid, fresh_uid()])
    return plan


def repair_for_refresh(native, workspace):
    """Explicit refresh only. Inspect first, then apply one counter-guarded plan."""
    library, cell = workspace.baseline.library, workspace.baseline.cell
    evidence = native.inspect_clone_uids(library, cell)
    if not evidence:
        return None
    counter, dirty, reference, rows, groups = evidence
    if dirty:
        raise LiteError('CLONE_SAVE_REQUIRED', '请先在 Virtuoso 保存复制后的版图，再点击读取。')
    source = workspace.circuit.source if workspace.circuit else None
    if source is None or reference != [source.library, source.cell, source.view]:
        raise LiteError('NATIVE_SOURCE_REFERENCE_MISMATCH', '复制编号恢复需要原有的原理图绑定。')
    plan = plan_repairs(workspace, rows, groups)
    if not plan:
        raise LiteError('CLONE_IDENTITY_AMBIGUOUS', '重复编号未能安全消除。')
    native.note('正在恢复复制器件和金属线的唯一编号…')
    bindings = [[row[1][0], row[5]] for row in rows or [] if row[1][1] == 'inst']
    repaired = native.repair_clone_uids(library, cell, counter, reference, bindings, plan)
    if repaired != str(len(plan)):
        raise LiteError('CLONE_IDENTITY_READBACK_FAILED')
    return {'object_ids': sum(row[1] == 'colayoutObjectId' for row in plan),
            'group_ids': sum(row[1] == 'colayoutReferenceId' for row in plan)}
