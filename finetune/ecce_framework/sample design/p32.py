from skidl import *

# Task 32: SPI_DAC_MCP4921_BUF
# 12-bit SPI DAC (MCP4921) + output buffer (OPA328).
# MCP4921 pinout (8-pin):
#   Pin 1: Vdd
#   Pin 2: ~{CS}
#   Pin 3: SCK
#   Pin 4: SDI
#   Pin 5: ~{LDAC}
#   Pin 6: Vref
#   Pin 7: Vss (GND)
#   Pin 8: Vout
# OPA328 pinout:
#   Pin 1: OUT, Pin 2: V-, Pin 3: +IN, Pin 4: -IN, Pin 5: V+

vdd = Net("VDD")
gnd = Net("GND")
sclk = Net("SCLK")
mosi = Net("MOSI")
cs = Net("CS")
vref = Net("VREF")
vout = Net("VOUT")

# MCP4921 DAC
u1 = Part("test", "MCP4921", footprint="test:MCP4921")

# DAC power connections
vdd += u1[1]   # Vdd
gnd += u1[7]   # Vss

# DAC bypass capacitor
c_dac = Part("test", "C", value="100nF", footprint="test:C_0805")
vdd += c_dac[1]
gnd += c_dac[2]

# DAC SPI interface
cs += u1[2]     # ~{CS}
sclk += u1[3]   # SCK
mosi += u1[4]   # SDI

# ~{LDAC} tied low for immediate output update
gnd += u1[5]    # ~{LDAC}

# External voltage reference
vref += u1[6]   # Vref

# DAC output (internal node to buffer)
dac_out = Net("DAC_OUT")
dac_out += u1[8]  # Vout

# OPA328 voltage follower buffer
u2 = Part("test", "OPA328", footprint="test:OPA328")

# Buffer power connections
vdd += u2[5]    # V+
gnd += u2[2]    # V-

# Buffer bypass capacitor
c_buf = Part("test", "C", value="100nF", footprint="test:C_0805")
vdd += c_buf[1]
gnd += c_buf[2]

# Voltage follower: DAC_OUT -> +IN, OUT -> -IN (feedback)
dac_out += u2[3]   # +IN
vout += u2[1]      # OUT
vout += u2[4]      # -IN (unity gain feedback)

# Output RC filter
r_out = Part("test", "R", value="100", footprint="test:R_0805")
c_out = Part("test", "C", value="10nF", footprint="test:C_0805")

buf_out = Net("BUF_OUT")
vout += r_out[1]
buf_out += r_out[2], c_out[1]
gnd += c_out[2]

ERC()
