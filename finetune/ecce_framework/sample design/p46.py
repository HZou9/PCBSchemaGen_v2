from skidl import *

# Task 46: CAN_ISOLATED_FULL
# Fully isolated CAN interface:
# - ISO7741: digital isolation (2 channels: TX forward, RX reverse)
# - SN65HVD230: CAN transceiver on isolated side
# - NXE1S0303MC: isolated 3.3V DC-DC power supply
#
# ISO7741: 1:Vcc1 2:INA 3:INB 4:INC 5:IND 6:INE 7:INF 8:GND1
#          9:GND2 10:OUTF 11:OUTE 12:OUTD 13:OUTC 14:OUTB 15:OUTA 16:Vcc2
# SN65HVD230: 1:D 2:GND 3:VCC 4:R 5:VREF 6:CANL 7:CANH 8:RS
# NXE1S0303MC: 1:-VIN 3:+VIN 7:-VOUT 8:+VOUT 14:NC

# Nets - MCU side (side 1)
vdd   = Net("VDD")
gnd   = Net("GND")
txd   = Net("TXD")
rxd   = Net("RXD")

# Nets - Isolated side (side 2)
vdd_iso = Net("VDD_ISO")
gnd_iso = Net("GND_ISO")
canh    = Net("CANH")
canl    = Net("CANL")
txd_iso = Net("TXD_ISO")   # TX signal on isolated side
rxd_iso = Net("RXD_ISO")   # RX signal on isolated side

# Passive templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# ============================================================
# Isolated DC-DC Power (NXE1S0303MC): 3.3V -> 3.3V isolated
# ============================================================
u_pwr = Part("test", "NXE1S0303MC", footprint="test:NXE1S0303MC")

gnd     += u_pwr[1]    # -VIN
vdd     += u_pwr[3]    # +VIN
gnd_iso += u_pwr[7]    # -VOUT
vdd_iso += u_pwr[8]    # +VOUT
u_pwr[14] += NC        # NC

# Input bypass cap
c_pwr_in = C_0805(value="10uF")
vdd += c_pwr_in[1]
gnd += c_pwr_in[2]

# Output bypass cap
c_pwr_out = C_0805(value="10uF")
vdd_iso += c_pwr_out[1]
gnd_iso += c_pwr_out[2]

# ============================================================
# Digital Isolator (ISO7741): TX forward (ch A), RX reverse (ch F)
# ============================================================
u_iso = Part("test", "ISO7741", footprint="test:ISO7741")

# Power
vdd     += u_iso[1]    # Vcc1 (MCU side)
gnd     += u_iso[8]    # GND1
gnd_iso += u_iso[9]    # GND2
vdd_iso += u_iso[16]   # Vcc2 (isolated side)

# Forward channel A: TX (MCU -> isolated side)
txd     += u_iso[2]    # INA = MCU TXD input
txd_iso += u_iso[15]   # OUTA = isolated TXD output

# Reverse channel F: RX (isolated side -> MCU)
rxd_iso += u_iso[7]    # INF = isolated RXD input
rxd     += u_iso[10]   # OUTF = MCU RXD output

# Unused channels B,C,D,E as NC
u_iso[3]  += NC    # INB
u_iso[4]  += NC    # INC
u_iso[5]  += NC    # IND
u_iso[6]  += NC    # INE
u_iso[11] += NC    # OUTE
u_iso[12] += NC    # OUTD
u_iso[13] += NC    # OUTC
u_iso[14] += NC    # OUTB

# Isolator bypass caps
c_iso1 = C_0805(value="100nF")
vdd += c_iso1[1]
gnd += c_iso1[2]

c_iso2 = C_0805(value="100nF")
vdd_iso += c_iso2[1]
gnd_iso += c_iso2[2]

# ============================================================
# CAN Transceiver (SN65HVD230) on isolated side
# ============================================================
u_can = Part("test", "SN65HVD230", footprint="test:SN65HVD230")

txd_iso += u_can[1]    # D (TXD)
gnd_iso += u_can[2]    # GND
vdd_iso += u_can[3]    # VCC
rxd_iso += u_can[4]    # R (RXD)
u_can[5] += NC         # VREF (unused)
canl    += u_can[6]    # CANL
canh    += u_can[7]    # CANH
gnd_iso += u_can[8]    # RS = GND for high-speed mode

# CAN transceiver bypass cap
c_can = C_0805(value="100nF")
vdd_iso += c_can[1]
gnd_iso += c_can[2]

# CAN bus termination resistor (120 ohm)
r_term = R_0805(value="120")
canh += r_term[1]
canl += r_term[2]

ERC()
