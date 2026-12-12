transcript on
if {[file exists rtl_work]} {
	vdel -lib rtl_work -all
}
vlib rtl_work
vmap work rtl_work

vlog -sv -work work +incdir+C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src {C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src/conv3x3_core.sv}
vlog -sv -work work +incdir+C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src {C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src/kernel_rom.sv}
vlog -sv -work work +incdir+C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src {C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src/cnn_core.sv}
vlog -sv -work work +incdir+C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src {C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src/image_rom.sv}
vlog -sv -work work +incdir+C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src {C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src/answer_rom.sv}
vlog -sv -work work +incdir+C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src {C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src/demo_core.sv}
vlog -sv -work work +incdir+C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src {C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/src/seg7.sv}
vlog -sv -work work +incdir+C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/fpga/de1soc {C:/Users/danar/Downloads/tubes_tahap4a_fpga/tubes/fpga/de1soc/de1soc_top.sv}

