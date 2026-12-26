from skidl import *

# Task 36: MCU_CRYSTAL_NETWORK
# Crystal oscillator network (8MHz Pierce oscillator) for MCU clock input.
# Crystal between XIN and XOUT, two 20pF load caps to GND,
# optional 33 ohm series damping resistor.
# No Crystal part in library, so use 2-pin R as crystal placeholder.

# Nets
xin  = Net("XIN")
xout = Net("XOUT")
gnd  = Net("GND")
xin_int = Net("XIN_INT")  # internal node after series resistor

# Passive templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# Crystal (modeled as 2-pin passive)
y1 = Part("test", "R", value="8MHz", footprint="test:R_0805")

# Series damping resistor (33 ohm between XOUT and crystal)
r_damp = R_0805(value="33")

# Load capacitors (20pF each)
c_load1 = C_0805(value="20pF")   # XIN side
c_load2 = C_0805(value="20pF")   # XOUT side

# Crystal connects from XIN_INT to XOUT
xin_int += y1[1]
xout    += y1[2]

# Series damping resistor on XIN side (XIN -> R -> XIN_INT)
xin     += r_damp[1]
xin_int += r_damp[2]

# Load caps from XIN and XOUT to GND
xin  += c_load1[1]
gnd  += c_load1[2]

xout += c_load2[1]
gnd  += c_load2[2]

ERC()
