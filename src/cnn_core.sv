// Inti tubes: konvolusi 3x3 -> ReLU -> max-pool 2x2 untuk citra 6x6.
// Portabel: tanpa block RAM, PLL, atau primitif vendor.
module cnn_core (
  input  logic       clk,
  input  logic       rst_n,       // reset sinkron, aktif rendah
  input  logic [1:0] kernel_sel,  // dibaca saat piksel pertama diterima
  input  logic       in_valid,
  input  logic [7:0] in_data,     // 36 piksel, baris demi baris
  output logic       in_ready,
  input  logic [1:0] rd_addr,     // pilih satu dari 4 hasil
  output logic [7:0] out_data,
  output logic       busy,
  output logic       done         // 4 hasil siap dibaca
);

  typedef enum logic [2:0] {S_LOAD, S_START, S_WAIT, S_POOL, S_DONE} state_t;
  state_t state, state_next;

  logic [119:0] sr;               // line buffer: 15 piksel terakhir
  logic [71:0]  win;              // jendela 3x3
  logic [2:0]   row, col;
  logic [1:0]   ksel_q, pool_sel;
  logic         last_win, accept;
  logic [7:0]   pool [0:3];

  logic        [71:0] k_weights;
  logic signed [15:0] k_bias;
  logic        [4:0]  k_shamt;
  logic               eng_start, eng_busy, eng_done;
  logic        [7:0]  eng_result;

  // byte 0 = piksel terbaru; mundur 6 byte = satu baris di atasnya
  assign win = {sr[7:0],    sr[15:8],    sr[23:16],     // baris bawah
                sr[55:48],  sr[63:56],   sr[71:64],     // baris tengah
                sr[103:96], sr[111:104], sr[119:112]};  // baris atas

  assign in_ready  = (state == S_LOAD);
  assign accept    = in_valid && in_ready;
  assign eng_start = (state == S_START);
  assign out_data  = pool[rd_addr];
  assign done      = (state == S_DONE);
  assign busy      = eng_busy || (state == S_START) || (state == S_WAIT)
                              || (state == S_POOL);

  // ---------- control path ----------
  always_comb begin
    state_next = state;
    case (state)
      S_LOAD:  if (accept && row >= 3'd2 && col >= 3'd2) state_next = S_START;
      S_START: state_next = S_WAIT;
      S_WAIT:  if (eng_done) state_next = S_POOL;
      S_POOL:  if (last_win) state_next = S_DONE;
               else          state_next = S_LOAD;
      S_DONE:  if (in_valid) state_next = S_LOAD;
      default: state_next = S_LOAD;
    endcase
  end

  always_ff @(posedge clk) begin
    if (!rst_n) state <= S_LOAD;
    else        state <= state_next;
  end

  // ---------- line buffer dan posisi piksel ----------
  always_ff @(posedge clk) begin
    if (!rst_n) begin
      sr       <= '0;
      row      <= 3'd0;
      col      <= 3'd0;
      ksel_q   <= 2'd0;
      pool_sel <= 2'd0;
      last_win <= 1'b0;
    end else if (accept) begin
      sr       <= {sr[111:0], in_data};
      pool_sel <= {row[2], col[2]};          // sel max-pool untuk jendela ini
      last_win <= (row == 3'd5) && (col == 3'd5);
      if (row == 3'd0 && col == 3'd0) ksel_q <= kernel_sel;
      if (col == 3'd5) begin
        col <= 3'd0;
        row <= (row == 3'd5) ? 3'd0 : row + 3'd1;
      end else begin
        col <= col + 3'd1;
      end
    end
  end

  // ---------- max-pool 2x2 ----------
  always_ff @(posedge clk) begin
    if (!rst_n || (done && in_valid)) begin  // reset atau frame baru
      pool[0] <= 8'd0;
      pool[1] <= 8'd0;
      pool[2] <= 8'd0;
      pool[3] <= 8'd0;
    end else if (state == S_POOL && eng_result > pool[pool_sel]) begin
      pool[pool_sel] <= eng_result;
    end
  end

  kernel_rom u_rom (
    .sel(ksel_q), .weights(k_weights), .bias(k_bias), .shamt(k_shamt)
  );

  conv3x3_core u_engine (
    .clk(clk), .rst_n(rst_n), .start(eng_start),
    .pixels(win), .weights(k_weights), .bias(k_bias), .shamt(k_shamt),
    .busy(eng_busy), .done(eng_done), .result(eng_result)
  );

endmodule
