"""Derlenmiş tek dosyalık EXE içinde kişisel iz arar; bulursa 1 ile çıkar.

Ham EXE'nin yanı sıra PyInstaller arşivindeki her öğe (sıkıştırılmış DLL'ler, .pyc'ler)
açılarak taranır. Kullanım: python scan_exe.py dist/SistemRaporu.exe
"""
import re
import sys

from PyInstaller.archive.readers import CArchiveReader

# Hem ASCII/UTF-8 hem UTF-16LE (Windows dizgileri) aranır.
WORDS = [b"pusat"]
# Herhangi bir e-posta adresi; yalnızca uygulamanın kendi dosyalarında aranır
# (Python ve Qt kütüphanelerinde geliştirici adresleri doğal olarak bulunur).
EMAIL = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+")


def is_own(name):
    base = name.split("/", 1)[-1]
    return base == "main" or base.startswith(("sysrapor", "assets"))
USER_PATH = re.compile(rb"[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}([A-Za-z0-9._ -]{1,40})", re.I)
ALLOWED_USERS = {"runneradmin", "public", "default", "all users"}


def blobs(path):
    with open(path, "rb") as f:
        yield "<exe>", f.read()
    arc = CArchiveReader(path)
    for name, entry in arc.toc.items():
        if entry[-1] == "z":  # gömülü PYZ arşivi
            pyz = arc.open_embedded_archive(name)
            for mod in pyz.toc:
                data = pyz.extract(mod, raw=True)
                if data:
                    yield f"{name}/{mod}", data
        else:
            yield name, arc.extract(name)


def variants(data):
    yield data
    yield data.replace(b"\x00", b"")  # kaba UTF-16LE -> ASCII


def main(path):
    hits, count = [], 0
    for name, data in blobs(path):
        count += 1
        for d in variants(data):
            low = d.lower()
            for w in WORDS:
                i = low.find(w)
                if i >= 0:
                    hits.append((name, w.decode(), d[max(0, i - 40): i + 60]))
            if is_own(name):
                for m in EMAIL.finditer(d):
                    hits.append((name, "e-posta", d[max(0, m.start() - 20): m.end() + 20]))
            for m in USER_PATH.finditer(d):
                user = m.group(1).decode("latin-1").strip().lower()
                if user not in ALLOWED_USERS:
                    hits.append((name, "kullanıcı yolu", d[max(0, m.start() - 20): m.end() + 40]))
    seen = set()
    for name, kind, ctx in hits:
        key = (name, kind)
        if key in seen:
            continue
        seen.add(key)
        print(f"BULUNDU [{kind}] {name}: {ctx!r}")
    if hits:
        print(f"{len(seen)} kişisel iz eşleşmesi bulundu; release durduruldu.")
        return 1
    print(f"Kişisel iz bulunmadı ({count} öğe tarandı).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
