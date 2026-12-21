"""No network: the model is replaced by a script of answers."""
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app as web  # noqa: E402
from regassist.agent import ask  # noqa: E402
from regassist.llm import LLMError  # noqa: E402
from regassist.search import index  # noqa: E402
from regassist.verify import figures, problems  # noqa: E402

ARTICLES = index().articles
QUOTE = "le montant individuel de l'opération de paiement électronique sans contact ne dépasse pas 50 EUR"


def answer(text="Le plafond est de 50 EUR.", article="RTS-11", quote=QUOTE):
    return {"statut": "reponse", "reponse": text, "citations": [{"article": article, "extrait": quote}]}


class FakeModel:
    calls = tokens_in = tokens_out = 0

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def embed(self, texts, task):
        raise LLMError("offline")

    def chat(self, messages, tools=None):
        self.sent.append(messages)
        reply = self.replies.pop(0)
        return reply if "role" in reply else {"role": "assistant", "content": json.dumps(reply)}


def tool_call(name, **args):
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": "1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def test_corpus_is_complete():
    counts = {s: sum(a.startswith(s + "-") for a in ARTICLES) for s in ("DSP2", "RTS", "LCBFT")}
    assert counts == {"DSP2": 117, "RTS": 38, "LCBFT": 69}


def test_answer_key_facts_exist_in_the_articles():
    for q in json.loads((Path(web.__file__).parent / "data/questions.json").read_text(encoding="utf-8")):
        assert all(a in ARTICLES for a in q["articles"]), q["id"]


def test_good_answer_passes():
    assert problems(answer(), ARTICLES, ["RTS-11"]) == []


@pytest.mark.parametrize("bad", [
    answer(quote="le montant individuel ne dépasse pas 500 EUR par opération"),
    answer(text="Le plafond est de 500 EUR."),
    answer(article="RTS-16"),
    answer(article="RTS-999"),
    answer(quote="50 EUR"),
    {"statut": "reponse", "reponse": "50 EUR", "citations": []},
    {"statut": "reponse", "reponse": "50 EUR", "citations": ["RTS-11"]},
])
def test_bad_answers_are_caught(bad):
    assert problems(bad, ARTICLES, ["RTS-11", "RTS-16"])


def test_quote_may_skip_words_with_an_ellipsis():
    cut = "demander le remboursement (...) d’une opération de paiement autorisée"
    assert problems(answer("Il a huit semaines.", "DSP2-77", cut), ARTICLES, ["DSP2-77"]) == []


def test_article_not_consulted_is_refused():
    assert problems(answer(), ARTICLES, ["RTS-16"])


def test_figures_ignore_references_and_join_thousands():
    assert figures("Selon l'article 7, points 1 à 5, 125 000 EUR (DSP2-7).") == {"125000"}


def test_number_written_in_words_supports_digits():
    quote = "au plus tard dans un délai de treize mois suivant la date de débit"
    assert problems(answer("Le délai est de 13 mois.", "DSP2-71", quote), ARTICLES, ["DSP2-71"]) == []


def test_wrong_figure_of_the_question_may_be_repeated_only_to_deny_it():
    ask_500 = "Pourquoi le plafond est-il de 500 euros ?"
    assert problems(answer("Le plafond est de 50 EUR, et non 500 EUR."), ARTICLES, ["RTS-11"], ask_500) == []
    assert problems(answer("Le plafond est de 500 EUR."), ARTICLES, ["RTS-11"], ask_500)
    assert problems(answer("Le plafond est de 50 EUR, et non 700 EUR."), ARTICLES, ["RTS-11"], ask_500)


def test_agent_searches_again_before_refusing():
    no = {"statut": "pas_dans_les_textes", "reponse": "Le plafond est peut-être 99 EUR.", "citations": []}
    model = FakeModel(no, tool_call("lire_article", article="RTS-11"), answer())
    assert ask(model, "blanchiment")["statut"] == "reponse"
    result = ask(FakeModel(no, no), "Livret A")
    assert result["statut"] == "pas_dans_les_textes" and "99" not in result["reponse"]


def test_agent_repairs_once():
    model = FakeModel(answer("Le plafond est de 500 EUR."), answer())
    result = ask(model, "plafond paiement sans contact au point de vente")
    assert result["statut"] == "reponse" and result["repairs"] == 1
    assert "500" in model.sent[1][-1]["content"]


def test_agent_refuses_after_a_second_bad_answer():
    result = ask(FakeModel(answer("500 EUR"), answer("600 EUR")), "plafond paiement sans contact au point de vente")
    assert result["statut"] == "pas_dans_les_textes" and "600" not in result["reponse"]


def test_agent_reads_an_article_with_a_tool():
    model = FakeModel(tool_call("lire_article", article="RTS-11"), answer())
    assert ask(model, "blanchiment")["statut"] == "reponse"


def test_agent_stops_when_the_model_never_answers():
    calls = [tool_call("rechercher", requete="paiement") for _ in range(4)]
    result = ask(FakeModel(*calls, {"role": "assistant", "content": "je ne sais pas"}), "paiement")
    assert result["statut"] == "pas_dans_les_textes" and result["turns"] == 5


def test_api(monkeypatch, caplog):
    web.recent.clear()
    client = TestClient(web.app)
    monkeypatch.setattr(web, "Gemini", lambda: FakeModel(answer()))
    with caplog.at_level("INFO", logger="regassist"):
        r = client.post("/api/ask", json={"question": "plafond paiement sans contact au point de vente ?"})
    assert r.status_code == 200 and r.json()["sources"][0]["article"] == "RTS-11"
    assert "plafond" not in caplog.text  # the question is not logged
    assert client.post("/api/ask", json={"question": "x" * 301}).status_code == 422
    assert "Assistant" in client.get("/").text


def test_api_limits_and_hides_errors(monkeypatch):
    web.recent.clear()
    client = TestClient(web.app)

    def broken():
        raise RuntimeError("secret detail")

    model = FakeModel()
    model.chat = lambda *a: broken()
    monkeypatch.setattr(web, "Gemini", lambda: model)
    codes = [client.post("/api/ask", json={"question": "sans contact ?"}) for _ in range(web.PER_MINUTE + 1)]
    assert [c.status_code for c in codes] == [503] * web.PER_MINUTE + [429]
    assert "secret" not in codes[0].text


def test_gate_blocks_a_worse_or_unmeasured_version():
    sys.path.insert(0, str(Path(web.__file__).parent / "scripts"))
    from gate import failures
    good = {"correct": 60, "total": 60, "shown_with_a_bad_citation_or_figure": 0, "wrong_answers_shown": 0}
    assert failures(good, "a", "a") == []
    assert failures(good, "a", "b")
    assert failures({**good, "correct": 56}, "a", "a")
    assert failures({**good, "wrong_answers_shown": 1}, "a", "a")
