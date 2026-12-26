from skidl import *

# Task 27: ISENSE_SHUNT_INA240
# Bidirectional shunt current sense amplifier using INA240A1.
# INA240A1 pinout (SOIC-8, D package per datasheet):
#   Pin 1: IN- (load side of shunt)
#   Pin 2: GND
#   Pin 3: REF2
#   Pin 4: NC (reserved)
#   Pin 5: OUT (~)
#   Pin 6: VS (power supply)
#   Pin 7: REF1
#   Pin 8: IN+ (supply side of shunt)

ipp = Net("IP+")
ipm = Net("IP-")
vdd = Net("VDD")
gnd = Net("GND")
vref = Net("VREF")
isense = Net("ISENSE")

# INA240A1
u1 = Part("test", "INA240A1", footprint="test:INA240A1")

# Shunt resistor in current path
r_shunt = Part("test", "R", value="10m", footprint="test:R_0805")
ipp += r_shunt[1]
ipm += r_shunt[2]

# IC pin connections
u1[8] += ipp       # IN+ (supply side)
u1[1] += ipm       # IN- (load side)
gnd += u1[2]       # GND
isense += u1[5]    # OUT
vdd += u1[6]       # VS (power supply)

# REF1 and REF2 connected to VREF for bidirectional sensing
vref += u1[7]      # REF1
vref += u1[3]      # REF2

# NC pin
u1[4] += NC

# Bypass capacitor on VS
c_byp = Part("test", "C", value="100nF", footprint="test:C_0805")
vdd += c_byp[1]
gnd += c_byp[2]

# Input filter capacitors for noise rejection
c_inp = Part("test", "C", value="100pF", footprint="test:C_0805")
ipp += c_inp[1]
ipm += c_inp[2]

ERC()
