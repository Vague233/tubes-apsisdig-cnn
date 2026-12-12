// Inti konvolusi 3x3 INT8 dengan satu MAC serial.
// Tanpa PLL, tanpa primitif vendor: sama untuk FPGA dan LibreLane.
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

  logic        [3:0]  idx;             // pasangan ke-0..8
  logic        [6:0]  bit_pos;
  logic        [7:0]  cur_px, cur_w;
  logic signed [16:0] px_ext, w_ext, prod;
  logic signed [19:0] prod_ext, bias_ext, acc, shifted;

  // ---------- datapath kombinasional ----------
  assign bit_pos  = {idx, 3'b000};               // idx * 8
  assign cur_px   = pixels[bit_pos +: 8];
  assign cur_w    = weights[bit_pos +: 8];
  assign px_ext   = {9'b0, cur_px};              // pixel tak bertanda
  assign w_ext    = {{9{cur_w[7]}}, cur_w};      // bobot bertanda
  assign prod     = px_ext * w_ext;
  assign prod_ext = {{3{prod[16]}}, prod};
  assign bias_ext = {{4{bias[15]}}, bias};
  assign shifted  = acc >>> shamt;               // geser aritmetik

  assign busy = (state != S_IDLE);
  assign done = (state == S_DONE);

  // ---------- control path: FSM ----------
  always_comb begin
    state_next = state;
    case (state)
      S_IDLE:  if (start)       state_next = S_MAC;
      S_MAC:   if (idx == 4'd8) state_next = S_SCALE;
      S_SCALE:                  state_next = S_DONE;
      S_DONE:                   state_next = S_IDLE;
      default:                  state_next = S_IDLE;
    endcase
  end

  always_ff @(posedge clk) begin
    if (!rst_n) state <= S_IDLE;
    else        state <= state_next;
  end

  // ---------- register datapath ----------
  always_ff @(posedge clk) begin
    if (!rst_n) begin
      idx    <= 4'd0;
      acc    <= 20'sd0;
      result <= 8'd0;
    end else begin
      case (state)
        S_IDLE: if (start) begin
          idx <= 4'd0;
          acc <= bias_ext;
        end
        S_MAC: begin
          acc <= acc + prod_ext;
          if (idx != 4'd8) idx <= idx + 4'd1;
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
