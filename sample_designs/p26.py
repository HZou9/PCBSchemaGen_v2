from skidl import *

# Task 26: SENSE_NTC_TEMP
# NTC temperature sensing with pull-up divider and RC filtering.
# Rpullup from VDD to TEMP_ADC, NTC (R part) from TEMP_ADC to GND.
# Cfilter from TEMP_ADC to GND. Optional Rseries for additional filtering.

vdd = Net("VDD")
gnd = Net("GND")
temp_adc = Net("TEMP_ADC")

# Pull-up resistor from VDD to TEMP_ADC
r_pullup = Part("test", "R", value="10k", footprint="test:R_0805")
vdd += r_pullup[1]
temp_adc += r_pullup[2]

# NTC thermistor (modeled as R) from TEMP_ADC to GND
ntc = Part("test", "R", value="10k NTC", footprint="test:R_0805")
temp_adc += ntc[1]
gnd += ntc[2]

# Filter capacitor from TEMP_ADC to GND
c_filt = Part("test", "C", value="100nF", footprint="test:C_0805")
temp_adc += c_filt[1]
gnd += c_filt[2]

# Optional series resistor for additional RC filtering
r_series = Part("test", "R", value="100", footprint="test:R_0805")
adc_filt = Net("ADC_FILT")
temp_adc += r_series[1]
adc_filt += r_series[2]

# Second filter cap after series resistor
c_filt2 = Part("test", "C", value="10nF", footprint="test:C_0805")
adc_filt += c_filt2[1]
gnd += c_filt2[2]

ERC()
