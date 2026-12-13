"""Derlenmiş tek dosyalık EXE içinde kişisel iz arar; bulursa 1 ile çıkar.

Ham EXE'nin yanı sıra PyInstaller arşivindeki her öğe (sıkıştırılmış DLL'ler, .pyc'ler)
açılarak taranır. Kullanım: python scan_exe.py dist/SistemRaporu.exe
"""
import re
import sys

# Windows konsolu (cp1252) Türkçe karakterleri yazamaz; çıktıyı UTF-8 yap.
sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")

from PyInstaller.archive.readers import CArchiveReader

# Hem ASCII/UTF-8 hem UTF-16LE (Windows dizgileri) aranır.
WORDS = [b"pusat"]
# "Pusat" Malayca/Endonezce "merkez" demektir; Qt'nin saat dilimi adlarında geçer
# ("Waktu Piawai Pusat"). Üçüncü taraf dosyalarda yalnızca yol ya da kullanıcı adı
# biçimindeki eşleşmeler kişisel iz sayılır.
THIRD_PARTY_PERSONAL = re.compile(rb"[\\/]pusat|pusatt", re.I)
# Herhangi bir e-posta adresi; yalnızca uygulamanın kendi dosyalarında aranır
# (Python ve Qt kütüphanelerinde geliştirici adresleri doğal olarak bulunur).
EMAIL = re.compile(rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+")

USER_PATH = re.compile(rb"[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}([A-Za-z0-9._ -]{1,40})", re.I)
ALLOWED_USERS = {"runneradmin", "public", "default", "all users"}
# Not: Üçüncü taraf ikili dosyalarda (ör. Qt DLL'leri) üreticinin kendi derleme makinesinin
# yolları bulunur (C:\\Users\\qt\\...). Bunlar kişisel iz değildir; yalnızca bilgi olarak yazılır.
# "pusat" ve uygulamanın kendi dosyalarındaki kullanıcı yolu / e-posta ise release'i durdurur.


def is_own(name):
    base = name.split("/", 1)[-1]
    return base == "main" or base.startswith(("sysrapor", "assets"))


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
    hits, info, count = [], [], 0
    for name, data in blobs(path):
        count += 1
        own = is_own(name)
        for d in variants(data):
            low = d.lower()
            for w in WORDS:
                i = low.find(w)
                if i >= 0:
                    item = (name, w.decode(), d[max(0, i - 40): i + 60])
                    if own:
                        hits.append(item)
                    else:
                        m = THIRD_PARTY_PERSONAL.search(d)
                        if m:
                            hits.append((name, w.decode(), d[max(0, m.start() - 40): m.end() + 60]))
                        else:
                            info.append(item)
            if own:
                for m in EMAIL.finditer(d):
                    hits.append((name, "e-posta", d[max(0, m.start() - 20): m.end() + 20]))
            for m in USER_PATH.finditer(d):
                user = m.group(1).decode("latin-1").strip().lower()
                if user not in ALLOWED_USERS:
                    item = (name, "kullanıcı yolu", d[max(0, m.start() - 20): m.end() + 40])
                    (hits if own or "pusat" in user else info).append(item)

    def report(items, label):
        seen = set()
        for name, kind, ctx in items:
            if (name, kind) in seen:
                continue
            seen.add((name, kind))
            print(f"{label} [{kind}] {name}: {ctx!r}")
        return len(seen)

    n_info = report(info, "BİLGİ (üçüncü taraf, sorun değil)")
    n_hits = report(hits, "BULUNDU")
    if n_hits:
        print(f"{n_hits} kişisel iz eşleşmesi bulundu; release durduruldu.")
        return 1
    print(f"Kişisel iz bulunmadı ({count} öğe tarandı, {n_info} üçüncü taraf bilgi notu).")
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
