from skidl import *

# Task 42: SPI_FLASH_W25Q64
# W25Q64JV SPI NOR Flash circuit.
# W25Q64JV pinout (8-pin SOIC):
#   1:~{CS} 2:DO(IO1) 3:WP#(IO2) 4:GND
#   5:DI(IO0) 6:CLK 7:HOLD#orRESET#(IO3) 8:VCC

# Nets
vdd  = Net("VDD")
gnd  = Net("GND")
sclk = Net("SCLK")
mosi = Net("MOSI")
miso = Net("MISO")
cs   = Net("CS")

# Passive templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# W25Q64JV Flash
u1 = Part("test", "W25Q64JV", footprint="test:W25Q64JV")

# Pin connections
cs   += u1[1]    # ~{CS}
miso += u1[2]    # DO(IO1) = MISO
gnd  += u1[4]    # GND
mosi += u1[5]    # DI(IO0) = MOSI
sclk += u1[6]    # CLK
vdd  += u1[8]    # VCC

# CS pull-up (10k to VCC) - keeps flash deselected when not driven
r_cs = R_0805(value="10k")
vdd += r_cs[1]
cs  += r_cs[2]

# WP# pull-up (10k to VCC) - disable write protection
r_wp = R_0805(value="10k")
vdd   += r_wp[1]
u1[3] += r_wp[2]   # WP#

# HOLD# pull-up (10k to VCC) - keep HOLD inactive
r_hold = R_0805(value="10k")
vdd   += r_hold[1]
u1[7] += r_hold[2]   # HOLD#

# Bypass capacitor (100nF)
c_byp = C_0805(value="100nF")
vdd += c_byp[1]
gnd += c_byp[2]

ERC()
