from datetime import datetime

from sysrapor.collectors.proc_log import manifest_names, name_from_exe, parse_process_log, resolve_names
from sysrapor.vdf import parse_vdf

NEW_FORMAT = """\
[2026-12-10 18:00:05] AppID 730 adding PID 4120 as a tracked process "C:\\Program Files (x86)\\Steam\\steamapps\\common\\Counter-Strike Global Offensive\\game\\bin\\win64\\cs2.exe"
[2026-12-10 18:00:05] AppID 730 state changed : Fully Installed,App Running,
[2026-12-10 18:00:09] AppID 730 adding PID 4188 as a tracked process "C:\\Program Files (x86)\\Steam\\steamapps\\common\\Counter-Strike Global Offensive\\game\\bin\\win64\\helper.exe"
[2026-12-10 18:01:00] AppID 730 no longer tracking PID 4188, exit code 0
[2026-12-10 19:45:30] AppID 730 no longer tracking PID 4120, exit code 0
[2026-12-10 19:45:30] AppID 730 state changed : Fully Installed,
[2026-12-10 19:45:31] Remove 730 from running list
"""

OLD_FORMAT = """\
[2019-03-01 20:00:00] Adding process 5555 for game ID 440
[2019-03-01 21:30:00] Removing process 5555 for game ID 440
[2019-03-02 10:00:00] Game added : AppID 570 "Dota 2", ProcID 777, IP 0.0.0.0:0
[2019-03-02 11:00:00] Game removed: AppID 570 "", ProcID 777
"""

REMOVE_RUNNING_ONLY = """\
[2026-12-11 09:00:00] AppID 1091500 adding PID 10 as a tracked process "D:\\SteamLibrary\\steamapps\\common\\Some Folder\\bin\\x64\\Launcher.exe"
[2026-12-11 11:15:00] Remove 1091500 from running list
"""


def test_new_format_multi_pid():
    out = parse_process_log([NEW_FORMAT.splitlines()])
    assert len(out) == 1
    s = out[0]
    assert s.app_key == "730"
    assert s.start == datetime(2026, 12, 10, 18, 0, 5)
    assert s.end == datetime(2026, 12, 10, 19, 45, 30)
    assert not s.estimated


def test_old_formats():
    out = parse_process_log([OLD_FORMAT.splitlines()])
    by = {s.app_key: s for s in out}
    assert by["440"].seconds == 90 * 60
    assert by["570"].seconds == 3600
    assert by["570"].extra["hint_name"] == "Dota 2"


def test_remove_from_running_list_closes():
    out = parse_process_log([REMOVE_RUNNING_ONLY.splitlines()])
    assert len(out) == 1 and out[0].seconds == 2 * 3600 + 15 * 60


def test_unclosed_is_estimated_and_backup_files_merge_without_duplicates():
    prev = ["[2026-12-09 08:00:00] AppID 20 adding PID 1 as a tracked process \"x.exe\""]
    cur = prev + ["[2026-12-09 09:00:00] AppID 30 adding PID 2 as a tracked process \"y.exe\"",
                  "[2026-12-09 09:30:00] AppID 30 no longer tracking PID 2, exit code 0"]
    out = parse_process_log([prev, cur])
    by = {s.app_key: s for s in out}
    assert by["20"].estimated and by["20"].end == datetime(2026, 12, 9, 9, 30)
    assert not by["30"].estimated


def test_state_change_fallback():
    lines = ["[2026-12-01 10:00:00] AppID 99 state changed : Fully Installed,App Running,",
             "[2026-12-01 10:40:00] AppID 99 state changed : Fully Installed,"]
    out = parse_process_log([lines])
    assert out[0].seconds == 40 * 60


def test_ignored_redistributables():
    lines = ["[2026-12-01 10:00:00] AppID 228980 adding PID 3 as a tracked process \"vcredist.exe\"",
             "[2026-12-01 10:05:00] AppID 228980 no longer tracking PID 3, exit code 0"]
    assert parse_process_log([lines]) == []


def test_name_from_exe():
    assert name_from_exe(r"D:\SteamLibrary\steamapps\common\Some Folder\bin\x64\Launcher.exe") == "Some Folder"
    assert name_from_exe(r"C:\Tools\MyApp\run.exe") == "run"


def test_manifest_and_names(tmp_path):
    lib = tmp_path / "lib"
    (lib / "steamapps").mkdir(parents=True)
    (lib / "steamapps" / "appmanifest_730.acf").write_text(
        '"AppState"\n{\n\t"appid"\t\t"730"\n\t"name"\t\t"Counter-Strike 2"\n}\n', encoding="utf-8")
    names = manifest_names([lib])
    assert names == {"730": "Counter-Strike 2"}
    out = parse_process_log([NEW_FORMAT.splitlines(), REMOVE_RUNNING_ONLY.splitlines()])
    resolve_names(out, names)
    assert {s.app for s in out} == {"Counter-Strike 2", "Some Folder"}


def test_libraryfolders_vdf():
    text = '''"libraryfolders"
{
\t"0"
\t{
\t\t"path"\t\t"C:\\\\Program Files (x86)\\\\Steam"
\t\t"apps" { "228980" "1" }
\t}
\t"1"
\t{
\t\t"path"\t\t"D:\\\\SteamLibrary"
\t}
}'''
    d = parse_vdf(text)
    assert d["libraryfolders"]["1"]["path"] == "D:\\SteamLibrary"
    assert d["libraryfolders"]["0"]["path"] == "C:\\Program Files (x86)\\Steam"
