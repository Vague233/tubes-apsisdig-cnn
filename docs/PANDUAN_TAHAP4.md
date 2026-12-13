# Tahap 4: prototipe di DE1-SoC dan sintesis XC7S25

Inti `cnn_core` (dengan `conv3x3_core` dan `kernel_rom`) sama byte demi byte dengan yang lewat
LibreLane di tahap 3. Bagian 7 notebook memeriksanya dengan SHA-256.

## Isi folder

| Folder / berkas | Isi |
| --- | --- |
| `src/conv3x3_core.sv`, `kernel_rom.sv`, `cnn_core.sv` | inti tahap 3, tidak diubah |
| `src/demo_core.sv` | penguji di dalam chip: citra dari ROM ke cnn_core, 4 hasil dibandingkan dengan kunci jawaban |
| `src/image_rom.sv`, `src/answer_rom.sv` | dibuat `tb/golden_cnn.py papan`: 8 citra dan 32 kunci jawaban |
| `src/seg7.sv` | dekoder 7 segmen aktif rendah |
| `fpga/de1soc/` | `de1soc_top.sv`, proyek Quartus (`de1soc.qpf/.qsf/.sdc`), `build.tcl`, `ringkas_quartus.py` |
| `fpga/zero7/` | `vivado_synth.tcl` (XC7S25CSGA225-1, out-of-context), `ringkas_vivado.py` |
| `tb/` | golden model, regresi inti, penguji papan |
| `tools/cek_konsistensi.py` | pin, port, berkas, dan hash inti |
| `librelane/` | konfigurasi tahap 3 (untuk kelengkapan) |
| `docs/tabel_cek_papan.txt` | kunci jawaban 32 kombinasi untuk tes di papan |

## Baris yang harus muncul di Colab

| Bagian | Baris |
| --- | --- |
| 2 | `PASS: 200 vektor cocok dengan golden model` (mesin konvolusi tahap 1) |
| 2 | `HASIL AKHIR: PASS (100 frame, 5 uji reset, coverage FSM lengkap)` |
| 4 | `PASS start saat sibuk diabaikan` |
| 4 | `PASS penguji rusak ditolak (LEDR8 menyala, HEX1:HEX0=FE, HEX3:HEX2=FF)` |
| 4 | `HASIL AKHIR: PASS (35 proses, penguji rusak ditolak, start-sibuk, reset, seg7, coverage FSM)` |
| 6 | `LINT BERSIH cnn_core`, `LINT BERSIH demo_core`, `LINT BERSIH de1soc_top (...)` |
| 7 | `KONSISTENSI OK: 67 pin unik, port top-level cocok, semua berkas sumber ada` |

35 proses = 32 kombinasi + uji start-sibuk + proses setelah reset + uji lampu.

## Operasi papan

KEY0 = reset, KEY1 = jalankan. SW1..SW0 kernel (0 sobel_x, 1 sobel_y, 2 sharpen, 3 blur),
SW4..SW2 citra (0 nol, 1 putih, 2 tepi_vertikal, 3 tepi_horizontal, 4 kotak, 5 titik, 6 gradasi,
7 diagonal), SW6..SW5 hasil ke-0..3. HEX1:HEX0 hasil RTL, HEX3:HEX2 kunci jawaban, HEX4 kernel,
HEX5 citra. LEDR9 PASS, LEDR8 FAIL, LEDR7 sibuk (ditahan ~0,3 s agar terlihat), LEDR6 selesai,
LEDR0 berkedip ~0,75 Hz.

| Tes | Citra, kernel | SW6..SW0 | Hasil ke-0, 1, 2, 3 |
| --- | --- | --- | --- |
| A | 2 tepi_vertikal, sobel_x | 0001000 | FF, FF, FF, FF |
| B | 5 titik, blur | 0010111 | 3F, 1F, 1F, 0F |
| C | 6 gradasi, sharpen | 0011010 | 56, 64, 9E, AC |
| D | 7 diagonal, sobel_x | 0011100 | FF, 00, FF, FF |
| E | 0 nol, sobel_y | 0000001 | 00, 00, 00, 00 |
| F | 1 putih, sharpen | 0000110 | FF, FF, FF, FF |

## Vivado (XC7S25)

Dari Vivado 2025.2 Tcl Shell:

    cd C:/proyek/tubes
    set argv {cnn_core 50}
    set argc 2
    source fpga/zero7/vivado_synth.tcl

Ulangi untuk `{demo_core 50}` dan `{cnn_core 10}`. Laporan di `fpga/zero7/reports/<modul>_<periode>ns/`.
Ringkasan: `python fpga/zero7/ringkas_vivado.py` dari folder tubes.
