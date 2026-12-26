from skidl import *

# Task 40: ISO_SPI_4CH
# ISO7741 4-channel SPI digital isolator.
# 3 forward channels (Side1->Side2): MOSI, SCLK, CS
# 1 reverse channel (Side2->Side1): MISO
# ISO7741 pinout (16-pin SOIC):
#   1:Vcc1 2:INA 3:INB 4:INC 5:IND 6:INE 7:INF 8:GND1
#   9:GND2 10:OUTF 11:OUTE 12:OUTD 13:OUTC 14:OUTB 15:OUTA 16:Vcc2
# Forward: INA->OUTA, INB->OUTB, INC->OUTC (channels A,B,C)
# Reverse: OUTF->INF (channel F, reverse direction)

# Nets
vdd1     = Net("VDD1")
gnd1     = Net("GND1")
vdd2     = Net("VDD2")
gnd2     = Net("GND2")
mosi_in  = Net("MOSI_IN")
sclk_in  = Net("SCLK_IN")
cs_in    = Net("CS_IN")
miso_in  = Net("MISO_IN")
mosi_iso = Net("MOSI_ISO")
sclk_iso = Net("SCLK_ISO")
cs_iso   = Net("CS_ISO")
miso_iso = Net("MISO_ISO")

# Passive templates
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# ISO7741
u1 = Part("test", "ISO7741", footprint="test:ISO7741")

# Power
vdd1 += u1[1]    # Vcc1
gnd1 += u1[8]    # GND1
gnd2 += u1[9]    # GND2
vdd2 += u1[16]   # Vcc2

# Forward channels (Side1 input -> Side2 output)
mosi_in += u1[2]     # INA = MOSI input
sclk_in += u1[3]     # INB = SCLK input
cs_in   += u1[4]     # INC = CS input

mosi_iso += u1[15]   # OUTA = MOSI isolated output
sclk_iso += u1[14]   # OUTB = SCLK isolated output
cs_iso   += u1[13]   # OUTC = CS isolated output

# Reverse channel (Side2 input -> Side1 output): MISO
miso_iso += u1[7]    # INF = MISO isolated input (Side2 side)
miso_in  += u1[10]   # OUTF = MISO output (Side1 side)

# Unused channels D, E as NC
u1[5]  += NC    # IND
u1[6]  += NC    # INE
u1[11] += NC    # OUTE
u1[12] += NC    # OUTD

# Bypass capacitors on both sides
c_vcc1 = C_0805(value="100nF")
vdd1 += c_vcc1[1]
gnd1 += c_vcc1[2]

c_vcc2 = C_0805(value="100nF")
vdd2 += c_vcc2[1]
gnd2 += c_vcc2[2]

ERC()
