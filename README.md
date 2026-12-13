# Session Ledger

**Sistem Günlük Raporu**: Windows için çevrimdışı, salt okunur oturum raporlayıcı.

Session Ledger, bilgisayardaki uygulama başlatıcılarının kendi yerel günlük (log) dosyalarını okur.
Bu kayıtlardan oturumların açılış, kapanış ve sürelerini çıkarır, tek tıkla e-postaya yapıştırılabilecek
sade bir rapor üretir. Arka planda çalışmaz, servis kurmaz, internete bağlanmaz. Yalnızca siz açtığınızda
bir kez tarar.

![Oturumlar](docs/ekran_oturumlar.png)

> Ekran görüntüleri `tests/fake_env.py` ile üretilmiş **sahte verilerle** alınmıştır.

[English summary below](#english)

---

## Özellikler

- **Zaman aralıkları:** Son 24 Saat, Son 72 Saat, Son 1 Hafta, Son 1 Ay, Son 1 Yıl, Tümü.
- **Özet kartları:** Toplam süre, oturum sayısı, en çok kullanılan uygulama ve en uzun oturum.
- **Oturumlar:** Sıralanabilir, Türkçe karakterlere duyarlı aranabilir tablo (Tarih, Gün, Açılış, Kapanış, Süre, Kaynak, Uygulama).
- **Kırılım:** Kısa aralıklarda günlük, Son 1 Yıl ve Tümü'nde aylık. Gece yarısını aşan oturumlar günlere bölünür.
- **Kaynak ve uygulama özeti:** Toplam süre ve pay çubukları.
- **Metin raporu:** E-posta gövdesine doğrudan yapıştırılabilecek düz metin. **Raporu Kopyala** (Ctrl+Shift+C) ile tek tıkla panoya alınır.
- **Eş zamanlı oturumlar süreyi katlamaz:** Aynı anda açık olan kayıtlar (ör. bir mağaza istemcisi ile ayrı bir başlatıcının aynı oyun için tuttuğu kayıtlar) tek kullanım aralığına birleştirilir. Toplamlar bu birleşik aralıklardan hesaplanır.
- **Kalıcı yerel arşiv:** Platform günlükleri zamanla silinse bile önceki taramalarda bulunan oturumlar SQLite arşivinde korunur.
- **Arayüz:** Açık ve koyu tema, Windows 11 tarzı nötr arayüz. Pencere başlığı ve sekme adları tamamen tekniktir.

| | |
|---|---|
| ![Günlük kırılım](docs/ekran_gunluk.png) | ![Özet (koyu tema)](docs/ekran_ozet_koyu.png) |

## Desteklenen kaynaklar

| Kaynak | Okunan yerel dosyalar | Not |
|---|---|---|
| Steam | `<Steam>\logs\gameprocess_log*.txt`. Adlar `appmanifest_*.acf` ve `appcache\appinfo.vdf` dosyalarından okunur. | Eski ve yeni satır biçimleri desteklenir. Kaldırılmış uygulamaların adları yerel önbellekten çözülür. |
| Riot Games: VALORANT | `%LOCALAPPDATA%\VALORANT\Saved\Logs\ShooterGame*.log` | Açılış ve kapanış satırları kullanılır. Bu satırlar yoksa dosya zamanlarına bakılır. |
| Riot Games: League of Legends | `<kurulum>\Logs\GameLogs\*\*_r3dlog.txt` | Kurulum yolu Riot'un metadata dosyasından okunur. |
| Rockstar Games Launcher | `Belgeler\Rockstar Games\Launcher\launcher*.log*` (OneDrive yönlendirmesi dahil) | Steam ile çakışan kayıtlar çifte sayılmaz. |
| Minecraft / TLauncher | `.minecraft`, özel `gameDir` yolları, TLauncher `minecraft.gamedir`, `logs` ve `versions\*\logs` | `latest.log` ve `.log.gz` arşivleri okunur. TLauncher izleri ayrıca sınıflandırılır. |
| Epic Games Launcher | `%LOCALAPPDATA%\EpicGamesLauncher\Saved\Logs\EpicGamesLauncher*.log` | `Started/Stopped tracking playtime` satırları kullanılır. Adlar `Manifests\*.item` dosyalarından okunur. |
| EA app | `%LOCALAPPDATA%\Electronic Arts\EA Desktop\Logs\EADesktop*.log`, `%ProgramData%\EA Desktop\Logs` | Oturum `exePath` satırıyla başlar, `Game process exit code` satırıyla biter. |
| Ubisoft Connect | `<kurulum>\logs\launcher_log.txt` | Deneysel. İstemci bu günlüğü her açılışta yeniden yazdığı için geçmişi kısadır. Arşiv bunu telafi eder. |

**Desteklenmeyenler:** GOG Galaxy, Battle.net ve Xbox / Microsoft Store. Bunların yerel günlüklerinde oturum
açılış ve kapanışını güvenilir biçimde veren, belgelenmiş satırlar bulunamadı. Tahmine dayalı bir ayrıştırıcı
yanlış süreler üreteceği için eklenmedi. Örnek günlük satırlarıyla katkıya açıktır.

**Bilinen sınırlar:**
- Veri, yerel günlüklerde bulunan ve arşive kaydedilen kayıtlarla sınırlıdır. Günlükleri silinmiş eski dönemler eksik olabilir.
- Günlük biçimleri istemci güncellemeleriyle değişebilir. Tanınmayan satırlar sessizce atlanır.
- Kapanışı günlükte bulunmayan oturumlar *tahmini* olarak işaretlenir: tabloda `~`, metin raporda `*` ile gösterilir.

## Gizlilik ve güvenlik ilkeleri

| Konu | Davranış |
|---|---|
| Ağ | Hiç bağlantı açılmaz. `QtNetwork` pakete dahil edilmez. |
| Dosyalar | Günlükler salt okunur açılır (`rb`). Okunamayan dosya atlanır. Yalnızca sabit (yerel) diskler taranır. |
| Yazma | Uygulamanın yazdığı tek dosya kendi arşivi `sistem_raporu.db`'dir (aşağıya bakın). |
| Kayıt defteri | Yalnızca `KEY_READ` ile okunur. Hiçbir değer yazılmaz, `QSettings` kullanılmaz. |
| Yetki | `asInvoker`: yönetici izni istemez. |
| Telemetri | Yoktur. |

**Arşivin yeri:** Arşiv önce exe'nin yanındaki `sistem_raporu.db` dosyasına yazılır. O klasöre yazılamıyorsa
`%LOCALAPPDATA%\SistemRaporu\sistem_raporu.db` kullanılır. Bu dosya kişisel kullanım verisi içerir ve
`.gitignore` tarafından hariç tutulur. Depoya yüklemeyin.

## Hazır EXE'yi indirme

Derlemekle uğraşmak istemiyorsanız [Releases](https://github.com/Pusatt/Session-Ledger/releases/latest) sayfasından
tek dosyalık `SistemRaporu.exe`'yi indirip doğrudan çalıştırabilirsiniz; Python gerekmez. Bu dosya GitHub Actions
üzerinde kaynak koddan otomatik derlenir (`.github/workflows/release.yml`). İndirdiğiniz dosyayı yanındaki
SHA256 özetiyle doğrulayabilirsiniz: `Get-FileHash SistemRaporu.exe`. İmzasız olduğu için bazı antivirüs
programları yanlış pozitif uyarı verebilir; bu durumda klasör sürümünü aşağıdaki gibi kendiniz derleyebilirsiniz.

**Yeni sürüm yayımlamak (geliştiriciler için):** `sysrapor/__init__.py` ve `version_info.txt` içindeki sürümü
artırın. Sonra ya GitHub'da **Actions > release > Run workflow** ile iş akışını başlatın (tag'i sürümden kendisi
oluşturur) ya da aynı sürümle bir tag pushlayın (`git tag v1.2.0 && git push origin v1.2.0`). İş akışı testleri
çalıştırır, EXE'yi derler, içinde kişisel iz taraması yapar ve release'i oluşturur.

## Kurulum ve çalıştırma (kaynaktan)

Python 3.10 veya üstü gerekir (3.12 önerilir).

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest -q tests
python main.py
```

## EXE derleme

Betikler her adımı numaralı olarak yazar ve kullanılan Python sürümünü gösterir. Bir adım başarısız olursa
hangi adımda durduğunu belirtir. Testler yalnızca kontrol amaçlıdır, derlemeyi durdurmaz.

| Amaç | Komut | Çıktı |
|---|---|---|
| Klasör sürümü (önerilen) | `build_pyinstaller.bat` | `dist\SistemRaporu\SistemRaporu.exe` (+ `_internal`) |
| Tek dosya, başka bilgisayara göndermek için | `build_tek_dosya.bat` | `dist\SistemRaporu.exe` |
| Nuitka (yerel C derlemesi, VS Build Tools gerekir) | `build_nuitka.bat [onefile]` | `dist_nuitka\...\SistemRaporu.exe` |

Ek parametreler: `onefile`, `notest`, `nopause`.

**Paketleme ayarları** (`SistemRaporu.spec`, `version_info.txt` ve `main.py` içindeki `# nuitka-project:` satırları):
- UPX kapalıdır.
- Konsol penceresi açılmaz.
- `asInvoker` kullanılır, yönetici izni istenmez.
- Sürüm bilgisi ve simge eklenir.
- Kullanılmayan Qt modülleri pakete alınmaz.

**Antivirüs uyarılarını azaltmak için:**
- UPX kullanmayın.
- Mümkünse klasör sürümünü tercih edin. Tek dosya her açılışta kendini geçici klasöre açar, bu yüzden ilk açılışı birkaç saniye sürebilir ve uyarı alma olasılığı biraz daha yüksektir.
- Temiz bir sanal ortamda derleyin.
- İsterseniz exe'yi imzalayın (`signtool sign /fd SHA256 /tr <zaman damgası sunucusu> /td SHA256 /a SistemRaporu.exe`).
- Yanlış pozitifleri Microsoft Security Intelligence üzerinden bildirebilirsiniz.

## Testler

```bat
python -m pytest -q tests
```

Testler gerçek kullanıcı verisine dokunmaz. Ayrıştırıcılar örnek günlük satırlarıyla doğrulanır. Tam tarama ise
geçici klasörde kurulan sahte bir kullanıcı ortamında (`tests/fake_env.py`) çalışır. Bu sırada kayıt defteri,
disk taraması ve kullanıcı klasörleri sahtelenir. GitHub Actions iş akışı (`.github/workflows/tests.yml`)
testleri her gönderimde Windows üzerinde çalıştırır.

## Proje yapısı

```
main.py                     Giriş noktası (Nuitka ayarları dahil)
sysrapor/
  collectors/               Kaynak ayrıştırıcıları (her biri salt okunur)
    proc_log.py             Steam
    client_logs.py          Riot Games
    launcher_log.py         Rockstar Games Launcher
    java_client.py          Minecraft / TLauncher
    store_logs.py           Epic Games, EA app, Ubisoft Connect
  appcache.py               Steam appinfo.vdf (ikili) okuyucu
  vdf.py                    VDF/ACF metin ayrıştırıcı
  winenv.py                 Kayıt defteri (okuma), sabit diskler, Belgeler klasörleri
  fileio.py                 Güvenli, salt okunur dosya erişimi
  models.py                 Oturum modeli, birleştirme, eş zamanlı oturum indirgeme
  scanner.py                Tarama ve temizleme
  archive.py                SQLite arşivi
  report.py                 Rapor hesaplama ve düz metin çıktı
  ui/                       PySide6 arayüzü
tests/                      Birim ve uçtan uca testler (sahte verilerle)
assets/app.ico              Simge
docs/                       Ekran görüntüleri (sahte veri)
requirements*.txt           Çalışma zamanı / geliştirme / paketleme bağımlılıkları
SistemRaporu.spec           PyInstaller yapılandırması
version_info.txt            Windows sürüm bilgisi
build_*.bat                 Derleme betikleri
```

## Katkı

Yeni bir kaynak eklemek için `sysrapor/collectors/` altına bir modül yazın. Modül `collect() -> (list[Session], dosya_sayısı)`
döndürmeli ve yalnızca okuma yapmalıdır. Modülü `scanner.py` içine ekleyin. Gerçek satır biçimine dayanan, ama
kişisel veri içermeyen örnek satırlarla test yazın. Arayüz metinleri nötr ve teknik kalmalıdır.

## Lisans

[MIT](LICENSE)

---

## English

**Session Ledger** is an offline, read-only session reporter for Windows. Each time you open it, it scans the
local log files that launchers already write and extracts session start time, end time and duration. Supported
launchers are Steam, Riot (VALORANT and League of Legends), Rockstar Games Launcher, Minecraft/TLauncher,
Epic Games Launcher, EA app and Ubisoft Connect (experimental). Results go into a local SQLite archive, so history
survives log rotation. The app produces a plain-text report you can paste straight into an email.

- **What it does not do:** It never runs in the background, makes network connections, writes to the registry or asks for admin rights. The only file it writes is its own archive (`sistem_raporu.db`, next to the exe or in `%LOCALAPPDATA%\SistemRaporu`).
- **Concurrent sessions:** Records that are open at the same time are merged into one interval, so totals are never double counted.
- **Not supported:** GOG Galaxy, Battle.net and Xbox/Microsoft Store, because no reliable session start/stop lines were found in their local logs.
- **Download:** grab the single-file `SistemRaporu.exe` from [Releases](https://github.com/Pusatt/Session-Ledger/releases/latest). It is built from source by GitHub Actions; verify it with the SHA256 hash shown in the release notes.
- **Run from source:** `pip install -r requirements-dev.txt && python main.py`
- **Build an exe:** `build_pyinstaller.bat` (folder build) or `build_tek_dosya.bat` (single file). Both build without UPX.
- **Tests:** `python -m pytest -q tests`. They only use synthetic data.
- **License:** MIT. The UI is in Turkish.
