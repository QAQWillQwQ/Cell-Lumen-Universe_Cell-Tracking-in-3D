# Native spatial assignment validation

This module ports `scripts/hayes_tracking/assignment.py` to C++. It preserves ordered variables and CSC coefficients, exact parent and candidate coverage, complete shared observations, lazy internal and pair exclusions, adaptive solver time slices, and rejection of unproven incumbents. Checkpoints bind to the ordered inputs, validate saved cuts geometrically, and solve again even when the saved status is complete.

The solver is the exact SciPy 1.13.1 vendored HiGHS source revision `4a122958a82e67e725d08153e099efe4dad099a2`, with the same SciPy version macros. The displayed `1.2.0` version alone does not identify this dependency. No Python interpreter or Python subprocess performs the native solver work.

The 41 differential requests passed with identical non-timing values, chosen alternatives, tied solutions, sparse coefficients, cuts, and input digests. The fixtures include a small original Pos3 frame 92 candidate component, without using GT to choose an answer. Python-to-C++ and C++-to-Python checkpoint resume passed. Independent native contracts cover timeout rejection, preserved cuts, larger time slices, malformed solver results, cancellation, input immutability, independent outputs, checkpoint IO failure, and existing temporary file protection. Wall-clock values are deliberately not required to equal Python timings.

These tests validate this module, not all tracking behavior or biological correctness. The running mixed experiments and frozen source snapshots were not changed. Main pipeline dispatch has not yet switched to the native assignment implementation. There is no finite total runtime guarantee for hard MILP instances and no guarantee that an allocation budget limits the solver's total RSS.

`assignment_review INPUT.json` supports `solve_options`, `solve_assignment`, `constraints`, `containment`, and `digest`. JSON numbers and strings retain their types, including negative zero, subnormal numbers, non-BMP Unicode, and numeric-looking strings. The checkpoint digest follows Python compact sorted JSON encoding. Malformed input, failed solves, cancellation, allocation failure, and incomplete output writes exit unsuccessfully. JSON strings containing unpaired UTF-16 surrogates are rejected; all verified runtime strings are valid Unicode.

The development-only `HighsUnavailable.cpp` explicitly rejects solves and is not part of the promoted production target. Build targets must bind the verified HiGHS source, not substitute a newer solver. The external development CMake uses absolute archive paths solely to reuse already verified local builds; the repository integration must link its own source targets.

Full external evidence is retained under `goal_20261119/native_assignment_port/validation`, with hashes in the compact receipt. The fixture generator and differential, checkpoint, and native contract tests are promoted alongside the implementation so the checks can be repeated.
