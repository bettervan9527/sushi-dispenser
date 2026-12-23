import { WebModbusBus, ZDTWebMotor, sleep } from './modbus.js';

const STORAGE_KEY = 'sushi_web_cfg_v1';
const defaultLiquidPresets = {
  water:   { name: '实验室自来水 / 纯水', density: 1.0000, revsPerMl: 19.2409, pumpSpeed: 720, suckBackMl: 0.10, dripWaitSec: 1.0 },
  ethanol: { name: '无水乙醇 (低表面张力)', density: 0.7890, revsPerMl: 19.2409, pumpSpeed: 540, suckBackMl: 0.20, dripWaitSec: 1.0 },
  viscous: { name: '高黏度液 (甘油/缓冲液)', density: 1.2600, revsPerMl: 19.2409, pumpSpeed: 240, suckBackMl: 0.15, dripWaitSec: 2.0 },
  customA: { name: '自定义试剂 A', density: 1.0000, revsPerMl: 19.2409, pumpSpeed: 720, suckBackMl: 0.10, dripWaitSec: 1.0 },
  customB: { name: '自定义试剂 B', density: 1.0000, revsPerMl: 19.2409, pumpSpeed: 720, suckBackMl: 0.10, dripWaitSec: 1.0 },
};
const defaultCfg = {
  revsPerMl: 19.2409,
  pumpSpeed: 720,
  preflushSpeed: 1080,
  suckBackMl: 0.1,
  dripWaitSec: 1.0,
  maxVialMl: 3.0,
  numWells: 12,
  diskSpeed: 30,
  offset: 0,
  settleSec: 0.5,
  initHold: 2.0,
  rinseWait: 5.0,
  dispenseWait: 4.0,
  activeLiquid: 'water',
};

const savedRaw = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}');
let cfg = { ...defaultCfg, ...savedRaw };
cfg.liquidPresets = Object.fromEntries(
  Object.entries(defaultLiquidPresets).map(([k, v]) => [k, { ...v, ...(savedRaw.liquidPresets?.[k] || {}) }])
);
if (!savedRaw.liquidPresets && savedRaw.revsPerMl) {
  cfg.liquidPresets.water.revsPerMl = Number(savedRaw.revsPerMl) || 19.2409;
}
if (!cfg.liquidPresets[cfg.activeLiquid]) cfg.activeLiquid = 'water';
cfg.numWells = Number(cfg.numWells) === 10 ? 10 : 12;
let bus = null, pump = null, turntable = null;
let busy = false, stopFlag = false, isPro = true, dialBuilt = false, visualDeg = 0;
let currentWell = 1;
const makeDefaultFills = (n) => [0.60, ...Array(n - 1).fill(0)];
const makeDefaultTasks = (n) => {
  const cnt = n - 1;
  return Array.from({ length: cnt }, (_, i) => ({
    well: i + 2,
    volume_ml: Number((0.5 + (cnt > 1 ? (i * 2.0) / (cnt - 1) : 0)).toFixed(2)),
    wait_sec: 0.5,
    status: '待命',
  }));
};
let vialFills = makeDefaultFills(cfg.numWells);
let tasks = makeDefaultTasks(cfg.numWells);
const stepDeg = () => 360 / cfg.numWells;

const $ = (id) => document.getElementById(id);

function log(msg) {
  const ts = new Date().toTimeString().slice(0, 8);
  const line = `[${ts}] ${msg}`;
  const box = $('log-box');
  box.textContent += line + '\n';
  box.scrollTop = box.scrollHeight;
  $('last-log').textContent = line;
}

function setConnBadge(mode, text) {
  const b = $('conn-badge');
  b.className = 'conn-pill' + (mode ? ' ' + mode : '');
  b.innerHTML = `<i class="conn-dot"></i><span>${text}</span>`;
}

function resetTelemetryUI() {
  ['p-v', 'p-ma', 'p-deg', 'd-v', 'd-ma', 'd-deg'].forEach(id => { $(id).textContent = '--'; });
  $('d-well').textContent = `#${String(currentWell).padStart(2, '0')}`;
  $('p-flag').className = 'badge badge-off'; $('p-flag').textContent = '未连接';
  $('d-flag').className = 'badge badge-off'; $('d-flag').textContent = '未连接';
}

function applyLiquidToRuntime(key) {
  const p = cfg.liquidPresets[key] || cfg.liquidPresets.water;
  cfg.activeLiquid = cfg.liquidPresets[key] ? key : 'water';
  cfg.revsPerMl = Number(p.revsPerMl) || 19.2409;
  cfg.pumpSpeed = Number(p.pumpSpeed) || 720;
  cfg.suckBackMl = Math.max(0, Number(p.suckBackMl) || 0);
  cfg.dripWaitSec = Math.max(0, Number(p.dripWaitSec) || 0);
}

function renderLiquidSelects() {
  const opts = Object.entries(cfg.liquidPresets)
    .map(([k, p]) => `<option value="${k}">${p.name}</option>`)
    .join('');
  ['dash-liquid', 'cal-liquid'].forEach(id => {
    const el = $(id);
    if (el) { el.innerHTML = opts; el.value = cfg.activeLiquid; }
  });
  const p = cfg.liquidPresets[cfg.activeLiquid];
  if ($('cal-density')) $('cal-density').value = Number(p.density).toFixed(4);
  if ($('cal-speed')) $('cal-speed').value = p.pumpSpeed;
  if ($('cal-suck')) $('cal-suck').value = p.suckBackMl;
  if ($('cal-drip')) $('cal-drip').value = p.dripWaitSec;
  if ($('cal-revs')) $('cal-revs').value = p.revsPerMl;
}

window.selectLiquid = (key) => {
  applyLiquidToRuntime(key);
  renderLiquidSelects();
  renderCalibHistory();
  localStorage.setItem(STORAGE_KEY, JSON.stringify(cfg));
  const p = cfg.liquidPresets[cfg.activeLiquid];
  log(`已切换液体配方：${p.name}（ρ=${p.density} g/mL, revs=${p.revsPerMl}, 泵速=${p.pumpSpeed}°/s, 回吸=${p.suckBackMl}mL）`);
};

window.saveLiquidPreset = (silent = false) => {
  const p = cfg.liquidPresets[cfg.activeLiquid];
  p.density = Number($('cal-density')?.value) || 1.0;
  p.pumpSpeed = Number($('cal-speed')?.value) || 720;
  p.suckBackMl = Math.max(0, Number($('cal-suck')?.value) || 0);
  p.dripWaitSec = Math.max(0, Number($('cal-drip')?.value) || 0);
  p.revsPerMl = Number($('cal-revs')?.value) || 19.2409;
  applyLiquidToRuntime(cfg.activeLiquid);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(cfg));
  log(`已保存配方 [${p.name}]：ρ=${p.density}, revs=${p.revsPerMl}, 泵速=${p.pumpSpeed}°/s, 回吸=${p.suckBackMl}mL, 静置=${p.dripWaitSec}s`);
  if (!silent) alert(`已保存配方「${p.name}」的参数！`);
};

function saveSettings() {
  cfg.numWells = Number($('d-wells')?.value) === 12 ? 12 : 10;
  cfg.diskSpeed = Number($('d-speed').value) || 30;
  cfg.offset = Number($('d-offset').value) || 0;
  cfg.initHold = Number($('d-init').value) || 2.0;
  cfg.rinseWait = Number($('d-rinse').value) || 5.0;
  cfg.dispenseWait = Number($('d-disp').value) || 4.0;
  cfg.revsPerMl = Number($('cal-revs').value) || 19.2409;
  if (cfg.liquidPresets[cfg.activeLiquid]) {
    cfg.liquidPresets[cfg.activeLiquid].revsPerMl = cfg.revsPerMl;
  }
  localStorage.setItem(STORAGE_KEY, JSON.stringify(cfg));
  log('参数已保存到浏览器本地存储。');
}

function syncWellLabels() {
  const n = cfg.numWells;
  const sd = stepDeg();
  if ($('d-wells')) $('d-wells').value = String(n);
  if ($('nw-10')) $('nw-10').classList.toggle('active', n === 10);
  if ($('nw-12')) $('nw-12').classList.toggle('active', n === 12);
  if ($('disk-title')) $('disk-title').textContent = `${n} 孔转盘交互视图`;
  if ($('disk-tel-title')) $('disk-tel-title').textContent = `ID=2 ${n}孔转盘 (DLE42 10:1)`;
  if ($('btn-next-well')) $('btn-next-well').textContent = `下一孔 (+${sd}°)`;
  if ($('btn-quick-batch')) $('btn-quick-batch').textContent = `▶ 按任务表自动分液 (${n - 1}孔)`;
  if ($('batch-title')) $('batch-title').textContent = `批量分液任务表（2~${n} 号样品瓶，单瓶安全上限 3.0 mL）`;
  if ($('demo-title')) $('demo-title').textContent = `${n} 孔转盘独立演示参数（不联动蠕动泵）`;
  if ($('d-disp-lbl')) $('d-disp-lbl').textContent = `2~${n} 号孔每孔停留 (s):`;
}

window.setNumWells = (val) => {
  const n = Number(val) === 12 ? 12 : 10;
  if (n === cfg.numWells && dialBuilt) return;
  cfg.numWells = n;
  if (currentWell > n) currentWell = 1;
  vialFills = makeDefaultFills(n);
  tasks = makeDefaultTasks(n);
  dialBuilt = false;
  syncWellLabels();
  renderDiskSvg();
  renderBatchTable();
  localStorage.setItem(STORAGE_KEY, JSON.stringify(cfg));
  log(`已切换转盘规格为 ${n} 孔 (${stepDeg()}°/孔)。`);
};

function hydrateInputs() {
  applyLiquidToRuntime(cfg.activeLiquid);
  $('d-init').value = cfg.initHold;
  $('d-rinse').value = cfg.rinseWait;
  $('d-disp').value = cfg.dispenseWait;
  $('d-speed').value = cfg.diskSpeed;
  $('d-offset').value = cfg.offset;
  renderLiquidSelects();
  syncWellLabels();
  renderCalibHistory();
  if (!WebModbusBus.isSupported()) {
    const tip = $('browser-tip');
    tip.classList.remove('hidden');
    tip.textContent = '提示：当前浏览器不支持 Web Serial API（实机串口需使用桌面版 Chrome / Edge 并通过 HTTPS 或 localhost 打开）。您仍可勾选「模拟演示」体验全部功能。';
  }
}

function wellToAngle(w) {
  if (w < 1 || w > cfg.numWells) throw new Error(`孔号 ${w} 超出范围 (1~${cfg.numWells})`);
  return cfg.offset + (w - 1) * stepDeg();
}

function validateVol(v) {
  const n = Number(v);
  if (Number.isNaN(n) || n < 0 || n > cfg.maxVialMl) {
    throw new Error(`滴液体积 ${v} mL 超出安全范围 (0 ~ ${cfg.maxVialMl} mL)`);
  }
  return n;
}

// ---- Render Interactive N-Well SVG Turntable with Smooth Rotary Animation ----
function buildDiskSvgOnce() {
  const svg = $('disk-svg');
  const n = cfg.numWells;
  const sd = stepDeg();
  const R = 138, orbit = 96;
  let ticks = '';
  for (let i = 0; i < n; i++) {
    const ta = -Math.PI / 2 + (i * Math.PI * 2) / n;
    const x1 = Math.cos(ta) * (R + 4), y1 = Math.sin(ta) * (R + 4);
    const x2 = Math.cos(ta) * (R + 11), y2 = Math.sin(ta) * (R + 11);
    ticks += `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="rgba(148,163,184,0.45)" stroke-width="1.5"/>`;
  }
  let wells = '';
  for (let i = 0; i < n; i++) {
    const w = i + 1;
    const a = -Math.PI / 2 + (i * Math.PI * 2) / n;
    const x = Math.cos(a) * orbit, y = Math.sin(a) * orbit;
    const r = w === 1 ? (n === 12 ? 21 : 24) : (n === 12 ? 17.5 : 20);
    wells += `
      <g class="well-node" onclick="window.moveWell(${w})">
        <title>孔位 #${w} (${((w - 1) * sd).toFixed(0)}°) · 点击直接旋转定位</title>
        <circle id="wr-${w}" class="w-ring" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r}" fill="${w === 1 ? '#78350f' : '#090e1a'}" stroke="${w === 1 ? '#f59e0b' : '#475569'}" stroke-width="1.6"/>
        <circle id="wl-${w}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="0" fill="${w === 1 ? 'rgba(245,158,11,0.65)' : 'rgba(56,189,248,0.68)'}"/>
        <g id="wt-${w}" class="w-lbl" style="transform-origin:${x.toFixed(1)}px ${y.toFixed(1)}px">
          <text x="${x.toFixed(1)}" y="${(y + (w === 1 ? -2 : 4)).toFixed(1)}" text-anchor="middle" fill="#f8fafc" font-size="${w === 1 ? 10 : 11.5}" font-weight="700">${w}</text>
          ${w === 1 ? `<text x="${x.toFixed(1)}" y="${(y + 9.5).toFixed(1)}" text-anchor="middle" fill="#fde68a" font-size="8" font-weight="600">润洗</text>` : ''}
        </g>
      </g>
    `;
  }
  svg.innerHTML = `
    <defs>
      <radialGradient id="diskGrad" cx="45%" cy="35%" r="65%">
        <stop offset="0%" stop-color="#334155"/>
        <stop offset="100%" stop-color="#111827"/>
      </radialGradient>
    </defs>
    ${ticks}
    <polygon points="-10,-158 10,-158 0,-142" fill="#38bdf8" stroke="#e0f2fe" stroke-width="1"/>
    <text x="0" y="-170" text-anchor="middle" fill="#7dd3fc" font-size="11.5" font-weight="700">▼ 滴液嘴 (0° 基准)</text>
    <g id="web-dial-rotor">
      <circle cx="0" cy="0" r="${R}" fill="url(#diskGrad)" stroke="#64748b" stroke-width="2.5"/>
      <circle cx="0" cy="0" r="${orbit}" fill="none" stroke="rgba(148,163,184,0.16)" stroke-dasharray="4 4"/>
      ${wells}
    </g>
    <circle cx="0" cy="0" r="28" fill="#0b1120" stroke="#475569" stroke-width="2"/>
    <text id="web-c-well" x="0" y="-2" text-anchor="middle" fill="#f8fafc" font-size="14" font-weight="700" font-family="Consolas">#01</text>
    <text id="web-c-deg" x="0" y="13" text-anchor="middle" fill="#94a3b8" font-size="9.5" font-family="Consolas">0°</text>
  `;
  dialBuilt = true;
}

function renderDiskSvg() {
  if (!dialBuilt) buildDiskSvgOnce();
  const n = cfg.numWells;
  const targetDeg = (currentWell - 1) * stepDeg();
  const curMod = ((visualDeg % 360) + 360) % 360;
  let diff = targetDeg - curMod;
  if (diff > 180) diff -= 360;
  if (diff < -180) diff += 360;
  visualDeg += diff;

  const rotor = $('web-dial-rotor');
  if (rotor) rotor.style.transform = `rotate(${-visualDeg}deg)`;
  $('web-c-well').textContent = `#${String(currentWell).padStart(2, '0')}`;
  $('web-c-deg').textContent = `${wellToAngle(currentWell).toFixed(0)}°`;

  for (let i = 0; i < n; i++) {
    const w = i + 1, r = w === 1 ? (n === 12 ? 21 : 24) : (n === 12 ? 17.5 : 20), isAct = w === currentWell;
    const fillPct = Math.min(1, Math.max(0, vialFills[i] || 0));
    const ring = $(`wr-${w}`), liq = $(`wl-${w}`), lbl = $(`wt-${w}`);
    if (ring) {
      ring.setAttribute('stroke', isAct ? '#38bdf8' : (w === 1 ? '#f59e0b' : '#475569'));
      ring.setAttribute('stroke-width', isAct ? '3.5' : '1.6');
    }
    if (liq) liq.setAttribute('r', fillPct > 0.02 ? Math.max(5, (r - 3) * Math.sqrt(fillPct)).toFixed(1) : '0');
    if (lbl) lbl.style.transform = `rotate(${visualDeg}deg)`;
  }
  $('cur-well-badge').textContent = `当前 #${String(currentWell).padStart(2, '0')} · ${wellToAngle(currentWell).toFixed(1)}°`;
  $('d-well').textContent = `#${String(currentWell).padStart(2, '0')}`;
}

function renderBatchTable() {
  const tbody = $('batch-tbody');
  const sd = stepDeg();
  tbody.innerHTML = tasks.map((t, i) => `
    <tr>
      <td><strong>#${String(t.well).padStart(2, '0')} 样品瓶</strong></td>
      <td style="font-family:Consolas;color:var(--muted);">${((t.well - 1) * sd).toFixed(1)}°</td>
      <td><input type="number" step="0.1" min="0" max="3" value="${t.volume_ml}" style="width:92px;" onchange="window._setTask(${i},'volume_ml',this.value)"/></td>
      <td><input type="number" step="0.1" min="0" value="${t.wait_sec}" style="width:82px;" onchange="window._setTask(${i},'wait_sec',this.value)"/></td>
      <td id="tsk-st-${i}" style="font-weight:600;color:${t.status.includes('✓') ? '#4ade80' : (t.status.includes('注液') ? '#38bdf8' : (t.status.includes('中止') ? '#f87171' : '#94a3b8'))};">${t.status}</td>
    </tr>
  `).join('');
}

window._setTask = (idx, field, val) => { tasks[idx][field] = Number(val) || 0; };

window.setEdition = (pro) => {
  isPro = Boolean(pro);
  $('ed-pro').classList.toggle('active', isPro);
  $('ed-lite').classList.toggle('active', !isPro);
  document.querySelectorAll('.pro-only').forEach(el => el.classList.toggle('hidden', !isPro));
  if (!isPro) window.switchTab('dash');
};

window.switchTab = (name) => {
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.tab-pane').forEach(p => p.classList.toggle('hidden', p.id !== 'tab-' + name));
  if (name === 'sim3d') {
    const iframe = $('sim-iframe');
    if (!iframe.getAttribute('src')) {
      iframe.setAttribute('src', iframe.dataset.src || './sim3d.html');
    }
  }
};

window.toggleConnect = async () => {
  if (bus && bus.connected) {
    await bus.disconnect();
    bus = pump = turntable = null;
    $('btn-connect').innerHTML = '<svg class="icon" aria-hidden="true"><use href="#plug"/></svg> 连接总线';
    $('btn-connect').className = 'btn-blue';
    setConnBadge('', '未连接');
    resetTelemetryUI();
    log('已断开连接。');
    return;
  }
  try {
    const baudrate = Number($('baud-select').value);
    const simulate = $('chk-sim').checked;
    bus = new WebModbusBus(log);
    await bus.connect({ baudrate, simulate });
    if ($('chk-pump').checked) {
      pump = new ZDTWebMotor(bus, { slave: 1, mode: 2, lead: 360, subdivision: 16, stepAngle: 1.8, posDir: 'CCW' });
      await pump.configure();
    }
    if ($('chk-disk').checked) {
      turntable = new ZDTWebMotor(bus, { slave: 2, mode: 2, lead: 36, subdivision: 16, stepAngle: 1.8, posDir: 'CCW' });
      await turntable.configure();
    }
    $('btn-connect').textContent = '断开连接';
    $('btn-connect').className = 'btn-green';
    setConnBadge(simulate ? 'sim' : 'live', simulate ? '模拟演示中' : `串口已连 @ ${baudrate}`);
    await window.readTelemetry();
  } catch (err) {
    if (bus) await bus.disconnect();
    bus = pump = turntable = null;
    setConnBadge('', '未连接');
    log(`[连接失败] ${err.message}`);
    alert(`连接失败：${err.message}`);
  }
};

async function runLocked(fn) {
  if ((!bus || !bus.connected) && $('chk-sim').checked) {
    await window.toggleConnect();
  }
  if (!bus || !bus.connected) { alert('请先点击右上角「🔌 连接总线」（无硬件可勾选「模拟演示」）。'); return; }
  if (busy) { alert('当前任务正在执行中，请稍候或点击急停。'); return; }
  busy = true; stopFlag = false;
  try {
    await fn();
  } catch (err) {
    log(`[异常] ${err.message}`);
    alert(err.message);
  } finally {
    busy = false;
    await window.readTelemetry();
  }
}

async function waitInterruptible(sec) {
  const end = performance.now() + sec * 1000;
  while (performance.now() < end) {
    if (stopFlag) throw new Error('已手动中止');
    await sleep(40);
  }
}

function updateMotorCard(prefix, s) {
  if (!s) {
    $(`${prefix}-v`).textContent = '--';
    $(`${prefix}-ma`).textContent = '--';
    $(`${prefix}-deg`).textContent = '--';
    $(`${prefix}-flag`).className = 'badge badge-off';
    $(`${prefix}-flag`).textContent = '未启用';
    return;
  }
  $(`${prefix}-v`).textContent = `${s.voltageV.toFixed(1)}V`;
  $(`${prefix}-ma`).textContent = `${s.currentMa}mA`;
  $(`${prefix}-deg`).textContent = `${s.posDeg.toFixed(1)}°`;
  const stalled = s.flags.stall || s.flags.stallProtect;
  $(`${prefix}-flag`).className = 'badge ' + (stalled ? 'badge-err' : 'badge-ok');
  $(`${prefix}-flag`).textContent = stalled ? '堵转告警!' : (s.flags.inPosition ? '到位就绪' : '运转中');
}

window.readTelemetry = async () => {
  if (!bus || !bus.connected || busy) return;
  try {
    updateMotorCard('p', pump ? await pump.status() : null);
    updateMotorCard('d', turntable ? await turntable.status() : null);
  } catch (_) {}
};

async function _moveWell(w, settle = true) {
  if (!turntable) throw new Error('转盘 (ID=2) 未连接');
  const ang = wellToAngle(w);
  log(`转盘 -> #${String(w).padStart(2, '0')} 孔 (${ang.toFixed(1)}°)`);
  await turntable.move(ang, cfg.diskSpeed, 20, true, () => stopFlag);
  currentWell = w;
  renderDiskSvg();
  if (settle) await waitInterruptible(cfg.settleSec);
}

async function _dispense(volMl, suckBack = true, waitDrip = true) {
  if (!pump) throw new Error('蠕动泵 (ID=1) 未连接');
  const vol = validateVol(volMl);
  if (vol === 0) return;
  log(`蠕动泵定量滴液 ${vol.toFixed(2)} mL...`);
  await pump.move(360 * cfg.revsPerMl * vol, cfg.pumpSpeed, 30, false, () => stopFlag);
  if (suckBack && cfg.suckBackMl > 0) {
    await pump.move(-360 * cfg.revsPerMl * cfg.suckBackMl, cfg.pumpSpeed, 30, false, () => stopFlag);
  }
  vialFills[currentWell - 1] = Math.min(1, vialFills[currentWell - 1] + vol / 3.0);
  renderDiskSvg();
  if (waitDrip) await waitInterruptible(cfg.dripWaitSec);
}

window.doZero = () => runLocked(async () => {
  if (turntable) { await turntable.zero(); currentWell = 1; }
  if (pump) await pump.zero();
  renderDiskSvg();
  log('已完成双电机软清零 (#1 润洗孔 = 0.0°)。');
});

window.moveWell = (w) => runLocked(() => _moveWell(w, true));
window.moveNextWell = () => window.moveWell((currentWell % cfg.numWells) + 1);
window.doDispense = () => runLocked(() => _dispense($('dash-vol').value, $('dash-sb').checked, true));
window.doCalibDispense = () => runLocked(() => _dispense(1.0, false, true));
window.doPreflush = () => runLocked(async () => {
  if (!pump) throw new Error('蠕动泵 (ID=1) 未连接');
  log('蠕动泵排空预充 2.0 mL...');
  await pump.move(360 * cfg.revsPerMl * 2.0, cfg.preflushSpeed, 30, false, () => stopFlag);
});
window.doPumpRev = (revs) => runLocked(async () => {
  if (!pump) throw new Error('蠕动泵 (ID=1) 未连接');
  log(`蠕动泵转动 ${revs > 0 ? '+1' : '-1'} 圈...`);
  await pump.move(360 * revs, 360, 20, false, () => stopFlag);
});
window.doPumpJog = (spd) => runLocked(async () => {
  if (!pump) throw new Error('蠕动泵 (ID=1) 未连接');
  await pump.jog(spd, 30);
  log(`蠕动泵连续点动 ${spd}°/s`);
});
window.stopPumpOnly = () => runLocked(async () => {
  if (pump) { await pump.forceStop(); log('蠕动泵已停止。'); }
});

window.runTurntableDemo = () => runLocked(async () => {
  saveSettings();
  if (!turntable) throw new Error('转盘 (ID=2) 未连接');
  await turntable.zero(); currentWell = 1; renderDiskSvg();
  log(`[独立演示 · ${cfg.numWells}孔] 回零停顿 ${cfg.initHold}s -> #01 润洗孔停留 ${cfg.rinseWait}s...`);
  await waitInterruptible(cfg.initHold);
  await waitInterruptible(cfg.rinseWait);
  for (let w = 2; w <= cfg.numWells; w++) {
    await _moveWell(w, true);
    log(`[独立演示] #${String(w).padStart(2, '0')} 孔停留 ${cfg.dispenseWait}s (模拟注液)...`);
    await waitInterruptible(cfg.dispenseWait);
  }
  await _moveWell(1, false);
  log(`[独立演示] ${cfg.numWells} 孔转盘演示完成！`);
});

window.runBatchTasks = () => runLocked(async () => {
  for (const t of tasks) { validateVol(t.volume_ml); wellToAngle(t.well); t.status = '排队中'; }
  renderBatchTable();
  $('dash-prog').max = $('batch-prog').max = tasks.length;
  $('dash-prog').value = $('batch-prog').value = 0;

  try {
    if ($('quick-preflush').checked) {
      await _moveWell(1, true);
      if (pump) await pump.move(360 * cfg.revsPerMl * 2.0, cfg.preflushSpeed, 30, false, () => stopFlag);
    }
    for (let i = 0; i < tasks.length; i++) {
      const t = tasks[i];
      t.status = '注液中...'; renderBatchTable();
      await _moveWell(t.well, true);
      await _dispense(t.volume_ml, true, true);
      if (t.wait_sec > 0) await waitInterruptible(t.wait_sec);
      t.status = '✓ 完成'; renderBatchTable();
      $('dash-prog').value = $('batch-prog').value = i + 1;
    }
    await _moveWell(1, false);
    log(`全部 ${tasks.length} 孔批量分液完成！`);
  } catch (err) {
    tasks.forEach(t => {
      if (t.status === '注液中...' || t.status === '排队中') t.status = '已中止';
    });
    renderBatchTable();
    throw err;
  }
});

window.applyFillAlgo = (algo) => {
  const clamp = (v) => Number(Math.max(0, Math.min(3.0, v)).toFixed(2));
  const vStart = clamp(Number($('fill-start')?.value ?? 0.5));
  const vEnd = clamp(Number($('fill-end')?.value ?? 2.5));
  const waitSec = Math.max(0, Number($('fill-wait')?.value ?? 0.5));
  const cnt = tasks.length;
  if (!cnt) return;

  if (algo === 'reverse') {
    const vols = tasks.map(t => t.volume_ml).reverse();
    tasks.forEach((t, i) => { t.volume_ml = vols[i]; t.status = '待命'; });
    log('已翻转当前任务表注液体积顺序。');
  } else {
    tasks.forEach((t, i) => {
      let vol = vStart;
      if (algo === 'uniform') {
        vol = vStart;
      } else if (algo === 'linear_asc') {
        vol = cnt > 1 ? vStart + ((vEnd - vStart) * i) / (cnt - 1) : vStart;
      } else if (algo === 'linear_desc') {
        vol = cnt > 1 ? vEnd + ((vStart - vEnd) * i) / (cnt - 1) : vEnd;
      } else if (algo === 'geometric') {
        const s = Math.max(0.05, vStart), e = Math.max(0.05, vEnd);
        vol = cnt > 1 ? s * Math.pow(e / s, i / (cnt - 1)) : s;
      } else if (algo === 'triplicate') {
        const groups = Math.max(1, Math.ceil(cnt / 3));
        const g = Math.floor(i / 3);
        vol = groups > 1 ? vStart + ((vEnd - vStart) * g) / (groups - 1) : vStart;
      } else if (algo === 'zero') {
        vol = 0;
      }
      t.volume_ml = clamp(vol);
      t.wait_sec = waitSec;
      t.status = '待命';
    });
    const names = {
      uniform: `统一等量 (${vStart} mL)`,
      linear_asc: `等差递增 (${vStart}~${vEnd} mL)`,
      linear_desc: `等差递减 (${vEnd}~${vStart} mL)`,
      geometric: `等比梯度 (${Math.max(0.05, vStart)}~${Math.max(0.05, vEnd)} mL)`,
      triplicate: `三平行分组 (${vStart}~${vEnd} mL)`,
      zero: '全部清零 (0 mL)',
    };
    log(`已按「${names[algo] || algo}」填充 ${cnt} 孔任务表。`);
  }
  renderBatchTable();
  window.closeMenus();
};
window.fillGradient = () => window.applyFillAlgo('linear_asc');

window.importCsvFile = async (e) => {
  const file = e.target.files[0]; if (!file) return;
  const text = await file.text();
  const lines = text.trim().split(/\r?\n/).slice(1);
  const map = {};
  for (const line of lines) {
    const [w, v, wt] = line.split(',').map(s => s.trim());
    if (w) map[Number(w)] = { vol: Number(v) || 0, wait: Number(wt) || 0 };
  }
  tasks.forEach(t => { if (map[t.well]) { t.volume_ml = map[t.well].vol; t.wait_sec = map[t.well].wait; t.status = '待命'; } });
  renderBatchTable();
  log(`已导入 CSV: ${file.name}`);
};

window.exportCsvFile = () => {
  const csv = 'well,volume_ml,wait_sec\n' + tasks.map(t => `${t.well},${t.volume_ml},${t.wait_sec}`).join('\n') + '\n';
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
  a.download = 'task.csv'; a.click();
};

const CALIB_HISTORY_KEY = 'sushi_calib_history_v1';
let calibHistory = [];
try {
  const rawHist = JSON.parse(localStorage.getItem(CALIB_HISTORY_KEY) || '[]');
  if (Array.isArray(rawHist)) calibHistory = rawHist;
} catch { calibHistory = []; }

function saveCalibHistory() {
  localStorage.setItem(CALIB_HISTORY_KEY, JSON.stringify(calibHistory));
}

function fmtDateTime(d = new Date()) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
}

window.renderCalibHistory = () => {
  const tbody = $('cal-hist-tbody');
  if (!tbody) return;
  const mode = $('cal-hist-filter')?.value || 'current';
  const rows = calibHistory
    .map((r, idx) => ({ ...r, _idx: idx }))
    .filter(r => mode === 'all' || r.liquidKey === cfg.activeLiquid);

  const n = rows.length;
  if ($('cal-stat-n')) $('cal-stat-n').textContent = String(n);
  if (n > 0) {
    const vols = rows.map(r => Number(r.volReal));
    const mean = vols.reduce((a, b) => a + b, 0) / n;
    const avgErr = (mean - 1.0) * 100;
    if ($('cal-stat-mean')) $('cal-stat-mean').textContent = `${mean.toFixed(4)} mL`;
    if ($('cal-stat-err')) $('cal-stat-err').textContent = `${avgErr >= 0 ? '+' : ''}${avgErr.toFixed(2)}%`;
    if (n >= 2) {
      const variance = vols.reduce((acc, v) => acc + (v - mean) ** 2, 0) / (n - 1);
      const sd = Math.sqrt(variance);
      const rsd = mean > 0 ? (sd / mean) * 100 : 0;
      if ($('cal-stat-rsd')) $('cal-stat-rsd').textContent = `${rsd.toFixed(2)}%`;
    } else if ($('cal-stat-rsd')) {
      $('cal-stat-rsd').textContent = '-- (需≥2次)';
    }
  } else {
    if ($('cal-stat-mean')) $('cal-stat-mean').textContent = '--';
    if ($('cal-stat-err')) $('cal-stat-err').textContent = '--';
    if ($('cal-stat-rsd')) $('cal-stat-rsd').textContent = '--';
  }

  if (n === 0) {
    tbody.innerHTML = '<tr><td colspan="10" style="text-align:center;color:var(--muted);padding:18px;">暂无标定记录，点击上方「计算并保存到配方」后将自动记录。</td></tr>';
    return;
  }

  tbody.innerHTML = rows.map((r, i) => {
    const errNum = Number(r.errPct);
    const errStr = `${errNum >= 0 ? '+' : ''}${errNum.toFixed(2)}%`;
    const errColor = Math.abs(errNum) <= 2.0 ? '#16a34a' : '#dc2626';
    return `<tr>
      <td>${i + 1}</td>
      <td style="font-family:Consolas;font-size:11.5px;white-space:nowrap;">${r.time}</td>
      <td>${r.liquidName}</td>
      <td style="font-family:Consolas;">${Number(r.density).toFixed(4)}</td>
      <td style="font-family:Consolas;">${Number(r.oldRevs).toFixed(4)}</td>
      <td style="font-family:Consolas;">${Number(r.massG).toFixed(4)}</td>
      <td style="font-family:Consolas;">${Number(r.volReal).toFixed(4)}</td>
      <td style="font-family:Consolas;font-weight:600;color:${errColor};">${errStr}</td>
      <td style="font-family:Consolas;font-weight:600;">${Number(r.newRevs).toFixed(4)}</td>
      <td><button style="padding:2px 7px;font-size:11px;" onclick="deleteCalibRow(${r._idx})">删除</button></td>
    </tr>`;
  }).join('');
};

window.deleteCalibRow = (idx) => {
  if (idx < 0 || idx >= calibHistory.length) return;
  calibHistory.splice(idx, 1);
  saveCalibHistory();
  renderCalibHistory();
};

window.clearCalibHistory = () => {
  const mode = $('cal-hist-filter')?.value || 'current';
  const label = mode === 'all' ? '全部液体的所有标定记录' : `当前液体 [${cfg.liquidPresets[cfg.activeLiquid]?.name}] 的标定记录`;
  if (!confirm(`确定要清空${label}吗？此操作不可撤销。`)) return;
  if (mode === 'all') {
    calibHistory = [];
  } else {
    calibHistory = calibHistory.filter(r => r.liquidKey !== cfg.activeLiquid);
  }
  saveCalibHistory();
  renderCalibHistory();
  log(`已清空${label}。`);
};

window.exportCalibCsv = () => {
  const mode = $('cal-hist-filter')?.value || 'current';
  const rows = calibHistory.filter(r => mode === 'all' || r.liquidKey === cfg.activeLiquid);
  if (!rows.length) { alert('当前没有可导出的标定记录。'); return; }
  const header = '序号,标定时间,液体名称,密度(g/mL),标定前revs_per_ml,天平实测质量(g),折算实测体积(mL),相对误差(%),标定后revs_per_ml';
  const lines = rows.map((r, i) => [
    i + 1,
    r.time,
    `"${String(r.liquidName).replace(/"/g, '""')}"`,
    Number(r.density).toFixed(4),
    Number(r.oldRevs).toFixed(4),
    Number(r.massG).toFixed(4),
    Number(r.volReal).toFixed(4),
    Number(r.errPct).toFixed(2),
    Number(r.newRevs).toFixed(4),
  ].join(','));
  const csv = '\uFEFF' + [header, ...lines].join('\r\n') + '\r\n';
  const today = new Date().toISOString().slice(0, 10);
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
  a.download = `calibration_history_${today}.csv`;
  a.click();
  log(`已导出 ${rows.length} 条标定记录至 calibration_history_${today}.csv`);
};

window.toggleMenu = (id, ev) => {
  if (ev) ev.stopPropagation();
  document.querySelectorAll('.menu-pop').forEach(m => {
    if (m.id === id) m.classList.toggle('hidden');
    else m.classList.add('hidden');
  });
};
window.closeMenus = () => {
  document.querySelectorAll('.menu-pop').forEach(m => m.classList.add('hidden'));
};
document.addEventListener('click', () => window.closeMenus());

window.importCalibCsv = async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  const text = (await file.text()).replace(/^\uFEFF/, '');
  const lines = text.trim().split(/\r?\n/).slice(1);
  let added = 0;
  for (const line of lines) {
    if (!line.trim()) continue;
    const cols = line.split(',').map(s => s.trim().replace(/^"|"$/g, ''));
    if (cols.length < 9) continue;
    const [, time, liquidName, density, oldRevs, massG, volReal, errPct, newRevs] = cols;
    const matchedKey = Object.keys(cfg.liquidPresets).find(k => cfg.liquidPresets[k].name === liquidName) || cfg.activeLiquid;
    calibHistory.push({
      time: time || fmtDateTime(),
      liquidKey: matchedKey,
      liquidName: liquidName || cfg.liquidPresets[matchedKey].name,
      density: Number(density) || 1.0,
      oldRevs: Number(oldRevs) || 0,
      massG: Number(massG) || 0,
      volReal: Number(volReal) || 0,
      errPct: Number(errPct) || 0,
      newRevs: Number(newRevs) || 0,
    });
    added++;
  }
  saveCalibHistory();
  renderCalibHistory();
  log(`已导入 ${added} 条标定记录 (${file.name})`);
  alert(`已成功导入 ${added} 条标定历史记录！`);
};

window.exportParamsJson = () => {
  const payload = {
    version: 1,
    exportedAt: fmtDateTime(),
    numWells: cfg.numWells,
    diskSpeed: cfg.diskSpeed,
    offset: cfg.offset,
    activeLiquid: cfg.activeLiquid,
    liquidPresets: cfg.liquidPresets,
  };
  const today = new Date().toISOString().slice(0, 10);
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' }));
  a.download = `sushi_params_${today}.json`;
  a.click();
  log(`已导出液体与系统参数至 sushi_params_${today}.json`);
};

window.importParamsJson = async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    if (data.liquidPresets && typeof data.liquidPresets === 'object') {
      Object.keys(cfg.liquidPresets).forEach(k => {
        if (data.liquidPresets[k]) {
          const src = data.liquidPresets[k];
          cfg.liquidPresets[k] = {
            ...cfg.liquidPresets[k],
            name: src.name ?? cfg.liquidPresets[k].name,
            density: Number(src.density ?? cfg.liquidPresets[k].density),
            revsPerMl: Number(src.revsPerMl ?? src.revs_per_ml ?? cfg.liquidPresets[k].revsPerMl),
            pumpSpeed: Number(src.pumpSpeed ?? src.pump_speed ?? cfg.liquidPresets[k].pumpSpeed),
            suckBackMl: Number(src.suckBackMl ?? src.suck_back_ml ?? cfg.liquidPresets[k].suckBackMl),
            dripWaitSec: Number(src.dripWaitSec ?? src.drip_wait_sec ?? cfg.liquidPresets[k].dripWaitSec),
          };
        }
      });
    }
    if (data.activeLiquid && cfg.liquidPresets[data.activeLiquid]) cfg.activeLiquid = data.activeLiquid;
    if (data.numWells === 10 || data.numWells === 12) window.setNumWells(data.numWells);
    if (data.diskSpeed) cfg.diskSpeed = Number(data.diskSpeed);
    if (data.offset !== undefined) cfg.offset = Number(data.offset);
    applyLiquidToRuntime(cfg.activeLiquid);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(cfg));
    hydrateInputs();
    log(`已导入参数配方文件：${file.name}`);
    alert('已成功导入参数与液体配方并生效！');
  } catch (err) {
    alert(`参数文件格式无效：${err.message}`);
  }
};

window.applyCalibration = () => {
  const oldR = Number($('cal-revs').value);
  const density = Number($('cal-density')?.value) || 1.0;
  const rawMass = String($('cal-mass').value || '').trim();
  if (!rawMass) {
    window.saveLiquidPreset(false);
    return;
  }
  const m = Number(rawMass);
  if (!m || m <= 0) { alert('请输入大于 0 的天平实测质量 m (g)。'); return; }
  if (!density || density <= 0) { alert('请输入大于 0 的液体密度 ρ (g/mL)。'); return; }
  const volReal = m / density;
  const newR = Number((oldR / volReal).toFixed(4));
  const errNum = Number(((volReal - 1.0) * 100).toFixed(2));
  const errPct = `${errNum >= 0 ? '+' : ''}${errNum.toFixed(2)}`;
  $('cal-revs').value = newR;
  const p = cfg.liquidPresets[cfg.activeLiquid];
  p.density = density;
  p.revsPerMl = newR;
  p.pumpSpeed = Number($('cal-speed')?.value) || p.pumpSpeed;
  p.suckBackMl = Math.max(0, Number($('cal-suck')?.value) ?? p.suckBackMl);
  p.dripWaitSec = Math.max(0, Number($('cal-drip')?.value) ?? p.dripWaitSec);
  applyLiquidToRuntime(cfg.activeLiquid);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(cfg));
  calibHistory.push({
    time: fmtDateTime(),
    liquidKey: cfg.activeLiquid,
    liquidName: p.name,
    density: Number(density.toFixed(4)),
    oldRevs: Number(oldR.toFixed(4)),
    massG: Number(m.toFixed(4)),
    volReal: Number(volReal.toFixed(4)),
    errPct: errNum,
    newRevs: newR,
  });
  saveCalibHistory();
  renderCalibHistory();
  log(`[标定 · ${p.name}] m=${m}g, ρ=${density}g/mL -> V实测=${volReal.toFixed(4)}mL (误差 ${errPct}%) -> 新 revs_per_ml=${newR}`);
  alert(`标定完成 [${p.name}]！\n实测体积 V = ${volReal.toFixed(4)} mL（误差 ${errPct}%）\n新的 revs_per_ml = ${newR}，已保存并记录至历史表。`);
};

window.changeMotorId = () => runLocked(async () => {
  const oldId = Number($('old-id').value), newId = Number($('new-id').value);
  if (!confirm(`确定将总线上 ID=${oldId} 的电机地址改为 ID=${newId} 吗？\n（请确认当前只接了这一台电机）`)) return;
  await bus.writeRegisters(oldId, 0xae, [0x4b01, newId << 8]);
  log(`已发送改 ID 指令: ${oldId} -> ${newId}，请断电重启电机。`);
  alert(`已写入新 ID=${newId}，请断电重启电机生效。`);
});

window.releaseStalls = () => runLocked(async () => {
  if (pump) await pump.releaseStall();
  if (turntable) await turntable.releaseStall();
  log('已解除所有已连接电机的堵转保护。');
});

window.emergencyStop = async () => {
  stopFlag = true;
  let changed = false;
  tasks.forEach(t => {
    if (t.status === '注液中...' || t.status === '排队中') {
      t.status = '已中止';
      changed = true;
    }
  });
  if (changed) renderBatchTable();
  if (pump) try { await pump.forceStop(); } catch (_) {}
  if (turntable) try { await turntable.forceStop(); } catch (_) {}
  log('!!! 已触发紧急急停 (ID=1 & ID=2) !!!');
};

window.saveSettings = saveSettings;
window.clearLogs = () => { $('log-box').textContent = ''; };
window.exportLogs = () => {
  const txt = $('log-box').textContent || '';
  const now = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  const dateStr = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  const m = txt.match(/\[(\d{2}):(\d{2}):(\d{2})\]/);
  const timeSuffix = m ? `${m[1]}-${m[2]}-${m[3]}` : `${pad(now.getHours())}-${pad(now.getMinutes())}-${pad(now.getSeconds())}`;
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([txt], { type: 'text/plain;charset=utf-8' }));
  a.download = `sushi_modbus_log_${dateStr}_${timeSuffix}.txt`;
  a.click();
};

$('chk-sim').addEventListener('change', async (e) => {
  if (e.target.checked) {
    if (!bus || !bus.connected) await window.toggleConnect();
  } else if (bus && bus.connected && bus.simulate) {
    await window.toggleConnect();
  }
});

hydrateInputs();
renderDiskSvg();
renderBatchTable();
if ($('chk-sim').checked) {
  window.toggleConnect();
}
