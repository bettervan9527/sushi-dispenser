/**
 * Web Serial API + Pure JS Modbus-RTU (CRC16) driver for ZDT_X42S (Emm5.0)
 * Works over HTTPS (Vercel / *.vagano.cn) and localhost in Chrome / Edge.
 * Includes built-in offline simulator for hardware-free demos & mobile browsers.
 */

const SUBDIV_MAP = { 256: 0x00, 128: 128, 64: 64, 32: 32, 16: 16, 8: 8, 4: 4, 2: 2, 1: 1 };
const DIR_MAP = { 0: 'CW', 1: 'CCW' };

export function crc16Modbus(bytes) {
  let crc = 0xffff;
  for (let i = 0; i < bytes.length; i++) {
    crc ^= bytes[i];
    for (let b = 0; b < 8; b++) {
      crc = (crc & 1) ? ((crc >>> 1) ^ 0xa001) : (crc >>> 1);
    }
  }
  return crc & 0xffff;
}

export function hexStr(u8) {
  return Array.from(u8).map(b => b.toString(16).padStart(2, '0').toUpperCase()).join(' ');
}

export const sleep = (ms) => new Promise(r => setTimeout(r, ms));

export class WebModbusBus {
  constructor(onLog = () => {}) {
    this.onLog = onLog;
    this.port = null;
    this.reader = null;
    this.writer = null;
    this.simulate = false;
    this.connected = false;
    this._busy = Promise.resolve();
    this._rxQueue = [];
    this._rxWaiters = [];
    this._readLoopPromise = null;
    this._sim = {
      1: { dir: 1, raw: 0, enable: true, stall: false },
      2: { dir: 1, raw: 0, enable: true, stall: false },
    };
  }

  static isSupported() {
    return typeof navigator !== 'undefined' && 'serial' in navigator;
  }

  async connect({ baudrate = 115200, simulate = false } = {}) {
    await this.disconnect();
    this.simulate = simulate;
    if (simulate) {
      this.connected = true;
      this.onLog(`[SIM] 已启动离线模拟模式 (${baudrate} bps)`);
      return;
    }
    if (!WebModbusBus.isSupported()) {
      throw new Error('当前浏览器不支持 Web Serial API，请使用桌面版 Chrome / Edge（HTTPS 或 localhost），或勾选「模拟演示」。');
    }
    const port = await navigator.serial.requestPort();
    await port.open({ baudRate: Number(baudrate), dataBits: 8, stopBits: 1, parity: 'none' });
    this.port = port;
    this.writer = port.writable.getWriter();
    this.reader = port.readable.getReader();
    this._rxQueue = [];
    this._rxWaiters = [];
    this.connected = true;
    this._readLoopPromise = this._startReadLoop();
    this.onLog(`Web Serial 已连接 @ ${baudrate} bps (8N1)`);
  }

  _notifyRx() {
    while (this._rxWaiters.length) {
      const fn = this._rxWaiters.shift();
      fn();
    }
  }

  async _startReadLoop() {
    try {
      while (this.connected && this.reader) {
        const { value, done } = await this.reader.read();
        if (done) break;
        if (value && value.length) {
          for (let i = 0; i < value.length; i++) this._rxQueue.push(value[i]);
          this._notifyRx();
        }
      }
    } catch (_) {
      // reader cancelled on disconnect
    } finally {
      this._notifyRx();
    }
  }

  async disconnect() {
    this.connected = false;
    this._notifyRx();
    if (this.reader) {
      try { await this.reader.cancel(); } catch (_) {}
      try { if (this._readLoopPromise) await this._readLoopPromise; } catch (_) {}
      try { this.reader.releaseLock(); } catch (_) {}
      this.reader = null;
      this._readLoopPromise = null;
    }
    this._rxQueue = [];
    this._rxWaiters = [];
    if (this.writer) {
      try { this.writer.releaseLock(); } catch (_) {}
      this.writer = null;
    }
    if (this.port) {
      try { await this.port.close(); } catch (_) {}
      this.port = null;
    }
  }

  _enqueue(fn) {
    const p = this._busy.then(fn, fn);
    this._busy = p.catch(() => {});
    return p;
  }

  async _readExact(count, timeoutMs = 500) {
    const deadline = performance.now() + timeoutMs;
    while (this._rxQueue.length < count && this.connected) {
      const rem = deadline - performance.now();
      if (rem <= 0) break;
      await new Promise((resolve) => {
        const timer = setTimeout(() => {
          const idx = this._rxWaiters.indexOf(onData);
          if (idx >= 0) this._rxWaiters.splice(idx, 1);
          resolve();
        }, rem);
        const onData = () => {
          clearTimeout(timer);
          resolve();
        };
        this._rxWaiters.push(onData);
      });
    }
    const take = Math.min(count, this._rxQueue.length);
    return new Uint8Array(this._rxQueue.splice(0, take));
  }

  async _transact(frameWoCrc, expectedLen, retries = 3) {
    return this._enqueue(async () => {
      if (!this.connected || !this.writer || !this.reader) throw new Error('串口未连接');
      const crc = crc16Modbus(frameWoCrc);
      const tx = new Uint8Array(frameWoCrc.length + 2);
      tx.set(frameWoCrc, 0);
      tx[frameWoCrc.length] = crc & 0xff;
      tx[frameWoCrc.length + 1] = (crc >> 8) & 0xff;

      let lastErr = null;
      for (let attempt = 1; attempt <= retries; attempt++) {
        await sleep(attempt === 1 ? 25 : 120);
        this._rxQueue.length = 0;

        this.onLog(`TX: ${hexStr(tx)}`);
        await this.writer.write(tx);
        const rx = await this._readExact(expectedLen, 450);
        this.onLog(`RX: ${rx.length ? hexStr(rx) : '<TIMEOUT>'}`);

        try {
          if (rx.length < 5) throw new Error(`串口无应答 (期望 ${expectedLen}B, 收到 ${rx.length}B)`);
          if (rx[1] & 0x80) throw new Error(`Modbus 异常码: 0x${rx[2].toString(16).toUpperCase()}`);
          const gotCrc = rx[rx.length - 2] | (rx[rx.length - 1] << 8);
          const calcCrc = crc16Modbus(rx.subarray(0, rx.length - 2));
          if (gotCrc !== calcCrc) throw new Error(`CRC 校验失败 (收到 0x${gotCrc.toString(16)}, 期望 0x${calcCrc.toString(16)})`);
          return rx;
        } catch (err) {
          lastErr = err;
          if (attempt < retries) {
            this.onLog(`[重试 ${attempt}/${retries - 1}] ${err.message}`);
          }
        }
      }
      throw lastErr;
    });
  }

  async readInputRegisters(slave, addr, count) {
    if (this.simulate) {
      const st = this._sim[slave] || (this._sim[slave] = { dir: 1, raw: 0, enable: true, stall: false });
      if (addr === 0x24) return [24100];
      if (addr === 0x27) return [st.enable ? 820 : 0];
      if (addr === 0x3a) return [(st.enable ? 1 : 0) | 2 | (st.stall ? 12 : 0)];
      if (addr === 0x33 || addr === 0x36) return [st.dir, (st.raw >>> 16) & 0xffff, st.raw & 0xffff];
      return new Array(count).fill(0);
    }
    const req = new Uint8Array([slave, 0x04, (addr >> 8) & 0xff, addr & 0xff, (count >> 8) & 0xff, count & 0xff]);
    const rx = await this._transact(req, 5 + 2 * count);
    const regs = [];
    for (let i = 0; i < count; i++) regs.push((rx[3 + i * 2] << 8) | rx[4 + i * 2]);
    return regs;
  }

  async writeRegister(slave, addr, value) {
    if (this.simulate) {
      const st = this._sim[slave] || (this._sim[slave] = { dir: 1, raw: 0, enable: true, stall: false });
      if (addr === 0x0a) { st.dir = 1; st.raw = 0; }
      if (addr === 0x0e) { st.stall = false; }
      this.onLog(`[SIM ID=${slave}] FC06 0x${addr.toString(16).toUpperCase()} = 0x${value.toString(16).toUpperCase()}`);
      return;
    }
    const req = new Uint8Array([slave, 0x06, (addr >> 8) & 0xff, addr & 0xff, (value >> 8) & 0xff, value & 0xff]);
    await this._transact(req, 8);
  }

  async writeRegisters(slave, addr, values) {
    if (this.simulate) {
      const st = this._sim[slave] || (this._sim[slave] = { dir: 1, raw: 0, enable: true, stall: false });
      if (addr === 0xf3) st.enable = Boolean(values[0] & 0x01);
      if (addr === 0xfd) {
        const d = (values[0] >> 8) & 0xff;
        const pulses = ((values[2] << 16) | values[3]) >>> 0;
        const raw = Math.round(pulses * 65536 / 3200);
        if ((values[4] >> 8) === 1) {
          st.dir = d; st.raw = raw;
        } else {
          const cur = st.dir === 1 ? st.raw : -st.raw;
          const nxt = cur + (d === 1 ? raw : -raw);
          st.dir = nxt >= 0 ? 1 : 0; st.raw = Math.abs(nxt);
        }
      }
      this.onLog(`[SIM ID=${slave}] FC10 0x${addr.toString(16).toUpperCase()} [${values.map(v => '0x' + v.toString(16)).join(', ')}]`);
      return;
    }
    const n = values.length;
    const req = new Uint8Array(7 + n * 2);
    req[0] = slave; req[1] = 0x10;
    req[2] = (addr >> 8) & 0xff; req[3] = addr & 0xff;
    req[4] = (n >> 8) & 0xff; req[5] = n & 0xff;
    req[6] = n * 2;
    for (let i = 0; i < n; i++) {
      req[7 + i * 2] = (values[i] >> 8) & 0xff;
      req[8 + i * 2] = values[i] & 0xff;
    }
    await this._transact(req, 8);
  }
}

export class ZDTWebMotor {
  constructor(bus, cfg) {
    this.bus = bus;
    this.cfg = cfg;
    this.slave = Number(cfg.slave);
    this.lead = Number(cfg.lead);
    this.subdivision = Number(cfg.subdivision || 16);
    this.stepAngle = Number(cfg.stepAngle || 1.8);
    this.posDir = cfg.posDir || 'CCW';
    this.negDir = this.posDir === 'CCW' ? 'CW' : 'CCW';
    this.pulseFactor = (1 / this.lead) * this.subdivision * (360 / this.stepAngle);
    this.speedFactor = 60 / this.lead;
    this.currentPos = 0;
  }

  async configure() {
    await this.bus.writeRegisters(this.slave, 0x46, [0x6901, (this.cfg.mode || 2) << 8]);
    if (!this.bus.simulate) await sleep(60);
    await this.bus.writeRegisters(this.slave, 0x4f, [0x7101, 0x0000]);
    if (!this.bus.simulate) await sleep(60);
    await this.bus.writeRegisters(this.slave, 0x84, [0x8a01, (SUBDIV_MAP[this.subdivision] ?? 16) << 8]);
    if (!this.bus.simulate) await sleep(60);
    await this.enable(true);
    try { await this.getPosition(); } catch (_) { this.currentPos = 0; }
  }

  async enable(on = true) { await this.bus.writeRegisters(this.slave, 0xf3, [0xab00 + (on ? 1 : 0), 0x0000]); }
  async zero() { await this.bus.writeRegister(this.slave, 0x0a, 0x0001); this.currentPos = 0; }
  async releaseStall() { await this.bus.writeRegister(this.slave, 0x0e, 0x0001); await this.enable(true); }
  async forceStop() { await this.bus.writeRegisters(this.slave, 0xfe, [0x9800]); }

  async getPosition() {
    const r = await this.bus.readInputRegisters(this.slave, 0x36, 3);
    let deg = ((((r[1] << 16) | r[2]) >>> 0) / 65536) * this.lead;
    if ((DIR_MAP[r[0]] || 'CW') !== this.posDir) deg = -deg;
    this.currentPos = deg;
    return deg;
  }

  async getFlags() {
    const reg = (await this.bus.readInputRegisters(this.slave, 0x3a, 1))[0] & 0xff;
    return {
      enable: Boolean(reg & 0x01),
      inPosition: Boolean(reg & 0x02),
      stall: Boolean(reg & 0x04),
      stallProtect: Boolean(reg & 0x08),
    };
  }

  async status() {
    const pos = await this.getPosition();
    const v = (await this.bus.readInputRegisters(this.slave, 0x24, 1))[0] / 1000;
    const ma = (await this.bus.readInputRegisters(this.slave, 0x27, 1))[0];
    const flags = await this.getFlags();
    return { slave: this.slave, posDeg: Number(pos.toFixed(2)), voltageV: Number(v.toFixed(2)), currentMa: ma, flags };
  }

  async move(deg, speed, acc = 20, absolute = true, shouldStop = () => false) {
    if (absolute && Math.abs(deg - this.currentPos) < 0.005 * this.lead) return;
    if (!absolute && Math.abs(deg) < 0.05) return;
    const pulses = Math.abs(Math.round(deg * this.pulseFactor));
    const rpm = Math.max(1, Math.min(5000, Math.round(Math.abs(speed) * this.speedFactor)));
    const accB = Math.max(0, Math.min(255, Math.round(acc)));
    const dir = deg >= 0 ? this.posDir : this.negDir;
    const dirB = dir === 'CW' ? 0 : 1;
    const modeB = absolute ? 1 : 0;

    await this.bus.writeRegisters(this.slave, 0xfd, [
      (dirB << 8) + accB, rpm, (pulses >>> 16) & 0xffff, pulses & 0xffff, modeB << 8,
    ]);

    const travel = absolute ? Math.abs(deg - this.currentPos) : Math.abs(deg);
    if (this.bus.simulate) {
      const ms = Math.min(1600, Math.max(180, (travel / Math.max(Math.abs(speed), 1)) * 350));
      const end = performance.now() + ms;
      while (performance.now() < end) {
        if (shouldStop()) { await this.forceStop(); throw new Error('任务已手动急停'); }
        await sleep(40);
      }
      await this.getPosition();
      return;
    }

    await sleep(50);
    const timeoutMs = Math.max(15000, (travel / Math.max(Math.abs(speed), 0.1) + 20) * 1000);
    const deadline = performance.now() + timeoutMs;
    while (performance.now() < deadline) {
      if (shouldStop()) { await this.forceStop(); throw new Error('任务已手动急停'); }
      const flags = await this.getFlags();
      if (flags.stall || flags.stallProtect) throw new Error(`[ID=${this.slave}] 检测到堵转保护，请解除堵转！`);
      if (flags.inPosition) { await this.getPosition(); return; }
      await sleep(50);
    }
    throw new Error(`[ID=${this.slave}] 运动超时`);
  }

  async jog(speed, acc = 20) {
    const rpm = Math.max(0, Math.min(5000, Math.round(Math.abs(speed) * this.speedFactor)));
    const dir = speed >= 0 ? this.posDir : this.negDir;
    const dirB = dir === 'CW' ? 0 : 1;
    await this.bus.writeRegisters(this.slave, 0xf6, [(dirB << 8) + Math.max(0, Math.min(255, acc)), rpm, 0x0000]);
  }
}
