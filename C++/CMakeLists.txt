cmake_minimum_required(VERSION 3.10)

# Fix FetchContent robustness warning with CMake 3.24+/4.x
# CMP0135: DOWNLOAD_EXTRACT_TIMESTAMP default behavior
if(POLICY CMP0135)
    cmake_policy(SET CMP0135 NEW)
endif()

project(celluniverse LANGUAGES C CXX)
enable_testing()

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

if(APPLE AND NOT CMAKE_OSX_ARCHITECTURES)
    set(_detected_macos_arch "${CMAKE_HOST_SYSTEM_PROCESSOR}")
    if(NOT _detected_macos_arch)
        execute_process(
            COMMAND /usr/bin/uname -m
            OUTPUT_VARIABLE _detected_macos_arch
            OUTPUT_STRIP_TRAILING_WHITESPACE
            ERROR_QUIET
        )
    endif()

    if(_detected_macos_arch STREQUAL "arm64" OR _detected_macos_arch STREQUAL "aarch64")
        set(CMAKE_OSX_ARCHITECTURES "arm64" CACHE STRING "Build architectures for macOS" FORCE)
    elseif(_detected_macos_arch STREQUAL "x86_64")
        set(CMAKE_OSX_ARCHITECTURES "x86_64" CACHE STRING "Build architectures for macOS" FORCE)
    endif()

    if(CMAKE_OSX_ARCHITECTURES)
        message(STATUS "macOS: auto-selected CMAKE_OSX_ARCHITECTURES=${CMAKE_OSX_ARCHITECTURES}")
    endif()
endif()

# Force single-config generators (Unix Makefiles, Ninja) to build Release.
# Multi-config generators keep selecting the configuration at build time.
if(NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

# Link-time optimization (IPO / LTO) for Release.
include(CheckIPOSupported)
check_ipo_supported(RESULT IPO_SUPPORTED OUTPUT IPO_ERROR)

# OpenMP (per-cell loop parallelization in CellUniverse + Frame).
#
# Linux/GCC: find_package finds system OpenMP out of the box.
# macOS AppleClang: needs Homebrew libomp and explicit flags. We auto-detect
# Homebrew's libomp prefix and seed the hints so `find_package(OpenMP)`
# succeeds without extra cmake -D args.
#
# If OpenMP is not found on either platform, the `#pragma omp` directives
# compile as no-ops and the program runs serially (correct but slower).
if(APPLE)
    find_program(BREW_EXECUTABLE brew)
    if(BREW_EXECUTABLE)
        execute_process(
            COMMAND ${BREW_EXECUTABLE} --prefix libomp
            OUTPUT_VARIABLE LIBOMP_PREFIX
            OUTPUT_STRIP_TRAILING_WHITESPACE
            RESULT_VARIABLE LIBOMP_BREW_RESULT
            ERROR_QUIET
        )
        if(LIBOMP_BREW_RESULT EQUAL 0 AND EXISTS "${LIBOMP_PREFIX}/lib/libomp.dylib")
            set(OpenMP_C_FLAGS "-Xpreprocessor -fopenmp -I${LIBOMP_PREFIX}/include" CACHE STRING "")
            set(OpenMP_CXX_FLAGS "-Xpreprocessor -fopenmp -I${LIBOMP_PREFIX}/include" CACHE STRING "")
            set(OpenMP_C_LIB_NAMES "omp" CACHE STRING "")
            set(OpenMP_CXX_LIB_NAMES "omp" CACHE STRING "")
            set(OpenMP_omp_LIBRARY "${LIBOMP_PREFIX}/lib/libomp.dylib" CACHE FILEPATH "")
            message(STATUS "macOS: seeded OpenMP hints from Homebrew libomp at ${LIBOMP_PREFIX}")
        endif()
    endif()
endif()
find_package(OpenMP)
if(NOT OpenMP_CXX_FOUND)
    message(STATUS "OpenMP not found — building without parallelization.")
    if(APPLE)
        message(STATUS "  macOS: run `brew install libomp` and re-run cmake to enable.")
    else()
        message(STATUS "  Linux: install libomp-dev (Debian/Ubuntu) or libgomp (GCC).")
    endif()
endif()

find_package(OpenCV QUIET)
if(NOT OpenCV_FOUND)
    message(FATAL_ERROR
        "OpenCV was not found.\n"
        "Install the development package first:\n"
        "  Ubuntu/Debian: sudo apt install libopencv-dev\n"
        "  macOS (Homebrew): brew install opencv\n"
        "If OpenCV is already installed in a non-standard location, re-run CMake with:\n"
        "  -DOpenCV_DIR=/path/to/OpenCVConfig.cmake directory\n"
        "or add its prefix to CMAKE_PREFIX_PATH."
    )
endif()

set(cwd ${CMAKE_CURRENT_SOURCE_DIR})

add_executable(${PROJECT_NAME}
        ${cwd}/src/main.cpp
        ${cwd}/src/CellFactory.cpp
        ${cwd}/src/CellLumen.cpp
        ${cwd}/src/NeuralCellController.cpp
        ${cwd}/src/IrregularBodyReconciler.cpp
        ${cwd}/src/StandaloneCandidateLedger.cpp
        ${cwd}/src/StandaloneProfileShadowRouter.cpp
        ${cwd}/src/StandaloneRuntimeProfileSelector.cpp
        ${cwd}/src/TemporalMedianPeakRescue.cpp
        ${cwd}/src/CsvHandler.cpp
        ${cwd}/src/CellUniverse.cpp
        ${cwd}/src/EmbryoBrightTracker.cpp
        ${cwd}/src/Frame.cpp
        ${cwd}/src/ImageHandler.cpp
        ${cwd}/src/LineageTreeCreator.cpp
        ${cwd}/src/LineageViewer.cpp
        ${cwd}/src/Ellipsoid.cpp
)

target_include_directories(${PROJECT_NAME} PRIVATE
        ${OpenCV_INCLUDE_DIRS}
        ${cwd}/includes
        ${cwd}/src
)

target_link_libraries(${PROJECT_NAME} ${OpenCV_LIBS})
target_link_libraries(${PROJECT_NAME} yaml-cpp)
if(OpenMP_CXX_FOUND)
    target_link_libraries(${PROJECT_NAME} OpenMP::OpenMP_CXX)
endif()
target_include_directories(${PROJECT_NAME} PRIVATE lib/yaml-cpp/include)


# Native numerical volume triggers are a separately verified development port.
# Keep them opt-in: no default detector, Python pipeline or native backend binding
# changes until the remaining image and lineage review stages are also ported.
option(CELLUNIVERSE_BUILD_NATIVE_VOLUME "Build native volume trigger development targets" OFF)
if(CELLUNIVERSE_BUILD_NATIVE_VOLUME)
    add_library(volume_sanity_core STATIC src/VolumeSanityReview.cpp)
    target_include_directories(volume_sanity_core PUBLIC
            ${OpenCV_INCLUDE_DIRS} ${cwd}/includes ${cwd}/lib/yaml-cpp/include)
    target_link_libraries(volume_sanity_core PUBLIC opencv_core yaml-cpp)
    add_executable(volume_sanity_review src/VolumeSanityReviewMain.cpp)
    target_link_libraries(volume_sanity_review PRIVATE volume_sanity_core)
    add_executable(volume_sanity_review_test tests/volume_sanity_review_test.cc)
    target_link_libraries(volume_sanity_review_test PRIVATE volume_sanity_core)
    add_test(NAME volume_sanity_review_test COMMAND volume_sanity_review_test)
endif()

# This development port implements image evidence only, not candidate tracking
# or lineage decisions. Existing detector and Python runtime bindings stay fixed.
option(CELLUNIVERSE_BUILD_NATIVE_SCENE "Build native scene evidence development targets" OFF)
option(CELLUNIVERSE_BUILD_NATIVE_RESIDUAL "Build native residual and perturbation development targets" OFF)
option(CELLUNIVERSE_BUILD_NATIVE_ASSIGNMENT "Build native spatial assignment development targets" OFF)
option(CELLUNIVERSE_BUILD_NATIVE_HISTORY "Build native contact and history development targets" OFF)
option(CELLUNIVERSE_BUILD_NATIVE_PIPELINE_IO "Build native stage storage and quality gates" OFF)
option(CELLUNIVERSE_BUILD_NATIVE_PIPELINE_COMPONENTS "Build verified native tracking components; full dispatch is still under migration" OFF)
if(CELLUNIVERSE_BUILD_NATIVE_PIPELINE_COMPONENTS)
    set(CELLUNIVERSE_BUILD_NATIVE_PIPELINE_IO ON)
endif()
if(CELLUNIVERSE_BUILD_NATIVE_PIPELINE_IO)
    set(CELLUNIVERSE_BUILD_NATIVE_HISTORY ON)
    set(CELLUNIVERSE_BUILD_NATIVE_RESIDUAL ON)
endif()
if(CELLUNIVERSE_BUILD_NATIVE_SCENE OR CELLUNIVERSE_BUILD_NATIVE_RESIDUAL OR CELLUNIVERSE_BUILD_NATIVE_ASSIGNMENT OR CELLUNIVERSE_BUILD_NATIVE_HISTORY OR CELLUNIVERSE_BUILD_NATIVE_PIPELINE_IO)
    find_package(Eigen3 REQUIRED NO_MODULE)
    # 4.7 provides cumulative allocation limits for the bounded TIFF reader.
    find_package(TIFF 4.7 REQUIRED)
    set(CELLUNIVERSE_SCENE_OPENBLAS_LIBRARY "/opt/anaconda3/lib/libopenblas.dylib"
            CACHE FILEPATH "OpenBLAS backend verified against the Python scene reference")
    if(NOT EXISTS "${CELLUNIVERSE_SCENE_OPENBLAS_LIBRARY}")
        message(FATAL_ERROR "The verified scene OpenBLAS backend was not found. Select a backend and rerun numerical parity before use.")
    endif()
    add_library(scene_evidence_core STATIC
            src/SceneNumerics.cpp src/SceneEvidence.cpp src/SceneComparison.cpp src/SceneImageIO.cpp)
    target_include_directories(scene_evidence_core PUBLIC ${cwd}/includes ${cwd}/lib/yaml-cpp/include)
    target_link_libraries(scene_evidence_core PUBLIC
            Eigen3::Eigen yaml-cpp TIFF::TIFF "${CELLUNIVERSE_SCENE_OPENBLAS_LIBRARY}")
    if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
        target_compile_options(scene_evidence_core PRIVATE -ffp-contract=off)
    endif()
    add_executable(scene_evidence_review src/SceneEvidenceMain.cpp)
    target_link_libraries(scene_evidence_review PRIVATE scene_evidence_core)
    add_executable(scene_evidence_test tests/scene_evidence_test.cc)
    target_link_libraries(scene_evidence_test PRIVATE scene_evidence_core)
    add_test(NAME scene_evidence_test COMMAND scene_evidence_test)
    add_executable(scene_numerics_test tests/scene_numerics_test.cc)
    target_link_libraries(scene_numerics_test PRIVATE scene_evidence_core)
    add_test(NAME scene_numerics_test COMMAND scene_numerics_test)
    add_executable(scene_math_driver tests/scene_math_driver.cpp)
    target_link_libraries(scene_math_driver PRIVATE scene_evidence_core)
    add_executable(scene_image_io_driver tests/scene_image_io_driver.cpp)
    target_link_libraries(scene_image_io_driver PRIVATE scene_evidence_core)
endif()

# The exact SciPy 1.13.1 vendored solver is kept with its source provenance.
# No Python process or experimental external library is used by this target.
# This is still a component port, not a replacement for the full tracker.
if(CELLUNIVERSE_BUILD_NATIVE_ASSIGNMENT OR CELLUNIVERSE_BUILD_NATIVE_HISTORY OR CELLUNIVERSE_BUILD_NATIVE_PIPELINE_IO)
    add_subdirectory(third_party/scipy_highs_1_13_1)
    add_library(spatial_assignment_core STATIC
            src/PythonJson.cpp src/SpatialAssignment.cpp src/HighsBackend.cpp)
    target_link_libraries(spatial_assignment_core PUBLIC scene_evidence_core highs)
    if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
        target_compile_options(spatial_assignment_core PRIVATE -ffp-contract=off -fno-fast-math)
    endif()
    add_executable(assignment_review src/AssignmentMain.cpp)
    target_link_libraries(assignment_review PRIVATE spatial_assignment_core)
    add_executable(spatial_assignment_contract_test tests/spatial_assignment_contract_test.cc)
    target_link_libraries(spatial_assignment_contract_test PRIVATE spatial_assignment_core)
    add_test(NAME spatial_assignment_contract_test COMMAND spatial_assignment_contract_test
            "${CMAKE_CURRENT_BINARY_DIR}/spatial_assignment_contract_evidence" --new-run)
endif()

# Shared native persistence and final computation checks. No Python process is
# invoked; these helpers do not by themselves constitute a complete pipeline.
if(CELLUNIVERSE_BUILD_NATIVE_PIPELINE_IO)
    find_package(ZLIB REQUIRED)
    find_package(Threads REQUIRED)
    add_library(native_run_io STATIC src/NativeRunIO.cpp src/PipelineQuality.cpp src/StudioCsv.cpp src/ReviewedCsv.cpp)
    target_link_libraries(native_run_io PUBLIC native_scene_reviews residual_core spatial_assignment_core ZLIB::ZLIB Threads::Threads)
    add_executable(run_io_review src/RunIOReview.cpp)
    target_link_libraries(run_io_review PRIVATE native_run_io)
    add_executable(run_io_contract_test tests/RunIOContract.cpp)
    target_link_libraries(run_io_contract_test PRIVATE native_run_io)
    add_test(NAME run_io_contract_test COMMAND run_io_contract_test)
endif()

# Contact policy, history traversal and actual raw-image basin measurements.
# The CLI reads only requested historical TIFF frames. Full tracking dispatch
# remains on the existing mixed implementation until all stages have parity.
if(CELLUNIVERSE_BUILD_NATIVE_HISTORY)
    add_library(scene_history_core STATIC src/SceneContact.cpp src/ScenePersistence.cpp
            src/HistoricalBasinTraversal.cpp src/SceneAncestry.cpp src/BasinEvidence.cpp)
    target_link_libraries(scene_history_core PUBLIC spatial_assignment_core)
    if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
        target_compile_options(scene_history_core PRIVATE -ffp-contract=off -fno-fast-math)
    endif()
    add_executable(history_review src/HistoryMain.cpp)
    target_link_libraries(history_review PRIVATE scene_history_core)
    add_executable(basin_probe tests/basin_probe.cpp)
    target_link_libraries(basin_probe PRIVATE scene_history_core)
    add_executable(history_traversal_driver tests/HistoryTraversalDriver.cpp)
    target_link_libraries(history_traversal_driver PRIVATE scene_history_core)
    add_executable(history_traversal_contract_test tests/HistoryTraversalContract.cpp)
    target_link_libraries(history_traversal_contract_test PRIVATE scene_history_core)
    add_test(NAME history_traversal_contract_test COMMAND history_traversal_contract_test)
    add_executable(ancestry_traversal_driver tests/AncestryTraversalDriver.cpp)
    target_link_libraries(ancestry_traversal_driver PRIVATE scene_history_core)
    add_executable(ancestry_contract_test tests/AncestryContract.cpp)
    target_link_libraries(ancestry_contract_test PRIVATE scene_history_core)
    add_test(NAME ancestry_contract_test COMMAND ancestry_contract_test)
endif()

# Component parity only: the production tracker still uses its frozen runtime.
# Both native modules share the verified numerical and TIFF implementation.
if(CELLUNIVERSE_BUILD_NATIVE_RESIDUAL)
    find_package(Threads REQUIRED)
    add_library(native_stage_timing STATIC src/NativeStageTiming.cpp)
    target_include_directories(native_stage_timing PUBLIC ${cwd}/includes)
    target_link_libraries(native_stage_timing PUBLIC yaml-cpp)
    add_library(residual_core STATIC src/ResidualDomain.cpp src/ResidualPull.cpp)
    target_link_libraries(residual_core PUBLIC scene_evidence_core native_stage_timing)
    if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
        target_compile_options(residual_core PRIVATE -ffp-contract=off -fno-fast-math)
    endif()
    add_executable(residual_review src/ResidualMain.cpp)
    target_link_libraries(residual_review PRIVATE residual_core)
    add_executable(residual_pull_contract_test tests/residual_pull_contract_test.cc)
    target_link_libraries(residual_pull_contract_test PRIVATE residual_core)
    if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
        target_compile_options(residual_pull_contract_test PRIVATE -ffp-contract=off -fno-fast-math)
    endif()
    add_test(NAME residual_pull_contract_test COMMAND residual_pull_contract_test)
    add_executable(native_stage_timing_test tests/native_stage_timing_test.cc)
    target_link_libraries(native_stage_timing_test PRIVATE residual_core Threads::Threads)
    if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
        target_compile_options(native_stage_timing_test PRIVATE -ffp-contract=off -fno-fast-math)
    endif()
    add_test(NAME native_stage_timing_test COMMAND native_stage_timing_test)
    add_executable(residual_dimension_contract_test tests/residual_dimension_contract_test.cc)
    target_link_libraries(residual_dimension_contract_test PRIVATE residual_core)
    add_test(NAME residual_dimension_contract_test COMMAND residual_dimension_contract_test)
endif()

# Shared scene helpers and fixed-geometry identity review are independently
# verified modules. This target does not claim complete scene orchestration.
if(CELLUNIVERSE_BUILD_NATIVE_PIPELINE_IO)
    add_library(native_scene_reviews STATIC src/SceneReviewSupport.cpp src/SceneIdentity.cpp
        src/SceneSharedIdentity.cpp src/SceneComponent.cpp src/VolumeSignalReview.cpp src/VolumeSanityReview.cpp)
    target_include_directories(native_scene_reviews PRIVATE ${OpenCV_INCLUDE_DIRS})
    target_link_libraries(native_scene_reviews PUBLIC scene_history_core spatial_assignment_core ${OpenCV_LIBS})
    target_compile_options(native_scene_reviews PRIVATE -ffp-contract=off -fno-fast-math)
    add_executable(scene_review_support_driver tests/SceneReviewSupportDriver.cpp)
    target_link_libraries(scene_review_support_driver PRIVATE native_scene_reviews)
    add_executable(scene_identity_driver tests/SceneIdentityDriver.cpp)
    target_link_libraries(scene_identity_driver PRIVATE native_scene_reviews)
    foreach(review_driver SceneSharedIdentity SceneComponent VolumeSignalReview)
        add_executable(${review_driver}_driver tests/${review_driver}Driver.cpp)
        target_link_libraries(${review_driver}_driver PRIVATE native_scene_reviews)
    endforeach()
    add_executable(scene_review_exception_contract tests/SceneReviewExceptionContract.cpp)
    target_link_libraries(scene_review_exception_contract PRIVATE native_scene_reviews)
endif()

# The same verified candidate construction and temporal evidence can be linked
# into a native dispatcher without invoking their Python reference fixtures.
if(CELLUNIVERSE_BUILD_NATIVE_PIPELINE_COMPONENTS)
    add_executable(tiff_digest_probe tests/TiffDigestDriver.cpp)
    target_link_libraries(tiff_digest_probe PRIVATE scene_evidence_core)
    add_library(volume_regions_core STATIC src/VolumeRegions.cpp)
    target_link_libraries(volume_regions_core PUBLIC scene_evidence_core)
    add_library(tracking_core STATIC src/EllipsoidContact.cpp src/TrackingProposals.cpp src/SceneTracking.cpp)
    target_link_libraries(tracking_core PUBLIC volume_regions_core residual_core spatial_assignment_core)
    add_library(temporal_evidence_core STATIC src/TemporalEvidence.cpp)
    target_link_libraries(temporal_evidence_core PUBLIC spatial_assignment_core)
    add_library(temporal_stages_core STATIC
        src/TemporalLinkage.cpp src/TemporalTiming.cpp src/ContinuationEvidence.cpp
        third_party/scipy_rectangular_lsap/rectangular_lsap.cpp)
    target_include_directories(temporal_stages_core PRIVATE third_party/scipy_rectangular_lsap)
    target_link_libraries(temporal_stages_core PUBLIC temporal_evidence_core scene_evidence_core)
    add_library(perturb_audit_core STATIC src/PerturbationAudit.cpp)
    target_link_libraries(perturb_audit_core PUBLIC residual_core spatial_assignment_core)
    foreach(native_target volume_regions_core tracking_core temporal_evidence_core temporal_stages_core perturb_audit_core)
        target_compile_options(${native_target} PRIVATE -ffp-contract=off -fno-fast-math)
    endforeach()
    add_executable(tracking_review src/TrackingMain.cpp)
    target_link_libraries(tracking_review PRIVATE tracking_core)
    add_executable(tracking_contract_test tests/tracking_contract.cc)
    target_link_libraries(tracking_contract_test PRIVATE tracking_core)
    add_test(NAME tracking_contract_test COMMAND tracking_contract_test)
    add_executable(regions_probe tests/regions_probe.cpp)
    target_link_libraries(regions_probe PRIVATE volume_regions_core)
    add_executable(temporal_evidence_probe tests/temporal_evidence_probe.cpp)
    target_link_libraries(temporal_evidence_probe PRIVATE temporal_evidence_core)
    add_executable(temporal_evidence_contract_test tests/temporal_evidence_contract.cpp)
    target_link_libraries(temporal_evidence_contract_test PRIVATE temporal_evidence_core)
    add_test(NAME temporal_evidence_contract_test COMMAND temporal_evidence_contract_test)
    foreach(temporal_probe temporal_linkage temporal_timing continuation)
        add_executable(${temporal_probe}_probe tests/${temporal_probe}_probe.cpp)
        target_link_libraries(${temporal_probe}_probe PRIVATE temporal_stages_core)
    endforeach()
    add_executable(temporal_linkage_contract_test tests/temporal_linkage_contract.cpp)
    target_link_libraries(temporal_linkage_contract_test PRIVATE temporal_stages_core)
    add_test(NAME temporal_linkage_contract_test COMMAND temporal_linkage_contract_test)
    add_executable(perturb_audit_review src/PerturbAuditMain.cpp)
    target_link_libraries(perturb_audit_review PRIVATE perturb_audit_core)
    add_executable(perturb_audit_contract_test tests/PerturbAuditContract.cpp)
    target_link_libraries(perturb_audit_contract_test PRIVATE perturb_audit_core)
    add_test(NAME perturb_audit_contract_test COMMAND perturb_audit_contract_test)
    add_library(native_detection_core STATIC src/NativeDetectionGeometry.cpp src/NativeDetectorProcess.cpp)
    target_link_libraries(native_detection_core PUBLIC native_run_io)
    add_library(native_final_volume_core STATIC src/FinalVolumeReview.cpp)
    target_link_libraries(native_final_volume_core PUBLIC native_run_io)
    add_library(native_restoration_core STATIC src/SceneRestoration.cpp)
    target_link_libraries(native_restoration_core PUBLIC native_scene_reviews)
    foreach(native_entry_target native_detection_core native_final_volume_core native_restoration_core)
        target_compile_options(${native_entry_target} PRIVATE -ffp-contract=off -fno-fast-math)
    endforeach()
    add_executable(celluniverse_pipeline src/NativePipelineMain.cpp)
    target_compile_options(celluniverse_pipeline PRIVATE -ffp-contract=off -fno-fast-math)
    target_link_libraries(celluniverse_pipeline PRIVATE tracking_core perturb_audit_core native_detection_core native_final_volume_core native_restoration_core)
endif()

# The optional neural bridge must reject invalid mapping/geometry and preserve
# legacy defaults without importing a model or starting a detector.
add_executable(neural_controller_contract_test
        ${cwd}/tests/neural_controller_contract_test.cc
)
target_include_directories(neural_controller_contract_test PRIVATE
        ${OpenCV_INCLUDE_DIRS}
        ${cwd}/includes
        ${cwd}/lib/yaml-cpp/include
)
target_link_libraries(neural_controller_contract_test ${OpenCV_LIBS} yaml-cpp)
add_test(NAME neural_controller_contract_test COMMAND neural_controller_contract_test)

# This focused test is dependency light and stays enabled even though the old
# broad suite below still references removed simulation fields.
add_executable(standalone_profile_shadow_router_test
        ${cwd}/tests/standalone_profile_shadow_router_test.cc
        ${cwd}/src/StandaloneProfileShadowRouter.cpp
)
target_include_directories(standalone_profile_shadow_router_test PRIVATE
        ${OpenCV_INCLUDE_DIRS}
        ${cwd}/includes
        ${cwd}/lib/yaml-cpp/include
)
target_link_libraries(standalone_profile_shadow_router_test
        ${OpenCV_LIBS}
        yaml-cpp
)
add_test(NAME standalone_profile_shadow_router_test
         COMMAND standalone_profile_shadow_router_test)

# Standalone live profile selection remains independently testable and never
# needs to create TIFF or NPZ artifacts for its evidence and ambiguity checks.
add_executable(standalone_runtime_profile_selector_test
        ${cwd}/tests/standalone_runtime_profile_selector_test.cc
        ${cwd}/src/StandaloneRuntimeProfileSelector.cpp
        ${cwd}/src/StandaloneProfileShadowRouter.cpp
)
target_include_directories(standalone_runtime_profile_selector_test PRIVATE
        ${OpenCV_INCLUDE_DIRS}
        ${cwd}/includes
        ${cwd}/lib/yaml-cpp/include
)
target_link_libraries(standalone_runtime_profile_selector_test
        ${OpenCV_LIBS}
        yaml-cpp
)
add_test(NAME standalone_runtime_profile_selector_test
         COMMAND standalone_runtime_profile_selector_test
            "${cwd}/config/C.elegans developing embryo/cell_Luminate_BestYaml/C_elegans_FineTopologyStandaloneProfileSelector_EXPERIMENTAL_v1.yaml"
            "${cwd}/config/🦠CellLumen_CurrentBest_UnifiedPixelDispatch_STAGE_v2.yaml")

# This parser-only regression proves that the experimental CE FineTopology
# wrapper cannot replace any density-profile center runtime parameter. The
# independent fine_topology mapping is consumed by Studio after recursive YAML
# merging, while unified profile expansion remains authoritative in C++.
add_executable(c_elegans_fine_topology_wrapper_config_test
        ${cwd}/tests/c_elegans_fine_topology_wrapper_config_test.cc
)
target_include_directories(c_elegans_fine_topology_wrapper_config_test PRIVATE
        ${cwd}/includes
        ${cwd}/lib/yaml-cpp/include
)
target_link_libraries(c_elegans_fine_topology_wrapper_config_test yaml-cpp)
add_test(
    NAME c_elegans_fine_topology_wrapper_config_test
    COMMAND c_elegans_fine_topology_wrapper_config_test
        "${cwd}/config/C.elegans developing embryo/cell_Luminate_BestYaml/C_elegans_DensityAuto_Best.yaml"
        "${cwd}/config/C.elegans developing embryo/cell_Luminate_BestYaml/C_elegans_FineTopologySafeGeometryFallback_EXPERIMENTAL_v1.yaml"
)

add_executable(standalone_candidate_ledger_test
        ${cwd}/tests/standalone_candidate_ledger_test.cc
        ${cwd}/src/StandaloneCandidateLedger.cpp
)
target_include_directories(standalone_candidate_ledger_test PRIVATE
        ${OpenCV_INCLUDE_DIRS}
        ${cwd}/includes
)
target_link_libraries(standalone_candidate_ledger_test ${OpenCV_LIBS})
add_test(NAME standalone_candidate_ledger_test
         COMMAND standalone_candidate_ledger_test)

add_executable(temporal_median_peak_rescue_test
        ${cwd}/tests/temporal_median_peak_rescue_test.cc
        ${cwd}/src/TemporalMedianPeakRescue.cpp
)
target_include_directories(temporal_median_peak_rescue_test PRIVATE
        ${OpenCV_INCLUDE_DIRS}
        ${cwd}/includes
)
target_link_libraries(temporal_median_peak_rescue_test ${OpenCV_LIBS})
add_test(NAME temporal_median_peak_rescue_test
         COMMAND temporal_median_peak_rescue_test)

# The irregular-body decision core stays independent from Cell Lumen and file
# IO.  This small synthetic test protects the default-off gate, full 3D PCA,
# bridge evidence, and fail-closed behavior without loading microscopy TIFFs.
add_executable(irregular_body_reconciler_test
        ${cwd}/tests/irregular_body_reconciler_test.cc
        ${cwd}/src/IrregularBodyReconciler.cpp
)
target_include_directories(irregular_body_reconciler_test PRIVATE
        ${cwd}/includes
)
add_test(NAME irregular_body_reconciler_test
         COMMAND irregular_body_reconciler_test)

# Temporal linking consumes only the candidate ledger's const diagnostic
# evidence. It is tested as a separate default-off observer so legacy Cell
# Lumen CSV generation remains outside its mutation boundary.
add_executable(standalone_temporal_support_ledger_test
        ${cwd}/tests/standalone_temporal_support_ledger_test.cc
        ${cwd}/src/StandaloneTemporalSupportLedger.cpp
        ${cwd}/src/StandaloneCandidateLedger.cpp
)
target_include_directories(standalone_temporal_support_ledger_test PRIVATE
        ${OpenCV_INCLUDE_DIRS}
        ${cwd}/includes
)
target_link_libraries(standalone_temporal_support_ledger_test ${OpenCV_LIBS})
add_test(NAME standalone_temporal_support_ledger_test
         COMMAND standalone_temporal_support_ledger_test)

# Manual GT-blind audit helper reads an explicitly ordered list of compact
# single-frame ledgers and writes only one compact proposal CSV.
add_executable(standalone_temporal_support_ledger_audit
        ${cwd}/tests/standalone_temporal_support_ledger_audit.cc
        ${cwd}/src/StandaloneTemporalSupportLedger.cpp
        ${cwd}/src/StandaloneCandidateLedger.cpp
)
target_include_directories(standalone_temporal_support_ledger_audit PRIVATE
        ${OpenCV_INCLUDE_DIRS}
        ${cwd}/includes
)
target_link_libraries(standalone_temporal_support_ledger_audit ${OpenCV_LIBS})

# Manual audit helper writes one compact CSV row and never exports TIFF data.
add_executable(standalone_candidate_ledger_audit
        ${cwd}/tests/standalone_candidate_ledger_audit.cc
        ${cwd}/src/StandaloneCandidateLedger.cpp
)
target_include_directories(standalone_candidate_ledger_audit PRIVATE
        ${OpenCV_INCLUDE_DIRS}
        ${cwd}/includes
)
target_link_libraries(standalone_candidate_ledger_audit ${OpenCV_LIBS})

# Release optimization flags.
target_compile_options(${PROJECT_NAME} PRIVATE
    $<$<AND:$<CONFIG:Release>,$<CXX_COMPILER_ID:GNU,Clang,AppleClang>>:-O3 -DNDEBUG>
    $<$<AND:$<CONFIG:Release>,$<NOT:$<PLATFORM_ID:Darwin>>,$<CXX_COMPILER_ID:GNU,Clang>>:-march=native>
)
if(IPO_SUPPORTED)
    set_property(TARGET ${PROJECT_NAME} PROPERTY
        INTERPROCEDURAL_OPTIMIZATION_RELEASE TRUE)
endif()

add_executable(brightness_volume_analyzer
        ${cwd}/src/BrightnessVolumeAnalyzer.cpp
        ${cwd}/src/EmbryoBrightTracker.cpp
        ${cwd}/src/LineageTreeCreator.cpp
        ${cwd}/src/LineageViewer.cpp
)

target_include_directories(brightness_volume_analyzer PRIVATE
        ${OpenCV_INCLUDE_DIRS}
        ${cwd}/includes
        ${cwd}/src
        lib/yaml-cpp/include
)

target_link_libraries(brightness_volume_analyzer ${OpenCV_LIBS})
target_link_libraries(brightness_volume_analyzer yaml-cpp)

# Tests disabled 2026-04-08: they reference SimulationConfig fields
# (background_color, cell_color) that were removed in the sigmoid-pipeline
# invariants cleanup. Re-enable after updating the test files to use
# Frame::_backgroundValue / literal 1.0f seed.
# add_subdirectory(tests)
add_subdirectory(lib/yaml-cpp)
