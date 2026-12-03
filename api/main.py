"""Tier 2 : l'API d'ArbitRAG. Lancer avec : uvicorn api.main:app

Lit les passages dans Postgres (tier 3), fait la recherche TF-IDF et appelle le LLM.
Le front (tier 1) ne parle qu'à cette API.
"""
import os
from contextlib import asynccontextmanager

import pandas as pd
import psycopg
from fastapi import FastAPI
from pydantic import BaseModel

from src import llm
from src.search import charger_passages, chercher, detecter_jeu

DSN = os.environ.get("DATABASE_URL", "postgresql://arbitrag:arbitrag@localhost:5432/arbitrag")
COLONNES = ["jeu", "fichier", "page", "texte"]


def lire_passages() -> pd.DataFrame:
    """Charge les passages depuis Postgres. Remplit la table au premier démarrage."""
    with psycopg.connect(DSN) as connexion:
        connexion.execute(
            "CREATE TABLE IF NOT EXISTS passages (id serial PRIMARY KEY, jeu text, fichier text, page int, texte text)"
        )
        if connexion.execute("SELECT count(*) FROM passages").fetchone()[0] == 0:
            # Limite : deux répliques qui démarrent ensemble peuvent remplir deux fois ;
            # passer par un Job Kubernetes d'initialisation si on monte à plusieurs répliques.
            lignes = charger_passages()[COLONNES].itertuples(index=False)
            with connexion.cursor() as curseur:
                curseur.executemany(
                    "INSERT INTO passages (jeu, fichier, page, texte) VALUES (%s, %s, %s, %s)",
                    [(j, f, int(p), t) for j, f, p, t in lignes],
                )
        rangs = connexion.execute(f"SELECT {', '.join(COLONNES)} FROM passages ORDER BY id").fetchall()
    return pd.DataFrame(rangs, columns=COLONNES)


@asynccontextmanager
async def demarrage(app: FastAPI):
    app.state.passages = lire_passages()
    yield


app = FastAPI(title="ArbitRAG API", lifespan=demarrage)


class Question(BaseModel):
    question: str
    jeu: str | None = None
    avec_llm: bool = False


@app.get("/sante")
def sante():
    return {"ok": True}


@app.get("/jeux")
def jeux():
    passages = app.state.passages
    return {
        "jeux": sorted(passages["jeu"].unique()),
        "nb_passages": len(passages),
        "llm": llm.cle_presente(),
    }


@app.post("/question")
def question(q: Question):
    passages = app.state.passages
    jeu = q.jeu or detecter_jeu(q.question, sorted(passages["jeu"].unique()))
    resultats = chercher(passages, q.question, jeu=jeu)
    sources = [
        {"numero": n, "jeu": r.jeu, "page": int(r.page), "fichier": r.fichier, "texte": r.texte}
        for n, r in enumerate(resultats.itertuples(), start=1)
    ]
    reponse = {"jeu": jeu, "sources": sources}
    if sources and q.avec_llm and llm.cle_presente():
        try:
            reponse["arbitrage"] = llm.arbitrer(q.question, sources)
        except RuntimeError as erreur:
            reponse["erreur"] = str(erreur)
    return reponse
