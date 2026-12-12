// DIBUAT OTOMATIS oleh tb/golden_cnn.py papan. Jangan diedit tangan.

// Kunci jawaban: 4 hasil per (citra, kernel), hasil 0 di bit [7:0].
module answer_rom (
  input  logic [2:0]  img,
  input  logic [1:0]  ksel,
  output logic [31:0] ans
);
  always_comb begin
    case ({img, ksel})
      5'd0: ans = 32'h00000000;  // nol, sobel_x
      5'd1: ans = 32'h00000000;  // nol, sobel_y
      5'd2: ans = 32'h00000000;  // nol, sharpen
      5'd3: ans = 32'h00000000;  // nol, blur
      5'd4: ans = 32'h00000000;  // putih, sobel_x
      5'd5: ans = 32'h00000000;  // putih, sobel_y
      5'd6: ans = 32'hffffffff;  // putih, sharpen
      5'd7: ans = 32'hffffffff;  // putih, blur
      5'd8: ans = 32'hffffffff;  // tepi_vertikal, sobel_x
      5'd9: ans = 32'h00000000;  // tepi_vertikal, sobel_y
      5'd10: ans = 32'hff00ff00;  // tepi_vertikal, sharpen
      5'd11: ans = 32'hff3fff3f;  // tepi_vertikal, blur
      5'd12: ans = 32'h00000000;  // tepi_horizontal, sobel_x
      5'd13: ans = 32'hffffffff;  // tepi_horizontal, sobel_y
      5'd14: ans = 32'hffff0000;  // tepi_horizontal, sharpen
      5'd15: ans = 32'hffff3f3f;  // tepi_horizontal, blur
      5'd16: ans = 32'h00ff00ff;  // kotak, sobel_x
      5'd17: ans = 32'h0000ffff;  // kotak, sobel_y
      5'd18: ans = 32'hffffffff;  // kotak, sharpen
      5'd19: ans = 32'hffffffff;  // kotak, blur
      5'd20: ans = 32'h00ff00ff;  // titik, sobel_x
      5'd21: ans = 32'h0000ffff;  // titik, sobel_y
      5'd22: ans = 32'h000000ff;  // titik, sharpen
      5'd23: ans = 32'h0f1f1f3f;  // titik, blur
      5'd24: ans = 32'h38383838;  // gradasi, sobel_x
      5'd25: ans = 32'hffffffff;  // gradasi, sobel_y
      5'd26: ans = 32'hac9e6456;  // gradasi, sharpen
      5'd27: ans = 32'hac9e6456;  // gradasi, blur
      5'd28: ans = 32'hffff00ff;  // diagonal, sobel_x
      5'd29: ans = 32'hff00ffff;  // diagonal, sobel_y
      5'd30: ans = 32'hff0000ff;  // diagonal, sharpen
      5'd31: ans = 32'h5f3f3f5f;  // diagonal, blur
      default: ans = 32'h0;
    endcase
  end
endmodule
