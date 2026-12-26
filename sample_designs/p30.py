from skidl import *

# Task 30: SENSE_THERMOCOUPLE_AD8495
# K-type thermocouple analog amplifier using AD8495 with cold junction compensation.
# AD8495 pinout (8-pin MSOP):
#   Pin 1: -IN
#   Pin 2: REF
#   Pin 3: -Vs
#   Pin 4: NC
#   Pin 5: SENSE
#   Pin 6: OUT (~)
#   Pin 7: +Vs
#   Pin 8: +IN

tc_p = Net("TC+")
tc_n = Net("TC-")
vdd = Net("VDD")
gnd = Net("GND")
vout = Net("VOUT")

# AD8495
u1 = Part("test", "AD8495", footprint="test:AD8495")

# Power connections
vdd += u1[7]   # +Vs
gnd += u1[3]   # -Vs (single supply: connect to GND)

# Bypass capacitor on +Vs
c_byp = Part("test", "C", value="100nF", footprint="test:C_0805")
vdd += c_byp[1]
gnd += c_byp[2]

# Thermocouple inputs
tc_p += u1[8]  # +IN
tc_n += u1[1]  # -IN

# Unity gain: connect SENSE (pin 5) to OUT (pin 6)
vout += u1[5]  # SENSE
vout += u1[6]  # OUT

# REF pin to GND for 0 degC = 0V output
gnd += u1[2]   # REF

# NC pin
u1[4] += NC

# Output filter capacitor
c_out = Part("test", "C", value="10nF", footprint="test:C_0805")
vout += c_out[1]
gnd += c_out[2]

ERC()
