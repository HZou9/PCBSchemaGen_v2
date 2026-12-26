from skidl import *

# Task 33: VREF_PRECISION_REF3033
# Precision 3.3V voltage reference using REF3033.
# REF3033 pinout (SOT-23-3):
#   Pin 1: IN (input supply voltage)
#   Pin 2: OUT (reference output voltage)
#   Pin 3: GND

vin = Net("VIN")
gnd = Net("GND")
vref = Net("VREF")

# REF3033
u1 = Part("test", "REF3033", footprint="test:REF3033")

# Pin connections
vin += u1[1]    # IN
vref += u1[2]   # OUT
gnd += u1[3]    # GND

# Input decoupling capacitor
c_in = Part("test", "C", value="100nF", footprint="test:C_0805")
vin += c_in[1]
gnd += c_in[2]

# Output decoupling capacitor (1uF for stability)
c_out = Part("test", "C", value="1uF", footprint="test:C_0805")
vref += c_out[1]
gnd += c_out[2]

# Additional high-frequency bypass on output
c_hf = Part("test", "C", value="100nF", footprint="test:C_0805")
vref += c_hf[1]
gnd += c_hf[2]

# Input bulk capacitor
c_bulk = Part("test", "C", value="10uF", footprint="test:C_0805")
vin += c_bulk[1]
gnd += c_bulk[2]

ERC()
