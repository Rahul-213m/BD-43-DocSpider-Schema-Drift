"""Build every drift copy twice from the fixed seed and compare document hashes."""
import hashlib, json, sys
from pymongo import MongoClient
from bson import json_util
sys.path.insert(0, "scripts")
from build_drift import build_one

def h_db(client, db):
    h = hashlib.sha256()
    for c in sorted(client[db].list_collection_names()):
        if c == "__drift_spec":
            continue
        n = 0
        for d in client[db][c].find({}, sort=[("_id", 1)]):
            x = dict(d); x["_id"] = str(x["_id"])
            h.update(c.encode()); h.update(b":"); h.update(json_util.dumps(x, sort_keys=True).encode()); h.update(b"\n")
            n += 1
    return h.hexdigest()

def main():
    client = MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=8000)
    plan = json.load(open("out/drift_plan.json")); seed = plan["seed"]
    bad, counts = [], []
    for i, p in enumerate(plan["plans"]):
        build_one(client, p, seed)
        h1 = h_db(client, p["drift_db"]); n = client[p["drift_db"]].__getitem__(p["coll"]).count_documents({})
        nv2 = client[p["drift_db"]]["__drift_meta"].count_documents({})
        client.drop_database(p["drift_db"])
        build_one(client, p, seed)
        h2 = h_db(client, p["drift_db"])
        client.drop_database(p["drift_db"])
        if h1 != h2:
            bad.append(p["db_id"])
        counts.append(nv2)
        if (i + 1) % 40 == 0:
            print(f"{i+1}/{len(plan['plans'])}", flush=True)
    out = {"databases": len(plan["plans"]), "identical": len(plan["plans"]) - len(bad),
           "mismatched": bad, "drifted_docs_total": sum(counts)}
    json.dump(out, open("results/revision/repro/drift_determinism.json", "w"), indent=1)
    print(out)

if __name__ == "__main__":
    main()
