"""Ringkas laporan Vivado untuk tabel 4f.
Jalankan dari folder tubes:
  python fpga/zero7/ringkas_vivado.py cnn_core 50    # satu run
  python fpga/zero7/ringkas_vivado.py                # semua run di fpga/zero7/reports
Menulis docs/ringkasan_vivado_<modul>_<periode>ns.txt."""
import re
import sys
from pathlib import Path

base = Path("fpga/zero7/reports")
ROWS = [("Slice LUTs", "LUT"), ("Slice Registers", "register (FF)"),
        ("Block RAM Tile", "blok BRAM"), ("DSPs", "DSP48E1")]


def util(path):
    vals = {}
    if not path.exists():
        return vals
    for line in path.read_text(errors="replace").splitlines():
        for key, _ in ROWS:
            m = re.match(r"\|\s*" + re.escape(key) + r"\*?\s*\|\s*([\d.]+)\s*\|", line)
            if m and key not in vals:
                vals[key] = m.group(1)
    return vals


def wns(path):
    if not path.exists():
        return None
    lines = path.read_text(errors="replace").splitlines()
    for i, line in enumerate(lines):
        if "WNS(ns)" in line and "TNS(ns)" in line:
            for row in lines[i + 1:i + 5]:
                tok = row.split()
                if tok and re.fullmatch(r"-?[\d.]+|inf", tok[0]):
                    return tok[0]
    return None


def one(run):
    top, per = run.name.rsplit("_", 1)
    per = per[:-2] if per.endswith("ns") else per
    s, i = util(run / "synth_utilization.rpt"), util(run / "impl_utilization.rpt")
    ws, wi = wns(run / "synth_timing.rpt"), wns(run / "impl_timing.rpt")
    out = [f"Ringkasan Vivado: {top}, XC7S25CSGA225-1, periode {per} ns "
           f"({1000 / float(per):.0f} MHz), out-of-context", "",
           f"{'Besaran':16s}{'sintesis':>10s}{'implementasi':>14s}"]
    for key, label in ROWS:
        out.append(f"{label:16s}{s.get(key, '-'):>10s}{i.get(key, '-'):>14s}")
    out.append(f"{'WNS (ns)':16s}{ws or '-':>10s}{wi or '-':>14s}")
    if wi is not None and wi != "inf":
        ok = float(wi) >= 0
        fmax = 1000 / (float(per) - float(wi)) if float(per) - float(wi) > 0 else 0
        out += ["", f"Status: {'MEMENUHI' if ok else 'BELUM MEMENUHI'} {per} ns setelah route; "
                f"perkiraan Fmax = 1000/(periode - WNS) = {fmax:.0f} MHz"]
    elif not i:
        out += ["", "Implementasi belum ada: cek log Vivado (impl_*.rpt tidak ditemukan)."]
    text = "\n".join(out)
    print(text + "\n")
    Path("docs").mkdir(exist_ok=True)
    Path(f"docs/ringkasan_vivado_{top}_{per}ns.txt").write_text(text + "\n")


if len(sys.argv) >= 3:
    runs = [base / f"{sys.argv[1]}_{sys.argv[2]}ns"]
else:
    runs = sorted(p for p in base.glob("*_*ns") if p.is_dir())
if not runs or not runs[0].is_dir():
    sys.exit(f"Tidak ada laporan di {runs[0] if runs else base}. Jalankan vivado_synth.tcl dulu.")
for r in runs:
    one(r)
