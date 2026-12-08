"""
cc牌回转寿司(3店) 双电机自动分液核心控制模块 (ZDT_X42S Emm5.0 Modbus-RTU)

整合了底层驱动 (ZDTMotor)、高层编排 (SushiDispenser) 与命令行入口:
  python sushi.py --dry-run            # 干跑校验 task.csv
  python sushi.py --demo-turntable     # 仅展示 10 孔转盘流程 (不联动蠕动泵)
  python sushi.py --task task.csv      # 双电机联合执行分液任务
"""

import argparse
import csv
import inspect
import logging
from pathlib import Path
import threading
import time
from typing import Dict, List, Optional, Tuple, Union

from pymodbus.client import ModbusSerialClient as ModbusClient
import yaml

ROOT_DIR = Path(__file__).resolve().parent.parent
SUBDIV_MAP = {256: 0x00, 128: 128, 64: 64, 32: 32, 16: 16, 8: 8, 4: 4, 2: 2, 1: 1}
DIR_MAP = {0: "CW", 1: "CCW"}


class ZDTMotor:
    """单台 ZDT_X42S (Emm5.0) 闭环步进电机 Modbus-RTU 控制器。"""

    def __init__(self, client: ModbusClient, cfg: Dict, bus_lock: threading.RLock, init_hw: bool = True):
        self.client = client
        self.cfg = cfg
        self.lock = bus_lock
        self.slave = int(cfg["slave"])
        self.lead = float(cfg.get("lead", 360.0))
        self.subdivision = int(cfg.get("subdivision", 16))
        self.step_angle = float(cfg.get("step_angle", 1.8))
        self.pos_dir = cfg.get("pos_dir", "CCW")
        self.neg_dir = "CW" if self.pos_dir == "CCW" else "CCW"
        self.pulse_factor = (1.0 / self.lead) * self.subdivision * (360.0 / self.step_angle)
        self.speed_factor = 60.0 / self.lead  # deg/s -> RPM (resolution=1)
        self.current_pos = 0.0
        self.logger = logging.getLogger(f"ZDT[ID={self.slave}]")
        self._slave_kw = self._detect_slave_kw()

        if init_hw:
            self.configure()

    def _detect_slave_kw(self) -> str:
        try:
            params = inspect.signature(self.client.read_input_registers).parameters
            for key in ("device_id", "slave", "unit"):
                if key in params:
                    return key
        except (ValueError, TypeError):
            pass
        return "slave"

    def _call(self, fn, *args, retries: int = 3, **kwargs):
        last_err = None
        for attempt in range(retries):
            with self.lock:
                try:
                    time.sleep(0.02)
                    res = fn(*args, **kwargs)
                    if res is None or (hasattr(res, "isError") and res.isError()):
                        raise RuntimeError(f"Modbus error: {res}")
                    return res
                except Exception as exc:
                    last_err = exc
                    self.logger.warning(f"Attempt {attempt + 1}/{retries} failed: {exc}")
                    try:
                        self.client.close()
                        time.sleep(0.15)
                        self.client.connect()
                    except Exception:
                        pass
                    time.sleep(0.15)
        raise RuntimeError(f"[ID={self.slave}] Modbus failed after {retries} retries: {last_err}")

    def _read(self, addr: int, count: int) -> List[int]:
        return self._call(
            self.client.read_input_registers, address=addr, count=count, **{self._slave_kw: self.slave}
        ).registers

    def _write1(self, addr: int, val: int) -> None:
        self._call(self.client.write_register, address=addr, value=val, **{self._slave_kw: self.slave})

    def _write_many(self, addr: int, vals: List[int]) -> None:
        self._call(self.client.write_registers, address=addr, values=vals, **{self._slave_kw: self.slave})

    # ---- 基础配置与维护 ----
    def configure(self) -> None:
        """写入模式、转速单位、细分并使能电机。"""
        mode = int(self.cfg.get("mode", 2))
        self._write_many(0x46, [0x6901, mode << 8])                               # switch_mode
        self._write_many(0x4F, [0x7101, 0x0000])                                  # speed_unit = 1 RPM
        self._write_many(0x84, [0x8A01, SUBDIV_MAP[self.subdivision] << 8])       # subdivision
        self.enable(True)
        try:
            self.get_position()
        except Exception:
            self.current_pos = 0.0

    def enable(self, on: bool = True) -> None:
        self._write_many(0xF3, [0xAB00 + (1 if on else 0), 0x0000])

    def zero(self) -> None:
        """软清零当前坐标 (0x0A)。"""
        self._write1(0x0A, 0x0001)
        self.current_pos = 0.0

    def release_stall(self) -> None:
        """解除堵转保护 (0x0E) 并重新使能。"""
        self._write1(0x0E, 0x0001)
        self.enable(True)
        self.logger.info("Stall protection released.")

    def force_stop(self) -> None:
        """立即急停 (0xFE)。"""
        self._write_many(0xFE, [0x9800])
        self.logger.warning("Emergency stop sent.")

    def trigger_datum(self, mode: int = 0) -> None:
        """触发硬件回零 (0x9A, mode=0 单圈就近回零)。"""
        self._write_many(0x9A, [int(mode) << 8])

    def stop_datum(self) -> None:
        self._write_many(0x9C, [0x4800])

    # ---- 状态读取 ----
    def get_position(self) -> float:
        regs = self._read(0x36, 3)
        raw = (regs[1] << 16) + regs[2]
        deg = (raw / 65536.0) * self.lead
        if DIR_MAP.get(regs[0], "CW") != self.pos_dir:
            deg = -deg
        self.current_pos = deg
        return deg

    def get_flags(self) -> Dict[str, bool]:
        reg = self._read(0x3A, 1)[0] & 0xFF
        return {
            "enable": bool(reg & 0x01),
            "in_position": bool(reg & 0x02),
            "stall": bool(reg & 0x04),
            "stall_protect": bool(reg & 0x08),
        }

    def status(self) -> Dict:
        return {
            "slave": self.slave,
            "pos_deg": round(self.get_position(), 2),
            "voltage_v": round(self._read(0x24, 1)[0] / 1000.0, 2),
            "current_ma": self._read(0x27, 1)[0],
            "flags": self.get_flags(),
        }

    # ---- 运动控制 ----
    def _wait_done(self, wanted: float, timeout: float = 30.0) -> None:
        time.sleep(0.05)
        start = time.time()
        while time.time() - start < timeout:
            flags = self.get_flags()
            if flags["stall"] or flags["stall_protect"]:
                raise RuntimeError(f"[ID={self.slave}] 检测到堵转保护: {flags}")
            if flags["in_position"]:
                self.get_position()
                return
            time.sleep(0.05)
        raise TimeoutError(f"[ID={self.slave}] 运动超时 ({timeout:.1f}s), target={wanted:.1f}°")

    def move(self, deg: float, speed: float, acc: int = 20, absolute: bool = True, wait: bool = True) -> None:
        """位置模式运动 (0xFD)，deg 为用户角度，speed 为 deg/s。"""
        if absolute and abs(deg - self.current_pos) < 0.005 * self.lead:
            return
        if not absolute and abs(deg) < 0.05:
            return

        pulses = abs(int(round(deg * self.pulse_factor)))
        rpm = max(1, min(5000, int(round(abs(speed) * self.speed_factor))))
        acc_b = max(0, min(255, int(acc)))
        direction = self.pos_dir if deg >= 0 else self.neg_dir
        dir_b = 0 if direction == "CW" else 1
        mode_b = 1 if absolute else 0

        self._write_many(
            0xFD,
            [(dir_b << 8) + acc_b, rpm, (pulses >> 16) & 0xFFFF, pulses & 0xFFFF, mode_b << 8],
        )
        if wait:
            travel = abs(deg - self.current_pos) if absolute else abs(deg)
            target = deg if absolute else self.current_pos + deg
            self._wait_done(target, timeout=max(15.0, travel / max(abs(speed), 0.1) + 20.0))
        else:
            self.current_pos = deg if absolute else self.current_pos + deg

    def jog(self, speed: float, acc: int = 20) -> None:
        """速度模式连续运转 (0xF6)，speed 可正可负 (deg/s)。"""
        rpm = max(0, min(5000, int(round(abs(speed) * self.speed_factor))))
        direction = self.pos_dir if speed >= 0 else self.neg_dir
        dir_b = 0 if direction == "CW" else 1
        self._write_many(0xF6, [(dir_b << 8) + max(0, min(255, int(acc))), rpm, 0x0000])


class SushiDispenser:
    """双电机自动分液总控类：支持单测蠕动泵、独立展示转盘、或双电机联合分液。"""

    def __init__(
        self,
        config_path: Optional[Union[str, Path]] = None,
        port: Optional[str] = None,
        baudrate: Optional[int] = None,
    ):
        self.logger = logging.getLogger("SushiDispenser")
        cfg_file = Path(config_path) if config_path else ROOT_DIR / "config" / "config.yaml"
        with open(cfg_file, "r", encoding="utf-8") as f:
            self.cfg = yaml.safe_load(f)

        self.bus_cfg = dict(self.cfg["bus"])
        if port:
            self.bus_cfg["port"] = port
        if baudrate:
            self.bus_cfg["baudrate"] = int(baudrate)

        self.pump_cfg = self.cfg["pump"]
        self.disk_cfg = self.cfg["turntable"]
        self.lock = threading.RLock()
        self.client: Optional[ModbusClient] = None
        self.pump: Optional[ZDTMotor] = None
        self.turntable: Optional[ZDTMotor] = None
        self.current_well: Optional[int] = None

    # ---- 连接管理 ----
    def connect(self, pump: bool = True, turntable: bool = True, init_hw: bool = True) -> "SushiDispenser":
        if self.client is not None:
            return self
        cli = ModbusClient(
            port=self.bus_cfg["port"],
            baudrate=int(self.bus_cfg["baudrate"]),
            timeout=float(self.bus_cfg.get("timeout", 0.2)),
            bytesize=8,
            parity="N",
            stopbits=1,
        )
        if not cli.connect():
            raise ConnectionError(f"无法打开串口 {self.bus_cfg['port']}，请检查 USB-RS485 连接。")
        self.client = cli
        try:
            if pump:
                self.pump = ZDTMotor(cli, self.pump_cfg, self.lock, init_hw=init_hw)
            if turntable:
                self.turntable = ZDTMotor(cli, self.disk_cfg, self.lock, init_hw=init_hw)
        except Exception:
            self.close()
            raise
        self.logger.info(
            f"已连接 {self.bus_cfg['port']} @ {self.bus_cfg['baudrate']} "
            f"(pump={'ON' if self.pump else 'OFF'}, turntable={'ON' if self.turntable else 'OFF'})"
        )
        return self

    def close(self) -> None:
        if self.client is not None:
            try:
                self.client.close()
            finally:
                self.client = self.pump = self.turntable = None

    def __enter__(self) -> "SushiDispenser":
        return self.connect()

    def __exit__(self, *args) -> None:
        self.close()

    # ---- 坐标与安全校验 ----
    def well_to_angle(self, well: int) -> float:
        n = int(self.disk_cfg["num_wells"])
        if not (1 <= int(well) <= n):
            raise ValueError(f"孔号 {well} 超出范围 (1~{n})")
        return float(self.disk_cfg.get("offset", 0.0)) + (int(well) - 1) * float(self.disk_cfg["delta_theta"])

    def validate_volume(self, volume_ml: float) -> float:
        v = float(volume_ml)
        limit = float(self.pump_cfg.get("max_vial_ml", 3.0))
        if v < 0 or v > limit:
            raise ValueError(f"体积 {v:.2f} mL 超出安全范围 (0 ~ {limit:.2f} mL)")
        return v

    # ---- 基础动作 ----
    def set_zero(self) -> None:
        if self.turntable:
            self.turntable.zero()
            self.current_well = int(self.disk_cfg.get("rinse_well", 1))
        if self.pump:
            self.pump.zero()

    def move_to_well(self, well: int, settle: bool = True) -> float:
        if self.turntable is None:
            raise RuntimeError("转盘未连接 (turntable=False)")
        angle = self.well_to_angle(well)
        self.logger.info(f"转盘 -> #{well:02d} 孔 ({angle:.1f}°)")
        self.turntable.move(angle, speed=float(self.disk_cfg["speed"]), acc=int(self.disk_cfg["acc"]), absolute=True)
        self.current_well = int(well)
        if settle and float(self.disk_cfg.get("settle_wait_sec", 0.5)) > 0:
            time.sleep(float(self.disk_cfg["settle_wait_sec"]))
        return angle

    def preflush(self, volume_ml: Optional[float] = None) -> None:
        if self.pump is None:
            raise RuntimeError("蠕动泵未连接 (pump=False)")
        vol = float(self.pump_cfg["preflush_ml"] if volume_ml is None else volume_ml)
        deg = 360.0 * float(self.pump_cfg["revs_per_ml"]) * vol
        self.logger.info(f"蠕动泵预充/排空 {vol:.2f} mL...")
        self.pump.move(deg, speed=float(self.pump_cfg["preflush_speed"]), acc=int(self.pump_cfg["acc"]), absolute=False)

    def dispense(self, volume_ml: float, suck_back: bool = True, wait_drip: bool = True) -> None:
        if self.pump is None:
            raise RuntimeError("蠕动泵未连接 (pump=False)")
        vol = self.validate_volume(volume_ml)
        if vol == 0:
            return
        revs = float(self.pump_cfg["revs_per_ml"])
        spd = float(self.pump_cfg["speed"])
        acc = int(self.pump_cfg["acc"])
        self.logger.info(f"滴液 {vol:.2f} mL...")
        self.pump.move(360.0 * revs * vol, speed=spd, acc=acc, absolute=False)
        sb = float(self.pump_cfg.get("suck_back_ml", 0.1)) if suck_back else 0.0
        if sb > 0:
            self.pump.move(-360.0 * revs * sb, speed=spd, acc=acc, absolute=False)
        if wait_drip and float(self.pump_cfg.get("drip_wait_sec", 1.0)) > 0:
            time.sleep(float(self.pump_cfg["drip_wait_sec"]))

    # ---- 独立转盘演示 ----
    def demo_turntable(
        self,
        init_hold: float = 2.0,
        rinse_wait: float = 5.0,
        dispense_wait: float = 4.0,
        dry_run: bool = False,
    ) -> None:
        """转盘独立演示：回零 -> 1号润洗孔停留 -> 2~10号逐孔停留(模拟注液) -> 回1号孔。"""
        rinse_well = int(self.disk_cfg.get("rinse_well", 1))
        sample_wells = [w for w in range(1, int(self.disk_cfg["num_wells"]) + 1) if w != rinse_well]

        self.logger.info(f"[初始化] 回零并停顿 {init_hold:.1f}s...")
        if not dry_run:
            self.set_zero()
            time.sleep(init_hold)

        self.logger.info(f"[润洗孔] 对准 #{rinse_well:02d} ({self.well_to_angle(rinse_well):.1f}°), 停留 {rinse_wait:.1f}s")
        if not dry_run:
            self.move_to_well(rinse_well)
            time.sleep(rinse_wait)

        for i, w in enumerate(sample_wells, 1):
            self.logger.info(f"[模拟注液 {i:02d}/{len(sample_wells):02d}] #{w:02d} ({self.well_to_angle(w):5.1f}°), 停留 {dispense_wait:.1f}s")
            if not dry_run:
                self.move_to_well(w)
                time.sleep(dispense_wait)

        self.logger.info(f"[收尾] 返回润洗孔 #{rinse_well:02d}")
        if not dry_run:
            self.move_to_well(rinse_well)

    # ---- CSV 批量分液 ----
    def run_task_csv(
        self,
        csv_path: Optional[Union[str, Path]] = None,
        preflush: bool = False,
        dry_run: bool = False,
    ) -> List[Dict]:
        csv_file = Path(csv_path) if csv_path else ROOT_DIR / "task.csv"
        tasks: List[Dict] = []
        with open(csv_file, "r", encoding="utf-8-sig", newline="") as f:
            for idx, row in enumerate(csv.DictReader(f), 1):
                if not row or not str(row.get("well", "")).strip():
                    continue
                w = int(row["well"])
                v = self.validate_volume(float(row["volume_ml"]))
                wait = float(row["wait_sec"]) if row.get("wait_sec") not in (None, "") else 0.0
                tasks.append({"step": idx, "well": w, "angle": self.well_to_angle(w), "volume_ml": v, "wait_sec": wait})

        if dry_run:
            for t in tasks:
                self.logger.info(f"[DRY-RUN] #{t['well']:02d} ({t['angle']:5.1f}°) -> {t['volume_ml']:.2f} mL")
            return tasks

        rinse_well = int(self.disk_cfg.get("rinse_well", 1))
        if preflush:
            self.move_to_well(rinse_well)
            self.preflush()

        for t in tasks:
            self.move_to_well(t["well"])
            self.dispense(t["volume_ml"])
            if t["wait_sec"] > 0:
                time.sleep(t["wait_sec"])
        self.move_to_well(rinse_well)
        return tasks

    def status(self) -> Dict:
        return {
            "bus": self.bus_cfg,
            "current_well": self.current_well,
            "pump": self.pump.status() if self.pump else None,
            "turntable": self.turntable.status() if self.turntable else None,
        }

    def emergency_stop(self) -> None:
        if self.pump:
            self.pump.force_stop()
        if self.turntable:
            self.turntable.force_stop()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s", datefmt="%H:%M:%S")
    ap = argparse.ArgumentParser(description="cc牌回转寿司(3店) 双电机分液控制")
    ap.add_argument("--task", default=None, help="分液任务 CSV (默认: sushi/task.csv)")
    ap.add_argument("--port", default=None, help="临时覆盖串口号，例如 COM10")
    ap.add_argument("--preflush", action="store_true", help="分液前在润洗孔预充管路")
    ap.add_argument("--demo-turntable", action="store_true", help="仅运行 10 孔转盘独立演示")
    ap.add_argument("--dry-run", action="store_true", help="干跑模式，不连接电机")
    args = ap.parse_args()

    bot = SushiDispenser(port=args.port)
    if args.dry_run:
        bot.demo_turntable(dry_run=True) if args.demo_turntable else bot.run_task_csv(args.task, dry_run=True)
        return

    bot.connect(pump=not args.demo_turntable, turntable=True)
    try:
        if args.demo_turntable:
            bot.demo_turntable()
        else:
            bot.set_zero()
            bot.run_task_csv(args.task, preflush=args.preflush)
    except KeyboardInterrupt:
        bot.emergency_stop()
    finally:
        bot.close()


if __name__ == "__main__":
    main()
