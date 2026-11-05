# Symbol library sources

`test.kicad_sym`, `ext_lib.kicad_sym` and `ext_lib2.kicad_sym` collect the KiCad symbols that the
SKiDL designs in this project instantiate. They are not original work of the authors and are not
covered by the repository's `LICENSE` or `LICENSE-DATA`. Each symbol keeps the terms of its source:

- Symbols from the official KiCad libraries: CC-BY-SA 4.0 with the KiCad design exception
  (https://www.kicad.org/libraries/license/).
- `ext_lib.kicad_sym` and `ext_lib2.kicad_sym` were generated from the symbol definitions embedded in
  boards of the Open-Schematics dataset (https://huggingface.co/datasets/bshada/open-schematics).
- Symbols that carry `SnapEDA_Link`, `Manufacturer_Name`/`Height` (Component Search Engine) or
  `License`/`Author` properties come from those providers and remain under their terms.

Distributor pricing, stock and order-code fields were removed. Source and license fields were kept.
