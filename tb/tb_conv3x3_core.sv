`timescale 1ns/1ps
// Testbench self-checking: membandingkan RTL dengan golden model.
module tb_conv3x3_core;
  localparam int N = 200;              // sama dengan N_VECTORS di golden.py

  logic               clk = 1'b0;
  logic               rst_n, start, busy, done;
  logic        [71:0] pixels, weights;
  logic signed [15:0] bias;
  logic        [4:0]  shamt;
  logic        [7:0]  result;

  logic [175:0] vec [0:N-1];
  logic [7:0]   shamt8, expected;
  int           errors = 0;

  always #5 clk = ~clk;                // periode 10 ns

  conv3x3_core dut (
    .clk(clk), .rst_n(rst_n), .start(start),
    .pixels(pixels), .weights(weights), .bias(bias), .shamt(shamt),
    .busy(busy), .done(done), .result(result)
  );

  initial begin
    $dumpfile("tb/conv3x3.vcd");
    $dumpvars(0, tb_conv3x3_core);
    $readmemh("tb/vectors.hex", vec);

    rst_n = 0; start = 0; pixels = '0; weights = '0; bias = '0; shamt = '0;
    repeat (3) @(negedge clk);
    rst_n = 1;

    for (int i = 0; i < N; i++) begin
      @(negedge clk);
      {pixels, weights, bias, shamt8, expected} = vec[i];
      shamt = shamt8[4:0];
      start = 1;
      @(negedge clk);
      start = 0;
      while (!done) @(negedge clk);
      if (result !== expected) begin
        errors++;
        $display("FAIL vektor %0d: result=%0d expected=%0d", i, result, expected);
      end
    end

    if (errors == 0) $display("PASS: %0d vektor cocok dengan golden model", N);
    else             $display("FAIL: %0d dari %0d vektor salah", errors, N);
    $finish;
  end

  initial begin                        // pengaman kalau FSM macet
    #1000000;
    $display("FAIL: timeout, sinyal done tidak muncul");
    $finish;
  end
endmodule
