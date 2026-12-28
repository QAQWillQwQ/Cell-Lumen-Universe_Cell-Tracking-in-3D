"""Check the UCLA 488 engine and optionally reconstruct its session profiles."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
CPP = HERE.parents[2]
RECEIPT = json.loads((HERE / "receipt.json").read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(path, expected):
    if digest(path) != expected:
        raise SystemExit(f"SHA-256 mismatch: {path}")


def reproduce_profiles(engine, destination):
    """Use a new directory so production presets and the field snapshot stay intact."""
    import yaml

    sys.path.insert(0, str(engine / "scripts"))
    from pipeline_voxel_calibration import freeze_acquisition_profile
    from full_pipeline_review import freeze_profile_chain
    from hayes_hierarchy_runtime import brightness_config
    from run_cell_universe_pipeline import resolve

    destination.mkdir(exist_ok=False)
    for name in RECEIPT["original_files"]:
        if name.endswith(".yaml") or name == "scripts/acquisition_native_detector.py":
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(engine / name, target)
    entry = yaml.safe_load((destination / RECEIPT["entry"]).read_text())
    base = resolve(entry["baseline_profile"], destination)
    native = yaml.safe_load(base.read_text())["hayes_demo"]["source_config"]["path"]
    calibrated, _ = freeze_acquisition_profile(
        base, resolve(native, destination), destination, RECEIPT["voxel_ratio_xyz"], digest
    )
    freeze_profile_chain(
        entry["final_profile"], destination, entry["temporal_reference_policy"], resolve, digest,
        baseline_binding=(entry["baseline_profile"], calibrated),
    )
    for name, expected in RECEIPT["generated_files"].items():
        check(destination / name, expected)
    native_config = destination / "config/experimental/acquisition/native.yaml"
    runtime_config = brightness_config(yaml.safe_load(native_config.read_text()))
    result = destination / "brightness_config.yaml"
    result.write_text(yaml.safe_dump(runtime_config, sort_keys=False))
    check(result, RECEIPT["brightness_config_sha256"])
    print("Verified all nine derived profiles and the detector brightness config.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=CPP)
    parser.add_argument("--tiffs", type=Path, help="Check the original images for frames 1 to 54")
    parser.add_argument("--archive", type=Path, help="Check the local field evidence ZIP")
    parser.add_argument("--profiles", type=Path, help="Recreate and verify YAMLs in a new directory")
    args = parser.parse_args()
    engine = args.engine.resolve()
    for name, expected in RECEIPT["original_files"].items():
        check(engine / name, expected)
    check(engine / "scripts/validation/volume_review_20261118/calibration_policy.json",
          RECEIPT["volume_calibration_sha256"])
    print("Verified the 109 engine files for frames 7 to 54 and the volume policy.")
    if args.tiffs:
        for name, expected in RECEIPT["tiff_sha256"].items():
            check(args.tiffs / name, expected)
        print("Verified the first 54 TIFFs.")
    if args.archive:
        check(args.archive, RECEIPT["archive_sha256"])
        print("Verified the field archive.")
    if args.profiles:
        reproduce_profiles(engine, args.profiles.resolve())


if __name__ == "__main__":
    main()
