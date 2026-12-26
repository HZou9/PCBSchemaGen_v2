from skidl import *

# Task 34: MCU_STM32_MIN_SYSTEM_PWR
# STM32F103C8T6 minimum system with power decoupling, reset, SWD, BOOT0, CAN.
# Pin mapping (LQFP48):
#   1:VBAT 2:PC13 3:PC14 4:PC15 5:PD0(OSC_IN) 6:PD1(OSC_OUT) 7:NRST
#   8:VSSA 9:VDDA 10:PA0 11:PA1 12:PA2 13:PA3 14:PA4 15:PA5 16:PA6 17:PA7
#   18:PB0 19:PB1 20:PB2 21:PB10 22:PB11 23:VSS_1 24:VDD_1
#   25:PB12 26:PB13 27:PB14 28:PB15 29:PA8 30:PA9 31:PA10
#   32:PA11 33:PA12 34:PA13(SWDIO) 35:VSS_2 36:VDD_2
#   37:PA14(SWCLK) 38:PA15 39:PB3 40:PB4 41:PB5 42:PB6 43:PB7
#   44:BOOT0 45:PB8 46:PB9 47:VSS_3 48:VDD_3

# Nets
vdd   = Net("VDD3V3")
gnd   = Net("GND")
nrst  = Net("NRST")
swdio = Net("SWDIO")
swclk = Net("SWCLK")
can_tx = Net("CAN_TX")
can_rx = Net("CAN_RX")

# Passive templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# MCU
u1 = Part("test", "STM32F103C8T6", footprint="test:STM32F103C8T6")

# --- Power: VDD pins (24, 36, 48) with 100nF bypass each ---
c_vdd1 = C_0805(value="100nF")
c_vdd2 = C_0805(value="100nF")
c_vdd3 = C_0805(value="100nF")

vdd += u1[24], c_vdd1[1]   # VDD_1
gnd += u1[23], c_vdd1[2]   # VSS_1

vdd += u1[36], c_vdd2[1]   # VDD_2
gnd += u1[35], c_vdd2[2]   # VSS_2

vdd += u1[48], c_vdd3[1]   # VDD_3
gnd += u1[47], c_vdd3[2]   # VSS_3

# --- VDDA (pin 9) with 1uF + 100nF, VSSA (pin 8) ---
c_vdda1 = C_0805(value="1uF")
c_vdda2 = C_0805(value="100nF")
vdd += u1[9], c_vdda1[1], c_vdda2[1]   # VDDA
gnd += u1[8], c_vdda1[2], c_vdda2[2]   # VSSA

# --- VBAT (pin 1) with 100nF ---
c_vbat = C_0805(value="100nF")
vdd += u1[1], c_vbat[1]    # VBAT
gnd += c_vbat[2]

# --- NRST (pin 7): 10k pullup + 100nF to GND ---
r_nrst = R_0805(value="10k")
c_nrst = C_0805(value="100nF")
vdd  += r_nrst[1]
nrst += r_nrst[2], c_nrst[1], u1[7]
gnd  += c_nrst[2]

# --- BOOT0 (pin 44): 10k pulldown to GND ---
r_boot = R_0805(value="10k")
u1[44] += r_boot[1]    # BOOT0
gnd    += r_boot[2]

# --- SWD: PA13=SWDIO(pin 34), PA14=SWCLK(pin 37) ---
swdio += u1[34]
swclk += u1[37]

# --- CAN: PA11=CAN_RX(pin 32), PA12=CAN_TX(pin 33) ---
can_rx += u1[32]
can_tx += u1[33]

# --- OSC_IN/OSC_OUT (pins 5,6) left as NC (no crystal in this task) ---
u1[5] += NC   # PD0-OSC_IN
u1[6] += NC   # PD1-OSC_OUT

# --- Remaining GPIO pins as NC ---
for pin_num in [2, 3, 4, 10, 11, 12, 13, 14, 15, 16, 17,
                18, 19, 20, 21, 22, 25, 26, 27, 28,
                29, 30, 31, 38, 39, 40, 41, 42, 43, 45, 46]:
    u1[pin_num] += NC

ERC()
