# Sintesis dan implementasi out-of-context untuk Spartan-7 XC7S25CSGA225-1.
# Out-of-context = inti saja tanpa buffer I/O dan pin, setara dengan run LibreLane.
#
# Dari Vivado Tcl Shell (folder tubes):
#   cd C:/proyek/tubes
#   set argv {cnn_core 50}
#   set argc 2
#   source fpga/zero7/vivado_synth.tcl
# Atau dari Command Prompt (setelah settings64.bat):
#   vivado -mode batch -source fpga/zero7/vivado_synth.tcl -tclargs cnn_core 50
#
# Argumen: modul (cnn_core | demo_core) dan periode clock dalam ns.

if {![info exists argc] || $argc < 2} {
  puts "Pemakaian: set argv {cnn_core 50}; set argc 2; source fpga/zero7/vivado_synth.tcl"
  return -code error "argumen kurang"
}
set top    [lindex $argv 0]
set period [lindex $argv 1]
set part   xc7s25csga225-1

if {[lsearch -exact {cnn_core demo_core} $top] < 0} {
  return -code error "modul harus cnn_core atau demo_core, bukan $top"
}

set root [file normalize [file join [file dirname [file normalize [info script]]] .. ..]]
set src  [file join $root src]
set out  [file join $root fpga zero7 reports "${top}_${period}ns"]
file mkdir $out

set files {conv3x3_core.sv kernel_rom.sv cnn_core.sv}
if {$top eq "demo_core"} {
  lappend files image_rom.sv answer_rom.sv demo_core.sv
}

# Proyek di memori (tanpa .xpr): hasil hanya laporan di folder $out.
close_project -quiet
create_project -in_memory -part $part
set_property target_language Verilog [current_project]
foreach f $files {
  set p [file join $src $f]
  if {![file exists $p]} { return -code error "berkas tidak ada: $p" }
  read_verilog -sv $p
}

set xdc [file join $out clock.xdc]
set fh [open $xdc w]
puts $fh "create_clock -name clk -period $period \[get_ports clk\]"
close $fh
read_xdc -mode out_of_context $xdc

puts "=== Sintesis $top, periode $period ns, part $part ==="
synth_design -top $top -part $part -mode out_of_context
report_utilization     -file [file join $out synth_utilization.rpt]
report_timing_summary  -file [file join $out synth_timing.rpt]

puts "=== Implementasi (opt, place, route) ==="
opt_design
place_design
route_design
report_utilization     -file [file join $out impl_utilization.rpt]
report_timing_summary  -file [file join $out impl_timing.rpt]
report_power           -file [file join $out impl_power.rpt]
report_drc             -file [file join $out impl_drc.rpt]

set wns [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -setup]]
puts "WNS setelah route: $wns ns (0 atau positif = memenuhi $period ns)"
puts "SELESAI. Laporan ada di: $out"
close_project
