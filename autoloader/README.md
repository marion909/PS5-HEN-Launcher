# PS5 HEN Autoloader (offline homescreen app)

Offline WebKit autoloader for **PS5 14.00 / 14.10**, built inside this
`PS5-HEN-Launcher` fork. It turns the working 14.10 exploit chain plus the HEN
payload chain into a homescreen app that needs **no PC, DNS or local host**
after installation.

## Chain (unchanged 14.10 exploit)

The page stages the exploit files from `document/en/ps5/src`:

| File | Treatment |
|---|---|
| `core.js`, `firmware/impl.js`, `firmware/offsets/14.00.js`, `14.10.js`, `calibration/14.00.js`, `14.10.js`, `webkit/arw.js`, `native/rop.js`, `call.js`, `arena.js`, `userland.js` | copied **byte-for-byte unchanged** |
| `native/boot.js` | only the `?v=...` query on the dynamic POC script URL is stripped |
| `poc/payload.probe757.js`, `poc/payload.probe1410.js` | only the `?t=...` query on the embedded elfldr XHR URL is stripped |
| `poc/probe757_payload.elf` | copied unchanged |

`tools/build_page.py` asserts that those query-string strips are the ONLY
differences and prints the source/staged SHA-256 values during every build.
The reason is purely AppCache: cached URLs must match the manifest exactly
(`src/...` instead of `src/...?v=<timestamp>`).

`frontend/ps5hen/src/main.js` is the offline UI wrapper: same loader order,
same 14.10 POC selection, but the HEN chooser hands off to one of two
preconfigured local autoloader ELFs instead of asking `host.py` to push over
the network. Host telemetry (`/beacon/*`) is silenced offline; exploit logic is
not touched and the page needs no post-exploit filesystem writes to select the
HEN.

## HEN payload chain

After the exploit finishes and elfldr/socksrv is listening on
`127.0.0.1:9021`, the two HEN cards in the page navigate to:

```
nexHEN:     http://127.0.0.1:9021/?uri=file:/data/hen_autoloader/autoload_nexhen.elf
AniketosHEN:http://127.0.0.1:9021/?uri=file:/data/hen_autoloader/autoload_aniketos.elf
```

Both are the embedded `ps5-unified-autoloader`, preconfigured for a specific
config directory. The Aniketos copy has the same binary's entry-point id
patched from `webkit` to `anikk` (and its generic fallback path to
`anikk/autoload.txt`), so each card deterministically selects its own chain:

- `autoload_nexhen.elf` reads `/data/ps5_autoloader_webkit/autoload.txt`
  (generic fallback `/data/ps5_autoloader/autoload.txt`) -> **nexHEN**
- `autoload_aniketos.elf` reads `/data/ps5_autoloader_anikk/autoload.txt`
  (generic fallback `/data/anikk/autoload.txt`) -> **AniketosHEN**

The unified autoloader returns the browser to the Home screen, then streams the
payload chain from the selected config:

**nexHEN (default):**
```
/data/hen_autoloader/kstuff-ng-fastrace.elf
!20000
/data/hen_autoloader/nexHEN-PS5.elf
!5000
/data/hen_autoloader/shadowmountplus.elf
```

**AniketosHEN (selectable in the page):**
```
/data/hen_autoloader/kstuff-ng-fastrace.elf
!20000
/data/hen_autoloader/aniketos-daemon.elf
!10000
/data/hen_autoloader/aniketos-util.elf
!5000
/data/hen_autoloader/shadowmountplus.elf
```

Both variants install **kstuff-ng-fastrace first** and **ShadowMountPlus
last**. All configs are pre-written by the installer; selecting a card only
changes which preconfigured autoloader ELF is handed to socksrv.

## What the installer writes

The installer ELF embeds and writes to internal storage on launch:

```
/data/hen_autoloader/autoload_nexhen.elf       (unified autoloader + Payload Manager, nexHEN config)
/data/hen_autoloader/autoload_aniketos.elf     (unified autoloader patched to anikk config)
/data/hen_autoloader/kstuff-ng-fastrace.elf
/data/hen_autoloader/nexHEN-PS5.elf
/data/hen_autoloader/shadowmountplus.elf
/data/hen_autoloader/aniketos-daemon.elf
/data/hen_autoloader/aniketos-util.elf
/data/ps5_autoloader_webkit/autoload.txt          (nexHEN chain)
/data/ps5_autoloader/autoload.txt                 (nexHEN chain, generic fallback)
/data/ps5_autoloader_anikk/autoload.txt           (AniketosHEN chain)
/data/anikk/autoload.txt                          (AniketosHEN chain, generic fallback)
```

Payload ELFs are raw-DEFLATE compressed inside the installer and inflated with
the vendored puff module. If no config is found the unified autoloader falls
back to its embedded Payload Manager.

App identity: title **PS5 HEN Autoloader**, title ID `HENA00001`, port `18184`
(no collision with the upstream/eymenhuda Wobkot or ElNino autoloader apps).

## Install on the PS5

1. Jailbreak the PS5 (14.10) with the running `PS5-HEN-Launcher` host as usual.
2. Push the built `ps5-hen-autoloader.elf` (installer) to the PS5 via TCP 9021
   (or socksrv), e.g. with the same `HenStreamer`/`host.py` mechanism.
3. The installer opens the browser at `http://127.0.0.1:18184/`, caches the page
   via AppCache, installs the **PS5 HEN Autoloader** homescreen app and exits.
4. **Reboot the PS5 once.**
5. Start **PS5 HEN Autoloader** from the homescreen, press **Jailbreak**, wait
   for the HEN chooser, pick **nexHEN + ShadowMountPlus** or
   **AniketosHEN + ShadowMountPlus** and stay on the Home screen until the
   chain has finished.

If an exploit attempt fails, fully restart/power-cycle the PS5 before retrying.
Do not stack nexHEN on AniketosHEN (or vice versa); reboot for a clean state.

## Build

No local Docker is required: every push touching `autoloader/` builds the
installer on GitHub Actions (`.github/workflows/autoloader.yml`, PS5 payload
SDK image) and uploads:

- artifact `ps5-hen-autoloader-installer` (`installer.elf`)
- release asset `ps5-hen-autoloader.elf` under tag `hen-autoloader-v1.0.0`

Local build (with Docker + the SDK image):

```sh
docker build -t ps5-hen-autoloader-sdk \
  -f autoloader/remote_loader/Dockerfile.sdk autoloader/remote_loader
docker run --rm -u "$(id -u):$(id -g)" -e BUILD_TYPE=stable \
  -v "$PWD":/src -w /src/autoloader \
  ps5-hen-autoloader-sdk make clean all
```

## Credits / licenses

- `document/en/ps5` exploit chain and HEN payloads: this
  `PS5-HEN-Launcher` fork (Galberik base chain by Andrew-dll and contributors;
  see the repository README).
- Offline installer/AppCache packaging adapted from
  [eymenhuda/elnino-autoloader](https://github.com/eymenhuda/elnino-autoloader)
  and [itsPLK/ps5-webkit-autoloader](https://github.com/itsPLK/ps5-webkit-autoloader) (GPL-3.0).
- `payloads/autoload.elf`: [itsPLK/ps5-unified-autoloader](https://github.com/itsPLK/ps5-unified-autoloader)
  with Payload Manager v0.6.6 (GPL-3.0), as bundled by eymenhuda's autoloader
  (SHA-256 `33a76cb08647876d16524e0bae8253b90e507b45f159bb41dd7e894885851529`).
- `remote_loader/`: native installer helpers from
  [itsPLK/ps5-webkit-remote-loader](https://github.com/itsPLK/ps5-webkit-remote-loader) (GPL-3.0).
- `artifacts/` HEN payloads: kstuff-ng-fastrace, nexHEN v1.50,
  ShadowMountPlus 1.17beta13b, AniketosHEN (see their READMEs/SHA256SUMS in
  `artifacts/`). The installer itself is GPL-3.0 (`autoloader/LICENSE`).
