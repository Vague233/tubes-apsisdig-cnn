// Inti konvolusi 3x3 INT8 dengan satu MAC serial, versi PIPELINE 3 tahap (Tahap 3c).
// Tanpa PLL, tanpa primitif vendor: sama untuk FPGA dan LibreLane.
//
// Tahap 1: pilih pasangan piksel dan bobot ke-idx      -> px_q, w_q
// Tahap 2: kalikan                                      -> prod_q
// Tahap 3: tambahkan ke akumulator                      -> acc
// Hasil angka identik dengan versi asli; hanya waktunya yang bergeser: S_MAC kini
// berlangsung 11 clock (9 pasangan masuk + 2 clock mengosongkan pipeline), jadi satu
// jendela 2 clock lebih lama dan satu frame (16 jendela) 32 clock lebih lama.
module conv3x3_core (
  input  logic               clk,
  input  logic               rst_n,    // reset sinkron, aktif rendah
  input  logic               start,
  input  logic        [71:0] pixels,   // 9 x uint8, elemen 0 di bit [7:0]
  input  logic        [71:0] weights,  // 9 x int8,  elemen 0 di bit [7:0]
  input  logic signed [15:0] bias,
  input  logic        [4:0]  shamt,    // jumlah geser kanan
  output logic               busy,
  output logic               done,     // tinggi 1 siklus saat result siap
  output logic        [7:0]  result
);

  typedef enum logic [1:0] {S_IDLE, S_MAC, S_SCALE, S_DONE} state_t;
  state_t state, state_next;

  logic        [3:0]  idx;             // 0..10: 9 pasangan masuk + 2 clock pengosongan
  logic        [6:0]  bit_pos;
  logic        [95:0] pix_pad, w_pad;  // dilebarkan: idx 9 dan 10 terbaca nol, bukan x
  logic        [7:0]  cur_px, cur_w;
  logic        [7:0]  px_q, w_q;       // register tahap 1
  logic signed [16:0] px_ext, w_ext, prod;
  logic signed [16:0] prod_q;          // register tahap 2
  logic signed [19:0] prod_ext, bias_ext, acc, shifted;
  logic               v1, v2;          // data di tahap 1 dan tahap 2 sah

  // ---------- datapath kombinasional ----------
  assign bit_pos  = {idx, 3'b000};               // idx * 8
  assign pix_pad  = {24'b0, pixels};
  assign w_pad    = {24'b0, weights};
  assign cur_px   = pix_pad[bit_pos +: 8];
  assign cur_w    = w_pad[bit_pos +: 8];
  assign px_ext   = {9'b0, px_q};                // pixel tak bertanda
  assign w_ext    = {{9{w_q[7]}}, w_q};          // bobot bertanda
  assign prod     = px_ext * w_ext;
  assign prod_ext = {{3{prod_q[16]}}, prod_q};
  assign bias_ext = {{4{bias[15]}}, bias};
  assign shifted  = acc >>> shamt;               // geser aritmetik

  assign busy = (state != S_IDLE);
  assign done = (state == S_DONE);

  // ---------- control path: FSM ----------
  always_comb begin
    state_next = state;
    case (state)
      S_IDLE:  if (start)        state_next = S_MAC;
      S_MAC:   if (idx == 4'd10) state_next = S_SCALE;
      S_SCALE:                   state_next = S_DONE;
      S_DONE:                    state_next = S_IDLE;
      default:                   state_next = S_IDLE;
    endcase
  end

  always_ff @(posedge clk) begin
    if (!rst_n) state <= S_IDLE;
    else        state <= state_next;
  end

  // ---------- register pipeline (tanpa reset: keabsahan dijaga v1 dan v2) ----------
  always_ff @(posedge clk) begin
    px_q   <= cur_px;
    w_q    <= cur_w;
    prod_q <= prod;
  end

  // ---------- penanda sah dan register datapath ----------
  always_ff @(posedge clk) begin
    if (!rst_n) begin
      idx    <= 4'd0;
      acc    <= 20'sd0;
      result <= 8'd0;
      v1     <= 1'b0;
      v2     <= 1'b0;
    end else begin
      v1 <= (state == S_MAC) && (idx <= 4'd8);     // hanya 9 pasangan pertama sah
      v2 <= v1;
      case (state)
        S_IDLE: if (start) begin
          idx <= 4'd0;
          acc <= bias_ext;
        end
        S_MAC: begin
          if (v2) acc <= acc + prod_ext;
          if (idx != 4'd10) idx <= idx + 4'd1;
        end
        S_SCALE: begin
          if (acc[19])                  result <= 8'd0;    // ReLU
          else if (shifted > 20'sd255)  result <= 8'd255;  // saturasi
          else                          result <= shifted[7:0];
        end
        default: ;
      endcase
    end
  end

endmodule
