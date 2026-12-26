from skidl import *

# Task 28: SENSE_BRIDGE_INA333
# Bridge instrumentation amplifier using INA333.
# INA333 pinout:
#   Pin 1: Rg (gain setting)
#   Pin 2: VIN- (negative input)
#   Pin 3: VIN+ (positive input)
#   Pin 4: V- (negative supply)
#   Pin 5: Ref (reference input)
#   Pin 6: VOUT (output)
#   Pin 7: V+ (positive supply)
#   Pin 8: Rg (gain setting)

vinp = Net("VINP")
vinn = Net("VINN")
vref = Net("VREF")
vdd = Net("VDD")
gnd = Net("GND")
vout = Net("VOUT")

# INA333
u1 = Part("test", "INA333", footprint="test:INA333")

# Power connections
vdd += u1[7]   # V+
gnd += u1[4]   # V-

# Bypass capacitor on V+
c_byp = Part("test", "C", value="100nF", footprint="test:C_0805")
vdd += c_byp[1]
gnd += c_byp[2]

# Input connections
vinp += u1[3]  # VIN+
vinn += u1[2]  # VIN-

# Output
vout += u1[6]  # VOUT

# Reference pin to VREF
vref += u1[5]  # Ref

# Gain resistor between pins 1 and 8
# G = 1 + (100k / Rg) => Rg = 1k gives G = 101
rg = Part("test", "R", value="1k", footprint="test:R_0805")
u1[1] += rg[1]
u1[8] += rg[2]

# Input filter resistors for RFI rejection
r_inp = Part("test", "R", value="1k", footprint="test:R_0805")
r_inn = Part("test", "R", value="1k", footprint="test:R_0805")

# Filter caps on inputs
c_inp = Part("test", "C", value="100pF", footprint="test:C_0805")
c_inn = Part("test", "C", value="100pF", footprint="test:C_0805")

inp_filt = Net("INP_FILT")
inn_filt = Net("INN_FILT")

vinp += r_inp[1]
inp_filt += r_inp[2]
inp_filt += c_inp[1]
gnd += c_inp[2]

vinn += r_inn[1]
inn_filt += r_inn[2]
inn_filt += c_inn[1]
gnd += c_inn[2]

ERC()
