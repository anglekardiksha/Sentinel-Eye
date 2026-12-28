"""python -m research.make_dataset sentinel_alerts.csv
Writes train.jsonl and test.jsonl. YOU write each "reference" summary by hand."""
import csv
import json
import random
import sys

from incident_text import facts_from

with open(sys.argv[1], newline="") as f:
    rows = [{**r, "id": int(r["id"]), "confidence": float(r["confidence"])} for r in csv.DictReader(f)]
random.Random(42).shuffle(rows)
cut = int(len(rows) * 0.8)
for name, part in (("train", rows[:cut]), ("test", rows[cut:])):
    with open(f"research/{name}.jsonl", "x") as out:  # "x": never overwrite your writing
        for r in part:
            out.write(json.dumps({"facts": facts_from(r), "reference": ""}) + "\n")
