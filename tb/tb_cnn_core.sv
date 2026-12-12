`timescale 1ns/1ps
// Regresi inti lama (cnn_core tahap 3, tidak diubah):
//   100 frame dari golden model, jeda in_valid acak, kernel_sel diacak setelah
//   piksel pertama (harus sudah terkunci), 5 uji reset di titik berbeda,
//   coverage semua state FSM cnn_core dan conv3x3_core.
module tb_cnn_core;
  localparam int N = 100;              // sama dengan N_FRAMES di golden_cnn.py

  logic       clk = 1'b0;
  logic       rst_n, in_valid, in_ready, busy, done;
  logic [1:0] kernel_sel, rd_addr;
  logic [7:0] in_data, out_data;

  logic [327:0] vec [0:N-1];
  logic [7:0]   px  [0:35];
  logic [7:0]   exp_r [0:3];
  logic [1:0]   ks;
  int           errors = 0, frames_ok = 0, resets_ok = 0;
  logic [4:0]   cov_core = 5'b0;     // state cnn_core yang pernah dikunjungi
  logic [3:0]   cov_eng  = 4'b0;     // state conv3x3_core

  always #5 clk = ~clk;

  cnn_core dut (
    .clk(clk), .rst_n(rst_n), .kernel_sel(kernel_sel),
    .in_valid(in_valid), .in_data(in_data), .in_ready(in_ready),
    .rd_addr(rd_addr), .out_data(out_data), .busy(busy), .done(done)
  );

  always @(posedge clk) begin
    cov_core[dut.state]          <= 1'b1;
    cov_eng[dut.u_engine.state]  <= 1'b1;
  end

  task automatic unpack(input int f);
    logic [327:0] v;
    v  = vec[f];
    ks = v[327:320];
    for (int i = 0; i < 36; i++) px[i]    = v[319 - 8*i -: 8];
    for (int i = 0; i < 4;  i++) exp_r[i] = v[31 - 8*i -: 8];
  endtask

  // Kirim n piksel pertama dari frame yang sudah di-unpack (n=36: satu frame).
  task automatic feed(input int n, input bit gaps);
    int i;
    bit acc;
    i = 0;
    while (i < n) begin
      @(negedge clk);                  // ubah masukan di tepi turun
      in_valid   = gaps ? ($urandom % 4 != 0) : 1'b1;
      in_data    = in_valid ? px[i] : $urandom;
      kernel_sel = (i == 0) ? ks : $urandom;   // setelah piksel 0 harus diabaikan
      #1 acc = in_valid && in_ready;   // handshake dilihat sebelum tepi naik
      @(posedge clk);
      if (acc) i++;
    end
    @(negedge clk);
    in_valid = 1'b0;
  endtask

  task automatic wait_done(input int f);
    int t;
    t = 0;
    while (!done && t < 2000) begin @(posedge clk); #1; t++; end
    if (!done) begin
      errors++;
      $display("FAIL frame %0d: done tidak muncul", f);
    end
  endtask

  task automatic check(input int f);
    bit ok;
    ok = 1;
    for (int r = 0; r < 4; r++) begin
      rd_addr = r[1:0];
      #1;
      if (out_data !== exp_r[r]) begin
        ok = 0;
        $display("FAIL frame %0d hasil %0d: RTL=%02h golden=%02h", f, r, out_data, exp_r[r]);
      end
    end
    if (busy !== 1'b0) begin ok = 0; $display("FAIL frame %0d: busy masih 1 saat done", f); end
    if (ok) frames_ok++; else errors++;
  endtask

  // reset sinkron selama 2 siklus, lalu periksa keadaan awal
  task automatic do_reset(input int where);  // where = nomor uji reset 1..5
    bit ok;
    rst_n = 1'b0; in_valid = 1'b0;
    repeat (2) @(posedge clk);
    #1;
    ok = (done === 1'b0) && (busy === 1'b0) && (in_ready === 1'b1);
    for (int r = 0; r < 4; r++) begin
      rd_addr = r[1:0];
      #1;
      if (out_data !== 8'd0) ok = 0;
    end
    rst_n = 1'b1;
    if (ok) resets_ok++;
    else begin
      errors++;
      $display("FAIL uji reset %0d: keadaan setelah reset salah (done=%b busy=%b in_ready=%b)",
               where, done, busy, in_ready);
    end
  endtask

  initial begin
    $readmemh("tb/frames_cnn.hex", vec);
    rst_n = 1'b0; in_valid = 1'b0; in_data = 8'd0; kernel_sel = 2'd0; rd_addr = 2'd0;
    repeat (3) @(posedge clk);
    #1 rst_n = 1'b1;

    for (int f = 0; f < N; f++) begin
      unpack(f);
      // Uji reset di lima titik: 1 tengah pemuatan, 2 saat mesin menghitung, 3 saat done,
      // 4 sebelum piksel terakhir, 5 saat max-pool. Setelah reset frame diulang utuh.
      if (f == 10) begin feed(5, 1'b1);  do_reset(1); end
      if (f == 20) begin feed(15, 1'b0); repeat (3) @(posedge clk); #1;
                         do_reset(2); end
      if (f == 30) begin feed(36, 1'b0); wait_done(f); do_reset(3); end
      if (f == 40) begin feed(35, 1'b1); do_reset(4); end
      if (f == 50) begin
        feed(23, 1'b0);                // jendela terakhir baris kedua: state S_POOL
        while (dut.state != 3'd3) begin @(posedge clk); #1; end
        do_reset(5);
      end
      feed(36, (f % 3) != 0);          // dua pertiga frame dengan jeda acak
      wait_done(f);
      check(f);
      repeat ($urandom % 5) @(posedge clk);   // jeda antar-frame bervariasi (termasuk 0)
      #1;
    end

    $display("frame cocok    : %0d dari %0d", frames_ok, N);
    $display("uji reset lulus: %0d dari 5", resets_ok);
    $display("coverage FSM   : cnn_core %b (5 state), conv3x3_core %b (4 state)", cov_core, cov_eng);
    if (cov_core != 5'b11111 || cov_eng != 4'b1111) begin
      errors++;
      $display("FAIL: ada state FSM yang tidak pernah dikunjungi");
    end
    if (errors == 0 && frames_ok == N && resets_ok == 5)
      $display("HASIL AKHIR: PASS (%0d frame, 5 uji reset, coverage FSM lengkap)", N);
    else
      $display("HASIL AKHIR: FAIL (%0d kesalahan)", errors);
    $finish;
  end

  initial begin
    #5000000;
    $display("HASIL AKHIR: FAIL (timeout)");
    $finish;
  end
endmodule
