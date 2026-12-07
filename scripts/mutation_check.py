"""Run five explicit mutations in isolated copies; fail if any mutant survives."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = [
    ("M01_upper_boundary", "value > 10", "value >= 10", "test_score_upper_boundary"),
    ("M02_lower_boundary", "value < 0", "value <= 0", "test_score_lower_boundary"),
    ("M03_mean_divisor", "/ 200", "/ 100", "test_total_rounds_halves_up"),
    ("M04_round_down", "rounding=ROUND_HALF_UP", 'rounding="ROUND_DOWN"', "test_total_rounds_halves_up"),
    ("M05_reverse_ranking", '-item["total"]', 'item["total"]', "test_results_exclude_unscored_and_sort_descending"),
]


def run_tests(directory, test):
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", f"tests/test_competition.py{test}"],
        cwd=directory, text=True, encoding="utf-8", errors="replace", capture_output=True,
        timeout=90,
    )


def main():
    baseline = run_tests(ROOT, "")
    if baseline.returncode:
        print(baseline.stdout + baseline.stderr)
        return 1
    results = []
    for name, original, replacement, test in MUTATIONS:
        with tempfile.TemporaryDirectory(prefix="judge-helper-mutant-") as scratch:
            directory = Path(scratch)
            shutil.copytree(ROOT / "judge_helper", directory / "judge_helper", ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(ROOT / "tests", directory / "tests", ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copy2(ROOT / "pyproject.toml", directory)
            code = directory / "judge_helper" / "competition.py"
            source = code.read_text(encoding="utf-8")
            if source.count(original) != 1:
                raise RuntimeError(f"Mutation {name}: expected exactly one target")
            code.write_text(source.replace(original, replacement), encoding="utf-8")
            completed = run_tests(directory, "::" + test)
            killed = completed.returncode == 1 and "1 failed" in completed.stdout and test in completed.stdout
            results.append({"mutation": name, "test": test, "killed": killed, "exit_code": completed.returncode})
            print(f"{name}: {'KILLED' if killed else 'SURVIVED / ERROR'}")
            if not killed:
                print(completed.stdout + completed.stderr)
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    (artifacts / "mutations.json").write_text(json.dumps({"baseline": "passed", "results": results}, indent=2), encoding="utf-8")
    return 0 if all(item["killed"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
