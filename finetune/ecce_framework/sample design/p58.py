from skidl import *

# Task 58: VOLTAGE_SUPERVISOR
# TPS3808 voltage supervisor and watchdog reset circuit
# Monitors 3.3V rail with adjustable threshold and delay

# --- Nets ---
vdd    = Net("VDD")       # 3.3V supply
gnd    = Net("GND")       # ground
sense  = Net("SENSE")     # monitored voltage rail
reset  = Net("RESET")     # reset output (active low, open-drain)

# Internal nets
ct_net = Net("CT_NET")    # timing capacitor node
mr_net = Net("MR_NET")    # manual reset node
btn_a  = Net("BTN_A")     # button bottom (goes to GND via button model)

# Templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# --- TPS3808 ---
# Pin mapping: 1 ~{RESET}, 2 GND, 3 ~{MR}, 4 CT, 5 SENSE, 6 VDD
u1 = Part("test", "TPS3808", footprint="test:TPS3808")

# Pin 1: ~{RESET} - open-drain output, needs pullup resistor
reset += u1[1]
r_rst = R_0805(value="10k")
vdd   += r_rst[1]
reset += r_rst[2]

# Pin 2: GND
gnd += u1[2]

# Pin 3: ~{MR} - manual reset input (active low)
# 10k pullup to VDD, with a pushbutton (modeled as resistor) to GND
mr_net += u1[3]
r_mr = R_0805(value="10k")
vdd    += r_mr[1]
mr_net += r_mr[2]

# Model pushbutton as a high-value resistor (open = very high R, simulates button not pressed)
r_btn = R_0805(value="1M")
mr_net += r_btn[1]
gnd    += r_btn[2]

# Pin 4: CT - timing capacitor to GND for delay programming
# 100nF gives approximately 200ms reset delay
ct_net += u1[4]
c_ct = C_0805(value="100nF")
ct_net += c_ct[1]
gnd    += c_ct[2]

# Pin 5: SENSE - voltage sense input
# Connected to monitored rail via resistor divider for adjustable threshold
# For TPS3808G01 (adjustable version): use divider to set threshold
# Rtop from monitored rail, Rbot to GND, midpoint to SENSE
# For 3.3V rail with VIT=0.405V: Rtop=715k, Rbot=100k
r_top = R_0805(value="715k")
r_bot = R_0805(value="100k")
sense  += r_top[1]
u1[5]  += r_top[2], r_bot[1]
gnd    += r_bot[2]

# Pin 6: VDD - supply with bypass cap
vdd += u1[6]
c_vdd = C_0805(value="100nF")
vdd += c_vdd[1]
gnd += c_vdd[2]

# Connect SENSE net to VDD (monitoring the 3.3V supply itself)
vdd += sense

ERC()
