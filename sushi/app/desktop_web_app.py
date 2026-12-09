"""
Precision Lab Instrument Desktop Shell for cc牌回转寿司(3店) EXEs.
Runs a local threaded HTTP API backed by Win32 motor_core.SushiAppController
and launches a razor-sharp HiDPI native app window (Edge/Chrome --app mode).
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlparse
import webbrowser

from motor_core import SushiAppController, list_com_ports

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>__TITLE__</title>
  <style>
    :root {
      --bg: #09090b;
      --bg-glow: radial-gradient(ellipse 80% 50% at 50% -10%, rgba(59, 130, 246, 0.12), transparent);
      --panel: #111318;
      --panel-2: #171a21;
      --panel-hover: #1e222b;
      --border: rgba(255, 255, 255, 0.08);
      --border-hi: rgba(255, 255, 255, 0.16);
      --text: #f4f4f5;
      --text-2: #a1a1aa;
      --text-3: #71717a;
      --accent: #3b82f6;
      --accent-hover: #2563eb;
      --ok: #10b981;
      --warn: #f59e0b;
      --danger: #ef4444;
      --radius: 12px;
      --mono: "Cascadia Mono", "JetBrains Mono", Consolas, monospace;
      --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body { height: 100%; overflow: hidden; }
    body {
      font-family: var(--sans);
      background: var(--bg);
      background-image: var(--bg-glow);
      color: var(--text);
      display: flex;
      flex-direction: column;
      -webkit-font-smoothing: antialiased;
      user-select: none;
    }

    /* Top Command Bar */
    header {
      height: 56px;
      padding: 0 18px;
      background: rgba(17, 19, 24, 0.92);
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-shrink: 0;
    }
    .brand { display: flex; align-items: center; gap: 10px; }
    .brand-icon {
      width: 30px; height: 30px; border-radius: 8px;
      background: linear-gradient(135deg, #1d4ed8, #0284c7);
      display: grid; place-items: center; font-size: 15px;
      box-shadow: inset 0 1px 0 rgba(255,255,255,0.25), 0 2px 10px rgba(37,99,235,0.35);
    }
    .brand-title { font-size: 14px; font-weight: 600; letter-spacing: 0.2px; }
    .edition-chip {
      font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px;
      background: rgba(255,255,255,0.06); color: var(--text-2); border: 1px solid var(--border);
    }
    .status-chip {
      display: inline-flex; align-items: center; gap: 6px;
      font-size: 11.5px; padding: 3px 10px; border-radius: 999px;
      background: rgba(255,255,255,0.04); color: var(--text-2); border: 1px solid var(--border);
    }
    .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--text-3); }
    .status-chip.on { color: #6ee7b7; border-color: rgba(16,185,129,0.3); background: rgba(16,185,129,0.08); }
    .status-chip.on .dot { background: var(--ok); box-shadow: 0 0 8px var(--ok); }
    .status-chip.sim { color: #fcd34d; border-color: rgba(245,158,11,0.3); background: rgba(245,158,11,0.08); }
    .status-chip.sim .dot { background: var(--warn); box-shadow: 0 0 8px var(--warn); }

    .controls { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    select, input[type="number"], input[type="text"] {
      background: #0c0e13; color: var(--text);
      border: 1px solid var(--border-hi); border-radius: 8px;
      padding: 6px 10px; font-size: 12.5px; font-family: var(--mono);
      outline: none; transition: border-color 0.15s;
    }
    select:focus, input:focus { border-color: var(--accent); }
    .chk-pill {
      display: inline-flex; align-items: center; gap: 5px;
      padding: 5px 9px; border-radius: 8px; font-size: 12px; color: var(--text-2);
      background: rgba(255,255,255,0.03); border: 1px solid var(--border); cursor: pointer;
    }
    .chk-pill input { accent-color: var(--accent); }
    .chk-pill.warn { color: #fcd34d; }

    button {
      background: var(--panel-2); color: var(--text);
      border: 1px solid var(--border-hi); border-radius: 8px;
      padding: 6px 13px; font-size: 12.5px; font-weight: 500;
      cursor: pointer; transition: all 0.15s ease;
      display: inline-flex; align-items: center; justify-content: center; gap: 6px;
    }
    button:hover { background: var(--panel-hover); border-color: rgba(255,255,255,0.26); }
    button:active { transform: scale(0.98); }
    .btn-primary {
      background: var(--accent); border-color: transparent; color: #fff; font-weight: 600;
      box-shadow: inset 0 1px 0 rgba(255,255,255,0.2), 0 2px 10px rgba(59,130,246,0.3);
    }
    .btn-primary:hover { background: var(--accent-hover); }
    .btn-ok {
      background: rgba(16, 185, 129, 0.16); border-color: rgba(16, 185, 129, 0.45); color: #6ee7b7; font-weight: 600;
    }
    .btn-ok:hover { background: rgba(16, 185, 129, 0.25); }
    .btn-estop {
      background: rgba(239, 68, 68, 0.16); border-color: rgba(239, 68, 68, 0.5); color: #fca5a5; font-weight: 600;
    }
    .btn-estop:hover { background: var(--danger); color: #fff; border-color: var(--danger); box-shadow: 0 0 16px rgba(239,68,68,0.45); }
    .btn-subtle { background: transparent; border-color: var(--border); color: var(--text-2); }
    .btn-subtle:hover { color: var(--text); background: rgba(255,255,255,0.05); }
    .hidden { display: none !important; }

    /* App Body Shell */
    .shell { flex: 1; display: flex; min-height: 0; overflow: hidden; }
    .sidebar {
      width: 196px; flex-shrink: 0;
      background: rgba(17, 19, 24, 0.72);
      border-right: 1px solid var(--border);
      padding: 14px 10px;
      display: flex; flex-direction: column; gap: 4px;
    }
    .nav-item {
      width: 100%; justify-content: flex-start; padding: 9px 12px;
      background: transparent; border: 1px solid transparent; color: var(--text-2);
      font-size: 13px; border-radius: 9px;
    }
    .nav-item:hover { background: rgba(255,255,255,0.04); color: var(--text); }
    .nav-item.active {
      background: rgba(59, 130, 246, 0.14); color: #93c5fd;
      border-color: rgba(59, 130, 246, 0.28); font-weight: 600;
    }
    .nav-footer { margin-top: auto; padding-top: 10px; border-top: 1px solid var(--border); display: flex; flex-direction: column; gap: 6px; }

    main { flex: 1; padding: 16px 18px; overflow-y: auto; display: flex; flex-direction: column; min-height: 0; }
    .pane { flex: 1; display: flex; flex-direction: column; gap: 14px; min-height: 0; }
    .grid-main { flex: 1; display: grid; grid-template-columns: 440px 1fr; gap: 16px; min-height: 0; }
    @media (max-width: 960px) { .grid-main { grid-template-columns: 1fr; } }

    .col-stack { display: flex; flex-direction: column; gap: 14px; min-height: 0; }
    .card {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 16px;
      box-shadow: inset 0 1px 0 rgba(255,255,255,0.03), 0 8px 24px rgba(0,0,0,0.28);
      display: flex; flex-direction: column; gap: 12px;
    }
    .card.grow { flex: 1; min-height: 0; }
    .card-hd { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .card-title { font-size: 13px; font-weight: 600; color: var(--text); letter-spacing: 0.2px; }
    .card-sub { font-size: 11.5px; color: var(--text-3); font-family: var(--mono); }
    .row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }

    /* Volume Quick Presets */
    .preset-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; }
    .preset-btn { padding: 6px 0; font-family: var(--mono); font-size: 12px; color: var(--text-2); background: #0c0e13; border-color: var(--border); }
    .preset-btn.active { border-color: var(--accent); color: #93c5fd; background: rgba(59,130,246,0.12); }

    /* Telemetry Strip */
    .tel-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .tel-card {
      background: #0c0e13; border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px;
      display: flex; flex-direction: column; gap: 8px;
    }
    .tel-hd { display: flex; justify-content: space-between; align-items: center; font-size: 11.5px; color: var(--text-2); font-weight: 600; }
    .tel-nums { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
    .metric { background: rgba(255,255,255,0.025); border-radius: 6px; padding: 5px 6px; text-align: center; }
    .metric .k { font-size: 10px; color: var(--text-3); }
    .metric .v { font-size: 12.5px; font-family: var(--mono); font-weight: 600; margin-top: 2px; font-variant-numeric: tabular-nums; }

    /* High-DPI Vector Turntable Stage */
    .dial-stage {
      flex: 1; min-height: 320px;
      background: radial-gradient(circle at 50% 50%, #151923 0%, #0b0d12 100%);
      border: 1px solid var(--border); border-radius: 11px;
      display: grid; place-items: center; padding: 12px;
    }
    .dial-stage svg { width: 100%; max-width: 460px; max-height: 440px; height: auto; }
    .well-g { cursor: pointer; }
    .well-g:hover .well-ring { stroke: #60a5fa !important; }
    #dial-rotor { transition: transform 0.58s cubic-bezier(0.22, 1, 0.36, 1); transform-origin: 0px 0px; }
    .well-label { transition: transform 0.58s cubic-bezier(0.22, 1, 0.36, 1); }

    /* 10-Well Pill Grid */
    .well-strip { display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; }
    .well-pill {
      padding: 7px 4px; border-radius: 8px; font-family: var(--mono); font-size: 11.5px;
      background: #0c0e13; border: 1px solid var(--border); color: var(--text-2);
      flex-direction: column; gap: 1px;
    }
    .well-pill .deg { font-size: 10px; color: var(--text-3); }
    .well-pill.rinse { border-color: rgba(245,158,11,0.35); color: #fcd34d; }
    .well-pill.active { background: rgba(59,130,246,0.18); border-color: var(--accent); color: #fff; font-weight: 600; }

    /* Progress & Log */
    .prog-track { width: 100%; height: 6px; background: #0c0e13; border-radius: 999px; overflow: hidden; border: 1px solid var(--border); }
    .prog-fill { height: 100%; width: 0%; background: linear-gradient(90deg, #2563eb, #10b981); transition: width 0.25s ease; }
    .log-stream {
      flex: 1; min-height: 90px; overflow-y: auto;
      background: #07080c; border: 1px solid var(--border); border-radius: 9px;
      padding: 9px 11px; font-family: var(--mono); font-size: 11.5px; line-height: 1.55;
      color: var(--text-2); user-select: text; white-space: pre-wrap;
    }

    /* Table */
    table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
    th, td { padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }
    th { color: var(--text-3); font-size: 11.5px; font-weight: 600; }
    .form-grid { display: grid; grid-template-columns: 200px 140px; gap: 10px 14px; align-items: center; font-size: 13px; color: var(--text-2); }
    .hint { font-size: 12px; color: var(--text-3); line-height: 1.55; }
    ::-webkit-scrollbar { width: 6px; height: 6px; }
    ::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.14); border-radius: 999px; }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <div class="brand-icon">🍣</div>
      <span class="brand-title">cc牌回转寿司(3店)</span>
      <span class="edition-chip" id="ed-label">__EDITION_LABEL__</span>
      <span class="status-chip" id="conn-chip"><i class="dot"></i><span>未连接</span></span>
    </div>

    <div class="controls">
      <select id="sel-port" style="width:94px;"></select>
      <button class="btn-subtle" style="padding:6px 9px;" onclick="refreshPorts()" title="刷新串口">↻</button>
      <select id="sel-baud" style="width:94px;">
        <option value="115200">115200</option>
        <option value="9600">9600</option>
        <option value="57600">57600</option>
      </select>
      <label class="chk-pill"><input id="chk-pump" type="checkbox" checked />蠕动泵</label>
      <label class="chk-pill"><input id="chk-disk" type="checkbox" checked />转盘</label>
      <label class="chk-pill warn"><input id="chk-sim" type="checkbox" onchange="onSimToggle()" />模拟</label>
      <button id="btn-conn" class="btn-primary" onclick="toggleConnect()">连接设备</button>
      <button class="btn-estop" onclick="apiCall('/api/estop')">紧急急停</button>
    </div>
  </header>

  <div class="shell">
    <!-- Pro Edition Left Sidebar -->
    <aside id="pro-sidebar" class="sidebar __SIDEBAR_CLASS__">
      <button class="nav-item active" data-tab="dash" onclick="switchTab('dash')">🎛 操控台</button>
      <button class="nav-item" data-tab="batch" onclick="switchTab('batch')">📋 批量分液</button>
      <button class="nav-item" data-tab="demo" onclick="switchTab('demo')">💿 转盘演示</button>
      <button class="nav-item" data-tab="calib" onclick="switchTab('calib')">⚖ 标定维护</button>
      <button class="nav-item" data-tab="logs" onclick="switchTab('logs')">📡 通信日志</button>
      <div class="nav-footer">
        <button class="btn-subtle" style="width:100%;" onclick="apiCall('/api/release_stall')">🔓 解除堵转</button>
      </div>
    </aside>

    <main>
      <!-- PANE 1: MAIN DASHBOARD -->
      <section id="pane-dash" class="pane">
        <div class="grid-main">
          <!-- Left Column -->
          <div class="col-stack">
            <div class="card">
              <div class="card-hd">
                <span class="card-title">蠕动泵控制 · ID 1</span>
                <span class="card-sub">润泽流体 42 · 360°/圈</span>
              </div>
              <div class="preset-row">
                <button class="preset-btn" onclick="pickVol(0.5, this)">0.5 mL</button>
                <button class="preset-btn active" onclick="pickVol(1.0, this)">1.0 mL</button>
                <button class="preset-btn" onclick="pickVol(1.5, this)">1.5 mL</button>
                <button class="preset-btn" onclick="pickVol(2.0, this)">2.0 mL</button>
              </div>
              <div class="row">
                <input id="inp-vol" type="number" step="0.1" min="0" max="3" value="1.0" style="width:86px;" />
                <label class="chk-pill"><input id="chk-sb" type="checkbox" checked />防挂滴回吸</label>
                <button class="btn-primary" style="margin-left:auto;" onclick="doDispense()">定量滴液</button>
              </div>
              <div class="row">
                <button onclick="apiCall('/api/preflush', {volume_ml: 2.0})">排空预充 2mL</button>
                <button onclick="apiCall('/api/pump_rev', {revs: 1})">正转 1 圈</button>
                <button onclick="apiCall('/api/pump_rev', {revs: -1})">反转 1 圈</button>
              </div>
              <div class="row __PRO_ONLY__">
                <button class="btn-ok" onclick="apiCall('/api/pump_jog', {speed: 720})">▶ 连续正转</button>
                <button onclick="apiCall('/api/pump_jog', {speed: -720})">◀ 连续反转</button>
                <button class="btn-estop" onclick="apiCall('/api/pump_stop')">⏹ 停泵</button>
              </div>
            </div>

            <div class="card __PRO_ONLY__">
              <div class="card-hd">
                <span class="card-title">双电机实时遥测</span>
                <button class="btn-subtle" style="padding:3px 9px;font-size:11px;" onclick="pollStatus()">刷新</button>
              </div>
              <div class="tel-grid">
                <div class="tel-card">
                  <div class="tel-hd"><span>ID=1 蠕动泵</span><span id="p-st" style="color:var(--text-3);">离线</span></div>
                  <div class="tel-nums">
                    <div class="metric"><div class="k">电压</div><div id="p-v" class="v">--</div></div>
                    <div class="metric"><div class="k">电流</div><div id="p-ma" class="v">--</div></div>
                    <div class="metric"><div class="k">角度</div><div id="p-deg" class="v">--</div></div>
                  </div>
                </div>
                <div class="tel-card">
                  <div class="tel-hd"><span>ID=2 转盘</span><span id="d-st" style="color:var(--text-3);">离线</span></div>
                  <div class="tel-nums">
                    <div class="metric"><div class="k">电压</div><div id="d-v" class="v">--</div></div>
                    <div class="metric"><div class="k">电流</div><div id="d-ma" class="v">--</div></div>
                    <div class="metric"><div class="k">角度</div><div id="d-deg" class="v">--</div></div>
                  </div>
                </div>
              </div>
            </div>

            <div class="card grow">
              <div class="card-hd">
                <span class="card-title">批量分液 · task.csv</span>
                <span class="card-sub" id="batch-stat">就绪 (9 样品孔)</span>
              </div>
              <div class="row">
                <label class="chk-pill"><input id="chk-preflush" type="checkbox" checked />#1 润洗孔预充</label>
                <button class="btn-ok" onclick="startBatch()">▶ 开始自动分液</button>
                <button class="btn-subtle" onclick="apiCall('/api/release_stall')">解除堵转</button>
              </div>
              <div class="prog-track"><div id="prog-bar" class="prog-fill"></div></div>
              <div id="mini-log-box" class="log-stream">等待连接设备...（无硬件时可勾选顶部「模拟」体验）</div>
            </div>
          </div>

          <!-- Right Column: High-DPI 10-Well Rotary Turntable -->
          <div class="card grow">
            <div class="card-hd">
              <span class="card-title">10 孔双层转盘 · ID 2</span>
              <span class="card-sub" id="disk-badge">当前 #01 润洗瓶 · 0.0°</span>
            </div>
            <div class="dial-stage">
              <svg id="dial-svg" viewBox="-190 -202 380 385"></svg>
            </div>
            <div class="well-strip" id="well-strip"></div>
            <div class="row">
              <button onclick="apiCall('/api/zero')">🎯 设为零点 (#1)</button>
              <button onclick="moveWell(1)">回 1 号润洗孔</button>
              <button class="btn-primary" onclick="moveWell((curWell % 10) + 1)">下一孔 (+36°)</button>
              <button style="margin-left:auto;" onclick="runDiskDemo()">💿 转盘独立演示</button>
            </div>
          </div>
        </div>
      </section>

      <!-- PANE 2: BATCH EDITOR (PRO) -->
      <section id="pane-batch" class="pane hidden">
        <div class="card grow">
          <div class="card-hd">
            <span class="card-title">批量分液任务表（#2 ~ #10 样品瓶，单瓶上限 3.0 mL）</span>
            <div class="row">
              <button onclick="fillGradient()">等差填充 (0.5~2.5mL)</button>
              <button onclick="saveTasks()">保存到 task.csv</button>
              <button class="btn-ok" onclick="startBatch()">▶ 启动批量分液</button>
            </div>
          </div>
          <div style="overflow-y:auto;flex:1;">
            <table>
              <thead><tr><th>孔位</th><th>目标角度</th><th>注液体积 (mL)</th><th>孔后等待 (s)</th><th>状态</th></tr></thead>
              <tbody id="task-tbody"></tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- PANE 3: STANDALONE TURNTABLE DEMO (PRO) -->
      <section id="pane-demo" class="pane hidden">
        <div class="card" style="max-width:560px;">
          <div class="card-hd"><span class="card-title">10 孔转盘独立演示参数（不联动蠕动泵）</span></div>
          <div class="form-grid">
            <span>初始化回零停顿 (s)</span><input id="d-init" type="number" step="0.5" value="2.0" />
            <span>1 号润洗孔停留 (s)</span><input id="d-rinse" type="number" step="0.5" value="5.0" />
            <span>2~10 号每孔停留 (s)</span><input id="d-disp" type="number" step="0.5" value="4.0" />
            <span>转盘角速度 (°/s)</span><input id="d-speed" type="number" step="5" value="30" />
            <span>1 号孔零点偏移 offset (°)</span><input id="d-offset" type="number" step="0.5" value="0" />
          </div>
          <div class="row" style="margin-top:8px;">
            <button class="btn-primary" onclick="runDiskDemo()">▶ 启动独立演示</button>
            <button onclick="saveDiskCfg()">保存到 config.yaml</button>
          </div>
        </div>
      </section>

      <!-- PANE 4: CALIBRATION & MAINTENANCE (PRO) -->
      <section id="pane-calib" class="pane hidden">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;">
          <div class="card">
            <div class="card-hd"><span class="card-title">蠕动泵称重标定 · ID 1</span></div>
            <p class="hint">将出液管对准电子天平上的空杯去皮，点击输出 1.0 mL 后填入实测纯水质量，自动计算并写入 <code>config.yaml</code>。</p>
            <div class="row"><button class="btn-primary" onclick="apiCall('/api/dispense', {volume_ml:1.0, suck_back:false})">💧 标定出液 1.0 mL</button></div>
            <div class="form-grid">
              <span>当前 revs_per_ml</span><input id="cal-revs" type="number" step="0.1" value="5.0" />
              <span>实测质量 m (g)</span><input id="cal-mass" type="number" step="0.01" placeholder="如 0.85" />
            </div>
            <div class="row"><button class="btn-ok" onclick="applyCalib()">计算并保存标定系数</button></div>
          </div>
          <div class="card">
            <div class="card-hd"><span class="card-title">电机维护 & 修改 Modbus ID</span></div>
            <div class="row">
              <button onclick="apiCall('/api/release_stall')">🔓 解除堵转保护</button>
              <button onclick="apiCall('/api/zero')">🎯 双轴软清零</button>
            </div>
            <p class="hint" style="color:#fca5a5;">修改站号时请确保总线上只接了这一台电机，写入后断电重启生效。</p>
            <div class="row">
              <span style="font-size:12.5px;color:var(--text-2);">原 ID</span><input id="old-id" type="number" value="1" style="width:66px;" />
              <span style="font-size:12.5px;color:var(--text-2);">新 ID</span><input id="new-id" type="number" value="2" style="width:66px;" />
              <button class="btn-estop" onclick="changeId()">写入新 ID</button>
            </div>
          </div>
        </div>
      </section>

      <!-- PANE 5: FULL LOGS (PRO) -->
      <section id="pane-logs" class="pane hidden">
        <div class="card grow">
          <div class="card-hd">
            <span class="card-title">原始 Modbus-RTU 通信日志</span>
            <button class="btn-subtle" onclick="apiCall('/api/clear_logs')">清空日志</button>
          </div>
          <div id="full-log-box" class="log-stream"></div>
        </div>
      </section>
    </main>
  </div>

  <script>
    let curWell = 1, connected = false, simulate = false, dialBuilt = false, visualDeg = 0;
    let vialFills = [0.6, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    let tasks = [];

    async function ensureSimConnected() {
      if (!connected && document.getElementById('chk-sim').checked) {
        await toggleConnect();
      }
    }

    async function onSimToggle() {
      const wantSim = document.getElementById('chk-sim').checked;
      if (wantSim && !connected) {
        await toggleConnect();
      } else if (!wantSim && connected && simulate) {
        await apiCall('/api/disconnect');
      }
    }

    async function apiCall(url, body = null) {
      if (url !== '/api/connect' && url !== '/api/disconnect' && url !== '/api/estop' && url !== '/api/clear_logs') {
        await ensureSimConnected();
      }
      const opt = body !== null
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
        : { method: 'POST' };
      const res = await fetch(url, opt);
      const data = await res.json();
      if (!data.ok && data.error) alert(data.error);
      await pollStatus();
      return data;
    }

    async function refreshPorts() {
      const res = await fetch('/api/init');
      const d = await res.json();
      const sel = document.getElementById('sel-port');
      sel.innerHTML = d.ports.map(p => `<option value="${p}" ${p === d.cfg.bus.port ? 'selected' : ''}>${p}</option>`).join('');
      document.getElementById('sel-baud').value = String(d.cfg.bus.baudrate);
      document.getElementById('d-speed').value = d.cfg.turntable.speed;
      document.getElementById('d-offset').value = d.cfg.turntable.offset;
      document.getElementById('cal-revs').value = d.cfg.pump.revs_per_ml;
      tasks = d.tasks;
      renderTasks();
      renderDial();
    }

    function switchTab(t) {
      document.querySelectorAll('.nav-item').forEach(b => b.classList.toggle('active', b.dataset.tab === t));
      document.querySelectorAll('.pane').forEach(p => p.classList.toggle('hidden', p.id !== 'pane-' + t));
    }

    function pickVol(v, btn) {
      document.getElementById('inp-vol').value = v.toFixed(1);
      document.querySelectorAll('.preset-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
    }

    async function toggleConnect() {
      if (connected) { await apiCall('/api/disconnect'); return; }
      await apiCall('/api/connect', {
        port: document.getElementById('sel-port').value,
        baudrate: Number(document.getElementById('sel-baud').value),
        use_pump: document.getElementById('chk-pump').checked,
        use_turntable: document.getElementById('chk-disk').checked,
        simulate: document.getElementById('chk-sim').checked,
      });
    }

    function doDispense() {
      apiCall('/api/dispense', {
        volume_ml: Number(document.getElementById('inp-vol').value),
        suck_back: document.getElementById('chk-sb').checked,
      });
    }

    function moveWell(w) { apiCall('/api/move_well', { well: w }); }

    function runDiskDemo() {
      apiCall('/api/demo_turntable', {
        init_hold: Number(document.getElementById('d-init').value),
        rinse_wait: Number(document.getElementById('d-rinse').value),
        dispense_wait: Number(document.getElementById('d-disp').value),
        speed: Number(document.getElementById('d-speed').value),
        offset: Number(document.getElementById('d-offset').value),
      });
    }

    function saveDiskCfg() {
      apiCall('/api/save_disk_cfg', {
        speed: Number(document.getElementById('d-speed').value),
        offset: Number(document.getElementById('d-offset').value),
      });
    }

    function fillGradient() {
      tasks.forEach((t, i) => { t.volume_ml = Number((0.5 + i * 0.25).toFixed(2)); t.wait_sec = 0.5; });
      renderTasks();
    }

    function saveTasks() { apiCall('/api/save_tasks', { tasks }); }
    function startBatch() { apiCall('/api/run_batch', { tasks, preflush: document.getElementById('chk-preflush').checked }); }

    async function applyCalib() {
      const m = Number(document.getElementById('cal-mass').value);
      const old_r = Number(document.getElementById('cal-revs').value);
      const r = await apiCall('/api/calibrate', { old_revs: old_r, mass_g: m });
      if (r.ok) { document.getElementById('cal-revs').value = r.new_revs; alert(`标定完成！revs_per_ml = ${r.new_revs}`); }
    }

    function changeId() {
      const old_id = Number(document.getElementById('old-id').value);
      const new_id = Number(document.getElementById('new-id').value);
      if (!confirm(`确定把 ID=${old_id} 修改为 ID=${new_id} 吗？请确认总线上仅接了这一台电机！`)) return;
      apiCall('/api/change_id', { old_id, new_id });
    }

    function renderTasks() {
      const tb = document.getElementById('task-tbody');
      tb.innerHTML = tasks.map((t, i) => `
        <tr>
          <td><strong>#${String(t.well).padStart(2,'0')} 样品瓶</strong></td>
          <td style="font-family:var(--mono);color:var(--text-3);">${((t.well-1)*36).toFixed(1)}°</td>
          <td><input type="number" step="0.1" min="0" max="3" value="${t.volume_ml}" style="width:88px;" onchange="tasks[${i}].volume_ml=Number(this.value)"/></td>
          <td><input type="number" step="0.1" min="0" value="${t.wait_sec}" style="width:80px;" onchange="tasks[${i}].wait_sec=Number(this.value)"/></td>
          <td style="color:${(t.status||'').includes('✓') ? '#10b981' : 'var(--text-3)'};">${t.status || '待命'}</td>
        </tr>`).join('');
    }

    function buildDialOnce() {
      const svg = document.getElementById('dial-svg');
      const R = 140, orbit = 98;
      let ticks = '';
      for (let i = 0; i < 10; i++) {
        const a = -Math.PI / 2 + (i * Math.PI * 2) / 10;
        ticks += `<line x1="${(Math.cos(a)*(R+4)).toFixed(1)}" y1="${(Math.sin(a)*(R+4)).toFixed(1)}" x2="${(Math.cos(a)*(R+11)).toFixed(1)}" y2="${(Math.sin(a)*(R+11)).toFixed(1)}" stroke="rgba(255,255,255,0.22)" stroke-width="1.5"/>`;
      }
      let wellsHtml = '';
      for (let i = 0; i < 10; i++) {
        const w = i + 1;
        const a = -Math.PI / 2 + (i * Math.PI * 2) / 10;
        const x = Math.cos(a) * orbit, y = Math.sin(a) * orbit;
        const r = w === 1 ? 24 : 20;
        wellsHtml += `<g class="well-g" onclick="moveWell(${w})">
          <circle id="w-ring-${w}" class="well-ring" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r}" fill="${w===1?'#451a03':'#09090b'}" stroke="${w===1?'#f59e0b':'rgba(255,255,255,0.2)'}" stroke-width="1.4"/>
          <circle id="w-liq-${w}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="0" fill="${w===1?'rgba(245,158,11,0.55)':'rgba(59,130,246,0.58)'}"/>
          <g id="w-lbl-${w}" class="well-label" style="transform-origin:${x.toFixed(1)}px ${y.toFixed(1)}px">
            <text x="${x.toFixed(1)}" y="${(y+(w===1?-2:4)).toFixed(1)}" text-anchor="middle" fill="#f4f4f5" font-size="${w===1?10.5:12}" font-weight="600">${w}</text>
            ${w===1?`<text x="${x.toFixed(1)}" y="${(y+10).toFixed(1)}" text-anchor="middle" fill="#fcd34d" font-size="8.5">润洗</text>`:''}
          </g>
        </g>`;
      }
      svg.innerHTML = `
        <defs><radialGradient id="dg" cx="45%" cy="35%" r="70%"><stop offset="0%" stop-color="#272c38"/><stop offset="100%" stop-color="#111318"/></radialGradient></defs>
        ${ticks}
        <polygon points="-8,-160 8,-160 0,-146" fill="#3b82f6"/>
        <text x="0" y="-172" text-anchor="middle" fill="#93c5fd" font-size="11" font-weight="600">滴液嘴 (0°)</text>
        <g id="dial-rotor">
          <circle cx="0" cy="0" r="${R}" fill="url(#dg)" stroke="rgba(255,255,255,0.16)" stroke-width="2"/>
          <circle cx="0" cy="0" r="${orbit}" fill="none" stroke="rgba(255,255,255,0.08)" stroke-dasharray="3 4"/>
          ${wellsHtml}
        </g>
        <circle cx="0" cy="0" r="30" fill="#09090b" stroke="rgba(255,255,255,0.14)" stroke-width="1.5"/>
        <text id="dial-center-well" x="0" y="-2" text-anchor="middle" fill="#f4f4f5" font-size="14" font-weight="700" font-family="Consolas">#01</text>
        <text id="dial-center-deg" x="0" y="13" text-anchor="middle" fill="#71717a" font-size="10" font-family="Consolas">0°</text>
      `;
      dialBuilt = true;
    }

    function renderDial() {
      if (!dialBuilt) buildDialOnce();
      const targetDeg = (curWell - 1) * 36;
      // 最短路径平滑旋转 (如 #10 -> #1 只转 +36° 而不是倒转 -324°)
      const curMod = ((visualDeg % 360) + 360) % 360;
      let diff = targetDeg - curMod;
      if (diff > 180) diff -= 360;
      if (diff < -180) diff += 360;
      visualDeg += diff;

      const rotor = document.getElementById('dial-rotor');
      if (rotor) rotor.style.transform = `rotate(${-visualDeg}deg)`;
      document.getElementById('dial-center-well').textContent = `#${String(curWell).padStart(2,'0')}`;
      document.getElementById('dial-center-deg').textContent = `${targetDeg.toFixed(0)}°`;

      for (let i = 0; i < 10; i++) {
        const w = i + 1, r = w === 1 ? 24 : 20, act = w === curWell;
        const ring = document.getElementById(`w-ring-${w}`);
        const liq = document.getElementById(`w-liq-${w}`);
        const lbl = document.getElementById(`w-lbl-${w}`);
        if (ring) {
          ring.setAttribute('stroke', act ? '#3b82f6' : (w === 1 ? '#f59e0b' : 'rgba(255,255,255,0.2)'));
          ring.setAttribute('stroke-width', act ? '3.2' : '1.4');
        }
        if (liq) {
          const f = Math.min(1, Math.max(0, vialFills[i] || 0));
          liq.setAttribute('r', f > 0.02 ? Math.max(5, (r - 3) * Math.sqrt(f)).toFixed(1) : '0');
        }
        if (lbl) lbl.style.transform = `rotate(${visualDeg}deg)`;
      }

      const strip = document.getElementById('well-strip');
      strip.innerHTML = Array.from({ length: 10 }, (_, i) => {
        const w = i + 1;
        const cls = 'well-pill' + (w === 1 ? ' rinse' : '') + (w === curWell ? ' active' : '');
        return `<button class="${cls}" onclick="moveWell(${w})"><span>#${String(w).padStart(2,'0')}</span><span class="deg">${w===1?'润洗':((w-1)*36)+'°'}</span></button>`;
      }).join('');
      document.getElementById('disk-badge').textContent = `当前 #${String(curWell).padStart(2,'0')}${curWell===1?' 润洗瓶':''} · ${targetDeg.toFixed(1)}°`;
    }

    async function pollStatus() {
      try {
        const res = await fetch('/api/state');
        const s = await res.json();
        connected = s.connected; simulate = s.simulate; curWell = s.current_well; vialFills = s.vial_fills;
        const chip = document.getElementById('conn-chip');
        chip.className = 'status-chip' + (connected ? (simulate ? ' sim' : ' on') : '');
        chip.innerHTML = `<i class="dot"></i><span>${connected ? (simulate ? '模拟已连' : '已连接 ' + s.port) : '未连接'}</span>`;
        const b = document.getElementById('btn-conn');
        b.textContent = connected ? '断开连接' : '连接设备';
        b.className = connected ? 'btn-ok' : 'btn-primary';

        if (s.pump_tel) {
          document.getElementById('p-v').textContent = s.pump_tel.voltage_v + 'V';
          document.getElementById('p-ma').textContent = s.pump_tel.current_ma + 'mA';
          document.getElementById('p-deg').textContent = s.pump_tel.pos_deg + '°';
          const st = (s.pump_tel.flags.stall || s.pump_tel.flags.stall_protect) ? '堵转!' : '就绪';
          document.getElementById('p-st').textContent = st;
          document.getElementById('p-st').style.color = st === '堵转!' ? '#ef4444' : '#10b981';
        }
        if (s.disk_tel) {
          document.getElementById('d-v').textContent = s.disk_tel.voltage_v + 'V';
          document.getElementById('d-ma').textContent = s.disk_tel.current_ma + 'mA';
          document.getElementById('d-deg').textContent = s.disk_tel.pos_deg + '°';
          const st = (s.disk_tel.flags.stall || s.disk_tel.flags.stall_protect) ? '堵转!' : '就绪';
          document.getElementById('d-st').textContent = st;
          document.getElementById('d-st').style.color = st === '堵转!' ? '#ef4444' : '#10b981';
        }
        document.getElementById('prog-bar').style.width = `${s.progress_pct}%`;
        document.getElementById('batch-stat').textContent = s.batch_label;
        const logTxt = s.logs.join('\n') || '等待连接设备...';
        const mbox = document.getElementById('mini-log-box');
        if (mbox.textContent !== logTxt) { mbox.textContent = logTxt; mbox.scrollTop = mbox.scrollHeight; }
        const fbox = document.getElementById('full-log-box');
        if (fbox && fbox.textContent !== logTxt) { fbox.textContent = logTxt; fbox.scrollTop = fbox.scrollHeight; }
        renderDial();
      } catch (_) {}
    }

    refreshPorts();
    setInterval(pollStatus, 900);
    window.addEventListener('beforeunload', () => {
      try { navigator.sendBeacon('/api/bye', '{}'); } catch (_) {}
    });
  </script>
</body>
</html>
"""


def _find_edge_or_chrome() -> str:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return shutil.which("msedge") or shutil.which("chrome") or ""


def launch_desktop_app(edition: str = "lite") -> None:
    is_pro = (edition == "pro")
    title = "cc牌回转寿司(3店) · 双电机工作站【全能版】" if is_pro else "cc牌回转寿司(3店) · 双电机控制台【精简版】"
    html_bytes = (
        HTML_TEMPLATE
        .replace("__TITLE__", title)
        .replace("__EDITION_LABEL__", "全能版 Pro" if is_pro else "精简版 Lite")
        .replace("__SIDEBAR_CLASS__", "" if is_pro else "hidden")
        .replace("__PRO_ONLY__", "" if is_pro else "hidden")
        .encode("utf-8")
    )

    logs = []
    heartbeat = {"seen": False, "last": time.monotonic()}
    closed_evt = threading.Event()
    state = {
        "simulate": False,
        "vial_fills": [0.60] + [0.0] * 9,
        "progress_pct": 0,
        "batch_label": "就绪 (9 样品孔)",
        "busy": False,
        "pump_tel": None,
        "disk_tel": None,
    }

    def add_log(msg: str) -> None:
        logs.append(msg)
        if len(logs) > 250:
            del logs[:50]

    ctrl = SushiAppController(on_log=add_log)

    def run_bg(fn):
        if not ctrl.connected:
            return {"ok": False, "error": "请先点击「连接设备」（无硬件可勾选「模拟」体验）。"}
        if state["busy"]:
            return {"ok": False, "error": "当前有任务正在执行，请稍候或点击紧急急停。"}
        state["busy"] = True
        ctrl.stop_evt.clear()

        def worker():
            try:
                fn()
            except InterruptedError:
                ctrl.log("操作已中止。")
            except Exception as exc:
                ctrl.log(f"[错误] {exc}")
            finally:
                state["busy"] = False
                refresh_tel()

        threading.Thread(target=worker, daemon=True).start()
        return {"ok": True}

    def refresh_tel():
        if not ctrl.connected or state["busy"]:
            return
        try:
            state["pump_tel"] = ctrl.pump.status() if ctrl.pump else None
            state["disk_tel"] = ctrl.turntable.status() if ctrl.turntable else None
        except Exception:
            pass

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def _json(self, obj, code=200):
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _body(self):
            n = int(self.headers.get("Content-Length", "0") or "0")
            return json.loads(self.rfile.read(n).decode("utf-8")) if n > 0 else {}

        def do_GET(self):
            heartbeat["seen"] = True
            heartbeat["last"] = time.monotonic()
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.end_headers()
                self.wfile.write(html_bytes)
            elif path == "/api/init":
                ports = list_com_ports()
                cur = ctrl.cfg["bus"]["port"]
                if cur not in ports:
                    ports.insert(0, cur)
                self._json({"ok": True, "ports": ports, "cfg": ctrl.cfg, "tasks": ctrl.load_tasks()})
            elif path == "/api/state":
                refresh_tel()
                self._json({
                    "ok": True,
                    "connected": ctrl.connected,
                    "simulate": state["simulate"],
                    "port": ctrl.cfg["bus"]["port"],
                    "current_well": ctrl.current_well,
                    "vial_fills": state["vial_fills"],
                    "progress_pct": state["progress_pct"],
                    "batch_label": state["batch_label"],
                    "pump_tel": state["pump_tel"],
                    "disk_tel": state["disk_tel"],
                    "logs": logs[-80:],
                })
            else:
                self.send_error(404)

        def do_POST(self):
            path = urlparse(self.path).path
            b = self._body()
            try:
                if path == "/api/connect":
                    state["simulate"] = bool(b.get("simulate", False))
                    ctrl.connect(
                        port=b.get("port", "COM10"),
                        baudrate=int(b.get("baudrate", 115200)),
                        use_pump=bool(b.get("use_pump", True)),
                        use_turntable=bool(b.get("use_turntable", True)),
                        simulate=state["simulate"],
                    )
                    refresh_tel()
                    self._json({"ok": True})
                elif path == "/api/disconnect":
                    ctrl.disconnect()
                    state["pump_tel"] = state["disk_tel"] = None
                    self._json({"ok": True})
                elif path == "/api/estop":
                    ctrl.emergency_stop()
                    self._json({"ok": True})
                elif path == "/api/release_stall":
                    self._json(run_bg(ctrl.release_all_stalls))
                elif path == "/api/zero":
                    self._json(run_bg(ctrl.set_zero))
                elif path == "/api/move_well":
                    w = int(b["well"])
                    self._json(run_bg(lambda: ctrl.move_to_well(w, settle=True)))
                elif path == "/api/preflush":
                    v = float(b.get("volume_ml", 2.0))
                    self._json(run_bg(lambda: ctrl.preflush(v)))
                elif path == "/api/dispense":
                    v = ctrl.validate_volume(float(b["volume_ml"]))
                    sb = bool(b.get("suck_back", True))
                    def _do():
                        ctrl.dispense(v, suck_back=sb, wait_drip=True)
                        idx = ctrl.current_well - 1
                        state["vial_fills"][idx] = min(1.0, state["vial_fills"][idx] + v / 3.0)
                    self._json(run_bg(_do))
                elif path == "/api/pump_rev":
                    revs = float(b.get("revs", 1))
                    def _rev():
                        if not ctrl.pump:
                            raise RuntimeError("蠕动泵未连接")
                        ctrl.log(f"蠕动泵转动 {revs:+.0f} 圈...")
                        ctrl.pump.move(360.0 * revs, speed=360.0, acc=20, absolute=False, wait=True, stop_evt=ctrl.stop_evt)
                    self._json(run_bg(_rev))
                elif path == "/api/pump_jog":
                    spd = float(b.get("speed", 720))
                    self._json(run_bg(lambda: ctrl.pump.jog(spd, acc=30) if ctrl.pump else None))
                elif path == "/api/pump_stop":
                    if ctrl.pump:
                        ctrl.pump.force_stop()
                    self._json({"ok": True})
                elif path == "/api/demo_turntable":
                    t_init, t_rinse, t_disp = float(b.get("init_hold", 2.0)), float(b.get("rinse_wait", 5.0)), float(b.get("dispense_wait", 4.0))
                    ctrl.cfg["turntable"]["speed"] = float(b.get("speed", ctrl.cfg["turntable"]["speed"]))
                    ctrl.cfg["turntable"]["offset"] = float(b.get("offset", ctrl.cfg["turntable"]["offset"]))
                    def _demo():
                        ctrl.set_zero()
                        state["batch_label"] = "独立演示: #01 润洗孔"
                        ctrl.log(f"[独立演示] 回零停顿 {t_init}s -> #01 润洗孔停留 {t_rinse}s...")
                        ctrl._sleep(t_init + t_rinse)
                        for idx, w in enumerate(range(2, 11), 1):
                            ctrl.move_to_well(w, settle=True)
                            state["progress_pct"] = int(idx / 9 * 100)
                            state["batch_label"] = f"独立演示: #{w:02d} ({idx}/9)"
                            ctrl.log(f"[独立演示] #{w:02d} 孔停留 {t_disp}s...")
                            ctrl._sleep(t_disp)
                        ctrl.move_to_well(1, settle=False)
                        state["batch_label"] = "独立演示完成"
                    self._json(run_bg(_demo))
                elif path == "/api/save_disk_cfg":
                    ctrl.cfg["turntable"]["speed"] = float(b["speed"])
                    ctrl.cfg["turntable"]["offset"] = float(b["offset"])
                    ctrl.save_config()
                    self._json({"ok": True})
                elif path == "/api/save_tasks":
                    ctrl.save_tasks(b["tasks"])
                    self._json({"ok": True})
                elif path == "/api/run_batch":
                    rows = b.get("tasks") or ctrl.load_tasks()
                    pf = bool(b.get("preflush", True))
                    for r in rows:
                        ctrl.validate_volume(r["volume_ml"])
                        ctrl.well_to_angle(r["well"])
                    def _batch():
                        state["progress_pct"] = 0
                        if pf:
                            state["batch_label"] = "预充 #01 润洗孔..."
                            ctrl.move_to_well(1)
                            ctrl.preflush()
                        for idx, r in enumerate(rows, 1):
                            state["batch_label"] = f"注液 #{r['well']:02d} ({idx}/{len(rows)})"
                            ctrl.move_to_well(r["well"])
                            ctrl.dispense(r["volume_ml"])
                            state["vial_fills"][r["well"] - 1] = min(1.0, float(r["volume_ml"]) / 3.0)
                            if float(r.get("wait_sec", 0)) > 0:
                                ctrl._sleep(float(r["wait_sec"]))
                            state["progress_pct"] = int(idx / len(rows) * 100)
                        ctrl.move_to_well(1, settle=False)
                        state["batch_label"] = "批量分液已完成"
                        ctrl.log("全部批量分液完成！")
                    self._json(run_bg(_batch))
                elif path == "/api/calibrate":
                    m = float(b["mass_g"])
                    if m <= 0:
                        raise ValueError("实测质量必须大于 0")
                    new_r = round(float(b["old_revs"]) / m, 4)
                    ctrl.cfg["pump"]["revs_per_ml"] = new_r
                    ctrl.save_config()
                    self._json({"ok": True, "new_revs": new_r})
                elif path == "/api/change_id":
                    if not ctrl.connected or not ctrl.bus:
                        raise RuntimeError("请先连接串口")
                    old_id, new_id = int(b["old_id"]), int(b["new_id"])
                    ctrl.bus.write_registers(old_id, 0xAE, [0x4B01, new_id << 8])
                    ctrl.log(f"已写入新 ID={new_id}，请断电重启生效。")
                    self._json({"ok": True})
                elif path == "/api/clear_logs":
                    logs.clear()
                    self._json({"ok": True})
                elif path == "/api/bye":
                    closed_evt.set()
                    self._json({"ok": True})
                else:
                    self._json({"ok": False, "error": "未知接口"}, 404)
            except Exception as exc:
                self._json({"ok": False, "error": str(exc)}, 400)

    # Bind random free localhost port
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/"

    browser = _find_edge_or_chrome()
    win_size = "1220,760" if is_pro else "1080,720"
    profile_dir = None
    proc = None
    start_ts = time.monotonic()
    if browser:
        profile_dir = tempfile.mkdtemp(prefix=f"sushi_app_{edition}_")
        proc = subprocess.Popen([
            browser,
            f"--app={url}",
            f"--window-size={win_size}",
            f"--user-data-dir={profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-background-mode",
        ])
    else:
        webbrowser.open(url)

    try:
        while not closed_evt.is_set():
            time.sleep(0.5)
            now = time.monotonic()
            if heartbeat["seen"]:
                if now - heartbeat["last"] > 6.0:
                    break
            else:
                if proc is not None and proc.poll() is not None and (now - start_ts) > 15.0:
                    break
                if proc is None and (now - start_ts) > 60.0:
                    break
    except KeyboardInterrupt:
        pass

    if ctrl.connected:
        ctrl.emergency_stop()
        ctrl.disconnect()
    srv.shutdown()
    if profile_dir:
        shutil.rmtree(profile_dir, ignore_errors=True)
