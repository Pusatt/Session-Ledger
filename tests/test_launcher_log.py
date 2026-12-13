from datetime import datetime

from sysrapor.collectors.launcher_log import parse_launcher_log, remove_overlaps_with
from sysrapor.models import Session

LOG = """\
[2026-12-12 19:00:00.111] [DISPLAY] [    Main] [ 8516] Launcher started
[2026-12-12 19:00:30.000] [DISPLAY] [    Main] [ 8516] Launching title: rdr2
[2026-12-12 19:00:35.000] [DISPLAY] [    Main] [ 8516] Title rdr2 is running (pid 1234)
[2026-12-12 21:10:00.000] [DISPLAY] [    Main] [ 8516] Game process exited with code 0
[2026-12-12 21:12:00.000] [DISPLAY] [    Main] [ 8516] Launching game 'Grand Theft Auto V'
[2026-12-12 22:00:00.000] [DISPLAY] [    Main] [ 8516] Title gta5 has exited
[2026-12-12 22:01:00.000] [ERROR] [    Main] [ 8516] Failed to launch title gta5
[2026-12-12 23:00:00.000] [DISPLAY] [    Main] [ 8516] Launching title: gtasa
[2026-12-12 23:30:00.000] [DISPLAY] [    Main] [ 8516] Launcher shutting down
"""


def test_parse_launcher():
    out = parse_launcher_log([LOG.splitlines()])
    by = {s.app_key: s for s in out}
    assert by["rdr2"].start == datetime(2026, 12, 12, 19, 0, 30)
    assert by["rdr2"].end == datetime(2026, 12, 12, 21, 10)
    assert by["rdr2"].app == "Red Dead Redemption 2"
    assert by["gta5"].seconds == 48 * 60 and not by["gta5"].estimated
    assert by["gtasa"].estimated and by["gtasa"].seconds == 30 * 60
    assert len(out) == 3


def test_remove_overlap_with_primary_source():
    rock = [Session("Rockstar Games", "Grand Theft Auto V", datetime(2026, 12, 1, 20, 1), datetime(2026, 12, 1, 22, 0), "gta5"),
            Session("Rockstar Games", "Red Dead Redemption 2", datetime(2026, 12, 2, 20, 0), datetime(2026, 12, 2, 21, 0), "rdr2")]
    steam = [Session("Steam", "Grand Theft Auto V", datetime(2026, 12, 1, 20, 0), datetime(2026, 12, 1, 22, 1), "271590")]
    kept = remove_overlaps_with(rock, steam)
    assert [s.app_key for s in kept] == ["rdr2"]
