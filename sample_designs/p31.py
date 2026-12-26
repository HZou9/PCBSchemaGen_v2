from skidl import *

# Task 31: SPI_ADC_ADS7042
# 12-bit SPI ADC using ADS7042 with input RC antialiasing filter.
# ADS7042 pinout (8-pin):
#   Pin 1: DVDD
#   Pin 2: SCLK
#   Pin 3: SDO
#   Pin 4: ~{CS}
#   Pin 5: AINM
#   Pin 6: AINP
#   Pin 7: AVDD
#   Pin 8: GND

ain = Net("AIN")
vdd = Net("VDD")
gnd = Net("GND")
sclk = Net("SCLK")
cs = Net("CS")
miso = Net("MISO")

# ADS7042
u1 = Part("test", "ADS7042", footprint="test:ADS7042")

# Power connections - AVDD and DVDD both to VDD
vdd += u1[7]   # AVDD
vdd += u1[1]   # DVDD
gnd += u1[8]   # GND

# Bypass capacitor on DVDD
c_dvdd = Part("test", "C", value="100nF", footprint="test:C_0805")
vdd += c_dvdd[1]
gnd += c_dvdd[2]

# Bypass capacitor on AVDD
c_avdd = Part("test", "C", value="100nF", footprint="test:C_0805")
vdd += c_avdd[1]
gnd += c_avdd[2]

# SPI interface
sclk += u1[2]  # SCLK
miso += u1[3]  # SDO
cs += u1[4]    # ~{CS}

# AINM to GND (single-ended mode)
gnd += u1[5]   # AINM

# Input RC antialiasing filter on AINP
r_in = Part("test", "R", value="100", footprint="test:R_0805")
c_in = Part("test", "C", value="1nF", footprint="test:C_0805")
ainp_filt = Net("AINP_FILT")

ain += r_in[1]
ainp_filt += r_in[2], c_in[1]
gnd += c_in[2]

# Filtered input to AINP
u1[6] += ainp_filt  # AINP

ERC()
