"""
cc牌回转寿司(3店) · 双电机控制台【精简版】
面向日常使用与快速演示：连接串口、单泵控制、10孔转盘一键定位、独立转盘演示、一键批量分液、急停。
"""

from pathlib import Path
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from motor_core import SushiAppController, list_com_ports

BG = "#0f172a"
CARD = "#1e293b"
FG = "#f1f5f9"
MUTED = "#94a3b8"
BLUE = "#2563eb"
GREEN = "#16a34a"
RED = "#dc2626"
AMBER = "#d97706"


class LiteApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("cc牌回转寿司(3店) · 双电机控制台【精简版】")
        self.geometry("820x620")
        self.minsize(760, 560)
        self.configure(bg=BG)

        self.ctrl = SushiAppController(on_log=self._log_safe)
        self.busy = False
        self.well_buttons = {}

        self._build_ui()
        self._refresh_ports()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        # 顶部连接与急停栏
        top = tk.Frame(self, bg="#111827", pady=10, padx=12)
        top.pack(fill="x")

        tk.Label(top, text="串口:", bg="#111827", fg=MUTED, font=("Microsoft YaHei", 9)).pack(side="left")
        self.port_var = tk.StringVar(value=self.ctrl.cfg["bus"]["port"])
        self.port_cb = ttk.Combobox(top, textvariable=self.port_var, width=8, state="readonly")
        self.port_cb.pack(side="left", padx=(4, 4))
        tk.Button(top, text="刷新", command=self._refresh_ports, bg=CARD, fg=FG, relief="flat", padx=6).pack(side="left", padx=2)

        tk.Label(top, text="波特率:", bg="#111827", fg=MUTED, font=("Microsoft YaHei", 9)).pack(side="left", padx=(8, 2))
        self.baud_var = tk.StringVar(value=str(self.ctrl.cfg["bus"]["baudrate"]))
        ttk.Combobox(top, textvariable=self.baud_var, values=["115200", "9600", "57600"], width=8, state="readonly").pack(side="left")

        self.use_pump = tk.BooleanVar(value=True)
        self.use_disk = tk.BooleanVar(value=True)
        self.sim_var = tk.BooleanVar(value=False)
        tk.Checkbutton(top, text="蠕动泵(ID1)", variable=self.use_pump, bg="#111827", fg=FG, selectcolor=CARD, activebackground="#111827").pack(side="left", padx=(10, 2))
        tk.Checkbutton(top, text="转盘(ID2)", variable=self.use_disk, bg="#111827", fg=FG, selectcolor=CARD, activebackground="#111827").pack(side="left", padx=2)
        tk.Checkbutton(top, text="模拟", variable=self.sim_var, bg="#111827", fg="#fde68a", selectcolor=CARD, activebackground="#111827").pack(side="left", padx=(4, 8))

        self.btn_conn = tk.Button(top, text="连接电机", command=self._toggle_connect, bg=BLUE, fg="#fff", font=("Microsoft YaHei", 9, "bold"), relief="flat", padx=12, pady=4)
        self.btn_conn.pack(side="left", padx=4)

        tk.Button(top, text="🛑 紧急急停", command=self._estop, bg=RED, fg="#fff", font=("Microsoft YaHei", 10, "bold"), relief="flat", padx=14, pady=4).pack(side="right")

        # 主内容区：左(蠕动泵+批量分液) 右(10孔转盘)
        body = tk.Frame(self, bg=BG, padx=12, pady=10)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)

        # ---- 卡片 1：蠕动泵控制 (ID=1) ----
        c_pump = tk.LabelFrame(body, text=" 💧 蠕动泵控制 (ID=1) ", bg=CARD, fg="#93c5fd", font=("Microsoft YaHei", 10, "bold"), padx=12, pady=10)
        c_pump.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 10))

        row1 = tk.Frame(c_pump, bg=CARD)
        row1.pack(fill="x", pady=4)
        tk.Label(row1, text="滴液体积 (mL):", bg=CARD, fg=FG, font=("Microsoft YaHei", 9)).pack(side="left")
        self.vol_var = tk.StringVar(value="1.0")
        tk.Entry(row1, textvariable=self.vol_var, width=8, bg=BG, fg=FG, insertbackground=FG, relief="flat", font=("Consolas", 11)).pack(side="left", padx=8)
        tk.Button(row1, text="定量滴液", command=self._dispense, bg=BLUE, fg="#fff", relief="flat", padx=12, pady=4).pack(side="left", padx=4)

        row2 = tk.Frame(c_pump, bg=CARD)
        row2.pack(fill="x", pady=8)
        tk.Button(row2, text="排空预充 (2mL)", command=lambda: self._run_async(lambda: self.ctrl.preflush(2.0)), bg="#0284c7", fg="#fff", relief="flat", padx=10, pady=5).pack(side="left", padx=(0, 6))
        tk.Button(row2, text="正转 1 圈", command=lambda: self._run_async(lambda: self._pump_rev(1)), bg="#334155", fg=FG, relief="flat", padx=10, pady=5).pack(side="left", padx=4)
        tk.Button(row2, text="反转 1 圈", command=lambda: self._run_async(lambda: self._pump_rev(-1)), bg="#334155", fg=FG, relief="flat", padx=10, pady=5).pack(side="left", padx=4)

        # ---- 卡片 2：一键批量分液 ----
        c_batch = tk.LabelFrame(body, text=" 📋 批量分液 (task.csv) ", bg=CARD, fg="#86efac", font=("Microsoft YaHei", 10, "bold"), padx=12, pady=10)
        c_batch.grid(row=1, column=0, sticky="nsew", padx=(0, 8))

        self.csv_var = tk.StringVar(value=str(self.ctrl.task_path))
        r_csv = tk.Frame(c_batch, bg=CARD)
        r_csv.pack(fill="x", pady=4)
        tk.Entry(r_csv, textvariable=self.csv_var, bg=BG, fg=MUTED, relief="flat", font=("Consolas", 9)).pack(side="left", fill="x", expand=True, padx=(0, 6))
        tk.Button(r_csv, text="选择CSV", command=self._pick_csv, bg="#334155", fg=FG, relief="flat", padx=8).pack(side="right")

        self.preflush_var = tk.BooleanVar(value=True)
        tk.Checkbutton(c_batch, text="开始前先在 1 号润洗孔预充排空", variable=self.preflush_var, bg=CARD, fg=FG, selectcolor=BG, activebackground=CARD).pack(anchor="w", pady=4)

        self.prog = ttk.Progressbar(c_batch, mode="determinate")
        self.prog.pack(fill="x", pady=6)

        r_run = tk.Frame(c_batch, bg=CARD)
        r_run.pack(fill="x", pady=4)
        tk.Button(r_run, text="▶ 开始自动分液", command=self._run_batch, bg=GREEN, fg="#fff", font=("Microsoft YaHei", 10, "bold"), relief="flat", padx=14, pady=6).pack(side="left", padx=(0, 8))
        tk.Button(r_run, text="🔓 解除堵转", command=lambda: self._run_async(self.ctrl.release_all_stalls), bg="#475569", fg=FG, relief="flat", padx=10, pady=6).pack(side="left")

        # ---- 卡片 3：10 孔转盘控制 (ID=2) ----
        c_disk = tk.LabelFrame(body, text=" 💿 10 孔转盘控制 (ID=2 · 1号润洗 / 2~10号样品) ", bg=CARD, fg="#fcd34d", font=("Microsoft YaHei", 10, "bold"), padx=12, pady=10)
        c_disk.grid(row=0, column=1, rowspan=2, sticky="nsew")

        r_zero = tk.Frame(c_disk, bg=CARD)
        r_zero.pack(fill="x", pady=(0, 8))
        tk.Button(r_zero, text="🎯 设为零点 (#1)", command=lambda: self._run_async(self._do_zero), bg=AMBER, fg="#fff", relief="flat", padx=10, pady=5).pack(side="left", padx=(0, 6))
        tk.Button(r_zero, text="💿 转盘独立演示", command=self._run_disk_demo, bg="#7c3aed", fg="#fff", relief="flat", padx=10, pady=5).pack(side="left")

        grid = tk.Frame(c_disk, bg=CARD)
        grid.pack(fill="both", expand=True, pady=4)
        for i in range(10):
            w = i + 1
            txt = f"#{w:02d}\n润洗瓶" if w == 1 else f"#{w:02d}\n{(w-1)*36}°"
            bg_c = "#92400e" if w == 1 else "#334155"
            btn = tk.Button(grid, text=txt, command=lambda well=w: self._move_well(well), bg=bg_c, fg=FG, font=("Microsoft YaHei", 9, "bold"), relief="flat", width=8, height=3)
            btn.grid(row=i // 5, column=i % 5, padx=4, pady=5, sticky="nsew")
            grid.columnconfigure(i % 5, weight=1)
            self.well_buttons[w] = btn

        # 底部简洁日志
        log_frame = tk.Frame(self, bg="#090e1a", padx=12, pady=6)
        log_frame.pack(fill="x")
        self.log_box = tk.Text(log_frame, height=6, bg="#090e1a", fg="#cbd5e1", font=("Consolas", 9), relief="flat", state="disabled")
        self.log_box.pack(fill="x")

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
        self.log_box.configure(state="normal")
        self.log_box.insert("end", msg + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _highlight_well(self, well: int):
        for w, btn in self.well_buttons.items():
            if w == well:
                btn.configure(bg=BLUE)
            else:
                btn.configure(bg="#92400e" if w == 1 else "#334155")

    def _toggle_connect(self):
        if self.ctrl.connected:
            self.ctrl.disconnect()
            self.btn_conn.configure(text="连接电机", bg=BLUE)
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
            self._highlight_well(self.ctrl.current_well)
        except Exception as exc:
            messagebox.showerror("连接失败", str(exc))

    def _run_async(self, fn):
        if not self.ctrl.connected:
            messagebox.showwarning("未连接", "请先点击「连接电机」（无硬件可勾选「模拟」体验）。")
            return
        if self.busy:
            messagebox.showinfo("提示", "当前有任务正在执行，请稍候或点击急停。")
            return
        self.busy = True
        self.ctrl.stop_evt.clear()

        def worker():
            try:
                fn()
            except InterruptedError:
                self.ctrl.log("操作已中止。")
            except Exception as exc:
                self.ctrl.log(f"[错误] {exc}")
                self.after(0, lambda e=exc: messagebox.showerror("执行异常", str(e)))
            finally:
                self.busy = False

        threading.Thread(target=worker, daemon=True).start()

    def _do_zero(self):
        self.ctrl.set_zero()
        self.after(0, lambda: self._highlight_well(1))

    def _pump_rev(self, revs: int):
        if not self.ctrl.pump:
            raise RuntimeError("蠕动泵未连接")
        self.ctrl.log(f"蠕动泵转动 {revs:+d} 圈...")
        self.ctrl.pump.move(360.0 * revs, speed=360.0, acc=20, absolute=False, wait=True, stop_evt=self.ctrl.stop_evt)

    def _dispense(self):
        try:
            vol = self.ctrl.validate_volume(float(self.vol_var.get()))
        except Exception as exc:
            messagebox.showerror("体积错误", str(exc))
            return
        self._run_async(lambda: self.ctrl.dispense(vol, suck_back=True, wait_drip=True))

    def _move_well(self, well: int):
        def task():
            self.ctrl.move_to_well(well, settle=True)
            self.after(0, lambda: self._highlight_well(well))
        self._run_async(task)

    def _run_disk_demo(self):
        def task():
            self.ctrl.set_zero()
            self.after(0, lambda: self._highlight_well(1))
            self.ctrl.log("[独立演示] 回零停顿 2.0s -> 1号润洗孔停留 5.0s...")
            self.ctrl._sleep(2.0)
            self.ctrl._sleep(5.0)
            for w in range(2, 11):
                self.ctrl.move_to_well(w, settle=True)
                self.after(0, lambda ww=w: self._highlight_well(ww))
                self.ctrl.log(f"[独立演示] #{w:02d} 孔停留 4.0s (模拟注液)...")
                self.ctrl._sleep(4.0)
            self.ctrl.move_to_well(1, settle=False)
            self.after(0, lambda: self._highlight_well(1))
            self.ctrl.log("[独立演示] 全部 10 孔演示完成！")
        self._run_async(task)

    def _pick_csv(self):
        p = filedialog.askopenfilename(filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")])
        if p:
            self.csv_var.set(p)

    def _run_batch(self):
        def task():
            rows = self.ctrl.load_tasks(Path(self.csv_var.get()))
            for r in rows:
                self.ctrl.validate_volume(r["volume_ml"])
                self.ctrl.well_to_angle(r["well"])
            total = len(rows)
            self.after(0, lambda: self.prog.configure(maximum=max(1, total), value=0))
            if self.preflush_var.get():
                self.ctrl.move_to_well(1)
                self.after(0, lambda: self._highlight_well(1))
                self.ctrl.preflush()
            for idx, r in enumerate(rows, 1):
                self.ctrl.move_to_well(r["well"])
                self.after(0, lambda ww=r["well"]: self._highlight_well(ww))
                self.ctrl.dispense(r["volume_ml"])
                if r["wait_sec"] > 0:
                    self.ctrl._sleep(r["wait_sec"])
                self.after(0, lambda v=idx: self.prog.configure(value=v))
            self.ctrl.move_to_well(1, settle=False)
            self.after(0, lambda: self._highlight_well(1))
            self.ctrl.log("批量分液任务全部完成！")
        self._run_async(task)

    def _estop(self):
        if self.ctrl.connected:
            self.ctrl.emergency_stop()

    def _on_close(self):
        if self.ctrl.connected:
            self.ctrl.emergency_stop()
            self.ctrl.disconnect()
        self.destroy()


if __name__ == "__main__":
    LiteApp().mainloop()
