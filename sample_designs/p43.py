from skidl import *

# Task 43: I2C_EEPROM_AT24C256
# AT24C256 I2C EEPROM with address config, write protect, and pull-ups.
# AT24C256 pinout (8-pin SOIC):
#   1:A0 2:A1 3:A2 4:GND 5:SDA 6:SCL 7:WP 8:VCC

# Nets
vdd = Net("VDD")
gnd = Net("GND")
sda = Net("SDA")
scl = Net("SCL")

# Passive templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# AT24C256
u1 = Part("test", "AT24C256", footprint="test:AT24C256")

# Address pins tied to GND (I2C address 0x50)
gnd += u1[1]    # A0 = GND
gnd += u1[2]    # A1 = GND
gnd += u1[3]    # A2 = GND

# Power
gnd += u1[4]    # GND
vdd += u1[8]    # VCC

# I2C bus
sda += u1[5]    # SDA
scl += u1[6]    # SCL

# WP tied to GND (write enabled)
gnd += u1[7]    # WP = GND

# I2C pull-up resistors (4.7k)
r_sda = R_0805(value="4.7k")
r_scl = R_0805(value="4.7k")
vdd += r_sda[1], r_scl[1]
sda += r_sda[2]
scl += r_scl[2]

# Bypass capacitor (100nF)
c_byp = C_0805(value="100nF")
vdd += c_byp[1]
gnd += c_byp[2]

ERC()
