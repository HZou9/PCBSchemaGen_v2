from skidl import *

# Task 56: ETHERNET_SPI_W5500
# W5500 SPI Ethernet controller circuit
# SPI interface to MCU, RJ45 magnetics connections, 25MHz crystal, decoupling

# --- Nets ---
vdd   = Net("VDD")       # 3.3V digital supply
gnd   = Net("GND")       # digital ground
avdd  = Net("AVDD")      # 3.3V analog supply (tied to VDD)
agnd  = Net("AGND")      # analog ground (tied to GND)

# SPI bus
sclk  = Net("SCLK")
mosi  = Net("MOSI")
miso  = Net("MISO")
scsn  = Net("SCSn")

# Control signals
intn  = Net("INTn")
rstn  = Net("RSTn")

# Ethernet magnetics
txp   = Net("TXP")
txn   = Net("TXN")
rxp   = Net("RXP")
rxn   = Net("RXN")

# Crystal oscillator
xi    = Net("XI")
xo    = Net("XO")

# Internal nets
v1v2  = Net("V1V2O")     # 1.2V internal regulator output
vbg   = Net("VBG")       # bandgap reference
tocap_net = Net("TOCAP_NET")
exres_net = Net("EXRES_NET")

# LED nets
spdled  = Net("SPDLED")
linkled = Net("LINKLED")
dupled  = Net("DUPLED")
actled  = Net("ACTLED")

# Templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# --- W5500 ---
# Pin mapping:
#  1 TXN, 2 TXP, 3 AGND, 4 AVDD, 5 RXN, 6 RXP, 7 DNC,
#  8 AVDD, 9 AGND, 10 EXRES1, 11 AVDD, 12 NC, 13 NC,
#  14 AGND, 15 AVDD, 16 AGND, 17 AVDD, 18 VBG, 19 AGND,
#  20 TOCAP, 21 AVDD, 22 1V2O, 23 RSVD, 24 SPDLED,
#  25 LINKLED, 26 DUPLED, 27 ACTLED, 28 VDD, 29 GND,
#  30 XI/CLKIN, 31 XO, 32 SCSn, 33 SCLK, 34 MISO, 35 MOSI,
#  36 INTn, 37 RSTn, 38-42 RSVD, 43 PMODE2, 44 PMODE1,
#  45 PMODE0, 46 NC, 47 NC, 48 AGND

u1 = Part("test", "W5500", footprint="test:W5500")

# Ethernet TX/RX differential pairs
txn  += u1[1]
txp  += u1[2]
rxn  += u1[5]
rxp  += u1[6]

# Analog ground pins
agnd += u1[3], u1[9], u1[14], u1[16], u1[19], u1[48]

# Analog supply pins
avdd += u1[4], u1[8], u1[11], u1[15], u1[17], u1[21]

# DNC pin 7 - do not connect
u1[7] += NC

# EXRES1: 12.4k resistor to GND
exres_net += u1[10]
r_exres = R_0805(value="12.4k")
exres_net += r_exres[1]
agnd     += r_exres[2]

# NC pins
u1[12] += NC
u1[13] += NC

# VBG: bandgap reference bypass
vbg += u1[18]
c_vbg = C_0805(value="100nF")
vbg  += c_vbg[1]
agnd += c_vbg[2]

# TOCAP: timeout capacitor 4.7uF to GND
tocap_net += u1[20]
c_tocap = C_0805(value="4.7uF")
tocap_net += c_tocap[1]
agnd      += c_tocap[2]

# 1V2O: internal 1.2V regulator output, bypass with 10uF
v1v2 += u1[22]
c_1v2 = C_0805(value="10uF")
v1v2 += c_1v2[1]
agnd += c_1v2[2]

# RSVD pins 23, 38-42: reserved, leave unconnected
u1[23] += NC
u1[38] += NC
u1[39] += NC
u1[40] += NC
u1[41] += NC
u1[42] += NC

# LED outputs
spdled  += u1[24]
linkled += u1[25]
dupled  += u1[26]
actled  += u1[27]

# Digital supply
vdd += u1[28]
gnd += u1[29]

# Crystal oscillator: 25MHz with load caps
xi += u1[30]
xo += u1[31]
c_xi = C_0805(value="22pF")
c_xo = C_0805(value="22pF")
xi  += c_xi[1]
gnd += c_xi[2]
xo  += c_xo[1]
gnd += c_xo[2]

# SPI pins
scsn += u1[32]
sclk += u1[33]
miso += u1[34]
mosi += u1[35]

# Interrupt output
intn += u1[36]

# Reset: 10k pullup to VDD + 100nF cap to GND
rstn += u1[37]
r_rst = R_0805(value="10k")
c_rst = C_0805(value="100nF")
vdd  += r_rst[1]
rstn += r_rst[2], c_rst[1]
gnd  += c_rst[2]

# PMODE pins: all tied to GND for default configuration (all 0 = 10BT half-duplex auto off)
# Typically PMODE[2:0] = 111 for all capable, auto-negotiation enabled
# Tie to VDD for enabled mode
gnd += u1[43]   # PMODE2
gnd += u1[44]   # PMODE1
gnd += u1[45]   # PMODE0

# NC pins 46, 47
u1[46] += NC
u1[47] += NC

# --- Bypass capacitors ---
# AVDD bypass (one per group of AVDD pins)
c_av1 = C_0805(value="100nF")
c_av2 = C_0805(value="100nF")
c_av3 = C_0805(value="10uF")
avdd += c_av1[1], c_av2[1], c_av3[1]
agnd += c_av1[2], c_av2[2], c_av3[2]

# VDD bypass
c_vdd1 = C_0805(value="100nF")
c_vdd2 = C_0805(value="10uF")
vdd += c_vdd1[1], c_vdd2[1]
gnd += c_vdd1[2], c_vdd2[2]

# Tie analog and digital grounds together
gnd += agnd

# Tie AVDD to VDD (same 3.3V rail)
vdd += avdd

ERC()
