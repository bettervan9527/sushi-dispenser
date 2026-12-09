"""
Unified Desktop Shell for cc牌回转寿司(3店) EXEs (Pro & Lite).
- Pixel-consistent UI with the web console (https://sushi-dispenser.vagano.cn)
- Backed by Win32 ctypes serial (motor_core.SushiAppController, zero pip deps)
- Bundles sim3d.html for the embedded "3D 仿真与接线图" tab
- Launches Edge/Chrome in --app --guest --disable-sync mode with heartbeat keep-alive
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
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
      --bg: #060b16;
      --bg-grad: radial-gradient(circle at 20% 0%, #172554 0%, #0b1120 45%, #060b16 100%);
      --surface: rgba(15, 23, 42, 0.82);
      --card: rgba(30, 41, 59, 0.72);
      --card-solid: #162033;
      --border: rgba(148, 163, 184, 0.18);
      --border-strong: rgba(148, 163, 184, 0.34);
      --text: #f8fafc;
      --muted: #94a3b8;
      --blue: #3b82f6;
      --blue-d: #2563eb;
      --green: #22c55e;
      --green-d: #16a34a;
      --red: #ef4444;
      --red-d: #dc2626;
      --amber: #f59e0b;
      --cyan: #38bdf8;
      --purple: #8b5cf6;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
      background: var(--bg-grad);
      background-attachment: fixed;
      color: var(--text);
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      -webkit-font-smoothing: antialiased;
    }

    /* Header */
    header {
      position: sticky; top: 0; z-index: 30;
      background: rgba(9, 14, 28, 0.88);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
      padding: 10px 20px;
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px;
    }
    .brand { display: flex; align-items: center; gap: 10px; }
    .logo-badge {
      width: 34px; height: 34px; border-radius: 10px;
      background: linear-gradient(135deg, #2563eb, #0ea5e9);
      display: grid; place-items: center; font-size: 18px;
      box-shadow: 0 4px 14px rgba(37, 99, 235, 0.4);
    }
    .brand-txt h1 { font-size: 15px; font-weight: 700; letter-spacing: 0.2px; }
    .brand-sub { display: flex; align-items: center; gap: 8px; margin-top: 2px; font-size: 11px; color: var(--muted); }
    .domain-pill {
      padding: 1px 7px; border-radius: 999px; font-family: Consolas, monospace;
      background: rgba(56, 189, 248, 0.14); color: #7dd3fc; border: 1px solid rgba(56, 189, 248, 0.28);
    }
    .conn-pill {
      display: inline-flex; align-items: center; gap: 5px;
      padding: 1px 8px; border-radius: 999px; font-size: 11px;
      background: rgba(148, 163, 184, 0.14); color: #cbd5e1;
    }
    .conn-dot { width: 7px; height: 7px; border-radius: 50%; background: #64748b; }
    .conn-pill.live { background: rgba(34, 197, 94, 0.16); color: #86efac; }
    .conn-pill.live .conn-dot { background: #22c55e; box-shadow: 0 0 8px #22c55e; }
    .conn-pill.sim { background: rgba(245, 158, 11, 0.16); color: #fde68a; }
    .conn-pill.sim .conn-dot { background: #f59e0b; box-shadow: 0 0 8px #f59e0b; }

    .bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
    select, input[type="number"], input[type="text"] {
      background: rgba(9, 14, 28, 0.9); color: var(--text);
      border: 1px solid var(--border); border-radius: 7px;
      padding: 6px 9px; font-size: 12.5px; font-family: Consolas, monospace;
      outline: none; transition: border-color 0.15s;
    }
    select:focus, input:focus { border-color: var(--cyan); }
    label.chk {
      display: inline-flex; align-items: center; gap: 5px; font-size: 12px;
      color: var(--muted); cursor: pointer; user-select: none;
    }
    label.chk input { accent-color: var(--blue); width: 14px; height: 14px; }

    button {
      background: rgba(30, 41, 59, 0.9); color: var(--text);
      border: 1px solid var(--border); border-radius: 8px;
      padding: 6px 12px; font-size: 12.5px; font-weight: 600;
      cursor: pointer; transition: all 0.15s ease;
    }
    button:hover { border-color: var(--border-strong); transform: translateY(-1px); }
    button:active { transform: translateY(0); }
    .btn-blue { background: linear-gradient(135deg, #2563eb, #3b82f6); border-color: transparent; color: #fff; box-shadow: 0 2px 10px rgba(37,99,235,0.3); }
    .btn-green { background: linear-gradient(135deg, #16a34a, #22c55e); border-color: transparent; color: #fff; box-shadow: 0 2px 10px rgba(22,163,74,0.3); }
    .btn-red { background: linear-gradient(135deg, #dc2626, #ef4444); border-color: transparent; color: #fff; box-shadow: 0 2px 12px rgba(220,38,38,0.38); }
    .btn-amber { background: linear-gradient(135deg, #d97706, #f59e0b); border-color: transparent; color: #fff; }
    .btn-cyan { background: linear-gradient(135deg, #0284c7, #0ea5e9); border-color: transparent; color: #fff; }
    .btn-purple { background: linear-gradient(135deg, #6d28d9, #8b5cf6); border-color: transparent; color: #fff; }
    .hidden { display: none !important; }

    /* Navigation Tabs */
    .tabs {
      display: flex; flex-wrap: wrap; gap: 6px; padding: 10px 20px 0;
      background: rgba(15, 23, 42, 0.55); border-bottom: 1px solid var(--border);
    }
    .tab-btn {
      background: transparent; border: 1px solid transparent; border-bottom: none;
      border-radius: 9px 9px 0 0; padding: 8px 15px; color: var(--muted); font-size: 13px;
      transform: none !important;
    }
    .tab-btn:hover { color: var(--text); background: rgba(30, 41, 59, 0.45); }
    .tab-btn.active {
      color: #fff; background: rgba(30, 41, 59, 0.85);
      border-color: var(--border); box-shadow: inset 0 2px 0 var(--cyan);
    }

    /* Main Content */
    main { flex: 1; padding: 16px 20px; max-width: 1360px; width: 100%; margin: 0 auto; }
    .grid-2 { display: grid; grid-template-columns: 1.15fr 1fr; gap: 16px; align-items: start; }
    @media (max-width: 960px) { .grid-2 { grid-template-columns: 1fr; } }

    .card {
      background: var(--card);
      backdrop-filter: blur(10px);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
      display: flex; flex-direction: column; gap: 12px;
      box-shadow: 0 8px 28px rgba(0, 0, 0, 0.25);
    }
    .card-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .card h2 { font-size: 14px; font-weight: 700; color: #e2e8f0; display: flex; align-items: center; gap: 6px; }
    .row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }

    /* Telemetry KPI Grid */
    .tel-block {
      background: rgba(9, 14, 28, 0.72); border: 1px solid var(--border);
      border-radius: 10px; padding: 10px 12px; display: flex; flex-direction: column; gap: 8px;
    }
    .tel-title { display: flex; justify-content: space-between; align-items: center; font-size: 12px; font-weight: 700; color: #93c5fd; }
    .tel-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
    .kpi {
      background: rgba(30, 41, 59, 0.55); border-radius: 7px; padding: 6px 8px; text-align: center;
    }
    .kpi-label { font-size: 10.5px; color: var(--muted); }
    .kpi-val { font-size: 13.5px; font-weight: 700; font-family: Consolas, monospace; margin-top: 2px; color: #f8fafc; }
    .badge { padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; }
    .badge-ok { background: rgba(34,197,94,0.18); color: #86efac; }
    .badge-off { background: rgba(148,163,184,0.18); color: #94a3b8; }
    .badge-err { background: rgba(239,68,68,0.2); color: #fca5a5; }

    /* Turntable SVG Stage */
    .disk-wrap {
      display: flex; align-items: center; justify-content: center;
      background: radial-gradient(circle at 50% 50%, #111c33 0%, #070c18 100%);
      border: 1px solid var(--border); border-radius: 12px; padding: 14px; min-height: 375px;
    }
    .disk-wrap svg { width: 100%; max-width: 410px; height: auto; filter: drop-shadow(0 12px 24px rgba(0,0,0,0.45)); }
    .well-node { cursor: pointer; }
    .well-node:hover .w-ring { stroke: #7dd3fc !important; }
    #web-dial-rotor { transition: transform 0.58s cubic-bezier(0.22, 1, 0.36, 1); transform-origin: 0px 0px; }
    .w-lbl { transition: transform 0.58s cubic-bezier(0.22, 1, 0.36, 1); pointer-events: none; user-select: none; }
    .w-lbl text { pointer-events: none; user-select: none; }

    /* Table & Progress */
    table { width: 100%; border-collapse: collapse; font-size: 13px; }
    th, td { padding: 9px 10px; border-bottom: 1px solid var(--border); text-align: left; }
    th { color: #93c5fd; font-size: 12px; background: rgba(9, 14, 28, 0.55); }
    tr:hover td { background: rgba(51, 65, 85, 0.25); }
    progress { width: 100%; height: 9px; border-radius: 999px; overflow: hidden; accent-color: var(--green); }

    /* Logs & Notice */
    #log-box {
      background: #040812; color: #cbd5e1; border: 1px solid var(--border); border-radius: 10px;
      padding: 12px; font-family: Consolas, monospace; font-size: 12px; line-height: 1.55;
      height: 440px; overflow-y: auto; white-space: pre-wrap; user-select: text;
    }
    #mini-log {
      background: rgba(6, 11, 22, 0.92); color: #94a3b8; border-top: 1px solid var(--border);
      padding: 8px 20px; font-family: Consolas, monospace; font-size: 12px;
      display: flex; justify-content: space-between; align-items: center; gap: 12px;
    }
    .sim-frame { width: 100%; height: calc(100vh - 190px); min-height: 540px; border: 1px solid var(--border); border-radius: 12px; background: #070c18; }
    .notice {
      background: rgba(245, 158, 11, 0.11); border: 1px solid rgba(245, 158, 11, 0.35);
      color: #fde68a; border-radius: 9px; padding: 9px 12px; font-size: 12px; line-height: 1.55;
    }
    ::-webkit-scrollbar { width: 7px; height: 7px; }
    ::-webkit-scrollbar-track { background: transparent; }
    ::-webkit-scrollbar-thumb { background: #334155; border-radius: 999px; }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <div class="logo-badge">🍣</div>
      <div class="brand-txt">
        <h1>cc牌回转寿司(3店) · 双电机自动分液控制台</h1>
        <div class="brand-sub">
          <span class="domain-pill">__EDITION_LABEL__</span>
          <span id="conn-badge" class="conn-pill"><i class="conn-dot"></i><span>未连接</span></span>
        </div>
      </div>
    </div>

    <div class="bar">
      <select id="sel-port" title="串口号" style="width:94px;"></select>
      <button onclick="refreshPorts()" title="刷新本机 COM 串口" style="padding:6px 9px;">↻</button>
      <select id="baud-select" title="RS485 波特率">
        <option value="115200" selected>115200 bps</option>
        <option value="9600">9600 bps</option>
        <option value="57600">57600 bps</option>
      </select>
      <label class="chk"><input id="chk-pump" type="checkbox" checked />蠕动泵(ID1)</label>
      <label class="chk"><input id="chk-disk" type="checkbox" checked />转盘(ID2)</label>
      <label class="chk" style="color:#fde68a;"><input id="chk-sim" type="checkbox" onchange="onSimToggle()" />模拟演示</label>
      <button id="btn-connect" class="btn-blue" onclick="toggleConnect()">🔌 连接总线</button>
      <button onclick="apiCall('/api/release_stall')">🔓 解除堵转</button>
      <button class="btn-red" onclick="apiCall('/api/estop')">🛑 紧急急停</button>
    </div>
  </header>

  <nav id="tab-nav" class="tabs">
    <button class="tab-btn active" data-tab="dash" onclick="switchTab('dash')">🎛 可视化操控台</button>
    <button class="tab-btn __PRO_ONLY__" data-tab="batch" onclick="switchTab('batch')">📋 批量分液 (CSV)</button>
    <button class="tab-btn __PRO_ONLY__" data-tab="demo" onclick="switchTab('demo')">💿 转盘独立演示</button>
    <button class="tab-btn __PRO_ONLY__" data-tab="calib" onclick="switchTab('calib')">⚖ 标定与电机维护</button>
    <button class="tab-btn" data-tab="sim3d" onclick="switchTab('sim3d')">🧊 3D 仿真与接线图</button>
    <button class="tab-btn __PRO_ONLY__" data-tab="log" onclick="switchTab('log')">📡 Modbus 监控日志</button>
  </nav>

  <main>
    <!-- TAB 1: DASHBOARD -->
    <section id="tab-dash" class="tab-pane">
      <div class="grid-2">
        <div class="card">
          <div class="card-head">
            <h2>💿 10 孔转盘交互视图 <span style="font-size:11.5px;font-weight:400;color:var(--muted);">（点击任意孔位直接定位）</span></h2>
            <span id="cur-well-badge" class="domain-pill">当前 #01 · 0.0°</span>
          </div>
          <div class="disk-wrap">
            <svg id="disk-svg" viewBox="-185 -200 370 380"></svg>
          </div>
          <div class="row">
            <button class="btn-amber" onclick="apiCall('/api/zero')">🎯 软清零 (#1=0°)</button>
            <button onclick="moveWell(1)">回 1 号润洗孔</button>
            <button class="btn-blue" onclick="moveWell((currentWell % 10) + 1)">下一孔 (+36°)</button>
            <button class="btn-purple __PRO_ONLY__" onclick="runTurntableDemo()">💿 转盘独立演示</button>
          </div>
        </div>

        <div style="display:flex;flex-direction:column;gap:14px;">
          <div class="card">
            <div class="card-head">
              <h2>📊 双电机实时遥测</h2>
              <button style="padding:4px 10px;font-size:11.5px;" onclick="pollStatus()">🔄 刷新状态</button>
            </div>
            <div class="tel-block">
              <div class="tel-title"><span>💧 ID=1 蠕动泵 (润泽 42)</span><span id="p-flag" class="badge badge-off">未连接</span></div>
              <div class="tel-grid">
                <div class="kpi"><div class="kpi-label">母线电压</div><div id="p-v" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">相电流</div><div id="p-ma" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">累计角度</div><div id="p-deg" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">导程/圈</div><div class="kpi-val">360°</div></div>
              </div>
            </div>
            <div class="tel-block">
              <div class="tel-title"><span>💿 ID=2 10孔转盘 (DLE42 10:1)</span><span id="d-flag" class="badge badge-off">未连接</span></div>
              <div class="tel-grid">
                <div class="kpi"><div class="kpi-label">母线电压</div><div id="d-v" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">相电流</div><div id="d-ma" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">当前角度</div><div id="d-deg" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">当前孔号</div><div id="d-well" class="kpi-val">#01</div></div>
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-head"><h2>💧 蠕动泵控制 (ID=1)</h2></div>
            <div class="row">
              <span style="font-size:12.5px;color:var(--muted);">滴液体积 (mL):</span>
              <input id="dash-vol" type="number" step="0.1" min="0" max="3" value="1.0" style="width:82px;" />
              <label class="chk"><input id="dash-sb" type="checkbox" checked />防挂滴回吸</label>
              <button class="btn-blue" onclick="doDispense()">定量滴液</button>
            </div>
            <div class="row">
              <button class="btn-cyan" onclick="apiCall('/api/preflush', {volume_ml: 2.0})">排空预充 (2mL)</button>
              <button onclick="apiCall('/api/pump_rev', {revs: 1})">正转 1 圈</button>
              <button onclick="apiCall('/api/pump_rev', {revs: -1})">反转 1 圈</button>
            </div>
            <div class="row __PRO_ONLY__">
              <button class="btn-green" onclick="apiCall('/api/pump_jog', {speed: 720})">▶ 连续正转</button>
              <button class="btn-amber" onclick="apiCall('/api/pump_jog', {speed: -720})">◀ 连续反转</button>
              <button class="btn-red" onclick="apiCall('/api/pump_stop')">⏹ 停泵</button>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <h2>⚡ 一键快捷批量分液</h2>
              <span id="batch-stat" style="font-size:11.5px;color:var(--muted);font-family:Consolas;">就绪 (9 样品孔)</span>
            </div>
            <div class="row">
              <label class="chk"><input id="quick-preflush" type="checkbox" checked />分液前在 #1 润洗孔预充</label>
              <button class="btn-green" onclick="runBatchTasks()">▶ 按任务表自动分液 (9孔)</button>
            </div>
            <progress id="dash-prog" value="0" max="100"></progress>
          </div>
        </div>
      </div>
    </section>

    <!-- TAB 2: BATCH CSV -->
    <section id="tab-batch" class="tab-pane hidden">
      <div class="card">
        <div class="card-head">
          <h2>📋 批量分液任务表（2~10 号样品瓶，单瓶安全上限 3.0 mL）</h2>
          <div class="row">
            <input id="csv-file-input" type="file" accept=".csv" class="hidden" onchange="importCsvFile(event)" />
            <button onclick="document.getElementById('csv-file-input').click()">📂 导入 CSV</button>
            <button onclick="saveTasks()">💾 保存到 task.csv</button>
            <button onclick="fillGradient()">⚡ 等差填充 (0.5~2.5mL)</button>
            <button class="btn-green" onclick="runBatchTasks()">▶ 启动批量分液</button>
          </div>
        </div>
        <table>
          <thead><tr><th>孔位</th><th>角度 (°)</th><th>注液体积 (mL)</th><th>孔后等待 (s)</th><th>执行状态</th></tr></thead>
          <tbody id="batch-tbody"></tbody>
        </table>
        <progress id="batch-prog" value="0" max="100"></progress>
      </div>
    </section>

    <!-- TAB 3: TURNTABLE DEMO -->
    <section id="tab-demo" class="tab-pane hidden">
      <div class="card" style="max-width:640px;">
        <div class="card-head"><h2>💿 10 孔转盘独立演示参数（不联动蠕动泵）</h2></div>
        <div class="row"><span style="width:200px;color:var(--muted);">初始化回零停顿 (s):</span><input id="d-init" type="number" step="0.5" value="2.0" style="width:110px;" /></div>
        <div class="row"><span style="width:200px;color:var(--muted);">1 号润洗孔停留 (s):</span><input id="d-rinse" type="number" step="0.5" value="5.0" style="width:110px;" /></div>
        <div class="row"><span style="width:200px;color:var(--muted);">2~10 号孔每孔停留 (s):</span><input id="d-disp" type="number" step="0.5" value="4.0" style="width:110px;" /></div>
        <div class="row"><span style="width:200px;color:var(--muted);">转盘转速 (°/s):</span><input id="d-speed" type="number" step="5" value="30" style="width:110px;" /></div>
        <div class="row"><span style="width:200px;color:var(--muted);">1 号孔角度微调 offset (°):</span><input id="d-offset" type="number" step="0.5" value="0" style="width:110px;" /></div>
        <div class="row" style="margin-top:6px;">
          <button class="btn-purple" onclick="runTurntableDemo()">▶ 启动转盘独立演示</button>
          <button class="btn-blue" onclick="saveDiskCfg()">💾 保存到 config.yaml</button>
        </div>
      </div>
    </section>

    <!-- TAB 4: CALIBRATION & MAINTENANCE -->
    <section id="tab-calib" class="tab-pane hidden">
      <div class="grid-2">
        <div class="card">
          <div class="card-head"><h2>⚖ 蠕动泵称重标定 (ID=1)</h2></div>
          <p style="font-size:12.5px;color:var(--muted);line-height:1.6;">
            将出液管对准电子天平上的空杯去皮，点击下方输出 1.0 mL，填入实测纯水质量即可自动计算并写回 <code>config.yaml</code>。
          </p>
          <div class="row"><button class="btn-blue" onclick="apiCall('/api/dispense', {volume_ml: 1.0, suck_back: false})">💧 标定出液 1.0 mL (关闭回吸)</button></div>
          <div class="row"><span style="width:165px;color:var(--muted);">当前 revs_per_ml:</span><input id="cal-revs" type="number" step="0.1" value="5.0" style="width:105px;" /></div>
          <div class="row">
            <span style="width:165px;color:var(--muted);">天平实测质量 m (g):</span>
            <input id="cal-mass" type="number" step="0.01" placeholder="如 0.85" style="width:105px;" />
            <button class="btn-green" onclick="applyCalibration()">计算并保存</button>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h2>🔧 电机维护 & 修改 Modbus ID</h2></div>
          <div class="row">
            <button onclick="apiCall('/api/release_stall')">🔓 解除双电机堵转</button>
            <button class="btn-amber" onclick="apiCall('/api/zero')">🎯 双轴软清零</button>
          </div>
          <div class="notice">
            修改电机 Modbus 站号时，请确保总线上<strong>只连接这一台电机</strong>；写入完成后断电重启电机即可生效。
          </div>
          <div class="row">
            <span style="color:var(--muted);">当前 ID:</span><input id="old-id" type="number" value="1" min="1" max="247" style="width:68px;" />
            <span style="color:var(--muted);">新 ID:</span><input id="new-id" type="number" value="2" min="1" max="247" style="width:68px;" />
            <button class="btn-red" onclick="changeMotorId()">写入新 ID</button>
          </div>
        </div>
      </div>
    </section>

    <!-- TAB 5: 3D SIMULATION -->
    <section id="tab-sim3d" class="tab-pane hidden">
      <div class="row" style="margin-bottom:8px;justify-content:space-between;">
        <span style="font-size:12.5px;color:var(--muted);">内嵌 Three.js 3D 运行仿真与 2D 接线原理图</span>
        <a href="./sim3d.html" target="_blank" rel="noopener noreferrer" style="color:#7dd3fc;font-size:12.5px;text-decoration:none;font-weight:600;">🔗 新窗口全屏打开 3D 仿真</a>
      </div>
      <iframe id="sim-iframe" class="sim-frame" data-src="./sim3d.html" title="3D 运行仿真"></iframe>
    </section>

    <!-- TAB 6: RAW MODBUS LOG -->
    <section id="tab-log" class="tab-pane hidden">
      <div class="card">
        <div class="card-head">
          <h2>📡 原始 Modbus-RTU 通信与事件日志</h2>
          <div class="row">
            <button onclick="apiCall('/api/clear_logs')">清空日志</button>
            <button class="btn-blue" onclick="exportLogs()">💾 导出 .txt</button>
          </div>
        </div>
        <div id="log-box"></div>
      </div>
    </section>
  </main>

  <footer id="mini-log">
    <span id="last-log">[就绪] 请选择 COM 串口后点击「🔌 连接总线」（无硬件可勾选「模拟演示」体验）。</span>
    <span style="color:#64748b;">Desktop EXE · Win32 RS485 Modbus-RTU · __EDITION_LABEL__</span>
  </footer>

  <script>
    const $ = (id) => document.getElementById(id);
    let connected = false, simulate = false, currentWell = 1, dialBuilt = false, visualDeg = 0;
    let vialFills = [0.60, 0, 0, 0, 0, 0, 0, 0, 0, 0];
    let tasks = [];
    let taskStatuses = [];

    async function apiCall(path, body = null) {
      try {
        const res = await fetch(path, {
          method: body !== null ? 'POST' : 'GET',
          headers: body !== null ? { 'Content-Type': 'application/json' } : {},
          body: body !== null ? JSON.stringify(body) : undefined,
        });
        const data = await res.json();
        if (!data.ok && data.error) alert(data.error);
        await pollStatus();
        return data;
      } catch (e) {
        alert('通信异常: ' + e.message);
      }
    }

    function switchTab(name) {
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
      document.querySelectorAll('.tab-pane').forEach(p => p.classList.toggle('hidden', p.id !== 'tab-' + name));
      if (name === 'sim3d') {
        const iframe = $('sim-iframe');
        if (!iframe.getAttribute('src')) {
          iframe.setAttribute('src', iframe.dataset.src || './sim3d.html');
        }
      }
    }

    function buildDiskSvgOnce() {
      const svg = $('disk-svg');
      const R = 138, orbit = 96;
      let ticks = '';
      for (let i = 0; i < 10; i++) {
        const ta = -Math.PI / 2 + (i * Math.PI * 2) / 10;
        const x1 = Math.cos(ta) * (R + 4), y1 = Math.sin(ta) * (R + 4);
        const x2 = Math.cos(ta) * (R + 11), y2 = Math.sin(ta) * (R + 11);
        ticks += `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="rgba(148,163,184,0.45)" stroke-width="1.5"/>`;
      }
      let wells = '';
      for (let i = 0; i < 10; i++) {
        const w = i + 1;
        const a = -Math.PI / 2 + (i * Math.PI * 2) / 10;
        const x = Math.cos(a) * orbit, y = Math.sin(a) * orbit;
        const r = w === 1 ? 24 : 20;
        wells += `
          <g class="well-node" onclick="moveWell(${w})">
            <title>孔位 #${w} (${((w - 1) * 36).toFixed(0)}°) · 点击直接旋转定位</title>
            <circle id="wr-${w}" class="w-ring" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r}" fill="${w === 1 ? '#78350f' : '#090e1a'}" stroke="${w === 1 ? '#f59e0b' : '#475569'}" stroke-width="1.6"/>
            <circle id="wl-${w}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="0" fill="${w === 1 ? 'rgba(245,158,11,0.65)' : 'rgba(56,189,248,0.68)'}"/>
            <g id="wt-${w}" class="w-lbl" style="transform-origin:${x.toFixed(1)}px ${y.toFixed(1)}px">
              <text x="${x.toFixed(1)}" y="${(y + (w === 1 ? -2 : 4)).toFixed(1)}" text-anchor="middle" fill="#f8fafc" font-size="${w === 1 ? 10.5 : 12}" font-weight="700">${w}</text>
              ${w === 1 ? `<text x="${x.toFixed(1)}" y="${(y + 10).toFixed(1)}" text-anchor="middle" fill="#fde68a" font-size="8.5" font-weight="600">润洗</text>` : ''}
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
      const targetDeg = (currentWell - 1) * 36;
      const curMod = ((visualDeg % 360) + 360) % 360;
      let diff = targetDeg - curMod;
      if (diff > 180) diff -= 360;
      if (diff < -180) diff += 360;
      visualDeg += diff;

      const rotor = $('web-dial-rotor');
      if (rotor) rotor.style.transform = `rotate(${-visualDeg}deg)`;
      $('web-c-well').textContent = `#${String(currentWell).padStart(2, '0')}`;
      $('web-c-deg').textContent = `${targetDeg.toFixed(0)}°`;

      for (let i = 0; i < 10; i++) {
        const w = i + 1, r = w === 1 ? 24 : 20, isAct = w === currentWell;
        const fillPct = Math.min(1, Math.max(0, vialFills[i] || 0));
        const ring = $(`wr-${w}`), liq = $(`wl-${w}`), lbl = $(`wt-${w}`);
        if (ring) {
          ring.setAttribute('stroke', isAct ? '#38bdf8' : (w === 1 ? '#f59e0b' : '#475569'));
          ring.setAttribute('stroke-width', isAct ? '3.5' : '1.6');
        }
        if (liq) liq.setAttribute('r', fillPct > 0.02 ? Math.max(5, (r - 3) * Math.sqrt(fillPct)).toFixed(1) : '0');
        if (lbl) lbl.style.transform = `rotate(${visualDeg}deg)`;
      }
      $('cur-well-badge').textContent = `当前 #${String(currentWell).padStart(2, '0')} · ${targetDeg.toFixed(1)}°`;
      $('d-well').textContent = `#${String(currentWell).padStart(2, '0')}`;
    }

    function renderBatchTable() {
      const tbody = $('batch-tbody');
      if (!tbody) return;
      tbody.innerHTML = tasks.map((t, i) => {
        const st = taskStatuses[i] || '待命';
        const col = st.includes('✓') ? '#4ade80' : (st.includes('注液') ? '#38bdf8' : (st.includes('中止') ? '#f87171' : '#94a3b8'));
        return `
          <tr>
            <td><strong>#${String(t.well).padStart(2, '0')} 样品瓶</strong></td>
            <td style="font-family:Consolas;color:var(--muted);">${((t.well - 1) * 36).toFixed(1)}°</td>
            <td><input type="number" step="0.1" min="0" max="3" value="${t.volume_ml}" style="width:92px;" onchange="tasks[${i}].volume_ml=Number(this.value)||0"/></td>
            <td><input type="number" step="0.1" min="0" value="${t.wait_sec}" style="width:82px;" onchange="tasks[${i}].wait_sec=Number(this.value)||0"/></td>
            <td id="tsk-st-${i}" style="font-weight:600;color:${col};">${st}</td>
          </tr>`;
      }).join('');
    }

    function updateTaskStatusesOnly() {
      for (let i = 0; i < tasks.length; i++) {
        const el = $(`tsk-st-${i}`);
        if (!el) continue;
        const st = taskStatuses[i] || '待命';
        el.textContent = st;
        el.style.color = st.includes('✓') ? '#4ade80' : (st.includes('注液') ? '#38bdf8' : (st.includes('中止') ? '#f87171' : '#94a3b8'));
      }
    }

    async function refreshPorts() {
      const data = await apiCall('/api/init');
      if (!data || !data.ok) return;
      const sel = $('sel-port');
      const prev = sel.value;
      sel.innerHTML = data.ports.map(p => `<option value="${p}">${p}</option>`).join('');
      sel.value = data.ports.includes(prev) ? prev : (data.cfg.bus.port || data.ports[0]);
      $('baud-select').value = String(data.cfg.bus.baudrate || 115200);
      $('d-speed').value = data.cfg.turntable.speed;
      $('d-offset').value = data.cfg.turntable.offset;
      $('cal-revs').value = data.cfg.pump.revs_per_ml;
      if (!tasks.length) {
        tasks = data.tasks;
        taskStatuses = tasks.map(() => '待命');
        renderBatchTable();
      }
    }

    async function toggleConnect() {
      if (connected) { await apiCall('/api/disconnect', {}); return; }
      await apiCall('/api/connect', {
        port: $('sel-port').value,
        baudrate: Number($('baud-select').value),
        use_pump: $('chk-pump').checked,
        use_turntable: $('chk-disk').checked,
        simulate: $('chk-sim').checked,
      });
    }

    async function onSimToggle() {
      const wantSim = $('chk-sim').checked;
      if (wantSim && !connected) {
        await toggleConnect();
      } else if (!wantSim && connected && simulate) {
        await apiCall('/api/disconnect', {});
      }
    }

    async function moveWell(w) {
      if (!connected && $('chk-sim').checked) await toggleConnect();
      await apiCall('/api/move_well', { well: w });
    }
    async function doDispense() {
      if (!connected && $('chk-sim').checked) await toggleConnect();
      await apiCall('/api/dispense', { volume_ml: Number($('dash-vol').value), suck_back: $('dash-sb').checked });
    }
    async function runTurntableDemo() {
      if (!connected && $('chk-sim').checked) await toggleConnect();
      await apiCall('/api/demo_turntable', {
        init_hold: Number($('d-init').value),
        rinse_wait: Number($('d-rinse').value),
        dispense_wait: Number($('d-disp').value),
        speed: Number($('d-speed').value),
        offset: Number($('d-offset').value),
      });
    }
    async function saveDiskCfg() {
      const r = await apiCall('/api/save_disk_cfg', { speed: Number($('d-speed').value), offset: Number($('d-offset').value) });
      if (r && r.ok) alert('转盘参数已保存到 config.yaml');
    }
    function fillGradient() {
      tasks.forEach((t, i) => { t.volume_ml = Number((0.5 + i * 0.25).toFixed(2)); t.wait_sec = 0.5; });
      taskStatuses = tasks.map(() => '待命');
      renderBatchTable();
    }
    async function importCsvFile(e) {
      const file = e.target.files[0]; if (!file) return;
      const text = await file.text();
      const lines = text.trim().split(/\r?\n/).slice(1);
      const map = {};
      for (const line of lines) {
        const [w, v, wt] = line.split(',').map(s => s.trim());
        if (w) map[Number(w)] = { vol: Number(v) || 0, wait: Number(wt) || 0 };
      }
      tasks.forEach(t => { if (map[t.well]) { t.volume_ml = map[t.well].vol; t.wait_sec = map[t.well].wait; } });
      taskStatuses = tasks.map(() => '待命');
      renderBatchTable();
    }
    async function saveTasks() {
      const r = await apiCall('/api/save_tasks', { tasks });
      if (r && r.ok) alert('任务表已保存到 task.csv');
    }
    async function runBatchTasks() {
      if (!connected && $('chk-sim').checked) await toggleConnect();
      await apiCall('/api/run_batch', { tasks, preflush: $('quick-preflush').checked });
    }
    async function applyCalibration() {
      const m = Number($('cal-mass').value);
      if (!m || m <= 0) { alert('请输入大于 0 的天平实测质量'); return; }
      const r = await apiCall('/api/calibrate', { old_revs: Number($('cal-revs').value), mass_g: m });
      if (r && r.ok) { $('cal-revs').value = r.new_revs; alert(`标定完成！revs_per_ml = ${r.new_revs}，已写入 config.yaml`); }
    }
    async function changeMotorId() {
      const oldId = Number($('old-id').value), newId = Number($('new-id').value);
      if (!confirm(`确定将总线上 ID=${oldId} 改为 ID=${newId} 吗？（请确认只接了这一台电机）`)) return;
      const r = await apiCall('/api/change_id', { old_id: oldId, new_id: newId });
      if (r && r.ok) alert(`已写入新 ID=${newId}，请断电重启电机生效。`);
    }
    function exportLogs() {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([$('log-box').textContent], { type: 'text/plain;charset=utf-8' }));
      a.download = 'sushi_modbus_log.txt'; a.click();
    }

    function updateMotorCard(prefix, s) {
      if (!s) {
        $(`${prefix}-v`).textContent = '--';
        $(`${prefix}-ma`).textContent = '--';
        $(`${prefix}-deg`).textContent = '--';
        $(`${prefix}-flag`).className = 'badge badge-off';
        $(`${prefix}-flag`).textContent = connected ? '未启用' : '未连接';
        return;
      }
      $(`${prefix}-v`).textContent = `${Number(s.voltage_v).toFixed(1)}V`;
      $(`${prefix}-ma`).textContent = `${s.current_ma}mA`;
      $(`${prefix}-deg`).textContent = `${Number(s.pos_deg).toFixed(1)}°`;
      const stalled = s.flags && (s.flags.stall || s.flags.stall_protect);
      $(`${prefix}-flag`).className = 'badge ' + (stalled ? 'badge-err' : 'badge-ok');
      $(`${prefix}-flag`).textContent = stalled ? '堵转告警!' : (s.flags && s.flags.in_position ? '到位就绪' : '运转中');
    }

    async function pollStatus() {
      try {
        const res = await fetch('/api/state');
        const s = await res.json();
        if (!s.ok) return;
        connected = s.connected; simulate = s.simulate; currentWell = s.current_well; vialFills = s.vial_fills;
        const b = $('conn-badge');
        b.className = 'conn-pill' + (connected ? (simulate ? ' sim' : ' live') : '');
        b.innerHTML = `<i class="conn-dot"></i><span>${connected ? (simulate ? '模拟演示中' : '串口已连 · ' + s.port) : '未连接'}</span>`;
        const btn = $('btn-connect');
        btn.textContent = connected ? '断开连接' : '🔌 连接总线';
        btn.className = connected ? 'btn-green' : 'btn-blue';

        updateMotorCard('p', s.pump_tel);
        updateMotorCard('d', s.disk_tel);

        $('dash-prog').value = $('batch-prog').value = s.progress_pct || 0;
        $('batch-stat').textContent = s.batch_label || '就绪 (9 样品孔)';
        if (Array.isArray(s.task_statuses) && s.task_statuses.length) {
          taskStatuses = s.task_statuses;
          updateTaskStatusesOnly();
        }
        const logTxt = (s.logs || []).join('\n');
        const box = $('log-box');
        if (box && box.textContent !== logTxt) {
          box.textContent = logTxt;
          box.scrollTop = box.scrollHeight;
        }
        if (s.logs && s.logs.length) {
          $('last-log').textContent = s.logs[s.logs.length - 1];
        }
        renderDiskSvg();
      } catch (_) {}
    }

    renderDiskSvg();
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


def _load_sim3d_bytes() -> bytes:
    """Locate bundled or workspace sim3d.html for the embedded 3D tab."""
    cands = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        cands.append(Path(sys._MEIPASS) / "sim3d.html")
    here = Path(__file__).resolve().parent
    cands += [
        here.parent.parent / "web" / "sim3d.html",
        here.parent.parent / "cc牌回转寿司_双电机系统总览.html",
    ]
    for p in cands:
        if p.exists():
            return p.read_bytes()
    return b"<html><body style='background:#060b16;color:#94a3b8;font-family:sans-serif;padding:40px;'>sim3d.html not found</body></html>"


def launch_desktop_app(edition: str = "lite") -> None:
    is_pro = (edition == "pro")
    title = "cc牌回转寿司(3店) · 双电机自动分液控制台【全能版】" if is_pro else "cc牌回转寿司(3店) · 双电机自动分液控制台【精简版】"
    html_bytes = (
        HTML_TEMPLATE
        .replace("__TITLE__", title)
        .replace("__EDITION_LABEL__", "桌面全能版 Pro" if is_pro else "桌面精简版 Lite")
        .replace("__PRO_ONLY__", "" if is_pro else "hidden")
        .encode("utf-8")
    )
    sim3d_bytes = _load_sim3d_bytes()

    logs = []
    heartbeat = {"seen": False, "last": time.monotonic()}
    closed_evt = threading.Event()
    state = {
        "simulate": False,
        "vial_fills": [0.60] + [0.0] * 9,
        "progress_pct": 0,
        "batch_label": "就绪 (9 样品孔)",
        "task_statuses": ["待命"] * 9,
        "busy": False,
        "pump_tel": None,
        "disk_tel": None,
    }

    def add_log(msg: str) -> None:
        logs.append(msg)
        if len(logs) > 300:
            del logs[:60]

    ctrl = SushiAppController(on_log=add_log)

    def run_bg(fn):
        if not ctrl.connected:
            return {"ok": False, "error": "请先点击右上角「🔌 连接总线」（无硬件可勾选「模拟演示」体验）。"}
        if state["busy"]:
            return {"ok": False, "error": "当前任务正在执行中，请稍候或点击紧急急停。"}
        state["busy"] = True
        ctrl.stop_evt.clear()

        def worker():
            try:
                fn()
            except InterruptedError:
                ctrl.log("[异常] 已手动中止。")
                state["task_statuses"] = [
                    "已中止" if s in ("注液中...", "排队中") else s
                    for s in state["task_statuses"]
                ]
            except Exception as exc:
                ctrl.log(f"[异常] {exc}")
                state["task_statuses"] = [
                    "已中止" if s in ("注液中...", "排队中") else s
                    for s in state["task_statuses"]
                ]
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
            elif path in ("/sim3d.html", "/sim3d", "/3d"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(sim3d_bytes)))
                self.end_headers()
                self.wfile.write(sim3d_bytes)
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
                    "task_statuses": state["task_statuses"],
                    "pump_tel": state["pump_tel"],
                    "disk_tel": state["disk_tel"],
                    "logs": logs[-120:],
                })
            else:
                self.send_error(404)

        def do_POST(self):
            heartbeat["seen"] = True
            heartbeat["last"] = time.monotonic()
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
                    state["task_statuses"] = [
                        "已中止" if s in ("注液中...", "排队中") else s
                        for s in state["task_statuses"]
                    ]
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
                        state["task_statuses"] = ["排队中"] * len(rows)
                        if pf:
                            state["batch_label"] = "预充 #01 润洗孔..."
                            ctrl.move_to_well(1)
                            ctrl.preflush()
                        for idx, r in enumerate(rows):
                            state["task_statuses"][idx] = "注液中..."
                            state["batch_label"] = f"注液 #{r['well']:02d} ({idx + 1}/{len(rows)})"
                            ctrl.move_to_well(r["well"])
                            ctrl.dispense(r["volume_ml"])
                            state["vial_fills"][r["well"] - 1] = min(1.0, float(r["volume_ml"]) / 3.0)
                            if float(r.get("wait_sec", 0)) > 0:
                                ctrl._sleep(float(r["wait_sec"]))
                            state["task_statuses"][idx] = "✓ 完成"
                            state["progress_pct"] = int((idx + 1) / len(rows) * 100)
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
    win_size = "1320,820" if is_pro else "1240,780"
    proc = None
    start_ts = time.monotonic()
    if browser:
        proc = subprocess.Popen([
            browser,
            f"--app={url}",
            f"--window-size={win_size}",
            "--guest",
            "--disable-sync",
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
