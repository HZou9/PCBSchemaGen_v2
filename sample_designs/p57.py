from skidl import *

# Task 57: STEPPER_DRIVER_FULL
# DRV8825 stepper motor driver with TPS54302 3.3V buck for logic supply
# Motor voltage: 12V (VMOT), Logic: 3.3V from buck

# --- Nets ---
vdd   = Net("VDD")       # 3.3V logic supply (from TPS54302)
gnd   = Net("GND")       # common ground
vmot  = Net("VMOT")      # 12V motor supply
step  = Net("STEP")      # step input from MCU
dir_n = Net("DIR")       # direction input from MCU

# Motor outputs
a1    = Net("A1")
a2    = Net("A2")
b1    = Net("B1")
b2    = Net("B2")

# Internal nets for TPS54302
sw    = Net("SW")
boot  = Net("BOOT")
fb    = Net("FB")

# Fault output
flt   = Net("FLT")

# Templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")
L_0805 = Part("test", "L", TEMPLATE, footprint="test:L_0805")

# =============================================
# TPS54302 Buck Regulator: 12V -> 3.3V logic
# =============================================
# Pin mapping: 1 GND, 2 SW, 3 VIN, 4 FB, 5 EN, 6 BOOT
u_buck = Part("test", "TPS54302", footprint="test:TPS54302")

# Input capacitors (VMOT to GND)
c_bin1 = C_0805(value="10uF")
c_bin2 = C_0805(value="100nF")
vmot += c_bin1[1], c_bin2[1]
gnd  += c_bin1[2], c_bin2[2]

# Bootstrap capacitor (BOOT to SW)
c_boot = C_0805(value="100nF")
boot += c_boot[1]
sw   += c_boot[2]

# Power inductor (SW to VDD)
l1 = L_0805(value="10uH")
sw  += l1[1]
vdd += l1[2]

# Output capacitors (VDD to GND)
c_bout1 = C_0805(value="22uF")
c_bout2 = C_0805(value="22uF")
vdd += c_bout1[1], c_bout2[1]
gnd += c_bout1[2], c_bout2[2]

# Feedback divider for 3.3V: Rtop=100k (VDD->FB), Rbot=47k (FB->GND)
r_fbt = R_0805(value="100k")
r_fbb = R_0805(value="47k")
vdd += r_fbt[1]
fb  += r_fbt[2], r_fbb[1]
gnd += r_fbb[2]

# Wire TPS54302 IC pins
gnd  += u_buck[1]    # GND
sw   += u_buck[2]    # SW
vmot += u_buck[3]    # VIN (powered from motor supply)
fb   += u_buck[4]    # FB
u_buck[5] += NC      # EN floating = enabled (per datasheet note)
boot += u_buck[6]    # BOOT

# =============================================
# DRV8825 Stepper Motor Driver
# =============================================
# Pin mapping (simplified 16-pin library version):
#  1 GND, 2 ~{FLT}, 3 A2, 4 A1, 5 B1, 6 B2,
#  7 GND, 8 VMOT, 9 ~{EN}, 10 M0, 11 M1, 12 M2,
#  13 ~{RST}, 14 ~{SLP}, 15 STEP, 16 DIR

u_drv = Part("test", "DRV8825", footprint="test:DRV8825")

# Ground pins
gnd += u_drv[1], u_drv[7]

# Fault output (open-drain, add pullup to VDD)
flt += u_drv[2]
r_flt = R_0805(value="10k")
vdd += r_flt[1]
flt += r_flt[2]

# Motor coil outputs
a2 += u_drv[3]
a1 += u_drv[4]
b1 += u_drv[5]
b2 += u_drv[6]

# Motor power supply with bulk capacitor
vmot += u_drv[8]
c_vmot1 = C_0805(value="100uF")
c_vmot2 = C_0805(value="100nF")
vmot += c_vmot1[1], c_vmot2[1]
gnd  += c_vmot1[2], c_vmot2[2]

# ~{EN}: tie low (GND) to enable outputs
gnd += u_drv[9]

# M0/M1/M2: all tied to GND for full step mode
gnd += u_drv[10]    # M0 = 0
gnd += u_drv[11]    # M1 = 0
gnd += u_drv[12]    # M2 = 0

# ~{RST}: active low, pull high to VDD for normal operation
rst_net = Net("DRV_RST")
rst_net += u_drv[13]
r_rst = R_0805(value="10k")
vdd     += r_rst[1]
rst_net += r_rst[2]

# ~{SLP}: active low sleep, pull high to VDD for normal operation
slp_net = Net("DRV_SLP")
slp_net += u_drv[14]
r_slp = R_0805(value="10k")
vdd     += r_slp[1]
slp_net += r_slp[2]

# Step and direction inputs from MCU
step  += u_drv[15]
dir_n += u_drv[16]

ERC()
