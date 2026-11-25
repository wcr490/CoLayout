"""Run the installed SKY130A Magic deck on a verified native GDS export."""
from base64 import b64decode
from hashlib import sha256
from math import ceil, floor
import os
from pathlib import Path
import re
import subprocess
from time import monotonic

from shapely.geometry import box

from ..model import LiteError, digest
from .models import Marker


SCRIPT = '''
if {[catch {
    if {[tech name] ne "sky130A"} {error "SKY130A technology not loaded"}
    if {[lsearch -exact [drc listall style] {drc(full)}] < 0} {error "Full DRC style unavailable"}
    gds maskhints yes
    gds read $env(COLAYOUT_DRC_GDS)
    set top $env(COLAYOUT_DRC_TOP)
    if {[lsearch -exact [cellname list all] $top] < 0} {error "Export does not contain the requested top"}
    load $top
    select top cell
    if {[cellname list self] ne $top} {error "Wrong Magic window top"}
    lassign [select bbox] x0 y0 x1 y1
    if {$x1 <= $x0 || $y1 <= $y0} {error "Empty layout"}
    box values 0um 0um 1um 1um
    set scale [lindex [box values] 2]
    set margin [expr {$scale * 10}]
    box values [expr {$x0-$margin}] [expr {$y0-$margin}] [expr {$x1+$margin}] [expr {$y1+$margin}]
    drc style drc(full)
    drc check
    drc catchup
    set stream [open $env(COLAYOUT_DRC_MARKERS) w]
    puts $stream [join [list $top $scale [drc list count total] $x0 $y0 $x1 $y1] "\t"]
    foreach {message rects} [drc listall why] {
        set encoded [binary encode base64 -maxlen 0 [encoding convertto utf-8 $message]]
        foreach rect $rects {puts $stream [join [linsert $rect 0 $encoded] "\t"]}
    }
    puts $stream "COLAYOUT_MAGIC_DRC_COMPLETE"
    close $stream
} trouble]} {
    puts stderr "CoLayout Magic DRC failed: $trouble"
    exit 1
}
quit -noprompt
'''


def hashes(config):
    deck = Path(config.deck_path)
    rcfile = Path(config.magic_rcfile)
    expected = Path(config.magic_pdk_root) / 'sky130A/libs.tech/magic/sky130A.tech'
    if deck.resolve() != expected.resolve() or not os.access(config.magic, os.X_OK):
        raise LiteError('DRC_PATH_UNAVAILABLE', '检查宿主机 Magic 和 SKY130A 工艺文件。')
    result = {}
    for path, field in ((deck, 'deck_sha256'), (rcfile, 'magic_rcfile_sha256')):
        try:
            checksum = sha256(path.read_bytes()).hexdigest()
        except OSError as exc:
            raise LiteError('DRC_PATH_UNAVAILABLE', str(path)) from exc
        if getattr(config, field) and checksum != getattr(config, field):
            raise LiteError('DRC_SOURCE_CHANGED', str(path))
        result[field] = checksum
    return result


def check(config, folder, gds, top, checkpoint):
    before = hashes(config)
    script = folder / 'magic.tcl'
    report = folder / 'magic-markers.tsv'
    log = folder / 'magic.log'
    script.write_text(SCRIPT, encoding='utf8')
    cmd = [config.magic, '-dnull', '-noconsole', '-T', config.deck_path,
           '-rcfile', config.magic_rcfile]
    env = dict(os.environ, PDK_ROOT=config.magic_pdk_root, COLAYOUT_DRC_GDS=str(gds),
               COLAYOUT_DRC_TOP=top, COLAYOUT_DRC_MARKERS=str(report))
    deadline = monotonic() + config.timeout_seconds
    with script.open('rb') as script_input, log.open('wb') as trace:
        with subprocess.Popen(cmd, cwd=folder, stdin=script_input, stdout=trace,
                              stderr=subprocess.STDOUT, env=env, start_new_session=True) as process:
            try:
                while process.poll() is None:
                    checkpoint()
                    if monotonic() >= deadline:
                        raise LiteError('DRC_JOB_TIMEOUT')
                    try:
                        process.wait(timeout=.25)
                    except subprocess.TimeoutExpired:
                        pass
            except BaseException:
                if process.poll() is None:
                    process.kill()
                raise
    if process.returncode or not report.is_file():
        raise LiteError('DRC_ENGINE_FAILED', f'Magic 无完整结果，见 {log}')
    if hashes(config) != before:
        raise LiteError('DRC_SOURCE_CHANGED')
    return report, log, before


def parse(text, top, region, scale, maximum, per_rule):
    lines = text.splitlines()
    try:
        name, unit, reported, *bounds = lines[0].split('\t')
        unit, reported = int(unit), int(reported)
        bounds = list(map(int, bounds))
        if name != top or len(bounds) != 4 or bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
            raise ValueError('wrong layout identity or bounds')
        if unit < 1 or reported < 0 or lines[-1] != 'COLAYOUT_MAGIC_DRC_COMPLETE':
            raise ValueError('missing complete report')
        factor = scale / unit
        roi = box(*region.bbox[0], *region.bbox[1])
        markers, geometries, counts = [], [], {}
        truncated = reported > len(lines) - 2
        for ordinal, line in enumerate(lines[1:-1]):
            message, *coords = line.split('\t')
            reason = b64decode(message, validate=True).decode('utf8')
            x, y, xx, yy = (int(value) * factor for value in coords)
            if not reason or x >= xx or y >= yy:
                raise ValueError('invalid marker')
            geometry = box(x, y, xx, yy)
            if not geometry.intersects(roi):
                continue
            code = re.search(r'\(([^()]+)\)\s*$', reason)
            rule = code[1] if code else 'magic-' + digest(reason)[:12]
            row = counts.setdefault(rule, {'stored': 0, 'reported': 0})
            row['reported'] += 1
            if row['stored'] >= per_rule or len(markers) >= maximum:
                truncated = True
                continue
            row['stored'] += 1
            markers.append(Marker(id=digest([reason, ordinal, coords])[:24], rule_id=rule,
                message=reason, kind='box', bbox=((floor(x), floor(y)), (ceil(xx), ceil(yy)))))
            geometries.append(geometry)
        x, y, xx, yy = (value * factor for value in bounds)
        return markers, geometries, counts, truncated, ((x,y),(xx,yy)), reported
    except (ValueError, IndexError, UnicodeError) as exc:
        raise LiteError('DRC_MAGIC_REPORT_INVALID', str(exc)) from exc
