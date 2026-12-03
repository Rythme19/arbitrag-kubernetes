# Sujet : ArbitRAG sur Kubernetes

ArbitRAG est un arbitre pour les jeux de société, issu du projet NLP de l'année :
on pose une question de règle et l'application répond en citant le livret officiel.

Le projet consiste à le conteneuriser et à le déployer sur Kubernetes (GKE) en 3 tiers :

1. Front : interface web (Streamlit)
2. API : recherche dans les livrets et appel au modèle de langage (FastAPI)
3. Base de données : stockage des passages des livrets (PostgreSQL)
