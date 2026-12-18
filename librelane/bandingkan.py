#!/usr/bin/env python3
"""Bandingkan dua run LibreLane (mis. Sky130 vs GF180MCU) dari final/metrics.json.
Hanya pustaka standar. Jalankan dari folder tubes:
  python3 librelane/bandingkan.py RUN_SKY130 RUN_GF180 [NAMA1 NAMA2]
Nama run boleh hanya nama folder di librelane/runs/ atau jalur lengkap.
Hasil dicetak dan ditulis ke docs/tabel_pdk.txt."""
import json
import re
import sys
from pathlib import Path


def find_run(arg):
    p = Path(arg)
    if not p.is_dir():
        p = Path("librelane/runs") / arg
    if not (p / "final" / "metrics.json").exists():
        sys.exit(f"Tidak ada final/metrics.json di {p}. Flow run itu belum selesai?")
    return p


def load(run):
    m = json.loads((run / "final" / "metrics.json").read_text())
    r = {}
    for name in ("resolved.json", "config.json"):
        if (run / name).exists():
            try:
                r = json.loads((run / name).read_text())
                break
            except ValueError:
                pass
    return m, r


def corners(m, prefix):
    out = {}
    for k, v in m.items():
        if k.startswith(prefix + "__corner:"):
            out[k.split("corner:")[1]] = v
    return out


def pick(d, tag):
    """nilai terburuk (min) di antara corner yang mengandung _tt_ / _ss_ / _ff_."""
    vals = {c: v for c, v in d.items() if f"_{tag}_" in c and v is not None}
    if not vals:
        return None, None
    c = min(vals, key=lambda x: vals[x])
    return vals[c], c


def power_tt(run):
    """daya corner nominal tt dari power.rpt (W): total, sekuensial, kombinasional, clock."""
    for d in sorted((run / "55-openroad-stapostpnr").glob("nom_*")):
        if "_tt_" in d.name and (d / "power.rpt").exists():
            res = {}
            for line in (d / "power.rpt").read_text().splitlines():
                parts = line.split()
                if parts and parts[0] in ("Sequential", "Combinational", "Clock", "Total") and len(parts) >= 5:
                    try:
                        res[parts[0]] = float(parts[4])
                    except ValueError:
                        pass
            return res
    return {}


def vdd(corner_names):
    for c in corner_names:
        mm = re.search(r"_(\d)v(\d\d)$", c)
        if mm and "_tt_" in c:
            return f"{mm.group(1)}.{mm.group(2)} V"
    return "?"


def summarize(run):
    m, r = load(run)
    g = lambda k, d=None: m.get(k, d)
    period = float(r.get("CLOCK_PERIOD", 0) or 0)
    setup = corners(m, "timing__setup__ws")
    r2r = corners(m, "timing__setup_r2r__ws")
    hold = corners(m, "timing__hold__ws")
    s_tt, c_tt = pick(setup, "tt")
    s_ss, c_ss = pick(setup, "ss")
    q_tt, _ = pick(r2r, "tt")
    q_ss, _ = pick(r2r, "ss")
    h_min = min((v for v in hold.values() if v is not None), default=None)

    def fmax(slack):
        if slack is None or period <= 0 or period - slack <= 0:
            return None
        return 1000.0 / (period - slack)

    area_std = g("design__instance__area__stdcell", 0)
    pw = power_tt(run)
    mw = lambda k: 1000 * pw[k] if k in pw else None
    d = {
        "PDK": r.get("PDK", "?"),
        "Pustaka sel": r.get("STD_CELL_LIBRARY", "?"),
        "Tegangan inti (corner tt)": vdd(list(setup)),
        "Periode clock (ns)": period,
        "Jumlah sel logika": g("design__instance__count__stdcell"),
        "Flip-flop": g("design__instance__count__class:sequential_cell"),
        "Buffer perbaikan timing": g("design__instance__count__class:timing_repair_buffer"),
        "Luas sel standar (um2)": area_std,
        "Luas die (um2)": g("design__die__area"),
        "Utilisasi sel standar (%)": 100 * g("design__instance__utilization__stdcell", 0),
        "Setup slack tt (ns)": s_tt,
        "Setup slack terburuk, corner ss (ns)": s_ss,
        "Slack reg-ke-reg tt (ns)": q_tt,
        "Slack reg-ke-reg ss (ns)": q_ss,
        "Fmax reg-ke-reg tt, estimasi (MHz)": fmax(q_tt),
        "Fmax reg-ke-reg ss, estimasi (MHz)": fmax(q_ss),
        "Hold slack terkecil (ns)": h_min,
        "Daya tt nominal, total (mW)": mw("Total"),
        "  di antaranya clock (mW)": mw("Clock"),
        "  di antaranya sekuensial (mW)": mw("Sequential"),
        "  di antaranya kombinasional (mW)": mw("Combinational"),
        "DRC Magic": g("magic__drc_error__count"),
        "DRC KLayout": g("klayout__drc_error__count"),
        "LVS error": g("design__lvs_error__count"),
        "Pelanggaran antena": g("route__antenna_violation__count"),
        "Pelanggaran max-slew": g("design__max_slew_violation__count"),
        "Pelanggaran max-fanout": g("design__max_fanout_violation__count"),
        "Pelanggaran max-cap": g("design__max_cap_violation__count"),
        "Corner dianalisis": len(setup),
    }
    return d, (c_tt, c_ss)


def fmt(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.3f}" if abs(v) < 10 else f"{v:.1f}"
    return str(v)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    a, b = find_run(sys.argv[1]), find_run(sys.argv[2])
    n1 = sys.argv[3] if len(sys.argv) > 3 else "Sky130"
    n2 = sys.argv[4] if len(sys.argv) > 4 else "GF180MCU"
    da, ca = summarize(a)
    db, cb = summarize(b)
    w0 = max(len(k) for k in da) + 2
    lines = [f"Run 1 ({n1}): {a.name}", f"Run 2 ({n2}): {b.name}", "",
             f"{'Metrik':{w0}s}{n1:>16s}{n2:>16s}{'rasio 2/1':>12s}", "-" * (w0 + 44)]
    for k in da:
        x, y = da[k], db[k]
        ratio = "-"
        if isinstance(x, (int, float)) and isinstance(y, (int, float)) and x not in (0, None) \
                and k in ("Jumlah sel logika", "Flip-flop", "Luas sel standar (um2)", "Luas die (um2)",
                          "Daya tt nominal, total (mW)", "Buffer perbaikan timing"):
            ratio = f"{y / x:.2f}x"
        lines.append(f"{k:{w0}s}{fmt(x):>16s}{fmt(y):>16s}{ratio:>12s}")
    lines += ["", f"Corner dipakai untuk 'terburuk': {n1} tt={ca[0]} ss={ca[1]}; {n2} tt={cb[0]} ss={cb[1]}",
              "Catatan: Fmax di sini = 1000/(periode - slack reg-ke-reg), estimasi kasar tanpa jalur I/O.",
              "Catatan: daya tidak sebanding langsung karena tegangan inti berbeda (lihat baris tegangan)."]
    text = "\n".join(lines)
    print(text)
    Path("docs").mkdir(exist_ok=True)
    Path("docs/tabel_pdk.txt").write_text(text + "\n")
    print("\nTertulis: docs/tabel_pdk.txt")


if __name__ == "__main__":
    main()
