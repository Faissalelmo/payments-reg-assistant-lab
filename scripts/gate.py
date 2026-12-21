"""Refuse a deployment if the measured quality dropped, or if the report is older than the code it measures."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MEASURED = ["regassist/agent.py", "regassist/verify.py", "regassist/search.py", "regassist/llm.py",
            "data/chunks.json", "data/questions.json"]
STAMP = ROOT / "reports/measured_code.json"


def digest():
    text = b"".join((ROOT / p).read_bytes().replace(b"\r\n", b"\n") for p in MEASURED)
    return hashlib.sha256(text).hexdigest()


def failures(report, stamp, current):
    out = []
    if stamp != current:
        out.append("the assistant changed since the last evaluation: run evaluate.py agent, then gate.py --stamp")
    if report["correct"] < 0.95 * report["total"]:
        out.append(f"only {report['correct']}/{report['total']} correct (95% needed)")
    for key in ("shown_with_a_bad_citation_or_figure", "wrong_answers_shown"):
        if report[key]:
            out.append(f"{key}: {report[key]} (0 needed)")
    return out


def main():
    if "--stamp" in sys.argv:
        STAMP.write_text(json.dumps({"sha256": digest()}), encoding="utf-8")
    report = json.loads((ROOT / "reports/questions_agent.json").read_text(encoding="utf-8"))
    stamp = json.loads(STAMP.read_text(encoding="utf-8"))["sha256"] if STAMP.exists() else None
    problems = failures(report, stamp, digest())
    print("\n".join(problems) or f"gate passed: {report['correct']}/{report['total']}")
    raise SystemExit(bool(problems))


if __name__ == "__main__":
    main()
