# PS5 HEN Launcher (14.00 / 14.10)

Lokales Jailbreak- und HEN-Tool für die PS5 auf Firmware **14.00 / 14.10**.
Es jailbreakt die Konsole über den **User's Guide**, lädt die HEN-Payloads
und installiert dabei automatisch den **PS5 HEN Loader** — eine
Homescreen-App, die den Jailbreak danach **ohne PC, DNS oder lokalen Host**
startet.

## Was wir machen

1. **Jailbreak über User's Guide:** `host.py` liefert per lokalem DNS/HTTPS
   die Exploit-Seite. Der WebKit-Exploit (Galberik-Basis-Chain) verschafft
   Kernel-Speicherzugriff und root und startet **elfldr/socksrv** auf TCP 9021.
2. **HEN-Kette laden:** Der Host schickt über TCP 9021:
   **kstuff-ng-fastrace → 20 s warten → Auswahl (nexHEN, AniketosHEN oder
   Payload Manager) → 5 s warten → ShadowMountPlus 1.17beta13b**.
3. **PS5 HEN Loader mitinstallieren:** Direkt nach der HEN-Kette schickt
   `host.py` automatisch `artifacts/autoloader/ps5-hen-loader.elf`. Der
   Installer schreibt alle Payloads/Configs nach `/data`, cached die
   Offline-Seite per AppCache und installiert die Homescreen-App
   **PS5 HEN Loader** (`HENA00001`).
4. **Danach ohne Host:** PS5 einmal neu starten → Homescreen-App
   **PS5 HEN Loader** öffnen → **Jailbreak** drücken → HEN auswählen.
   Die App kann **nexHEN + ShadowMountPlus** oder **AniketosHEN +
   ShadowMountPlus** auswählen und lädt die Payload-Kette komplett offline.

## HEN-Auswahl und Reihenfolge

| HEN | Payload-Kette |
|---|---|
| **nexHEN v1.50** | kstuff-ng-fastrace → `!20000` → nexHEN-PS5.elf → `!5000` → shadowmountplus.elf |
| **AniketosHEN** | kstuff-ng-fastrace → `!20000` → aniketos-daemon.elf → `!10000` → aniketos-util.elf → `!5000` → shadowmountplus.elf |
| **Ohne HEN: kstuff + Payload Manager** | kstuff-ng-fastrace → `!20000` → pldmgr_v0.6.6.elf → `!5000` → shadowmountplus.elf (Payload-Manager-Web-UI auf Port 8084) |

`!20000` = 20 Sekunden warten, `!5000` = 5 Sekunden warten.

## Voraussetzungen

- PS5 auf **14.00** oder **14.10** (getestet auf 14.10).
- Mac/PC im gleichen LAN mit Python 3.
- Admin-/sudo-Rechte für Port **53 (DNS)** und **443 (HTTPS)**.
- Die PS5 nutzt den Host als DNS-Server.

## Schnellstart (mit Host)

1. Host starten:
   ```sh
   sudo python3 host.py --ps5 192.168.0.31 --ip 192.168.0.17
   ```
   (IPs anpassen; `--dns-port 53 --port 443` sind Standard.)
2. PS5: **Einstellungen → Netzwerk → Internetverbindung → DNS** auf die
   Host-IP stellen.
3. PS5: **Einstellungen → User's Guide** öffnen (Zertifikat ggf. einmal
   akzeptieren) und **Jailbreak** drücken.
4. Im HEN-Menü **nexHEN + ShadowMountPlus**, **kstuff + Payload Manager +
   ShadowMount** (ohne HEN) oder **AniketosHEN + ShadowMountPlus** wählen und
   sofort mit **Circle / PS → Home** zum Home-Screen zurückgehen.
5. Auf dem Home-Screen bleiben, bis die Konsole fertig ist. `host.py` lädt
   die HEN-Kette und installiert danach automatisch den **PS5 HEN Loader**.
6. **PS5 einmal neu starten**, dann **PS5 HEN Loader** vom Homescreen starten
   → **Jailbreak** → HEN wählen. Ab jetzt wird kein PC/DNS mehr benötigt.

Bei jedem weiteren Jailbreak mit `host.py` wird der **PS5 HEN Loader**
automatisch mitinstalliert bzw. aktualisiert.

## Wichtige Hinweise

- Keinen HEN über ein bereits laufendes anderes HEN laden (nexHEN nicht auf
  AniketosHEN und umgekehrt). Bei Konflikt oder Fehlschlag die PS5 komplett
  neu starten.
- Nach der HEN-Auswahl im User's Guide den Guide zügig verlassen; `host.py`
  startet den Push erst, wenn der Guide verlassen wurde.
- BlackBox & Co. liegen als `.exfat` unter `/data/homebrew` und werden von
  ShadowMountPlus gemountet — nicht als ELF in den Payload Manager laden.

## Projektstruktur

```text
host.py                     lokaler HTTPS/DNS-Host, HEN-Push + Autoloader-Installation
document/en/ps5/            User's Guide Seite + 14.00/14.10 Exploit-Kette
artifacts/kstuff/           kstuff-ng-fastrace.elf
artifacts/nexhen/           nexHEN v1.50
artifacts/aniketoshen-1400/ AniketosHEN daemon_1400.elf + util_1400.elf
artifacts/shadowmountplus/  ShadowMountPlus 1.17beta13b
artifacts/payloadmanager/   Payload Manager v0.6.6 (Option ohne HEN, Web-UI Port 8084)
artifacts/autoloader/       ps5-hen-loader.elf (wird nach jedem Jailbreak mitinstalliert)
autoloader/                 Quelle/Build des PS5 HEN Loader (Offline-Autoloader)
scripts/                    fakedns.py + Hilfsskripte
certs/                      selbstsigniertes Zertifikat für manuals.playstation.net
.github/workflows/          GitHub-Actions-Build des PS5 HEN Loader
```

Der **PS5 HEN Loader** ist im Detail in
[`autoloader/README.md`](autoloader/README.md) beschrieben.

## Credits und Lizenz

- WebKit-/Kernel-Kette, HEN-Payloads und Host: dieses Repository
  (Galberik-Basis-Chain von **Andrew-dll** und Mitwirkenden; siehe
  `LICENSE`, MIT).
- Autoloader-Verpackung: basiert auf
  [itsPLK/ps5-webkit-autoloader](https://github.com/itsPLK/ps5-webkit-autoloader)
  und [eymenhuda/elnino-autoloader](https://github.com/eymenhuda/elnino-autoloader)
  (GPL-3.0); siehe `autoloader/LICENSE` und `autoloader/remote_loader/LICENSE`.
- `ps5-unified-autoloader` mit Payload Manager (GPL-3.0) sowie die
  HEN-Projekte kstuff-ng, nexHEN, AniketosHEN, ShadowMountPlus und
  Payload Manager (itsPLK/ps5-payload-manager) — siehe
  jeweilige `README.md`/`SHA256SUMS` in `artifacts/`.
