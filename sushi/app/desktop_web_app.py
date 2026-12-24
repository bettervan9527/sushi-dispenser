"""
Unified Material-3 Desktop Shell for 环序滴注台(回转寿司) EXEs (Pro & Lite).
- Pixel-consistent with https://sushi-dispenser.vagano.cn/ (Day/Night themes, 10/12-well switch)
- Backed by Win32 ctypes serial (motor_core.SushiAppController, zero pip deps)
- Bundles sim3d.html for the embedded "3D 仿真与接线图" tab
- Launches Edge/Chrome in --app --guest --disable-sync mode with heartbeat keep-alive
"""

import csv
from datetime import datetime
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
  <link rel="icon" type="image/png" sizes="256x256" href="/favicon.png" />
  <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
  <link rel="icon" type="image/x-icon" href="/favicon.ico" />
  <style>
    :root {color-scheme:light; --bg:#f3f5f8; --card:#ffffff; --line:#d3dae4; --ink:#202b3b; --muted:#516074; --blue:#255988;
      --brand: #e4edf8;
      --pill: #eaf0f6;
      --pill-ink: #38485c;
      --offline: #667587;
      --control: #f7f9fc;
      --danger-bg: #ffedf0;
      --danger-ink: #983646;
      --danger-line: #deabb1;
      --stage: #f4f7fa;
      --stage-line: #d9e1ea;
      --pump-bg: #eaf5fa;
      --pump-line: #2681ab;
      --disk-bg: #f1effa;
      --disk-line: #836baa;
      --kpi-label: #4c5c70;
      --on-blue: #fff;
    }
    :root[data-theme="night"] {color-scheme:dark; --bg:#111217; --card:#1b1c21; --line:#383940; --ink:#e1e1e7; --muted:#b5b6c0; --blue:#abc9fa;
      --brand: #253040;
      --pill: #2a2c34;
      --pill-ink: #d0d2dd;
      --offline: #888995;
      --control: #27282f;
      --danger-bg: #34252b;
      --danger-ink: #f0babe;
      --danger-line: #583941;
      --stage: #16171b;
      --stage-line: #31323a;
      --pump-bg: #162e3a;
      --pump-line: #07acf0;
      --disk-bg: #242231;
      --disk-line: #926acf;
      --kpi-label: #bfc1cd;
      --on-blue: #14243b;
    }
    * {box-sizing:border-box}
    body {margin:0; min-height:100vh; display:flex; flex-direction:column; background:var(--bg); color:var(--ink); font:14px/1.45 "Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; font-variant-numeric:tabular-nums}
    h1,h2 {margin:0} h1 {font-size:16px} h2 {display:flex; align-items:center; gap:8px; flex-wrap:wrap; font-size:17px} h2 span {font-size:12px; font-weight:400; color:var(--muted)}
    .defs {position:absolute; width:0; height:0} .icon {width:19px; height:19px; stroke:currentColor; stroke-width:1.8; stroke-linecap:round; stroke-linejoin:round; fill:none; color:var(--blue); flex:none}
    header,.tabs,footer {padding:12px 20px; border-bottom:1px solid var(--line)}
    header,.brand,.brand-sub,.bar,.tabs,.row,.card-head,.tel-title,.chk,.seg-group,button {display:flex; align-items:center; gap:8px}
    header,.card-head,.tel-title,footer {justify-content:space-between} header,.bar,.row,.card-head,.tabs {flex-wrap:wrap}
    .brand {gap:12px} .logo-badge {border-radius:10px; background:var(--brand); padding:8px; display:grid; place-items:center} .logo-badge .icon {width:25px;height:25px}
    .brand-sub {font-size:11px; color:var(--muted); margin-top:3px} .domain-pill,.badge {border-radius:20px; background:var(--pill); color:var(--pill-ink); padding:3px 9px; font-size:12px}
    .conn-dot {display:inline-block; background:var(--offline); width:6px; height:6px; border-radius:50%; margin-right:5px}
    button,select,input {font:inherit} button,select,input[type=number] {padding:7px 10px; border:1px solid var(--line); border-radius:9px; background:var(--control); color:var(--ink); font-size:12px; font-weight:550}
    input[type=checkbox] {appearance:none; width:14px; height:14px; margin:0; background:var(--blue); border-radius:4px; display:grid; place-items:center} input[type=checkbox]:not(:checked) {background:var(--card); border:1px solid var(--muted)} input:checked::after {content:'✓'; font-weight:800; font-size:11px; color:var(--on-blue)}
    .chk {font-size:12px; color:var(--muted); gap:5px} .seg-group {gap:0; padding:2px; border:1px solid var(--line); border-radius:20px} .seg-btn,.tab-btn {border:0; background:transparent; color:var(--muted); border-radius:18px}
    .active,.btn-blue {background:var(--blue); color:var(--on-blue)} .active .icon,.btn-blue .icon {color:inherit}
    .btn-red {background:var(--danger-bg); color:var(--danger-ink); border-color:var(--danger-line)} .tabs {background:var(--card); padding-block:9px} .tab-btn {padding-inline:13px}
    main {width:min(100%,1360px); margin:0 auto; padding:16px 20px; flex:1}
    .grid-2 {display:grid; grid-template-columns:minmax(0,1.15fr) minmax(0,1fr); gap:16px; align-items:start}
    .stack,.card,.tel-block {display:grid; gap:13px} .card {min-width:0; padding:16px; background:var(--card); border:1px solid var(--line); border-radius:15px}
    .disk-wrap {background:var(--stage); border:1px solid var(--stage-line); border-radius:12px; display:grid; place-items:center; padding:8px; min-height:375px} #disk-svg {width:min(100%,410px); height:auto}
    .tel-block {background:var(--pump-bg); border-left:5px solid var(--pump-line); border-radius:9px; padding:11px 13px; gap:9px} .tel-block + .tel-block {background:var(--disk-bg); border-color:var(--disk-line)}
    .tel-title {font-weight:650} .tel-title>span:first-child {display:flex;align-items:center;gap:6px} .badge {background:var(--pill);font-size:11px}
    .tel-grid {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:5px} .kpi-label {font-size:12px;color:var(--kpi-label)} .kpi-val {font-weight:700;font-size:16px}
    #dash-vol {width:74px} progress {accent-color:var(--blue); width:100%; height:7px} .hidden {display:none !important}
    footer {display:flex;flex-wrap:wrap;gap:8px;border-top:1px solid var(--line);border-bottom:0;background:var(--card);font-size:12px;color:var(--muted)}
    @media(max-width:960px){.grid-2 {grid-template-columns:minmax(0,1fr)}}
    @media(max-width:600px){header,.tabs,main,footer{padding:12px}.tabs{gap:4px}.disk-wrap{min-height:0}.card{padding:13px}.grid-2,.stack{gap:12px}}
    button, .chk, .well-node {cursor:pointer}
    button:hover {border-color:var(--blue)}
    :focus-visible {outline:2px solid var(--blue);outline-offset:2px}
    .conn-pill.live .conn-dot,.conn-pill.sim .conn-dot {background:var(--pump-line)}
    .badge-err {background:var(--danger-bg);color:var(--danger-ink)}
    .table-wrap {overflow-x:auto}
    table {width:100%;border-collapse:collapse;white-space:nowrap}
    th,td {padding:8px;text-align:left;border-bottom:1px solid var(--line)}
    th,.notice {background:var(--pill);color:var(--pill-ink)}
    .notice,#log-box {padding:12px;border-radius:10px}
    #log-box {height:52vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;background:var(--stage);font:13px/1.5 Consolas,monospace}
    #mini-log {overflow-wrap:anywhere}
    .sim-frame {width:100%;height:72vh;border:1px solid var(--line);border-radius:12px}
    a {color:var(--blue)}
    #web-dial-rotor,.w-lbl {transition:transform .58s cubic-bezier(.22,1,.36,1)}
    .w-lbl {pointer-events:none;user-select:none}
    #disk-svg text {fill:var(--ink)}
    #disk-svg > text:first-of-type,#disk-svg polygon {fill:var(--blue)}
    #web-dial-rotor > circle:first-child {fill:var(--pill);stroke:var(--offline)}
    .w-ring,#disk-svg > circle {fill:var(--card);stroke:var(--offline)}
    .w-ring[stroke-width="3.5"] {fill:var(--brand);stroke:var(--blue)}
    :root:not([data-theme="night"]) [id^="tsk-st-"] {color:var(--ink) !important}
    .menu-wrap {position:relative;display:inline-flex}
    .menu-pop {position:absolute;top:calc(100% + 6px);right:0;min-width:196px;background:var(--card);border:1px solid var(--line);border-radius:10px;box-shadow:0 8px 24px rgba(15,23,42,.15);padding:5px;z-index:40;display:flex;flex-direction:column;gap:2px}
    .menu-pop.hidden {display:none}
    .menu-item {display:flex;align-items:center;gap:7px;width:100%;text-align:left;border:0;border-radius:7px;background:transparent;padding:7px 10px;font-size:12px;font-weight:550;color:var(--ink)}
    .menu-item:hover {background:var(--pill);color:var(--blue);border-color:transparent}
    .menu-sep {height:1px;background:var(--line);margin:4px 6px}
  </style>
</head>
<body>
<svg class="defs" aria-hidden="true"><defs>
  <symbol id="bolt" viewBox="0 0 24 24"><path d="m14 2-11 13h9l-2 7 11-13h-9z"/></symbol>
  <symbol id="list" viewBox="0 0 24 24"><path d="M4 5h16M4 10h16M4 15h8m-8 4h5m5-2 2 2 4-4"/></symbol>
  <symbol id="disc" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2"/><path d="M12 6h.01M7 10h.01m1 6h.01m8 0h.01m1-6h.01"/></symbol>
  <symbol id="drop" viewBox="0 0 24 24"><path d="M12 2C10 7 4.5 11.5 4.5 15a7.5 7.5 0 0 0 15 0C19.5 11.5 14 7 12 2Z"/><path d="M8.3 15a3.7 3.7 0 0 0 3.7 3.7"/></symbol>
  <symbol id="meter" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="15" rx="2"/><path d="M6 12h3l2-4 3 7 2-4h2m-10 11h8"/></symbol>
  <symbol id="plug" viewBox="0 0 24 24"><path d="M8 3v5m8-5v5M5 8h14v2a7 7 0 0 1-14 0V8Zm7 9v4"/></symbol>
  <symbol id="scale" viewBox="0 0 24 24"><path d="M3 20h18M6 17l1-6h10l1 6ZM6 7h12m-6 0v4"/><circle cx="12" cy="14.3" r=".7"/></symbol>
  <symbol id="cube" viewBox="0 0 24 24"><path d="m12 2 9 5v10l-9 5-9-5V7Zm-9 5 9 5 9-5m-9 5v10"/></symbol>
  <symbol id="log" viewBox="0 0 24 24"><path d="M5 3h14v18H5zM8 8h8m-8 4h8m-8 4h5"/></symbol>
  <symbol id="layers" viewBox="0 0 24 24"><path d="m2 9 10-6 10 6-10 6z" fill="currentColor" stroke="none"/><path d="m5 13 7 4 7-4v4l-7 4-7-4z" fill="currentColor" stroke="none"/></symbol>
  <symbol id="wrench" viewBox="0 0 24 24"><path d="M14 7a5 5 0 0 0-7-4l3 3-1 3-3 1-3-3a5 5 0 0 0 7 7l7 7a2.8 2.8 0 0 0 4-4l-7-7a5 5 0 0 0 0-3Z"/></symbol>
  <symbol id="upload" viewBox="0 0 24 24"><path d="M12 15V4m-4 4 4-4 4 4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/></symbol>
  <symbol id="download" viewBox="0 0 24 24"><path d="M12 4v11m-4-4 4 4 4-4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/></symbol>
  <symbol id="save" viewBox="0 0 24 24"><path d="M5 3h11l3 3v15H5zM8 3v6h7V3M8 21v-7h8v7"/></symbol>
  <symbol id="extlink" viewBox="0 0 24 24"><path d="M14 4h6v6M20 4l-9 9M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></symbol>
  <symbol id="swap" viewBox="0 0 24 24"><path d="M7 11V4m-3 3 3-3 3 3M17 13v7m-3-3 3 3 3-3"/></symbol>
  <symbol id="chevron" viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></symbol>
</defs></svg>

  <header>
    <div class="brand">
      <div class="logo-badge"><img src="/favicon.svg" alt="🍣" style="width:28px;height:28px;display:block;"/></div>
      <div class="brand-txt">
        <h1>环序滴注台(回转寿司) · 双电机自动分液控制台</h1>
        <div class="brand-sub">
          <span class="domain-pill">__EDITION_LABEL__</span>
          <span id="conn-badge" class="conn-pill"><i class="conn-dot"></i><span>未连接</span></span>
        </div>
      </div>
    </div>

    <div class="bar">
      <label class="chk">外观
        <select id="theme-select" aria-label="界面外观">
          <option value="day">日间</option>
          <option value="night">夜间</option>
        </select>
      </label>
      <select id="sel-port" title="串口号" style="width:90px;"></select>
      <button onclick="refreshPorts()" title="刷新本机 COM 串口" style="padding:7px 9px;">↻</button>
      <select id="baud-select" title="RS485 波特率">
        <option value="115200" selected>115200 bps</option>
        <option value="9600">9600 bps</option>
        <option value="57600">57600 bps</option>
      </select>
      <label class="chk"><input id="chk-pump" type="checkbox" checked />蠕动泵(ID1)</label>
      <label class="chk"><input id="chk-disk" type="checkbox" checked />转盘(ID2)</label>
      <label class="chk"><input id="chk-sim" type="checkbox" onchange="onSimToggle()" />模拟演示</label>
      <button id="btn-connect" class="btn-blue" onclick="toggleConnect()"><svg class="icon" aria-hidden="true"><use href="#plug"/></svg> 连接总线</button>
      <button onclick="apiCall('/api/release_stall')">解除堵转</button>
      <button class="btn-red" onclick="apiCall('/api/estop')">紧急急停</button>
    </div>
  </header>

  <nav id="tab-nav" class="tabs">
    <button class="tab-btn active" data-tab="dash" onclick="switchTab('dash')"><svg class="icon" aria-hidden="true"><use href="#layers"/></svg> 可视化操控台</button>
    <button class="tab-btn __PRO_ONLY__" data-tab="batch" onclick="switchTab('batch')"><svg class="icon" aria-hidden="true"><use href="#list"/></svg> 批量分液 (CSV)</button>
    <button class="tab-btn __PRO_ONLY__" data-tab="demo" onclick="switchTab('demo')"><svg class="icon" aria-hidden="true"><use href="#disc"/></svg> 转盘独立演示</button>
    <button class="tab-btn __PRO_ONLY__" data-tab="calib" onclick="switchTab('calib')"><svg class="icon" aria-hidden="true"><use href="#scale"/></svg> 标定与电机维护</button>
    <button class="tab-btn" data-tab="sim3d" onclick="switchTab('sim3d')"><svg class="icon" aria-hidden="true"><use href="#cube"/></svg> 3D 仿真与接线图</button>
    <button class="tab-btn __PRO_ONLY__" data-tab="log" onclick="switchTab('log')"><svg class="icon" aria-hidden="true"><use href="#log"/></svg> Modbus 监控日志</button>
  </nav>

  <main>
    <!-- TAB 1: DASHBOARD -->
    <section id="tab-dash" class="tab-pane">
      <div class="grid-2">
        <div class="card">
          <div class="card-head">
            <h2><svg class="icon" aria-hidden="true"><use href="#disc"/></svg> <span id="disk-title" style="font-size:inherit;font-weight:700;color:var(--ink);">12 孔转盘交互视图</span> <span>（点击任意孔位直接定位）</span></h2>
            <div class="row" style="gap:6px;">
              <div class="seg-group" title="切换 10 孔 / 12 孔转盘规格">
                <button id="nw-10" class="seg-btn" onclick="setNumWells(10)">10孔</button>
                <button id="nw-12" class="seg-btn active" onclick="setNumWells(12)">12孔</button>
              </div>
              <span id="cur-well-badge" class="domain-pill">当前 #01 · 0.0°</span>
            </div>
          </div>
          <div class="disk-wrap">
            <svg id="disk-svg" viewBox="-185 -200 370 380"></svg>
          </div>
          <div class="row">
            <button class="btn-amber" onclick="apiCall('/api/zero')">软清零 (#1=0°)</button>
            <button onclick="moveWell(1)">回 1 号润洗孔</button>
            <button id="btn-next-well" class="btn-blue" onclick="moveWell((currentWell % numWells) + 1)">下一孔 (+30°)</button>
            <button class="btn-purple __PRO_ONLY__" onclick="runTurntableDemo()"><svg class="icon" aria-hidden="true"><use href="#disc"/></svg> 转盘独立演示</button>
          </div>
        </div>

        <div class="stack">
          <div class="card">
            <div class="card-head">
              <h2><svg class="icon" aria-hidden="true"><use href="#meter"/></svg> 双电机实时遥测</h2>
              <button style="padding:4px 10px;font-size:11.5px;" onclick="pollStatus()">刷新状态</button>
            </div>
            <div class="tel-block">
              <div class="tel-title"><span><svg class="icon" aria-hidden="true"><use href="#drop"/></svg> ID=1 蠕动泵 (润泽 42)</span><span id="p-flag" class="badge badge-off">未连接</span></div>
              <div class="tel-grid">
                <div class="kpi"><div class="kpi-label">母线电压</div><div id="p-v" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">相电流</div><div id="p-ma" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">累计角度</div><div id="p-deg" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">导程/圈</div><div class="kpi-val">360°</div></div>
              </div>
            </div>
            <div class="tel-block">
              <div class="tel-title"><span><svg class="icon" aria-hidden="true"><use href="#disc"/></svg> <span id="disk-tel-title">ID=2 12孔转盘 (DLE42 10:1)</span></span><span id="d-flag" class="badge badge-off">未连接</span></div>
              <div class="tel-grid">
                <div class="kpi"><div class="kpi-label">母线电压</div><div id="d-v" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">相电流</div><div id="d-ma" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">当前角度</div><div id="d-deg" class="kpi-val">--</div></div>
                <div class="kpi"><div class="kpi-label">当前孔号</div><div id="d-well" class="kpi-val">#01</div></div>
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <h2><svg class="icon" aria-hidden="true"><use href="#drop"/></svg> 蠕动泵控制 (ID=1)</h2>
              <select id="dash-liquid" aria-label="当前液体配方" onchange="selectLiquid(this.value)" style="max-width:190px;"></select>
            </div>
            <div class="row">
              <span style="font-size:12.5px;color:var(--muted);">滴液体积 (mL):</span>
              <input id="dash-vol" type="number" step="0.1" min="0" max="3" value="1.0" />
              <label class="chk"><input id="dash-sb" type="checkbox" checked />防挂滴回吸</label>
              <button class="btn-blue" onclick="doDispense()">定量滴液</button>
            </div>
            <div class="row">
              <button onclick="apiCall('/api/preflush', {volume_ml: 2.0})">排空预充 (2mL)</button>
              <button onclick="apiCall('/api/pump_rev', {revs: 1})">正转 1 圈</button>
              <button onclick="apiCall('/api/pump_rev', {revs: -1})">反转 1 圈</button>
            </div>
            <div class="row __PRO_ONLY__">
              <button onclick="apiCall('/api/pump_jog', {speed: 720})">▶ 连续正转</button>
              <button onclick="apiCall('/api/pump_jog', {speed: -720})">◀ 连续反转</button>
              <button class="btn-red" onclick="apiCall('/api/pump_stop')">⏹ 停泵</button>
            </div>
          </div>

          <div class="card">
            <div class="card-head">
              <h2><svg class="icon" aria-hidden="true"><use href="#bolt"/></svg> 一键快捷批量分液</h2>
              <span id="batch-stat" style="font-size:11.5px;color:var(--muted);font-family:Consolas;">就绪</span>
            </div>
            <div class="row">
              <label class="chk"><input id="quick-preflush" type="checkbox" checked />分液前在 #1 润洗孔预充</label>
              <button id="btn-quick-batch" class="btn-blue" onclick="runBatchTasks()">▶ 按任务表自动分液 (11孔)</button>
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
          <h2><svg class="icon" aria-hidden="true"><use href="#list"/></svg> <span id="batch-title" style="font-size:inherit;font-weight:700;color:var(--ink);">批量分液任务表（2~12 号样品瓶，单瓶安全上限 3.0 mL）</span></h2>
          <div class="row">
            <input id="csv-file-input" type="file" accept=".csv" class="hidden" onchange="importCsvFile(event)" />
            <div class="menu-wrap">
              <button onclick="toggleMenu('menu-batch-io', event)"><svg class="icon" aria-hidden="true"><use href="#swap"/></svg> 导入 / 导出 <svg class="icon" style="width:13px;height:13px;" aria-hidden="true"><use href="#chevron"/></svg></button>
              <div id="menu-batch-io" class="menu-pop hidden">
                <button class="menu-item" onclick="closeMenus();document.getElementById('csv-file-input').click()"><svg class="icon" aria-hidden="true"><use href="#upload"/></svg> 导入分液任务 (.csv)</button>
                <button class="menu-item" onclick="closeMenus();saveTasks()"><svg class="icon" aria-hidden="true"><use href="#save"/></svg> 保存到本地 task.csv</button>
                <button class="menu-item" onclick="closeMenus();exportTasksCsv()"><svg class="icon" aria-hidden="true"><use href="#download"/></svg> 导出下载 task.csv</button>
              </div>
            </div>
            <div class="menu-wrap">
              <button onclick="toggleMenu('menu-batch-fill', event)"><svg class="icon" aria-hidden="true"><use href="#bolt"/></svg> 批量填充 <svg class="icon" style="width:13px;height:13px;" aria-hidden="true"><use href="#chevron"/></svg></button>
              <div id="menu-batch-fill" class="menu-pop hidden" style="min-width:236px;" onclick="event.stopPropagation()">
                <div style="padding:6px 8px;display:flex;flex-direction:column;gap:6px;font-size:11.5px;color:var(--muted);">
                  <div style="display:flex;align-items:center;gap:5px;">
                    <span>范围</span>
                    <input id="fill-start" type="number" step="0.1" min="0" max="3" value="0.5" style="width:58px;padding:3px 6px;font-size:11.5px;" />
                    <span>~</span>
                    <input id="fill-end" type="number" step="0.1" min="0" max="3" value="2.5" style="width:58px;padding:3px 6px;font-size:11.5px;" />
                    <span>mL</span>
                  </div>
                  <div style="display:flex;align-items:center;gap:5px;">
                    <span>孔后等待</span>
                    <input id="fill-wait" type="number" step="0.1" min="0" value="0.5" style="width:58px;padding:3px 6px;font-size:11.5px;" />
                    <span>s</span>
                  </div>
                </div>
                <div class="menu-sep"></div>
                <button class="menu-item" onclick="applyFillAlgo('uniform')">统一等量填充（全填起始值）</button>
                <button class="menu-item" onclick="applyFillAlgo('linear_asc')">等差递增梯度（起始 → 结束）</button>
                <button class="menu-item" onclick="applyFillAlgo('linear_desc')">等差递减梯度（结束 → 起始）</button>
                <button class="menu-item" onclick="applyFillAlgo('geometric')">等比梯度填充（倍增曲线）</button>
                <button class="menu-item" onclick="applyFillAlgo('triplicate')">三平行分组梯度（每3孔一组）</button>
                <div class="menu-sep"></div>
                <button class="menu-item" onclick="applyFillAlgo('reverse')">翻转当前体积顺序</button>
                <button class="menu-item" onclick="applyFillAlgo('zero')">全部清零（0 mL）</button>
              </div>
            </div>
            <button class="btn-blue" onclick="runBatchTasks()">▶ 启动批量分液</button>
          </div>
        </div>
        <div class="table-wrap"><table>
          <thead><tr><th>孔位</th><th>角度 (°)</th><th>注液体积 (mL)</th><th>孔后等待 (s)</th><th>执行状态</th></tr></thead>
          <tbody id="batch-tbody"></tbody>
        </table></div>
        <progress id="batch-prog" value="0" max="100"></progress>
      </div>
    </section>

    <!-- TAB 3: TURNTABLE DEMO -->
    <section id="tab-demo" class="tab-pane hidden">
      <div class="card" style="max-width:640px;">
        <div class="card-head"><h2><svg class="icon" aria-hidden="true"><use href="#disc"/></svg> <span id="demo-title" style="font-size:inherit;font-weight:700;color:var(--ink);">12 孔转盘独立演示参数（不联动蠕动泵）</span></h2></div>
        <div class="row">
          <span style="width:200px;color:var(--muted);">转盘孔数规格:</span>
          <select id="d-wells" onchange="setNumWells(this.value)" style="width:230px;">
            <option value="10">10 孔 (36°/孔 · #2~#10样品)</option>
            <option value="12" selected>12 孔 (30°/孔 · #2~#12样品)</option>
          </select>
        </div>
        <div class="row"><span style="width:200px;color:var(--muted);">初始化回零停顿 (s):</span><input id="d-init" type="number" step="0.5" value="2.0" style="width:110px;" /></div>
        <div class="row"><span style="width:200px;color:var(--muted);">1 号润洗孔停留 (s):</span><input id="d-rinse" type="number" step="0.5" value="5.0" style="width:110px;" /></div>
        <div class="row"><span id="d-disp-lbl" style="width:200px;color:var(--muted);">2~12 号孔每孔停留 (s):</span><input id="d-disp" type="number" step="0.5" value="4.0" style="width:110px;" /></div>
        <div class="row"><span style="width:200px;color:var(--muted);">转盘转速 (°/s):</span><input id="d-speed" type="number" step="5" value="30" style="width:110px;" /></div>
        <div class="row"><span style="width:200px;color:var(--muted);">1 号孔角度微调 offset (°):</span><input id="d-offset" type="number" step="0.5" value="0" style="width:110px;" /></div>
        <div class="row" style="margin-top:6px;">
          <button class="btn-blue" onclick="runTurntableDemo()">▶ 启动转盘独立演示</button>
          <button onclick="saveDiskCfg()"><svg class="icon" aria-hidden="true"><use href="#save"/></svg> 保存到 config.yaml</button>
        </div>
      </div>
    </section>

    <!-- TAB 4: CALIBRATION & MAINTENANCE -->
    <section id="tab-calib" class="tab-pane hidden">
      <div class="grid-2">
        <div class="card">
          <div class="card-head">
            <h2><svg class="icon" aria-hidden="true"><use href="#scale"/></svg> 蠕动泵称重标定 (ID=1)</h2>
            <select id="cal-liquid" aria-label="选择标定液体" onchange="selectLiquid(this.value)" style="max-width:190px;"></select>
          </div>
          <p style="font-size:12.5px;color:var(--muted);line-height:1.6;">
            先选定目标液体并填入密度 ρ，出液 1.0 mL 后填入天平实测质量 m，系统按 <code>revs新 = revs旧 × ρ / m</code> 自动保存至当前液体配方与 <code>config.yaml</code>（每圈 3200 脉冲）。
          </p>
          <div class="row"><button class="btn-blue" onclick="apiCall('/api/dispense', {volume_ml: 1.0, suck_back: false})"><svg class="icon" aria-hidden="true"><use href="#drop"/></svg> 标定出液 1.0 mL (关闭回吸)</button></div>
          <div class="row">
            <span style="width:155px;color:var(--muted);">液体密度 ρ (g/mL):</span>
            <input id="cal-density" type="number" step="0.001" min="0.1" max="5" value="1.0000" style="width:105px;" onchange="saveLiquidPreset(true)" />
            <span style="color:var(--muted);font-size:12px;">泵速 (°/s):</span>
            <input id="cal-speed" type="number" step="30" min="60" max="1440" value="720" style="width:82px;" onchange="saveLiquidPreset(true)" />
          </div>
          <div class="row">
            <span style="width:155px;color:var(--muted);">防挂滴回吸 (mL):</span>
            <input id="cal-suck" type="number" step="0.05" min="0" max="1" value="0.1" style="width:105px;" onchange="saveLiquidPreset(true)" />
            <span style="color:var(--muted);font-size:12px;">静置 (s):</span>
            <input id="cal-drip" type="number" step="0.1" min="0" max="10" value="1.0" style="width:82px;" onchange="saveLiquidPreset(true)" />
          </div>
          <div class="row">
            <span style="width:155px;color:var(--muted);">当前 revs_per_ml:</span>
            <input id="cal-revs" type="number" step="0.0001" value="19.2409" style="width:105px;" onchange="saveLiquidPreset(true)" />
            <span style="color:var(--muted);font-size:11.5px;">（以上参数修改后自动保存）</span>
          </div>
          <div class="row">
            <span style="width:155px;color:var(--muted);">天平实测质量 m (g):</span>
            <input id="cal-mass" type="number" step="0.0001" placeholder="如 1.0000" style="width:105px;" />
            <button class="btn-blue" onclick="applyCalibration()">计算并保存</button>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h2><svg class="icon" aria-hidden="true"><use href="#wrench"/></svg> 电机维护 & 修改 Modbus ID</h2></div>
          <div class="row">
            <button onclick="apiCall('/api/release_stall')">解除双电机堵转</button>
            <button onclick="apiCall('/api/zero')">双轴软清零</button>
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

      <div class="card" style="margin-top:14px;">
        <div class="card-head">
          <h2><svg class="icon" aria-hidden="true"><use href="#list"/></svg> 标定历史记录与统计 <span style="font-size:11.5px;font-weight:400;color:var(--muted);">（自动保存至 sushi/config/calibration_history.csv）</span></h2>
          <div class="row" style="gap:6px;">
            <select id="cal-hist-filter" aria-label="筛选液体" onchange="renderCalibHistory()" style="font-size:12px;">
              <option value="current">仅当前液体</option>
              <option value="all">全部液体</option>
            </select>
            <input id="calib-csv-input" type="file" accept=".csv" class="hidden" onchange="importCalibCsv(event)" />
            <input id="params-json-input" type="file" accept=".json" class="hidden" onchange="importParamsJson(event)" />
            <div class="menu-wrap">
              <button onclick="toggleMenu('menu-calib-io', event)"><svg class="icon" aria-hidden="true"><use href="#swap"/></svg> 导入 / 导出 <svg class="icon" style="width:13px;height:13px;" aria-hidden="true"><use href="#chevron"/></svg></button>
              <div id="menu-calib-io" class="menu-pop hidden">
                <button class="menu-item" onclick="closeMenus();exportCalibCsv()"><svg class="icon" aria-hidden="true"><use href="#download"/></svg> 导出标定历史 (.csv)</button>
                <button class="menu-item" onclick="closeMenus();document.getElementById('calib-csv-input').click()"><svg class="icon" aria-hidden="true"><use href="#upload"/></svg> 导入标定历史 (.csv)</button>
                <div class="menu-sep"></div>
                <button class="menu-item" onclick="closeMenus();exportParamsJson()"><svg class="icon" aria-hidden="true"><use href="#download"/></svg> 导出参数配方 (.json)</button>
                <button class="menu-item" onclick="closeMenus();document.getElementById('params-json-input').click()"><svg class="icon" aria-hidden="true"><use href="#upload"/></svg> 导入参数配方 (.json)</button>
              </div>
            </div>
            <button class="btn-red" onclick="clearCalibHistory()">清空记录</button>
          </div>
        </div>
        <div id="cal-stats-bar" class="row" style="gap:10px;margin-bottom:10px;flex-wrap:wrap;font-size:12.5px;">
          <span class="domain-pill">样本数: <strong id="cal-stat-n">0</strong> 次</span>
          <span class="domain-pill">实测体积均值: <strong id="cal-stat-mean">--</strong></span>
          <span class="domain-pill">平均相对误差: <strong id="cal-stat-err">--</strong></span>
          <span class="domain-pill">重复性 RSD: <strong id="cal-stat-rsd">--</strong></span>
        </div>
        <div style="overflow-x:auto;max-height:280px;">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>标定时间</th>
                <th>液体名称</th>
                <th>密度 ρ</th>
                <th>标定前 revs</th>
                <th>实测质量 (g)</th>
                <th>实测体积 (mL)</th>
                <th>相对误差</th>
                <th>标定后 revs</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody id="cal-hist-tbody"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB 5: 3D SIMULATION -->
    <section id="tab-sim3d" class="tab-pane hidden">
      <div class="row" style="margin-bottom:8px;justify-content:space-between;">
        <span style="font-size:12.5px;color:var(--muted);">内嵌 Three.js 3D 运行仿真与 2D 接线原理图</span>
        <a href="./sim3d.html" target="_blank" rel="noopener noreferrer" style="color:var(--blue);font-size:12.5px;text-decoration:none;font-weight:600;display:inline-flex;align-items:center;gap:4px;"><svg class="icon" aria-hidden="true"><use href="#extlink"/></svg> 新窗口全屏打开 3D 仿真</a>
      </div>
      <iframe id="sim-iframe" class="sim-frame" data-src="./sim3d.html" title="3D 运行仿真"></iframe>
    </section>

    <!-- TAB 6: RAW MODBUS LOG -->
    <section id="tab-log" class="tab-pane hidden">
      <div class="card">
        <div class="card-head">
          <h2><svg class="icon" aria-hidden="true"><use href="#log"/></svg> 原始 Modbus-RTU 通信与事件日志</h2>
          <div class="row">
            <button onclick="apiCall('/api/clear_logs')">清空日志</button>
            <button class="btn-blue" onclick="exportLogs()"><svg class="icon" aria-hidden="true"><use href="#download"/></svg> 导出 .txt</button>
          </div>
        </div>
        <div id="log-box"></div>
      </div>
    </section>
  </main>

  <footer id="mini-log">
    <span id="last-log">[就绪] 请选择 COM 串口后点击「连接总线」（无硬件可勾选「模拟演示」体验）。</span>
    <span>Desktop EXE · Win32 RS485 Modbus-RTU · __EDITION_LABEL__</span>
  </footer>

  <script>
    const themeSelect = document.getElementById('theme-select');
    themeSelect.value = localStorage.getItem('sushi_exe_theme') === 'night' ? 'night' : 'day';
    document.documentElement.dataset.theme = themeSelect.value;
    themeSelect.addEventListener('change', () => {
      document.documentElement.dataset.theme = themeSelect.value;
      localStorage.setItem('sushi_exe_theme', themeSelect.value);
      const simFrame = document.getElementById('sim-iframe');
      if (simFrame && simFrame.contentWindow) {
        simFrame.contentWindow.postMessage({ type: 'setTheme', theme: themeSelect.value }, '*');
      }
    });

    const $ = (id) => document.getElementById(id);
    let connected = false, simulate = false, currentWell = 1, numWells = 12, dialBuilt = false, visualDeg = 0;
    let vialFills = [0.60, ...Array(11).fill(0)];
    let tasks = [];
    let taskStatuses = [];
    let liquidPresets = {};
    let activeLiquid = 'water';
    const stepDeg = () => 360 / numWells;

    function renderLiquidSelects() {
      const opts = Object.entries(liquidPresets)
        .map(([k, p]) => `<option value="${k}">${p.name}</option>`)
        .join('');
      ['dash-liquid', 'cal-liquid'].forEach(id => {
        const el = $(id);
        if (el && opts) { el.innerHTML = opts; el.value = activeLiquid; }
      });
      const p = liquidPresets[activeLiquid];
      if (!p) return;
      if ($('cal-density')) $('cal-density').value = Number(p.density).toFixed(4);
      if ($('cal-speed')) $('cal-speed').value = p.pump_speed;
      if ($('cal-suck')) $('cal-suck').value = p.suck_back_ml;
      if ($('cal-drip')) $('cal-drip').value = p.drip_wait_sec;
      if ($('cal-revs')) $('cal-revs').value = p.revs_per_ml;
    }

    async function selectLiquid(key) {
      const r = await apiCall('/api/select_liquid', { key });
      if (r && r.ok) {
        activeLiquid = r.active_liquid;
        liquidPresets = r.liquids;
        renderLiquidSelects();
        renderCalibHistory();
      }
    }

    async function saveLiquidPreset(silent = false) {
      const r = await apiCall('/api/save_liquid', {
        key: activeLiquid,
        density: Number($('cal-density').value) || 1.0,
        pump_speed: Number($('cal-speed').value) || 720,
        suck_back_ml: Math.max(0, Number($('cal-suck').value) || 0),
        drip_wait_sec: Math.max(0, Number($('cal-drip').value) || 0),
        revs_per_ml: Number($('cal-revs').value) || 19.2409,
      });
      if (r && r.ok) {
        liquidPresets = r.liquids;
        renderLiquidSelects();
        if (!silent) alert(`已保存配方「${liquidPresets[activeLiquid].name}」的参数！`);
      }
    }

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

    function syncWellLabels() {
      const sd = stepDeg();
      if ($('d-wells')) $('d-wells').value = String(numWells);
      if ($('nw-10')) $('nw-10').classList.toggle('active', numWells === 10);
      if ($('nw-12')) $('nw-12').classList.toggle('active', numWells === 12);
      if ($('disk-title')) $('disk-title').textContent = `${numWells} 孔转盘交互视图`;
      if ($('disk-tel-title')) $('disk-tel-title').textContent = `ID=2 ${numWells}孔转盘 (DLE42 10:1)`;
      if ($('btn-next-well')) $('btn-next-well').textContent = `下一孔 (+${sd}°)`;
      if ($('btn-quick-batch')) $('btn-quick-batch').textContent = `▶ 按任务表自动分液 (${numWells - 1}孔)`;
      if ($('batch-title')) $('batch-title').textContent = `批量分液任务表（2~${numWells} 号样品瓶，单瓶安全上限 3.0 mL）`;
      if ($('demo-title')) $('demo-title').textContent = `${numWells} 孔转盘独立演示参数（不联动蠕动泵）`;
      if ($('d-disp-lbl')) $('d-disp-lbl').textContent = `2~${numWells} 号孔每孔停留 (s):`;
    }

    async function setNumWells(val) {
      const n = Number(val) === 12 ? 12 : 10;
      const r = await apiCall('/api/set_num_wells', { num_wells: n });
      if (r && r.ok) {
        numWells = n;
        if (currentWell > n) currentWell = 1;
        dialBuilt = false;
        tasks = r.tasks;
        taskStatuses = tasks.map(() => '待命');
        syncWellLabels();
        renderDiskSvg();
        renderBatchTable();
      }
    }

    function buildDiskSvgOnce() {
      const svg = $('disk-svg');
      const sd = stepDeg();
      const R = 138, orbit = 96;
      let ticks = '';
      for (let i = 0; i < numWells; i++) {
        const ta = -Math.PI / 2 + (i * Math.PI * 2) / numWells;
        const x1 = Math.cos(ta) * (R + 4), y1 = Math.sin(ta) * (R + 4);
        const x2 = Math.cos(ta) * (R + 11), y2 = Math.sin(ta) * (R + 11);
        ticks += `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="rgba(148,163,184,0.45)" stroke-width="1.5"/>`;
      }
      let wells = '';
      for (let i = 0; i < numWells; i++) {
        const w = i + 1;
        const a = -Math.PI / 2 + (i * Math.PI * 2) / numWells;
        const x = Math.cos(a) * orbit, y = Math.sin(a) * orbit;
        const r = w === 1 ? (numWells === 12 ? 21 : 24) : (numWells === 12 ? 17.5 : 20);
        wells += `
          <g class="well-node" onclick="moveWell(${w})">
            <title>孔位 #${w} (${((w - 1) * sd).toFixed(0)}°) · 点击直接旋转定位</title>
            <circle id="wr-${w}" class="w-ring" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r}" fill="${w === 1 ? '#78350f' : '#090e1a'}" stroke="${w === 1 ? '#f59e0b' : '#475569'}" stroke-width="1.6"/>
            <circle id="wl-${w}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="0" fill="${w === 1 ? 'rgba(245,158,11,0.65)' : 'rgba(56,189,248,0.68)'}"/>
            <g id="wt-${w}" class="w-lbl" style="transform-origin:${x.toFixed(1)}px ${y.toFixed(1)}px">
              <text x="${x.toFixed(1)}" y="${(y + (w === 1 ? -2 : 4)).toFixed(1)}" text-anchor="middle" font-size="${w === 1 ? 10 : 11.5}" font-weight="700">${w}</text>
              ${w === 1 ? `<text x="${x.toFixed(1)}" y="${(y + 9.5).toFixed(1)}" text-anchor="middle" font-size="8" font-weight="600">润洗</text>` : ''}
            </g>
          </g>
        `;
      }
      svg.innerHTML = `
        ${ticks}
        <polygon points="-10,-158 10,-158 0,-142"/>
        <text x="0" y="-170" text-anchor="middle" font-size="11.5" font-weight="700">▼ 滴液嘴 (0° 基准)</text>
        <g id="web-dial-rotor">
          <circle cx="0" cy="0" r="${R}" stroke-width="2.5"/>
          <circle cx="0" cy="0" r="${orbit}" fill="none" stroke="rgba(148,163,184,0.2)" stroke-dasharray="4 4"/>
          ${wells}
        </g>
        <circle cx="0" cy="0" r="28" stroke-width="2"/>
        <text id="web-c-well" x="0" y="-2" text-anchor="middle" font-size="14" font-weight="700" font-family="Consolas">#01</text>
        <text id="web-c-deg" x="0" y="13" text-anchor="middle" font-size="9.5" font-family="Consolas">0°</text>
      `;
      dialBuilt = true;
    }

    function renderDiskSvg() {
      if (!dialBuilt) buildDiskSvgOnce();
      const sd = stepDeg();
      const targetDeg = (currentWell - 1) * sd;
      const curMod = ((visualDeg % 360) + 360) % 360;
      let diff = targetDeg - curMod;
      if (diff > 180) diff -= 360;
      if (diff < -180) diff += 360;
      visualDeg += diff;

      const rotor = $('web-dial-rotor');
      if (rotor) rotor.style.transform = `rotate(${-visualDeg}deg)`;
      $('web-c-well').textContent = `#${String(currentWell).padStart(2, '0')}`;
      $('web-c-deg').textContent = `${targetDeg.toFixed(0)}°`;

      for (let i = 0; i < numWells; i++) {
        const w = i + 1, r = w === 1 ? (numWells === 12 ? 21 : 24) : (numWells === 12 ? 17.5 : 20), isAct = w === currentWell;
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
      const sd = stepDeg();
      tbody.innerHTML = tasks.map((t, i) => {
        const st = taskStatuses[i] || '待命';
        const col = st.includes('✓') ? '#16a34a' : (st.includes('注液') ? '#2563eb' : (st.includes('中止') ? '#dc2626' : '#64748b'));
        return `
          <tr>
            <td><strong>#${String(t.well).padStart(2, '0')} 样品瓶</strong></td>
            <td style="font-family:Consolas;color:var(--muted);">${((t.well - 1) * sd).toFixed(1)}°</td>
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
        el.style.color = st.includes('✓') ? '#16a34a' : (st.includes('注液') ? '#2563eb' : (st.includes('中止') ? '#dc2626' : '#64748b'));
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
      if (data.liquids) {
        liquidPresets = data.liquids;
        activeLiquid = data.active_liquid || 'water';
        renderLiquidSelects();
      } else {
        $('cal-revs').value = data.cfg.pump.revs_per_ml;
      }
      if (Array.isArray(data.calib_history)) {
        calibHistory = data.calib_history;
        renderCalibHistory();
      }
      const n = Number(data.cfg.turntable.num_wells) === 10 ? 10 : 12;
      if (n !== numWells) { numWells = n; dialBuilt = false; }
      syncWellLabels();
      if (!tasks.length || tasks.length !== numWells - 1) {
        tasks = data.tasks;
        taskStatuses = tasks.map(() => '待命');
        renderBatchTable();
      }
      renderDiskSvg();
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
        num_wells: numWells,
        init_hold: Number($('d-init').value),
        rinse_wait: Number($('d-rinse').value),
        dispense_wait: Number($('d-disp').value),
        speed: Number($('d-speed').value),
        offset: Number($('d-offset').value),
      });
    }
    async function saveDiskCfg() {
      const r = await apiCall('/api/save_disk_cfg', {
        num_wells: numWells,
        speed: Number($('d-speed').value),
        offset: Number($('d-offset').value),
      });
      if (r && r.ok) alert('转盘参数已保存到 config.yaml');
    }
    function applyFillAlgo(algo) {
      const clamp = (v) => Number(Math.max(0, Math.min(3.0, v)).toFixed(2));
      const vStart = clamp(Number($('fill-start')?.value ?? 0.5));
      const vEnd = clamp(Number($('fill-end')?.value ?? 2.5));
      const waitSec = Math.max(0, Number($('fill-wait')?.value ?? 0.5));
      const cnt = tasks.length;
      if (!cnt) return;
      if (algo === 'reverse') {
        const vols = tasks.map(t => t.volume_ml).reverse();
        tasks.forEach((t, i) => { t.volume_ml = vols[i]; });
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
        });
      }
      taskStatuses = tasks.map(() => '待命');
      renderBatchTable();
      closeMenus();
    }
    function fillGradient() { applyFillAlgo('linear_asc'); }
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
    let calibHistory = [];

    function renderCalibHistory() {
      const tbody = $('cal-hist-tbody');
      if (!tbody) return;
      const mode = $('cal-hist-filter')?.value || 'current';
      const rows = calibHistory
        .map((r, idx) => ({ ...r, _idx: idx }))
        .filter(r => mode === 'all' || r.liquidKey === activeLiquid);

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
        tbody.innerHTML = '<tr><td colspan="10" style="text-align:center;color:var(--muted);padding:18px;">暂无标定记录，点击上方「计算并保存到配方」后将自动记录并写入 calibration_history.csv。</td></tr>';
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
    }

    async function deleteCalibRow(idx) {
      const r = await apiCall('/api/delete_calib', { index: idx });
      if (r && r.ok) {
        calibHistory = r.calib_history || [];
        renderCalibHistory();
      }
    }

    async function clearCalibHistory() {
      const mode = $('cal-hist-filter')?.value || 'current';
      const curName = (liquidPresets[activeLiquid] && liquidPresets[activeLiquid].name) || activeLiquid;
      const label = mode === 'all' ? '全部液体的所有标定记录' : `当前液体 [${curName}] 的标定记录`;
      if (!confirm(`确定要清空${label}吗？此操作会同步更新 calibration_history.csv。`)) return;
      const r = await apiCall('/api/clear_calib', { mode, liquid_key: activeLiquid });
      if (r && r.ok) {
        calibHistory = r.calib_history || [];
        renderCalibHistory();
      }
    }

    function exportCalibCsv() {
      const mode = $('cal-hist-filter')?.value || 'current';
      const rows = calibHistory.filter(r => mode === 'all' || r.liquidKey === activeLiquid);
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
    }

    function toggleMenu(id, ev) {
      if (ev) ev.stopPropagation();
      document.querySelectorAll('.menu-pop').forEach(m => {
        if (m.id === id) m.classList.toggle('hidden');
        else m.classList.add('hidden');
      });
    }
    function closeMenus() {
      document.querySelectorAll('.menu-pop').forEach(m => m.classList.add('hidden'));
    }
    document.addEventListener('click', closeMenus);

    function exportTasksCsv() {
      const csv = 'well,volume_ml,wait_sec\n' + tasks.map(t => `${t.well},${t.volume_ml},${t.wait_sec}`).join('\n') + '\n';
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
      a.download = 'task.csv';
      a.click();
    }

    async function importCalibCsv(e) {
      const file = e.target.files[0];
      e.target.value = '';
      if (!file) return;
      const text = (await file.text()).replace(/^\uFEFF/, '');
      const lines = text.trim().split(/\r?\n/).slice(1);
      const records = [];
      for (const line of lines) {
        if (!line.trim()) continue;
        const cols = line.split(',').map(s => s.trim().replace(/^"|"$/g, ''));
        if (cols.length < 9) continue;
        const [, time, liquidName, density, oldRevs, massG, volReal, errPct, newRevs] = cols;
        const matchedKey = Object.keys(liquidPresets).find(k => liquidPresets[k].name === liquidName) || activeLiquid;
        records.push({
          time,
          liquidKey: matchedKey,
          liquidName: liquidName || (liquidPresets[matchedKey] ? liquidPresets[matchedKey].name : ''),
          density: Number(density) || 1.0,
          oldRevs: Number(oldRevs) || 0,
          massG: Number(massG) || 0,
          volReal: Number(volReal) || 0,
          errPct: Number(errPct) || 0,
          newRevs: Number(newRevs) || 0,
        });
      }
      const r = await apiCall('/api/import_calib', { records });
      if (r && r.ok) {
        calibHistory = r.calib_history || [];
        renderCalibHistory();
        alert(`已成功导入 ${r.added} 条标定记录并写入 calibration_history.csv！`);
      }
    }

    function exportParamsJson() {
      const payload = {
        version: 1,
        exportedAt: new Date().toISOString(),
        numWells,
        diskSpeed: Number($('d-speed').value) || 30,
        offset: Number($('d-offset').value) || 0,
        activeLiquid,
        liquidPresets,
      };
      const today = new Date().toISOString().slice(0, 10);
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json;charset=utf-8' }));
      a.download = `sushi_params_${today}.json`;
      a.click();
    }

    async function importParamsJson(e) {
      const file = e.target.files[0];
      e.target.value = '';
      if (!file) return;
      try {
        const data = JSON.parse(await file.text());
        const r = await apiCall('/api/import_params', data);
        if (r && r.ok) {
          await refreshPorts();
          alert('已成功导入参数与液体配方，并写入 config.yaml 与 liquids.json！');
        }
      } catch (err) {
        alert('参数文件格式无效：' + err.message);
      }
    }

    async function applyCalibration() {
      const rawMass = String($('cal-mass').value || '').trim();
      if (!rawMass) {
        await saveLiquidPreset(false);
        return;
      }
      const m = Number(rawMass);
      const density = Number($('cal-density').value) || 1.0;
      if (!m || m <= 0) { alert('请输入大于 0 的天平实测质量 m (g)'); return; }
      if (!density || density <= 0) { alert('请输入大于 0 的液体密度 ρ (g/mL)'); return; }
      const r = await apiCall('/api/calibrate', {
        key: activeLiquid,
        old_revs: Number($('cal-revs').value),
        mass_g: m,
        density,
        pump_speed: Number($('cal-speed').value) || 720,
        suck_back_ml: Math.max(0, Number($('cal-suck').value) || 0),
        drip_wait_sec: Math.max(0, Number($('cal-drip').value) || 0),
      });
      if (r && r.ok) {
        liquidPresets = r.liquids || liquidPresets;
        calibHistory = r.calib_history || calibHistory;
        renderLiquidSelects();
        renderCalibHistory();
        alert(`标定完成 [${r.liquid_name}]！\n实测体积 V = ${r.vol_real} mL（误差 ${r.err_pct}%）\n新的 revs_per_ml = ${r.new_revs}，已写入配方、config.yaml 及 calibration_history.csv`);
      }
    }
    async function changeMotorId() {
      const oldId = Number($('old-id').value), newId = Number($('new-id').value);
      if (!confirm(`确定将总线上 ID=${oldId} 改为 ID=${newId} 吗？（请确认只接了这一台电机）`)) return;
      const r = await apiCall('/api/change_id', { old_id: oldId, new_id: newId });
      if (r && r.ok) alert(`已写入新 ID=${newId}，请断电重启电机生效。`);
    }
    function exportLogs() {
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
        if (s.num_wells && s.num_wells !== numWells) {
          numWells = s.num_wells;
          dialBuilt = false;
          syncWellLabels();
        }
        const b = $('conn-badge');
        b.className = 'conn-pill' + (connected ? (simulate ? ' sim' : ' live') : '');
        b.innerHTML = `<i class="conn-dot"></i><span>${connected ? (simulate ? '模拟演示中' : '串口已连 · ' + s.port) : '未连接'}</span>`;
        const btn = $('btn-connect');
        btn.innerHTML = connected ? '断开连接' : '<svg class="icon" aria-hidden="true"><use href="#plug"/></svg> 连接总线';
        btn.className = connected ? '' : 'btn-blue';

        updateMotorCard('p', s.pump_tel);
        updateMotorCard('d', s.disk_tel);

        $('dash-prog').value = $('batch-prog').value = s.progress_pct || 0;
        $('batch-stat').textContent = s.batch_label || `就绪 (${numWells - 1} 样品孔)`;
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

    syncWellLabels();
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


def _load_asset_bytes(filename: str, fallback: bytes = b"") -> bytes:
    cands = []
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        cands.append(Path(sys._MEIPASS) / filename)
    here = Path(__file__).resolve().parent
    cands += [
        here / filename,
        here.parent.parent / "web" / filename,
        here.parent.parent / "环序滴注台(回转寿司)_双电机系统总览.html" if filename == "sim3d.html" else here / filename,
    ]
    for p in cands:
        if p.exists():
            return p.read_bytes()
    return fallback


def _load_sim3d_bytes() -> bytes:
    """Locate bundled or workspace sim3d.html for the embedded 3D tab."""
    return _load_asset_bytes(
        "sim3d.html",
        b"<html><body style='background:#f3f5f8;color:#516074;font-family:sans-serif;padding:40px;'>sim3d.html not found</body></html>",
    )


def _make_default_tasks(num_wells: int):
    cnt = max(1, num_wells - 1)
    return [
        {
            "well": i + 2,
            "volume_ml": round(0.5 + (i * 2.0 / (cnt - 1) if cnt > 1 else 0.0), 2),
            "wait_sec": 0.5,
        }
        for i in range(cnt)
    ]


def launch_desktop_app(edition: str = "lite") -> None:
    is_pro = (edition == "pro")
    title = "环序滴注台(回转寿司) · 双电机自动分液控制台【全能版】" if is_pro else "环序滴注台(回转寿司) · 双电机自动分液控制台【精简版】"
    html_bytes = (
        HTML_TEMPLATE
        .replace("__TITLE__", title)
        .replace("__EDITION_LABEL__", "桌面全能版 Pro" if is_pro else "桌面精简版 Lite")
        .replace("__PRO_ONLY__", "" if is_pro else "hidden")
        .encode("utf-8")
    )
    sim3d_bytes = _load_sim3d_bytes()
    favicon_png_bytes = _load_asset_bytes("favicon.png")
    favicon_svg_bytes = _load_asset_bytes("favicon.svg")
    favicon_ico_bytes = _load_asset_bytes("app_icon.ico") or _load_asset_bytes("favicon.ico")

    logs = []
    heartbeat = {"seen": False, "last": time.monotonic()}
    closed_evt = threading.Event()

    def add_log(msg: str) -> None:
        logs.append(msg)
        if len(logs) > 300:
            del logs[:60]

    ctrl = SushiAppController(on_log=add_log)
    init_wells = int(ctrl.cfg["turntable"].get("num_wells", 12))
    init_wells = 10 if init_wells == 10 else 12
    ctrl.cfg["turntable"]["num_wells"] = init_wells
    ctrl.cfg["turntable"]["delta_theta"] = round(360.0 / init_wells, 4)

    liquids_path = ctrl.root / "config" / "liquids.json"
    default_liquids = {
        "water":   {"name": "实验室自来水 / 纯水", "density": 1.0000, "revs_per_ml": float(ctrl.cfg["pump"].get("revs_per_ml", 19.2409)), "pump_speed": 720.0, "suck_back_ml": 0.10, "drip_wait_sec": 1.0},
        "ethanol": {"name": "无水乙醇 (低表面张力)", "density": 0.7890, "revs_per_ml": 19.2409, "pump_speed": 540.0, "suck_back_ml": 0.20, "drip_wait_sec": 1.0},
        "viscous": {"name": "高黏度液 (甘油/缓冲液)", "density": 1.2600, "revs_per_ml": 19.2409, "pump_speed": 240.0, "suck_back_ml": 0.15, "drip_wait_sec": 2.0},
        "customA": {"name": "自定义试剂 A", "density": 1.0000, "revs_per_ml": 19.2409, "pump_speed": 720.0, "suck_back_ml": 0.10, "drip_wait_sec": 1.0},
        "customB": {"name": "自定义试剂 B", "density": 1.0000, "revs_per_ml": 19.2409, "pump_speed": 720.0, "suck_back_ml": 0.10, "drip_wait_sec": 1.0},
    }
    liquid_store = {"active": "water", "presets": default_liquids}
    if liquids_path.exists():
        try:
            loaded_liq = json.loads(liquids_path.read_text(encoding="utf-8"))
            if isinstance(loaded_liq.get("presets"), dict):
                for k, v in default_liquids.items():
                    if isinstance(loaded_liq["presets"].get(k), dict):
                        liquid_store["presets"][k].update(loaded_liq["presets"][k])
            if loaded_liq.get("active") in liquid_store["presets"]:
                liquid_store["active"] = loaded_liq["active"]
        except Exception:
            pass

    def apply_active_liquid(key: str, save_files: bool = False) -> None:
        if key not in liquid_store["presets"]:
            key = "water"
        liquid_store["active"] = key
        p = liquid_store["presets"][key]
        ctrl.cfg["pump"]["revs_per_ml"] = float(p["revs_per_ml"])
        ctrl.cfg["pump"]["speed"] = float(p["pump_speed"])
        ctrl.cfg["pump"]["suck_back_ml"] = float(p["suck_back_ml"])
        ctrl.cfg["pump"]["drip_wait_sec"] = float(p["drip_wait_sec"])
        if save_files:
            try:
                liquids_path.parent.mkdir(parents=True, exist_ok=True)
                liquids_path.write_text(json.dumps(liquid_store, ensure_ascii=False, indent=2), encoding="utf-8")
            except Exception:
                pass
            ctrl.save_config()

    apply_active_liquid(liquid_store["active"], save_files=False)

    calib_csv_path = ctrl.root / "config" / "calibration_history.csv"
    calib_csv_fields = [
        "序号", "标定时间", "液体ID", "液体名称", "密度(g/mL)",
        "标定前revs_per_ml", "天平实测质量(g)", "折算实测体积(mL)", "相对误差(%)", "标定后revs_per_ml",
    ]
    calib_history = []
    if calib_csv_path.exists():
        try:
            with open(calib_csv_path, "r", encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    if not row or not row.get("标定时间"):
                        continue
                    calib_history.append({
                        "time": row.get("标定时间", ""),
                        "liquidKey": row.get("液体ID", "water") or "water",
                        "liquidName": row.get("液体名称", ""),
                        "density": float(row.get("密度(g/mL)", 1.0) or 1.0),
                        "oldRevs": float(row.get("标定前revs_per_ml", 0.0) or 0.0),
                        "massG": float(row.get("天平实测质量(g)", 0.0) or 0.0),
                        "volReal": float(row.get("折算实测体积(mL)", 0.0) or 0.0),
                        "errPct": float(row.get("相对误差(%)", 0.0) or 0.0),
                        "newRevs": float(row.get("标定后revs_per_ml", 0.0) or 0.0),
                    })
        except Exception:
            calib_history = []

    def save_calib_csv() -> None:
        try:
            calib_csv_path.parent.mkdir(parents=True, exist_ok=True)
            with open(calib_csv_path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(calib_csv_fields)
                for idx, r in enumerate(calib_history, 1):
                    w.writerow([
                        idx,
                        r["time"],
                        r["liquidKey"],
                        r["liquidName"],
                        f"{float(r['density']):.4f}",
                        f"{float(r['oldRevs']):.4f}",
                        f"{float(r['massG']):.4f}",
                        f"{float(r['volReal']):.4f}",
                        f"{float(r['errPct']):.2f}",
                        f"{float(r['newRevs']):.4f}",
                    ])
        except Exception:
            pass

    state = {
        "simulate": False,
        "vial_fills": [0.60] + [0.0] * (init_wells - 1),
        "progress_pct": 0,
        "batch_label": f"就绪 ({init_wells - 1} 样品孔)",
        "task_statuses": ["待命"] * (init_wells - 1),
        "busy": False,
        "pump_tel": None,
        "disk_tel": None,
    }

    def run_bg(fn):
        if not ctrl.connected:
            return {"ok": False, "error": "请先点击右上角「连接总线」（无硬件可勾选「模拟演示」体验）。"}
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
            elif path == "/favicon.png" and favicon_png_bytes:
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(favicon_png_bytes)))
                self.end_headers()
                self.wfile.write(favicon_png_bytes)
            elif path == "/favicon.svg" and favicon_svg_bytes:
                self.send_response(200)
                self.send_header("Content-Type", "image/svg+xml")
                self.send_header("Content-Length", str(len(favicon_svg_bytes)))
                self.end_headers()
                self.wfile.write(favicon_svg_bytes)
            elif path == "/favicon.ico" and favicon_ico_bytes:
                self.send_response(200)
                self.send_header("Content-Type", "image/x-icon")
                self.send_header("Content-Length", str(len(favicon_ico_bytes)))
                self.end_headers()
                self.wfile.write(favicon_ico_bytes)
            elif path == "/api/init":
                ports = list_com_ports()
                cur = ctrl.cfg["bus"]["port"]
                if cur not in ports:
                    ports.insert(0, cur)
                nw = int(ctrl.cfg["turntable"]["num_wells"])
                loaded = ctrl.load_tasks()
                if len(loaded) != nw - 1:
                    loaded = _make_default_tasks(nw)
                self._json({
                    "ok": True, "ports": ports, "cfg": ctrl.cfg, "tasks": loaded,
                    "liquids": liquid_store["presets"], "active_liquid": liquid_store["active"],
                    "calib_history": calib_history,
                })
            elif path == "/api/state":
                refresh_tel()
                self._json({
                    "ok": True,
                    "connected": ctrl.connected,
                    "simulate": state["simulate"],
                    "port": ctrl.cfg["bus"]["port"],
                    "num_wells": int(ctrl.cfg["turntable"]["num_wells"]),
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
                if path == "/api/set_num_wells":
                    nw = 10 if int(b.get("num_wells", 12)) == 10 else 12
                    ctrl.cfg["turntable"]["num_wells"] = nw
                    ctrl.cfg["turntable"]["delta_theta"] = round(360.0 / nw, 4)
                    if ctrl.current_well > nw:
                        ctrl.current_well = 1
                    state["vial_fills"] = [0.60] + [0.0] * (nw - 1)
                    state["task_statuses"] = ["待命"] * (nw - 1)
                    state["batch_label"] = f"就绪 ({nw - 1} 样品孔)"
                    ctrl.log(f"已切换转盘规格为 {nw} 孔 ({360 // nw}°/孔)。")
                    self._json({"ok": True, "num_wells": nw, "tasks": _make_default_tasks(nw)})
                elif path == "/api/connect":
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
                        if 0 <= idx < len(state["vial_fills"]):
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
                    nw = 10 if int(b.get("num_wells", ctrl.cfg["turntable"]["num_wells"])) == 10 else 12
                    ctrl.cfg["turntable"]["num_wells"] = nw
                    ctrl.cfg["turntable"]["delta_theta"] = round(360.0 / nw, 4)
                    t_init, t_rinse, t_disp = float(b.get("init_hold", 2.0)), float(b.get("rinse_wait", 5.0)), float(b.get("dispense_wait", 4.0))
                    ctrl.cfg["turntable"]["speed"] = float(b.get("speed", ctrl.cfg["turntable"]["speed"]))
                    ctrl.cfg["turntable"]["offset"] = float(b.get("offset", ctrl.cfg["turntable"]["offset"]))
                    def _demo():
                        ctrl.set_zero()
                        state["batch_label"] = f"独立演示 ({nw}孔): #01 润洗孔"
                        ctrl.log(f"[独立演示 · {nw}孔] 回零停顿 {t_init}s -> #01 润洗孔停留 {t_rinse}s...")
                        ctrl._sleep(t_init + t_rinse)
                        total = nw - 1
                        for idx, w in enumerate(range(2, nw + 1), 1):
                            ctrl.move_to_well(w, settle=True)
                            state["progress_pct"] = int(idx / total * 100)
                            state["batch_label"] = f"独立演示: #{w:02d} ({idx}/{total})"
                            ctrl.log(f"[独立演示] #{w:02d} 孔停留 {t_disp}s...")
                            ctrl._sleep(t_disp)
                        ctrl.move_to_well(1, settle=False)
                        state["batch_label"] = f"{nw}孔独立演示完成"
                    self._json(run_bg(_demo))
                elif path == "/api/save_disk_cfg":
                    if "num_wells" in b:
                        nw = 10 if int(b["num_wells"]) == 10 else 12
                        ctrl.cfg["turntable"]["num_wells"] = nw
                        ctrl.cfg["turntable"]["delta_theta"] = round(360.0 / nw, 4)
                    ctrl.cfg["turntable"]["speed"] = float(b["speed"])
                    ctrl.cfg["turntable"]["offset"] = float(b["offset"])
                    ctrl.save_config()
                    self._json({"ok": True})
                elif path == "/api/save_tasks":
                    ctrl.save_tasks(b["tasks"])
                    self._json({"ok": True})
                elif path == "/api/run_batch":
                    rows = b.get("tasks") or _make_default_tasks(int(ctrl.cfg["turntable"]["num_wells"]))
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
                            widx = int(r["well"]) - 1
                            if 0 <= widx < len(state["vial_fills"]):
                                state["vial_fills"][widx] = min(1.0, float(r["volume_ml"]) / 3.0)
                            if float(r.get("wait_sec", 0)) > 0:
                                ctrl._sleep(float(r["wait_sec"]))
                            state["task_statuses"][idx] = "✓ 完成"
                            state["progress_pct"] = int((idx + 1) / len(rows) * 100)
                        ctrl.move_to_well(1, settle=False)
                        state["batch_label"] = "批量分液已完成"
                        ctrl.log(f"全部 {len(rows)} 孔批量分液完成！")
                    self._json(run_bg(_batch))
                elif path == "/api/select_liquid":
                    key = str(b.get("key", "water"))
                    apply_active_liquid(key, save_files=True)
                    p = liquid_store["presets"][liquid_store["active"]]
                    ctrl.log(f"已切换液体配方：{p['name']}（ρ={p['density']}, revs={p['revs_per_ml']}, 泵速={p['pump_speed']}°/s）")
                    self._json({"ok": True, "active_liquid": liquid_store["active"], "liquids": liquid_store["presets"]})
                elif path == "/api/save_liquid":
                    key = str(b.get("key", liquid_store["active"]))
                    if key not in liquid_store["presets"]:
                        key = "water"
                    p = liquid_store["presets"][key]
                    p["density"] = max(0.05, float(b.get("density", p["density"])))
                    p["pump_speed"] = max(30.0, float(b.get("pump_speed", p["pump_speed"])))
                    p["suck_back_ml"] = max(0.0, float(b.get("suck_back_ml", p["suck_back_ml"])))
                    p["drip_wait_sec"] = max(0.0, float(b.get("drip_wait_sec", p["drip_wait_sec"])))
                    p["revs_per_ml"] = max(0.1, float(b.get("revs_per_ml", p["revs_per_ml"])))
                    apply_active_liquid(key, save_files=True)
                    ctrl.log(f"已保存配方 [{p['name']}]：ρ={p['density']}, revs={p['revs_per_ml']}")
                    self._json({"ok": True, "active_liquid": key, "liquids": liquid_store["presets"]})
                elif path == "/api/calibrate":
                    key = str(b.get("key", liquid_store["active"]))
                    if key not in liquid_store["presets"]:
                        key = "water"
                    m = float(b["mass_g"])
                    density = float(b.get("density", 1.0))
                    if m <= 0 or density <= 0:
                        raise ValueError("实测质量与液体密度必须大于 0")
                    vol_real = m / density
                    new_r = round(float(b["old_revs"]) / vol_real, 4)
                    err_pct = round((vol_real - 1.0) * 100.0, 2)
                    p = liquid_store["presets"][key]
                    p["density"] = density
                    p["revs_per_ml"] = new_r
                    if "pump_speed" in b:
                        p["pump_speed"] = max(30.0, float(b["pump_speed"]))
                    if "suck_back_ml" in b:
                        p["suck_back_ml"] = max(0.0, float(b["suck_back_ml"]))
                    if "drip_wait_sec" in b:
                        p["drip_wait_sec"] = max(0.0, float(b["drip_wait_sec"]))
                    apply_active_liquid(key, save_files=True)
                    calib_history.append({
                        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "liquidKey": key,
                        "liquidName": p["name"],
                        "density": round(density, 4),
                        "oldRevs": round(float(b["old_revs"]), 4),
                        "massG": round(m, 4),
                        "volReal": round(vol_real, 4),
                        "errPct": err_pct,
                        "newRevs": new_r,
                    })
                    save_calib_csv()
                    ctrl.log(f"[标定 · {p['name']}] m={m}g, ρ={density} -> V={vol_real:.4f}mL ({err_pct:+.2f}%) -> revs={new_r} (已写入 calibration_history.csv)")
                    self._json({
                        "ok": True, "new_revs": new_r, "vol_real": round(vol_real, 4),
                        "err_pct": f"{err_pct:+.2f}", "liquid_name": p["name"], "liquids": liquid_store["presets"],
                        "calib_history": calib_history,
                    })
                elif path == "/api/delete_calib":
                    idx = int(b.get("index", -1))
                    if 0 <= idx < len(calib_history):
                        calib_history.pop(idx)
                        save_calib_csv()
                    self._json({"ok": True, "calib_history": calib_history})
                elif path == "/api/clear_calib":
                    mode = str(b.get("mode", "current"))
                    lk = str(b.get("liquid_key", liquid_store["active"]))
                    if mode == "all":
                        calib_history.clear()
                    else:
                        calib_history[:] = [r for r in calib_history if r.get("liquidKey") != lk]
                    save_calib_csv()
                    ctrl.log("已清空标定历史记录并同步更新 calibration_history.csv。")
                    self._json({"ok": True, "calib_history": calib_history})
                elif path == "/api/import_calib":
                    recs = b.get("records") or []
                    added = 0
                    for r in recs:
                        if not isinstance(r, dict):
                            continue
                        calib_history.append({
                            "time": str(r.get("time") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                            "liquidKey": str(r.get("liquidKey") or liquid_store["active"]),
                            "liquidName": str(r.get("liquidName") or ""),
                            "density": round(float(r.get("density", 1.0)), 4),
                            "oldRevs": round(float(r.get("oldRevs", 0.0)), 4),
                            "massG": round(float(r.get("massG", 0.0)), 4),
                            "volReal": round(float(r.get("volReal", 0.0)), 4),
                            "errPct": round(float(r.get("errPct", 0.0)), 2),
                            "newRevs": round(float(r.get("newRevs", 0.0)), 4),
                        })
                        added += 1
                    save_calib_csv()
                    ctrl.log(f"已导入 {added} 条标定记录并写入 calibration_history.csv。")
                    self._json({"ok": True, "added": added, "calib_history": calib_history})
                elif path == "/api/import_params":
                    lp = b.get("liquidPresets") or b.get("presets") or {}
                    if isinstance(lp, dict):
                        for k, cur_p in liquid_store["presets"].items():
                            src = lp.get(k)
                            if isinstance(src, dict):
                                cur_p["name"] = str(src.get("name", cur_p["name"]))
                                cur_p["density"] = max(0.05, float(src.get("density", cur_p["density"])))
                                cur_p["revs_per_ml"] = max(0.1, float(src.get("revs_per_ml", src.get("revsPerMl", cur_p["revs_per_ml"]))))
                                cur_p["pump_speed"] = max(30.0, float(src.get("pump_speed", src.get("pumpSpeed", cur_p["pump_speed"]))))
                                cur_p["suck_back_ml"] = max(0.0, float(src.get("suck_back_ml", src.get("suckBackMl", cur_p["suck_back_ml"]))))
                                cur_p["drip_wait_sec"] = max(0.0, float(src.get("drip_wait_sec", src.get("dripWaitSec", cur_p["drip_wait_sec"]))))
                    nw = b.get("numWells")
                    if nw in (10, 12):
                        ctrl.cfg["turntable"]["num_wells"] = int(nw)
                        ctrl.cfg["turntable"]["delta_theta"] = round(360.0 / int(nw), 4)
                    if b.get("diskSpeed") is not None:
                        ctrl.cfg["turntable"]["speed"] = float(b["diskSpeed"])
                    if b.get("offset") is not None:
                        ctrl.cfg["turntable"]["offset"] = float(b["offset"])
                    ak = str(b.get("activeLiquid") or b.get("active") or liquid_store["active"])
                    apply_active_liquid(ak, save_files=True)
                    ctrl.log("已导入外部参数配方文件并写入 config.yaml 与 liquids.json。")
                    self._json({"ok": True, "active_liquid": liquid_store["active"], "liquids": liquid_store["presets"]})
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
