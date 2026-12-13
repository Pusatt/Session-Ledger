"""Testler ve önizleme için sahte bir Windows kullanıcı ortamı oluşturur."""
from __future__ import annotations

import gzip
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _w(p: Path, text: str, mtime: datetime | None = None):
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.suffix == ".gz":
        with gzip.open(p, "wt", encoding="utf-8") as fh:
            fh.write(text)
    else:
        p.write_text(text, encoding="utf-8")
    if mtime:
        ts = mtime.timestamp()
        os.utime(p, (ts, ts))


def build(root: Path, now: datetime | None = None) -> dict[str, str]:
    now = (now or datetime.now()).replace(microsecond=0)
    d = lambda **kw: now - timedelta(**kw)  # noqa: E731
    f = lambda t: t.strftime("%Y-%m-%d %H:%M:%S")  # noqa: E731

    env = {
        "APPDATA": str(root / "Roaming"),
        "LOCALAPPDATA": str(root / "Local"),
        "ProgramData": str(root / "ProgramData"),
        "ProgramFiles(x86)": str(root / "PF86"),
        "OneDrive": str(root / "OneDrive"),
    }
    # --- Steam
    steam = root / "PF86" / "Steam"
    lib2 = root / "D" / "SteamLibrary"
    _w(steam / "steamapps" / "libraryfolders.vdf",
       '"libraryfolders"\n{\n "0" { "path" "%s" }\n "1" { "path" "%s" }\n}\n'
       % (str(steam).replace("\\", "\\\\"), str(lib2).replace("\\", "\\\\")))
    _w(lib2 / "steamapps" / "appmanifest_1086940.acf", '"AppState"\n{\n "appid" "1086940"\n "name" "Baldur\'s Gate 3"\n}\n')
    _w(steam / "steamapps" / "appmanifest_271590.acf", '"AppState"\n{\n "appid" "271590"\n "name" "Grand Theft Auto V"\n}\n')
    s1, e1 = d(hours=5, minutes=10), d(hours=2, minutes=42)
    s2, e2 = d(days=2, hours=3), d(days=2, hours=1, minutes=5)
    s3, e3 = d(days=4, hours=6), d(days=4, hours=4, minutes=20)
    old = d(days=12, hours=2)
    _w(steam / "logs" / "gameprocess_log.previous.txt",
       f'[{f(old)}] Adding process 222 for game ID 1086940\n'
       f'[{f(old + timedelta(minutes=95))}] Removing process 222 for game ID 1086940\n')
    _w(steam / "logs" / "gameprocess_log.txt",
       f'[{f(s1)}] AppID 1086940 adding PID 100 as a tracked process "D:\\SteamLibrary\\steamapps\\common\\Baldurs Gate 3\\bin\\bg3.exe"\n'
       f'[{f(s1)}] AppID 1086940 state changed : Fully Installed,App Running,\n'
       f'[{f(e1)}] AppID 1086940 no longer tracking PID 100, exit code 0\n'
       f'[{f(e1)}] Remove 1086940 from running list\n'
       f'[{f(s2)}] AppID 271590 adding PID 300 as a tracked process "C:\\Steam\\steamapps\\common\\Grand Theft Auto V\\PlayGTAV.exe"\n'
       f'[{f(e2)}] AppID 271590 no longer tracking PID 300, exit code 0\n'
       f'[{f(s3)}] AppID 3241660 adding PID 400 as a tracked process "E:\\SteamLibrary\\steamapps\\common\\Deleted Title\\Bin\\Game.exe"\n'
       f'[{f(e3)}] Remove 3241660 from running list\n')
    # Manifesti silinmiş, günlükte yolu olmayan uygulama: adı yerel uygulama önbelleğinden gelir
    from .test_appcache import build_appinfo
    from sysrapor.appcache import MAGIC_V29

    (steam / "appcache").mkdir(parents=True, exist_ok=True)
    build_appinfo(steam / "appcache" / "appinfo.vdf", {5471710: "Kaldırılmış Demo", 730: "CS"}, MAGIC_V29)
    u = d(days=8, hours=5)
    with open(steam / "logs" / "gameprocess_log.txt", "a", encoding="utf-8") as fh:
        fh.write(f"[{f(u)}] AppID 5471710 state changed : Fully Installed,App Running,\n"
                 f"[{f(u + timedelta(minutes=27))}] AppID 5471710 state changed : Fully Installed,\n")
    # --- Epic Games / EA app
    es = d(days=9, hours=4)
    ue_utc = lambda t: t.astimezone(timezone.utc).strftime("%Y.%m.%d-%H.%M.%S")  # noqa: E731
    _w(root / "Local" / "EpicGamesLauncher" / "Saved" / "Logs" / "EpicGamesLauncher.log",
       f"[{ue_utc(es)}:000][1]LogPortalPublishTime: Started tracking playtime for ns:cat:Fortnite\n"
       f"[{ue_utc(es + timedelta(minutes=52))}:000][2]LogPortalPublishTime: Stopped tracking playtime for ns:cat:Fortnite\n")
    _w(root / "ProgramData" / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests" / "abc.item",
       '{"AppName": "Fortnite", "DisplayName": "Fortnite", "CatalogItemId": "cat"}')
    ea = d(days=10, hours=3)
    iso = lambda t: t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")  # noqa: E731
    _w(root / "Local" / "Electronic Arts" / "EA Desktop" / "Logs" / "EADesktop.log",
       f"[{iso(ea)}] (Info) Got exePath=[C:\\EA Games\\Apex Legends\\r5apex.exe] cmdArgs=[]\n"
       f"[{iso(ea + timedelta(minutes=41))}] (Info) Game process exit code=[0]\n")
    # --- Rockstar (biri Steam ile çakışıyor, biri bağımsız)
    _w(root / "OneDrive" / "Documents" / "Rockstar Games" / "Launcher" / "launcher.log",
       f'[{f(s2 + timedelta(seconds=40))}.100] [DISPLAY] [ Main] Launching title: gta5\n'
       f'[{f(e2 - timedelta(seconds=20))}.100] [DISPLAY] [ Main] Title gta5 has exited\n'
       f'[{f(d(days=6, hours=3))}.000] [DISPLAY] [ Main] Launching title: rdr2\n'
       f'[{f(d(days=6, hours=1, minutes=12))}.000] [DISPLAY] [ Main] Game process exited with code 0\n')
    # --- VALORANT
    vs, ve = d(days=1, hours=4), d(days=1, hours=1, minutes=48)
    utc = lambda t: t.astimezone(timezone.utc).strftime("%Y.%m.%d-%H.%M.%S")  # noqa: E731
    ue = lambda t: t.strftime("%m/%d/%y %H:%M:%S")  # noqa: E731
    _w(root / "Local" / "VALORANT" / "Saved" / "Logs" / "ShooterGame.log",
       f"Log file open, {ue(vs)}\n[{utc(vs)}:000][  0]LogInit: start\n[{utc(ve)}:000][999]LogExit: Exiting.\n"
       f"Log file closed, {ue(ve)}\n")
    vs2 = d(days=3, hours=5)
    _w(root / "Local" / "VALORANT" / "Saved" / "Logs" / f"ShooterGame-backup-{utc(vs2)}.log",
       f"Log file open, {ue(vs2)}\n[{utc(vs2)}:000][  0]LogInit: start\n[{utc(vs2 + timedelta(minutes=74))}:000][9]LogNet: x\n",
       mtime=vs2 + timedelta(minutes=74))
    # --- League of Legends
    inst = root / "Riot Games" / "League of Legends"
    _w(root / "ProgramData" / "Riot Games" / "Metadata" / "league_of_legends.live" /
       "league_of_legends.live.product_settings.yaml",
       f'product_install_full_path: "{inst.as_posix()}"\nproduct_install_root: "x"\n')
    for ago, mins in ((dict(hours=9), 34), (dict(days=5, hours=3), 41), (dict(days=5, hours=1), 28)):
        st = d(**ago)
        nm = st.strftime("%Y-%m-%dT%H-%M-%S")
        _w(inst / "Logs" / "GameLogs" / nm / f"{nm}_r3dlog.txt",
           f"000000.000|          ALWAYS| Logging started at {st:%Y-%m-%dT%H:%M:%S}.000\n"
           f"{mins * 60:06d}.250|          ALWAYS| Game exited\n")
    # --- Minecraft / TLauncher
    mc = root / "Roaming" / ".minecraft"
    ms = d(days=2, hours=9)
    _w(mc / "logs" / f"{ms:%Y-%m-%d}-1.log.gz",
       f"[{ms:%H:%M:%S}] [main/INFO]: Loading Minecraft 1.21.4 with Fabric Loader 0.16.9\n"
       f"[{(ms + timedelta(minutes=63)):%H:%M:%S}] [Render thread/INFO]: Stopping!\n",
       mtime=ms + timedelta(days=1))
    custom = root / "Games" / "mc-custom"
    _w(mc / "launcher_profiles.json",
       '{"profiles": {"a": {"name": "x", "gameDir": "%s"}}}' % custom.as_posix())
    ts = d(hours=30)
    _w(custom / "versions" / "ForgeOptiFine 1.20.1" / "logs" / "latest.log",
       f"[{ts:%H:%M:%S}] [main/INFO]: Loading tweak class name org.tlauncher.skin.cape.TweakClass\n"
       f"[{(ts + timedelta(minutes=47)):%H:%M:%S}] [Render thread/INFO]: Stopping!\n",
       mtime=ts + timedelta(minutes=47, seconds=1))
    return env
