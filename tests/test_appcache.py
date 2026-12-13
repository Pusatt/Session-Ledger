import struct
from datetime import datetime

import pytest

from sysrapor.appcache import MAGIC_V27, MAGIC_V28, MAGIC_V29, read_app_names
from sysrapor.archive import Archive
from sysrapor.collectors.proc_log import parse_process_log, resolve_names
from sysrapor.models import Session


def _kv(d: dict, keyfn) -> bytes:
    out = b""
    for k, v in d.items():
        if isinstance(v, dict):
            out += b"\x00" + keyfn(k) + _kv(v, keyfn)
        elif isinstance(v, int):
            out += b"\x02" + keyfn(k) + struct.pack("<i", v)
        else:
            out += b"\x01" + keyfn(k) + v.encode("utf-8") + b"\x00"
    return out + b"\x08"


def build_appinfo(path, apps: dict[int, str], magic: int):
    table: list[str] = []

    def keyfn(k):
        if magic == MAGIC_V29:
            if k not in table:
                table.append(k)
            return struct.pack("<I", table.index(k))
        return k.encode() + b"\x00"

    body = b""
    for appid, name in apps.items():
        kv = _kv({"appinfo": {"appid": appid, "common": {"name": name, "type": "Game"},
                              "config": {"installdir": name.replace(" ", "")}}}, keyfn)
        head = struct.pack("<IIQ", 2, 0, 0) + b"\x00" * 20 + struct.pack("<I", 1)
        if magic != MAGIC_V27:
            head += b"\x00" * 20
        entry = head + kv
        body += struct.pack("<II", appid, len(entry)) + entry
    body += struct.pack("<I", 0)
    if magic == MAGIC_V29:
        header_len = 16
        table_off = header_len + len(body)
        strings = struct.pack("<I", len(table)) + b"".join(s.encode() + b"\x00" for s in table)
        data = struct.pack("<IIq", magic, 1, table_off) + body + strings
    else:
        data = struct.pack("<II", magic, 1) + body
    path.write_bytes(data)


@pytest.mark.parametrize("magic", [MAGIC_V27, MAGIC_V28, MAGIC_V29])
def test_appinfo_versions(tmp_path, magic):
    p = tmp_path / "appinfo.vdf"
    build_appinfo(p, {730: "Counter-Strike 2", 5471710: "Örnek Demo – Playtest", 10: "Other"}, magic)
    assert read_app_names(p, {"5471710"}) == {"5471710": "Örnek Demo – Playtest"}
    assert read_app_names(p, {"730", "999"}) == {"730": "Counter-Strike 2"}
    assert len(read_app_names(p)) == 3


def test_appinfo_garbage_is_safe(tmp_path):
    p = tmp_path / "appinfo.vdf"
    p.write_bytes(b"\x29\x44\x56\x07" + b"\xff" * 50)
    assert read_app_names(p, {"1"}) == {}
    assert read_app_names(tmp_path / "missing.vdf", {"1"}) == {}


def test_unknown_app_without_exe_gets_neutral_label_with_id():
    lines = ["[2026-12-05 20:10:00] AppID 5471710 state changed : Fully Installed,App Running,",
             "[2026-12-05 20:37:00] AppID 5471710 state changed : Fully Installed,"]
    out = parse_process_log([lines])
    weak = {}
    resolve_names(out, {}, weak)
    assert out[0].app == "Bilinmeyen uygulama (ID 5471710)" and weak == {}


def test_exe_guess_is_cached_weakly_and_real_name_wins(tmp_path):
    a = Archive(tmp_path / "db")
    s = Session("Steam", "Uygulama 5471710", datetime(2026, 12, 5, 20, 10), datetime(2026, 12, 5, 20, 37), "5471710")
    a.upsert([s])
    assert a.load()[0].app == "Bilinmeyen uygulama (ID 5471710)"  # eski etiket nötrleşir
    a.save_names("Steam", {"5471710": "GameFolder"}, overwrite=False)
    assert a.load()[0].app == "GameFolder"
    a.save_names("Steam", {"5471710": "Real Name"})  # manifest / önbellek adı her zaman kazanır
    a.save_names("Steam", {"5471710": "GameFolder"}, overwrite=False)
    assert a.load()[0].app == "Real Name"
