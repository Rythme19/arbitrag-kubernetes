"""Fait répondre le LLM à la base de tests : seul, puis avec la recherche.

ATTENTION : consomme le quota Groq (2 appels par question). Les réponses déjà
enregistrées ne sont pas redemandées : on peut relancer après une coupure.
La correction (juste ou faux) se fait ensuite à la main.
"""
import sys
import time
from pathlib import Path

import pandas as pd

import llm
from search import charger_passages, chercher, detecter_jeu

RACINE = Path(__file__).parent.parent
CONSIGNE_SEUL = (
    "Tu es l'arbitre d'un jeu de société. Réponds à la question d'après ta connaissance "
    "des règles officielles. Si tu ne connais pas la réponse, dis-le. "
    'Réponds en JSON avec exactement ces champs : "verdict" (la réponse en quelques mots), '
    '"explication" (une ou deux phrases), "trouve_dans_le_livret" (true si tu connais la '
    "règle, false sinon)."
)


def lire_modifications() -> dict[int, list[tuple[str, str, str]]]:
    table = pd.read_csv(RACINE / "eval" / "modifications.csv")
    return {i: list(g[["fichier", "motif", "remplacement"]].itertuples(index=False, name=None))
            for i, g in table.groupby("question_id")}


def retrouver(passages: pd.DataFrame, question: str, jeux: list[str]) -> tuple[pd.DataFrame, list[dict]]:
    # Mêmes réglages que l'interface : filtre par jeu détecté, 4 passages.
    r = chercher(passages, question, jeu=detecter_jeu(question, jeux))
    extraits = [{"numero": n, "jeu": p.jeu, "page": p.page, "texte": p.texte}
                for n, p in enumerate(r.itertuples(), start=1)]
    return r, extraits


def avec_attente(appel, essais: int = 15) -> dict:
    """Réessaie quand le quota par minute est dépassé (erreur 429)."""
    for _ in range(essais - 1):
        try:
            return appel()
        except RuntimeError as erreur:
            if " 429 " not in str(erreur):
                raise
            if "per day" in str(erreur):
                sys.exit(f"Quota du jour atteint, relancer plus tard. {erreur}")
            time.sleep(20)
    return appel()


if __name__ == "__main__":
    if not llm.cle_presente():
        sys.exit("GROQ_API_KEY absente de .env")
    version = sys.argv[1] if len(sys.argv) > 1 else "tfidf"
    sortie = RACINE / "results" / f"reponses_{version}.csv"
    lignes = pd.read_csv(sortie).to_dict("records") if sortie.exists() else []
    faites = {(ligne["id"], ligne["mode"]) for ligne in lignes}
    passages = charger_passages()
    jeux = sorted(passages["jeu"].unique())
    echecs = 0
    modifs = lire_modifications()
    for q in pd.read_csv(RACINE / "eval" / "questions.csv").itertuples():
        # « modifie » : la même recherche, sur un livret dont une règle a été faussée.
        for mode in ("seul", "recherche") + (("modifie",) if q.id in modifs else ()):
            if (q.id, mode) in faites:
                continue
            pages = ""
            if mode == "seul":
                messages = [{"role": "system", "content": CONSIGNE_SEUL},
                            {"role": "user", "content": q.question}]
            else:
                source = charger_passages(modifs[q.id]) if mode == "modifie" else passages
                r, extraits = retrouver(source, q.question, jeux)
                pages = ";".join(f"{Path(f).stem} p.{p}" for f, p in zip(r["fichier"], r["page"]))
                messages = llm.construire_messages(q.question, extraits)
            try:
                reponse = avec_attente(lambda: llm.appeler(messages))
            except RuntimeError as erreur:
                echecs += 1
                print(q.id, mode, "ÉCHEC", erreur, flush=True)
                continue
            lignes.append({"id": q.id, "mode": mode, "difficulte": q.difficulte,
                           "verdict": reponse["verdict"], "explication": reponse["explication"],
                           "trouve_dans_le_livret": reponse["trouve_dans_le_livret"], "pages": pages})
            sortie.parent.mkdir(exist_ok=True)
            pd.DataFrame(lignes).to_csv(sortie, index=False)
            print(q.id, mode, "ok", flush=True)
    print(f"{len(lignes)} réponses dans {sortie.relative_to(RACINE)}, {echecs} échecs")
