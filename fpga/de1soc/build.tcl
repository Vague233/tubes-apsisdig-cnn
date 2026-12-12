# Kompilasi penuh dari baris perintah. Jalankan dari folder fpga/de1soc:
#   quartus_sh -t build.tcl
load_package flow
project_open de1soc -revision de1soc
execute_flow -compile
project_close
puts "SELESAI: output_files/de1soc.sof. Ringkasan: python fpga/de1soc/ringkas_quartus.py (dari folder tubes)"
