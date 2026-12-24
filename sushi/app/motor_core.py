"""
Zero-dependency ZDT_X42S (Emm5.0) Modbus-RTU core for standalone Windows EXEs.
- Pure-Python CRC16-Modbus + Win32 ctypes serial (or pyserial if present)
- Built-in COM port scanner via Windows Registry (winreg)
- Built-in offline simulator mode (simulate=True) for testing UI without hardware
- Compatible with sushi/config/config.yaml & sushi/task.csv
"""

import csv
import ctypes
from ctypes import wintypes
from pathlib import Path
import struct
import sys
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple
import winreg

SUBDIV_MAP = {256: 0x00, 128: 128, 64: 64, 32: 32, 16: 16, 8: 8, 4: 4, 2: 2, 1: 1}
DIR_MAP = {0: "CW", 1: "CCW"}


def get_app_root() -> Path:
    """Resolve project root both in source mode and PyInstaller frozen EXE mode."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        for cand in (exe_dir, exe_dir.parent, exe_dir / "sushi"):
            if (cand / "config" / "config.yaml").exists():
                return cand
        return exe_dir
    return Path(__file__).resolve().parent.parent


def default_config() -> Dict:
    return {
        "bus": {"port": "COM10", "baudrate": 115200, "timeout": 0.25},
        "pump": {
            "slave": 1, "mode": 2, "lead": 360.0, "subdivision": 16, "step_angle": 1.8,
            "pos_dir": "CCW", "revs_per_ml": 19.2409, "speed": 720.0, "preflush_speed": 1080.0,
            "acc": 30, "preflush_ml": 2.0, "suck_back_ml": 0.1, "drip_wait_sec": 1.0, "max_vial_ml": 3.0,
        },
        "turntable": {
            "slave": 2, "mode": 2, "lead": 36.0, "subdivision": 16, "step_angle": 1.8,
            "pos_dir": "CCW", "num_wells": 12, "rinse_well": 1, "offset": 0.0,
            "delta_theta": 30.0, "speed": 30.0, "acc": 20, "settle_wait_sec": 0.5,
        },
    }


def _parse_scalar(val: str):
    val = val.split("#", 1)[0].strip()
    if val in ("true", "True"):
        return True
    if val in ("false", "False"):
        return False
    if val in ("null", "None", ""):
        return None
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        pass
    return val.strip("\"'")


def load_config_yaml(path: Path) -> Dict:
    cfg = default_config()
    if not path.exists():
        return cfg
    parsed: Dict = {}
    stack = [(-1, parsed)]
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        key, _, rest = line.strip().partition(":")
        while stack and indent <= stack[-1][0]:
            stack.pop()
        if rest.strip() == "":
            child: Dict = {}
            stack[-1][1][key.strip()] = child
            stack.append((indent, child))
        else:
            stack[-1][1][key.strip()] = _parse_scalar(rest)
    for sec in ("bus", "pump", "turntable"):
        if isinstance(parsed.get(sec), dict):
            cfg[sec].update(parsed[sec])
    return cfg


def save_config_yaml(path: Path, cfg: Dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# 环序滴注台(回转寿司) 统一配置文件",
        "bus:",
        f"  port: {cfg['bus']['port']}",
        f"  baudrate: {int(cfg['bus']['baudrate'])}",
        f"  timeout: {float(cfg['bus'].get('timeout', 0.25))}",
        "",
        "pump:",
    ]
    for k, v in cfg["pump"].items():
        lines.append(f"  {k}: {v}")
    lines += ["", "turntable:"]
    for k, v in cfg["turntable"].items():
        lines.append(f"  {k}: {v}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def list_com_ports() -> List[str]:
    """Enumerate Windows COM ports via registry (zero third-party deps)."""
    ports: List[str] = []
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM")
        i = 0
        while True:
            try:
                _, val, _ = winreg.EnumValue(key, i)
                ports.append(str(val))
                i += 1
            except OSError:
                break
        winreg.CloseKey(key)
    except OSError:
        pass
    ports.sort(key=lambda s: int(s[3:]) if s.upper().startswith("COM") and s[3:].isdigit() else 999)
    return ports


# ==============================================================================
# Native Win32 Serial Port (ctypes, works on all Windows 10/11 without pyserial)
# ==============================================================================
class _DCB(ctypes.Structure):
    _fields_ = [
        ("DCBlength", wintypes.DWORD),
        ("BaudRate", wintypes.DWORD),
        ("fFlags", wintypes.DWORD),
        ("wReserved", wintypes.WORD),
        ("XonLim", wintypes.WORD),
        ("XoffLim", wintypes.WORD),
        ("ByteSize", ctypes.c_ubyte),
        ("Parity", ctypes.c_ubyte),
        ("StopBits", ctypes.c_ubyte),
        ("XonChar", ctypes.c_char),
        ("XoffChar", ctypes.c_char),
        ("ErrorChar", ctypes.c_char),
        ("EofChar", ctypes.c_char),
        ("EvtChar", ctypes.c_char),
        ("wReserved1", wintypes.WORD),
    ]


class _COMMTIMEOUTS(ctypes.Structure):
    _fields_ = [
        ("ReadIntervalTimeout", wintypes.DWORD),
        ("ReadTotalTimeoutMultiplier", wintypes.DWORD),
        ("ReadTotalTimeoutConstant", wintypes.DWORD),
        ("WriteTotalTimeoutMultiplier", wintypes.DWORD),
        ("WriteTotalTimeoutConstant", wintypes.DWORD),
    ]


class Win32Serial:
    """Lightweight Win32 serial port wrapper (8N1, RS485 half-duplex ready)."""

    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    OPEN_EXISTING = 3
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    PURGE_RXCLEAR = 0x0008
    PURGE_TXCLEAR = 0x0004

    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 0.25):
        self.port = port
        self.baudrate = int(baudrate)
        self.timeout = float(timeout)
        self.handle = None
        self._k32 = ctypes.windll.kernel32
        self.open()

    def open(self) -> None:
        dev = f"\\\\.\\{self.port}"
        h = self._k32.CreateFileW(dev, self.GENERIC_READ | self.GENERIC_WRITE, 0, None, self.OPEN_EXISTING, 0, None)
        if h == self.INVALID_HANDLE_VALUE or h == 0:
            err = ctypes.GetLastError()
            raise ConnectionError(f"无法打开串口 {self.port} (Win32 错误码 {err})，请检查占用或插拔 USB-RS485。")
        self.handle = h
        dcb = _DCB()
        dcb.DCBlength = ctypes.sizeof(_DCB)
        self._k32.GetCommState(h, ctypes.byref(dcb))
        dcb.BaudRate = self.baudrate
        dcb.ByteSize = 8
        dcb.Parity = 0      # NOPARITY
        dcb.StopBits = 0    # ONESTOPBIT
        dcb.fFlags = 0x0001 # fBinary=1, no flow control
        if not self._k32.SetCommState(h, ctypes.byref(dcb)):
            self.close()
            raise ConnectionError(f"串口 {self.port} 波特率 {self.baudrate} 配置失败。")
        ms = max(50, int(self.timeout * 1000))
        to = _COMMTIMEOUTS(20, 5, ms, 5, ms)
        self._k32.SetCommTimeouts(h, ctypes.byref(to))
        self.flush()

    def flush(self) -> None:
        if self.handle:
            self._k32.PurgeComm(self.handle, self.PURGE_RXCLEAR | self.PURGE_TXCLEAR)

    def write(self, data: bytes) -> int:
        if not self.handle:
            raise ConnectionError("串口未打开")
        written = wintypes.DWORD(0)
        ok = self._k32.WriteFile(self.handle, data, len(data), ctypes.byref(written), None)
        if not ok:
            raise IOError(f"串口写入失败 (错误码 {ctypes.GetLastError()})")
        return written.value

    def read(self, size: int) -> bytes:
        if not self.handle or size <= 0:
            return b""
        buf = ctypes.create_string_buffer(size)
        got = wintypes.DWORD(0)
        ok = self._k32.ReadFile(self.handle, buf, size, ctypes.byref(got), None)
        if not ok:
            raise IOError(f"串口读取失败 (错误码 {ctypes.GetLastError()})")
        return buf.raw[: got.value]

    def close(self) -> None:
        if self.handle:
            self._k32.CloseHandle(self.handle)
            self.handle = None


# ==============================================================================
# Pure-Python Modbus-RTU Client (FC 0x04 / 0x06 / 0x10) + Simulator
# ==============================================================================
def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc >> 1) ^ 0xA001) if (crc & 1) else (crc >> 1)
    return crc & 0xFFFF


class ModbusRTUBus:
    """Thread-safe Modbus-RTU master with raw HEX logging & optional simulation."""

    def __init__(
        self,
        port: str,
        baudrate: int = 115200,
        timeout: float = 0.25,
        simulate: bool = False,
        on_log: Optional[Callable[[str], None]] = None,
    ):
        self.port = port
        self.baudrate = int(baudrate)
        self.timeout = float(timeout)
        self.simulate = simulate
        self.on_log = on_log
        self.lock = threading.RLock()
        self.ser: Optional[Win32Serial] = None
        # Simulated motor register state {slave: {"dir": 1, "raw": 0, "enable": True, "stall": False}}
        self._sim: Dict[int, Dict] = {
            1: {"dir": 1, "raw": 0, "enable": True, "stall": False},
            2: {"dir": 1, "raw": 0, "enable": True, "stall": False},
        }
        if not simulate:
            self.ser = Win32Serial(port, baudrate, timeout)

    def _emit(self, msg: str) -> None:
        if self.on_log:
            self.on_log(msg)

    def close(self) -> None:
        with self.lock:
            if self.ser:
                self.ser.close()
                self.ser = None

    def _transact(self, frame_wo_crc: bytes, resp_len: int, retries: int = 3) -> bytes:
        crc = crc16_modbus(frame_wo_crc)
        tx = frame_wo_crc + struct.pack("<H", crc)
        last_err: Optional[Exception] = None
        for attempt in range(1, retries + 1):
            time.sleep(0.025 if attempt == 1 else 0.12)
            self._emit(f"TX: {tx.hex(' ').upper()}")
            with self.lock:
                if self.ser is None:
                    raise ConnectionError("串口已关闭")
                self.ser.flush()
                self.ser.write(tx)
                time.sleep(0.015)
                rx = self.ser.read(resp_len)
            self._emit(f"RX: {rx.hex(' ').upper() if rx else '<TIMEOUT>'}")
            try:
                if len(rx) < 5:
                    raise TimeoutError(f"串口无应答 (期望 {resp_len} 字节, 收到 {len(rx)} 字节)")
                if rx[1] & 0x80:
                    raise RuntimeError(f"Modbus 异常码: 0x{rx[2]:02X}")
                got_crc = struct.unpack("<H", rx[-2:])[0]
                calc_crc = crc16_modbus(rx[:-2])
                if got_crc != calc_crc:
                    raise RuntimeError(f"CRC 校验失败 (收到 0x{got_crc:04X}, 期望 0x{calc_crc:04X})")
                return rx
            except Exception as exc:
                last_err = exc
                if attempt < retries:
                    self._emit(f"[重试 {attempt}/{retries - 1}] {exc}")
        assert last_err is not None
        raise last_err

    def read_input_registers(self, slave: int, addr: int, count: int) -> List[int]:
        if self.simulate:
            st = self._sim.setdefault(slave, {"dir": 1, "raw": 0, "enable": True, "stall": False})
            if addr == 0x24:
                return [24100]
            if addr == 0x27:
                return [820 if st["enable"] else 0]
            if addr == 0x3A:
                bits = (0x01 if st["enable"] else 0) | 0x02 | (0x0C if st["stall"] else 0)
                return [bits]
            if addr in (0x33, 0x36):
                r = st["raw"]
                return [st["dir"], (r >> 16) & 0xFFFF, r & 0xFFFF]
            return [0] * count

        req = struct.pack(">BBHH", slave, 0x04, addr, count)
        rx = self._transact(req, 5 + 2 * count)
        return list(struct.unpack(f">{count}H", rx[3 : 3 + 2 * count]))

    def write_register(self, slave: int, addr: int, value: int) -> None:
        if self.simulate:
            st = self._sim.setdefault(slave, {"dir": 1, "raw": 0, "enable": True, "stall": False})
            if addr == 0x0A:
                st["dir"], st["raw"] = 1, 0
            elif addr == 0x0E:
                st["stall"] = False
            self._emit(f"[SIM ID={slave}] FC06 addr=0x{addr:02X} val=0x{value:04X}")
            return
        req = struct.pack(">BBHH", slave, 0x06, addr, value & 0xFFFF)
        self._transact(req, 8)

    def write_registers(self, slave: int, addr: int, values: List[int]) -> None:
        if self.simulate:
            st = self._sim.setdefault(slave, {"dir": 1, "raw": 0, "enable": True, "stall": False})
            if addr == 0xF3:
                st["enable"] = bool(values[0] & 0x01)
            elif addr == 0xFD:
                d = (values[0] >> 8) & 0xFF
                pulses = (values[2] << 16) | values[3]
                raw = int(round(pulses * 65536 / 3200))
                if (values[4] >> 8) == 1:
                    st["dir"], st["raw"] = d, raw
                else:
                    cur = st["raw"] if st["dir"] == 1 else -st["raw"]
                    nxt = cur + (raw if d == 1 else -raw)
                    st["dir"], st["raw"] = (1 if nxt >= 0 else 0), abs(nxt)
            self._emit(f"[SIM ID={slave}] FC10 addr=0x{addr:02X} vals={[hex(v) for v in values]}")
            return
        n = len(values)
        req = struct.pack(f">BBHHB{n}H", slave, 0x10, addr, n, n * 2, *[v & 0xFFFF for v in values])
        self._transact(req, 8)


class ZDTMotor:
    """High-level ZDT_X42S Emm5.0 motor controller over ModbusRTUBus."""

    def __init__(self, bus: ModbusRTUBus, cfg: Dict, init_hw: bool = True):
        self.bus = bus
        self.cfg = cfg
        self.slave = int(cfg["slave"])
        self.lead = float(cfg.get("lead", 360.0))
        self.subdivision = int(cfg.get("subdivision", 16))
        self.step_angle = float(cfg.get("step_angle", 1.8))
        self.pos_dir = cfg.get("pos_dir", "CCW")
        self.neg_dir = "CW" if self.pos_dir == "CCW" else "CCW"
        self.pulse_factor = (1.0 / self.lead) * self.subdivision * (360.0 / self.step_angle)
        self.speed_factor = 60.0 / self.lead
        self.current_pos = 0.0
        if init_hw:
            self.configure()

    def configure(self) -> None:
        mode = int(self.cfg.get("mode", 2))
        self.bus.write_registers(self.slave, 0x46, [0x6901, mode << 8])
        if not self.bus.simulate:
            time.sleep(0.06)
        self.bus.write_registers(self.slave, 0x4F, [0x7101, 0x0000])
        if not self.bus.simulate:
            time.sleep(0.06)
        self.bus.write_registers(self.slave, 0x84, [0x8A01, SUBDIV_MAP.get(self.subdivision, 16) << 8])
        if not self.bus.simulate:
            time.sleep(0.06)
        self.enable(True)
        try:
            self.get_position()
        except Exception:
            self.current_pos = 0.0

    def enable(self, on: bool = True) -> None:
        self.bus.write_registers(self.slave, 0xF3, [0xAB00 + (1 if on else 0), 0x0000])

    def zero(self) -> None:
        self.bus.write_register(self.slave, 0x0A, 0x0001)
        self.current_pos = 0.0

    def release_stall(self) -> None:
        self.bus.write_register(self.slave, 0x0E, 0x0001)
        self.enable(True)

    def force_stop(self) -> None:
        self.bus.write_registers(self.slave, 0xFE, [0x9800])

    def trigger_datum(self, mode: int = 0) -> None:
        self.bus.write_registers(self.slave, 0x9A, [int(mode) << 8])

    def modify_id(self, new_id: int) -> None:
        if not (1 <= int(new_id) <= 247):
            raise ValueError("Modbus ID 必须在 1~247 之间")
        self.bus.write_registers(self.slave, 0xAE, [0x4B01, int(new_id) << 8])

    def get_position(self) -> float:
        regs = self.bus.read_input_registers(self.slave, 0x36, 3)
        deg = (((regs[1] << 16) + regs[2]) / 65536.0) * self.lead
        if DIR_MAP.get(regs[0], "CW") != self.pos_dir:
            deg = -deg
        self.current_pos = deg
        return deg

    def get_flags(self) -> Dict[str, bool]:
        reg = self.bus.read_input_registers(self.slave, 0x3A, 1)[0] & 0xFF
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
            "voltage_v": round(self.bus.read_input_registers(self.slave, 0x24, 1)[0] / 1000.0, 2),
            "current_ma": self.bus.read_input_registers(self.slave, 0x27, 1)[0],
            "flags": self.get_flags(),
        }

    def move(self, deg: float, speed: float, acc: int = 20, absolute: bool = True, wait: bool = True, stop_evt: Optional[threading.Event] = None) -> None:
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
        self.bus.write_registers(
            self.slave, 0xFD, [(dir_b << 8) + acc_b, rpm, (pulses >> 16) & 0xFFFF, pulses & 0xFFFF, mode_b << 8]
        )
        if not wait:
            self.current_pos = deg if absolute else self.current_pos + deg
            return

        travel = abs(deg - self.current_pos) if absolute else abs(deg)
        if self.bus.simulate:
            sim_t = min(1.8, max(0.15, travel / max(abs(speed), 1.0) * 0.35))
            end = time.time() + sim_t
            while time.time() < end:
                if stop_evt and stop_evt.is_set():
                    self.force_stop()
                    raise InterruptedError("任务已手动停止")
                time.sleep(0.05)
            self.get_position()
            return

        time.sleep(0.05)
        timeout = max(15.0, travel / max(abs(speed), 0.1) + 20.0)
        start = time.time()
        while time.time() - start < timeout:
            if stop_evt and stop_evt.is_set():
                self.force_stop()
                raise InterruptedError("任务已手动停止")
            flags = self.get_flags()
            if flags["stall"] or flags["stall_protect"]:
                raise RuntimeError(f"[ID={self.slave}] 检测到堵转保护！请检查阻力并解除堵转。")
            if flags["in_position"]:
                self.get_position()
                return
            time.sleep(0.05)
        raise TimeoutError(f"[ID={self.slave}] 运动超时 ({timeout:.1f}s)")

    def jog(self, speed: float, acc: int = 20) -> None:
        rpm = max(0, min(5000, int(round(abs(speed) * self.speed_factor))))
        direction = self.pos_dir if speed >= 0 else self.neg_dir
        dir_b = 0 if direction == "CW" else 1
        self.bus.write_registers(self.slave, 0xF6, [(dir_b << 8) + max(0, min(255, int(acc))), rpm, 0x0000])


class SushiAppController:
    """Thread-safe controller backing both Lite and Pro desktop EXEs."""

    def __init__(self, on_log: Optional[Callable[[str], None]] = None):
        self.root = get_app_root()
        self.cfg_path = self.root / "config" / "config.yaml"
        self.task_path = self.root / "task.csv"
        self.cfg = load_config_yaml(self.cfg_path)
        self.on_log = on_log
        self.bus: Optional[ModbusRTUBus] = None
        self.pump: Optional[ZDTMotor] = None
        self.turntable: Optional[ZDTMotor] = None
        self.current_well = int(self.cfg["turntable"].get("rinse_well", 1))
        self.stop_evt = threading.Event()

    def log(self, msg: str) -> None:
        ts = time.strftime("%H:%M:%S")
        if self.on_log:
            self.on_log(f"[{ts}] {msg}")

    @property
    def connected(self) -> bool:
        return self.bus is not None

    def connect(self, port: str, baudrate: int, use_pump: bool = True, use_turntable: bool = True, simulate: bool = False) -> None:
        self.disconnect()
        self.cfg["bus"]["port"] = port
        self.cfg["bus"]["baudrate"] = int(baudrate)
        self.bus = ModbusRTUBus(
            port=port,
            baudrate=int(baudrate),
            timeout=float(self.cfg["bus"].get("timeout", 0.25)),
            simulate=simulate,
            on_log=self.log,
        )
        try:
            if use_pump:
                self.pump = ZDTMotor(self.bus, self.cfg["pump"], init_hw=True)
            if use_turntable:
                self.turntable = ZDTMotor(self.bus, self.cfg["turntable"], init_hw=True)
        except Exception:
            self.disconnect()
            raise
        tag = "模拟模式" if simulate else f"{port} @ {baudrate}"
        self.log(f"连接成功 ({tag}) | 蠕动泵={'ON' if self.pump else 'OFF'} | 转盘={'ON' if self.turntable else 'OFF'}")

    def disconnect(self) -> None:
        if self.bus:
            self.bus.close()
            self.bus = self.pump = self.turntable = None
            self.log("已断开串口连接。")

    def save_config(self) -> None:
        save_config_yaml(self.cfg_path, self.cfg)
        self.log(f"配置已保存到 {self.cfg_path}")

    def well_to_angle(self, well: int) -> float:
        n = int(self.cfg["turntable"]["num_wells"])
        if not (1 <= int(well) <= n):
            raise ValueError(f"孔号 {well} 超出范围 (1~{n})")
        return float(self.cfg["turntable"].get("offset", 0.0)) + (int(well) - 1) * float(self.cfg["turntable"]["delta_theta"])

    def validate_volume(self, vol: float) -> float:
        v = float(vol)
        cap = float(self.cfg["pump"].get("max_vial_ml", 3.0))
        if v < 0 or v > cap:
            raise ValueError(f"滴液体积 {v:.2f} mL 超出安全范围 (0 ~ {cap:.2f} mL)")
        return v

    def set_zero(self) -> None:
        if self.turntable:
            self.turntable.zero()
            self.current_well = int(self.cfg["turntable"].get("rinse_well", 1))
        if self.pump:
            self.pump.zero()
        self.log("双电机坐标已软清零 (当前为 1 号润洗孔 0.0°)。")

    def move_to_well(self, well: int, settle: bool = True) -> float:
        if not self.turntable:
            raise RuntimeError("转盘 (ID=2) 未连接")
        angle = self.well_to_angle(well)
        self.log(f"转盘 -> #{well:02d} 孔 ({angle:.1f}°)")
        self.turntable.move(
            angle,
            speed=float(self.cfg["turntable"]["speed"]),
            acc=int(self.cfg["turntable"]["acc"]),
            absolute=True,
            wait=True,
            stop_evt=self.stop_evt,
        )
        self.current_well = int(well)
        if settle:
            self._sleep(float(self.cfg["turntable"].get("settle_wait_sec", 0.5)))
        return angle

    def preflush(self, volume_ml: Optional[float] = None) -> None:
        if not self.pump:
            raise RuntimeError("蠕动泵 (ID=1) 未连接")
        vol = float(self.cfg["pump"]["preflush_ml"] if volume_ml is None else volume_ml)
        deg = 360.0 * float(self.cfg["pump"]["revs_per_ml"]) * vol
        self.log(f"蠕动泵预充/排空 {vol:.2f} mL...")
        self.pump.move(
            deg,
            speed=float(self.cfg["pump"]["preflush_speed"]),
            acc=int(self.cfg["pump"]["acc"]),
            absolute=False,
            wait=True,
            stop_evt=self.stop_evt,
        )

    def dispense(self, volume_ml: float, suck_back: bool = True, wait_drip: bool = True) -> None:
        if not self.pump:
            raise RuntimeError("蠕动泵 (ID=1) 未连接")
        vol = self.validate_volume(volume_ml)
        if vol == 0:
            return
        revs = float(self.cfg["pump"]["revs_per_ml"])
        spd = float(self.cfg["pump"]["speed"])
        acc = int(self.cfg["pump"]["acc"])
        self.log(f"定量滴液 {vol:.2f} mL...")
        self.pump.move(360.0 * revs * vol, speed=spd, acc=acc, absolute=False, wait=True, stop_evt=self.stop_evt)
        sb = float(self.cfg["pump"].get("suck_back_ml", 0.1)) if suck_back else 0.0
        if sb > 0:
            self.pump.move(-360.0 * revs * sb, speed=spd, acc=acc, absolute=False, wait=True, stop_evt=self.stop_evt)
        if wait_drip:
            self._sleep(float(self.cfg["pump"].get("drip_wait_sec", 1.0)))

    def emergency_stop(self) -> None:
        self.stop_evt.set()
        if self.pump:
            try:
                self.pump.force_stop()
            except Exception:
                pass
        if self.turntable:
            try:
                self.turntable.force_stop()
            except Exception:
                pass
        self.log("!!! 已发送紧急急停指令 (ID=1 & ID=2) !!!")

    def release_all_stalls(self) -> None:
        if self.pump:
            self.pump.release_stall()
        if self.turntable:
            self.turntable.release_stall()
        self.log("已解除所有已连接电机的堵转保护。")

    def _sleep(self, sec: float) -> None:
        if sec <= 0:
            return
        end = time.time() + sec
        while time.time() < end:
            if self.stop_evt.is_set():
                raise InterruptedError("任务已手动停止")
            time.sleep(0.05)

    def load_tasks(self, path: Optional[Path] = None) -> List[Dict]:
        p = Path(path) if path else self.task_path
        if not p.exists():
            return [{"well": w, "volume_ml": round(0.5 + (w - 2) * 0.25, 2), "wait_sec": 0.5} for w in range(2, 11)]
        rows = []
        with open(p, "r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if not r or not str(r.get("well", "")).strip():
                    continue
                rows.append({
                    "well": int(r["well"]),
                    "volume_ml": float(r["volume_ml"]),
                    "wait_sec": float(r["wait_sec"]) if r.get("wait_sec") not in (None, "") else 0.0,
                })
        return rows

    def save_tasks(self, rows: List[Dict], path: Optional[Path] = None) -> None:
        p = Path(path) if path else self.task_path
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["well", "volume_ml", "wait_sec"])
            w.writeheader()
            for r in rows:
                w.writerow(r)
        self.log(f"任务表已保存至 {p}")
