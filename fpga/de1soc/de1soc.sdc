# Clock papan 50 MHz (20 ns)
create_clock -name CLOCK_50 -period 20.000 [get_ports {CLOCK_50}]
derive_clock_uncertainty

# Tombol dan saklar asinkron (lewat sinkronisasi 2 flip-flop), LED dan 7 segmen
# hanya dilihat mata: jalur I/O tidak diberi batas waktu.
set_false_path -from [get_ports {KEY[*] SW[*]}]
set_false_path -to   [get_ports {LEDR[*] HEX0[*] HEX1[*] HEX2[*] HEX3[*] HEX4[*] HEX5[*]}]
