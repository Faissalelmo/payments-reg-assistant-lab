"""Score one version. Usage: evaluate.py agent|simple_rag|model_alone|search [questions|holdout]"""
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from regassist import agent  # noqa: E402
from regassist.llm import Gemini, LLMError, load_env  # noqa: E402
from regassist.search import index  # noqa: E402
from regassist.verify import flat, problems  # noqa: E402


def grade(q, a):
    """Right status, an accepted article cited, and every expected fact in the answer."""
    answered = a.get("statut") == "reponse"
    if not q["articles"]:
        return not answered
    cited = {str(c.get("article")) for c in a.get("citations") or [] if isinstance(c, dict)}
    text = flat(str(a.get("reponse", "")))
    return answered and bool(cited & set(q["articles"])) and all(re.search(p, text) for p in q["attendu"])


def run(mode, q):
    llm = Gemini(cache=True, attempts=6, timeout=60)
    version = {"agent": agent.ask, "simple_rag": agent.simple_rag, "model_alone": agent.model_alone}[mode]
    try:
        a = version(llm, q["question"])
    except LLMError as exc:
        if "HTTP" in str(exc):
            return {"id": q["id"], "erreur": str(exc)[:200]}
        a = {"statut": "illisible"}
    every = index().articles
    return {"id": q["id"], "type": q["type"], "correct": grade(q, a), "answer": a,
            "citation_problems": problems(a, every, every, q["question"]), "calls": llm.calls, "tokens_in": llm.tokens_in,
            "tokens_out": llm.tokens_out, "seconds": round(llm.seconds, 2)}


def search_eval(questions):
    llm, idx, out = Gemini(cache=True, attempts=6, timeout=60), index(), {}
    asked = [q for q in questions if q["articles"]]
    with ThreadPoolExecutor(4) as pool:
        vectors = list(pool.map(lambda q: llm.embed([q["question"]], "RETRIEVAL_QUERY")[0], asked))
    for mode in ("bm25", "dense", "hybrid"):
        hits = sum(bool({c["article"] for c in idx.search(q["question"], v, 6, mode)} & set(q["articles"]))
                   for q, v in zip(asked, vectors))
        out[mode] = f"{hits}/{len(asked)}"
    return out


def summary(mode, rows):
    times = sorted(r["seconds"] for r in rows)
    shown = [r for r in rows if r["answer"].get("statut") == "reponse"]
    by_type = {}
    for r in rows:
        good, total = by_type.get(r["type"], (0, 0))
        by_type[r["type"]] = (good + r["correct"], total + 1)
    mean = {k: round(sum(r[k] for r in rows) / len(rows), 1) for k in ("calls", "tokens_in", "tokens_out")}
    return {"version": mode, "date": time.strftime("%Y-%m-%d"), "model": Gemini().model,
            "correct": sum(r["correct"] for r in rows), "total": len(rows),
            "by_type": {k: f"{g}/{t}" for k, (g, t) in by_type.items()}, "answers_shown": len(shown),
            "shown_with_a_bad_citation_or_figure": sum(bool(r["citation_problems"]) for r in shown),
            "wrong_answers_shown": sum(not r["correct"] for r in shown),
            "median_seconds": times[len(times) // 2], "p95_seconds": times[int(len(times) * 0.95)],
            "mean_per_question": mean}


def main():
    load_env()
    mode = sys.argv[1]
    name = sys.argv[2] if len(sys.argv) > 2 else "questions"
    questions = json.loads((ROOT / f"data/{name}.json").read_text(encoding="utf-8"))
    if mode == "search":
        report = search_eval(questions)
    else:
        with ThreadPoolExecutor(4) as pool:
            rows = list(pool.map(lambda q: run(mode, q), questions))
        errors = [r for r in rows if "erreur" in r]
        if errors:
            print(len(errors), "questions not answered, run again to resume:", errors[0]["erreur"])
            raise SystemExit(1)
        report = {**summary(mode, rows), "rows": rows}
    (ROOT / f"reports/{name}_{mode}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
