//#region Errors
window.onerror = function (message, source, line, column, error) {
  let msg = message;

  if (error && error.stack) {
    msg += `\n${error.stack}`;
  } else {
    msg += `\n@${source}:${line}:${column}`;
  }

  logger.error(msg);
  return true;
};

window.onunhandledrejection = function (event) {
  const err = event.reason;

  let msg = err && err.message ? err.message : String(err);

  if (err && err.stack) {
    msg += `\n${err.stack}`;
  }

  logger.error(msg);
};
//#endregion

//#region Loader
const LOAD_TIMEOUT_MS = 15000;
const CACHE_TAG = String(Date.now());

function load_script(src) {
  return new Promise((resolve, reject) => {
    const script = document.createElement('script');
    const timer = setTimeout(() => {
      cleanup();
      reject(new Error(`Timeout loading script: ${src}`));
    }, LOAD_TIMEOUT_MS);

    function cleanup() {
      clearTimeout(timer);
      script.onload = null;
      script.onerror = null;
      script.remove();
    }

    // Offline AppCache: URLs must match the cached manifest exactly.
    script.src = src;
    script.onload = () => {
      cleanup();
      resolve();
    };
    script.onerror = () => {
      cleanup();
      reject(new Error(`Failed to load script: ${src}`));
    };

    document.head.appendChild(script);
  });
}

async function fetch_poc_source() {
  const name =
    typeof globalThis.POC_SCRIPT === 'string' && globalThis.POC_SCRIPT ? globalThis.POC_SCRIPT : 'payload.js';
  const response = await fetch(`src/poc/${name}`);
  if (!response.ok) throw new Error('POC_FETCH_' + response.status);
  globalThis.POC_SOURCE = await response.text();
  globalThis.POC_SOURCE_NAME = name;
}
//#endregion

//#region Bootstrap
async function main() {
  // Cache-bust every asset: the Guide caches repeated asset URLs across
  // page loads AND reboots, so a static URL silently serves a stale file
  // after edits (proven 2026-12-09: patched boot.js never took effect).
  await load_script('src/core.js');
  logger.init();

  version.init();

  if (version.console !== 5) throw new Error(`Unsupported console ${version.console}`);

  await load_script(`src/firmware/offsets/${FW_VERSION}.js`);
  if (typeof OFFSETS === 'undefined' || OFFSETS.firmware !== FW_VERSION) {
    throw new Error(`Offsets do not match firmware ${FW_VERSION}`);
  }
  if (OFFSETS.calibrated === false) {
    logger.info(`offsets: placeholder values for ${FW_VERSION}`);
  }
  await load_script(`src/firmware/calibration/${FW_VERSION}.js`);
  if (typeof GEOMETRY === 'undefined' || GEOMETRY.firmware !== FW_VERSION) {
    throw new Error(`Calibration does not match firmware ${FW_VERSION}`);
  }
  if (!GEOMETRY.calibrated) {
    logger.info(`geometry: placeholder values for ${FW_VERSION}`);
  }
  if (FW_VERSION === '14.10' && globalThis.POC_SCRIPT === 'payload.probe757.js') {
    globalThis.POC_SCRIPT = 'payload.probe1410.js';
    logger.info('firmware 14.10: selecting payload.probe1410.js');
  }
  await load_script('src/firmware/impl.js');
  await load_script('src/webkit/arw.js');
  await load_script('src/native/boot.js');
  await load_script('src/native/rop.js');
  await load_script('src/native/call.js');
  await load_script('src/native/arena.js');
  await load_script('src/userland.js');

  const result = await arw_main();
  globalThis.PS5_LAST_RESULT = result;
  globalThis.PS5_LAST_VERDICT = result && result.verdict !== undefined ? result.verdict : null;

  if (!result.ok) {
    logger.error(`verdict: ${result.verdict}`);
    try {
      const c = document.getElementById('console');
      if (c) {
        c.append('\n================ RETRY ================\n*** Userland-Start fehlgeschlagen (' + String(result.verdict || 'unbekannt').slice(0, 80) + ') ***\n>>> User\'s Guide mit CIRCLE komplett schliessen, kurz warten, dann mit CROSS neu oeffnen.\n=======================================\n');
        c.scrollTop = c.scrollHeight;
        c.style.background = '#3b1118';
      }
      document.body.style.background = '#3b1118';
    } catch (e) {}
    return;
  }

  logger.info(`pid = ${result.verdict}`);
  if (typeof uaf_exhaust === 'function') {
    try {
      uaf_exhaust();
    } catch (error) {
      const msg = String((error && error.message) || error);
      logger.error('UAF_ERR ' + msg);
      beacon('UAF', 'CTX_ERR|' + msg.slice(0, 80));
      flush_beacons();
    }
  }
}
//#endregion

//#region HEN launcher UI (start screen with Jailbreak button, then HEN choice)
const HEN_UI = {
  root: null,
  status: null,
  progress: null,
  toggle: null,
  startBtn: null,
  cards: {},
  busy: false,
  running: false,
  info: null,
  hbTimer: null,
  hbHooked: false,
};

const HEN_META = {
  aniketos: {
    name: 'AniketosHEN + ShadowMountPlus',
    tag: 'Alternativ',
    desc: 'Lädt kstuff-ng-fastrace → 20 s warten → AniketosHEN (daemon + util) → 5 s warten → ShadowMountPlus 1.17beta13b.',
    cta: 'AniketosHEN + ShadowMountPlus laden',
  },
  nexhen: {
    name: 'nexHEN + ShadowMountPlus',
    tag: 'Empfohlen',
    desc: 'Lädt kstuff-ng-fastrace → 20 s warten → nexHEN v2.00 → 5 s warten → ShadowMountPlus 1.17beta13b.',
    cta: 'nexHEN + ShadowMountPlus laden',
  },
  payloadmanager: {
    name: 'kstuff + Payload Manager + ShadowMount',
    tag: 'Ohne HEN',
    desc: 'Lädt kstuff-ng-fastrace → 20 s warten → Payload Manager v0.6.7 → 5 s warten → ShadowMountPlus 1.17beta13b. Kein HEN aktiv.',
    cta: 'kstuff + Payload Manager laden',
  },
};

function henUiReport(tag, data) {
  try {
    if (typeof send_beacon_sync === 'function') send_beacon_sync(tag, String(data));
  } catch (ignore_report) {}
}

function henUiStatus(text, kind) {
  if (!HEN_UI.status) return;
  HEN_UI.status.textContent = String(text);
  HEN_UI.status.className = kind || '';
}

function henUiSetBusy(busy) {
  HEN_UI.busy = !!busy;
  const ids = Object.keys(HEN_UI.cards);
  for (let i = 0; i < ids.length; i++) {
    const id = ids[i];
    const card = HEN_UI.cards[id];
    const meta = HEN_META[id];
    card.disabled = HEN_UI.busy || meta.disabled === true;
    const cta = card.querySelector('.hen-cta');
    if (cta) cta.textContent = meta.disabled === true ? meta.cta : (HEN_UI.busy ? 'Bitte warten ...' : meta.cta);
  }
  if (HEN_UI.progress) HEN_UI.progress.className = HEN_UI.busy ? 'on' : '';
}

function henUiStopHeartbeat() {
  if (HEN_UI.hbTimer) {
    clearInterval(HEN_UI.hbTimer);
    HEN_UI.hbTimer = null;
  }
}

function henUiDone(message) {
  henUiStopHeartbeat();
  henUiSetBusy(false);
  henUiStatus(message || 'HEN ist bereit. Viel Spaß!', 'ok');
  const ids = Object.keys(HEN_UI.cards);
  for (let i = 0; i < ids.length; i++) {
    const id = ids[i];
    const cta = HEN_UI.cards[id].querySelector('.hen-cta');
    if (cta) cta.textContent = HEN_META[id].disabled === true ? HEN_META[id].cta : 'Erneut laden';
  }
}

function henUiFail(message) {
  henUiStopHeartbeat();
  henUiSetBusy(false);
  henUiStatus(message || 'HEN konnte nicht geladen werden. Erneut versuchen?', 'err');
}

function henUiToggleConsole() {
  if (!HEN_UI.root) return;
  const hideUi = HEN_UI.root.style.display !== 'none';
  HEN_UI.root.style.display = hideUi ? 'none' : 'flex';
  const con = document.getElementById('console');
  if (con) con.className = hideUi ? '' : 'hen-hidden';
  if (HEN_UI.toggle) HEN_UI.toggle.textContent = hideUi ? 'HEN-Menü' : 'Konsole';
}

function henUiEnsureRoot() {
  if (HEN_UI.root) return HEN_UI.root;
  const root = document.createElement('div');
  root.id = 'hen-ui';
  document.body.appendChild(root);
  HEN_UI.root = root;

  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.id = 'hen-console-toggle';
  toggle.textContent = 'Konsole';
  toggle.addEventListener('click', henUiToggleConsole);
  document.body.appendChild(toggle);
  HEN_UI.toggle = toggle;
  return root;
}

function henUiClearRoot() {
  const root = HEN_UI.root;
  if (!root) return;
  while (root.firstChild) root.removeChild(root.firstChild);
  HEN_UI.status = null;
  HEN_UI.progress = null;
  HEN_UI.startBtn = null;
  HEN_UI.cards = {};
}

function henUiInitStart() {
  const root = henUiEnsureRoot();
  henUiClearRoot();

  const brand = document.createElement('div');
  brand.className = 'hen-brand';
  brand.textContent = 'PS5 HEN';
  root.appendChild(brand);

  const sub = document.createElement('div');
  sub.className = 'hen-sub';
  sub.textContent = 'Jailbreak Launcher · PS5 14.00 / 14.10';
  root.appendChild(sub);

  const startBtn = document.createElement('button');
  startBtn.type = 'button';
  startBtn.id = 'hen-jailbreak-btn';
  startBtn.textContent = 'Jailbreak';
  startBtn.autofocus = true;
  startBtn.addEventListener('click', henStartJailbreak);
  root.appendChild(startBtn);
  HEN_UI.startBtn = startBtn;

  const progress = document.createElement('div');
  progress.id = 'hen-progress';
  root.appendChild(progress);
  HEN_UI.progress = progress;

  const status = document.createElement('div');
  status.id = 'hen-status';
  status.textContent = 'Bereit — drücke Jailbreak, um zu starten.';
  root.appendChild(status);
  HEN_UI.status = status;

  const hint = document.createElement('div');
  hint.className = 'hen-hint';
  hint.textContent = 'Bei einem Fehlversuch: User\'s Guide mit CIRCLE schließen und mit CROSS neu öffnen.';
  root.appendChild(hint);

  try { startBtn.focus(); } catch (ignore_focus) {}
}

function henStartJailbreak() {
  if (HEN_UI.running) return;
  HEN_UI.running = true;
  if (HEN_UI.startBtn) {
    HEN_UI.startBtn.disabled = true;
    HEN_UI.startBtn.textContent = 'Jailbreak läuft ...';
  }
  henUiStatus('Jailbreak läuft — User\'s Guide offen lassen, bitte warten ...', 'busy');
  if (HEN_UI.progress) HEN_UI.progress.className = 'on';
  Promise.resolve()
    .then(function () { return main(); })
    .then(function (result) {
      HEN_UI.running = false;
      if (globalThis.PS5_PROBE_SUCCESS === true) {
        // Build the HEN chooser only now, after the exploit stage teardown and
        // verdict have fully completed.
        try { henUiShow({ pid: result && result.verdict !== undefined ? result.verdict : undefined, firmware: FW_VERSION }); } catch (ignore_ui) {}
        return;
      }
      if (HEN_UI.progress) HEN_UI.progress.className = '';
      if (HEN_UI.startBtn) {
        HEN_UI.startBtn.disabled = true;
        HEN_UI.startBtn.textContent = 'Jailbreak fehlgeschlagen';
      }
      const verdict = result && result.verdict !== undefined ? String(result.verdict)
        : (globalThis.PS5_LAST_VERDICT !== null && globalThis.PS5_LAST_VERDICT !== undefined ? String(globalThis.PS5_LAST_VERDICT) : 'unbekannt');
      henUiStatus('Jailbreak fehlgeschlagen (' + verdict.slice(0, 110) + ') — PS5 komplett neu starten und die App erneut öffnen.', 'err');
      henUiDumpDiag(verdict);
    })
    .catch(function (error) {
      HEN_UI.running = false;
      if (HEN_UI.progress) HEN_UI.progress.className = '';
      if (HEN_UI.startBtn) {
        HEN_UI.startBtn.disabled = true;
        HEN_UI.startBtn.textContent = 'Jailbreak fehlgeschlagen';
      }
      henUiStatus('Jailbreak-Fehler: ' + String((error && error.message) || error).slice(0, 140), 'err');
      try { logger.error((error && error.stack) || error); } catch (ignore_log) {}
    });
}

function henUiBuild(info) {
  const root = henUiEnsureRoot();
  henUiClearRoot();

  const brand = document.createElement('div');
  brand.className = 'hen-brand';
  brand.textContent = 'PS5 HEN';
  root.appendChild(brand);

  const sub = document.createElement('div');
  sub.className = 'hen-sub';
  sub.textContent = 'Jailbreak erfolgreich — wähle deinen Homebrew Enabler';
  root.appendChild(sub);

  const cards = document.createElement('div');
  cards.className = 'hen-cards';
  const ids = ['nexhen', 'payloadmanager', 'aniketos'];
  for (let i = 0; i < ids.length; i++) {
    const id = ids[i];
    const meta = HEN_META[id];
    const card = document.createElement('button');
    card.type = 'button';
    card.className = 'hen-card' + (meta.disabled === true ? ' hen-disabled' : '');
    card.setAttribute('data-hen', id);
    card.disabled = meta.disabled === true;
    if (i === 0) card.autofocus = true;

    const tag = document.createElement('span');
    tag.className = 'hen-tag';
    tag.textContent = meta.tag;
    card.appendChild(tag);

    const name = document.createElement('span');
    name.className = 'hen-name';
    name.textContent = meta.name;
    card.appendChild(name);

    const desc = document.createElement('span');
    desc.className = 'hen-desc';
    desc.textContent = meta.desc;
    card.appendChild(desc);

    const cta = document.createElement('span');
    cta.className = 'hen-cta';
    cta.textContent = meta.cta;
    card.appendChild(cta);

    if (meta.disabled !== true) card.addEventListener('click', function () { henUiLoad(id); });
    HEN_UI.cards[id] = card;
    cards.appendChild(card);
  }
  root.appendChild(cards);

  const progress = document.createElement('div');
  progress.id = 'hen-progress';
  root.appendChild(progress);
  HEN_UI.progress = progress;

  const status = document.createElement('div');
  status.id = 'hen-status';
  root.appendChild(status);
  HEN_UI.status = status;

  const warn = document.createElement('div');
  warn.className = 'hen-warn';
  warn.textContent = 'Nach dem Klick auf deine Auswahl (nexHEN, Payload Manager oder AniketosHEN) mit CIRCLE / PS → Home zur Home-Zentrale zurückgehen: Sobald du den Guide verlassen hast, startet die Payload-Kette automatisch (kstuff → 20 s → Auswahl → 5 s → ShadowMountPlus).';
  root.appendChild(warn);

  const hint = document.createElement('div');
  hint.className = 'hen-hint';
  hint.textContent = 'Der Exploit läuft nur einmal pro User\'s Guide-Sitzung; HEN kann danach beliebig oft neu geladen werden.';
  root.appendChild(hint);

  HEN_UI.info = info || {};
  try { (HEN_UI.cards.nexhen || HEN_UI.cards.aniketos).focus(); } catch (ignore_focus) {}
}

function henUiShow(info) {
  henUiBuild(info);
  if (HEN_UI.root) HEN_UI.root.style.display = 'flex';
  if (HEN_UI.toggle) HEN_UI.toggle.textContent = 'Konsole';
  const pid = info && info.pid !== undefined ? ' (PID ' + info.pid + ')' : '';
  henUiStatus('Jailbreak erfolgreich' + pid + ' — HEN auswählen und laden.', 'ok');
  const con = document.getElementById('console');
  if (con) con.className = 'hen-hidden';
  if (globalThis.HEN_AUTO_LOAD === true) {
    const pick = globalThis.HEN_DEFAULT === 'aniketos' ? 'aniketos' : 'nexhen';
    setTimeout(function () { henUiLoad(pick); }, 300);
  }
}

function henUiPollHost(provider) {
  const started = Date.now();
  const label = (HEN_META[provider] && HEN_META[provider].name) || provider;
  function poll() {
    try {
      const xhr = new XMLHttpRequest();
      xhr.open('GET', '/hen/status?t=' + Date.now(), true);
      xhr.timeout = 5000;
      xhr.onload = function () {
        let st = null;
        try { st = JSON.parse(xhr.responseText || '{}'); } catch (ignore_json) {}
        if (st && st.state === 'live') {
          henUiDone(st.message || (label + ' ist bereit.'));
          return;
        }
        if (st && (st.state === 'failed' || st.state === 'stalled')) {
          henUiFail(st.message || (label + ' konnte nicht geladen werden.'));
          return;
        }
        if (st && st.message) henUiStatus(st.message, 'busy');
        if (Date.now() - started > 180000) {
          henUiFail('Zeitüberschreitung beim Laden von ' + label + '.');
          return;
        }
        setTimeout(poll, 700);
      };
      xhr.onerror = function () {
        if (Date.now() - started > 180000) henUiFail('Host-Status nicht erreichbar.');
        else setTimeout(poll, 1500);
      };
      xhr.ontimeout = function () {
        if (Date.now() - started > 180000) henUiFail('Host-Status Zeitüberschreitung.');
        else setTimeout(poll, 1500);
      };
      xhr.send();
    } catch (ignore_poll) {
      setTimeout(poll, 1200);
    }
  }
  setTimeout(poll, 400);
}

function henUiBeacon(tag, data) {
  try {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/beacon/' + tag, true);
    xhr.setRequestHeader('Content-Type', 'text/plain');
    xhr.timeout = 2500;
    xhr.send(data);
  } catch (ignore_beacon) {}
}

function henUiHostPush(provider) {
  const label = (HEN_META[provider] && HEN_META[provider].name) || provider;
  henUiStatus(label + ' wird vorbereitet — JETZT mit CIRCLE / PS → Home zur Home-Zentrale zurückgehen. Sobald du den Guide verlassen hast, startet die Payload-Kette automatisch.', 'busy');
  try {
    if (!HEN_UI.hbHooked) {
      HEN_UI.hbHooked = true;
      document.addEventListener('visibilitychange', function () {
        if (document.visibilityState === 'hidden' || document.hidden) henUiStopHeartbeat();
      });
      globalThis.addEventListener('pagehide', henUiStopHeartbeat);
    }
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/beacon/HEN_ARM', true);
    xhr.setRequestHeader('Content-Type', 'text/plain');
    xhr.onload = function () {
      // Heartbeat while the guide stays open; as soon as the page is closed or
      // hidden the host sees silence and pushes HEN automatically.
      henUiStopHeartbeat();
      const hidden = document.visibilityState === 'hidden' || document.hidden === true;
      if (!hidden) {
        HEN_UI.hbTimer = setInterval(function () {
          henUiBeacon('HEN_HERE', 'hen=' + encodeURIComponent(provider) + '&t=' + Date.now());
        }, 400);
        henUiBeacon('HEN_HERE', 'hen=' + encodeURIComponent(provider) + '&t=' + Date.now());
      }
      henUiPollHost(provider);
    };
    xhr.onerror = function () {
      henUiFail('Host nicht erreichbar — ' + label + ' konnte nicht angefordert werden.');
    };
    xhr.send('hen=' + encodeURIComponent(provider) + '&force=1&t=' + Date.now());
  } catch (error) {
    henUiFail('HEN-Anfrage fehlgeschlagen: ' + String((error && error.message) || error));
  }
}

function henUiPullAniketos(prov) {
  const url = prov.daemon || prov.url || '';
  const utilUrl = prov.util || '';
  const kstuffUrl = prov.kstuff || '';
  if (!url) { henUiFail('Keine AniketosHEN-URL auf dem Host hinterlegt.'); return; }
  const base = 'http://127.0.0.1:9021/?uri=';
  let tries = 0;
  let daemonReady = false;
  let utilStarted = false;
  let utilDone = false;

  function finish(data) {
    if (utilDone) return;
    utilDone = true;
    henUiDone('AniketosHEN ist bereit — Toolbox/Overlay erscheint auf dem Home-Screen.');
  }

  function startUtil(reason) {
    if (utilStarted) return;
    utilStarted = true;
    if (!utilUrl) {
      henUiDone('AniketosHEN daemon gestartet.');
      return;
    }
    henUiStatus('AniketosHEN: starte util (' + reason + ') ...', 'busy');
    try {
      const x2 = new XMLHttpRequest();
      x2.open('GET', base + encodeURIComponent(utilUrl) + '&t=' + Date.now(), true);
      x2.timeout = 0;
      let said = false;
      x2.onprogress = function () {
        const t = String(x2.responseText || '');
        if (!said && (t.indexOf('ShellUI attached') >= 0 || t.indexOf('util daemon entered') >= 0)) {
          said = true;
          henUiStatus('AniketosHEN: util läuft - ShellUI attached.', 'busy');
        }
        if (t.indexOf('ShellUI attached') >= 0) {
          henUiReport('HEN_PULL', 'hen=aniketos|stage=util|done=1');
          finish(t);
        }
      };
      x2.onload = function () {
        const t = String(x2.responseText || '');
        henUiReport('HEN_PULL', 'hen=aniketos|stage=util|status=' + x2.status);
        if (x2.status >= 200 && x2.status < 300) finish(t);
        else henUiFail('AniketosHEN util-Pull fehlgeschlagen (HTTP ' + x2.status + ').');
      };
      x2.onerror = function () {
        henUiReport('HEN_PULL', 'hen=aniketos|stage=util|status=error');
        if (!utilDone) henUiFail('AniketosHEN util-Verbindung fehlgeschlagen. Erneut versuchen?');
      };
      x2.send();
      setTimeout(function () {
        if (!utilDone && utilStarted && said) {
          henUiReport('HEN_PULL', 'hen=aniketos|stage=util|done=1');
          finish('');
        }
      }, 20000);
    } catch (e) {
      henUiFail('AniketosHEN util-Start fehlgeschlagen.');
    }
  }

  function startDaemon() {
    tries++;
    henUiStatus('AniketosHEN: starte daemon (Versuch ' + tries + ') ...', 'busy');
    try {
      const x1 = new XMLHttpRequest();
      x1.open('GET', base + encodeURIComponent(url) + '&t=' + Date.now(), true);
      x1.timeout = 0;
      x1.onprogress = function () {
        const t = String(x1.responseText || '');
        if (t.indexOf('Toolbox online') >= 0 || t.indexOf('StartUp thread') >= 0) {
          if (!daemonReady) {
            daemonReady = true;
            henUiStatus('AniketosHEN: Toolbox online - starte util ...', 'busy');
            setTimeout(function () { startUtil('daemon-ready'); }, 2000);
          }
        }
      };
      x1.onload = function () {
        const t = String(x1.responseText || '');
        henUiReport('HEN_PULL', 'hen=aniketos|stage=daemon|status=' + x1.status + '|len=' + t.length);
        if (!daemonReady && (t.indexOf('Toolbox online') >= 0 || t.indexOf('StartUp thread') >= 0)) {
          daemonReady = true;
          setTimeout(function () { startUtil('daemon-load'); }, 1500);
        } else if (x1.status < 200 || x1.status >= 300) {
          if (tries < 3) setTimeout(startDaemon, 1500);
          else henUiFail('AniketosHEN daemon-Pull fehlgeschlagen (HTTP ' + x1.status + ').');
        }
      };
      x1.onerror = function () {
        henUiReport('HEN_PULL', 'hen=aniketos|stage=daemon|status=error');
        if (daemonReady) startUtil('daemon-error');
        else if (tries < 3) setTimeout(startDaemon, 1500);
        else henUiFail('AniketosHEN daemon nicht erreichbar (socksrv :9021). Erneut versuchen?');
      };
      x1.send();
      setTimeout(function () { if (!utilStarted) startUtil('timer'); }, 14000);
    } catch (e) {
      if (tries < 3) setTimeout(startDaemon, 1500);
      else henUiFail('AniketosHEN daemon-Start fehlgeschlagen.');
    }
  }

  if (kstuffUrl) {
    let kstuffXhr = null;
    let kstuffStarted = false;
    henUiStatus('AniketosHEN: lade kstuff-ng als ersten Payload ...', 'busy');
    try {
      kstuffXhr = new XMLHttpRequest();
      kstuffXhr.open('GET', base + encodeURIComponent(kstuffUrl) + '&t=' + Date.now(), true);
      kstuffXhr.timeout = 0;
      kstuffXhr.onload = function () {
        const t = String(kstuffXhr.responseText || '');
        henUiReport('HEN_PULL', 'hen=aniketos|stage=kstuff|status=' + kstuffXhr.status + '|len=' + t.length);
        if (kstuffXhr.status < 200 || kstuffXhr.status >= 300) {
          henUiFail('kstuff-Pull fehlgeschlagen (HTTP ' + kstuffXhr.status + ').');
          return;
        }
        if (!kstuffStarted) {
          kstuffStarted = true;
          setTimeout(startDaemon, 1000);
        }
      };
      kstuffXhr.onerror = function () {
        henUiReport('HEN_PULL', 'hen=aniketos|stage=kstuff|status=error');
        if (!kstuffStarted) henUiFail('kstuff konnte nicht über socksrv geladen werden. Erneut versuchen?');
      };
      kstuffXhr.send();
      HEN_UI.kstuffXhr = kstuffXhr;
      setTimeout(function () {
        if (!kstuffStarted && !utilDone) {
          kstuffStarted = true;
          henUiStatus('AniketosHEN: kstuff geladen — starte daemon ...', 'busy');
          startDaemon();
        }
      }, 12000);
    } catch (e) {
      setTimeout(startDaemon, 12000);
    }
  } else {
    setTimeout(startDaemon, 1000);
  }
}

function henUiPullNexhen(prov) {
  const url = prov.elf || prov.url || '';
  if (!url) { henUiFail('Keine nexHEN-URL auf dem Host hinterlegt.'); return; }
  const target = 'http://127.0.0.1:9021/?uri=' + encodeURIComponent(url) + '&t=' + Date.now();
  let tries = 0;
  let sawPacking = false;
  let done = false;

  function finish() {
    if (done) return;
    done = true;
    henUiReport('HEN_PULL', 'hen=nexhen|status=ok|done=1');
    henUiDone('nexHEN wurde geladen — Toolbox unter Einstellungen ★ nexHEN Toolbox.');
  }

  function attempt() {
    tries++;
    let settled = false;
    henUiStatus('nexHEN: lade ELF über socksrv (Versuch ' + tries + ') ...', 'busy');
    try {
      const xhr = new XMLHttpRequest();
      xhr.open('GET', target, true);
      xhr.timeout = 0;
      xhr.onprogress = function () {
        const t = String(xhr.responseText || '');
        if (!sawPacking && (t.indexOf('nexHEN') >= 0 || t.indexOf('unpacked bytes') >= 0)) {
          sawPacking = true;
          henUiStatus('nexHEN wird entpackt und gestartet ...', 'busy');
          setTimeout(function () { if (!done && sawPacking) finish(); }, 12000);
        }
      };
      xhr.onload = function () {
        if (settled) return; settled = true;
        const t = String(xhr.responseText || '');
        henUiReport('HEN_PULL', 'hen=nexhen|status=' + xhr.status + '|len=' + t.length);
        if (xhr.status >= 200 && xhr.status < 300) finish();
        else if (tries < 3) setTimeout(attempt, 1200);
        else henUiFail('nexHEN-Pull fehlgeschlagen (HTTP ' + xhr.status + ').');
      };
      xhr.onerror = function () {
        if (settled) return; settled = true;
        henUiReport('HEN_PULL', 'hen=nexhen|status=error');
        if (sawPacking) { finish(); return; }
        if (tries < 20) setTimeout(attempt, 600);
        else henUiFail('nexHEN: socksrv :9021 nicht erreichbar. Erneut versuchen?');
      };
      xhr.ontimeout = function () {
        if (settled) return; settled = true;
        if (sawPacking) finish();
        else henUiFail('nexHEN-Pull Zeitüberschreitung.');
      };
      xhr.send();
    } catch (e) {
      if (tries < 20) setTimeout(attempt, 600);
      else henUiFail('nexHEN-Start fehlgeschlagen.');
    }
  }
  setTimeout(attempt, 1000);
}

const HEN_OFFLINE_AUTOLOAD = true;
const HEN_OFFLINE_AUTOLOADS = {
  nexhen: { file: 'autoload_nexhen.elf', label: 'nexHEN' },
  aniketos: { file: 'autoload_aniketos.elf', label: 'AniketosHEN' },
  payloadmanager: { file: 'autoload_pldmgr.elf', label: 'Payload Manager' },
};

function henUiOfflineLoad(provider) {
  const meta = HEN_META[provider] || { name: provider };
  const cfg = HEN_OFFLINE_AUTOLOADS[provider] || HEN_OFFLINE_AUTOLOADS.nexhen;
  henUiStatus(meta.name + ': starte Autoloader (kstuff → 20 s → ' + cfg.label +
    ' → 5 s → ShadowMountPlus). PS5 bitte auf dem Home-Screen lassen ...', 'busy');
  // Top-level navigation to socksrv. The installer wrote preconfigured
  // unified-autoloader ELFs:
  //   autoload_nexhen.elf   -> /data/ps5_autoloader_webkit/autoload.txt
  //   autoload_aniketos.elf -> /data/ps5_autoloader_anikk/autoload.txt
  //   autoload_pldmgr.elf   -> /data/ps5_autoloader_pldmg/autoload.txt
  try {
    const dest = 'http://127.0.0.1:9021/?uri=' +
      encodeURIComponent('file:/data/hen_autoloader/' + cfg.file);
    setTimeout(function () { try { window.location.href = dest; } catch (ignore_nav) {} }, 500);
  } catch (error) {
    henUiFail('Autoloader-Start fehlgeschlagen: ' + String((error && error.message) || error));
  }
}

function henUiLoad(provider) {
  if (HEN_UI.busy) return;
  if (!HEN_META[provider] || HEN_META[provider].disabled === true) return;
  henUiSetBusy(true);
  if (HEN_OFFLINE_AUTOLOAD) {
    henUiOfflineLoad(provider);
    return;
  }
  const providers = globalThis.HEN_PROVIDERS;
  const prov = providers && providers[provider] ? providers[provider] : null;
  if (prov) {
    if (provider === 'aniketos') henUiPullAniketos(prov);
    else henUiPullNexhen(prov);
  } else {
    henUiHostPush(provider);
  }
}

// Post-failure diagnostics only (runs AFTER the exploit ended).
function henUiDumpDiag(verdict) {
  try {
    const lines = [];
    lines.push('');
    lines.push('================ EXPLOIT FEHLGESCHLAGEN ================');
    lines.push('verdict: ' + String(verdict));
    try {
      if (typeof early_winner !== 'undefined') {
        lines.push('early_winner=' + early_winner + ' early_real_table=0x' + Number(early_real_table).toString(16) +
          ' early_wrapper=0x' + Number(early_wrapper).toString(16) + ' early_error=' + early_error);
      }
      if (typeof winner_scan_early !== 'undefined') {
        const n = winner_scan_early[0];
        lines.push('winner_scan_early n=' + n + ' fill=' + (typeof carrier_fill !== 'undefined' ? carrier_fill : '?'));
        const shown = n > 0 ? Math.min(n, 6) : 0;
        for (let k = 0; k < shown; k++) {
          const o = 1 + k * 7;
          lines.push('  #' + k + ' i=' + winner_scan_early[o] + ' id=0x' + (winner_scan_early[o + 1] >>> 0).toString(16) +
            ' w=0x' + Number(winner_scan_early[o + 2]).toString(16) +
            ' t=0x' + Number(winner_scan_early[o + 3]).toString(16) +
            ' toff=0x' + Number(winner_scan_early[o + 4]).toString(16) +
            ' max=' + winner_scan_early[o + 5] + ' st=' + winner_scan_early[o + 6]);
        }
      }
    } catch (ignore_diag_err) {}
    lines.push('=========================================================');
    const c = document.getElementById('console');
    if (c) {
      c.append(lines.join('\n') + '\n');
      c.scrollTop = c.scrollHeight;
    }
    if (typeof henUiToggleConsole === 'function' && HEN_UI.root && HEN_UI.root.style.display !== 'none') {
      henUiToggleConsole();
    }
  } catch (ignore) {}
}

globalThis.henUiShow = henUiShow;

// Show the launcher start screen; the exploit only starts on the Jailbreak click.
henUiInitStart();
