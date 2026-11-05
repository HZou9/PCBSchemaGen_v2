"""V2 Reference-Free Verification Pipeline.

6-layer verification that does not require per-task reference answers:
- Layer 1:  Electrical invariants (power reachability, ground integrity)
- Layer 1b: Role-preserving net matching (digital protocol semantics)
- Layer 2:  Per-subcategory connection templates
- Layer 3:  Topology signatures (power stages, filters, oscillators)
- Layer 4:  Power electronics invariants (Kelvin, gate drive, isolation)
- Layer 5:  Structural KCL (critical node degree checks)
"""

from .engine import verify_circuit, VerificationResult
