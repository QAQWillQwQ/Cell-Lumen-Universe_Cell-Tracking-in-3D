Native aggregate timing

Fixed counters record call counts, failures, inclusive time, exclusive time and percentages without retaining a row for each call. Residual scoring, geometry changes, pull search, trace emission, image reading and output are individually measured. Library callers opt in with a Recorder pointer; existing results and default callers remain unchanged. The residual CLI can write a separate timing_output YAML file.

Thirty-three residual numerical fixtures passed after instrumentation. Nine CLI contracts and the native nested/concurrent counter test passed. Failure accounting is separate from completion and scientific accuracy. A completed timer report does not certify a correct cell result. Snapshot only after all worker threads have joined; concurrent totals are work time and can exceed elapsed wall time. This module does not yet instrument every remaining full pipeline stage.

Build with CELLUNIVERSE_BUILD_NATIVE_RESIDUAL; run native_stage_timing_test and tests/native_timing_cli_contract.py. Keep all test output directories and timing sidecars on T9. Historical external receipts retain the actual binary hashes used; the integrated repository build gets a separate validation receipt.
