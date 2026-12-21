"""Plain-code check of an answer: every quote must be in the article it names, every figure in a quoted article."""
import re
import unicodedata

NUMBERS = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9,
           "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "vingt": 20, "trente": 30}
REFERENCE = re.compile(
    r"\b(articles?|paragraphes?|points?|directive|règlement)\s*(\(ue\)\s*|n[o°]\s*)?(\d+/\d+|\d{1,3}\b)"
    r"(( et | à )\d{1,3}\b)*|\b20\d\d/\d+|\b(dsp|rts|lcbft)[- ]?\d+(-\d+)?")


def flat(text):
    text = unicodedata.normalize("NFKC", text).lower().replace("’", "'")
    text = re.sub(r"[«»\"“”]", "", text)
    return re.sub(r"\s+", " ", text).strip(" .;:,…")


def figures(text):
    """Figures in digits, '125 000' read as 125000. Article numbers are references, not facts."""
    text = re.sub(r"(?<=\d)[ .](?=\d{3}\b)", "", flat(text))
    return set(re.findall(r"\d+(?:,\d+)?", REFERENCE.sub(" ", text)))


def supported_figures(text):
    return figures(text) | {str(NUMBERS[w]) for w in re.findall(r"\w+", flat(text)) if w in NUMBERS}


def corrected_figures(text, question):
    """Figures of the question that the answer repeats only to say they are wrong ('et non 30 jours')."""
    denied = [s for s in re.split(r"(?<=[.!?])\s+", text)
              if re.search(r"\b(et non|non pas|faux|fausse|erronée?|inexacte?|contrairement|incorrecte?)\b", flat(s))]
    return figures(" ".join(denied)) & figures(question)


def problems(answer, articles, seen, question=""):
    """Empty list = the answer can be shown."""
    if answer.get("statut") != "reponse":
        return []
    citations = answer.get("citations")
    if not isinstance(citations, list) or not citations:
        return ["aucune citation"]
    out, source = [], ""
    for c in citations:
        c = c if isinstance(c, dict) else {}
        ref, quote = str(c.get("article", "")), str(c.get("extrait", ""))
        if ref not in articles or ref not in seen:
            out.append(f"{ref or 'article vide'} n'a pas été consulté")
            continue
        text = flat(articles[ref]["text"])
        pieces = [p for p in map(flat, re.split(r"[\[(]?(?:\.\.\.|…)[\])]?", quote)) if p]
        if sum(map(len, pieces)) < 15:
            out.append(f"extrait trop court pour {ref}")
        elif not all(p in text for p in pieces):
            out.append(f"l'extrait donné pour {ref} n'est pas mot pour mot dans l'article")
        else:
            source += " " + articles[ref]["text"]
    if not out:
        text = str(answer.get("reponse", ""))
        missing = figures(text) - supported_figures(source) - corrected_figures(text, question)
        if missing:
            out.append("chiffres absents des articles cités : " + ", ".join(sorted(missing)))
    return out
