"""Golden model inti tubes: konvolusi 3x3 -> ReLU -> max-pool 2x2 pada citra 6x6.

Pemakaian (dari folder tubes):
  python3 tb/golden_cnn.py frames   # tb/frames_cnn.hex untuk regresi cnn_core (100 frame)
  python3 tb/golden_cnn.py papan    # src/image_rom.sv, src/answer_rom.sv, tb/answers.hex,
                                    # docs/tabel_cek_papan.txt
  python3 tb/golden_cnn.py rom      # cek src/kernel_rom.sv sama persis dengan model ini

Model ini meniru RTL bit demi bit: akumulator bertanda, ReLU sebelum geser,
geser kanan aritmetik, saturasi 255, max-pool dengan nilai awal 0.
"""
import random
import sys
from pathlib import Path

N_FRAMES = 100

# Bobot ditulis baris demi baris, elemen 0 = kiri atas (sama dengan urutan RTL).
KERNELS = [
    ("sobel_x", [-1, 0, 1, -2, 0, 2, -1, 0, 1], 0, 0),
    ("sobel_y", [-1, -2, -1, 0, 0, 0, 1, 2, 1], 0, 0),
    ("sharpen", [0, -1, 0, -1, 5, -1, 0, -1, 0], 0, 0),
    ("blur",    [1, 2, 1, 2, 4, 2, 1, 2, 1],    0, 4),
]


def _img(f):
    return [f(r, c) for r in range(6) for c in range(6)]


def _titik(r, c):
    return 255 if (r, c) == (2, 2) else 0


IMAGES = [
    ("nol",            _img(lambda r, c: 0)),
    ("putih",          _img(lambda r, c: 255)),
    ("tepi_vertikal",  _img(lambda r, c: 255 if c >= 3 else 0)),
    ("tepi_horizontal", _img(lambda r, c: 255 if r >= 3 else 0)),
    ("kotak",          _img(lambda r, c: 255 if 1 <= r <= 4 and 1 <= c <= 4 else 0)),
    ("titik",          _img(_titik)),
    ("gradasi",        _img(lambda r, c: 36 * r + 7 * c)),
    ("diagonal",       _img(lambda r, c: 255 if r == c else 0)),
]


def conv(window, weights, bias, shamt):
    acc = bias + sum(p * w for p, w in zip(window, weights))
    if acc < 0:
        return 0
    return min(acc >> shamt, 255)


def cnn(pixels, ksel):
    """pixels: 36 angka 0..255 baris demi baris. Hasil: 4 angka (kiri atas,
    kanan atas, kiri bawah, kanan bawah), sama dengan rd_addr 0..3."""
    _, w, b, s = KERNELS[ksel]
    pool = [0, 0, 0, 0]
    for r in range(4):
        for c in range(4):
            win = [pixels[(r + i) * 6 + c + j] for i in range(3) for j in range(3)]
            q = (r // 2) * 2 + c // 2
            pool[q] = max(pool[q], conv(win, w, b, s))
    return pool


# ---------------------------------------------------------------- frames
def make_frames():
    frames = [(k, img) for _, img in IMAGES for k in range(4)]   # 32 frame bernama
    rng = random.Random(4202)                                     # seed tetap
    extremes = [[255] * 36, [0] * 36, [rng.choice((0, 255)) for _ in range(36)]]
    for img in extremes:
        frames.append((rng.randrange(4), img))
    while len(frames) < N_FRAMES:
        frames.append((rng.randrange(4), [rng.randint(0, 255) for _ in range(36)]))
    return frames


def write_frames():
    lines = []
    for k, img in make_frames():
        res = cnn(img, k)
        # baris = ksel(8) px0..px35(8 tiap) hasil0..3(8 tiap) = 328 bit
        lines.append(f"{k:02x}" + "".join(f"{p:02x}" for p in img)
                     + "".join(f"{v:02x}" for v in res))
    Path("tb/frames_cnn.hex").write_text("\n".join(lines) + "\n")
    allres = [int(l[74 + 2 * i:76 + 2 * i], 16) for l in lines for i in range(4)]
    print(f"{len(lines)} frame ditulis ke tb/frames_cnn.hex "
          f"(hasil 0: {allres.count(0)}, 255: {allres.count(255)}, "
          f"di antaranya: {sum(0 < v < 255 for v in allres)})")


# ---------------------------------------------------------------- kernel_rom
def kernel_rom_text():
    out = ["// DIBUAT OTOMATIS oleh tb/golden_cnn.py. Jangan diedit tangan.",
           "module kernel_rom (",
           "  input  logic        [1:0]  sel,",
           "  output logic        [71:0] weights,",
           "  output logic signed [15:0] bias,",
           "  output logic        [4:0]  shamt",
           ");",
           "  always_comb begin",
           "    case (sel)"]
    for i, (name, w, b, s) in enumerate(KERNELS):
        word = 0
        for j, v in enumerate(w):
            word |= (v & 0xFF) << (8 * j)
        label = "default:" if i == 3 else f"2'd{i}:   "
        out.append(f"      {label} begin weights = 72'h{word:018x}; bias = 16'sd{b}; "
                   f"shamt = 5'd{s}; end  // {name}")
    out += ["    endcase", "  end", "endmodule", ""]
    return "\n".join(out)


def check_rom():
    now = Path("src/kernel_rom.sv").read_text()
    if now == kernel_rom_text():
        print("kernel_rom.sv identik dengan golden model (inti tidak diubah)")
        return True
    print("PERINGATAN: src/kernel_rom.sv berbeda dari golden model")
    return False


# ---------------------------------------------------------------- papan
def write_papan():
    head = "// DIBUAT OTOMATIS oleh tb/golden_cnn.py papan. Jangan diedit tangan.\n"
    rom = [head, "// 8 citra uji 6x6 untuk demo papan, piksel baris demi baris.",
           "module image_rom (", "  input  logic [2:0] img,", "  input  logic [5:0] idx,",
           "  output logic [7:0] px", ");", "  always_comb begin",
           "    case ({img, idx})"]
    for n, (name, img) in enumerate(IMAGES):
        rom.append(f"      // citra {n}: {name}")
        for i, p in enumerate(img):
            if p:                                  # piksel nol ditangani default
                rom.append(f"      9'd{n * 64 + i}: px = 8'd{p};")
    rom += ["      default: px = 8'd0;", "    endcase", "  end", "endmodule", ""]
    Path("src/image_rom.sv").write_text("\n".join(rom))

    ans = [head, "// Kunci jawaban: 4 hasil per (citra, kernel), hasil 0 di bit [7:0].",
           "module answer_rom (", "  input  logic [2:0]  img,", "  input  logic [1:0]  ksel,",
           "  output logic [31:0] ans", ");", "  always_comb begin", "    case ({img, ksel})"]
    hexl, table = [], []
    for n, (iname, img) in enumerate(IMAGES):
        for k, (kname, *_rest) in enumerate(KERNELS):
            res = cnn(img, k)
            word = sum(v << (8 * i) for i, v in enumerate(res))
            ans.append(f"      5'd{n * 4 + k}: ans = 32'h{word:08x};  // {iname}, {kname}")
            hexl.append(f"{word:08x}")
            sw = (n << 2) | k
            table.append((n, iname, k, kname, f"{sw:07b}", res))
    ans += ["      default: ans = 32'h0;", "    endcase", "  end", "endmodule", ""]
    Path("src/answer_rom.sv").write_text("\n".join(ans))
    Path("tb/answers.hex").write_text("\n".join(hexl) + "\n")

    t = ["Kunci jawaban papan DE1-SoC (dibuat oleh tb/golden_cnn.py papan)",
         "Saklar ditulis SW6..SW0 (1 = naik). SW6..SW5 = 00 menampilkan hasil ke-0;",
         "ganti dua digit pertama jadi 01, 10, 11 untuk hasil ke-1, ke-2, ke-3.",
         "Hasil ke-0 kiri atas, ke-1 kanan atas, ke-2 kiri bawah, ke-3 kanan bawah.",
         "",
         f"{'No':>2}  {'Citra':<18}{'Kernel':<9}{'SW6..SW0':<10}{'HEX5,HEX4':<11}Hasil 0, 1, 2, 3 (hex)",
         "-" * 76]
    for i, (n, iname, k, kname, sw, res) in enumerate(table, 1):
        t.append(f"{i:>2}  {f'{n} {iname}':<18}{kname:<9}{sw:<10}{f'{n}, {k}':<11}"
                 + ", ".join(f"{v:02X}" for v in res))
    t += ["", "Citra (piksel desimal, 6x6):"]
    for n, (iname, img) in enumerate(IMAGES):
        t.append(f"  {n} {iname}:")
        for r in range(6):
            t.append("    " + " ".join(f"{p:3d}" for p in img[r * 6:r * 6 + 6]))
    Path("docs").mkdir(exist_ok=True)
    Path("docs/tabel_cek_papan.txt").write_text("\n".join(t) + "\n")
    print("Ditulis: src/image_rom.sv, src/answer_rom.sv, tb/answers.hex, docs/tabel_cek_papan.txt")
    print("\nTes wajib di papan (bandingkan dengan panduan):")
    for tag, n, k in [("A", 2, 0), ("B", 5, 3), ("C", 6, 2), ("D", 7, 0), ("E", 0, 1), ("F", 1, 2)]:
        res = cnn(IMAGES[n][1], k)
        print(f"  Tes {tag}: citra {n} {IMAGES[n][0]:<14} kernel {k} {KERNELS[k][0]:<8} "
              f"SW6..SW0={(n << 2) | k:07b}  hasil " + ", ".join(f"{v:02X}" for v in res))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "frames":
        write_frames()
    elif cmd == "papan":
        write_papan()
    elif cmd == "rom":
        sys.exit(0 if check_rom() else 1)
    else:
        sys.exit(__doc__)
