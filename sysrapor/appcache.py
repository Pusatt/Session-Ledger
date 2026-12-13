"""Steam istemcisinin yerel uygulama bilgi önbelleği (appcache\\appinfo.vdf) okuyucusu.

Bu ikili dosya, istemcinin daha önce bilgi aldığı tüm uygulamaların (kaldırılmış
olanlar dahil) adlarını içerir. Dosya yalnızca okunur; yalnızca adı aranan
uygulama kayıtları ayrıştırılır, diğerleri atlanır. İnternet erişimi yoktur.

Desteklenen sürümler: 0x07564427 (v27), 0x07564428 (v28), 0x07564429 (v29, dize tablolu).
"""
from __future__ import annotations

import os
import struct

MAGIC_V27 = 0x07564427
MAGIC_V28 = 0x07564428
MAGIC_V29 = 0x07564429

_T_NESTED, _T_STRING, _T_INT32, _T_FLOAT, _T_PTR, _T_WSTRING, _T_COLOR, _T_UINT64, _T_END, _T_INT64, _T_END2 = \
    0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11


class _Reader:
    def __init__(self, buf: bytes, strings: list[str] | None):
        self.b = buf
        self.p = 0
        self.strings = strings

    def u8(self) -> int:
        v = self.b[self.p]
        self.p += 1
        return v

    def u32(self) -> int:
        v = struct.unpack_from("<I", self.b, self.p)[0]
        self.p += 4
        return v

    def cstr(self) -> str:
        end = self.b.index(b"\x00", self.p)
        s = self.b[self.p:end].decode("utf-8", errors="replace")
        self.p = end + 1
        return s

    def key(self) -> str:
        if self.strings is not None:
            i = self.u32()
            return self.strings[i] if i < len(self.strings) else str(i)
        return self.cstr()

    def kv(self, depth: int = 0) -> dict:
        if depth > 32:
            raise ValueError("çok derin")
        out: dict = {}
        while True:
            t = self.u8()
            if t in (_T_END, _T_END2):
                return out
            k = self.key()
            if t == _T_NESTED:
                out[k] = self.kv(depth + 1)
            elif t == _T_STRING:
                out[k] = self.cstr()
            elif t in (_T_INT32, _T_PTR, _T_COLOR):
                out[k] = struct.unpack_from("<i", self.b, self.p)[0]
                self.p += 4
            elif t == _T_FLOAT:
                out[k] = struct.unpack_from("<f", self.b, self.p)[0]
                self.p += 4
            elif t in (_T_UINT64, _T_INT64):
                out[k] = struct.unpack_from("<Q" if t == _T_UINT64 else "<q", self.b, self.p)[0]
                self.p += 8
            elif t == _T_WSTRING:
                end = self.p
                while self.b[end:end + 2] != b"\x00\x00":
                    end += 2
                out[k] = self.b[self.p:end].decode("utf-16-le", errors="replace")
                self.p = end + 2
            else:
                raise ValueError(f"bilinmeyen tür {t}")


def _ci(d: dict, key: str):
    if not isinstance(d, dict):
        return None
    for k, v in d.items():
        if k.lower() == key:
            return v
    return None


def read_app_names(path: str | os.PathLike, wanted: set[str] | None = None,
                   max_bytes: int = 1024 * 1024 * 1024) -> dict[str, str]:
    """appinfo.vdf içinden {appid: ad} döndürür. wanted verilirse yalnızca o kimlikler aranır."""
    names: dict[str, str] = {}
    want = {int(x) for x in wanted if str(x).isdigit()} if wanted is not None else None
    if want is not None and not want:
        return names
    try:
        size = os.path.getsize(path)
        if size > max_bytes:
            return names
        with open(path, "rb") as fh:  # salt okunur
            head = fh.read(8)
            if len(head) < 8:
                return names
            magic, _universe = struct.unpack("<II", head)
            if magic not in (MAGIC_V27, MAGIC_V28, MAGIC_V29):
                return names
            strings: list[str] | None = None
            if magic == MAGIC_V29:
                (table_off,) = struct.unpack("<q", fh.read(8))
                here = fh.tell()
                if not 0 < table_off <= size:
                    return names
                fh.seek(table_off)
                raw = fh.read(size - table_off)
                (count,) = struct.unpack_from("<I", raw, 0)
                parts = raw[4:].split(b"\x00")
                strings = [p.decode("utf-8", errors="replace") for p in parts[:count]]
                fh.seek(here)
            skip = 40 if magic == MAGIC_V27 else 60  # durum/zaman/belirteç/sha1/değişiklik(/ikili sha1)
            while True:
                hdr = fh.read(8)
                if len(hdr) < 8:
                    break
                appid, entry_size = struct.unpack("<II", hdr)
                if appid == 0:
                    break
                if want is not None and appid not in want:
                    fh.seek(entry_size, os.SEEK_CUR)
                    continue
                data = fh.read(entry_size)
                if len(data) < entry_size:
                    break
                try:
                    r = _Reader(data[skip:], strings)
                    root = r.kv()
                except (ValueError, IndexError, struct.error):
                    continue
                info = _ci(root, "appinfo") or root
                common = _ci(info, "common") or {}
                name = _ci(common, "name")
                if isinstance(name, str) and name.strip():
                    names[str(appid)] = name.strip()
                if want is not None:
                    want.discard(appid)
                    if not want:
                        break
    except (OSError, struct.error, ValueError):
        pass
    return names
