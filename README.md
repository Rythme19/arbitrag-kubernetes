# ArbitRAG

Un arbitre pour les jeux de société. On pose une question de règle, le système
retrouve le passage du livret officiel et répond en le citant. Quand la règle
n'est pas dans le livret, il le dit au lieu d'inventer.

Cette version, faite pour le cours de Kubernetes, découpe l'application en
trois conteneurs (interface, API, base de données) et la déploie sur GKE.

## Fonctionnement

1. **Extraction** : le texte des livrets PDF est extrait (reconnaissance de
   texte pour les scans) et enregistré page par page dans un fichier parquet.
2. **Découpage** : chaque page est coupée en passages d'environ 800 caractères.
3. **Recherche** : la question est comparée aux passages par TF-IDF. Le jeu
   cité dans la question limite la recherche à son livret. Les 4 meilleurs
   passages sont gardés.
4. **Réponse** : un LLM (Groq, `openai/gpt-oss-20b`) lit ces passages et
   répond en JSON, avec un verdict, une explication et les sources.
5. **Interface** : une discussion Streamlit qui affiche la réponse et les
   passages cités.

## Installation

Il faut Python 3.12 ou plus, et `pdftotext` (fourni par poppler :
`brew install poppler` sur macOS).

```bash
pip install -r requirements.txt
```

Les livrets ne sont pas dans le dépôt, car ils sont protégés par le droit
d'auteur. Déposez-les dans `data/raw/` sous le nom `<jeu>.pdf`, puis lancez :

```bash
python3 src/extract.py
```

Le script écrit `data/processed/pages.parquet` (une ligne par page) et signale
les pages presque vides, qui sont en général des images. Pour convertir un scan
en texte (macOS) :

```bash
swift src/ocr.swift data/originaux/monopoly.pdf > data/raw/monopoly.txt
```

Pour la clé d'API Groq : copiez `.env.example` sous le nom `.env` et collez-y la
clé. `.env` est ignoré par git.

## Architecture (3 tiers)

```
navigateur → front (Streamlit, :8501) → api (FastAPI, :8000) → db (Postgres, :5432)
                                          └→ Groq (LLM, externe)
```

- `front/` : l'interface. Elle ne lit ni les livrets ni la clé, elle appelle l'API.
- `api/` : la recherche TF-IDF et l'appel au LLM (code dans `src/`). Au premier
  démarrage, elle remplit la table `passages` de Postgres depuis le parquet.
- `db` : l'image officielle `postgres:16-alpine`.

## Utilisation en local (Docker)

```bash
docker compose up --build
```

Puis ouvrir http://localhost:8501. La clé Groq est lue dans `.env`.

## Déploiement sur GKE

```bash
# 1. Infra : cluster (1 nœud e2-standard-2) + registre d'images (~6 min)
cd terraform && terraform init && terraform apply && cd ..
gcloud container clusters get-credentials arbitrag-cluster --zone europe-west3-a

# 2. Images : construites pour amd64 (les nœuds GKE ne sont pas en ARM)
R=europe-west3-docker.pkg.dev/project-541d9770-80de-487d-bd3/arbitrag
gcloud auth configure-docker europe-west3-docker.pkg.dev
docker build --platform linux/amd64 -f api/Dockerfile -t $R/arbitrag-api:1.1 . && docker push $R/arbitrag-api:1.1
docker build --platform linux/amd64 -t $R/arbitrag-front:1.0 front/ && docker push $R/arbitrag-front:1.0

# 3. Application
kubectl apply -f k8s/00-namespace.yaml
kubectl -n arbitrag create secret generic groq --from-env-file=<(grep '^GROQ_API_KEY=' .env)
kubectl apply -f k8s/
kubectl -n arbitrag get svc front   # EXTERNAL-IP = adresse publique de l'app

# 4. Après la séance : supprimer le cluster pour ne pas consommer de crédits
kubectl delete namespace arbitrag   # supprime aussi le load balancer et le disque
cd terraform && terraform destroy -auto-approve \
  -target=google_container_node_pool.noeuds -target=google_container_cluster.arbitrag
# Le registre d'images reste (quelques centimes par mois).
# À la fin du cours : terraform destroy, sans -target, supprime tout.
```

## Corpus

11 jeux, tous en français : 113 pages, 425 passages.

| Fichier (`data/raw/`) | Jeu | Pages | Origine du texte |
|-----------------------|-----|-------|------------------|
| `catan.txt` | Catan, le jeu de base | 12 | scan, reconnaissance de texte |
| `dobble.pdf` | Dobble | 16 | texte du PDF |
| `loups-garous.pdf` | Loups-Garous de Thiercelieux, jeu de base | 4 | texte du PDF |
| `loups-garous__le-village.pdf` | Loups-Garous, extension Le Village | 8 | texte du PDF |
| `monopoly.txt` | Monopoly, édition canadienne de 1961 | 4 | scan, reconnaissance de texte |
| `root.pdf` | Root, livret d'apprentissage | 32 | texte du PDF |
| `skyjo.txt` | Skyjo | 4 | image, reconnaissance de texte |
| `uno-express.txt` | UNO Express | 1 | fiche Mattel, colonne française |
| `wingspan.pdf` | Wingspan | 12 | texte du PDF |
| `aventuriers-du-rail.pdf` | Les Aventuriers du Rail (2025) | 4 | [livret de l'éditeur](https://cdn.svc.asmodee.net/production-daysofwonder/uploads/2024/07/7221N_TICKET2RIDEV2_RULES_FR_20250507_WEB.pdf) |
| `carcassonne.pdf` | Carcassonne, Édition Hiver | 8 | [livret de l'éditeur](https://cdn.svc.asmodee.net/production-asmodeeca/uploads/2023/01/HIGCARCHI01FR_Rules_FR-LOW.pdf) |
| `harmonies.pdf` | Harmonies (2024) | 7 | [livret de l'éditeur](https://cdn.svc.asmodee.net/production-libellud/uploads/2024/03/HAR_Rules_FR.pdf) |

## Évaluation

La base de tests `eval/questions.csv` contient 89 questions, chacune avec sa
réponse attendue et sa source (jeu et page).

- `difficulte` : `direct`, `cas_limite`, `combinaison` (deux règles à croiser),
  `hors_livret` (la réponse n'est pas dans le livret, le système doit le dire).
- `formulation` : `livret` (avec les mots du livret) ou `joueur` (posée comme à
  table).

Deux scripts :

```bash
python3 src/evaluate.py       # la recherche retrouve-t-elle la bonne page ?
python3 src/evaluate_llm.py   # réponses du LLM : seul, avec recherche, livrets modifiés
```

Le mode « livrets modifiés » vérifie que le LLM lit le livret au lieu de
réciter ce qu'il sait déjà : dans une copie du livret, une règle est changée
(`eval/modifications.csv`). S'il donne la valeur modifiée, il a lu le livret.

### Résultats (TF-IDF)

| Mesure | Résultat |
|--------|----------|
| Bonne page dans les 4 premiers passages | 68 / 78 |
| Réponses justes, LLM seul (67 questions communes) | 37 / 67 |
| Réponses justes, LLM avec recherche (mêmes questions) | 50 / 67 |
| Questions hors livret reconnues | 10 / 11 |
| Règles modifiées suivies | 10 / 10 |

Le détail est dans `results/` et `RAPPORT.md`.

## Format de sortie

```json
{
  "verdict": "Non",
  "explication": "Une carte +2 ne peut pas être posée sur une autre carte +2.",
  "sources": [{"jeu": "Uno", "page": 2, "extrait": "..."}],
  "trouve_dans_le_livret": true
}
```

## Structure

```
projet-arbitrag/
├── front/               tier 1 : interface (Streamlit) et son Dockerfile
├── api/                 tier 2 : API (FastAPI) et son Dockerfile
├── k8s/                 manifests Kubernetes, un fichier par tier
├── terraform/           cluster GKE et registre d'images
├── docker-compose.yml   les 3 tiers en local
├── src/
│   ├── extract.py       livrets → pages.parquet
│   ├── ocr.swift        reconnaissance de texte pour les scans (macOS)
│   ├── search.py        découpage en passages et recherche
│   ├── llm.py           réponse rédigée par le LLM
│   ├── evaluate.py      mesure de la recherche
│   └── evaluate_llm.py  mesure des réponses
├── eval/
│   ├── questions.csv      base de tests
│   └── modifications.csv  règles modifiées pour le test
├── results/             scores de chaque version
└── data/                livrets et parquet (non versionnés)
```

## Pistes

Découpage par section, recherche hybride (BM25 + embeddings), reranker, chacun
mesuré contre cette version de base.
