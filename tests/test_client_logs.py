from datetime import datetime, timezone

from sysrapor.collectors.client_logs import parse_r3d_log, parse_unreal_log


def _local(y, mo, d, h, mi, s):
    return datetime(y, mo, d, h, mi, s, tzinfo=timezone.utc).astimezone().replace(tzinfo=None)


UE_FULL = """\
Log file open, 12/13/26 18:20:01
[2026.12.13-15.20.05:123][  0]LogInit: Build: ++Ares-Core+release
[2026.12.13-17.44:59:000][999]LogExit: Exiting.
[2026.12.13-17.45.00:000][999]LogExit: Exiting.
Log file closed, 12/13/26 20:45:10
"""

UE_CRASHED = """\
Log file open, 12/12/26 21:00:00
[2026.12.12-18.00.05:123][  0]LogInit: Build
[2026.12.12-19.30.00:000][500]LogNet: something
"""


def test_unreal_open_close():
    s = parse_unreal_log(UE_FULL.splitlines(), "ShooterGame.log")
    assert s.start == datetime(2026, 12, 13, 18, 20, 1)
    assert s.end == datetime(2026, 12, 13, 20, 45, 10)
    assert not s.estimated and s.app == "VALORANT"


def test_unreal_missing_close_uses_last_utc_line():
    s = parse_unreal_log(UE_CRASHED.splitlines(), "ShooterGame-backup-2026.12.12-18.00.05.log")
    assert s.start == datetime(2026, 12, 12, 21, 0, 0)
    # Dosya içindeki yerel/UTC farkı (+3 sa) kullanılarak son satır yerel saate çevrilir
    assert s.end == datetime(2026, 12, 12, 22, 30, 0)
    assert s.estimated


def test_unreal_no_timestamps_falls_back_to_file_times():
    ct = datetime(2026, 12, 1, 10, 0)
    mt = datetime(2026, 12, 1, 11, 30)
    s = parse_unreal_log(["garbage"], "ShooterGame.log", ct, mt)
    assert s.start == ct and s.end == mt and s.estimated


R3D = """\
000000.000|          ALWAYS| Logging started at 2026-12-11T20:05:12.345
000000.120|          ALWAYS| Command line: ...
000512.880|            Okay| Game started
001934.500|          ALWAYS| Game exited
"""


def test_r3d_elapsed():
    s = parse_r3d_log(R3D.splitlines(), "2026-12-11T20-05-12_r3dlog.txt", "2026-12-11T20-05-12")
    assert s.start == datetime(2026, 12, 11, 20, 5, 12)
    assert s.seconds == 1934
    assert s.app == "League of Legends"


def test_r3d_without_header_uses_name_and_mtime():
    lines = ["no elapsed here"]
    s = parse_r3d_log(lines, "2026-12-11T20-05-12_r3dlog.txt", "2026-12-11T20-05-12",
                      mtime=datetime(2026, 12, 11, 20, 40, 0))
    assert s.start == datetime(2026, 12, 11, 20, 5, 12) and s.estimated and s.seconds == 34 * 60 + 48
