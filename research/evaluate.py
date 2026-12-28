"""python -m research.evaluate   Compares template, base model and LoRA on test.jsonl."""
import csv
import json
import os
import time

from incident_text import problems, template
from llm_service.app import generate, load

tests = [json.loads(line) for line in open("research/test.jsonl")]
results = []


def run(name, fn):
    for row in tests:
        start = time.time()
        text = fn(row["facts"])
        results.append({"system": name, "seconds": round(time.time() - start, 3), "output": text,
                        "problems": "; ".join(problems(text, row["facts"])),
                        "reference": row["reference"], "human_score_1to5": ""})
    mine = [r for r in results if r["system"] == name]
    print(name, "flagged:", sum(bool(r["problems"]) for r in mine), "/", len(mine),
          "mean seconds:", round(sum(r["seconds"] for r in mine) / len(mine), 3))


run("template", template)
for name, adapter in (("base", None), ("lora", "research/adapter")):
    tokenizer, model = load(adapter)
    run(name, lambda facts: generate(tokenizer, model, facts))
    del model
size = sum(os.path.getsize(f"research/adapter/{f}") for f in os.listdir("research/adapter"))
print("adapter MB:", round(size / 1e6, 2))
with open("research/results.csv", "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=results[0])
    writer.writeheader()
    writer.writerows(results)
