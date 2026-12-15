#!/usr/bin/env python3
"""Simulator kesalahan stuck-at (s-a-0 / s-a-1) untuk netlist gerbang sky130 hasil LibreLane.

Hanya pustaka standar Python (>= 3.8). Tidak butuh iverilog, PDK, atau Quartus.

Cara kerja singkat
  1. Membaca final/nl/cnn_core.nl.v, membuang sel fisik (decap/fill/tap) dan pohon clock.
  2. Mengubah tiap sel menjadi ekspresi bitwise Python. Satu bilangan bulat besar membawa
     banyak mesin sekaligus: bit 0 = mesin baik, bit 1..N = mesin dengan satu kesalahan.
  3. Pengujian dijalankan seperti penguji ATE: urutan masukan tetap (dibuat dari mesin
     baik), semua keluaran dibaca tiap siklus; kesalahan "terdeteksi" bila ada keluaran
     yang berbeda dari mesin baik.
  4. Vektor kandidat dipilih serakah (greedy) sampai tidak ada kesalahan baru terdeteksi.

Model kesalahan: stem (satu per net) + branch (satu per cabang fanout, termasuk cabang
ke port keluaran). Tanpa fault collapsing. Pohon clock tidak diberi kesalahan.
Simulasi 2-nilai (tanpa X). Keadaan awal flip-flop diacak, sama untuk semua mesin.

Pemakaian
  python3 tb/fault_sim.py cek    NETLIST [--frames tb/frames.hex]
  python3 tb/fault_sim.py fault  NETLIST [--frames tb/frames.hex] [--out docs] [--seed 1]
  python3 tb/fault_sim.py scan   NETLIST [--out docs] [--pola 3000]
"""
import argparse
import collections
import os
import random
import re
import sys
import time

PREFIX = "sky130_fd_sc_hd__"
SKIP_PREFIX = ("decap", "fill", "tap", "diode", "lpflow", "probe", "antenna")
SKIP_NETS = {"VPWR", "VGND", "VPB", "VNB"}
OUT_PINS = {"X", "Y", "Q", "Q_N", "HI", "LO", "SUM", "COUT", "GCLK", "Z"}
BUFLIKE = re.compile(r"^(buf|clkbuf|clkdlybuf\w+|dlygate\w+|dlymetal\w+|bufbuf\w*|clkdlyinv\w+)$")
INVLIKE = re.compile(r"^(inv|clkinv|clkinvlp|bufinv)$")


# ------------------------------------------------------------------ model sel
def cell_exprs(base, pins):
    """pins: {nama_pin: ekspresi_masukan}. Hasil: {pin_keluaran: ekspresi}. M = semua 1."""
    def val(p):                                   # pin berakhiran _N dibalik
        return f"({pins[p]} ^ M)" if p.endswith("_N") else pins[p]
    ins = sorted(p for p in pins if p not in OUT_PINS)

    if BUFLIKE.match(base):
        return {"X": pins["A"]}
    if INVLIKE.match(base):
        return {"Y": f"({pins['A']} ^ M)"}
    m = re.match(r"^(and|nand|or|nor)(\d)(b*)$", base)
    if m:
        op = " & " if m.group(1) in ("and", "nand") else " | "
        core = "(" + op.join(val(p) for p in ins) + ")"
        if m.group(1) in ("nand", "nor"):
            return {"Y": f"({core} ^ M)"}
        return {"X": core}
    m = re.match(r"^(xor|xnor)(\d)$", base)
    if m:
        core = "(" + " ^ ".join(pins[p] for p in ins) + ")"
        return {"Y": f"({core} ^ M)"} if m.group(1) == "xnor" else {"X": core}
    m = re.match(r"^([ao])(\d+)(b*)(\d*)(o|a)(i?)$", base)
    if m and m.group(1) != m.group(5):
        groups = collections.defaultdict(list)
        for p in ins:
            groups[p[0]].append(val(p))
        inner, outer = (" & ", " | ") if m.group(1) == "a" else (" | ", " & ")
        core = "(" + outer.join("(" + inner.join(g) + ")" for _, g in sorted(groups.items())) + ")"
        if m.group(6) == "i":
            return {"Y": f"({core} ^ M)"}
        return {"X": core}
    if base == "mux2":
        return {"X": f"(({pins['A1']} & {pins['S']}) | ({pins['A0']} & ({pins['S']} ^ M)))"}
    if base == "mux2i":
        return {"Y": f"((({pins['A1']} & {pins['S']}) | ({pins['A0']} & ({pins['S']} ^ M))) ^ M)"}
    if base == "mux4":
        s0, s1 = pins["S0"], pins["S1"]
        n0, n1 = f"({s0} ^ M)", f"({s1} ^ M)"
        return {"X": (f"(({pins['A0']} & {n1} & {n0}) | ({pins['A1']} & {n1} & {s0}) | "
                      f"({pins['A2']} & {s1} & {n0}) | ({pins['A3']} & {s1} & {s0}))")}
    if base == "maj3":
        a, b, c = pins["A"], pins["B"], pins["C"]
        return {"X": f"(({a} & {b}) | ({b} & {c}) | ({a} & {c}))"}
    if base == "ha":
        return {"SUM": f"({pins['A']} ^ {pins['B']})", "COUT": f"({pins['A']} & {pins['B']})"}
    if base == "fa":
        a, b, c = pins["A"], pins["B"], pins["CIN"]
        return {"SUM": f"({a} ^ {b} ^ {c})", "COUT": f"(({a} & {b}) | ({b} & {c}) | ({a} & {c}))"}
    if base == "conb":
        return {"HI": "M", "LO": "0"}
    return None


# ------------------------------------------------------------------ netlist
class Cell:
    __slots__ = ("base", "name", "pins", "outs", "ins", "clock", "is_ff")


def parse_netlist(path):
    text = open(path).read()
    ports = {"input": [], "output": []}
    for m in re.finditer(r"^\s*(input|output)\s*(?:\[(\d+):(\d+)\])?\s*(\S+?)\s*;", text, re.M):
        kind, hi, lo, name = m.group(1), m.group(2), m.group(3), m.group(4)
        if name in SKIP_NETS:
            continue
        if hi is None:
            ports[kind].append(name)
        else:
            a, b = int(hi), int(lo)
            for i in (range(a, b - 1, -1) if a >= b else range(a, b + 1)):
                ports[kind].append(f"{name}[{i}]")
    inst = re.compile(re.escape(PREFIX) + r"(\w+)\s+(\S+)\s*\((.*?)\)\s*;", re.S)
    pinre = re.compile(r"\.(\w+)\(\s*([^()]*?)\s*\)")
    cells, unknown, skipped = [], collections.Counter(), collections.Counter()
    for m in inst.finditer(text):
        full, name, body = m.group(1), m.group(2), m.group(3)
        base = re.sub(r"_\d+$", "", full)
        if base.startswith(SKIP_PREFIX):
            skipped[base] += 1
            continue
        c = Cell()
        c.base, c.name = base, name
        c.pins = {p: n for p, n in pinre.findall(body) if n != "" and n not in SKIP_NETS}
        c.is_ff = base == "dfxtp"
        if c.is_ff:
            c.outs = {"Q": c.pins.get("Q")}
            c.ins = {"D": c.pins["D"]}
            c.clock = False
        else:
            outs = {p: n for p, n in c.pins.items() if p in OUT_PINS}
            c.outs = outs
            c.ins = {p: n for p, n in c.pins.items() if p not in OUT_PINS}
            c.clock = False
            if not outs:                       # contoh: clkload (tanpa keluaran)
                c.base = "dead"
            elif cell_exprs(base, dict({p: "x" for p in c.ins}, A=c.ins.get("A", "x"))) is None:
                unknown[base] += 1
        cells.append(c)
    return ports, cells, unknown, skipped


# ------------------------------------------------------------------ simulator
class Sim:
    def __init__(self, path, clk="clk"):
        ports, cells, unknown, skipped = parse_netlist(path)
        if unknown:
            sys.exit("Jenis sel belum didukung: " + ", ".join(f"{k} x{v}" for k, v in unknown.items())
                     + "\nKirim daftar ini ke Claude supaya ditambahkan.")
        self.skipped = skipped
        self.pi = [n for n in ports["input"] if n != clk]
        self.po = ports["output"]
        # pohon clock: sel buffer/inverter yang masukannya net clock
        clknets = {clk}
        changed = True
        while changed:
            changed = False
            for c in cells:
                if c.is_ff or c.clock or c.base == "dead":
                    continue
                if (BUFLIKE.match(c.base) or INVLIKE.match(c.base)) and c.ins.get("A") in clknets:
                    c.clock = True
                    for n in c.outs.values():
                        if n not in clknets:
                            clknets.add(n)
                            changed = True
        self.clock_cells = sum(1 for c in cells if c.clock)
        self.cells = [c for c in cells if not c.clock and c.base != "dead"]
        self.dead = sum(1 for c in cells if c.base == "dead")
        self.ffs = [c for c in self.cells if c.is_ff]
        self.comb = [c for c in self.cells if not c.is_ff]

        # pengemudi dan beban tiap net
        drv = {}
        for n in self.pi:
            drv[n] = ("pi", n)
        for c in self.cells:
            for n in c.outs.values():
                if n:
                    drv[n] = ("cell", c)
        loads = collections.defaultdict(list)          # net -> [(cell|None, pin)]
        for c in self.cells:
            for p, n in c.ins.items():
                if n not in clknets and not re.match(r"^1'b[01]$", n):
                    loads[n].append((c, p))
        for n in self.po:
            loads[n].append((None, n))
        self.drv, self.loads = drv, loads

        # urutan topologi sel kombinasional
        order, state = [], {}

        def visit(c):
            st = state.get(id(c))
            if st == 2:
                return
            if st == 1:
                sys.exit(f"Loop kombinasional di sekitar sel {c.name}")
            state[id(c)] = 1
            for p, n in c.ins.items():
                d = drv.get(n)
                if d and d[0] == "cell" and not d[1].is_ff:
                    visit(d[1])
            state[id(c)] = 2
            order.append(c)
        for c in self.comb:
            visit(c)
        self.order = order

        # situs kesalahan: stem untuk tiap net bergerak, branch untuk tiap cabang jika fanout>=2
        self.sites = []                  # (jenis, deskripsi, net)
        self.stem = {}
        self.branch = {}
        for n in list(self.pi) + [o for c in self.cells for o in c.outs.values() if o]:
            if n in self.stem:
                continue
            self.stem[n] = len(self.sites)
            self.sites.append(("stem", n, n))
        for n, ls in loads.items():
            if len(ls) >= 2 and n in self.stem:
                for c, p in ls:
                    key = (id(c) if c is not None else None, p)
                    self.branch[key] = len(self.sites)
                    self.sites.append(("branch", f"{n} -> {c.name + '.' + p if c else 'PORT ' + p}", n))
        self.faults = []                 # (situs, sa)
        for s in range(len(self.sites)):
            self.faults.append((s, 0))
            self.faults.append((s, 1))
        self.nfault = len(self.faults)
        self._compile()
        self._observability()

    # ---- kode lurus (straight-line) per siklus
    def _compile(self):
        var = {}

        def v(n):
            if n not in var:
                var[n] = f"v{len(var)}"
            return var[n]

        def netexpr(n):
            if re.match(r"^1'b0$", n):
                return "0"
            if re.match(r"^1'b1$", n):
                return "M"
            return v(n)

        def site_apply(expr, s):
            return f"(({expr}) & K[{s}]) | S[{s}]"

        L = ["def cyc(st, pi, K, S, M):"]
        for i, n in enumerate(self.pi):
            L.append(f"    {v(n)} = {site_apply(f'pi[{i}]', self.stem[n])}")
        for j, c in enumerate(self.ffs):
            q = c.outs["Q"]
            if q:
                L.append(f"    {v(q)} = {site_apply(f'st[{j}]', self.stem[q])}")

        def pinval(c, p, n):
            e = netexpr(n)
            b = self.branch.get((id(c), p))
            return f"({site_apply(e, b)})" if b is not None else e

        for c in self.order:
            pins = {p: pinval(c, p, n) for p, n in c.ins.items()}
            ex = cell_exprs(c.base, pins)
            live = {p: n for p, n in c.outs.items() if n}
            if len(ex) == 1 and len(live) == 1:          # nama pin keluaran berbeda antar-sel (X/Y)
                ex = {next(iter(live)): next(iter(ex.values()))}
            for p, n in live.items():
                if p not in ex:
                    sys.exit(f"Pin keluaran {p} pada sel {c.base} ({c.name}) belum dimodelkan")
                L.append(f"    {v(n)} = {site_apply(ex[p], self.stem[n])}")
        outs = []
        for n in self.po:
            e = netexpr(n)
            b = self.branch.get((None, n))
            outs.append(f"({site_apply(e, b)})" if b is not None else e)
        nst = [pinval(c, "D", c.ins["D"]) for c in self.ffs]
        L.append("    return (" + ", ".join(outs) + ",), [" + ", ".join(nst) + "]")
        ns = {}
        exec("\n".join(L), ns)
        self.cyc = ns["cyc"]
        self.nsite = len(self.sites)

    def _observability(self):
        """net mana yang punya jalur ke port keluaran (lewat gerbang dan flip-flop)."""
        obs = set(self.po)
        changed = True
        while changed:
            changed = False
            for c in self.cells:
                if any(n in obs for n in c.outs.values() if n):
                    for n in c.ins.values():
                        if n not in obs:
                            obs.add(n)
                            changed = True
        self.observable = obs

    # ---- masker kesalahan
    def masks(self, fault_ids=None):
        n = len(self.faults) if fault_ids is None else len(fault_ids)
        M = (1 << (n + 1)) - 1
        K = [M] * self.nsite
        S = [0] * self.nsite
        ids = range(len(self.faults)) if fault_ids is None else fault_ids
        for bit, fid in enumerate(ids, start=1):
            s, sa = self.faults[fid]
            K[s] &= ~(1 << bit)
            if sa:
                S[s] |= 1 << bit
        return M, K, S

    def good_masks(self):
        return 1, [1] * self.nsite, [0] * self.nsite

    # ---- satu jalankan skedul
    def run(self, sched, init, M, K, S, good=None):
        st = [M if b else 0 for b in init]
        det = 0
        trace = []
        for i, vec in enumerate(sched):
            pi = [M if b else 0 for b in vec]
            outs, st = self.cyc(st, pi, K, S, M)
            if good is None:
                trace.append(tuple(o & 1 for o in outs))
            else:
                g = good[i]
                if g is None:                 # siklus reset: keluaran belum didefinisikan, tidak di-strobe
                    continue
                for o, gb in zip(outs, g):
                    det |= o ^ (M if gb else 0)
        return trace if good is None else det & ~1


# ------------------------------------------------------------------ skedul uji
class Bench:
    """Membuat skedul masukan dari mesin baik. Port diasumsikan cnn_core."""

    def __init__(self, sim):
        self.sim = sim
        ix = {n: i for i, n in enumerate(sim.pi)}
        self.ix = ix
        self.ox = {n: i for i, n in enumerate(sim.po)}
        self.nff = len(sim.ffs)
        self.GM = sim.good_masks()

    def vec(self, rst_n, ksel, valid, data, rd):
        v = [0] * len(self.sim.pi)
        v[self.ix["rst_n"]] = rst_n
        v[self.ix["in_valid"]] = valid
        for i in range(2):
            v[self.ix[f"kernel_sel[{i}]"]] = (ksel >> i) & 1
            v[self.ix[f"rd_addr[{i}]"]] = (rd >> i) & 1
        for i in range(8):
            v[self.ix[f"in_data[{i}]"]] = (data >> i) & 1
        return v

    def out_val(self, o, name):
        return o[self.ox[name]]

    def outbyte(self, o):
        return sum(o[self.ox[f"out_data[{i}]"]] << i for i in range(8))

    def build(self, frames, init, rng, gap=0.0, ksel_rand=False, reset_cycles=3, tail=2):
        """Hasil: (skedul, jejak keluaran mesin baik, info per frame)."""
        sim, (M, K, S) = self.sim, self.GM
        st = list(init)
        sched, trace, info = [], [], []

        def step(vec, strobe=True):
            nonlocal st
            outs, st = sim.cyc(st, vec, K, S, M)
            o = tuple(x & 1 for x in outs)
            sched.append(vec)
            trace.append(o if strobe else None)
            return o

        c = 0
        for _ in range(reset_cycles):
            step(self.vec(0, frames[0][0], 0, rng.randrange(256), c & 3), strobe=False)
            c += 1
        for fi, (k, pix) in enumerate(frames):
            idx, n0 = 0, len(sched)
            while True:
                valid = int(idx < 36 and rng.random() >= gap)
                data = pix[idx] if idx < 36 else rng.randrange(256)
                ks = k if (idx == 0 or not ksel_rand) else rng.randrange(4)
                o = step(self.vec(1, ks, valid, data, c & 3))
                c += 1
                if valid and self.out_val(o, "in_ready"):
                    idx += 1
                if idx == 36 and self.out_val(o, "done"):
                    break
                if len(sched) - n0 > 3000:
                    sys.exit("Mesin baik tidak pernah mencapai done: periksa netlist")
            lat = len(sched) - n0 - 1          # klok sejak reset lepas sampai done (siklus done tidak dihitung)
            res = []
            for a in range(4):
                o = step(self.vec(1, k, 0, rng.randrange(256), a))
                c += 1
                res.append(self.outbyte(o))
            info.append({"latensi": lat, "hasil": res})
        for _ in range(tail):
            step(self.vec(1, frames[-1][0], 0, rng.randrange(256), c & 3))
            c += 1
        return sched, trace, info


# ------------------------------------------------------------------ pola uji
def pola(rng):
    rc = [(r, c) for r in range(6) for c in range(6)]
    P = {
        "nol": [0] * 36,
        "putih": [255] * 36,
        "tepi_vert": [255 if c >= 3 else 0 for r, c in rc],
        "tepi_horz": [255 if r >= 3 else 0 for r, c in rc],
        "catur": [255 if (r + c) % 2 else 0 for r, c in rc],
        "catur_inv": [0 if (r + c) % 2 else 255 for r, c in rc],
        "titik": [255 if (r, c) == (2, 2) else 0 for r, c in rc],
        "diagonal": [255 if r == c else 0 for r, c in rc],
        "gradasi": [(r * 36 + c * 7) & 255 for r, c in rc],
        "gradasi_balik": [255 - ((r * 36 + c * 7) & 255) for r, c in rc],
        "pagar": [0xAA if c % 2 else 0x55 for r, c in rc],
    }
    for b in range(8):
        P[f"bit{b}"] = [1 << b] * 36
    for i in range(24):
        P[f"acak{i}"] = [rng.randrange(256) for _ in range(36)]
    for i in range(8):
        P[f"acak_ekstrem{i}"] = [rng.choice([0, 255, 128, 127, 1, 254]) for _ in range(36)]
    return P


def popcount(x):
    return bin(x).count("1")


def read_frames(path):
    vals = [int(x, 16) for x in open(path).read().split()]
    n = len(vals) // 41
    return [(vals[i * 41], vals[i * 41 + 1:i * 41 + 37], vals[i * 41 + 37:i * 41 + 41]) for i in range(n)]


def random_init(n, rng):
    return [rng.randrange(2) for _ in range(n)]


# ------------------------------------------------------------------ perintah: cek
def cmd_cek(args):
    sim = Sim(args.netlist)
    ring(sim)
    bench = Bench(sim)
    rng = random.Random(args.seed)
    print("\n[1] Tanda tangan (piksel i = (i*37 + k*11 + 5) mod 256, tanpa celah)")
    init0 = [0] * len(sim.ffs)
    for k in range(4):
        pix = [(i * 37 + k * 11 + 5) % 256 for i in range(36)]
        sched, trace, info = bench.build([(k, pix)], init0, rng)
        print(f"   kernel {k}: " + " ".join(f"{b:02x}" for b in info[0]["hasil"])
              + f"   klok reset-lepas..done: {info[0]['latensi']}")
    ok = True
    if os.path.exists(args.frames):
        print(f"\n[2] Cocokkan dengan {args.frames}")
        fr = read_frames(args.frames)
        bad = 0
        for k, pix, exp in fr:
            r = random.Random(1000 + k)
            sched, trace, info = bench.build([(k, pix)], random_init(len(sim.ffs), r), r)
            if info[0]["hasil"] != exp:
                bad += 1
                if bad <= 3:
                    print("   BEDA kernel", k, info[0]["hasil"], "harusnya", exp)
        print(f"   {len(fr)} frame, {bad} berbeda")
        ok = ok and bad == 0
    print("\n[3] Keluaran mesin baik tidak bergantung pada keadaan awal flip-flop")
    pix = [rng.randrange(256) for _ in range(36)]
    ref = None
    same = True
    for t in range(4):
        init = [0] * len(sim.ffs) if t == 0 else random_init(len(sim.ffs), random.Random(t))
        r = random.Random(77)
        sched, trace, info = bench.build([(2, pix), (0, pix)], init, r)
        key = (tuple(trace), tuple(map(str, info)))
        if ref is None:
            ref = key
        elif key != ref:
            same = False
    print("   " + ("SAMA untuk 4 keadaan awal" if same else "BERBEDA: ada flip-flop tanpa reset yang memengaruhi keluaran"))
    ok = ok and same
    print("\nHASIL CEK:", "LULUS" if ok else "GAGAL")
    return 0 if ok else 1


def ring(sim):
    print(f"Netlist: {len(sim.cells)} sel logika ({len(sim.ffs)} flip-flop, {len(sim.comb)} kombinasional),"
          f" {sim.clock_cells} sel pohon clock dan {sum(sim.skipped.values())} sel fisik dilewati")
    print(f"Port masukan {len(sim.pi)} (tanpa clk), keluaran {len(sim.po)}; situs kesalahan {sim.nsite}"
          f" -> {sim.nfault} kesalahan")


# ------------------------------------------------------------------ perintah: fault
def cmd_fault(args):
    t0 = time.time()
    sim = Sim(args.netlist)
    ring(sim)
    bench = Bench(sim)
    rng = random.Random(args.seed)
    nff = len(sim.ffs)

    # kandidat vektor
    P = pola(rng)
    cands = []                      # (nama, frames, gap, ksel_rand)
    for name, pix in P.items():
        for k in range(4):
            cands.append((f"{name}/k{k}", [(k, pix)], 0.0, False))
    names = list(P)
    for i in range(args.acak):
        a, b = rng.choice(names), rng.choice(names)
        k1, k2 = rng.randrange(4), rng.randrange(4)
        cands.append((f"dua_frame#{i}", [(k1, P[a]), (k2, P[b])], 0.0, False))
    for i in range(args.acak):
        a, k = rng.choice(names), rng.randrange(4)
        cands.append((f"celah#{i}/k{k}", [(k, P[a])], 0.3, True))
    print(f"Kandidat vektor: {len(cands)}")

    M, K, S = sim.masks()
    detsets, cyc_total = [], 0
    for i, (name, frames, gap, kr) in enumerate(cands):
        r = random.Random(args.seed * 1000 + i)
        init = random_init(nff, r)
        sched, good, info = bench.build(frames, init, r, gap, kr)
        det = sim.run(sched, init, M, K, S, good)
        detsets.append(det)
        cyc_total += len(sched)
        if (i + 1) % 20 == 0 or i + 1 == len(cands):
            allc = 0
            for d in detsets:
                allc |= d
            print(f"  {i + 1:4d}/{len(cands)} kandidat, gabungan terdeteksi {popcount(allc)}/{sim.nfault}"
                  f"  ({time.time() - t0:.0f} s)")

    # pilih serakah
    covered, chosen, curve = 0, [], []
    remain = set(range(len(cands)))
    while remain:
        best = max(remain, key=lambda j: popcount(detsets[j] & ~covered))
        gain = popcount(detsets[best] & ~covered)
        if gain == 0:
            break
        covered |= detsets[best]
        chosen.append(best)
        remain.discard(best)
        curve.append(popcount(covered))
    alld = 0
    for d in detsets:
        alld |= d
    det_n = popcount(alld)

    # kategori kesalahan tak terdeteksi
    und, unobs = [], 0
    for f in range(sim.nfault):
        if alld >> (f + 1) & 1:
            continue
        s, sa = sim.faults[f]
        kind, desc, net = sim.sites[s]
        tak_teramati = net not in sim.observable
        unobs += tak_teramati
        und.append((kind, desc, sa, "tanpa jalur ke port keluaran" if tak_teramati else "tidak terdeteksi vektor kandidat"))
    tot = sim.nfault
    tc_den = tot - unobs
    lines = []
    lines.append("RINGKASAN COVERAGE KESALAHAN STUCK-AT")
    lines.append(f"netlist                 : {args.netlist}")
    lines.append(f"sel logika              : {len(sim.cells)} (flip-flop {nff}); pohon clock dilewati: {sim.clock_cells}")
    lines.append(f"model kesalahan         : stem + branch, tanpa collapsing, pohon clock dikecualikan")
    lines.append(f"jumlah kesalahan        : {tot}  (situs {sim.nsite} x 2)")
    lines.append(f"terdeteksi              : {det_n}")
    lines.append(f"fault coverage          : {100.0 * det_n / tot:.2f} %  ({det_n}/{tot})")
    lines.append(f"tanpa jalur ke keluaran : {unobs}  (struktural, tidak mungkin terdeteksi)")
    lines.append(f"test coverage           : {100.0 * det_n / tc_den:.2f} %  ({det_n}/{tc_den})")
    lines.append(f"kandidat vektor         : {len(cands)}; dipilih serakah: {len(chosen)}")
    lines.append(f"total siklus kandidat   : {cyc_total}")
    lines.append("kurva kumulatif (vektor terpilih -> terdeteksi):")
    for n, (j, c) in enumerate(zip(chosen, curve), start=1):
        lines.append(f"  {n:3d}  {cands[j][0]:28s} {c:6d}  {100.0 * c / tot:6.2f} %")
    lines.append("catatan: simulasi 2-nilai, keadaan awal flip-flop acak yang sama di semua mesin;")
    lines.append("         'tidak terdeteksi vektor kandidat' BUKAN bukti redundan, hanya belum terdeteksi.")
    lines.append(f"waktu: {time.time() - t0:.0f} s")
    txt = "\n".join(lines)
    print("\n" + txt)
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "fault_coverage.txt"), "w") as f:
        f.write(txt + "\n")
    with open(os.path.join(args.out, "fault_undetected.csv"), "w") as f:
        f.write("jenis,situs,sa,kategori\n")
        for kind, desc, sa, cat in und:
            f.write(f'{kind},"{desc}",{sa},{cat}\n')
    print(f"\nTertulis: {args.out}/fault_coverage.txt dan {args.out}/fault_undetected.csv")
    return 0


# ------------------------------------------------------------------ perintah: scan (estimasi)
def cmd_scan(args):
    """Estimasi cakupan bila seluruh flip-flop dapat di-scan (full scan): keluaran flip-flop
    menjadi masukan semu yang bebas diatur, masukan D menjadi keluaran semu yang bisa dibaca.
    Pola scan = pola acak murni (BUKAN ATPG), jadi hasilnya batas bawah cakupan full-scan.
    Tidak ada rantai scan yang benar-benar disisipkan ke netlist."""
    t0 = time.time()
    sim = Sim(args.netlist)
    ring(sim)
    rng = random.Random(args.seed)
    nff, npi = len(sim.ffs), len(sim.pi)
    M, K, S = sim.masks()
    ridx = sim.pi.index("rst_n")
    det, curve = 0, []
    for t in range(args.pola):
        bits = [rng.randrange(2) for _ in range(npi)]
        bits[ridx] = 1 if rng.random() < 0.8 else 0
        pi = [M if b else 0 for b in bits]
        sbits = [rng.randrange(2) for _ in range(nff)]
        st = [M if b else 0 for b in sbits]
        outs, nst = sim.cyc(st, pi, K, S, M)
        for o in list(outs) + list(nst):
            det |= o ^ (M if o & 1 else 0)
        det &= ~1
        if (t + 1) in (10, 30, 100, 300, 1000, 3000, 10000, 30000) or t + 1 == args.pola:
            curve.append((t + 1, popcount(det)))
    tot = sim.nfault
    n = popcount(det)
    und = []
    for f in range(tot):
        if det >> (f + 1) & 1:
            continue
        s_, sa = sim.faults[f]
        kind, desc, net = sim.sites[s_]
        und.append((kind, desc, sa, "tidak terdeteksi pola acak"))
    lines = ["ESTIMASI COVERAGE FULL-SCAN (pola acak, bukan ATPG)",
             f"netlist          : {args.netlist}",
             f"flip-flop        : {nff} (diperlakukan sebagai masukan/keluaran semu)",
             f"jumlah kesalahan : {tot}",
             f"terdeteksi       : {n}",
             f"fault coverage   : {100.0 * n / tot:.2f} %  ({n}/{tot})",
             "kurva (jumlah pola -> terdeteksi):"]
    for p, c in curve:
        lines.append(f"  {p:6d}  {c:6d}  {100.0 * c / tot:6.2f} %")
    lines.append("catatan: batas bawah; ATPG deterministik dapat menambah. Kesalahan yang tersisa")
    lines.append("         belum tentu redundan. Rantai scan tidak disisipkan, overhead area/timing tidak diukur.")
    lines.append(f"waktu: {time.time() - t0:.0f} s")
    txt = "\n".join(lines)
    print("\n" + txt)
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "fault_coverage_scan.txt"), "w") as f:
        f.write(txt + "\n")
    with open(os.path.join(args.out, "fault_undetected_scan.csv"), "w") as f:
        f.write("jenis,situs,sa,kategori\n")
        for kind, desc, sa, cat in und:
            f.write(f'{kind},"{desc}",{sa},{cat}\n')
    print(f"\nTertulis: {args.out}/fault_coverage_scan.txt dan {args.out}/fault_undetected_scan.csv")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["cek", "fault", "scan"])
    ap.add_argument("netlist")
    ap.add_argument("--frames", default="tb/frames.hex")
    ap.add_argument("--out", default="docs")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--pola", type=int, default=30000, help="jumlah pola acak untuk perintah scan")
    ap.add_argument("--acak", type=int, default=8, help="jumlah vektor acak dua-frame dan berceloh")
    a = ap.parse_args()
    sys.exit({"cek": cmd_cek, "fault": cmd_fault, "scan": cmd_scan}[a.cmd](a))


if __name__ == "__main__":
    main()
