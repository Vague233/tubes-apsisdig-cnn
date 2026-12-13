// Pengukur latensi cnn_core (dibuat di Langkah 3c). Untuk tiap kernel: kirim satu frame
// 36 piksel tanpa jeda, hitung clock dari penerimaan piksel pertama sampai done terlihat,
// lalu cetak empat hasil sebagai tanda tangan. Sebelum dan sesudah pipeline, tanda tangan
// harus identik; hanya latensinya yang boleh berubah.
module tb_latensi;
  logic       clk = 1'b0;
  logic       rst_n = 1'b0, in_valid = 1'b0, in_ready, busy, done;
  logic [1:0] kernel_sel = 2'd0, rd_addr = 2'd0;
  logic [7:0] in_data = 8'd0, out_data;
  logic [7:0] res [0:3];
  int cycles = 0, t_first = 0, lat = 0;

  always #5 clk = ~clk;
  always @(posedge clk) cycles = cycles + 1;

  cnn_core dut (
    .clk(clk), .rst_n(rst_n), .kernel_sel(kernel_sel),
    .in_valid(in_valid), .in_data(in_data), .in_ready(in_ready),
    .rd_addr(rd_addr), .out_data(out_data), .busy(busy), .done(done)
  );

  initial begin
    repeat (3) @(negedge clk);
    rst_n = 1'b1;
    for (int k = 0; k < 4; k++) begin
      @(negedge clk);
      kernel_sel = k[1:0];
      in_valid   = 1'b1;
      for (int i = 0; i < 36; i++) begin
        in_data = (i * 37 + k * 11 + 5) % 256;
        while (!in_ready) @(negedge clk);
        if (i == 0) t_first = cycles;
        @(negedge clk);
      end
      in_valid = 1'b0;
      while (!done) @(negedge clk);
      lat = cycles - t_first;
      for (int a = 0; a < 4; a++) begin
        rd_addr = a[1:0];
        #1;
        res[a] = out_data;
      end
      $display("kernel %0d: latensi %0d clk, hasil %h %h %h %h",
               k, lat, res[0], res[1], res[2], res[3]);
    end
    $display("SELESAI tb_latensi");
    $finish;
  end

  initial begin
    #2000000;
    $display("TIMEOUT: FSM macet");
    $finish;
  end
endmodule
