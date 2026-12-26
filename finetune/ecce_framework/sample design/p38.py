from skidl import *

# Task 38: RS485_HALF_DUPLEX
# SP3485 RS485 transceiver with termination, biasing, and bypass cap.
# SP3485 pinout:
#   Pin 1: RO (Receiver Output)
#   Pin 2: ~{RE} (Receiver Enable, active low)
#   Pin 3: DE (Driver Enable, active high)
#   Pin 4: DI (Driver Input)
#   Pin 5: GND
#   Pin 6: A (non-inverting bus)
#   Pin 7: B (inverting bus)
#   Pin 8: VCC

# Nets
vcc   = Net("VDD3V3")
gnd   = Net("GND")
txd   = Net("TXD")
rxd   = Net("RXD")
de_re = Net("DE_RE")
a_bus = Net("A")
b_bus = Net("B")

# Passive templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# RS485 transceiver
u1 = Part("test", "SP3485", footprint="test:SP3485")

# Pin connections
rxd   += u1[1]    # RO -> RXD
de_re += u1[2]    # ~{RE} -> DE_RE (active low)
de_re += u1[3]    # DE -> DE_RE (active high) — tied together for half-duplex
txd   += u1[4]    # DI -> TXD
gnd   += u1[5]    # GND
a_bus += u1[6]    # A
b_bus += u1[7]    # B
vcc   += u1[8]    # VCC

# Bypass capacitor on VCC (100nF)
c_byp = C_0805(value="100nF")
vcc += c_byp[1]
gnd += c_byp[2]

# Termination resistor (120 ohm between A and B)
r_term = R_0805(value="120")
a_bus += r_term[1]
b_bus += r_term[2]

# Bus biasing resistors
# Pull A toward VCC (560 ohm), pull B toward GND (560 ohm)
r_bias_a = R_0805(value="560")
r_bias_b = R_0805(value="560")
vcc   += r_bias_a[1]
a_bus += r_bias_a[2]
b_bus += r_bias_b[1]
gnd   += r_bias_b[2]

ERC()
