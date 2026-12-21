# Assistant réglementaire paiements

Un assistant qui répond à des questions sur trois textes européens et cite l'article exact : la DSP2
(directive 2015/2366), le règlement sur l'authentification forte (2018/389) et la directive
anti-blanchiment (2015/849). S'il ne trouve pas la réponse dans ces textes, il le dit.

**En ligne :** https://payments-reg-assistant.vercel.app

Projet personnel, construit avec un assistant de code IA. Ce n'est pas un conseil juridique.

## Résultats

Modèle : `gemini-3.5-flash-lite`. Une réponse est juste si elle donne les faits attendus **et** cite un article
accepté, ou si elle refuse quand la réponse n'est pas dans les textes. La notation est faite par du code.

**20 questions nouvelles**, écrites avant les corrections et posées une seule fois :

| Version | Justes | Réponses fausses affichées | Citation ou chiffre non vérifiable |
|---|---|---|---|
| Modèle seul, sans les textes | 12/20 | 8 | 17 sur 17 |
| RAG simple, un seul appel | 20/20 | 0 | 0 sur 17 |
| Agent avec contrôle | 20/20 | 0 | 0 sur 17 |

**60 questions de mise au point**, celles qui ont servi à régler l'assistant :

| Version | Premier essai | Après corrections |
|---|---|---|
| Modèle seul | 43/60 | non remesuré |
| RAG simple | 58/60 | 60/60 |
| Agent avec contrôle | 56/60 | 60/60 |

Ce qu'il faut en retenir :

- **Ce sont les textes fournis qui font la différence**, pas l'agent. Sur ces questions, un RAG simple fait aussi
  bien. L'agent coûte plus : 1,3 appel et 2 661 tokens d'entrée par question, contre 1 appel et 1 799.
- **Au premier essai, l'agent était moins bon que le RAG simple.** Il abandonnait après une recherche, et le contrôle
  l'empêchait de répéter un chiffre faux pour le corriger. Ces deux points sont corrigés.
- **Le contrôle est une garantie, pas un gain mesuré ici.** Il assure que chaque extrait affiché existe mot pour mot
  dans l'article cité. Il ne prouve pas que le raisonnement est bon.
- **80 questions, c'est peu**, et les questions, le corrigé et l'assistant ont le même auteur.
- La recherche par le sens met le bon article dans les 6 premiers passages 49 fois sur 49. La recherche par mots
  (BM25) y arrive 43 fois, et le mélange des deux 47 fois.
- Temps de réponse des modèles, agent, sur les 60 questions : 2,2 s en médiane, 16,9 s au 95e centile.

Les réponses complètes sont dans `reports/`, le premier essai dans `reports/first_run/`.

## Fonctionnement

```
question -> recherche (6 passages) -> modèle --(outils : rechercher, lire_article)--+
                                        ^  ^                                        |
                                        |  +----------------------------------------+
                                        +-- une correction -- contrôle en code -> réponse, ou refus
```

- **Agent** (`regassist/agent.py`, LangGraph) : 5 tours au plus, et une seconde recherche avant tout refus.
- **Contrôle** (`regassist/verify.py`) : l'extrait doit figurer mot pour mot dans un article que l'agent a consulté,
  et chaque chiffre de la réponse dans un article cité. Sinon : une correction, puis un refus.
- **Site** (`app.py`, FastAPI, déployé sur Vercel) : le journal garde la durée, les tokens et le résultat du contrôle,
  jamais le texte de la question. Si les embeddings ne répondent pas, la recherche par mots prend le relais.
- **Avant une mise en ligne** (`scripts/gate.py`) : refus si moins de 95 % de réponses justes, si une réponse affichée
  est fausse ou mal citée, ou si l'assistant a changé depuis la mesure.
- **Après** (`scripts/smoke.py URL`) : trois questions posées au site, dont une qui doit être refusée.

## Limites

- Textes dans leur **version d'origine** au Journal officiel, sans les modifications ultérieures ni les annexes.
- Offre gratuite de Gemini : 15 requêtes par minute et 500 par jour. Au-delà, le site demande de réessayer.
- La limite de 6 questions par minute et par visiteur est propre à chaque instance : c'est un frein, pas une protection.

## Lancer le projet

```bash
uv venv --python 3.12 .venv && uv pip install -r requirements.txt pytest uvicorn
cp .env.example .env                      # y mettre GEMINI_API_KEY
python scripts/build_corpus.py            # textes -> articles et passages
python scripts/build_vectors.py           # embeddings
pytest -q tests                           # 23 tests, sans réseau
python scripts/evaluate.py agent          # ou simple_rag, model_alone, search ; ajouter holdout
python scripts/gate.py --stamp
uvicorn app:app
```

Source des textes : EUR-Lex, © Union européenne, 1998-2026.
