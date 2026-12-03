# Démo de soutenance (5 min)

## Avant la soutenance (15 min avant)

```bash
cd projet-arbitrag/terraform && terraform apply -auto-approve && cd ..
gcloud container clusters get-credentials arbitrag-cluster --zone europe-west3-a
kubectl apply -f k8s/00-namespace.yaml
kubectl -n arbitrag create secret generic groq --from-env-file=<(grep '^GROQ_API_KEY=' .env)
kubectl apply -f k8s/
kubectl -n arbitrag get svc front    # noter l'EXTERNAL-IP
```

Les images sont déjà dans le registre : pas besoin de les reconstruire.
Ouvrir `http://<EXTERNAL-IP>` une fois pour vérifier que tout répond.

## Pendant la démo

1. Montrer que les 3 tiers tournent :
   ```bash
   kubectl -n arbitrag get pods,svc
   ```
   On voit 3 Pods et 3 Services. Seul `front` a une IP externe (LoadBalancer),
   `api` et `db` restent internes (ClusterIP).

2. Ouvrir l'application sur `http://<EXTERNAL-IP>` :
   - Cliquer « Combien de cartes reçoit chaque joueur au Skyjo ? » (recherche seule).
   - Activer « Réponse rédigée par le LLM », demander « Comment sortir de prison au Monopoly ? ».
   - Demander une règle qui n'existe pas : l'arbitre dit que ce n'est pas dans le livret.

3. Montrer les passages rangés par jeu dans Postgres :
   ```bash
   kubectl -n arbitrag exec deploy/db -- psql -U arbitrag -c "select jeu, count(*) from passages group by jeu"
   ```

4. Supprimer le Pod de l'API. Le Deployment en recrée un tout seul :
   ```bash
   kubectl -n arbitrag delete pod -l app=api
   kubectl -n arbitrag get pods -w     # Ctrl+C quand il est Running
   ```

5. Supprimer le Pod Postgres. Les données sont sur le volume, elles restent :
   ```bash
   kubectl -n arbitrag delete pod -l app=db
   kubectl -n arbitrag exec deploy/db -- psql -U arbitrag -tc "select count(*) from passages"   # toujours 425
   ```

6. Passer le front à 3 copies :
   ```bash
   kubectl -n arbitrag scale deploy/front --replicas=3
   kubectl -n arbitrag get pods
   ```

## Après la soutenance

```bash
kubectl delete namespace arbitrag   # supprime aussi le load balancer et le disque
cd terraform && terraform destroy -auto-approve \
  -target=google_container_node_pool.noeuds -target=google_container_cluster.arbitrag
# Le registre d'images reste (quelques centimes par mois).
# À la fin du cours : terraform destroy, sans -target, supprime tout.
```
