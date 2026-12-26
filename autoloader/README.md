# PS5 HEN Loader — Offline Autoloader für PS5 14.00 / 14.10

Der **PS5 HEN Loader** macht aus unserem funktionierenden 14.10-Jailbreak eine
eigenständige **Homescreen-App** auf der PS5. Nach der Installation braucht man
**keinen PC, keinen DNS-Server und keinen lokalen Host** mehr: App starten,
Jailbreak drücken, HEN auswählen — fertig.

Entwickelt in unserem Fork [`marion909/PS5-HEN-Launcher`](https://github.com/marion909/PS5-HEN-Launcher).
Die 14.10-Exploit-Kette bleibt dabei **1:1 unverändert** (siehe unten).

---

## Features

- **Offline-Betrieb:** Exploit, elfldr/socksrv, Autoloader und alle HEN-Payloads
  werden vom Installer ELF eingebettet und über den WebKit-AppCache der PS5
  bereitgestellt.
- **Unveränderte 14.10-Kette:** `core.js`, `arw.js`, `boot.js`, `rop.js`,
  `call.js`, `arena.js`, `userland.js`, Offsets/Calibration und
  `payload.probe1410.js` werden direkt aus `document/en/ps5/src` übernommen.
- **Beide HENs auswählbar:** Im HEN-Menü der App stehen
  **nexHEN + ShadowMountPlus** und **AniketosHEN + ShadowMountPlus** zur
  Auswahl — ohne Dateischreiben nach dem Exploit.
- **Gleiche Payload-Reihenfolge für beide HENs:**
  **kstuff-ng-fastrace zuerst**, dann **20 s warten**, dann der gewählte HEN,
  dann **5 s warten**, dann **ShadowMountPlus 1.17beta13b**.
- **Kein Konflikt mit anderen Autoloadern:** eigene App-ID `HENA00001`,
  eigener Port `18184`, eigener Prozessname `hena.elf`.
- **Build über GitHub Actions:** Jeder Push baut den Installer automatisch im
  PS5-Payload-SDK-Docker-Image.

---

## Payload-Kette

### nexHEN (Standard / empfohlen)

```text
kstuff-ng-fastrace.elf
!20000                  (20 Sekunden warten)
nexHEN-PS5.elf          (v1.50)
!5000                   (5 Sekunden warten)
shadowmountplus.elf     (1.17beta13b)
```

### AniketosHEN (alternativ)

```text
kstuff-ng-fastrace.elf
!20000                  (20 Sekunden warten)
aniketos-daemon.elf     (daemon_1400.elf)
!10000                  (10 Sekunden für Toolbox/ShellUI-Start)
aniketos-util.elf       (util_1400.elf)
!5000                   (5 Sekunden warten)
shadowmountplus.elf     (1.17beta13b)
```

---

## HEN-Auswahl im Autoloader

Nach erfolgreichem Jailbreak zeigt die Seite zwei Karten:

- **nexHEN + ShadowMountPlus**
- **AniketosHEN + ShadowMountPlus**

Die Auswahl funktioniert über **zwei vorkonfigurierte Autoloader-ELFs**, die der
Installer nach `/data/hen_autoloader/` schreibt:

| Karte | Autoloader-ELF | Config |
|---|---|---|
| nexHEN | `autoload_nexhen.elf` | `/data/ps5_autoloader_webkit/autoload.txt` (Fallback `/data/ps5_autoloader/autoload.txt`) |
| AniketosHEN | `autoload_aniketos.elf` | `/data/ps5_autoloader_anikk/autoload.txt` (Fallback `/data/anikk/autoload.txt`) |

`autoload_aniketos.elf` ist eine Kopie des eingebetteten
`ps5-unified-autoloader`-ELFs, bei der die Entry-Point-ID `webkit` per
gleichlangem Byte-Patch auf `anikk` und der generische Fallback-Pfad auf
`anikk/autoload.txt` geändert wurde. Dadurch lädt jede Karte **deterministisch**
ihre eigene Config — es sind keine Schreibzugriffe aus dem Browser nach dem
Exploit nötig.

Der Autoloader schickt die PS5 anschließend automatisch auf den Home-Screen
und streamt die Payloads aus der gewählten Config über `127.0.0.1:9021`
(elfldr/socksrv).

---

## Was der Installer auf die PS5 schreibt

Beim Start des Installers werden alle Dateien nach `/data` geschrieben:

```text
/data/hen_autoloader/autoload_nexhen.elf     Unified-Autoloader (nexHEN-Config)
/data/hen_autoloader/autoload_aniketos.elf   Unified-Autoloader (anikk-Config)
/data/hen_autoloader/kstuff-ng-fastrace.elf
/data/hen_autoloader/nexHEN-PS5.elf
/data/hen_autoloader/shadowmountplus.elf
/data/hen_autoloader/aniketos-daemon.elf
/data/hen_autoloader/aniketos-util.elf
/data/ps5_autoloader_webkit/autoload.txt    nexHEN-Kette
/data/ps5_autoloader/autoload.txt           nexHEN-Kette (generischer Fallback)
/data/ps5_autoloader_anikk/autoload.txt     AniketosHEN-Kette
/data/anikk/autoload.txt                    AniketosHEN-Kette (generischer Fallback)
```

Die Payload-ELFs sind im Installer per Raw-DEFLATE komprimiert (~21 MB
eingebettet, ~54 MB unkomprimiert) und werden mit dem vendored `puff`-Inflater
entpackt. Der Installer selbst ist ca. 22 MB groß und wird wie jeder andere
Payload über TCP `9021` (elfldr/socksrv) geladen.

---

## Installation auf der PS5

1. **PS5 mit dem bisherigen Host jailbreaken** (14.10, `host.py --ps5 <PS5-IP>`).
2. Installer-ELF an die PS5 senden:
   ```sh
   python3 push_payload.py 192.168.0.31 ps5-hen-loader.elf 30
   ```
   (oder über Payload Manager/elfldr auf Port `9021`).
3. Der Installer schreibt die Dateien nach `/data`, öffnet den Browser auf
   `http://127.0.0.1:18184/`, cached die App per AppCache, installiert
   **PS5 HEN Loader** auf dem Homescreen und beendet sich.
4. **PS5 einmal neu starten.**
5. **PS5 HEN Loader** vom Homescreen starten → **Jailbreak** drücken → warten,
   bis das HEN-Menü erscheint → **nexHEN + ShadowMountPlus** oder
   **AniketosHEN + ShadowMountPlus** wählen.
6. Auf dem Home-Screen bleiben, bis die Kette durchgelaufen ist
   (kstuff → 20 s → HEN → 5 s → ShadowMountPlus).

> **Hinweis:** Nach einem fehlgeschlagenen Exploit die PS5 komplett neu
> starten. Niemals nexHEN auf ein laufendes AniketosHEN laden (oder umgekehrt)
> — für einen sauberen Wechsel die PS5 neu starten.

---

## Firmware-Support

- **PS5 14.10** — primäre, getestete Kette (`payload.probe1410.js`).
- **PS5 14.00** — im gleichen Autoloader enthalten (`payload.probe757.js`,
  gleiche HEN-Kette).
- Andere Firmware-Versionen werden vom Installer/Pointer abgelehnt.

---

## Build

### GitHub Actions (empfohlen, kein lokales Docker nötig)

Der Workflow [`.github/workflows/autoloader.yml`](../.github/workflows/autoloader.yml)
baut bei jedem Push auf `autoloader/**` (oder manuell per *workflow_dispatch*):

- Artifact **`ps5-hen-loader-installer`** → `installer.elf`
- Release-Asset **`ps5-hen-loader.elf`** unter Tag `hen-autoloader-v1.0.2`

### Lokal mit Docker

```sh
docker build -t ps5-hen-autoloader-sdk \
  -f autoloader/remote_loader/Dockerfile.sdk autoloader/remote_loader

docker run --rm -u "$(id -u):$(id -g)" -e BUILD_TYPE=stable \
  -v "$PWD":/src -w /src/autoloader \
  ps5-hen-autoloader-sdk make clean all
```

Ergebnis: `autoloader/installer.elf`.

---

## Die 14.10-Kette bleibt unverändert

`tools/build_page.py` kopiert die Exploit-Dateien aus `document/en/ps5/src` und
prüft per Assertion, dass **nur** die unten dokumentierten Query-String- bzw.
Heap-Bound-Anpassungen stattfinden:

| Datei | Änderung |
|---|---|
| `core.js`, `firmware/impl.js`, `firmware/offsets/14.00.js`, `14.10.js`, `firmware/calibration/14.00.js`, `14.10.js`, `native/rop.js`, `call.js`, `arena.js`, `userland.js` | **unverändert** (byte-identisch) |
| `native/boot.js` | nur `?v=${Date.now()}_${attempt}` am dynamischen POC-Script-URL entfernt |
| `poc/payload.probe757.js`, `poc/payload.probe1410.js` | nur `?t=${Date.now()}` am ELF-XHR-URL entfernt |
| `poc/probe757_payload.elf` | **unverändert** |
| `webkit/arw.js` | **nur Heap-Sanity-Bounds** (8 Literale): `0x1002000000`/`0x1003000000` → `0x1080000000`; keine Exploit-Logik geändert |

**Warum die Heap-Bound-Anpassung in `arw.js`?** Die 14.10-Kette prüft, ob
WebContent-fastMalloc-Pointer im Bereich `0x1000000000..0x1002000000` (512 MB)
liegen. Im Homescreen-Browser-App-Prozess liegt der Heap einige MB höher als
in User's Guide (Diagnose v1.0.1: `wrapper=0x100225aae0`,
`table=0x1001db1e60`), weshalb ein gültiger Wrapper-Pointer an der zu engen
512-MB-Grenze scheiterte (`INCONCLUSIVE_THENABLE_WRAPPER_RANGE`). Die
Autoloader-Stage erweitert dieselbe Sanity-Grenze auf die vollen 2 GiB des
fastMalloc-Bereichs (`0x1080000000`, wie im neueren ElNino-`arw.js`). Die
eigentliche Exploit-Kette/Mathematik bleibt unangetastet.

Der Build bricht ab, falls eine Ersetzung nicht exakt einmal vorkommt oder
sich dadurch etwas anderes als der Query-String ändert. Die SHA-256-Werte von
Quelle und gestagter Datei werden bei jedem Build ausgegeben.

`frontend/ps5hen/src/main.js` ist nur die Offline-Oberfläche: gleiche
Ladereihenfolge, gleiche POC-Auswahl für 14.10, HEN-Auswahl führt zum lokalen
Autoloader statt zu `host.py`. Die Host-Telemetrie (`/beacon/*`) ist offline
stummgeschaltet; an der Exploit-Logik ändert sich nichts.

---

## Projektstruktur (`autoloader/`)

```text
autoloader/
  Makefile                     Build-Rezept für den Installer (im SDK-Container)
  include/
    wkali.h                    App-Identität (HENA00001, Port 18184, hena.elf)
    installer_config.h         Name/Config für den nativen Installer
  src/
    main.c                     schreibt Blobs/Configs, startet HTTP-Server + Browser
    http_server.c              serviert AppCache-Dateien, /install, /version, /logs
  frontend/
    ps5hen/                    Offline-Page (index.html, src/main.js, Logo)
    installer-page/            Installer-Seite (AppCache-Download, /install)
    pointer/                   /app/index.html (Firmware-Check + Redirect)
  payloads/
    autoload.elf               ps5-unified-autoloader + Payload Manager v0.6.6 (GPL-3.0)
  tools/
    build_page.py              staged Page + Hash-/Diff-Prüfung der 14.10-Kette
    gen_embedded_blobs.py      komprimierte Blobs + zwei Autoloader-Varianten + Configs
    gen_file_registry.py       C-Dateiregistry + cache.appcache
    gen_version.py             Version + param.json
  remote_loader/               Installer-Helfer (GPL-3.0) + SDK-Dockerfile
  assets/
    param.json.template        PS5-App-Metadaten
    icon0.png                  Homescreen-Icon
  README.md
```

Release-/Build-Dateien (`build/`, `frontend/dist/`, generierte Header/Quellen,
`installer.elf`) sind per `.gitignore` ausgeschlossen.

---

## Troubleshooting

| Problem | Lösung |
|---|---|
| Installer startet nicht / Browser öffnet nicht | PS5 muss im jailbreakten Zustand sein und Port `9021` muss offen sein; Installer erneut senden. |
| „Unsupported firmware“ | Der Loader unterstützt nur 14.00 / 14.10. |
| App nach Install nicht auf dem Homescreen | PS5 einmal komplett neu starten. |
| Jailbreak schlägt fehl | PS5 komplett ausschalten/neu starten und App erneut öffnen; nicht mit halbem HEN-Zustand weiterarbeiten. |
| HEN-Kette bricht ab | PS5 neu starten; prüfen, ob die Dateien unter `/data/hen_autoloader/` vorhanden sind (`/data` per FTP `192.168.0.31:2121`). |
| AniketosHEN startet, Toolbox fehlt | 10 s Wartezeit reicht auf 14.10 normalerweise; bei Bedarf in `tools/gen_embedded_blobs.py` (`ANIKETOS_CONFIG`, `!10000`) erhöhen und neu bauen. |

---

## Credits & Lizenzen

- **14.10-Exploit-Kette, HEN-Payloads, Fork:** `marion909/PS5-HEN-Launcher`
  (Galberik-Basis-Chain von Andrew-dll und Mitwirkenden; siehe Haupt-README).
- **Offline-Installer/AppCache-Verpackung:** abgeleitet von
  [eymenhuda/elnino-autoloader](https://github.com/eymenhuda/elnino-autoloader)
  und [itsPLK/ps5-webkit-autoloader](https://github.com/itsPLK/ps5-webkit-autoloader)
  (GPL-3.0).
- **`payloads/autoload.elf`:** [itsPLK/ps5-unified-autoloader](https://github.com/itsPLK/ps5-unified-autoloader)
  mit Payload Manager v0.6.6 (GPL-3.0), gebündelt wie in eymenhudas Autoloader
  (SHA-256 `33a76cb08647876d16524e0bae8253b90e507b45f159bb41dd7e894885851529`).
- **`remote_loader/`:** native Installer-Helfer aus
  [itsPLK/ps5-webkit-remote-loader](https://github.com/itsPLK/ps5-webkit-remote-loader)
  (GPL-3.0).
- **HEN-Payloads (`artifacts/`):** kstuff-ng-fastrace, nexHEN v1.50,
  ShadowMountPlus 1.17beta13b, AniketosHEN — siehe jeweilige README/SHA256SUMS.
- Der Installer selbst steht unter **GPL-3.0** (`autoloader/LICENSE`).
