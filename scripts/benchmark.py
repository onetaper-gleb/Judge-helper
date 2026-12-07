"""Repeatable local performance check with 1000 scored participants and 4 readers."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from judge_helper import create_app  # noqa: E402
from judge_helper.db import get_db  # noqa: E402


def main():
    with tempfile.TemporaryDirectory(prefix="judge-helper-benchmark-") as scratch:
        app = create_app({"TESTING": True, "SECRET_KEY": "benchmark-only", "DATABASE": str(Path(scratch) / "data.sqlite")})
        with app.app_context():
            db = get_db()
            db.execute("INSERT INTO users(id,email,password_hash) VALUES(1,'bench@example.org','unused')")
            db.executemany("INSERT INTO participants(id,user_id,first_name,last_name,category) VALUES(?,1,'Анна',?,'Дети')", [(i, f"Участник{i:04d}") for i in range(1, 1001)])
            db.executemany("INSERT INTO scores(participant_id,user_id,technique,artistry) VALUES(?,1,800,900)", [(i,) for i in range(1, 1001)])
            db.commit()

        def sample(_):
            with app.test_client() as client:
                with client.session_transaction() as session:
                    session["user_id"] = 1
                start = time.perf_counter()
                response = client.get("/api/results")
                elapsed = (time.perf_counter() - start) * 1000
                assert response.status_code == 200
                rows = response.json["results"]
                assert len(rows) == 1000 and all(r["total"] == 8.5 for r in rows)
                return elapsed

        sample(0)  # warm-up not included
        with ThreadPoolExecutor(max_workers=4) as executor:
            durations = sorted(executor.map(sample, range(40)))
        result = {"participants": 1000, "requests": 40, "concurrent_readers": 4,
                  "median_ms": round(statistics.median(durations), 2), "p95_ms": round(durations[37], 2),
                  "max_ms": round(max(durations), 2), "threshold_p95_ms": 2000}
    artifacts = Path(__file__).resolve().parents[1] / "artifacts"
    artifacts.mkdir(exist_ok=True)
    (artifacts / "benchmark.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["p95_ms"] < result["threshold_p95_ms"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
