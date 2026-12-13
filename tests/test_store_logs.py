from datetime import datetime, timezone

from sysrapor.collectors.store_logs import (
    name_from_path, parse_ea_log, parse_epic_log, parse_ubi_log,
)


def local(y, mo, d, h, mi, s=0):
    return datetime(y, mo, d, h, mi, s, tzinfo=timezone.utc).astimezone().replace(tzinfo=None)


EPIC = """\
Log file open, 10/20/26 18:40:00
[2026.10.20-15.40.00:001][  0]LogInit: Display: Starting
[2026.10.20-15.42.23:368][414]FCommunityPortalLaunchAppTask: Preparing to launch app 'D:/Games/Epic Games/RedDeadRedemption2/PlayRDR2.exe'
[2026.10.20-15.43.08:332][289]LogPortalPublishTime: Started tracking playtime for b30b6d1b:22a7b503:Heather
[2026.10.20-21.10.30:189][307]LogPortalPublishTime: Stopped tracking playtime for b30b6d1b:22a7b503:Heather
[2026.10.21-09.00.00:000][  1]LogPortalPublishTime: Started tracking playtime for ns:cat:StillRunning
[2026.10.21-10.00.00:000][  1]LogHttp: something
"""


def test_epic_sessions_with_file_offset_and_names():
    out = parse_epic_log([EPIC.splitlines()], {"heather": "Red Dead Redemption 2"})
    by = {s.app_key: s for s in out}
    s = by["b30b6d1b:22a7b503:Heather"]
    # Dosyadaki yerel/UTC farkı +3 sa
    assert s.start == datetime(2026, 10, 20, 18, 43, 8)
    assert s.end == datetime(2026, 10, 21, 0, 10, 30)
    assert s.app == "Red Dead Redemption 2" and s.source == "Epic Games" and not s.estimated
    still = by["ns:cat:StillRunning"]
    assert still.estimated and still.seconds == 3600 and still.app == "StillRunning"


def test_epic_name_falls_back_to_launch_path():
    out = parse_epic_log([EPIC.splitlines()], {})
    assert {s.app for s in out} >= {"RedDeadRedemption2"}


def test_epic_without_open_line_uses_system_timezone():
    lines = ["[2026.10.20-10.00.00:000][1]LogPortalPublishTime: Started tracking playtime for a:b:C",
             "[2026.10.20-11.30.00:000][2]LogPortalPublishTime: Stopped tracking playtime for a:b:C"]
    s = parse_epic_log([lines])[0]
    assert s.start == local(2026, 10, 20, 10, 0) and s.seconds == 5400


EA = """\
[2026-10-16T09:59:58.000Z] (Info) Cloud Sync entry point pre game launch
[2026-10-16T10:00:01.000Z] (Info) Got exePath=[E:\\EA Games\\BF4\\Battlefield 4\\BFLauncher.exe] cmdArgs=[] from defaultLauncher
[2026-10-16T10:00:03.000Z] (Info) Cloud sync completed successfully, cloudId: [42]
[2026-10-16T11:31:03.000Z] (Info) Game process terminated
[2026-10-16T11:31:04.000Z] (Info) Game process exit code=[0]
[2026-10-16T12:00:00.000Z] (Info) Got exePath=[C:\\Program Files\\EA Games\\F1 24\\Bin\\x64\\F1_24.exe] cmdArgs=[]
[2026-10-16T12:01:03.000Z] (Info) Game process exit code=[-1]
[2026-10-16T12:01:03.000Z] (Info) Game session was too short: [63] seconds
"""


def test_ea_sessions():
    out = parse_ea_log([EA.splitlines()])
    assert [s.app for s in out] == ["Battlefield 4", "F1 24"]
    bf = out[0]
    assert bf.start == local(2026, 10, 16, 9, 59, 58) and bf.end == local(2026, 10, 16, 11, 31, 3)
    assert bf.source == "EA app"
    assert out[1].seconds == 63


UBI_TIME_ONLY = """\
19:00:01  UplayServicePipeHandler        Accepted connection
19:00:05  ApiProcessConnection           Game with process id 34464 connected
19:00:05  ApiProcessConnection           Game with process id 34464 started with product id 609 (branch: 'default')
19:00:06  PlaySession                    Play session (1) started for game 609 (refresh in 330 s)
20:47:10  ApiProcessConnection           Game with process id 34464 disconnected.
20:47:12  GameStarter                    Game process ended.
"""


def test_ubi_time_only_anchored_to_mtime_and_names():
    out = parse_ubi_log(UBI_TIME_ONLY.splitlines(), datetime(2026, 12, 12, 20, 47, 13),
                        {"609": "Rainbow Six Siege"})
    assert len(out) == 1
    s = out[0]
    assert s.start == datetime(2026, 12, 12, 19, 0, 5)
    assert s.end == datetime(2026, 12, 12, 20, 47, 12)
    assert s.app == "Rainbow Six Siege" and s.source == "Ubisoft Connect"


def test_ubi_full_timestamps_and_disconnect_only():
    lines = ["[2026-12-10 21:00:00] PlaySession Play session (2) started for game 720 (refresh in 330 s)",
             "[2026-12-10 22:15:00] ApiProcessConnection Game with process id 5 disconnected."]
    s = parse_ubi_log(lines)[0]
    assert s.seconds == 75 * 60 and s.app == "Ubisoft ürünü (ID 720)" and not s.estimated


def test_name_from_path():
    assert name_from_path(r"C:\Program Files\EA Games\F1 24\Bin\x64\F1_24.exe") == "F1 24"
    assert name_from_path("D:/Games/Epic Games/Fortnite/FortniteGame/Binaries/Win64/FortniteLauncher.exe") == "FortniteGame"
