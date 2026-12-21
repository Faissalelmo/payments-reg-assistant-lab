"""Check a running site from outside. Usage: smoke.py https://my-site.vercel.app"""
import json
import sys
import time

import httpx

CASES = [("Ma carte a été volée : combien puis-je perdre au maximum ?", "reponse", "DSP2-74"),
         ("Pourquoi les banques ont-elles 30 jours pour rembourser une opération non autorisée ?", "reponse", "DSP2-73"),
         ("Quel est le plafond du Livret A ?", "pas_dans_les_textes", None)]


def main():
    base, bad = sys.argv[1].rstrip("/"), 0
    health = httpx.get(f"{base}/api/health", timeout=60).json()
    print("health", json.dumps(health))
    bad += not health["ok"]
    for question, status, article in CASES:
        started = time.perf_counter()
        r = httpx.post(f"{base}/api/ask", json={"question": question}, timeout=70)
        d = r.json()
        good = (r.status_code == 200 and d["statut"] == status
                and (article is None or article in [s["article"] for s in d["sources"]]))
        bad += not good
        print("ok  " if good else "FAIL", r.status_code, f"{time.perf_counter() - started:.1f}s", d.get("reponse") or d)
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()
