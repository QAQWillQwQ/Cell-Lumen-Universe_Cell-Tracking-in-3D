Exact SciPy 1.13.1 HiGHS source for native assignment
====================================================
This directory contains 407 exact production source, header, license and upstream
build files from scipy/highs commit 4a122958a82e67e725d08153e099efe4dad099a2,
the HiGHS submodule referenced by scipy/scipy v1.13.1 commit
44e4ebaac992fde33f04638b99629d23973cb9b2.

verified_blobs.json records Git blob SHA1 and SHA256 for every upstream file.
No upstream algorithm source was edited. Upstream tests, documentation and bundled
test frameworks are omitted; this is not the full upstream release archive.

Use this directory's CMakeLists.txt, not upstream/CMakeLists.txt. It compiles the
same 160 sources selected by SciPy's reference/scipy_meson.build, with the same
active feature and version macros and an empty HConfig.h. HIGHS_DIR is unused in
compiled source and is omitted. HIGHSINT64 is explicitly undefined, retaining the
32 bit indices used by the SciPy Cython wrapper.

The vendored upstream CMake version is 1.2.2, while SciPy's build macros report
1.2.0. The exact Git commit and build settings, not that banner, identify this
dependency. This was rebuilt with Apple Clang 21; installed SciPy used conda
Clang 14. It is not a byte-identical compiler rebuild. Independent assignment
differential tests must verify selected solutions, statuses and objective values.

Target: highs (shared native library). No Python interpreter or SciPy bundle is
linked. All sources needed for rebuilding are included here; external experiment
paths in receipt.json only identify retained validation evidence.

Licenses: upstream/LICENSE, upstream/extern/filereaderlp/LICENSE,
upstream/extern/pdqsort/license.txt. Keep all copyright notices in source.
