`timescale 1ns/1ps
// Penguji papan: mensimulasikan de1soc_top persis seperti dipakai di DE1-SoC
// (tombol aktif rendah, saklar, LED, 7 segmen aktif rendah) lalu memeriksa:
//   - 32 kombinasi citra x kernel: LEDR9 menyala, HEX1:HEX0 = HEX3:HEX2 = golden
//     untuk keempat hasil, HEX4/HEX5 menunjukkan saklar
//   - start saat sibuk diabaikan, reset di tengah proses
//   - penguji yang sengaja dirusak (FAULT=1) harus menyalakan LEDR8
//   - dekoder 7 segmen untuk 16 digit, detak LEDR0, perpanjangan LEDR7
//   - coverage semua state FSM demo_core
module tb_de1soc_top;
  logic       clk = 1'b0;
  logic [3:0] KEY, KEY_F;
  logic [9:0] SW,  SW_F;
  logic [9:0] LEDR, LEDR_F;
  logic [6:0] HEX0, HEX1, HEX2, HEX3, HEX4, HEX5;
  logic [6:0] F0, F1, F2, F3, F4, F5;
  logic [31:0] answers [0:31];
  int errors = 0, runs = 0;
  logic [4:0] cov = 5'b0;

  always #10 clk = ~clk;             // 50 MHz

  de1soc_top #(.BLINK_BIT(4), .BUSY_BITS(6)) dut (
    .CLOCK_50(clk), .KEY(KEY), .SW(SW), .LEDR(LEDR),
    .HEX0(HEX0), .HEX1(HEX1), .HEX2(HEX2), .HEX3(HEX3), .HEX4(HEX4), .HEX5(HEX5));

  de1soc_top #(.BLINK_BIT(4), .BUSY_BITS(6), .FAULT(1'b1)) dut_rusak (
    .CLOCK_50(clk), .KEY(KEY_F), .SW(SW_F), .LEDR(LEDR_F),
    .HEX0(F0), .HEX1(F1), .HEX2(F2), .HEX3(F3), .HEX4(F4), .HEX5(F5));

  always @(posedge clk) cov[dut.u_demo.state] <= 1'b1;

  logic [3:0] hx;                    // seg7 yang sama dengan di papan, diuji 16 digit
  logic [6:0] hs;
  seg7 u_seg_uji (.hex(hx), .seg(hs));

  // ---- dekoder 7 segmen milik penguji (ditulis terpisah dari seg7.sv) ----
  localparam logic [6:0] A = 7'd1, B = 7'd2, C = 7'd4, D = 7'd8, E = 7'd16, F = 7'd32, G = 7'd64;
  function automatic logic [6:0] lit(input int d);   // segmen yang menyala untuk digit d
    case (d)
      0: lit = A|B|C|D|E|F;     1: lit = B|C;          2: lit = A|B|D|E|G;    3: lit = A|B|C|D|G;
      4: lit = B|C|F|G;         5: lit = A|C|D|F|G;    6: lit = A|C|D|E|F|G;  7: lit = A|B|C;
      8: lit = A|B|C|D|E|F|G;   9: lit = A|B|C|D|F|G;  10: lit = A|B|C|E|F|G; 11: lit = C|D|E|F|G;
      12: lit = A|D|E|F;        13: lit = B|C|D|E|G;   14: lit = A|D|E|F|G;   default: lit = A|E|F|G;
    endcase
  endfunction
  function automatic int dec(input logic [6:0] seg);  // pin aktif rendah -> digit, -1 kalau aneh
    dec = -1;
    for (int d = 0; d < 16; d++) if (~seg === lit(d)) dec = d;
  endfunction
  function automatic int byte2(input logic [6:0] hi, input logic [6:0] lo);
    int h, l;
    h = dec(hi); l = dec(lo);
    byte2 = (h < 0 || l < 0) ? -1 : h * 16 + l;
  endfunction

  task automatic press(input int k);   // tekan lalu lepas satu tombol
    KEY[k] = 1'b0; repeat (5) @(posedge clk); #1 KEY[k] = 1'b1; repeat (3) @(posedge clk); #1;
  endtask

  task automatic wait_led(input int bitn, input logic val, input int what);
    int t;
    t = 0;
    while (LEDR[bitn] !== val && t < 5000) begin @(posedge clk); #1; t++; end
    if (LEDR[bitn] !== val) begin errors++; $display("FAIL proses %0d: LEDR%0d tidak jadi %b", what, bitn, val); end
  endtask

  task automatic set_sw(input int img, input int k, input int rd);
    SW = {3'b000, rd[1:0], img[2:0], k[1:0]};
    repeat (3) @(posedge clk); #1;     // lewat sinkronisasi 2 flip-flop
  endtask

  // Periksa keempat hasil di 7 segmen terhadap golden untuk (img, k).
  task automatic check_run(input int img, input int k, input int sw_img, input int sw_k);
    bit ok;
    int r, e, got_hex, exp_hex;
    ok = (LEDR[9] === 1'b1) && (LEDR[8] === 1'b0) && (LEDR[6] === 1'b1);
    if (!ok) $display("FAIL proses %0d (citra %0d kernel %0d): lampu LEDR9..6 = %b", runs + 1, img, k, LEDR[9:6]);
    for (r = 0; r < 4; r++) begin
      set_sw(sw_img, sw_k, r);
      e = (answers[img * 4 + k] >> (8 * r)) & 8'hFF;
      got_hex = byte2(HEX1, HEX0);
      exp_hex = byte2(HEX3, HEX2);
      if (got_hex != e || exp_hex != e) begin
        ok = 0;
        $display("FAIL proses %0d (citra %0d kernel %0d) hasil %0d: HEX1:HEX0=%0h HEX3:HEX2=%0h golden=%02h", runs + 1, img, k, r, got_hex, exp_hex, e);
      end
    end
    if (dec(HEX5) != sw_img || dec(HEX4) != sw_k) begin
      ok = 0; $display("FAIL proses %0d: HEX5,HEX4 = %0d,%0d (saklar %0d,%0d)", runs + 1, dec(HEX5), dec(HEX4), sw_img, sw_k);
    end
    runs++;
    if (!ok) errors++;
  endtask

  task automatic run(input int img, input int k);
    set_sw(img, k, 0);
    press(1);
    wait_led(6, 1'b1, runs + 1);
  endtask

  initial begin
    bit ok, seen0, seen1;
    int saved;
    logic [6:0] s;
    $readmemh("tb/answers.hex", answers);
    KEY = 4'b1110; KEY_F = 4'b1110; SW = '0; SW_F = '0;   // KEY0 ditekan saat menyala
    repeat (5) @(posedge clk);
    #1 KEY = 4'b1111; KEY_F = 4'b1111;
    repeat (3) @(posedge clk); #1;

    // ---- keadaan setelah reset ----
    if (LEDR[9:6] !== 4'b0000 || byte2(HEX1, HEX0) != 0) begin
      errors++; $display("FAIL: keadaan awal salah, LEDR9..6=%b", LEDR[9:6]);
    end

    // ---- 32 kombinasi ----
    for (int img = 0; img < 8; img++)
      for (int k = 0; k < 4; k++) begin
        run(img, k);
        check_run(img, k, img, k);
      end
    $display("32 kombinasi diperiksa, kesalahan sejauh ini: %0d", errors);

    // ---- start saat sibuk diabaikan ----
    saved = errors;
    set_sw(5, 3, 0);                   // titik, blur
    press(1);
    if (dut.u_demo.busy !== 1'b1) begin errors++; $display("FAIL: demo tidak sibuk setelah KEY1"); end
    set_sw(6, 2, 0);                   // ganti ke gradasi, sharpen, lalu tekan lagi saat sibuk
    KEY[1] = 1'b0; repeat (5) @(posedge clk); #1;
    if (dut.u_demo.busy !== 1'b1) begin errors++; $display("FAIL: tes start-sibuk terlambat"); end
    KEY[1] = 1'b1;
    wait_led(6, 1'b1, runs + 1);
    check_run(5, 3, 6, 2);   // hasil tetap milik titik/blur, HEX5/HEX4 ikut saklar
    if (errors == saved) $display("PASS start saat sibuk diabaikan");

    // ---- reset di tengah proses ----
    saved = errors;
    set_sw(6, 2, 0);
    press(1);
    repeat (40) @(posedge clk); #1;
    if (dut.u_demo.busy !== 1'b1) begin errors++; $display("FAIL: tidak sibuk sebelum reset"); end
    press(0);
    if (LEDR[9] !== 1'b0 || LEDR[8] !== 1'b0 || LEDR[6] !== 1'b0 || byte2(HEX1, HEX0) != 0) begin
      errors++; $display("FAIL: reset di tengah proses tidak membersihkan keadaan");
    end
    run(6, 2);
    check_run(6, 2, 6, 2);
    if (errors == saved) $display("PASS reset di tengah proses");

    // ---- penguji rusak harus ditolak ----
    SW_F = {3'b000, 2'd0, 3'd2, 2'd0};  // tes A pada salinan rusak
    repeat (3) @(posedge clk);
    #1 KEY_F[1] = 1'b0; repeat (5) @(posedge clk); #1 KEY_F[1] = 1'b1;
    begin : tunggu
      int t; t = 0;
      while (LEDR_F[6] !== 1'b1 && t < 5000) begin @(posedge clk); #1; t++; end
    end
    if (LEDR_F[8] === 1'b1 && LEDR_F[9] === 1'b0 && byte2(F1, F0) == 8'hFE && byte2(F3, F2) == 8'hFF)
      $display("PASS penguji rusak ditolak (LEDR8 menyala, HEX1:HEX0=FE, HEX3:HEX2=FF)");
    else begin
      errors++; $display("FAIL: penguji rusak tidak terdeteksi, LEDR9..8=%b", LEDR_F[9:8]);
    end

    // ---- dekoder 7 segmen ----
    ok = 1;
    for (int d = 0; d < 16; d++) begin
      hx = d[3:0];
      #1 s = hs;
      if (~s !== lit(d)) begin ok = 0; $display("FAIL seg7 digit %0h: pin=%b", d, s); end
    end
    if (ok) $display("PASS seg7: 16 digit benar, aktif rendah");
    else errors++;

    // ---- LEDR0 berdetak, LEDR7 diperpanjang ----
    seen0 = 0; seen1 = 0;
    repeat (80) begin @(posedge clk); #1; if (LEDR[0]) seen1 = 1; else seen0 = 1; end
    if (!(seen0 && seen1)) begin errors++; $display("FAIL: LEDR0 tidak berkedip"); end
    run(1, 2);
    if (LEDR[7] !== 1'b1) begin errors++; $display("FAIL: LEDR7 tidak diperpanjang setelah selesai"); end
    repeat (200) @(posedge clk); #1;
    if (LEDR[7] !== 1'b0) begin errors++; $display("FAIL: LEDR7 tidak padam"); end
    check_run(1, 2, 1, 2);

    $display("coverage FSM demo_core: %b (5 state)", cov);
    if (cov != 5'b11111) begin errors++; $display("FAIL: ada state demo_core yang tidak dikunjungi"); end
    if (errors == 0)
      $display("HASIL AKHIR: PASS (%0d proses, penguji rusak ditolak, start-sibuk, reset, seg7, coverage FSM)", runs);
    else
      $display("HASIL AKHIR: FAIL (%0d kesalahan)", errors);
    $finish;
  end

  initial begin
    #20000000;
    $display("HASIL AKHIR: FAIL (timeout)");
    $finish;
  end
endmodule
