from skidl import *

# Task 37: CAN_TRANSCEIVER
# Non-isolated CAN bus transceiver using SN65HVD230
# VDD = 3.3V

# Define nets
txd = Net("TXD")
rxd = Net("RXD")
canh = Net("CANH")
canl = Net("CANL")
vcc = Net("VCC")
gnd = Net("GND")

# CAN Transceiver IC
u1 = Part("test", "SN65HVD230", footprint="test:SN65HVD230")

# Decoupling capacitor (100nF on VCC)
c1 = Part("test", "C", value="100nF", footprint="test:C_0805")

# Termination resistor (120 ohm between CANH and CANL)
r_term = Part("test", "R", value="120", footprint="test:R_0805")

# Wire IC pins (SN65HVD230 pinout)
# Pin 1: D (Driver Input = TXD)
# Pin 2: GND
# Pin 3: VCC
# Pin 4: R (Receiver Output = RXD)
# Pin 5: VREF (reference output, leave unconnected or use as reference)
# Pin 6: CANL
# Pin 7: CANH
# Pin 8: RS (Slope control: GND = high-speed mode)

txd += u1[1]        # D (TXD input)
gnd += u1[2]        # GND
vcc += u1[3]        # VCC
rxd += u1[4]        # R (RXD output)
                     # Pin 5 (VREF) - leave as reference output
canl += u1[6]       # CANL
canh += u1[7]       # CANH
gnd += u1[8]        # RS = GND for high-speed mode

# Decoupling: VCC to GND
vcc += c1[1]
gnd += c1[2]

# Termination: CANH to CANL
canh += r_term[1]
canl += r_term[2]

# VREF pin (pin 5) - NC
u1[5] += NC

ERC()
