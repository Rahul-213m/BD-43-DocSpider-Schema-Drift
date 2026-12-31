from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def test_manifest_expected_counts():
    manifest = read_json(ROOT / "data/clean_databases_manifest.json")
    assert manifest["database_count"] == 159
    assert manifest["collection_count"] == 805
    assert manifest["document_count"] == 1_604_346
    assert len(manifest["databases"]) == 159


def test_clean_archives_exist_and_match_checksums():
    if not (ROOT / "data/clean_databases").is_dir():
        pytest.skip("clean database archives are not included in this submission")
    manifest = read_json(ROOT / "data/clean_databases_manifest.json")
    expected = {db["archive"]: db["sha256"] for db in manifest["databases"]}
    sha_path = ROOT / "data/clean_databases.sha256"
    assert sha_path.exists()
    lines = sha_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 159
    for line in lines:
        digest, name = line.split(maxsplit=1)
        name = name.removeprefix("*").strip()
        assert name in expected
        assert digest == expected[name]
        assert sha256(ROOT / "data" / name) == digest


def test_reference_counts_and_seed():
    plan = read_json(ROOT / "reference/drift_plan.json")
    assert plan["seed"] == "20261228"
    assert len(plan["plans"]) == 159
    frozen = read_json(ROOT / "reference/frozen/frozen_tasks.json")
    assert frozen["seed"] == "20261228"
    assert frozen["tasks"] == 4601
    assert frozen["unstable"] == 1078
    assert len(frozen["records"]) == 4601
    gold = read_json(ROOT / "reference/frozen/gold_answers_frozen.json")
    assert len(gold) == 4605


def test_frozen_task_ids_are_unique():
    frozen = read_json(ROOT / "reference/frozen/frozen_tasks.json")
    ids = [f"{r['split']}:{r['question_id']}" for r in frozen["records"]]
    assert len(ids) == len(set(ids)) == 4601


def test_prompt_builder_covers_all_frozen_tasks_and_original_schema():
    if not (ROOT / "reference/dataset").is_dir():
        pytest.skip("DocSpider dataset files are not included in this submission")
    from prompts import load_tasks
    tasks = load_tasks(split="all", style="core")
    assert len(tasks) == 4601
    first = tasks[0]
    assert first["prompt"].startswith("Write only the MongoDB")
    assert "Schema:" in first["prompt"]
    assert "Question:" in first["prompt"]
    assert first["coll"] in first["prompt"]


def test_docspider_prompt_reproduces_published_prompt_for_dev():
    if not (ROOT / "reference/dataset").is_dir():
        pytest.skip("DocSpider dataset files are not included in this submission")
    from prompts import load_tasks
    tasks = load_tasks(split="dev", style="docspider")
    assert len(tasks) == 614
    with open(ROOT / "reference/dataset/spider_nosql_dev.csv", encoding="utf-8") as fh:
        import csv
        rows = list(csv.DictReader(fh, delimiter=";"))
    by_question = {r["Query"].strip(): r["Prompt"] for r in rows}
    assert tasks[0]["prompt"] == by_question[tasks[0]["question"].strip()]


def test_models_are_pinned_to_expected_huggingface_ids():
    models = read_json(ROOT / "reference/models.json")
    assert models["core"]["llama"]["model_id"] == "meta-llama/Llama-3.1-8B-Instruct"
    assert models["core"]["qwen"]["model_id"] == "Qwen/Qwen2.5-7B-Instruct"
    assert models["baseline"]["mistral"]["model_id"] == "mistralai/Mistral-7B-Instruct-v0.2"
    assert models["generation"]["temperature"] == 0.0


def test_docker_compose_pins_versions_and_keeps_mongodb_private():
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "image: mongo:8.2.7" in text
    assert "internal: true" in text
    assert "ports:" not in text
    assert "MONGODB_URI: mongodb://mongo:27017" in text


def test_dockerfile_pins_python_node_and_mongodb_tools():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "python:3.11.9-slim-bookworm" in text
    assert "node:22.14.0-bookworm-slim" in text
    assert "MONGODB_TOOLS_VERSION=100.14.0" in text
    assert "MONGODB_TOOLS_SHA256=4104998bda784a0cb16fc2e06d9c21645516d72c4fb481c9b103f1e0a8458fc0" in text


def test_bundle_has_no_hard_coded_local_paths_or_secrets():
    forbidden = ["/tmp/bench", "/home/rahul", "password", "api_key", "secret"]
    files = [
        *(ROOT / "scripts").rglob("*.py"),
        *(ROOT / "scripts").rglob("*.sh"),
        ROOT / "docker-compose.yml",
        ROOT / "Dockerfile",
        ROOT / "requirements.txt",
        ROOT / "requirements-gpu.txt",
    ]
    for path in files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for token in forbidden:
            assert token not in text.lower(), f"{token} found in {path}"


def test_parser_supports_gold_query_subset():
    from driftlib.parser import parse_query, to_operation
    query = "db.singer.find({}, { Name: 1, Country: 1, Age: 1 }).sort({ Age: -1 })"
    parsed = parse_query(query)
    assert parsed["ok"]
    op = to_operation(parsed["ast"])
    assert op["ok"]
    assert op["method"] == "find"
    assert op["coll"] == "singer"


def test_verify_static_mode_passes(tmp_path):
    if not (ROOT / "data/clean_databases").is_dir():
        pytest.skip("clean database archives are not included in this submission")
    import subprocess
    proc = subprocess.run(
        ["python", str(ROOT / "scripts/verify.py"), "--static-only", "--skip-tests",
         "--out", str(tmp_path / "verification.json")],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_generate_help_does_not_import_torch():
    import subprocess
    proc = subprocess.run(
        ["python", str(ROOT / "scripts/generate.py"), "--help"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0
    assert "--model" in proc.stdout
