"""Ringkas hasil kompilasi Quartus untuk tabel 4f.
Jalankan dari folder tubes:  python fpga/de1soc/ringkas_quartus.py
Membaca output_files/de1soc.fit.summary dan de1soc.sta.rpt, menulis docs/ringkasan_quartus.txt."""
import re
import sys
from pathlib import Path

out_dir = Path("fpga/de1soc/output_files")
fit = out_dir / "de1soc.fit.summary"
sta = out_dir / "de1soc.sta.rpt"
if not fit.exists():
    sys.exit(f"Tidak ada {fit}. Kompilasi dulu di Quartus (Ctrl+L), lalu jalankan dari folder tubes.")

vals = {}
for line in fit.read_text(errors="replace").splitlines():
    if " : " in line:
        k, v = line.split(" : ", 1)
        vals[k.strip()] = v.strip()

want = ["Fitter Status", "Quartus Prime Version", "Device", "Logic utilization (in ALMs)",
        "Total registers", "Total pins", "Total block memory bits", "Total RAM Blocks",
        "Total DSP Blocks", "Total PLLs"]
lines = ["Ringkasan Quartus, de1soc_top (cnn_core + demo_core + I/O papan) pada 50 MHz", ""]
for k in want:
    if k in vals:
        lines.append(f"{k:30s}: {vals[k]}")


def table_after(text, title, pattern):
    """Baris pertama yang cocok dengan pattern setelah judul tabel title."""
    i = text.find(title)
    if i < 0:
        return None
    for row in text[i:].splitlines()[1:40]:
        m = re.search(pattern, row)
        if m:
            return m
    return None


# Per modul dari tabel "Resource Utilization by Entity" di de1soc.fit.rpt
rpt = out_dir / "de1soc.fit.rpt"
if rpt.exists():
    t = rpt.read_text(errors="replace")
    i = t.find("Fitter Resource Utilization by Entity")
    rows = [r for r in t[i:].splitlines()[:200] if r.startswith(";")] if i >= 0 else []
    head = [c.strip() for c in rows[0].strip(";").split(";")] if rows else []

    def col(name):
        return next((j for j, h in enumerate(head) if h.startswith(name)), None)

    c_alm, c_reg, c_dsp, c_ent = col("ALMs needed"), col("Dedicated Logic Registers"), \
        col("DSP Blocks"), col("Entity Name")
    found = []
    for r in rows[1:]:
        cells = [c.strip() for c in r.strip(";").split(";")]
        if c_ent is None or len(cells) <= c_ent:
            continue
        if cells[c_ent] in ("de1soc_top", "demo_core", "cnn_core", "conv3x3_core"):
            num = lambda j: cells[j].split(" ")[0] if j is not None else "?"
            found.append(f"  {cells[c_ent]:13s} ALM {num(c_alm):>7s}   register {num(c_reg):>5s}"
                         f"   DSP {num(c_dsp)}")
    if found:
        lines += ["", "Per modul (termasuk submodul di bawahnya):"] + found

if sta.exists():
    t = sta.read_text(errors="replace")
    lines.append("")
    for model in ("Slow 1100mV 85C", "Slow 1100mV 0C", "Fast 1100mV 85C", "Fast 1100mV 0C"):
        fm = table_after(t, f"{model} Model Fmax Summary",
                         r";\s*([\d.]+)\s*MHz\s*;\s*([\d.]+)\s*MHz\s*;\s*(\S+)")
        su = table_after(t, f"{model} Model Setup Summary", r";\s*CLOCK_50\s*;\s*(-?[\d.]+)\s*;")
        parts = []
        if fm:
            parts.append(f"Fmax {fm.group(1)} MHz (restricted {fm.group(2)} MHz)")
        if su:
            parts.append(f"setup slack {su.group(1)} ns")
        if parts:
            lines.append(f"{model:18s}: " + ", ".join(parts))
    m = table_after(t, "Slow 1100mV 85C Model Fmax Summary", r";\s*([\d.]+)\s*MHz\s*;\s*([\d.]+)\s*MHz")
    if m:
        f = float(m.group(2))
        lines.append("")
        lines.append(f"Status 50 MHz (model lambat 85C): {'MEMENUHI' if f >= 50 else 'BELUM MEMENUHI'} "
                     f"(restricted Fmax {f:.1f} MHz)")
else:
    lines.append(f"\nTidak ada {sta}: Timing Analyzer belum berjalan.")

lines += ["", "Catatan: ALM Cyclone V tidak setara dengan LUT Spartan-7 atau luas sel Sky130;",
          "bandingkan tren antar-platform, bukan angka mentah."]
text = "\n".join(lines)
print(text)
Path("docs").mkdir(exist_ok=True)
Path("docs/ringkasan_quartus.txt").write_text(text + "\n")
print("\nDitulis: docs/ringkasan_quartus.txt")
