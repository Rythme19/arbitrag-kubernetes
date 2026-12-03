# ArbitRAG : rapport intermédiaire

Rendu du 01/12/2026. Le détail de chaque problème est dans `JOURNAL.md`.

## En une phrase

On pose une question de règle sur un jeu de société ; le système retrouve les
passages du livret officiel, puis un LLM rédige la réponse en les citant, ou dit
que le livret ne répond pas.

## La pipeline

```
livrets (PDF, scans)
  → extraction page par page        src/extract.py, src/ocr.swift
  → data/processed/pages.parquet    le dataset
  → passages d'environ 800 car.     src/search.py
  → recherche TF-IDF, 4 passages    src/search.py (filtre sur le jeu cité)
  → réponse en JSON avec sources    src/llm.py (Groq, openai/gpt-oss-20b)
  → interface de discussion         app.py (Streamlit)
```

## Le dataset

11 jeux en français, 113 pages, 425 passages. Trois livrets sont des scans ou
des images passés en reconnaissance de texte. Liste et sources dans le README.

## Comment on sait si ça marche

- **89 questions** avec réponse et page attendues (`eval/questions.csv`) :
  38 directes, 27 cas limites, 13 combinaisons de règles, 11 hors livret.
- **Deux formulations** : 45 avec les mots du livret, 44 « comme à table ».
- **Recherche mesurée à part**, sans LLM : la bonne page est-elle dans les k
  premiers passages ?
- **Trois configurations de réponse** : LLM seul, LLM + recherche, et LLM +
  recherche sur un livret dont on a faussé une règle (10 règles, pour voir si le
  LLM lit le livret ou récite sa mémoire).

## Résultats de la recherche

78 questions ont une page attendue.

| | top 1 | top 4 | top 10 |
|---|---|---|---|
| Avec filtre par jeu | 45 | 68 | 76 |
| Sans filtre | 27 | 57 | 65 |

Au top 4 :

| Formulation | Avec filtre | Sans filtre |
|---|---|---|
| Mots du livret | 40/40 (100 %) | 35/40 (88 %) |
| Comme à table | 28/38 (74 %) | 22/38 (58 %) |

**Ce qu'on en retient :** le 100 % obtenu au premier essai venait surtout des
questions, qui reprenaient les mots du livret. Posées comme à table, une
question sur quatre ne ramène pas la bonne page. La recherche par mots ne
comprend pas les synonymes (« brigand » pour « Voleur »).

## Résultats des réponses

Mesure du 29/11/2026, `openai/gpt-oss-20b`, température 0. Correction faite à la
main, proposée par un assistant et **à relire** (colonne `note` de
`results/reponses_tfidf.csv`).

Sur les 78 questions qui ont une page attendue :

| | Juste | Partiel | Faux | Sans réponse |
|---|---|---|---|---|
| LLM seul | 37 | 2 | 28 | 11 |
| LLM + recherche | 57 | 6 | 15 | 0 |

« Sans réponse » : l'API a refusé la réponse du LLM seul (JSON non valide). Pour
comparer à armes égales, sur les **67 questions où les deux ont répondu** : 37
justes pour le LLM seul, **50 pour le LLM avec recherche**.

| LLM + recherche | Justes |
|---|---|
| Questions avec les mots du livret | 34/40 (85 %) |
| Questions « comme à table » | 23/38 (61 %) |

**Hors livret** (11 questions, avec recherche) : 10 fois le système dit que le
livret ne répond pas, 1 réponse partielle. Le LLM seul n'est pas noté ici.

### Le LLM lit-il le livret ou récite-t-il ?

Sur les **10 règles faussées**, le LLM a donné **10 fois la valeur du livret
modifié** (13 points à Catan au lieu de 10, prêt autorisé au Monopoly…). Quand
le bon passage lui est donné, il le suit plutôt que sa mémoire.

### Où la recherche apporte, et où elle n'apporte rien

Justes sur les questions où les deux ont répondu :

| Jeu | LLM seul | Avec recherche | Questions |
|---|---|---|---|
| Skyjo | 1 | 6 | 7 |
| UNO Express | 4 | 8 | 8 |
| Dobble | 1 | 3 | 6 |
| Aventuriers du Rail | 4 | 5 | 6 |
| Harmonies | 2 | 3 | 3 |
| Loups-Garous | 3 | 4 | 5 |
| Wingspan | 2 | 3 | 5 |
| Root | 1 | 2 | 6 |
| Carcassonne | 6 | 5 | 7 |
| Catan | 6 | 5 | 7 |
| Monopoly | 7 | 6 | 7 |

Sur les jeux très connus (Monopoly, Catan, Carcassonne), le LLM seul fait aussi
bien ou mieux : ils servent de témoin. Le gain est net sur Skyjo et UNO Express.

### D'où viennent les 21 réponses fausses ou partielles avec recherche

| Cause | Nombre | Exemples (id) |
|---|---|---|
| La bonne page n'est pas dans les 4 premiers | 8 | 49, 69, 70, 83 |
| Bonne page, mais pas le bon passage | 5 | 32, 46, 78, 81 |
| Passage présent, réponse fausse ou incomplète | 8 | 12, 67, 87 |

Classement par recherche de mot-clé dans les passages, à vérifier cas par cas.
Plus de la moitié (13/21) vient de la recherche et du découpage : c'est là que
porteront les améliorations.

## Limites connues

- La recherche est jugée à la page : le bon passage de la bonne page peut manquer.
- Un titre de section peut être sur une page et la règle sur la suivante (Dobble,
  « La patate chaude ») : le LLM ne fait plus le lien.
- Les questions « comme à table » ont été rédigées après lecture des livrets, par
  un assistant : elles ne remplacent pas des questions de vrais joueurs.
- Certains livrets sont très courts (UNO Express : 1 page), la réussite y est
  presque automatique.
- Les deux livrets des Loups-Garous se contredisent sur certaines règles.
- La correction des réponses est faite à la main.

## Suite (pour le 07/01/2027)

Une amélioration à la fois, mesurée sur la même base :

1. Découpage par section, avec le titre répété dans chaque passage.
2. Embeddings, puis recherche hybride (mots + sens), pour les synonymes.
3. Reranker.

## Points à valider avec le prof

1. La base « TF-IDF d'abord, embeddings ensuite » convient-elle pour ce rendu ?
2. Juger la recherche à la page suffit-il ?
3. Le test des règles modifiées répond-il à sa remarque sur la mémoire du LLM ?
4. L'étape « l'arbitre devient un joueur » est-elle attendue ?

## Reproduire

```bash
pip install -r requirements.txt
python3 src/extract.py            # livrets à placer dans data/raw/
python3 src/evaluate.py           # recherche, sans LLM
python3 src/evaluate_llm.py       # réponses, consomme le quota Groq
streamlit run app.py
```
