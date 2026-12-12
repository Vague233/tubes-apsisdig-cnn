// DIBUAT OTOMATIS oleh tb/golden_cnn.py. Jangan diedit tangan.
module kernel_rom (
  input  logic        [1:0]  sel,
  output logic        [71:0] weights,
  output logic signed [15:0] bias,
  output logic        [4:0]  shamt
);
  always_comb begin
    case (sel)
      2'd0:    begin weights = 72'h0100ff0200fe0100ff; bias = 16'sd0; shamt = 5'd0; end  // sobel_x
      2'd1:    begin weights = 72'h010201000000fffeff; bias = 16'sd0; shamt = 5'd0; end  // sobel_y
      2'd2:    begin weights = 72'h00ff00ff05ff00ff00; bias = 16'sd0; shamt = 5'd0; end  // sharpen
      default: begin weights = 72'h010201020402010201; bias = 16'sd0; shamt = 5'd4; end  // blur
    endcase
  end
endmodule
