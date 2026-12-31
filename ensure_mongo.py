"""Make sure the DocSpider mongod is running on 27017."""
import subprocess, time, sys
from pymongo import MongoClient

BIN = "/tmp/bench/mongo/mongodb-linux-x86_64-ubuntu2204-8.2.7/bin/mongod"
URI = "mongodb://127.0.0.1:27017"

def up():
    try:
        MongoClient(URI, serverSelectionTimeoutMS=1200).admin.command("ping")
        return True
    except Exception:
        return False

if not up():
    subprocess.run(["rm", "-f", "/tmp/bench/mongo/data-ds/mongod.lock"])
    import resource
    def _raise():
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        resource.setrlimit(resource.RLIMIT_NOFILE, (min(65536, hard), hard))
    r = subprocess.run([BIN, "--dbpath", "/tmp/bench/mongo/data-ds", "--port", "27017",
                        "--bind_ip", "127.0.0.1", "--fork",
                        "--logpath", "/tmp/bench/mongo/logs/mongod-ds.log",
                        "--wiredTigerCacheSizeGB", "0.25"],
                       capture_output=True, text=True, preexec_fn=_raise)
    if r.returncode != 0:
        print("start failed:", (r.stdout or "")[-300:], (r.stderr or "")[-300:])
    for _ in range(40):
        if up():
            break
        time.sleep(0.5)
print("mongod", "up" if up() else "NOT up")
sys.exit(0 if up() else 1)
