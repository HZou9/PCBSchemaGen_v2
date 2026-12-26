from skidl import *

# Task 39: USB_UART_BRIDGE
# CP2102N USB-UART bridge with TPD4E05U06 ESD protection.
# CP2102N pinout (QFN-28):
#   1:DCD 2:RI/CLK 3:GND 4:D+ 5:D- 6:VDD 7:VREGIN 8:VBUS
#   9:RSTb 10:NC 11:SUSPENDb 12:SUSPEND 13:CHREN 14:CHR1 15:CHR0
#   16:GPIO.3 17:GPIO.2 18:GPIO.1 19:GPIO.0 20:GPIO.6 21:GPIO.5
#   22:GPIO.4 23:CTS 24:RTS 25:RXD 26:TXD 27:DSR 28:DTR 29:EP
# TPD4E05U06 pinout (10-pin):
#   1:D1+ 2:D1- 3:GND 4:D2+ 5:D2- 6:NC 7:NC 8:GND 9:NC 10:NC

# Nets
vbus    = Net("VBUS")
vdd     = Net("VDD")
gnd     = Net("GND")
dp_usb  = Net("D+")
dm_usb  = Net("D-")
dp_int  = Net("DP_INT")    # internal D+ after ESD
dm_int  = Net("DM_INT")    # internal D- after ESD
txd     = Net("TXD")
rxd     = Net("RXD")
rst_n   = Net("RSTb")

# Passive templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# --- ESD Protection (TPD4E05U06) ---
u_esd = Part("test", "TPD4E05U06", footprint="test:TPD4E05U06")

dp_usb += u_esd[1]    # D1+ = USB D+
dm_usb += u_esd[2]    # D1- = USB D-
gnd    += u_esd[3]    # GND
dp_int += u_esd[4]    # D2+ = internal D+ to CP2102N
dm_int += u_esd[5]    # D2- = internal D- to CP2102N
u_esd[6] += NC        # NC
u_esd[7] += NC        # NC
gnd    += u_esd[8]    # GND
u_esd[9] += NC        # NC
u_esd[10] += NC       # NC

# --- USB-UART Bridge (CP2102N) ---
u1 = Part("test", "CP2102N", footprint="test:CP2102N")

# Power
vbus += u1[7]     # VREGIN (USB VBUS input to internal regulator)
vbus += u1[8]     # VBUS
vdd  += u1[6]     # VDD (regulated 3.3V output)
gnd  += u1[3]     # GND
gnd  += u1[29]    # EP (exposed pad)

# USB data (from ESD protection)
dp_int += u1[4]   # D+
dm_int += u1[5]   # D-

# UART
txd += u1[26]     # TXD (output from CP2102N)
rxd += u1[25]     # RXD (input to CP2102N)

# RSTb pullup (10k to VDD)
r_rst = R_0805(value="10k")
vdd   += r_rst[1]
rst_n += r_rst[2], u1[9]

# NC pin
u1[10] += NC

# Unused control pins tied appropriately
u1[1]  += NC   # DCD
u1[2]  += NC   # RI/CLK
u1[11] += NC   # SUSPENDb
u1[12] += NC   # SUSPEND
u1[13] += NC   # CHREN
u1[14] += NC   # CHR1
u1[15] += NC   # CHR0
u1[16] += NC   # GPIO.3
u1[17] += NC   # GPIO.2
u1[18] += NC   # GPIO.1
u1[19] += NC   # GPIO.0
u1[20] += NC   # GPIO.6
u1[21] += NC   # GPIO.5
u1[22] += NC   # GPIO.4
u1[23] += NC   # CTS
u1[24] += NC   # RTS
u1[27] += NC   # DSR
u1[28] += NC   # DTR

# VDD bypass capacitor (100nF + 4.7uF)
c_vdd1 = C_0805(value="100nF")
c_vdd2 = C_0805(value="4.7uF")
vdd += c_vdd1[1], c_vdd2[1]
gnd += c_vdd1[2], c_vdd2[2]

# VBUS input cap
c_vbus = C_0805(value="10uF")
vbus += c_vbus[1]
gnd  += c_vbus[2]

ERC()
