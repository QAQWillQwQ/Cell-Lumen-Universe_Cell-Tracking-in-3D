"""Small native timing contracts; no dataset experiment is started."""
import argparse
import copy
import errno
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import yaml


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.binary = args.binary.resolve()
    args.request = args.request.resolve()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    original = yaml.safe_load(args.request.read_text())
    image = Path(original["image"]["raw_f64"])
    if not image.is_absolute():
        image = (args.request.parent / image).resolve()
    original["image"]["raw_f64"] = str(image)
    rows = []

    def run(name, changes, exit_code, timing=True):
        request = copy.deepcopy(original)
        request.update(changes)
        target = args.output / (name + ".timing.yaml")
        if timing:
            request["timing_output"] = str(target)
        path = args.output / (name + ".request.yaml")
        path.write_text(yaml.safe_dump(request, allow_unicode=True))
        result = subprocess.run([str(args.binary), str(path)], capture_output=True, text=True, timeout=30)
        (args.output / (name + ".result.yaml")).write_text(result.stdout)
        assert result.returncode == exit_code, (name, result.returncode, result.stderr)
        report = yaml.safe_load(result.stdout)
        audit = yaml.safe_load(target.read_text()) if target.exists() else None
        if timing:
            assert audit["complete"] and audit["active_spans"] == 0
            assert audit["operation_exit_code"] == exit_code
            assert audit["operation_succeeded"] == (exit_code == 0)
            assert all(row["started"] == row["completed"] for row in audit["stages"])
            assert abs(sum(row["exclusive_percent_of_recorded_work"] for row in audit["stages"]) - 100) < 1e-8
        rows.append(dict(name=name, exit_code=exit_code, timing_written=audit is not None))
        return report, audit

    report, audit = run("success", {}, 0)
    stages = {row["stage"]: row for row in audit["stages"]}
    assert stages["sampled_residual_score"]["completed"] == report["stats"]["evaluated"] + 1
    assert stages["full_roi_residual_score"]["completed"] == 2
    assert stages["perturbation_geometry"]["completed"] == report["stats"]["attempted"]
    assert stages["trace_emission"]["completed"] == report["stats"]["trace_events"]
    assert audit["failed_spans"] == 0
    _, failed = run("roi_limit", {"memory_budget_bytes": 1}, 1)
    assert failed["failed_spans"] >= 2
    assert any(r["stage"] == "residual_domain_initialization" and r["failed"] == 1 for r in failed["stages"])
    _, failed = run("trace_limit", {"trace_memory_limit_bytes": 1}, 1)
    assert any(r["stage"] == "trace_emission" and r["failed"] == 1 for r in failed["stages"])
    assert any(r["stage"] == "perturbation_search" and r["failed"] == 1 for r in failed["stages"])
    run("no_sidecar_requested", {}, 0, timing=False)

    # Neither direct input paths nor hard-link aliases may be overwritten.
    raw_copy = args.output / "preserved-image.raw"
    raw_copy.write_bytes(image.read_bytes())
    alias = args.output / "image-alias.raw"
    alias_kind = "hardlink"
    try:
        alias.hardlink_to(raw_copy)
    except OSError as error:
        if error.errno not in (errno.ENOTSUP, errno.EOPNOTSUPP):
            raise
        # T9 may use exFAT. Keep experiment evidence external; test canonical
        # path aliasing here and state that hardlinks were unavailable.
        (args.output / "alias-directory").mkdir()
        alias = args.output / "alias-directory" / ".." / raw_copy.name
        alias_kind = "canonical_path_hardlinks_unavailable"
    before = hashlib.sha256(raw_copy.read_bytes()).hexdigest()
    for name, output in [("image_collision", raw_copy), ("image_alias_collision", alias)]:
        request = copy.deepcopy(original)
        request["image"]["raw_f64"] = str(raw_copy)
        request["timing_output"] = str(output)
        path = args.output / (name + ".yaml")
        path.write_text(yaml.safe_dump(request))
        result = subprocess.run([str(args.binary), str(path)], capture_output=True, text=True, timeout=30)
        assert result.returncode == 1 and "must not overwrite" in result.stdout
        assert hashlib.sha256(raw_copy.read_bytes()).hexdigest() == before
        rows.append(dict(name=name, exit_code=1, input_preserved=True, alias_kind=alias_kind))
    path = args.output / "request_collision.yaml"
    request = copy.deepcopy(original); request["timing_output"] = str(path)
    path.write_text(yaml.safe_dump(request))
    before = path.read_bytes()
    result = subprocess.run([str(args.binary), str(path)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 1 and path.read_bytes() == before
    rows.append(dict(name="request_collision", exit_code=1, input_preserved=True))
    request = copy.deepcopy(original)
    request["timing_output"] = str(args.output / "missing-directory/timing.yaml")
    path = args.output / "failed_sidecar.yaml"; path.write_text(yaml.safe_dump(request))
    result = subprocess.run([str(args.binary), str(path)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 1 and "timing audit" in result.stderr
    rows.append(dict(name="timing_write_failure", exit_code=1))
    # A raw input can itself have the predicted temporary name. This tests
    # exclusive creation even on filesystems without symlinks or hardlinks.
    target = args.output / "collision-audit.yaml"
    request = copy.deepcopy(original); request["timing_output"] = str(target)
    request_path = args.output / "temporary_collision.yaml"
    launcher = (
        "import os,sys,json,pathlib; "
        "request=json.loads(sys.argv[1]); target=pathlib.Path(sys.argv[2]); "
        "raw=pathlib.Path(str(target)+'.'+str(os.getpid())+'.partial'); "
        "raw.write_bytes(pathlib.Path(request['image']['raw_f64']).read_bytes()); "
        "request['image']['raw_f64']=str(raw); "
        "pathlib.Path(sys.argv[3]).write_text(json.dumps(request,ensure_ascii=False)); "
        "os.execv(sys.argv[4],[sys.argv[4],sys.argv[3]])"
    )
    result = subprocess.run([sys.executable, "-c", launcher, json.dumps(request),
                             str(target), str(request_path), str(args.binary)],
                            capture_output=True, text=True, timeout=30)
    partials = list(args.output.glob("collision-audit.yaml.*.partial"))
    assert result.returncode == 1 and "temporary file" in result.stderr
    assert len(partials) == 1 and partials[0].read_bytes() == image.read_bytes()
    assert not target.exists()
    rows.append(dict(name="temporary_input_collision", exit_code=1, input_preserved=True))
    receipt = dict(status="passed", cases=rows, binary=str(args.binary),
                   binary_sha256=hashlib.sha256(args.binary.read_bytes()).hexdigest())
    (args.output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(dict(status="passed", cases=len(rows))))


if __name__ == "__main__":
    main()
