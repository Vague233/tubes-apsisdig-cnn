// Top-level papan DE1-SoC (Cyclone V 5CSEMA5F31C6), clock 50 MHz.
// KEY0 = reset, KEY1 = jalankan satu citra.
// SW1..SW0 = kernel, SW4..SW2 = citra, SW6..SW5 = hasil ke-0..3 yang ditampilkan.
// HEX1:HEX0 = hasil RTL, HEX3:HEX2 = kunci jawaban, HEX4 = kernel, HEX5 = citra.
// LEDR9 = PASS, LEDR8 = FAIL, LEDR7 = sibuk (diperpanjang agar terlihat),
// LEDR6 = selesai, LEDR0 = detak hidup ~0,75 Hz.
// KEY2, KEY3, SW7..SW9 sengaja tidak dipakai.
module de1soc_top #(
  parameter int BLINK_BIT = 25,       // 2^26 siklus per periode = 0,75 Hz di 50 MHz
  parameter int BUSY_BITS = 23,       // LEDR7 ditahan ~2^24 siklus = 0,34 s
  parameter bit FAULT     = 1'b0      // hanya untuk uji penguji rusak di simulasi
) (
  input  logic       CLOCK_50,
  input  logic [3:0] KEY,
  input  logic [9:0] SW,
  output logic [9:0] LEDR,
  output logic [6:0] HEX0,
  output logic [6:0] HEX1,
  output logic [6:0] HEX2,
  output logic [6:0] HEX3,
  output logic [6:0] HEX4,
  output logic [6:0] HEX5
);

  // ---------- sinkronisasi masukan (2 flip-flop) ----------
  logic [1:0] key0_s, key1_s;
  logic [6:0] sw_s1, sw_s2;
  logic       key1_prev, rst_n, start;

  always_ff @(posedge CLOCK_50) begin
    key0_s <= {key0_s[0], KEY[0]};
    key1_s <= {key1_s[0], KEY[1]};
    sw_s1  <= SW[6:0];
    sw_s2  <= sw_s1;
  end

  assign rst_n = key0_s[1];           // KEY ditekan = 0 = reset

  always_ff @(posedge CLOCK_50) begin
    if (!rst_n) key1_prev <= 1'b1;
    else        key1_prev <= key1_s[1];
  end
  assign start = key1_prev && !key1_s[1];   // tepi tekan KEY1 (tombol sudah di-debounce papan)

  // ---------- inti demo ----------
  logic       busy, done, pass, fail;
  logic [7:0] res_byte, exp_byte;

  demo_core #(.FAULT(FAULT)) u_demo (
    .clk(CLOCK_50), .rst_n(rst_n), .start(start),
    .img_sel(sw_s2[4:2]), .k_sel(sw_s2[1:0]), .rd_sel(sw_s2[6:5]),
    .busy(busy), .done(done), .pass(pass), .fail(fail),
    .res_byte(res_byte), .exp_byte(exp_byte)
  );

  // ---------- lampu ----------
  logic [BLINK_BIT:0] blink;
  logic [BUSY_BITS:0] busy_hold;

  always_ff @(posedge CLOCK_50) begin
    if (!rst_n) begin
      blink     <= '0;
      busy_hold <= '0;
    end else begin
      blink <= blink + 1'b1;          // detak hidup
      if (start || busy)       busy_hold <= '1;
      else if (busy_hold != 0) busy_hold <= busy_hold - 1'b1;
    end
  end

  assign LEDR = {pass, fail, (busy || busy_hold != 0), done, 5'b00000, blink[BLINK_BIT]};

  // ---------- 7 segmen ----------
  seg7 u_h0 (.hex(res_byte[3:0]),         .seg(HEX0));
  seg7 u_h1 (.hex(res_byte[7:4]),         .seg(HEX1));
  seg7 u_h2 (.hex(exp_byte[3:0]),         .seg(HEX2));
  seg7 u_h3 (.hex(exp_byte[7:4]),         .seg(HEX3));
  seg7 u_h4 (.hex({2'b00, sw_s2[1:0]}),   .seg(HEX4));
  seg7 u_h5 (.hex({1'b0,  sw_s2[4:2]}),   .seg(HEX5));

endmodule
