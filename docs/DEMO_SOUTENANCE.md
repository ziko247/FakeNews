# Démonstration FakeNews · 8 minutes

**Ouverture.** « Quand deux médias racontent le même événement, comment retrouver ce qu’ils ont en commun et ce que chacun met en avant ? Je vais vous montrer comment remonter de chaque angle à sa source. »

## Avant la présentation

Depuis la racine du dépôt dans PowerShell, lancer Docker Desktop puis démarrer les services. Ces commandes supposent que le fichier `.env`, le corpus pilote et l’environnement Python sont déjà en place. Pour une première installation, suivre le [README](../README.md).

```powershell
docker compose up -d --build --wait frontend airflow grafana
docker compose ps
uvx --python 3.12 dvc==3.66.1 status -c
.\.venv\Scripts\python.exe evaluation/check_evaluation.py -v
```

Vérifier les huit services, la synchronisation DVC et les deux tests de relecture MLflow. Dans un **second terminal**, démarrer MLflow et laisser la commande tourner.

```powershell
.\.venv\Scripts\mlflow.exe server --backend-store-uri sqlite:///evaluation/mlflow.db --host 127.0.0.1 --port 5000 --workers 1
```

Ouvrir [le fil](http://localhost:8080), [Airflow](http://localhost:8081), [Grafana](http://localhost:3000/d/fakenews/fakenews), [MLflow](http://127.0.0.1:5000) et le fichier local `evaluation/drift.html`. Se connecter à Airflow avant de partager l’écran. Vérifier que `collect_requests` et `import_gdelt` sont actifs.

## 0 à 2 min · Une accusation, deux attributions

1. Ouvrir Reko Diq depuis le fil, puis revenir au fil et saisir **Le Pakistan accuse l’Inde après une attaque contre une mine**. Les deux chemins ouvrent [la même fiche](http://localhost:8080/?event=reko-diq-briefing-2026-12-21).
2. Montrer les quatre couvertures. Dans les versions contestées, distinguer l’accusation des responsables pakistanais et le démenti du ministère indien. Cliquer sur une référence pour rejoindre la couverture, puis montrer le lien d’origine.
3. « Amu TV aborde le point de vue de Kaboul mais sa rédaction est basée aux États-Unis. Il manque donc toujours un média établi en Afghanistan. » Montrer aussi le crédit Associated Press sur ABC News. Une reprise ne constitue pas une confirmation supplémentaire.

## 2 à 4 min · Un fait divers et une collecte

Chercher **pont Baltimore** et ouvrir [la fiche](http://localhost:8080/?event=baltimore-pont-2024-03-26). Le 26 mars 2024, [Le Monde](https://www.lemonde.fr/international/article/2024/03/26/a-baltimore-le-cargo-dali-provoque-l-effondrement-spectaculaire-et-accidentel-du-pont-francis-scott-key_6224319_3210.html) insiste sur l’alerte de l’équipage dans son extrait. [CBS News](https://www.cbsnews.com/news/francis-scott-key-bridge-baltimore-condition-container-ship-what-we-know-how-collapse-happened/) revient sur les inspections du pont. Les angles affichés sont des paraphrases.

Dans un autre onglet, chercher **JO Paris 2024** et cliquer sur **Demander une collecte**. Laisser l’onglet ouvert. Airflow relève les demandes chaque minute. Montrer que les candidats restent privés tant que la vérification éditoriale est en attente. Les données viennent de fichiers locaux.

Après relecture du [dossier Paris](../data/demo/targeted/paris_opening.json), publier avec la commande suivante, puis cliquer sur **Vérifier l’état** et **Relancer la recherche**.

```powershell
docker compose run --rm ingestion python targeted.py --publish /data/targeted/paris_opening.json
```

Si Paris est déjà visible, montrer sa fiche et l’historique de `collect_requests` sans supprimer de données. Sur une installation neuve, pour préparer Baltimore, demander d’abord **pont Baltimore**, attendre la revue, puis utiliser la même commande avec `/data/targeted/baltimore_bridge.json`.

## 4 à 5 min 30 · Échec et reprise

Dans Grafana, relever l’heure du dernier succès. Dans Airflow, déclencher `import_gdelt` avec **Simuler un lot absent**. Après une reprise à dix secondes et le prochain relevé Prometheus, Grafana affiche « Échec ». L’heure du dernier succès reste fixe. Recharger Reko Diq pour montrer que le catalogue répond.

Relancer sans simulation. Vérifier « Réussi » et une nouvelle heure. Le statut mesure l’import du fichier enregistré. Le taux HTTP 5xx concerne les API et peut rester nul pendant un échec du DAG.

## 5 min 30 à 7 min · Quelle recherche retenir ?

Dans MLflow, ouvrir **FakeNews**, comparer les dernières exécutions PostgreSQL et E5. Montrer le même `dvc_md5`, les paramètres et les erreurs dans `results.json`. Le [verrou DVC](../evaluation/dvc.lock) identifie un jeu distinct du catalogue affiché. La [restauration](../README.md#restaurer-le-corpus-avec-dvc) et la reconstruction en dossiers isolés ont donné le même SHA-256.

| Sur les 12 requêtes | PostgreSQL | E5 |
| --- | ---: | ---: |
| Rappel moyen à 3 sur les 10 requêtes avec réponse | 70 % | 60 % |
| Premier résultat pertinent | 7/10 | 7/10 |
| Requêtes hors corpus avec un faux résultat | 0/2 | 0/2 |

« Nous conservons PostgreSQL. Sur ce petit jeu, E5 manque un épisode pour chacune des deux demandes ambiguës. Les deux méthodes échouent en arabe. » Ouvrir Evidently. Les deux distributions changent sur le **lot simulé** de quatre observations. Ce test vérifie la détection, sans conclusion sur la presse réelle.

## 7 à 8 min · Livraison et limites

Montrer le [workflow](../.github/workflows/ingestion.yml) et [la configuration des images](../compose.images.yaml). Cinq images ont été envoyées dans un registre temporaire local, retirées puis téléchargées avec les mêmes identifiants. Les 18 tests d’ingestion et d’API ont réussi sans reconstruction lors de l’étape 11. La publication sur GHCR reste à vérifier.

**Conclusion.** « Nous pouvons comparer les sources et signaler les perspectives absentes. Avant d’élargir le corpus, nous devons confirmer l’accès fournisseur, les quotas et le coût, puis évaluer la recherche sur davantage d’événements. »

Après la soutenance, faire `Ctrl+C` dans le terminal MLflow puis `docker compose --profile tools stop` pour conserver les volumes.
