from skidl import *

# Task 41: ISO_I2C_BIDIR
# ADUM1250 bidirectional I2C digital isolator with pull-ups on both sides.
# ADUM1250 pinout (8-pin SOIC):
#   1:VDD1 2:SDA1 3:SCL1 4:GND1
#   5:GND2 6:SCL2 7:SDA2 8:VDD2

# Nets
vdd1 = Net("VDD1")
gnd1 = Net("GND1")
vdd2 = Net("VDD2")
gnd2 = Net("GND2")
sda1 = Net("SDA1")
scl1 = Net("SCL1")
sda2 = Net("SDA2")
scl2 = Net("SCL2")

# Passive templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# ADUM1250
u1 = Part("test", "ADUM1250", footprint="test:ADUM1250")

# Pin connections
vdd1 += u1[1]   # VDD1
sda1 += u1[2]   # SDA1
scl1 += u1[3]   # SCL1
gnd1 += u1[4]   # GND1
gnd2 += u1[5]   # GND2
scl2 += u1[6]   # SCL2
sda2 += u1[7]   # SDA2
vdd2 += u1[8]   # VDD2

# Bypass caps on both sides (100nF each)
c_vdd1 = C_0805(value="100nF")
vdd1 += c_vdd1[1]
gnd1 += c_vdd1[2]

c_vdd2 = C_0805(value="100nF")
vdd2 += c_vdd2[1]
gnd2 += c_vdd2[2]

# I2C pull-up resistors on Side 1 (4.7k)
r_sda1 = R_0805(value="4.7k")
r_scl1 = R_0805(value="4.7k")
vdd1 += r_sda1[1], r_scl1[1]
sda1 += r_sda1[2]
scl1 += r_scl1[2]

# I2C pull-up resistors on Side 2 (4.7k)
r_sda2 = R_0805(value="4.7k")
r_scl2 = R_0805(value="4.7k")
vdd2 += r_sda2[1], r_scl2[1]
sda2 += r_sda2[2]
scl2 += r_scl2[2]

ERC()
