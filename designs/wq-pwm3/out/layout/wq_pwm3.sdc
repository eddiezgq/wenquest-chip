###############################################################################
# Created by write_sdc
###############################################################################
current_design wq_pwm3
###############################################################################
# Timing Constraints
###############################################################################
create_clock -name clk -period 20.0000 [get_ports {clk}]
set_clock_transition 0.1500 [get_clocks {clk}]
set_clock_uncertainty 0.2500 clk
set_propagated_clock [get_clocks {clk}]
set_input_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {cs_n}]
set_input_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {fault_n}]
set_input_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {mosi}]
set_input_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {rst_n}]
set_input_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {sclk}]
set_output_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {ah}]
set_output_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {al}]
set_output_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {bh}]
set_output_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {bl}]
set_output_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {ch}]
set_output_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {cl}]
set_output_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {irq_n}]
set_output_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {miso}]
###############################################################################
# Environment
###############################################################################
set_load -pin_load 0.0334 [get_ports {ah}]
set_load -pin_load 0.0334 [get_ports {al}]
set_load -pin_load 0.0334 [get_ports {bh}]
set_load -pin_load 0.0334 [get_ports {bl}]
set_load -pin_load 0.0334 [get_ports {ch}]
set_load -pin_load 0.0334 [get_ports {cl}]
set_load -pin_load 0.0334 [get_ports {irq_n}]
set_load -pin_load 0.0334 [get_ports {miso}]
set_driving_cell -lib_cell sky130_fd_sc_hd__clkinv_2 -pin {Y} -input_transition_rise 0.0000 -input_transition_fall 0.0000 [get_ports {clk}]
set_driving_cell -lib_cell sky130_fd_sc_hd__inv_2 -pin {Y} -input_transition_rise 0.0000 -input_transition_fall 0.0000 [get_ports {cs_n}]
set_driving_cell -lib_cell sky130_fd_sc_hd__inv_2 -pin {Y} -input_transition_rise 0.0000 -input_transition_fall 0.0000 [get_ports {fault_n}]
set_driving_cell -lib_cell sky130_fd_sc_hd__inv_2 -pin {Y} -input_transition_rise 0.0000 -input_transition_fall 0.0000 [get_ports {mosi}]
set_driving_cell -lib_cell sky130_fd_sc_hd__inv_2 -pin {Y} -input_transition_rise 0.0000 -input_transition_fall 0.0000 [get_ports {rst_n}]
set_driving_cell -lib_cell sky130_fd_sc_hd__inv_2 -pin {Y} -input_transition_rise 0.0000 -input_transition_fall 0.0000 [get_ports {sclk}]
set_timing_derate -early 0.9500
set_timing_derate -late 1.0500
###############################################################################
# Design Rules
###############################################################################
set_max_transition 0.7500 [current_design]
set_max_capacitance 0.2000 [current_design]
set_max_fanout 10.0000 [current_design]
