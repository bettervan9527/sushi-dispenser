"""
cc牌回转寿司(3店) · 双电机工作站【全能版】
5 大功能页签：
  1. 可视化操控台 (交互式 10 孔圆盘画布 + 双电机实时电压/电流/角度/堵转遥测 + 点动/滴液)
  2. 批量任务编辑器 (可视化编辑 task.csv、3mL 安全校验、导入/导出、干跑与执行进度)
  3. 转盘独立演示与坐标微调 (自定义停留时间、转速、1 号孔偏移 offset)
  4. 蠕动泵称重标定与电机维护 (自动算 revs_per_ml、一键修改 Modbus ID、清零/回零/解除堵转)
  5. 原始 Modbus-RTU 通信日志 (TX/RX HEX 实时抓包与导出)
"""

import math
from pathlib import Path
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from motor_core import SushiAppController, list_com_ports

BG = "#0b1120"
SURFACE = "#111827"
CARD = "#1e293b"
FG = "#f1f5f9"
MUTED = "#94a3b8"
BLUE = "#2563eb"
GREEN = "#16a34a"
RED = "#dc2626"
AMBER = "#d97706"


class ProApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("cc牌回转寿司(3店) · 双电机工作站【全能版】")
        self.geometry("1080x720")
        self.minsize(980, 660)
        self.configure(bg=BG)

        self.ctrl = SushiAppController(on_log=self._log_safe)
        self.busy = False
        self.vial_fills = [0.60] + [0.0] * 9
        self.task_entries = []

        self._style_ttk()
        self._build_header()
        self._build_tabs()
        self._refresh_ports()
        self._draw_disk_canvas()
        self.after(1500, self._poll_telemetry)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _style_ttk(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("TNotebook", background=BG, borderwidth=0)
        st.configure("TNotebook.Tab", background=CARD, foreground=MUTED, padding=[14, 7], font=("Microsoft YaHei", 9, "bold"))
        st.map("TNotebook.Tab", background=[("selected", BLUE)], foreground=[("selected", "#ffffff")])

    # ==========================================================================
    # Top Connection & E-Stop Bar
    # ==========================================================================
    def _build_header(self):
        top = tk.Frame(self, bg=SURFACE, pady=10, padx=14)
        top.pack(fill="x")

        tk.Label(top, text="🍣 双电机工作站", bg=SURFACE, fg=FG, font=("Microsoft YaHei", 11, "bold")).pack(side="left", padx=(0, 14))
        tk.Label(top, text="串口:", bg=SURFACE, fg=MUTED).pack(side="left")
        self.port_var = tk.StringVar(value=self.ctrl.cfg["bus"]["port"])
        self.port_cb = ttk.Combobox(top, textvariable=self.port_var, width=8, state="readonly")
        self.port_cb.pack(side="left", padx=4)
        tk.Button(top, text="刷新", command=self._refresh_ports, bg=CARD, fg=FG, relief="flat", padx=6).pack(side="left", padx=2)

        tk.Label(top, text="波特率:", bg=SURFACE, fg=MUTED).pack(side="left", padx=(8, 2))
        self.baud_var = tk.StringVar(value=str(self.ctrl.cfg["bus"]["baudrate"]))
        ttk.Combobox(top, textvariable=self.baud_var, values=["115200", "9600", "57600"], width=8, state="readonly").pack(side="left")

        self.use_pump = tk.BooleanVar(value=True)
        self.use_disk = tk.BooleanVar(value=True)
        self.sim_var = tk.BooleanVar(value=False)
        tk.Checkbutton(top, text="蠕动泵(ID1)", variable=self.use_pump, bg=SURFACE, fg=FG, selectcolor=CARD, activebackground=SURFACE).pack(side="left", padx=(10, 2))
        tk.Checkbutton(top, text="转盘(ID2)", variable=self.use_disk, bg=SURFACE, fg=FG, selectcolor=CARD, activebackground=SURFACE).pack(side="left", padx=2)
        tk.Checkbutton(top, text="模拟演示", variable=self.sim_var, bg=SURFACE, fg="#fde68a", selectcolor=CARD, activebackground=SURFACE).pack(side="left", padx=(4, 10))

        self.btn_conn = tk.Button(top, text="连接总线", command=self._toggle_connect, bg=BLUE, fg="#fff", font=("Microsoft YaHei", 9, "bold"), relief="flat", padx=12, pady=4)
        self.btn_conn.pack(side="left", padx=4)

        tk.Button(top, text="🛑 紧急急停", command=self._estop, bg=RED, fg="#fff", font=("Microsoft YaHei", 10, "bold"), relief="flat", padx=16, pady=4).pack(side="right")
        tk.Button(top, text="🔓 解除堵转", command=lambda: self._run_async(self.ctrl.release_all_stalls), bg="#475569", fg=FG, relief="flat", padx=10, pady=4).pack(side="right", padx=6)

    def _build_tabs(self):
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(6, 10))

        self.t_dash = tk.Frame(self.nb, bg=BG)
        self.t_batch = tk.Frame(self.nb, bg=BG)
        self.t_disk = tk.Frame(self.nb, bg=BG)
        self.t_calib = tk.Frame(self.nb, bg=BG)
        self.t_log = tk.Frame(self.nb, bg=BG)

        self.nb.add(self.t_dash, text=" 🎛 可视化操控台 ")
        self.nb.add(self.t_batch, text=" 📋 批量分液 (CSV) ")
        self.nb.add(self.t_disk, text=" 💿 转盘独立演示 ")
        self.nb.add(self.t_calib, text=" ⚖ 标定与电机维护 ")
        self.nb.add(self.t_log, text=" 📡 Modbus 监控日志 ")

        self._build_tab_dashboard()
        self._build_tab_batch()
        self._build_tab_disk_demo()
        self._build_tab_calib()
        self._build_tab_log()

    # ==========================================================================
    # Tab 1: Interactive Dashboard (10-Well Canvas + Telemetry + Pump Jog)
    # ==========================================================================
    def _build_tab_dashboard(self):
        f = self.t_dash
        f.columnconfigure(0, weight=5)
        f.columnconfigure(1, weight=4)
        f.rowconfigure(0, weight=1)

        # 左侧：交互式 10 孔圆盘
        left = tk.LabelFrame(f, text=" 10 孔转盘实时视图（点击任意孔位直接定位） ", bg=CARD, fg="#fcd34d", font=("Microsoft YaHei", 10, "bold"), padx=10, pady=8)
        left.grid(row=0, column=0, sticky="nsew", padx=(8, 6), pady=8)
        self.disk_canvas = tk.Canvas(left, bg="#090e1a", highlightthickness=0)
        self.disk_canvas.pack(fill="both", expand=True)
        self.disk_canvas.bind("<Configure>", lambda e: self._draw_disk_canvas())
        self.disk_canvas.bind("<Button-1>", self._on_disk_click)

        # 右侧：实时遥测 + 蠕动泵/转盘操控
        right = tk.Frame(f, bg=BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 8), pady=8)

        # 遥测卡
        tel = tk.LabelFrame(right, text=" 📊 双电机实时遥测 ", bg=CARD, fg="#93c5fd", font=("Microsoft YaHei", 10, "bold"), padx=10, pady=8)
        tel.pack(fill="x", pady=(0, 8))
        self.lbl_pump_tel = tk.Label(tel, text="ID=1 蠕动泵: 未连接", bg=CARD, fg=FG, font=("Consolas", 10), anchor="w")
        self.lbl_pump_tel.pack(fill="x", pady=2)
        self.lbl_disk_tel = tk.Label(tel, text="ID=2 转  盘: 未连接", bg=CARD, fg=FG, font=("Consolas", 10), anchor="w")
        self.lbl_disk_tel.pack(fill="x", pady=2)
        r_t = tk.Frame(tel, bg=CARD)
        r_t.pack(fill="x", pady=(4, 0))
        self.auto_poll = tk.BooleanVar(value=True)
        tk.Checkbutton(r_t, text="自动刷新状态", variable=self.auto_poll, bg=CARD, fg=MUTED, selectcolor=BG, activebackground=CARD).pack(side="left")
        tk.Button(r_t, text="立即读取", command=self._read_telemetry_once, bg="#334155", fg=FG, relief="flat", padx=8).pack(side="right")

        # 蠕动泵操控卡
        pc = tk.LabelFrame(right, text=" 💧 蠕动泵操控 (ID=1) ", bg=CARD, fg="#38bdf8", font=("Microsoft YaHei", 10, "bold"), padx=10, pady=8)
        pc.pack(fill="x", pady=(0, 8))
        r1 = tk.Frame(pc, bg=CARD)
        r1.pack(fill="x", pady=4)
        tk.Label(r1, text="体积(mL):", bg=CARD, fg=FG).pack(side="left")
        self.dash_vol = tk.StringVar(value="1.0")
        tk.Entry(r1, textvariable=self.dash_vol, width=7, bg=BG, fg=FG, insertbackground=FG, relief="flat", font=("Consolas", 11)).pack(side="left", padx=6)
        self.dash_sb = tk.BooleanVar(value=True)
        tk.Checkbutton(r1, text="防挂滴回吸", variable=self.dash_sb, bg=CARD, fg=FG, selectcolor=BG, activebackground=CARD).pack(side="left", padx=4)
        tk.Button(r1, text="定量滴液", command=self._dash_dispense, bg=BLUE, fg="#fff", relief="flat", padx=12, pady=4).pack(side="right")

        r2 = tk.Frame(pc, bg=CARD)
        r2.pack(fill="x", pady=6)
        tk.Button(r2, text="排空预充(2mL)", command=lambda: self._run_async(lambda: self.ctrl.preflush(2.0)), bg="#0284c7", fg="#fff", relief="flat", padx=10, pady=5).pack(side="left", padx=(0, 6))
        tk.Button(r2, text="▶ 连续正转", command=lambda: self._run_async(lambda: self._pump_jog(720)), bg=GREEN, fg="#fff", relief="flat", padx=10, pady=5).pack(side="left", padx=3)
        tk.Button(r2, text="◀ 连续反转", command=lambda: self._run_async(lambda: self._pump_jog(-720)), bg=AMBER, fg="#fff", relief="flat", padx=10, pady=5).pack(side="left", padx=3)
        tk.Button(r2, text="⏹ 停泵", command=lambda: self._run_async(lambda: self.ctrl.pump.force_stop() if self.ctrl.pump else None), bg=RED, fg="#fff", relief="flat", padx=10, pady=5).pack(side="left", padx=3)

        # 转盘快捷卡
        dc = tk.LabelFrame(right, text=" 🎯 转盘快捷控制 (ID=2) ", bg=CARD, fg="#fcd34d", font=("Microsoft YaHei", 10, "bold"), padx=10, pady=8)
        dc.pack(fill="x")
        r3 = tk.Frame(dc, bg=CARD)
        r3.pack(fill="x", pady=4)
        tk.Button(r3, text="软清零 (#1=0°)", command=lambda: self._run_async(self._do_zero), bg=AMBER, fg="#fff", relief="flat", padx=10, pady=5).pack(side="left", padx=(0, 6))
        tk.Button(r3, text="回 1 号润洗孔", command=lambda: self._move_well(1), bg="#334155", fg=FG, relief="flat", padx=10, pady=5).pack(side="left", padx=4)
        tk.Button(r3, text="下一孔 (+36°)", command=lambda: self._move_well((self.ctrl.current_well % 10) + 1), bg=BLUE, fg="#fff", relief="flat", padx=10, pady=5).pack(side="left", padx=4)

    def _draw_disk_canvas(self):
        c = self.disk_canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 50 or h < 50:
            return
        cx, cy = w / 2, h / 2 + 10
        r = min(w, h) * 0.38
        orbit = r * 0.72
        rot_rad = math.radians((self.ctrl.current_well - 1) * 36.0)

        # 顶部滴液嘴指示三角
        ny = cy - orbit - 28
        c.create_polygon(cx - 8, ny - 12, cx + 8, ny - 12, cx, ny, fill="#38bdf8", outline="#e0f2fe")
        c.create_text(cx, ny - 22, text="滴液嘴位置", fill="#7dd3fc", font=("Microsoft YaHei", 9, "bold"))

        # 外盘
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#1e293b", outline="#64748b", width=2)
        c.create_oval(cx - 18, cy - 18, cx + 18, cy + 18, fill="#0f172a", outline="#475569", width=2)
        c.create_text(cx, cy, text=f"#{self.ctrl.current_well}", fill="#f8fafc", font=("Consolas", 11, "bold"))

        self._well_hitboxes = []
        for idx in range(10):
            well = idx + 1
            a = -math.pi / 2 + idx * (2 * math.pi / 10) - rot_rad
            wx, wy = cx + math.cos(a) * orbit, cy + math.sin(a) * orbit
            wr = 22 if well == 1 else 18
            is_act = (well == self.ctrl.current_well)
            fill = "#92400e" if well == 1 else ("#0284c7" if self.vial_fills[idx] > 0.05 else "#0f172a")
            outline = "#38bdf8" if is_act else ("#f59e0b" if well == 1 else "#475569")
            c.create_oval(wx - wr, wy - wr, wx + wr, wy + wr, fill=fill, outline=outline, width=3 if is_act else 1.5)
            lbl = "1\n润洗" if well == 1 else str(well)
            c.create_text(wx, wy, text=lbl, fill="#f8fafc", font=("Microsoft YaHei", 8 if well == 1 else 9, "bold"))
            self._well_hitboxes.append((well, wx, wy, wr))

    def _on_disk_click(self, event):
        for well, wx, wy, wr in getattr(self, "_well_hitboxes", []):
            if math.hypot(event.x - wx, event.y - wy) <= wr + 4:
                self._move_well(well)
                return

    # ==========================================================================
    # Tab 2: Batch CSV Editor & Runner
    # ==========================================================================
    def _build_tab_batch(self):
        f = self.t_batch
        top = tk.Frame(f, bg=BG, padx=12, pady=8)
        top.pack(fill="x")
        tk.Button(top, text="📂 导入 CSV", command=self._import_csv, bg=CARD, fg=FG, relief="flat", padx=10, pady=5).pack(side="left", padx=(0, 6))
        tk.Button(top, text="💾 保存 CSV", command=self._export_csv, bg=CARD, fg=FG, relief="flat", padx=10, pady=5).pack(side="left", padx=4)
        tk.Button(top, text="⚡ 等差填充 (0.5~2.5mL)", command=self._fill_gradient, bg="#334155", fg=FG, relief="flat", padx=10, pady=5).pack(side="left", padx=4)
        self.batch_preflush = tk.BooleanVar(value=True)
        tk.Checkbutton(top, text="运行前在 #1 润洗孔预充", variable=self.batch_preflush, bg=BG, fg=FG, selectcolor=CARD, activebackground=BG).pack(side="left", padx=12)
        tk.Button(top, text="▶ 启动批量分液", command=self._run_batch_table, bg=GREEN, fg="#fff", font=("Microsoft YaHei", 10, "bold"), relief="flat", padx=14, pady=5).pack(side="right")

        tbl = tk.Frame(f, bg=CARD, padx=12, pady=10)
        tbl.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        headers = ["孔号", "角度 (°)", "注液体积 (mL, 上限 3.0)", "孔后等待 (s)", "状态"]
        for col, h in enumerate(headers):
            tk.Label(tbl, text=h, bg=CARD, fg="#93c5fd", font=("Microsoft YaHei", 9, "bold")).grid(row=0, column=col, padx=10, pady=6)

        loaded = {r["well"]: r for r in self.ctrl.load_tasks()}
        self.task_entries = []
        for idx, w in enumerate(range(2, 11), start=1):
            rec = loaded.get(w, {"volume_ml": 1.0, "wait_sec": 0.5})
            tk.Label(tbl, text=f"#{w:02d} 样品瓶", bg=CARD, fg=FG, font=("Microsoft YaHei", 9, "bold")).grid(row=idx, column=0, padx=10, pady=4)
            tk.Label(tbl, text=f"{(w-1)*36:.1f}°", bg=CARD, fg=MUTED, font=("Consolas", 10)).grid(row=idx, column=1, padx=10)
            v_var = tk.StringVar(value=str(rec["volume_ml"]))
            w_var = tk.StringVar(value=str(rec["wait_sec"]))
            tk.Entry(tbl, textvariable=v_var, width=10, bg=BG, fg=FG, insertbackground=FG, relief="flat", font=("Consolas", 10)).grid(row=idx, column=2, padx=10, pady=3)
            tk.Entry(tbl, textvariable=w_var, width=10, bg=BG, fg=FG, insertbackground=FG, relief="flat", font=("Consolas", 10)).grid(row=idx, column=3, padx=10, pady=3)
            st_lbl = tk.Label(tbl, text="待命", bg=CARD, fg=MUTED, font=("Microsoft YaHei", 9))
            st_lbl.grid(row=idx, column=4, padx=10)
            self.task_entries.append((w, v_var, w_var, st_lbl))

        self.batch_prog = ttk.Progressbar(f, mode="determinate")
        self.batch_prog.pack(fill="x", padx=12, pady=(0, 10))

    # ==========================================================================
    # Tab 3: Standalone Turntable Demo & Geometry Tuning
    # ==========================================================================
    def _build_tab_disk_demo(self):
        f = self.t_disk
        box = tk.LabelFrame(f, text=" 💿 10 孔转盘独立演示参数（不联动蠕动泵） ", bg=CARD, fg="#fcd34d", font=("Microsoft YaHei", 10, "bold"), padx=16, pady=14)
        box.pack(fill="x", padx=14, pady=14)

        self.d_init = tk.StringVar(value="2.0")
        self.d_rinse = tk.StringVar(value="5.0")
        self.d_disp = tk.StringVar(value="4.0")
        self.d_speed = tk.StringVar(value=str(self.ctrl.cfg["turntable"]["speed"]))
        self.d_offset = tk.StringVar(value=str(self.ctrl.cfg["turntable"]["offset"]))

        fields = [
            ("初始化回零后停顿 (s):", self.d_init),
            ("1 号润洗孔停留时间 (s):", self.d_rinse),
            ("2~10 号孔每孔停留 (s):", self.d_disp),
            ("转盘转速 (°/s, 建议 20~40):", self.d_speed),
            ("1 号孔角度微调 offset (°):", self.d_offset),
        ]
        for i, (lbl, var) in enumerate(fields):
            tk.Label(box, text=lbl, bg=CARD, fg=FG, font=("Microsoft YaHei", 10)).grid(row=i, column=0, sticky="w", pady=6, padx=(0, 12))
            tk.Entry(box, textvariable=var, width=12, bg=BG, fg=FG, insertbackground=FG, relief="flat", font=("Consolas", 11)).grid(row=i, column=1, sticky="w", pady=6)

        btns = tk.Frame(box, bg=CARD)
        btns.grid(row=len(fields), column=0, columnspan=2, sticky="w", pady=(14, 4))
        tk.Button(btns, text="▶ 启动转盘独立演示", command=self._start_disk_demo, bg="#7c3aed", fg="#fff", font=("Microsoft YaHei", 10, "bold"), relief="flat", padx=16, pady=6).pack(side="left", padx=(0, 10))
        tk.Button(btns, text="💾 保存转速与偏移到 config.yaml", command=self._save_disk_cfg, bg=BLUE, fg="#fff", relief="flat", padx=12, pady=6).pack(side="left")

    # ==========================================================================
    # Tab 4: Pump Calibration & Motor Maintenance
    # ==========================================================================
    def _build_tab_calib(self):
        f = self.t_calib
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=1)

        # 左：蠕动泵称重标定向导
        c1 = tk.LabelFrame(f, text=" ⚖ 蠕动泵流量称重标定 (ID=1) ", bg=CARD, fg="#38bdf8", font=("Microsoft YaHei", 10, "bold"), padx=14, pady=12)
        c1.grid(row=0, column=0, sticky="nsew", padx=(12, 6), pady=12)

        self.cal_revs = tk.StringVar(value=str(self.ctrl.cfg["pump"]["revs_per_ml"]))
        self.cal_mass = tk.StringVar(value="")
        tk.Label(c1, text="1. 将出液管对准电子天平上的空杯并去皮，点击下方输出 1.0 mL：", bg=CARD, fg=MUTED, wraplength=420, justify="left").pack(anchor="w", pady=4)
        tk.Button(c1, text="💧 标定出液 1.0 mL (关闭回吸)", command=lambda: self._run_async(lambda: self.ctrl.dispense(1.0, suck_back=False)), bg=BLUE, fg="#fff", relief="flat", padx=12, pady=6).pack(anchor="w", pady=6)

        r_cur = tk.Frame(c1, bg=CARD); r_cur.pack(fill="x", pady=6)
        tk.Label(r_cur, text="当前 revs_per_ml:", bg=CARD, fg=FG).pack(side="left")
        tk.Entry(r_cur, textvariable=self.cal_revs, width=10, bg=BG, fg=FG, relief="flat", font=("Consolas", 11)).pack(side="left", padx=8)

        r_m = tk.Frame(c1, bg=CARD); r_m.pack(fill="x", pady=6)
        tk.Label(r_m, text="2. 填入天平实测质量 m (g):", bg=CARD, fg=FG).pack(side="left")
        tk.Entry(r_m, textvariable=self.cal_mass, width=10, bg=BG, fg=FG, insertbackground=FG, relief="flat", font=("Consolas", 11)).pack(side="left", padx=8)
        tk.Button(r_m, text="计算并保存", command=self._apply_calibration, bg=GREEN, fg="#fff", relief="flat", padx=10, pady=4).pack(side="left", padx=4)

        # 右：电机维护与修改 Modbus ID
        c2 = tk.LabelFrame(f, text=" 🔧 电机维护 & 修改 Modbus ID ", bg=CARD, fg="#fca5a5", font=("Microsoft YaHei", 10, "bold"), padx=14, pady=12)
        c2.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)

        r_m1 = tk.Frame(c2, bg=CARD); r_m1.pack(fill="x", pady=6)
        tk.Button(r_m1, text="ID=1 解除堵转", command=lambda: self._run_async(lambda: self.ctrl.pump.release_stall() if self.ctrl.pump else None), bg="#334155", fg=FG, relief="flat", padx=10, pady=5).pack(side="left", padx=(0, 6))
        tk.Button(r_m1, text="ID=2 解除堵转", command=lambda: self._run_async(lambda: self.ctrl.turntable.release_stall() if self.ctrl.turntable else None), bg="#334155", fg=FG, relief="flat", padx=10, pady=5).pack(side="left", padx=4)
        tk.Button(r_m1, text="双轴清零", command=lambda: self._run_async(self._do_zero), bg=AMBER, fg="#fff", relief="flat", padx=10, pady=5).pack(side="left", padx=4)

        tk.Label(c2, text="修改电机站号（仅单接 1 台新电机时使用，修改后请断电重启）：", bg=CARD, fg="#fecaca", wraplength=420, justify="left").pack(anchor="w", pady=(14, 6))
        r_id = tk.Frame(c2, bg=CARD); r_id.pack(fill="x", pady=4)
        tk.Label(r_id, text="当前 ID:", bg=CARD, fg=FG).pack(side="left")
        self.old_id_var = tk.StringVar(value="1")
        tk.Entry(r_id, textvariable=self.old_id_var, width=5, bg=BG, fg=FG, relief="flat", font=("Consolas", 11)).pack(side="left", padx=6)
        tk.Label(r_id, text="改为新 ID:", bg=CARD, fg=FG).pack(side="left")
        self.new_id_var = tk.StringVar(value="2")
        tk.Entry(r_id, textvariable=self.new_id_var, width=5, bg=BG, fg=FG, relief="flat", font=("Consolas", 11)).pack(side="left", padx=6)
        tk.Button(r_id, text="写入新 ID", command=self._change_motor_id, bg=RED, fg="#fff", relief="flat", padx=10, pady=4).pack(side="left", padx=8)

    # ==========================================================================
    # Tab 5: Raw Modbus-RTU Log
    # ==========================================================================
    def _build_tab_log(self):
        f = self.t_log
        bar = tk.Frame(f, bg=BG, padx=10, pady=6)
        bar.pack(fill="x")
        tk.Button(bar, text="清空日志", command=self._clear_log, bg=CARD, fg=FG, relief="flat", padx=10, pady=4).pack(side="left", padx=(0, 6))
        tk.Button(bar, text="导出日志 (.txt)", command=self._export_log, bg=BLUE, fg="#fff", relief="flat", padx=10, pady=4).pack(side="left")
        self.log_text = tk.Text(f, bg="#050914", fg="#cbd5e1", font=("Consolas", 9.5), relief="flat", state="disabled")
        self.log_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    # ==========================================================================
    # Actions & Telemetry
    # ==========================================================================
    def _refresh_ports(self):
        ports = list_com_ports()
        cur = self.port_var.get() or "COM10"
        if cur not in ports:
            ports.insert(0, cur)
        self.port_cb["values"] = ports
        self.port_var.set(cur)

    def _log_safe(self, msg: str):
        self.after(0, lambda: self._append_log(msg))

    def _append_log(self, msg: str):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", msg + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _export_log(self):
        p = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("文本文件", "*.txt")])
        if p:
            Path(p).write_text(self.log_text.get("1.0", "end"), encoding="utf-8")
            messagebox.showinfo("导出成功", f"日志已保存到:\n{p}")

    def _toggle_connect(self):
        if self.ctrl.connected:
            self.ctrl.disconnect()
            self.btn_conn.configure(text="连接总线", bg=BLUE)
            self.lbl_pump_tel.configure(text="ID=1 蠕动泵: 未连接")
            self.lbl_disk_tel.configure(text="ID=2 转  盘: 未连接")
            return
        try:
            self.ctrl.connect(
                port=self.port_var.get(),
                baudrate=int(self.baud_var.get()),
                use_pump=self.use_pump.get(),
                use_turntable=self.use_disk.get(),
                simulate=self.sim_var.get(),
            )
            self.btn_conn.configure(text="已连接(断开)", bg=GREEN)
            self._read_telemetry_once()
        except Exception as exc:
            messagebox.showerror("连接失败", str(exc))

    def _poll_telemetry(self):
        if self.ctrl.connected and not self.busy and self.auto_poll.get():
            self._read_telemetry_once()
        self.after(1800, self._poll_telemetry)

    def _read_telemetry_once(self):
        if not self.ctrl.connected:
            return
        def worker():
            try:
                p_txt = "ID=1 蠕动泵: 未启用"
                d_txt = "ID=2 转  盘: 未启用"
                if self.ctrl.pump:
                    s = self.ctrl.pump.status()
                    fl = "堵转!" if (s["flags"]["stall"] or s["flags"]["stall_protect"]) else ("到位" if s["flags"]["in_position"] else "运行")
                    p_txt = f"ID=1 蠕动泵: {s['voltage_v']:4.1f}V | {s['current_ma']:4d}mA | {s['pos_deg']:7.1f}° | {fl}"
                if self.ctrl.turntable:
                    s = self.ctrl.turntable.status()
                    fl = "堵转!" if (s["flags"]["stall"] or s["flags"]["stall_protect"]) else ("到位" if s["flags"]["in_position"] else "运行")
                    d_txt = f"ID=2 转  盘: {s['voltage_v']:4.1f}V | {s['current_ma']:4d}mA | {s['pos_deg']:7.1f}° | #{self.ctrl.current_well} | {fl}"
                self.after(0, lambda: (self.lbl_pump_tel.configure(text=p_txt), self.lbl_disk_tel.configure(text=d_txt)))
            except Exception:
                pass
        threading.Thread(target=worker, daemon=True).start()

    def _run_async(self, fn):
        if not self.ctrl.connected:
            messagebox.showwarning("未连接", "请先点击「连接总线」（无硬件可勾选「模拟演示」体验）。")
            return
        if self.busy:
            messagebox.showinfo("提示", "当前任务正在执行中，请稍候或点击急停。")
            return
        self.busy = True
        self.ctrl.stop_evt.clear()
        def worker():
            try:
                fn()
            except InterruptedError:
                self.ctrl.log("任务已中止。")
            except Exception as exc:
                self.ctrl.log(f"[错误] {exc}")
                self.after(0, lambda e=exc: messagebox.showerror("执行异常", str(e)))
            finally:
                self.busy = False
                self._read_telemetry_once()
        threading.Thread(target=worker, daemon=True).start()

    def _do_zero(self):
        self.ctrl.set_zero()
        self.after(0, self._draw_disk_canvas)

    def _move_well(self, well: int):
        def task():
            self.ctrl.move_to_well(well, settle=True)
            self.after(0, self._draw_disk_canvas)
        self._run_async(task)

    def _dash_dispense(self):
        try:
            vol = self.ctrl.validate_volume(float(self.dash_vol.get()))
        except Exception as exc:
            messagebox.showerror("体积错误", str(exc))
            return
        def task():
            self.ctrl.dispense(vol, suck_back=self.dash_sb.get(), wait_drip=True)
            idx = self.ctrl.current_well - 1
            self.vial_fills[idx] = min(1.0, self.vial_fills[idx] + vol / 3.0)
            self.after(0, self._draw_disk_canvas)
        self._run_async(task)

    def _pump_jog(self, spd: float):
        if not self.ctrl.pump:
            raise RuntimeError("蠕动泵未连接")
        self.ctrl.pump.jog(spd, acc=30)
        self.ctrl.log(f"蠕动泵连续点动 speed={spd:+.0f}°/s")

    def _fill_gradient(self):
        for i, (_, v_var, w_var, _) in enumerate(self.task_entries):
            v_var.set(f"{0.5 + i * 0.25:.2f}")
            w_var.set("0.5")

    def _import_csv(self):
        p = filedialog.askopenfilename(filetypes=[("CSV 文件", "*.csv")])
        if not p:
            return
        loaded = {r["well"]: r for r in self.ctrl.load_tasks(Path(p))}
        for w, v_var, w_var, _ in self.task_entries:
            if w in loaded:
                v_var.set(str(loaded[w]["volume_ml"]))
                w_var.set(str(loaded[w]["wait_sec"]))

    def _export_csv(self):
        rows = []
        for w, v_var, w_var, _ in self.task_entries:
            rows.append({"well": w, "volume_ml": float(v_var.get()), "wait_sec": float(w_var.get())})
        self.ctrl.save_tasks(rows)
        messagebox.showinfo("保存成功", f"已保存到 {self.ctrl.task_path}")

    def _run_batch_table(self):
        rows = []
        try:
            for w, v_var, w_var, st_lbl in self.task_entries:
                vol = self.ctrl.validate_volume(float(v_var.get()))
                wt = float(w_var.get())
                rows.append((w, vol, wt, st_lbl))
                st_lbl.configure(text="排队中", fg=MUTED)
        except Exception as exc:
            messagebox.showerror("参数校验失败", str(exc))
            return

        def task():
            self.after(0, lambda: self.batch_prog.configure(maximum=len(rows), value=0))
            if self.batch_preflush.get():
                self.ctrl.move_to_well(1)
                self.after(0, self._draw_disk_canvas)
                self.ctrl.preflush()
            for idx, (w, vol, wt, st_lbl) in enumerate(rows, 1):
                self.after(0, lambda l=st_lbl: l.configure(text="注液中...", fg="#38bdf8"))
                self.ctrl.move_to_well(w)
                self.after(0, self._draw_disk_canvas)
                self.ctrl.dispense(vol)
                self.vial_fills[w - 1] = min(1.0, vol / 3.0)
                if wt > 0:
                    self.ctrl._sleep(wt)
                self.after(0, lambda l=st_lbl, v=idx: (l.configure(text="✓ 完成", fg="#4ade80"), self.batch_prog.configure(value=v), self._draw_disk_canvas()))
            self.ctrl.move_to_well(1, settle=False)
            self.after(0, self._draw_disk_canvas)
            self.ctrl.log("全部批量分液完成！")
        self._run_async(task)

    def _save_disk_cfg(self):
        try:
            self.ctrl.cfg["turntable"]["speed"] = float(self.d_speed.get())
            self.ctrl.cfg["turntable"]["offset"] = float(self.d_offset.get())
            self.ctrl.save_config()
            messagebox.showinfo("保存成功", "转盘转速与偏移已写入 config.yaml。")
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc))

    def _start_disk_demo(self):
        try:
            t_init, t_rinse, t_disp = float(self.d_init.get()), float(self.d_rinse.get()), float(self.d_disp.get())
            self.ctrl.cfg["turntable"]["speed"] = float(self.d_speed.get())
            self.ctrl.cfg["turntable"]["offset"] = float(self.d_offset.get())
        except Exception as exc:
            messagebox.showerror("参数错误", str(exc))
            return

        def task():
            self.ctrl.set_zero()
            self.after(0, self._draw_disk_canvas)
            self.ctrl.log(f"[独立演示] 回零停顿 {t_init}s -> 1 号润洗孔停留 {t_rinse}s...")
            self.ctrl._sleep(t_init)
            self.ctrl._sleep(t_rinse)
            for w in range(2, 11):
                self.ctrl.move_to_well(w)
                self.after(0, self._draw_disk_canvas)
                self.ctrl.log(f"[独立演示] #{w:02d} 孔停留 {t_disp}s...")
                self.ctrl._sleep(t_disp)
            self.ctrl.move_to_well(1, settle=False)
            self.after(0, self._draw_disk_canvas)
            self.ctrl.log("[独立演示] 完成！")
        self._run_async(task)

    def _apply_calibration(self):
        try:
            old_r = float(self.cal_revs.get())
            m = float(self.cal_mass.get())
            if m <= 0:
                raise ValueError("实测质量必须大于 0")
            new_r = round(old_r / m, 4)
            self.cal_revs.set(str(new_r))
            self.ctrl.cfg["pump"]["revs_per_ml"] = new_r
            self.ctrl.save_config()
            messagebox.showinfo("标定完成", f"新的 revs_per_ml = {new_r}\n已自动保存到 config.yaml！")
        except Exception as exc:
            messagebox.showerror("标定失败", str(exc))

    def _change_motor_id(self):
        if not self.ctrl.connected or not self.ctrl.bus:
            messagebox.showwarning("未连接", "请先连接串口。")
            return
        try:
            old_id, new_id = int(self.old_id_var.get()), int(self.new_id_var.get())
            if not messagebox.askyesno("确认修改 ID", f"确定把当前总线上 ID={old_id} 的电机站号永久改为 ID={new_id} 吗？\n（请确保此时总线上只接了这一台电机！）"):
                return
            self.ctrl.bus.write_registers(old_id, 0xAE, [0x4B01, new_id << 8])
            self.ctrl.log(f"已向 ID={old_id} 发送改地址指令 -> 新 ID={new_id}，请断电重启生效。")
            messagebox.showinfo("发送成功", f"已写入新 ID={new_id}，请给电机断电重新上电后生效。")
        except Exception as exc:
            messagebox.showerror("修改失败", str(exc))

    def _estop(self):
        if self.ctrl.connected:
            self.ctrl.emergency_stop()

    def _on_close(self):
        if self.ctrl.connected:
            self.ctrl.emergency_stop()
            self.ctrl.disconnect()
        self.destroy()


if __name__ == "__main__":
    ProApp().mainloop()
