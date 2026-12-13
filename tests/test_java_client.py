import gzip
from datetime import datetime

from sysrapor.collectors.java_client import _props_value, detect_version, parse_java_log

VANILLA = """\
[18:20:11] [main/INFO]: Loading Minecraft 1.20.1 with Fabric Loader 0.15.0
[18:20:15] [Render thread/INFO]: Backend library: LWJGL version 3.3.1
[23:59:50] [Render thread/INFO]: still playing
[00:10:05] [Render thread/INFO]: Stopping!
"""

TL = """\
[10:00:00] [main/INFO]: Loading tweak class name org.tlauncher.skin.cape.TweakClass
[10:00:01] [main/INFO]: Something
[11:45:00] [Render thread/INFO]: Stopping!
"""


def test_archive_crossing_midnight(tmp_path):
    p = tmp_path / "2026-12-10-1.log.gz"
    with gzip.open(p, "wt", encoding="utf-8") as fh:
        fh.write(VANILLA)
    s = parse_java_log(VANILLA.splitlines(), p, mtime=datetime(2026, 12, 12, 9, 0))
    assert s.start == datetime(2026, 12, 10, 18, 20, 11)
    assert s.end == datetime(2026, 12, 11, 0, 10, 5)
    assert s.source == "Minecraft" and s.app == "Minecraft 1.20.1"


def test_latest_log_anchored_to_mtime(tmp_path):
    p = tmp_path / ".tlauncher" / "game" / "logs" / "latest.log"
    s = parse_java_log(TL.splitlines(), p, mtime=datetime(2026, 12, 13, 11, 45, 2))
    assert s.source == "TLauncher"
    assert s.start == datetime(2026, 12, 13, 10, 0, 0)
    assert s.end == datetime(2026, 12, 13, 11, 45, 0)


def test_tl_detected_from_content_only(tmp_path):
    p = tmp_path / "logs" / "latest.log"
    s = parse_java_log(TL.splitlines(), p, mtime=datetime(2026, 12, 13, 12, 0))
    assert s.source == "TLauncher"


def test_latest_log_crossing_midnight(tmp_path):
    p = tmp_path / "minecraft" / "logs" / "latest.log"
    s = parse_java_log(VANILLA.splitlines(), p, mtime=datetime(2026, 12, 11, 0, 10, 6))
    assert s.start == datetime(2026, 12, 10, 18, 20, 11)
    assert s.end == datetime(2026, 12, 11, 0, 10, 5)


def test_forge_dated_lines(tmp_path):
    lines = ["[13Dec2026 18:00:00.123] [main/INFO] [x/]: for MC 1.19.2",
             "[13Dec2026 19:30:00.000] [Render thread/INFO] [x/]: Stopping!"]
    s = parse_java_log(lines, tmp_path / "latest.log", mtime=None)
    assert s.seconds == 90 * 60 and s.app == "Minecraft 1.19.2"


def test_version_from_path(tmp_path):
    p = tmp_path / "versions" / "ForgeOptiFine 1.12.2" / "logs" / "latest.log"
    assert detect_version(["[10:00:00] [main/INFO]: hi"], p) == "ForgeOptiFine 1.12.2"


def test_properties():
    text = "#comment\nminecraft.gamedir=C\\:\\\\Users\\\\u\\\\AppData\\\\Roaming\\\\.minecraft\nfoo=bar\n"
    assert _props_value(text, "minecraft.gamedir") == "C:\\Users\\u\\AppData\\Roaming\\.minecraft"
