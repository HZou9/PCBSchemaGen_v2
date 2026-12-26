from skidl import *

# Task 29: SENSE_RTD_MAX31865
# PT100 RTD digital temperature converter using MAX31865 with SPI output.
# MAX31865 pinout (20-pin):
#   Pin 1: BIAS
#   Pin 2: REFIN+
#   Pin 3: REFIN-
#   Pin 4: ISENSOR
#   Pin 5: FORCE+
#   Pin 6: FORCE2
#   Pin 7: RTDIN+
#   Pin 8: RTDIN-
#   Pin 9: FORCE-
#   Pin 10: GND
#   Pin 11: SDI
#   Pin 12: SCLK
#   Pin 13: ~{CS}
#   Pin 14: SDO
#   Pin 15: DGND
#   Pin 16: GND
#   Pin 17: NC
#   Pin 18: ~{DRDY}
#   Pin 19: DVDD
#   Pin 20: VDD
#   Pin 21: GND

rtdin_p = Net("RTDIN+")
rtdin_n = Net("RTDIN-")
vdd = Net("VDD")
gnd = Net("GND")
sclk = Net("SCLK")
mosi = Net("MOSI")
cs = Net("CS")
miso = Net("MISO")

# MAX31865
u1 = Part("test", "MAX31865", footprint="test:MAX31865")

# Power connections
vdd += u1[20]   # VDD
vdd += u1[19]   # DVDD
gnd += u1[10]   # GND
gnd += u1[15]   # DGND
gnd += u1[16]   # GND
gnd += u1[21]   # GND

# Bypass capacitors - one on VDD, one on DVDD
c_vdd = Part("test", "C", value="100nF", footprint="test:C_0805")
vdd += c_vdd[1]
gnd += c_vdd[2]

c_dvdd = Part("test", "C", value="100nF", footprint="test:C_0805")
vdd += c_dvdd[1]
gnd += c_dvdd[2]

# SPI interface
sclk += u1[12]  # SCLK
mosi += u1[11]  # SDI
cs += u1[13]    # ~{CS}
miso += u1[14]  # SDO

# BIAS pin - connect to REFIN+ through a filter capacitor
bias_net = Net("BIAS")
u1[1] += bias_net

# Reference resistor (Rref) between REFIN+ and REFIN-
# For PT100: Rref = 430 ohm (4x nominal RTD resistance)
r_ref = Part("test", "R", value="430", footprint="test:R_0805")
refin_p = Net("REFIN_P")
refin_n = Net("REFIN_N")

refin_p += u1[2]    # REFIN+
refin_n += u1[3]    # REFIN-

refin_p += r_ref[1]
refin_n += r_ref[2]

# BIAS connects to REFIN+ through the reference resistor network
bias_net += refin_p

# FORCE+ and FORCE- drive excitation current to RTD
force_p = Net("FORCE_P")
force_n = Net("FORCE_N")
u1[5] += force_p   # FORCE+
u1[9] += force_n   # FORCE-

# FORCE2 connects to FORCE+ for 2-wire / 4-wire configuration
u1[6] += force_p   # FORCE2

# ISENSOR - connect to REFIN- for proper current sensing
u1[4] += refin_n   # ISENSOR

# RTD connections (4-wire simplified to 2-wire here)
# RTDIN+ and RTDIN- connect to RTD element
rtdin_p += u1[7]    # RTDIN+
rtdin_n += u1[8]    # RTDIN-

# FORCE+ to RTDIN+ (for 2-wire connection)
force_p += rtdin_p

# FORCE- to REFIN- (completes the current path)
force_n += refin_n

# Filter capacitor on RTDIN+ to RTDIN-
c_rtd = Part("test", "C", value="100nF", footprint="test:C_0805")
rtdin_p += c_rtd[1]
rtdin_n += c_rtd[2]

# NC pin
u1[17] += NC

# DRDY pin - active low data ready output
drdy = Net("DRDY")
u1[18] += drdy

ERC()
