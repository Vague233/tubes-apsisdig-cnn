"""Ringkas hasil run LibreLane dan kemas file penting ke hasil_tahap3.zip.
Jalankan dari folder tubes:
  python3 librelane/ringkas.py            # run terbaru
  python3 librelane/ringkas.py NAMA_RUN   # run tertentu, mis. RUN_2026-12-09_18-21-57"""
import csv
import json
import sys
import zipfile
from pathlib import Path

runs = sorted((p for p in Path("librelane/runs").glob("*") if p.is_dir()),
              key=lambda p: p.stat().st_mtime)
if not runs:
    raise SystemExit("Belum ada run. Jalankan: librelane librelane/config.json")
run = Path("librelane/runs") / sys.argv[1] if len(sys.argv) > 1 else runs[-1]
if not run.is_dir():
    raise SystemExit(f"Run tidak ditemukan: {run}")

out, keep = [f"Run: {run.name}"], []
metrics = run / "final" / "metrics.json"
period = "?"
for cfg in (run / "resolved.json", run / "config.json"):
    if cfg.exists():
        try:
            period = json.loads(cfg.read_text()).get("CLOCK_PERIOD", "?")
            keep.append(cfg)
            break
        except ValueError:
            pass
out.append(f"CLOCK_PERIOD: {period} ns")

if metrics.exists():
    m = json.loads(metrics.read_text())
    g = lambda k, d=None: m.get(k, d)
    bb = g("design__die__bbox")
    out.append("\n-- Ukuran dan luas --")
    if bb:
        x0, y0, x1, y1 = (float(v) for v in str(bb).split())
        out.append(f"Die               : {x1 - x0:.1f} x {y1 - y0:.1f} um  ({g('design__die__area'):.0f} um2)")
    out.append(f"Luas inti (core)  : {g('design__core__area', 0):.0f} um2")
    out.append(f"Luas sel standar  : {g('design__instance__area__stdcell', 0):.0f} um2  (tanpa filler)")
    out.append(f"Utilisasi         : {100 * g('design__instance__utilization', 0):.1f} %")
    out.append(f"Jumlah sel logika : {g('design__instance__count__stdcell', 0)}"
               f"  (sekuensial {g('design__instance__count__class:sequential_cell', 0)},"
               f" buffer perbaikan {g('design__instance__count__class:timing_repair_buffer', 0)},"
               f" di antaranya hold {g('design__instance__count__hold_buffer', 0)})")
    out.append(f"Daya total (est.) : {1000 * g('power__total', 0):.3f} mW")

    out.append("\n-- Pemeriksaan layout (harus semua OK) --")
    layout_ok = True
    for label, key in [("DRC routing", "route__drc_errors"), ("DRC Magic", "magic__drc_error__count"),
                       ("DRC KLayout", "klayout__drc_error__count"), ("LVS", "design__lvs_error__count"),
                       ("Antena", "route__antenna_violation__count")]:
        v = g(key)
        ok = v == 0
        layout_ok &= bool(ok) if v is not None else False
        out.append(f"{label:12s} {'OK' if ok else ('PERIKSA' if v is None else 'GAGAL')}  {'' if v is None else v}")

    out.append("\n-- Timing per corner (slack dalam ns; >= 0 berarti lulus) --")
    corners = sorted({k.split("corner:")[1] for k in m if k.startswith("timing__setup__ws__corner:")})
    tt_ok = all_ok = True
    for c in corners:
        s = g(f"timing__setup__ws__corner:{c}")
        h = g(f"timing__hold__ws__corner:{c}")
        ok = s is not None and s >= 0 and (h is None or h >= 0)
        all_ok &= ok
        if "tt" in c:
            tt_ok &= ok
        out.append(f"{c:20s} setup {s:8.3f}   hold {h if h is None else round(h, 3)!s:>7}   {'lulus' if ok else 'GAGAL'}")
    out.append("")
    out.append(f"Layout (DRC+LVS)      : {'LULUS' if layout_ok else 'BELUM'}")
    out.append(f"Timing corner tipikal : {'LULUS' if tt_ok else 'GAGAL'}")
    out.append(f"Timing semua corner   : {'LULUS' if all_ok else 'GAGAL (corner lambat ss belum memenuhi)'}")
    if g("design__max_slew_violation__count", 0):
        out.append(f"Catatan: {g('design__max_slew_violation__count')} pelanggaran max-slew (di corner lambat)")
    if g("timing__drv__floating__nets", 0):
        out.append(f"Catatan: {g('timing__drv__floating__nets')} net mengambang (floating), cek netlist")
    keep.append(metrics)

    # riwayat antar-run untuk bab analisis
    hist = Path("docs/riwayat_run.csv")
    hist.parent.mkdir(exist_ok=True)
    rows = list(csv.reader(hist.open())) if hist.exists() else []
    head = ["run", "periode_ns", "die_um2", "stdcell_um2", "sel", "daya_mW",
            "setup_tt_ns", "setup_ss_ns", "hold_min_ns", "drc", "lvs"]
    if not rows:
        rows = [head]
    tt = min((g(f"timing__setup__ws__corner:{c}") for c in corners if "tt" in c), default="")
    ss = min((g(f"timing__setup__ws__corner:{c}") for c in corners if "ss" in c), default="")
    new = [run.name, period, round(g("design__die__area", 0)), round(g("design__instance__area__stdcell", 0)),
           g("design__instance__count__stdcell"), round(1000 * g("power__total", 0), 3),
           tt if tt == "" else round(tt, 3), ss if ss == "" else round(ss, 3),
           round(g("timing__hold__ws", 0), 3),
           g("magic__drc_error__count"), g("design__lvs_error__count")]
    rows = [r for r in rows if r[0] != run.name] + [new]
    csv.writer(hist.open("w", newline="")).writerows(rows)
    keep.append(hist)
else:
    steps = sorted(p for p in run.iterdir() if p.is_dir() and p.name[:1].isdigit())
    steps.sort(key=lambda p: int(p.name.split("-")[0]))
    out.append("FLOW BELUM SELESAI (tidak ada final/metrics.json).")
    if steps:
        out.append(f"Berhenti di langkah: {steps[-1].name}")
        keep += [p for p in steps[-1].rglob("*") if p.suffix in (".log", ".rpt")]

for pattern in ("*.log", "**/summary.rpt", "**/*lvs*.rpt", "**/*drc*.rpt",
                "*stapostpnr/**/*.rpt", "final/nl/*.v", "final/nl/*.nl.v"):
    keep += run.glob(pattern)

text = "\n".join(out)
print(text)
Path("docs").mkdir(exist_ok=True)
Path("docs/ringkasan_librelane.txt").write_text(text + "\n")
keep = [p for p in sorted(set(keep)) if p.is_file() and p.stat().st_size < 3_000_000]
with zipfile.ZipFile("hasil_tahap3.zip", "w", zipfile.ZIP_DEFLATED) as z:
    z.write("docs/ringkasan_librelane.txt")
    for p in keep:
        z.write(p)
print(f"\nFile untuk dikirim: hasil_tahap3.zip ({len(keep) + 1} berkas)")
