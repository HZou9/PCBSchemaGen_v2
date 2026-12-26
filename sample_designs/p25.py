from skidl import *

# Task 25: FILTER_AA_SALLENKEY
# 2nd order Sallen-Key antialiasing low-pass filter using OPA328.
# Single supply 3.3V. VREF biasing at non-inverting input.
# OPA328: pin 1 OUT, pin 2 V-, pin 3 +IN, pin 4 -IN, pin 5 V+

vin = Net("VIN")
vout = Net("VOUT")
vdd = Net("VDD")
gnd = Net("GND")
vref = Net("VREF")

# Op-amp
u1 = Part("test", "OPA328", footprint="test:OPA328")

# Power connections
vdd += u1[5]   # V+
gnd += u1[2]   # V-

# Bypass capacitor on VDD
c_byp = Part("test", "C", value="100nF", footprint="test:C_0805")
vdd += c_byp[1]
gnd += c_byp[2]

# Sallen-Key low-pass filter topology:
# VIN -> R1 -> node_a -> R2 -> node_b (+IN) -> OPA328 -> VOUT
# C1 from node_a to VOUT (feedback)
# C2 from node_b to GND

# Filter resistors
r1 = Part("test", "R", value="10k", footprint="test:R_0805")
r2 = Part("test", "R", value="10k", footprint="test:R_0805")

# Filter capacitors
c1 = Part("test", "C", value="1nF", footprint="test:C_0805")
c2 = Part("test", "C", value="1nF", footprint="test:C_0805")

# Internal nodes
node_a = Net("NODE_A")
node_b = Net("NODE_B")

# Signal path
vin += r1[1]
node_a += r1[2], r2[1], c1[1]
node_b += r2[2], c2[1]

# C1 feedback from node_a to output
vout += c1[2]

# C2 to GND
gnd += c2[2]

# Op-amp input: VREF bias resistor to non-inverting input
r_bias = Part("test", "R", value="100k", footprint="test:R_0805")
vref += r_bias[1]
node_b += r_bias[2]

# Op-amp connections
u1[3] += node_b   # +IN
u1[4] += vout      # -IN (unity gain feedback)
u1[1] += vout      # OUT

ERC()
