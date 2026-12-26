from skidl import *

# Task 24: FILTER_HV_PI
# 400V DC-link pi filter using film capacitors and a power inductor.
# C-L-C topology with damping resistor+cap across the inductor.

vbus_in = Net("VBUS_IN")
vbus_filt = Net("VBUS_FILT")
pgnd = Net("PGND")

# Input film capacitor (VBUS_IN to PGND)
c1 = Part("test", "C_film", value="1uF/450V", footprint="test:C_film")
vbus_in += c1[1]
pgnd += c1[2]

# Output film capacitor (VBUS_FILT to PGND)
c2 = Part("test", "C_film", value="1uF/450V", footprint="test:C_film")
vbus_filt += c2[1]
pgnd += c2[2]

# Power inductor between VBUS_IN and VBUS_FILT
# Inductor_power has 12 pins: pins 1-6 = side A, pins 7-12 = side B
l1 = Part("test", "Inductor_power", value="22uH", footprint="test:Inductor_power")

# Side A (pins 1-6) connects to VBUS_IN
vbus_in += l1[1], l1[2], l1[3], l1[4], l1[5], l1[6]

# Side B (pins 7-12) connects to VBUS_FILT
vbus_filt += l1[7], l1[8], l1[9], l1[10], l1[11], l1[12]

# Damping resistor across inductor (VBUS_IN to VBUS_FILT)
r_damp = Part("test", "R", value="10", footprint="test:R_0805")

# Damping cap in series with damping resistor
c_damp = Part("test", "C", value="100nF", footprint="test:C_0805")
damp_mid = Net("DAMP_MID")

vbus_in += r_damp[1]
damp_mid += r_damp[2], c_damp[1]
vbus_filt += c_damp[2]

ERC()
