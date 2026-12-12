"""Golden model: konvolusi 3x3 INT8 + bias + ReLU + geser kanan + saturasi.
Hasil file ini adalah "kunci jawaban" untuk RTL."""
import random

N_VECTORS = 200          # harus sama dengan N di testbench


def conv3x3(pixels, weights, bias, shamt):
    """pixels: 9 angka 0..255, weights: 9 angka -128..127."""
    acc = bias
    for p, w in zip(pixels, weights):
        acc += p * w                 # multiply-accumulate (MAC)
    if acc < 0:                      # ReLU
        return 0
    return min(acc >> shamt, 255)    # skala turun lalu saturasi 8 bit


def pack(values):
    """Gabungkan 9 byte jadi satu bilangan; elemen 0 di bit paling bawah."""
    word = 0
    for i, v in enumerate(values):
        word |= (v & 0xFF) << (8 * i)
    return word


def to_line(pixels, weights, bias, shamt):
    # urutan: pixels(72) weights(72) bias(16) shamt(8) expected(8) = 176 bit
    expected = conv3x3(pixels, weights, bias, shamt)
    return (f"{pack(pixels):018x}{pack(weights):018x}"
            f"{bias & 0xFFFF:04x}{shamt:02x}{expected:02x}")


def make_cases():
    one = lambda v: [v] * 9
    cases = [
        (one(0),   one(0),    0,      0),   # semua nol
        (one(255), one(127),  32767,  0),   # positif terbesar
        (one(255), one(-128), -32768, 0),   # negatif terbesar
        (one(255), one(127),  32767,  19),  # geser maksimum
        (one(0),   one(0),    -1,     0),   # ReLU: -1 jadi 0
        (one(0),   one(0),    255,    0),   # tepat 255
        (one(0),   one(0),    256,    0),   # lewat 255, saturasi
        ([10, 20, 30, 40, 50, 60, 70, 80, 90],
         [-1, 0, 1, -2, 0, 2, -1, 0, 1], 0, 0),  # kernel Sobel
    ]
    rng = random.Random(2027)        # seed tetap: hasil bisa diulang
    while len(cases) < N_VECTORS:
        pixels = [rng.randint(0, 255) for _ in range(9)]
        weights = [rng.randint(-128, 127) for _ in range(9)]
        cases.append((pixels, weights,
                      rng.randint(-4096, 4095), rng.randint(5, 10)))
    return cases


if __name__ == "__main__":
    lines = [to_line(*c) for c in make_cases()]
    with open("tb/vectors.hex", "w") as f:
        f.write("\n".join(lines) + "\n")
    results = [int(s[-2:], 16) for s in lines]
    print(f"{len(lines)} vektor ditulis ke tb/vectors.hex")
    print(f"hasil 0: {results.count(0)}, hasil 255: {results.count(255)}, "
          f"di antaranya: {sum(0 < r < 255 for r in results)}")
