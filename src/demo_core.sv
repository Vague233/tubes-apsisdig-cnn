// Penguji mandiri di dalam chip: memberi makan cnn_core dengan citra dari ROM,
// membaca 4 hasil, dan membandingkannya dengan kunci jawaban dari golden model.
// Portabel: tanpa PLL, block RAM, atau primitif vendor (dipakai Quartus dan Vivado).
module demo_core #(
  parameter bit FAULT = 1'b0          // 1 = sengaja merusak hasil (uji penguji rusak)
) (
  input  logic       clk,
  input  logic       rst_n,           // reset sinkron, aktif rendah
  input  logic       start,           // pulsa 1 siklus; diabaikan saat sibuk
  input  logic [2:0] img_sel,         // dikunci saat start
  input  logic [1:0] k_sel,           // dikunci saat start
  input  logic [1:0] rd_sel,          // hasil ke-0..3 yang ditampilkan
  output logic       busy,
  output logic       done,
  output logic       pass,            // done dan keempat hasil cocok
  output logic       fail,            // done dan ada yang tidak cocok
  output logic [7:0] res_byte,        // hasil RTL ke-rd_sel
  output logic [7:0] exp_byte         // kunci jawaban ke-rd_sel
);

  typedef enum logic [2:0] {D_IDLE, D_FEED, D_WAIT, D_READ, D_DONE} dstate_t;
  dstate_t state;

  logic [2:0]  img_q;
  logic [1:0]  k_q, rd_cnt;
  logic [5:0]  px_idx;
  logic [7:0]  px, core_out;
  logic [7:0]  res [0:3];
  logic [31:0] ans;
  logic        core_ready, core_busy, core_done, accept, match;

  assign accept   = (state == D_FEED) && core_ready;
  assign busy     = (state == D_FEED) || (state == D_WAIT) || (state == D_READ);
  assign done     = (state == D_DONE);
  assign match    = (res[0] == ans[7:0])   && (res[1] == ans[15:8]) &&
                    (res[2] == ans[23:16]) && (res[3] == ans[31:24]);
  assign pass     = done &&  match;
  assign fail     = done && !match;
  assign res_byte = res[rd_sel];
  assign exp_byte = ans[{rd_sel, 3'b000} +: 8];

  always_ff @(posedge clk) begin
    if (!rst_n) begin
      state  <= D_IDLE;
      img_q  <= 3'd0;
      k_q    <= 2'd0;
      px_idx <= 6'd0;
      rd_cnt <= 2'd0;
      res[0] <= 8'd0;
      res[1] <= 8'd0;
      res[2] <= 8'd0;
      res[3] <= 8'd0;
    end else begin
      case (state)
        D_IDLE, D_DONE: if (start) begin
          img_q  <= img_sel;
          k_q    <= k_sel;
          px_idx <= 6'd0;
          state  <= D_FEED;
        end
        D_FEED: if (accept) begin
          if (px_idx == 6'd35) state <= D_WAIT;
          else                 px_idx <= px_idx + 6'd1;
        end
        D_WAIT: if (core_done) begin
          rd_cnt <= 2'd0;
          state  <= D_READ;
        end
        D_READ: begin
          res[rd_cnt] <= core_out ^ {7'd0, FAULT};
          rd_cnt      <= rd_cnt + 2'd1;
          if (rd_cnt == 2'd3) state <= D_DONE;
        end
        default: state <= D_IDLE;
      endcase
    end
  end

  image_rom  u_img (.img(img_q), .idx(px_idx), .px(px));
  answer_rom u_ans (.img(img_q), .ksel(k_q), .ans(ans));

  cnn_core u_core (
    .clk(clk), .rst_n(rst_n), .kernel_sel(k_q),
    .in_valid(state == D_FEED), .in_data(px), .in_ready(core_ready),
    .rd_addr(rd_cnt), .out_data(core_out), .busy(core_busy), .done(core_done)
  );

  // core_busy tidak dipakai: urutan cukup dikendalikan in_ready dan done.
  logic unused_ok;
  assign unused_ok = core_busy;

endmodule
