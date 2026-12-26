from skidl import *

# Task 45: PWR_TREE_12V_3V3D_3V3A
# Power tree: TPS54302 buck 12V -> 3.3V digital, then TLV1117-33 LDO 3.3V_DIG -> 3.3V analog.
# TPS54302: 1:GND 2:SW 3:VIN 4:FB 5:EN 6:BOOT
# TLV1117-33: 1:ADJ/GND 2:OUTPUT_1 3:INPUT 4:OUTPUT_2

# Nets
vin12   = Net("VIN12")
gnd     = Net("GND")
v3p3_dig = Net("V3P3_DIG")
v3p3_ana = Net("V3P3_ANA")
sw      = Net("SW")
boot    = Net("BOOT")
fb      = Net("FB")
en      = Net("EN")

# Passive templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")
L_0805 = Part("test", "L", TEMPLATE, footprint="test:L_0805")

# ============================================================
# Stage 1: TPS54302 Buck Converter (12V -> 3.3V digital)
# ============================================================
u1 = Part("test", "TPS54302", footprint="test:TPS54302")

# IC pin connections
gnd  += u1[1]     # GND
sw   += u1[2]     # SW
vin12 += u1[3]    # VIN
fb   += u1[4]     # FB
en   += u1[5]     # EN
boot += u1[6]     # BOOT

# Input capacitors
c_in1 = C_0805(value="10uF")
c_in2 = C_0805(value="100nF")
vin12 += c_in1[1], c_in2[1]
gnd   += c_in1[2], c_in2[2]

# Bootstrap capacitor (BOOT to SW)
c_boot = C_0805(value="100nF")
boot += c_boot[1]
sw   += c_boot[2]

# Power inductor (SW to V3P3_DIG)
l1 = L_0805(value="10uH")
sw       += l1[1]
v3p3_dig += l1[2]

# Output capacitors
c_out1 = C_0805(value="22uF")
c_out2 = C_0805(value="22uF")
v3p3_dig += c_out1[1], c_out2[1]
gnd      += c_out1[2], c_out2[2]

# Feedback divider for 3.3V: Rtop from VOUT to FB, Rbot from FB to GND
# 3.3V: Rtop=100k, Rbot=49.9k (TPS54302 ref=0.6V)
r_top = R_0805(value="100k")
r_bot = R_0805(value="49.9k")
v3p3_dig += r_top[1]
fb       += r_top[2], r_bot[1]
gnd      += r_bot[2]

# EN divider: R_en1=511k (VIN->EN), R_en2=105k (EN->GND)
r_en1 = R_0805(value="511k")
r_en2 = R_0805(value="105k")
vin12 += r_en1[1]
en    += r_en1[2], r_en2[1]
gnd   += r_en2[2]

# ============================================================
# Stage 2: TLV1117-33 LDO (3.3V_DIG -> 3.3V analog)
# ============================================================
u2 = Part("test", "TLV1117-33", footprint="test:TLV1117-33")

# Ferrite bead between digital and analog (modeled as L)
fb_bead = L_0805(value="600R@100MHz")
v3p3_dig += fb_bead[1]
ldo_in = Net("LDO_IN")
ldo_in += fb_bead[2]

# LDO pin connections
gnd      += u2[1]        # ADJ/GND
v3p3_ana += u2[2], u2[4] # OUTPUT_1, OUTPUT_2
ldo_in   += u2[3]        # INPUT

# LDO input cap
c_ldo_in = C_0805(value="10uF")
ldo_in += c_ldo_in[1]
gnd    += c_ldo_in[2]

# LDO output caps
c_ldo_out1 = C_0805(value="10uF")
c_ldo_out2 = C_0805(value="100nF")
v3p3_ana += c_ldo_out1[1], c_ldo_out2[1]
gnd      += c_ldo_out1[2], c_ldo_out2[2]

ERC()
