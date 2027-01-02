# Démonstration FakeNews · 8 minutes

Si le jury demande où une fonctionnalité est codée, ouvrir le [guide des fichiers et fonctions](REPERES_CODE.md).

Pour distinguer les outils intégrés de ceux qui restent à démontrer, ouvrir la [grille MLOps](GRILLE_MLOPS.md).

Le parcours de huit minutes est suivi d’une [fiche de vérification par outil](#vérification-technique-par-le-jury). Garder du temps supplémentaire si le jury veut relancer chaque test.

**Ouverture.** « Quand deux médias racontent le même événement, comment retrouver ce qu’ils ont en commun et ce que chacun met en avant ? Je vais vous montrer comment remonter de chaque angle à sa source. »

## Avant la présentation

Depuis la racine du dépôt dans PowerShell, lancer Docker Desktop puis démarrer les services. Ces commandes supposent que le fichier `.env`, le corpus pilote et l’environnement Python sont déjà en place. Pour une première installation, suivre le [README](../README.md).

```powershell
docker compose up -d --build --wait frontend airflow grafana
docker compose ps
uvx --python 3.12 dvc==3.66.1 status -c
.\.venv\Scripts\python.exe -X utf8 evaluation/check_evaluation.py -v
```

Vérifier les huit services, la synchronisation DVC et les deux tests de relecture MLflow. Dans un **second terminal**, démarrer MLflow et laisser la commande tourner.

```powershell
.\.venv\Scripts\mlflow.exe server --backend-store-uri sqlite:///evaluation/mlflow.db --host 127.0.0.1 --port 5000 --workers 1
```

Ouvrir [le fil](http://localhost:8080), [Airflow](http://localhost:8081), [Grafana](http://localhost:3000/d/fakenews/fakenews), [MLflow](http://127.0.0.1:5000) et le fichier local `evaluation/drift.html`. Se connecter à Airflow avant de partager l’écran. Vérifier que `collect_requests` et `import_gdelt` sont actifs. Laisser `collect_rss` en pause pour présenter les données déjà reçues sans dépendre du réseau.

## 0 à 2 min · Une accusation, deux attributions

Trier par **Plus de médias**, ouvrir Minab et sélectionner **Contestent** en rouge. Le vert indique le soutien. Une catégorie à zéro reste dans la légende sans secteur dans l’anneau. Le nombre au centre compte les médias analysés pour la déclaration choisie.

Montrer les quatre rubriques. Ouvrir Minab directement et comparer les cinq articles. Iran Press, CBS News et The Times of Israel ont été ajoutés automatiquement après relecture. Sur Reko Diq, la lacune afghane reste visible.

Pour tester la phase A, choisir [Catastrophes](http://localhost:8080/?category=catastrophes) et chercher « Minab ». La liste est vide. Cliquer sur « Conflits et tensions » sans ressaisir la phrase, ouvrir la fiche puis revenir aux résultats. La phrase et la rubrique sont conservées.

1. Ouvrir Reko Diq depuis le fil, puis revenir au fil et saisir **Le Pakistan accuse l’Inde après une attaque contre une mine**. Les deux chemins ouvrent [la même fiche](http://localhost:8080/?event=reko-diq-briefing-2026-12-21).
2. Choisir **Pakistan**, puis **Rapportent sans avis**. Montrer Dawn et ABC News. Passer à **Inde**, puis choisir la même barre. The Statesman remplace Dawn. Un média peut citer les deux déclarations sans en soutenir aucune. Les deux références sont des paraphrases rapportées par la presse.
3. Cliquer sur **Tout afficher**. Montrer le crédit Associated Press sur ABC News et le lien vers l’original. Une reprise ne constitue pas une confirmation supplémentaire. Amu TV est basé aux États-Unis. Il manque toujours un média établi en Afghanistan.
4. Sur [Minab](http://localhost:8080/?event=minab-2026-02-28), cliquer sur **Contestent**. Lire la justification sous The Guardian. Les indices relevés dans son analyse vont à l’encontre de la déclaration affichée. Le graphique décrit la lecture de cet extrait, sans établir l’origine du tir.

Si le jury demande comment le graphique est alimenté, ouvrir **Déclarations et positions** dans la rédaction. Montrer la provenance et les justifications sans les republier. Les [exemples](../services/catalog-api/demo_comparisons.json) sont identifiés comme démonstration. Après validation, [le catalogue](../services/catalog-api/comparisons.py) lit la dernière version dans `event_comparisons` et regroupe les articles par média. [La fiche](../frontend/app.js) filtre les cartes avec `showPositions`.

### Phase D · Qui publie et qui signe ?

Sur [Minab](http://localhost:8080/?event=minab-2026-02-28), comparer **CBS News · Chaîne** et **The Guardian · Journal · Analyse**. Dans [la rédaction](http://localhost:8080/admin), ouvrir **À traiter** puis les deux compléments de Minab. Vérifier les liens et distinguer la revue New Lines Magazine de la journaliste Nilo Tabrizy. Pour Bellingcat, la vérification est signée par une équipe. Montrer **Aperçu**. Ne publier qu’après relecture. Si les deux compléments sont déjà publiés, les retrouver dans **Publiés**.

Montrer le [lot enregistré](../data/demo/targeted/diversity.json), puis [la sélection des domaines](../services/ingestion/groups.py) et [le DAG](../infra/airflow/dags/collect_news.py). Les deux exemples de Minab proviennent de la revue manuelle. La requête NewsAPI ciblée reste à vérifier en direct.

## 2 à 4 min · Un fait divers et une collecte

Chercher **pont Baltimore** et ouvrir [la fiche](http://localhost:8080/?event=baltimore-pont-2024-03-26). Le 26 mars 2024, [Le Monde](https://www.lemonde.fr/international/article/2024/03/26/a-baltimore-le-cargo-dali-provoque-l-effondrement-spectaculaire-et-accidentel-du-pont-francis-scott-key_6224319_3210.html) insiste sur l’alerte de l’équipage dans son extrait. [CBS News](https://www.cbsnews.com/news/francis-scott-key-bridge-baltimore-condition-container-ship-what-we-know-how-collapse-happened/) revient sur les inspections du pont. Les angles affichés sont des paraphrases.

Dans un autre onglet, chercher **incendie Paris** et cliquer sur **Demander une collecte**. Laisser l’onglet ouvert. Airflow relève les demandes chaque minute. Montrer que les candidats restent privés tant que la vérification éditoriale est en attente. Les données viennent de fichiers locaux.

Ouvrir [la rédaction](http://localhost:8080/admin) sans projeter le mot de passe. Cliquer sur **Actualiser** et relire les deux sources de Notre-Dame. Enregistrer un brouillon. Dans l’autre onglet, vérifier que la recherche publique reste vide. Ouvrir **Aperçu**, puis **Publier** après validation. Revenir à la demande, cliquer sur **Vérifier l’état** et relancer la recherche.

Si la fiche est déjà visible, montrer la liste **Publiés** et l’historique des décisions. Pour démontrer le contrôle d’accès, ouvrir la rédaction dans une fenêtre privée. Elle demande une connexion.

## 4 à 5 min 30 · Échec et reprise

Dans Grafana, relever l’heure du dernier succès. Dans Airflow, déclencher `import_gdelt` avec **Simuler un lot absent**. Après une reprise à dix secondes et le prochain relevé Prometheus, Grafana affiche « Échec ». L’heure du dernier succès reste fixe. Recharger Reko Diq pour montrer que le catalogue répond.

Relancer sans simulation. Vérifier « Réussi » et une nouvelle heure. Le statut mesure l’import du fichier enregistré. Le taux HTTP 5xx concerne les API et peut rester nul pendant un échec du DAG.

## 5 min 30 à 7 min · Quelle recherche retenir ?

Dans MLflow, ouvrir **FakeNews**, comparer les dernières exécutions PostgreSQL et E5. Montrer le même `dvc_md5`, les paramètres et les erreurs dans `results.json`. Le [verrou DVC](../evaluation/dvc.lock) identifie un jeu distinct du catalogue affiché. La [restauration](../REFERENCE_TECHNIQUE.md#restaurer-le-corpus-avec-dvc) et la reconstruction en dossiers isolés ont donné le même SHA-256.

| Sur les 20 requêtes | PostgreSQL | E5 |
| --- | ---: | ---: |
| Rappel moyen à 3 sur les 16 requêtes avec réponse | 100 % | 81,25 % |
| Premier résultat pertinent | 16/16 | 12/16 |
| Requêtes hors corpus avec un faux résultat | 0/4 | 0/4 |

« Sur les mêmes exemples, le rappel de PostgreSQL passe de 56,25 % à 100 % grâce aux variantes anglaises et arabes rédigées à la main. Nous devons encore tester des phrases inédites. » Chercher `مؤتمر صحفي في إسلام آباد` sur le site et ouvrir Reko Diq. Montrer les deux distributions qui changent dans Evidently sur le **lot simulé**.

## 7 à 8 min · Livraison et limites

Montrer le [workflow](../.github/workflows/ingestion.yml) et [la configuration des images](../compose.images.yaml). Cinq images ont été envoyées dans un registre temporaire local, retirées puis téléchargées avec les mêmes identifiants. Les 18 tests d’ingestion et d’API ont réussi sans reconstruction lors de l’étape 11. La publication sur GHCR reste à vérifier.

**Conclusion.** « Nous avons récupéré des titres réels dans trois langues. Ils viennent du même média. Une revue humaine reste nécessaire pour vérifier les sources et attribuer les angles avant publication. »

## Vérification technique par le jury

Pour préparer les questions sur le rôle de chaque outil, consulter [les outils et les microservices de FakeNews](OUTILS_ET_MICROSERVICES.md).

Garder la pile et MLflow ouverts pendant les questions. Toutes les commandes partent de la racine du dépôt dans PowerShell. Ne pas projeter le fichier `.env`, les mots de passe Airflow ou les jetons GitHub.

### 1. Docker Compose, Nginx, FastAPI et microservices

Montrer [compose.yaml](../compose.yaml), puis suivre une requête du navigateur jusqu’à PostgreSQL.

```powershell
docker compose ps
docker compose --profile tools config --services
(Invoke-RestMethod 'http://localhost:8080/api/search?q=Reko%20Diq').events.id
docker compose exec -T search python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/search?q=Reko%20Diq').read().decode())"
```

- Huit services fonctionnent en continu pour la démonstration complète. Le neuvième, `ingestion`, s’exécute ponctuellement avec `--rm`. MLflow et Evidently utilisent Python sur Windows.
- Dans [Swagger](http://localhost:8000/docs), exécuter `GET /search` avec `Reko Diq`. Comparer l’identifiant avec les deux sorties ci-dessus. [Nginx](../frontend/default.conf) transmet la requête à [FastAPI](../services/catalog-api/app.py). Le [moteur interne](../services/search/app.py) classe les identifiants et renvoie un score. Le catalogue complète les fiches.
- Pour vérifier le code du formulaire, ouvrir [app.js](../frontend/app.js) et l’onglet Réseau du navigateur. Une recherche appelle `GET /api/search`. Seul le clic sur **Demander une collecte** crée une demande.

### 2. PostgreSQL, pandas et Pandera

```powershell
docker compose exec -T db psql -U fakenews -c "SELECT event_id, count(*) FROM coverages GROUP BY event_id;"
docker compose exec -T db psql -U fakenews -c "SELECT count(*), count(DISTINCT (provider,event_key,url)) FROM coverage_candidates WHERE provider='gdelt_doc_2';"
docker compose run --rm ingestion python -m unittest -v test_import_demo test_import_candidates
```

Montrer les 20 dossiers de départ, dont 4 couvertures pour Reko Diq et 2 pour Baltimore sur la base préparée. Le lot GDELT de démonstration donne 5 lignes et 5 clés distinctes, même après deux imports. Montrer la [clé primaire](../services/ingestion/schema.sql) et le `ON CONFLICT` dans [import_candidates.py](../services/ingestion/import_candidates.py).

Dans ce même fichier, suivre `normalize_batch` puis `import_batch`. pandas transforme les métadonnées en tableau. Pandera contrôle les colonnes, types, URL et doublons avant écriture. Ouvrir [le test du titre manquant](../services/ingestion/test_import_demo.py) et [celui de l’URL invalide](../services/ingestion/test_import_candidates.py). Les cinq tests doivent afficher `OK`. Le rejet est attendu. Une erreur SQL provoquée ensuite vérifie aussi l’annulation complète de la transaction.

### 3. Apache Airflow et connecteurs de collecte

Dans [Airflow](http://localhost:8081), ouvrir chaque DAG, puis une exécution, sa tâche et ses journaux.

| DAG | Déclenchement | Preuve à montrer |
| --- | --- | --- |
| [import_gdelt](../infra/airflow/dags/import_gdelt.py) | Quotidien ou manuel | 5 rattachements traités. Avec le lot absent, deux tentatives puis `failed`. |
| [collect_requests](../infra/airflow/dags/collect_requests.py) | Chaque minute | Une demande pour Notre-Dame passe de `queued` à `review`, puis à `published` après publication dans la rédaction. |
| [collect_rss](../infra/airflow/dags/collect_rss.py) | Horaire, en pause après essai | Ouvrir le passage planifié du 30 décembre 2026 et les journaux de `ingest`. |

```powershell
docker compose exec -T airflow airflow dags list-runs import_gdelt -o plain | Select-Object -First 6
docker compose exec -T db psql -U fakenews -c "SELECT id,status,event_key FROM collection_requests WHERE query='incendie paris';"
docker compose run --rm ingestion python -m unittest -v test_event_registry test_find_coverage test_targeted test_feeds
```

Demander la même collecte dans deux onglets. Une seule ligne doit apparaître. Montrer le verrou `FOR UPDATE SKIP LOCKED` dans [targeted.py](../services/ingestion/targeted.py). La contrainte unique regroupe les demandes identiques, le verrou empêche deux traitements simultanés.

**Preuve de collecte réelle.** Montrer le [connecteur Global Voices](../services/ingestion/feeds.py) et son [budget local](../REFERENCE_TECHNIQUE.md#collecter-des-actualités-par-rss). Vérifier les heures de succès et de prochain essai, puis ouvrir le lien associé à la demande dans le navigateur.

```powershell
docker compose exec -T airflow airflow dags list-runs collect_rss -o plain | Select-Object -First 5
docker compose exec -T db psql -U fakenews -c "SELECT url,last_success,item_count,next_attempt,error FROM feed_state;"
docker compose exec -T db psql -U fakenews -c "SELECT language,count(*),count(DISTINCT url) FROM coverage_candidates WHERE provider='global_voices' GROUP BY language;"
docker compose exec -T db psql -U fakenews -c "SELECT r.query,r.status,r.event_key,m.url FROM collection_requests r JOIN feed_matches m ON r.id=m.request_id;"
```

Le premier passage a donné **35 liens distincts** (15 EN, 10 FR, 10 AR). « Kit Rocha » a atteint `review` avec une URL et sans fiche publiée. Pour refaire l’essai, choisir deux mots distinctifs d’un titre récent, les chercher sur le site puis demander une collecte. La recherche porte sur les titres observés depuis sept jours. Une nouvelle collecte peut changer les chiffres.

Les trois éditions comptent pour un seul média. Le pays reste inconnu. Le délai de six heures par flux est un plafond choisi pour le projet. La relance immédiate a ignoré les trois flux. Le test `test_rate_limit` simule un 429 avec attente de 24 h. Grafana suit uniquement l’import enregistré GDELT. La requête GDELT sur l’Afghanistan a répondu 429 et [Event Registry](../services/ingestion/event_registry.py) a répondu 401.

### 4. Pushgateway, Prometheus et Grafana

1. Ouvrir [les cibles Prometheus](http://localhost:9090/targets). Vérifier `UP` pour `catalog-api`, `search` et `pushgateway`. Les deux API exposent directement leurs mesures. [Pushgateway](../infra/airflow/dags/import_gdelt.py) garde le résultat de la tâche courte une fois terminée.
2. Ouvrir [les métriques brutes du catalogue](http://localhost:8000/metrics), puis [Prometheus](http://localhost:9090/query). Exécuter séparément les expressions suivantes.
3. Comparer avec [Grafana](http://localhost:3000/d/fakenews/fakenews) et le [JSON des panneaux](../infra/monitoring/dashboards/fakenews.json). Le relevé a lieu toutes les cinq secondes. Générer quelques recherches si les courbes sont vides.

```promql
up
fakenews_import_success{job="import_gdelt"}
time() - fakenews_import_last_success_timestamp_seconds{job="import_gdelt"}
histogram_quantile(0.95, sum by (job, le) (rate(http_request_duration_highr_seconds_bucket[5m])))
sum by (job) (http_requests_total{status="5xx"})
```

Après l’échec, le statut vaut 0 et le délai depuis le dernier succès continue à augmenter. Après relance, le statut vaut 1 et le délai retombe. Le p95 estime la durée sous laquelle se terminent 95 % des requêtes. La dernière expression donne un compteur brut de 5xx. Grafana divise le débit d’erreurs par le débit total sur cinq minutes.

**Test facultatif sur la pile locale** si le jury demande une erreur HTTP. Cette commande interrompt brièvement la recherche. Laisser le bloc se terminer pour qu’il redémarre le service.

```powershell
docker compose stop search
try {
    1..2 | ForEach-Object {
        curl.exe -s -o NUL -w "%{http_code}\n" "http://localhost:8000/search?q=Reko"
        Start-Sleep -Seconds 6
    }
    (Invoke-RestMethod http://localhost:8000/events/reko-diq-briefing-2026-12-21).coverages.Count
} finally { docker compose start search }
```

Attendre deux codes 503 et quatre couvertures. Vérifier ensuite que la recherche répond à nouveau.

### 5. DVC et Git

Montrer les entrées de [dvc.yaml](../evaluation/dvc.yaml), puis l’empreinte de sortie dans [dvc.lock](../evaluation/dvc.lock). Git suit la recette et le verrou. DVC restaure le fichier depuis le stockage local `data/dvc-store`. Pour le prouver sans effacer le corpus, utiliser un dossier temporaire vide.

```powershell
$root = (Get-Location).Path
$demo = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ("preuve-dvc-" + [guid]::NewGuid()))
New-Item -ItemType Directory "$demo/.dvc","$demo/evaluation" | Out-Null
Copy-Item .dvc/config "$demo/.dvc"
Copy-Item evaluation/dvc.yaml,evaluation/dvc.lock "$demo/evaluation"
Push-Location $demo
try {
    git init -q
    uvx --python 3.12 dvc==3.66.1 remote modify --local local url "$root/data/dvc-store"
    uvx --python 3.12 dvc==3.66.1 pull evaluation/dvc.yaml
    (Get-FileHash evaluation/corpus.json).Hash -eq (Get-FileHash "$root/evaluation/corpus.json").Hash
} finally { Pop-Location }
```

Résultat vérifié sous Windows avec un fichier récupéré et `True` pour l’égalité SHA-256. Le stockage local reste nécessaire à cet essai. Sur un autre poste, [reconstruire le corpus](../REFERENCE_TECHNIQUE.md#restaurer-le-corpus-avec-dvc) avec `dvc repro`.

### 6. MLflow, E5 et ONNX Runtime

```powershell
.\.venv\Scripts\python.exe evaluation/evaluate.py --without-search-titles
.\.venv\Scripts\python.exe evaluation/evaluate.py
.\.venv\Scripts\python.exe -X utf8 evaluation/check_evaluation.py -v
```

Les deux premières commandes comparent les mêmes requêtes sans variantes puis avec variantes. Prévoir le modèle en cache avant la soutenance. Dans MLflow, comparer les quatre exécutions par `search_titles` et `dvc_md5`. La dernière commande recalcule les scores des deux dernières exécutions et vérifie les deux colonnes de dérive.

Dans [MLflow](http://127.0.0.1:5000), sélectionner les deux dernières exécutions **FakeNews** puis **Compare**. Vérifier `dvc_md5`, `git_base`, `queries=20`, `events=6` et `k=3`. Dans les artefacts, ouvrir `results.json` et chercher **Briefing sur Reko Diq**. Comparer les deux identifiants attendus aux résultats et aux épisodes manqués.

Montrer [la table PostgreSQL temporaire](../evaluation/postgres_rank.py) puis [embeddings.py](../evaluation/embeddings.py). E5 encode les requêtes et les événements avec ONNX Runtime sur CPU. Le seuil cosinus est réglé sur des exemples fictifs séparés. E5 sert à cette comparaison hors ligne. Le site utilise PostgreSQL.

### 7. Evidently

Ouvrir `evaluation/drift.html` ou l’artefact `drift.html` dans MLflow. Dans [drift_report](../evaluation/evaluate.py), montrer les huit articles de référence et les quatre observations simulées. Déplier `language` et `media_country`. Les distances de Jensen-Shannon observées sont 0,416 et 0,530. Le seuil par colonne est 0,1. Le seuil global de 0,5 désigne la proportion de colonnes en dérive. Ici, les deux colonnes sur deux changent.

### 8. GitHub Actions, CI et livraison Docker

**Preuve vérifiée.** Sur le [push du commit 63d9623](https://github.com/ziko247/FakeNews/actions/runs/52588782247), le job `test` a réussi. Les jobs `publish` et `verify` ont été ignorés car le déclencheur était un push de branche.

Ouvrir [le test de branche sur GitHub](https://github.com/ziko247/FakeNews/actions/runs/52588782247) et le job `test`. Montrer les cinq constructions et la recherche par le proxy dans [le script de CI](../.github/scripts/test-images.sh). Le commit `63d9623` précède le connecteur RSS. Les essais locaux de la phase B couvrent 25 tests d’ingestion, 16 du catalogue et 1 du moteur de recherche.

Dans [le workflow](../.github/workflows/ingestion.yml), distinguer le test sur branche ou PR des jobs `publish` et `verify` réservés aux tags de version. Montrer [les cinq noms d’images](../compose.images.yaml). Un job ignoré sur une branche ne valide pas la publication. Aucun tag à créer devant le jury. La livraison sur GHCR reste à confirmer.

## Après les questions

Faire `Ctrl+C` dans le terminal MLflow puis `docker compose --profile tools stop` pour conserver les volumes.
