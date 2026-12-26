from skidl import *

# Task 35: MCU_STM32_MIN_SYSTEM
# STM32F103C8T6 minimum system with 8MHz crystal, UART, SWD debug.
# Pin mapping (LQFP48):
#   1:VBAT 2:PC13 3:PC14 4:PC15 5:PD0(OSC_IN) 6:PD1(OSC_OUT) 7:NRST
#   8:VSSA 9:VDDA 10:PA0 ... 17:PA7
#   18:PB0 ... 24:VDD_1 ... 30:PA9(TX) 31:PA10(RX) 32:PA11 33:PA12
#   34:PA13(SWDIO) 35:VSS_2 36:VDD_2 37:PA14(SWCLK) ...
#   44:BOOT0 ... 47:VSS_3 48:VDD_3

# Nets
vdd   = Net("VDD3V3")
gnd   = Net("GND")
nrst  = Net("NRST")
swdio = Net("SWDIO")
swclk = Net("SWCLK")
uart_tx = Net("UART_TX")
uart_rx = Net("UART_RX")
osc_in  = Net("OSC_IN")
osc_out = Net("OSC_OUT")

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
vdd += u1[9], c_vdda1[1], c_vdda2[1]
gnd += u1[8], c_vdda1[2], c_vdda2[2]

# --- VBAT (pin 1) with 100nF ---
c_vbat = C_0805(value="100nF")
vdd += u1[1], c_vbat[1]
gnd += c_vbat[2]

# --- NRST (pin 7): 10k pullup + 100nF to GND ---
r_nrst = R_0805(value="10k")
c_nrst = C_0805(value="100nF")
vdd  += r_nrst[1]
nrst += r_nrst[2], c_nrst[1], u1[7]
gnd  += c_nrst[2]

# --- BOOT0 (pin 44): 10k pulldown to GND ---
r_boot = R_0805(value="10k")
u1[44] += r_boot[1]
gnd    += r_boot[2]

# --- 8MHz Crystal on OSC_IN(pin 5) / OSC_OUT(pin 6) ---
# Use two-pin passive R part as crystal placeholder (no Crystal part in library)
y1 = Part("test", "R", value="8MHz", footprint="test:R_0805")
c_osc1 = C_0805(value="20pF")
c_osc2 = C_0805(value="20pF")

osc_in  += u1[5], y1[1], c_osc1[1]
osc_out += u1[6], y1[2], c_osc2[1]
gnd     += c_osc1[2], c_osc2[2]

# --- SWD: PA13=SWDIO(pin 34), PA14=SWCLK(pin 37) ---
swdio += u1[34]
swclk += u1[37]

# --- UART1: PA9=TX(pin 30), PA10=RX(pin 31) ---
uart_tx += u1[30]
uart_rx += u1[31]

# --- Remaining GPIO pins as NC ---
for pin_num in [2, 3, 4, 10, 11, 12, 13, 14, 15, 16, 17,
                18, 19, 20, 21, 22, 25, 26, 27, 28,
                29, 32, 33, 38, 39, 40, 41, 42, 43, 45, 46]:
    u1[pin_num] += NC

ERC()
