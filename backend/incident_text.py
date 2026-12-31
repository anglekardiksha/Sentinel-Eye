"""Facts, prompt, template and grounding check shared by the app and the experiments."""
import json
import re

REVIEW_NOTE = "AI-generated detection. A human operator must review it."
SYSTEM = (
    "You write short incident summaries for a CCTV operator. Use only the facts given. "
    "Never say violence definitely happened and never describe people, objects or actions. "
    "Include the incident number and confidence. Write 2-3 sentences."
)
# Words the detector cannot support: it only outputs a label and a score
UNSUPPORTED = re.compile(
    r"\b(man|men|woman|women|person|people|individuals?|suspects?|victims?|weapons?|knife|gun|"
    r"punch\w*|kick\w*|injur\w*|confirmed|definitely|certainly)\b", re.I)


def facts_from(alert):
    return {
        "incident_number": alert["id"],
        "time": alert["created_at"],
        "source": alert["camera"],
        "classification": "potential violence",
        "confidence_percent": round(alert["confidence"] * 100),
        "review_status": alert["status"],
    }


def messages(facts):
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(facts)}]


def template(f):
    return (f"Incident #{f['incident_number']}: the model flagged potential violence in a "
            f"{f['source'].lower()} video at {f['time']} with {f['confidence_percent']}% confidence. "
            "The score is not proof that an incident occurred.")


def problems(text, facts):
    """Simple automatic checks. They catch obvious errors, not every hallucination."""
    found = [f"unsupported word: {w}" for w in UNSUPPORTED.findall(text)]
    allowed = {int(n) for n in re.findall(r"\d+", json.dumps(facts))}
    found += [f"unsupported number: {n}" for n in re.findall(r"\d+", text) if int(n) not in allowed]
    for key in ("incident_number", "confidence_percent"):
        if str(facts[key]) not in re.findall(r"\d+", text):
            found.append(f"missing {key}")
    return found
