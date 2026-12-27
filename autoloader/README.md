# PS5 HEN Loader — Offline-Autoloader (14.00 / 14.10)

Der **PS5 HEN Loader** ist eine Homescreen-App für die PS5, die unseren
14.10-Jailbreak komplett **offline** startet: kein PC, kein DNS-Server, kein
lokaler Host.

- Exploit-Kette, elfldr/socksrv und Payloads stecken im Installer bzw. unter
  `/data` und werden über den AppCache der PS5 geladen.
- Nach dem Jailbreak wählt man im HEN-Menü:
  - **nexHEN + ShadowMountPlus**
  - **AniketosHEN + ShadowMountPlus**
  - **kstuff + Payload Manager + ShadowMount** (ohne HEN; Payload-Manager-Web-UI
    danach auf `http://<PS5-IP>:8084/`)
- Alle Ketten laden zuerst **kstuff-ng-fastrace**, warten **20 s**, laden die
  Auswahl, warten **5 s** und laden dann **ShadowMountPlus 1.17beta13b**.

## Payload-Ketten

| Auswahl | Reihenfolge |
|---|---|
| **nexHEN v1.50** | kstuff → `!20000` → nexHEN-PS5.elf → `!5000` → shadowmountplus.elf |
| **AniketosHEN** | kstuff → `!20000` → aniketos-daemon.elf → `!10000` → aniketos-util.elf → `!5000` → shadowmountplus.elf |
| **Ohne HEN** | kstuff → `!20000` → pldmgr_v0.6.6.elf → `!5000` → shadowmountplus.elf |

## Auswahl ohne Dateischreiben

Der Installer legt drei vorkonfigurierte Autoloader-ELFs an:

| Karte | ELF | Config |
|---|---|---|
| nexHEN | `/data/hen_autoloader/autoload_nexhen.elf` | `/data/ps5_autoloader_webkit/autoload.txt` |
| AniketosHEN | `/data/hen_autoloader/autoload_aniketos.elf` | `/data/ps5_autoloader_anikk/autoload.txt` |
| Ohne HEN | `/data/hen_autoloader/autoload_pldmgr.elf` | `/data/ps5_autoloader_pldmg/autoload.txt` |

`autoload_aniketos.elf` (`anikk`) und `autoload_pldmgr.elf` (`pldmg`) sind
Kopien des eingebetteten `ps5-unified-autoloader`-ELFs mit gleichlangem
Byte-Patch der Entry-Point-ID `webkit` und angepasstem Fallback-Pfad
(`<tag>/autoload.txt`). Jede Karte lädt so deterministisch ihre eigene Config.

## Installation

**Automatisch:** Jeder Jailbreak über `host.py` schickt nach der Payload-Kette
`artifacts/autoloader/ps5-hen-loader.elf` an die PS5. Der Installer schreibt
alle Dateien nach `/data`, cached die App und installiert **PS5 HEN Loader**
(`HENA00001`). Danach PS5 einmal neu starten und die App vom Homescreen
starten.

**Manuell:** Installer-ELF über TCP 9021 senden:

```sh
python3 push_payload.py 192.168.0.31 ps5-hen-loader.elf 30
```

## Dateien unter `/data`

```text
/data/hen_autoloader/autoload_nexhen.elf
/data/hen_autoloader/autoload_aniketos.elf
/data/hen_autoloader/autoload_pldmgr.elf
/data/hen_autoloader/kstuff-ng-fastrace.elf
/data/hen_autoloader/nexHEN-PS5.elf
/data/hen_autoloader/shadowmountplus.elf
/data/hen_autoloader/aniketos-daemon.elf
/data/hen_autoloader/aniketos-util.elf
/data/hen_autoloader/pldmgr_v0.6.6.elf
/data/ps5_autoloader_webkit/autoload.txt
/data/ps5_autoloader/autoload.txt
/data/ps5_autoloader_anikk/autoload.txt
/data/ps5_autoloader_pldmg/autoload.txt
/data/anikk/autoload.txt
/data/pldmg/autoload.txt
```

## Build

GitHub Actions (`.github/workflows/autoloader.yml`) baut bei jedem Push auf
`autoloader/**` (oder relevante `artifacts/`) den Installer im
PS5-Payload-SDK-Image und veröffentlicht ihn als Release-Asset
**`ps5-hen-loader.elf`** (aktuell Tag `hen-autoloader-v1.0.3`) sowie als
Artifact `ps5-hen-loader-installer`.

Lokal mit Docker:

```sh
docker build -t ps5-hen-autoloader-sdk \
  -f autoloader/remote_loader/Dockerfile.sdk autoloader/remote_loader
docker run --rm -u "$(id -u):$(id -g)" -e BUILD_TYPE=stable \
  -v "$PWD":/src -w /src/autoloader \
  ps5-hen-autoloader-sdk make clean all
```

## 14.10-Kette

Die Exploit-Dateien werden aus `document/en/ps5/src` übernommen
(`tools/build_page.py` prüft per Assertion):

- unverändert: `core.js`, `firmware/**`, `native/{rop,call,arena}.js`,
  `userland.js`, `poc/probe757_payload.elf`
- nur Query-Strings entfernt (AppCache): `native/boot.js`,
  `poc/payload.probe757.js`, `poc/payload.probe1410.js`
- nur Heap-Sanity-Bounds erweitert: `webkit/arw.js` (`0x1002000000` bzw.
  `0x1003000000` → `0x1080000000`) — im Homescreen-Browser liegt der
  WebContent-Heap wenige MB höher als in User's Guide; die Exploit-Logik
  bleibt unverändert.

## Struktur & Credits

```text
autoloader/
  src/, include/          Installer (schreibt Blobs/Configs, HTTP/AppCache/Install)
  frontend/ps5hen/        Offline-Seite (index.html + main.js, HEN-Menü)
  tools/                  build_page.py, gen_embedded_blobs.py, gen_file_registry.py
  payloads/autoload.elf   ps5-unified-autoloader + Payload Manager v0.6.6 (GPL-3.0)
  remote_loader/          Installer-Helfer (GPL-3.0) + SDK-Dockerfile
```

- Autoloader-Verpackung basiert auf
  [itsPLK/ps5-webkit-autoloader](https://github.com/itsPLK/ps5-webkit-autoloader)
  und [eymenhuda/elnino-autoloader](https://github.com/eymenhuda/elnino-autoloader).
- `ps5-unified-autoloader` mit Payload Manager v0.6.6 (GPL-3.0).
- Lizenz: GPL-3.0 (`autoloader/LICENSE`, `autoloader/remote_loader/LICENSE`).
