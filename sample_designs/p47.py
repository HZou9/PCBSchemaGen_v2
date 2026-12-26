from skidl import *

# Task 47: BMS_AFE_5S_BQ76920
# BQ76920 5-series battery cell AFE.
# BQ76920 pinout (20-TSSOP):
#   1:DSG 2:CHG 3:VSS 4:SDA 5:SCL 6:TS1 7:CAP1 8:REGOUT
#   9:REGSRC 10:BAT 11:NC 12:VC5 13:VC4 14:VC3 15:VC2 16:VC1 17:VC0
#   18:SRP 19:SRN 20:ALERT

# Nets - Cell stack
cell0  = Net("CELL0")     # Most negative (PACK-)
cell1  = Net("CELL1")
cell2  = Net("CELL2")
cell3  = Net("CELL3")
cell4  = Net("CELL4")
cell5  = Net("CELL5")     # Most positive = PACK+
pack_p = Net("PACK+")
pack_m = Net("PACK-")

# Nets - I2C
sda   = Net("SDA")
scl   = Net("SCL")
alert = Net("ALERT")

# Nets - FET control outputs
dsg   = Net("DSG")
chg   = Net("CHG")

# Nets - Internal
vss     = Net("VSS")
regout  = Net("REGOUT")
cap1_n  = Net("CAP1")
ts1_net = Net("TS1")
srp_net = Net("SRP")
srn_net = Net("SRN")

# Passive templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# BQ76920
u1 = Part("test", "BQ76920", footprint="test:BQ76920")

# --- Power and control pins ---
dsg     += u1[1]     # DSG output
chg     += u1[2]     # CHG output
vss     += u1[3]     # VSS (chip ground = PACK-)
sda     += u1[4]     # SDA
scl     += u1[5]     # SCL
ts1_net += u1[6]     # TS1 (thermistor input)
cap1_n  += u1[7]     # CAP1 (internal regulator cap)
regout  += u1[8]     # REGOUT (LDO output)
u1[9]   += regout    # REGSRC connected to REGOUT
pack_p  += u1[10]    # BAT = PACK+ (top of stack)
u1[11]  += NC        # NC

# --- Cell voltage sense pins (VC0-VC5) ---
cell0 += u1[17]      # VC0
cell1 += u1[16]      # VC1
cell2 += u1[15]      # VC2
cell3 += u1[14]      # VC3
cell4 += u1[13]      # VC4
cell5 += u1[12]      # VC5

# --- Current sense pins ---
srp_net += u1[18]    # SRP (positive current sense)
srn_net += u1[19]    # SRN (negative current sense)
alert   += u1[20]    # ALERT

# Connect CELL0 to PACK- and VSS
pack_m += cell0, vss

# Connect CELL5 to PACK+
pack_p += cell5

# --- Cell filter capacitors (100nF across each cell) ---
# Standard BQ76920 design: cap between consecutive VC pins
c_cell1 = C_0805(value="100nF")   # VC1-VC0 (Cell 1)
c_cell2 = C_0805(value="100nF")   # VC2-VC1 (Cell 2)
c_cell3 = C_0805(value="100nF")   # VC3-VC2 (Cell 3)
c_cell4 = C_0805(value="100nF")   # VC4-VC3 (Cell 4)
c_cell5 = C_0805(value="100nF")   # VC5-VC4 (Cell 5)

cell1 += c_cell1[1]
cell0 += c_cell1[2]

cell2 += c_cell2[1]
cell1 += c_cell2[2]

cell3 += c_cell3[1]
cell2 += c_cell3[2]

cell4 += c_cell4[1]
cell3 += c_cell4[2]

cell5 += c_cell5[1]
cell4 += c_cell5[2]

# --- CAP1: 22nF from CAP1 pin to VSS ---
c_cap1 = C_0805(value="22nF")
cap1_n += c_cap1[1]
vss    += c_cap1[2]

# --- REGOUT bypass: 100nF to VSS ---
c_regout = C_0805(value="100nF")
regout += c_regout[1]
vss    += c_regout[2]

# --- Current sense shunt resistor between SRP and SRN ---
r_shunt = R_0805(value="10m")
srp_net += r_shunt[1]
srn_net += r_shunt[2]

# Connect SRN to PACK- (current flows through shunt from PACK- to load)
pack_m += srn_net

# --- TS1 thermistor: NTC voltage divider ---
# 10k pullup from REGOUT to TS1, 10k NTC from TS1 to VSS (modeled as R)
r_ts1_pu = R_0805(value="10k")
r_ntc    = R_0805(value="10k")
regout  += r_ts1_pu[1]
ts1_net += r_ts1_pu[2], r_ntc[1]
vss     += r_ntc[2]

# --- I2C pull-up resistors (4.7k to REGOUT) ---
r_sda = R_0805(value="4.7k")
r_scl = R_0805(value="4.7k")
regout += r_sda[1], r_scl[1]
sda    += r_sda[2]
scl    += r_scl[2]

# --- ALERT pull-up (10k to REGOUT) ---
r_alert = R_0805(value="10k")
regout += r_alert[1]
alert  += r_alert[2]

ERC()
