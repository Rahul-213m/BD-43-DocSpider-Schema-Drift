import os
import shutil
import socket
import subprocess
import sys
import time

import pytest
from pymongo import MongoClient
from pymongo.errors import OperationFailure

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "revision"))
import sandbox as S  # noqa: E402


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_runtime_readonly_user_denies_writes(tmp_path):
    mongod = shutil.which("mongod") or "/tmp/bench/mongo/mongodb-linux-x86_64-ubuntu2204-8.2.7/bin/mongod"
    if not os.path.exists(mongod):
        pytest.skip("mongod binary not available")
    port = _free_port()
    dbpath = tmp_path / "db"
    dbpath.mkdir()
    log = open(tmp_path / "mongod.log", "w")
    proc = subprocess.Popen(
        [mongod, "--dbpath", str(dbpath), "--port", str(port), "--bind_ip", "127.0.0.1",
         "--auth", "--quiet"],
        stdout=log, stderr=subprocess.STDOUT,
    )
    try:
        uri = f"mongodb://127.0.0.1:{port}"
        deadline = time.time() + 20
        while True:
            try:
                c = MongoClient(uri, serverSelectionTimeoutMS=500)
                c.admin.command("ping")
                break
            except Exception:
                if time.time() > deadline:
                    raise
                time.sleep(0.25)
        # localhost exception: create admin and seeded target db
        c.admin.command("createUser", "root", pwd="rootpw", roles=["root"])
        c.close()
        admin = MongoClient(uri, username="root", password="rootpw",
                            authSource="admin", serverSelectionTimeoutMS=2000)
        admin["sec_test"]["items"].insert_one({"a": 1})
        admin["sec_test"].command("createUser", "reader", pwd="readerpw",
                                 roles=[{"role": "read", "db": "sec_test"}])
        reader = MongoClient(uri, username="reader", password="readerpw",
                             authSource="sec_test", serverSelectionTimeoutMS=2000)
        # safe read succeeds through the sandbox
        op = {"ok": True, "coll": "items", "method": "aggregate",
              "pipeline": [{"$match": {"a": 1}}]}
        out = S.execute_operation(reader, "sec_test", op)
        assert out["error"] is None and out["rows"] == [{"_id": out["rows"][0]["_id"], "a": 1}]
        # static guard refuses writes before server
        blocked = S.execute_operation(reader, "sec_test", {
            "ok": True, "coll": "items", "method": "aggregate",
            "pipeline": [{"$out": "pwn"}]})
        assert blocked["blocked"] and blocked["error"].startswith("BlockedOperation")
        # runtime proof: direct write with the read-only user is Unauthorized
        with pytest.raises(OperationFailure) as ei:
            reader["sec_test"]["items"].insert_one({"x": 1})
        assert ei.value.code == 13 and "Unauthorized" in str(ei.value)
        with pytest.raises(OperationFailure) as ei2:
            reader["sec_test"]["items"].delete_one({"a": 1})
        assert ei2.value.code == 13
        reader.close()
        admin.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()
