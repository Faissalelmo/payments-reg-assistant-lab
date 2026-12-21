"""Official Journal HTML -> data/articles.json (whole articles) and data/chunks.json (passages to search)."""
import json
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXTS = {"32015L2366": "DSP2", "32018R0389": "RTS", "32015L0849": "LCBFT"}
MAX_CHARS = 1400


class ArticleParser(HTMLParser):
    """Collects the text of each <div id="art_N"> (annexes and recitals are left out)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.articles, self.stack, self.current = {}, [], None
        self.kind = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "div":
            match = re.fullmatch(r"art_(\d+)", attrs.get("id", ""))
            self.stack.append(bool(match))
            if match:
                self.current = self.articles.setdefault(int(match[1]), {"title": "", "lines": [""]})
        if tag == "p" and self.current is not None:
            self.kind = attrs.get("class", "")
            self.current["lines"].append("")

    def handle_endtag(self, tag):
        if tag == "div" and self.stack and self.stack.pop():
            self.current = None

    def handle_data(self, data):
        if self.current is None:
            return
        if "ti-art" in self.kind and "sti-art" not in self.kind:
            return
        if "sti-art" in self.kind:
            self.current["title"] += data
        else:
            self.current["lines"][-1] += data


def clean(text):
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def join_markers(lines):
    """'a)' and its text are two table cells: put them back on one line."""
    out = []
    for line in filter(None, map(clean, lines)):
        if out and re.fullmatch(r"(\(?[a-z]{1,5}\)|\d{1,2}\)|—|–)", out[-1]):
            out[-1] += " " + line
        else:
            out.append(line)
    return out


def split(lines):
    parts, size = [[]], 0
    for line in lines:
        if parts[-1] and size + len(line) > MAX_CHARS:
            parts.append([])
            size = 0
        parts[-1].append(line)
        size += len(line)
    return ["\n".join(p) for p in parts]


def main():
    articles, chunks = {}, []
    for celex, short in TEXTS.items():
        parser = ArticleParser()
        parser.feed((ROOT / f"data/source/{celex}.html").read_text(encoding="utf-8"))
        for number, art in sorted(parser.articles.items()):
            lines = join_markers(art["lines"])
            if not lines:
                continue
            ref = f"{short}-{number}"
            title = clean(art["title"])
            articles[ref] = {"title": title, "text": "\n".join(lines)}
            for i, part in enumerate(split(lines)):
                chunks.append({"id": f"{ref}#{i}", "article": ref, "title": title, "text": part})
    for name, value in (("articles", articles), ("chunks", chunks)):
        (ROOT / f"data/{name}.json").write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    for short in TEXTS.values():
        print(short, sum(a.startswith(short + "-") for a in articles), "articles")
    print(len(chunks), "chunks, longest", max(len(c["text"]) for c in chunks))


if __name__ == "__main__":
    main()
