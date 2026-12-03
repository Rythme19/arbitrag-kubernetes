"""Mesure si la recherche retrouve la bonne page parmi les k premiers passages. Sans LLM.

Une page attendue s'écrit « <fichier sans extension> p.N » ; plusieurs pages sont
séparées par « ; ». Les questions hors_livret n'ont pas de page : elles sont ignorées.
"""
import sys
from pathlib import Path

import pandas as pd

from search import charger_passages, chercher, detecter_jeu

RACINE = Path(__file__).parent.parent
K = (1, 4, 10)  # 4 est la valeur utilisée par l'interface


def rangs(trouvees: list[str], attendues: set[str]) -> tuple[int | None, int | None]:
    """Rang de la première page attendue, et rang auquel elles sont toutes trouvées."""
    positions = [trouvees.index(page) + 1 for page in attendues if page in trouvees]
    premier = min(positions, default=None)
    toutes = max(positions) if len(positions) == len(attendues) else None
    return premier, toutes


def mesurer(passages: pd.DataFrame, questions: pd.DataFrame, filtre: bool = True) -> pd.DataFrame:
    # Limite : on juge la page, pas le passage ; le bon passage de la bonne page
    # peut manquer. Pour être plus strict, ajouter un extrait attendu au CSV.
    jeux = sorted(passages["jeu"].unique())
    lignes = []
    for q in questions.dropna(subset=["source_attendue"]).itertuples():
        jeu = detecter_jeu(q.question, jeux) if filtre else None
        r = chercher(passages, q.question, jeu=jeu, k=max(K))
        trouvees = [f"{Path(f).stem} p.{p}" for f, p in zip(r["fichier"], r["page"])]
        premier, toutes = rangs(trouvees, set(q.source_attendue.split(";")))
        lignes.append((q.id, q.jeu, q.difficulte, premier, toutes))
    colonnes = ["id", "jeu", "difficulte", "rang", "rang_toutes"]
    return pd.DataFrame(lignes, columns=colonnes).astype({"rang": "Int64", "rang_toutes": "Int64"})


def resumer(resultats: pd.DataFrame, par: str) -> pd.DataFrame:
    reussites = {f"top{k}": resultats["rang"].le(k).fillna(False).astype(int) for k in K}
    return resultats.assign(**reussites).groupby(par)[list(reussites)].sum().assign(
        total=resultats.groupby(par).size())


if __name__ == "__main__":
    assert rangs(["a p.1", "b p.2", "a p.3"], {"a p.3", "b p.2"}) == (2, 3)
    assert rangs(["a p.1"], {"a p.1", "a p.2"}) == (1, None)
    assert rangs([], {"a p.1"}) == (None, None)

    version = sys.argv[1] if len(sys.argv) > 1 else "tfidf"
    questions = pd.read_csv(RACINE / "eval" / "questions.csv")
    passages = charger_passages()
    resultats = mesurer(passages, questions)
    sortie = RACINE / "results" / f"recherche_{version}.csv"
    sortie.parent.mkdir(exist_ok=True)
    resultats.to_csv(sortie, index=False)

    total = len(resultats)
    for k in K:
        n = int(resultats["rang"].le(k).sum())
        print(f"top{k} : {n}/{total} ({n / total:.0%})")
    # Beaucoup de livrets sont courts : sans filtre par jeu, la mesure est plus exigeante.
    sans = mesurer(passages, questions, filtre=False)
    print("sans filtre par jeu : " + ", ".join(f"top{k} {int(sans['rang'].le(k).sum())}/{total}" for k in K))
    # « livret » : mots proches du texte ; « joueur » : question posée comme à table.
    formulation = questions.set_index("id")["formulation"]
    par_formulation = [r.assign(formulation=r["id"].map(formulation)) for r in (resultats, sans)]
    print("\nPar formulation, avec filtre :", resumer(par_formulation[0], "formulation"), sep="\n")
    print("\nPar formulation, sans filtre :", resumer(par_formulation[1], "formulation"), sep="\n")
    print(resumer(resultats, "difficulte"), resumer(resultats, "jeu"), sep="\n\n")
    combi = resultats[resultats["difficulte"] == "combinaison"]
    print(f"\ncombinaison, toutes les pages dans le top4 : {int(combi['rang_toutes'].le(4).sum())}/{len(combi)}")
    print("\nÉchecs au top4 (id, rang) :")
    print(resultats[~resultats["rang"].le(4).fillna(False)][["id", "jeu", "rang"]].to_string(index=False))
    print(f"\nDétail écrit dans {sortie.relative_to(RACINE)}")
