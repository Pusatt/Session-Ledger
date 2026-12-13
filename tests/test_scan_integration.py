from datetime import datetime

from sysrapor.archive import Archive
from sysrapor.report import build_report, text_report
from sysrapor.scanner import run_scan

from sysrapor import winenv

from .fake_env import build

# Gerçek kullanıcı verisine ulaşabilecek tüm ortam değişkenleri
_REAL_ENV = ("APPDATA", "LOCALAPPDATA", "ProgramData", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432",
             "OneDrive", "OneDriveConsumer", "OneDriveCommercial", "USERPROFILE", "HOME", "HOMEDRIVE", "HOMEPATH")


def isolate(monkeypatch, tmp_path, env):
    """Taramayı tamamen tmp_path içine hapseder: kayıt defteri, diskler ve kullanıcı klasörleri sahte."""
    for k in _REAL_ENV:
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path / "home")
    monkeypatch.setattr(winenv, "reg_read", lambda *a, **k: None)
    monkeypatch.setattr(winenv, "fixed_drives", lambda: [])


def test_full_scan(tmp_path, monkeypatch):
    now = datetime.now().replace(microsecond=0)
    env = build(tmp_path, now)
    isolate(monkeypatch, tmp_path, env)
    arch = Archive(tmp_path / "db.sqlite")
    res = run_scan(arch)
    assert not res.errors
    sessions = arch.load()
    by_source = {}
    for s in sessions:
        by_source.setdefault(s.source, []).append(s)
    assert len(by_source["Steam"]) == 5
    assert {s.app for s in by_source["Steam"]} == {"Baldur's Gate 3", "Grand Theft Auto V", "Deleted Title",
                                                    "Kaldırılmış Demo"}
    # Steam ile çakışan Rockstar oturumu elendi, bağımsız olan kaldı
    assert [s.app for s in by_source["Rockstar Games"]] == ["Red Dead Redemption 2"]
    assert {s.app for s in by_source["Riot Games"]} == {"VALORANT", "League of Legends"}
    assert len(by_source["Riot Games"]) == 5
    assert [s.app for s in by_source["Minecraft"]] == ["Minecraft 1.21.4"]
    assert [s.app for s in by_source["TLauncher"]] == ["Minecraft ForgeOptiFine 1.20.1"]

    assert [(s.app, s.seconds) for s in by_source["Epic Games"]] == [("Fortnite", 52 * 60)]
    assert [(s.app, s.seconds) for s in by_source["EA app"]] == [("Apex Legends", 41 * 60)]

    # İkinci tarama yeni kayıt eklememeli
    assert run_scan(arch).added == 0

    rep = build_report(arch.load(), "1m", now)
    assert rep.count == len(sessions)
    txt = text_report(rep)
    assert "KAYNAK BAZLI TOPLAM" in txt
