"""B7 round-3: converter-side, per-device KG pin-role corrections.

Each entry here is added ONLY after ground-truth verification against the
actual KiCad library symbol definition embedded in the .kicad_sch file
(not guessed from failure patterns). The verification method and evidence
are documented per-device below and in 15_B7_results.md. This module never
touches verification_v2/*.py, build_topology.py, or kg_loader.py -- it is
applied to the snapshot's components BEFORE augment_snapshot() is called
(by pre-seeding a role override that augment_snapshot's normal KG-name-based
lookup will naturally respect), i.e. it corrects the *input* to the existing
unmodified augmentation/verification pipeline.

===========================================================================
Device: "Crystal_GND24"  (KiCad official library: Device:Crystal_GND24)
===========================================================================
Evidence: the .kicad_sch file embeds the OFFICIAL KiCad symbol definition
for this part, including its own authored description string:

    (property "ki_description" "Four pin crystal, GND on pins 2 and 4" ...)

i.e. KiCad's own symbol authors document that pins 2 AND 4 are both the
case/shield ground pads, and (by elimination) pins 1 and 3 are the two
oscillator terminals. The OSE knowledge graph's pin_roles table for
"Crystal_GND24" instead has pin 3 -> xtal_gnd and pin 4 -> xtal_out --
i.e. pins 3 and 4 are swapped relative to the part's own official KiCad
documentation. This produces spurious Layer-1b "incompatible roles"
errors (xtal_gnd vs xtal_out on the same net) whenever the extracted
snapshot correctly reports pin 2 and pin 4 landing on the same real
ground net (as they should, per the official pinout) -- verified directly
via wire-trace ground-truth against the raw schematic text for 3 affected
boards (psychogenic/spasics task 101, duongngochoan/Self_balancing_robot_PID
task 169, moucha19/ESP32-Devkit-Type-C task 175; partio-scout/scoms-tacnpr
task 143 also carries this part).

Fix: pin 3 -> xtal_out (matching its real electrical function, the second
oscillator terminal), pin 4 -> xtal_gnd (matching its real electrical
function, the second ground pad). Pins 1 (xtal_in) and 2 (xtal_gnd) are
unchanged from the KG's existing (correct) assignment.
===========================================================================
"""

# {part_id: {pin_id (str, matches schematic pin number as string): role}}
DEVICE_PIN_ROLE_OVERRIDES = {
    "Crystal_GND24": {
        "1": "xtal_in",
        "2": "xtal_gnd",
        "3": "xtal_out",
        "4": "xtal_gnd",
    },
}


def apply_device_pin_corrections(snapshot):
    """Overwrite pin_role for components matching a verified per-device
    correction table. Must run AFTER build_topology.augment_snapshot()
    (which sets pin_role from the KG) so this acts as a targeted, documented
    override rather than fighting the KG lookup order. Returns stats."""
    n_pins_corrected = 0
    n_components_affected = 0
    for comp in snapshot.get("components", []):
        part_id = comp.get("part_id", "")
        overrides = DEVICE_PIN_ROLE_OVERRIDES.get(part_id)
        if not overrides:
            continue
        touched = False
        for pin in comp.get("pins", []):
            pin_id = str(pin.get("pin_id", ""))
            if pin_id in overrides and pin.get("pin_role") != overrides[pin_id]:
                pin["pin_role"] = overrides[pin_id]
                n_pins_corrected += 1
                touched = True
        if touched:
            n_components_affected += 1
    return {"n_pins_corrected": n_pins_corrected, "n_components_affected": n_components_affected}
