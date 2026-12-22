"""Draw docs/overview.svg from the measured reports (no figure is typed by hand).

    python scripts/render_overview.py
"""
import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
R = ROOT / "reports"


def load(name):
    return json.loads((R / f"{name}.json").read_text(encoding="utf-8"))


alone, rag, agent = (load(f"holdout_{n}") for n in ("model_alone", "simple_rag", "agent"))
articles = len(json.loads((ROOT / "data" / "articles.json").read_text(encoding="utf-8")))
chunks = len(json.loads((ROOT / "data" / "chunks.json").read_text(encoding="utf-8")))
model = agent["model"]


def t(x, y, s, size=14, fill="#d4d4d4", weight=None, anchor=None, extra=""):
    a = f' text-anchor="{anchor}"' if anchor else ""
    w = f' font-weight="{weight}"' if weight else ""
    return f'<text x="{x}" y="{y}"{a} fill="{fill}" font-size="{size}"{w}{extra}>{escape(str(s))}</text>'


out = [
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 680" '
    'font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif">',
    '<defs><radialGradient id="bg" cx="22%" cy="18%" r="90%"><stop offset="0%" stop-color="#0f1830"/>'
    '<stop offset="45%" stop-color="#0a0a0a"/><stop offset="100%" stop-color="#0a0a0a"/></radialGradient>'
    '<marker id="ah" markerWidth="9" markerHeight="9" refX="6" refY="3" orient="auto">'
    '<path d="M0,0 L6,3 L0,6 Z" fill="#3b82f6"/></marker></defs>',
    '<rect width="1200" height="680" fill="url(#bg)"/>',
    '<rect x="40" y="36" width="1120" height="608" rx="18" fill="#111111" stroke="#262626" stroke-width="1.5"/>',
    '<circle cx="74" cy="65" r="6.5" fill="#ff5f57"/><circle cx="98" cy="65" r="6.5" fill="#febc2e"/>'
    '<circle cx="122" cy="65" r="6.5" fill="#28c840"/>',
    t(600, 70, "payments-reg-assistant.vercel.app", 14, "#8b8b8b", anchor="middle"),
    '<line x1="40" y1="94" x2="1160" y2="94" stroke="#1e1e1e" stroke-width="1.5"/>',
    t(76, 140, "EU Payments Regulation Assistant, Cited and Checked", 28, "#fafafa", 700),
    t(76, 168, f"Answers in French from PSD2, the SCA rules and AMLD4 ({articles} articles), "
               "citing the exact article, or says it does not know.", 14, "#a3a3a3"),
    t(76, 196, "WORKFLOW", 12, "#6b7280", 600, extra=' letter-spacing="1.5"'),
]

boxes = [
    ("Question", "French, free text", False),
    ("Search", f"meaning, top 6 of {chunks}", False),
    ("LangGraph agent", "search, read article", True),
    ("Check in code", "quote + figures exist", True),
    ("Answer", "cited article, or refuse", False),
]
x = 76
for i, (head, sub, hi) in enumerate(boxes):
    cx = x + 95
    out.append(f'<rect x="{x}" y="212" width="190" height="74" rx="12" fill="#0d0d0d" '
               f'stroke="{"#3b82f6" if hi else "#2a2a2a"}"/>')
    out.append(t(cx, 244, head, 15, "#fafafa", 600, "middle"))
    out.append(t(cx, 266, sub, 12, "#9ca3af", anchor="middle"))
    if i < len(boxes) - 1:
        out.append(f'<line x1="{x + 194}" y1="249" x2="{x + 214}" y2="249" stroke="#3b82f6" '
                   'stroke-width="1.8" marker-end="url(#ah)"/>')
    x += 218

out.append(t(76, 352, f"CORRECT ON {agent['total']} HELD-OUT QUESTIONS · {model}", 12, "#6b7280", 600,
             extra=' letter-spacing="1.5"'))
rows = [("Model alone, no texts", alone, "#334155"), ("Simple RAG, one call", rag, "#334155"),
        ("Agent + check", agent, "#3b82f6")]
y = 377
for label, r, color in rows:
    w = round(300 * r["correct"] / r["total"])
    out.append(t(76, y + 14, label, 14))
    out.append(f'<rect x="250" y="{y}" width="300" height="20" rx="5" fill="#1a1a1a"/>')
    out.append(f'<rect x="250" y="{y}" width="{w}" height="20" rx="5" fill="{color}"/>')
    out.append(t(562, y + 15, f"{r['correct']}/{r['total']}", 14, "#fafafa", 600))
    y += 34

out.append(t(690, 352, "ANSWERS SHOWN, HELD-OUT", 12, "#6b7280", 600, extra=' letter-spacing="1.5"'))
tiles = [
    (690, 362, f"{alone['wrong_answers_shown']} → {agent['wrong_answers_shown']}",
     "wrong answers, alone → agent"),
    (918, 362, f"{agent['shown_with_a_bad_citation_or_figure']}/{agent['answers_shown']}",
     "unverifiable quotes (alone: "
     f"{alone['shown_with_a_bad_citation_or_figure']}/{alone['answers_shown']})"),
    (690, 458, agent["by_type"]["premisse_fausse"],
     f"false premises corrected (alone: {alone['by_type']['premisse_fausse']})"),
    (918, 458, f"{agent['mean_per_question']['calls']} vs {rag['mean_per_question']['calls']:g}",
     "model calls, agent vs RAG"),
]
for tx, ty, big, small in tiles:
    out.append(f'<rect x="{tx}" y="{ty}" width="212" height="82" rx="12" fill="#0d0d0d" stroke="#2a2a2a"/>')
    out.append(t(tx + 18, ty + 40, big, 28, "#3b82f6", 700))
    out.append(t(tx + 18, ty + 64, small, 12.5, "#a3a3a3"))

out.append(t(76, 600, "The texts make the difference, not the agent: simple RAG scores the same. "
                      "Questions and answer key by the same author. Not legal advice.", 12.5, "#6b7280"))
out.append("</svg>")

(ROOT / "docs").mkdir(exist_ok=True)
(ROOT / "docs" / "overview.svg").write_text("\n".join(out) + "\n", encoding="utf-8")
print("docs/overview.svg written")
