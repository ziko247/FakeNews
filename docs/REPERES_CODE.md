# FakeNews · Où trouver chaque fonctionnalité dans le code ?

Dans VS Code, ouvrir le dossier **FakeNews**, puis utiliser `Ctrl+P` et saisir par exemple `services/catalog-api/app.py:175`. Si les lignes ont changé, chercher le nom de la fonction avec `Ctrl+F`. Les liens ci-dessous pointent vers la version locale du projet.

## 1. « Montrez-moi vos microservices »

Ouvrir [compose.yaml](../compose.yaml) à côté du résultat de `docker compose ps`. Le premier décrit les services configurés. La commande montre ceux qui tournent. Les deux API démarrent séparément et communiquent par HTTP. Elles partagent PostgreSQL, ce qui les rend toutes les deux dépendantes du schéma de la base.

| Service dans Compose | Code à ouvrir | Ce qu’on peut montrer |
| --- | --- | --- |
| [frontend, L131](../compose.yaml#L131) | [HTML](../frontend/index.html), [CSS](../frontend/styles.css), [JavaScript](../frontend/app.js), [Nginx](../frontend/default.conf) | Le navigateur appelle le port 8080. Nginx sert le site et transmet les requêtes `/api/` à `catalog-api:8000`. |
| [catalog-api, L108](../compose.yaml#L108) | [app.py, L20](../services/catalog-api/app.py#L20) et [Dockerfile](../services/catalog-api/Dockerfile) | Pydantic décrit les données, FastAPI définit les routes et Uvicorn démarre le serveur. Les routes se testent dans [Swagger UI](http://localhost:8000/docs). |
| [search, L92](../compose.yaml#L92) | [app.py, L38](../services/search/app.py#L38) et [Dockerfile](../services/search/Dockerfile) | Cette seconde API classe les événements et renvoie leurs identifiants et leurs scores sur le réseau interne. |
| [db, L2](../compose.yaml#L2) | [schema.sql](../services/ingestion/schema.sql) et [read_catalog, L97](../services/catalog-api/app.py#L97) | PostgreSQL conserve les données dans un volume. Psycopg ouvre une transaction de lecture pour que la fiche et ses sources soient cohérentes. |
| [ingestion, L16](../compose.yaml#L16) | [Dockerfile](../services/ingestion/Dockerfile) et [import_demo.py, L139](../services/ingestion/import_demo.py#L139) | Ce conteneur exécute une commande puis s’arrête. Par défaut, il importe le dossier pilote. |
| [airflow, L31](../compose.yaml#L31) | [Dockerfile.airflow](../services/ingestion/Dockerfile.airflow) et [dossier des DAG](../infra/airflow/dags/) | Les scripts d’import sont copiés dans l’image. Compose monte les définitions des tâches dans `/dags`. |
| [pushgateway, L60](../compose.yaml#L60), [prometheus, L67](../compose.yaml#L67), [grafana, L77](../compose.yaml#L77) | [Configuration de supervision](../infra/monitoring/) | Ces trois conteneurs conservent, collectent et affichent les mesures détaillées en section 4. |

On retrouve ainsi huit conteneurs permanents et un service ponctuel. DVC et MLflow s’exécutent sur le poste Windows. Evidently produit un fichier HTML.

## 2. « Suivez une recherche depuis le navigateur jusqu’au SQL »

Chercher [pont Baltimore](http://localhost:8080/?q=pont%20Baltimore). Dans le navigateur, ouvrir **F12**, onglet **Réseau**, puis recharger la page. Sélectionner la requête `/api/search` et regarder la réponse JSON.

| Étape | Où placer le curseur | Ce que fait le code |
| --- | --- | --- |
| Saisie | [showFeedHeader, L69](../frontend/app.js#L69) puis [choix de la route, L342](../frontend/app.js#L342) | Le formulaire écrit la phrase dans le paramètre `q`. Le navigateur choisit entre le fil, la recherche et la fiche. |
| Passage entre les API | [search_catalog, L182](../services/catalog-api/app.py#L182) | Montrer `urlopen` à la ligne 188. Le catalogue demande le classement à `http://search:8000/search`, puis charge les événements dans cet ordre. |
| Classement | [SEARCH_EVENTS, L12](../services/search/app.py#L12) | PostgreSQL transforme la phrase et les textes en termes avec `to_tsvector`. Le score ajoute trois points par terme trouvé dans le titre ou la ville. Les variantes anglaises et arabes viennent du champ `search_titles` des [dossiers annotés](../data/demo/events.json). |
| Fil et pagination | [list_events, L124](../services/catalog-api/app.py#L124) et [showFeed, L198](../frontend/app.js#L198) | Le fil trie les événements par date. [FEED_SELECT](../services/catalog-api/app.py#L113) récupère les noms des médias. Le paramètre `category` filtre `events.category` avant la pagination et avant les dix résultats de recherche. [La migration](../services/ingestion/import_demo.py#L108) complète les dossiers historiques. Le catalogue lit une ligne supplémentaire pour savoir si une page suivante existe. Cette route fonctionne même si `search` est arrêté. |
| Fiche commune | [eventUrl, L48](../frontend/app.js#L48), [get_event, L204](../services/catalog-api/app.py#L204) et [showEvent, L314](../frontend/app.js#L314) | Un clic depuis le fil ou la recherche transmet le même identifiant. La route `GET /events/{event_id}` joint les couvertures, les articles et les médias. |
| Erreur | [Fin de app.js](../frontend/app.js#L342) | Le site distingue une fiche introuvable d’un service indisponible et propose de réessayer en cas de panne. |

### « Qui a rédigé les angles et comment sait-on qu’un pays manque ? »

Ouvrir [events.json](../data/demo/events.json) et chercher `disputed_claims`, `attributed_to` et `article_ids`. Les annotations sont rédigées à la main. [validate_corpus](../services/ingestion/import_demo.py#L52) contrôle l’attribution et les références. [showComparison](../frontend/app.js#L273) relie les déclarations aux articles. [showCoverage](../frontend/app.js#L255) affiche l’angle, le média, le lien original et la base de lecture (titre, extrait ou texte).

À la fin de [get_event](../services/catalog-api/app.py#L204), comparer `concerned_country_codes` et `covered_countries`. Le second ensemble vient des médias. Dans la [revue Amu TV](../data/demo/approved_amu_coverage.json), le pays est `US`. La [fiche Reko Diq](http://localhost:8080/?event=reko-diq-briefing-2026-12-21) conserve donc la lacune `AF`.

## 3. « Où passe un article avant sa publication ? »

Les [18 nouveaux dossiers](../data/demo/dossiers.json) passent par l’import éditorial de [import_demo.py](../services/ingestion/import_demo.py). Pour examiner une attribution, chercher `minab-2026-02-28`, puis suivre les `article_ids` jusque dans `articles` et `coverages`.

[Les sources locales](../services/ingestion/targeted.py#L96) passent dans la file privée quand le compte est actif. Le couple fiche et URL évite les doublons.

### Comment un dossier devient-il public ?

- [groups.py](../services/ingestion/groups.py) recopie chaque groupe dans `reviews` et conserve les décisions après un nouveau regroupement. [enqueue_local](../services/ingestion/targeted.py#L17) traite les dossiers demandés comme Notre-Dame.
- [admin.py](../services/catalog-api/admin.py) contrôle la session, la version du brouillon et les URL d’origine. `decide` effectue la décision et son historique dans la même transaction. `publish` réutilise les validations Pandera.
- [admin.html](../services/catalog-api/admin.html) et [admin.js](../services/catalog-api/admin.js) affichent les sources et les actions. [test_admin.py](../services/catalog-api/test_admin.py) simule un échec SQL, un double clic et le retrait d’une source.

Dans [Airflow](http://localhost:8081), ouvrir une exécution et ses journaux. Dans le code du DAG, repérer `subprocess.run` pour retrouver le script Python réellement exécuté.

| Traitement | Planification et code appelé | Preuve à montrer |
| --- | --- | --- |
| Lot GDELT | [import_gdelt.py, L34](../infra/airflow/dags/import_gdelt.py#L34) appelle [import_candidates.py](../services/ingestion/import_candidates.py) tous les jours. | Il lit [source_benchmark.json](../data/demo/source_benchmark.json). Le paramètre `simuler_echec` sélectionne un fichier absent. Airflow réessaie une fois après dix secondes. |
| Flux RSS réels | [collect_rss.py, L10](../infra/airflow/dags/collect_rss.py#L10) appelle [feeds.py](../services/ingestion/feeds.py). | [fetch](../services/ingestion/feeds.py#L25) récupère les flux Global Voices avec urllib et [parse_feed](../services/ingestion/feeds.py#L31) lit le XML avec defusedxml. [refresh, L65](../services/ingestion/feeds.py#L65) réserve six heures par édition avant l’appel. [retry_after, L52](../services/ingestion/feeds.py#L52) tient compte du délai demandé par le fournisseur. Le DAG reste en pause après l’essai. |
| Demande du lecteur | [collect_requests.py, L16](../infra/airflow/dags/collect_requests.py#L16) appelle [process_pending, L147](../services/ingestion/targeted.py#L147) chaque minute. | `FOR UPDATE SKIP LOCKED` évite que deux traitements prennent la même demande. [collect](../services/ingestion/targeted.py#L47) consulte les [candidats par pays](../data/demo/targeted/local_sources.json) et les dossiers enregistrés. Pour une phrase sans résultat, le traitement consulte aussi les titres RSS observés depuis sept jours. |

Le bouton [collectionRequest, L100](../frontend/app.js#L100) appelle [POST /collections](../services/catalog-api/app.py#L142). Le serveur renvoie un identifiant et le statut HTTP 202. Le site consulte ensuite [GET /collections/{request_id}](../services/catalog-api/app.py#L169). Une demande peut passer de `queued` à `review`, puis à `published` après validation humaine. Les autres issues sont `empty` et `failed`.

### « Où empêchez-vous les doublons ? »

| Problème | Code à montrer |
| --- | --- |
| Colonne manquante ou URL invalide | [CANDIDATE_SCHEMA, L25](../services/ingestion/import_candidates.py#L25) définit les règles Pandera. [normalize_batch, L109](../services/ingestion/import_candidates.py#L109) construit le tableau pandas et le valide avant l’écriture. |
| Même lot importé deux fois | La [clé primaire SQL](../services/ingestion/schema.sql#L57) porte sur `provider, event_key, url`. [ON CONFLICT, L144](../services/ingestion/import_candidates.py#L144) met à jour le rattachement existant. Le lot de démonstration conserve cinq rattachements GDELT. |
| Deux URL reprennent la même dépêche | Chercher `original_url` dans [coverage_followup.json](../data/demo/coverage_followup.json). [publish_coverage, L15](../services/ingestion/publish_coverage.py#L15) compare les origines renseignées avant d’ajouter une couverture. Si la provenance manque, une vérification humaine reste nécessaire. |
| Deux demandes identiques | La [contrainte UNIQUE](../services/ingestion/schema.sql#L68) associe la requête normalisée et le pays. [request_collection](../services/catalog-api/app.py#L143) réutilise le suivi existant. |

En mode démonstration sans compte, [check_feed_review, L198](../services/ingestion/targeted.py#L198) compare le lien, le titre et la langue à la demande. [publish, L226](../services/ingestion/targeted.py#L226) appelle [write_catalog, L116](../services/ingestion/import_demo.py#L116) après relecture. La collecte seule ne remplit pas le fil.

Les essais directs de [GDELT par pays](../services/ingestion/find_coverage.py#L16) et d’[Event Registry / NewsAPI.ai](../services/ingestion/event_registry.py#L50) sont séparés des DAG. Ils ont respectivement rencontré une limite de requêtes HTTP 429 et un refus d’authentification HTTP 401.

## 4. « D’où viennent les chiffres dans Grafana ? »

1. Dans [catalog-api, L99](../services/catalog-api/app.py#L99) et [search, L10](../services/search/app.py#L10), `Instrumentator` expose les statistiques HTTP sur `/metrics`. Ouvrir les [mesures du catalogue](http://localhost:8000/metrics).
2. Dans [record_result, L8](../infra/airflow/dags/import_gdelt.py#L8), le client Python Prometheus envoie le résultat à Pushgateway. La date du dernier succès change uniquement si la tâche réussit.
3. Comparer les cibles de [prometheus.yml](../infra/monitoring/prometheus.yml) aux [cibles actives](http://localhost:9090/targets). Grafana reçoit la [source Prometheus](../infra/monitoring/provisioning/datasources/prometheus.yml) et charge le tableau via [default.yml](../infra/monitoring/provisioning/dashboards/default.yml).
4. Dans le [tableau Grafana](http://localhost:3000/d/fakenews/fakenews), choisir un panneau et retrouver sa requête PromQL dans le JSON. Les lignes [28](../infra/monitoring/dashboards/fakenews.json#L28) et [82](../infra/monitoring/dashboards/fakenews.json#L82) suivent le lot GDELT, la [ligne 121](../infra/monitoring/dashboards/fakenews.json#L121) calcule la latence p95 et la [ligne 160](../infra/monitoring/dashboards/fakenews.json#L160) le taux d’erreurs 5xx.

Pour la collecte RSS, le dernier succès se trouve dans [feed_state](../services/ingestion/schema.sql#L71). Depuis la racine du dépôt, ces deux commandes en lecture seule permettent de distinguer les flux reçus des demandes en revue.

```powershell
docker compose exec -T db psql -U fakenews -c "SELECT url, last_success, item_count, next_attempt FROM feed_state;"
docker compose exec -T db psql -U fakenews -c "SELECT r.status, r.event_key, m.url FROM collection_requests r JOIN feed_matches m ON m.request_id=r.id;"
```

## 5. « Où sont DVC, MLflow et le modèle multilingue ? »

| Question | Fichiers et explication |
| --- | --- |
| Où DVC stocke-t-il le corpus ? | [.dvc/config](../.dvc/config) désigne le stockage local `data/dvc-store`. [dvc.yaml](../evaluation/dvc.yaml) déclare les entrées et la sortie `evaluation/corpus.json`. [dvc.lock](../evaluation/dvc.lock) fixe les empreintes. Git suit ces fichiers de configuration. Dans PowerShell, `uvx --python 3.12 dvc==3.66.1 status -c` contrôle la synchronisation. |
| Qui construit le jeu de test ? | [build_corpus, L13](../evaluation/build_corpus.py#L13) assemble les dossiers et les [requêtes annotées](../evaluation/references.json). [validate, L52](../evaluation/build_corpus.py#L52) contrôle les références et les reprises. Le jeu comprend six événements, huit couvertures et vingt requêtes. |
| L’expérience modifie-t-elle le site ? | [postgres_rank.py](../evaluation/postgres_rank.py) crée une table temporaire et réutilise `SEARCH_EVENTS`. Les événements réservés à l’évaluation restent dans cette session. |
| Où se trouve E5 ? | [rank, L21](../evaluation/embeddings.py#L21) charge le modèle multilingue depuis Hugging Face Hub. Dans [encode, L12](../evaluation/embeddings.py#L12), Tokenizers prépare les entrées, ONNX Runtime exécute le modèle sur CPU et NumPy normalise les vecteurs. Le site utilise la recherche textuelle PostgreSQL. E5 sert à l’évaluation. |
| Comment vérifier le résultat ? | [measure, L21](../evaluation/evaluate.py#L21) calcule le rappel à 3, le succès au premier rang et les faux positifs hors corpus. Dans [main, L59](../evaluation/evaluate.py#L59), PyYAML lit le verrou DVC. L’option `--without-search-titles` retire les variantes traduites pour mesurer leur effet. |
| Que conserve MLflow ? | [evaluate.py, L91](../evaluation/evaluate.py#L91) enregistre les paramètres, les scores et les fichiers de résultats. Dans [MLflow](http://127.0.0.1:5000), ouvrir **FakeNews**, comparer `dvc_md5` et `search_titles`, puis lire `results.json`. Les métadonnées sont dans `evaluation/mlflow.db` (SQLite). |
| Que détecte Evidently ? | [drift_report, L37](../evaluation/evaluate.py#L37) compare les langues et les pays des médias de huit articles à quatre observations simulées. Ouvrir `evaluation/drift.html`. Ce test vérifie la détection d’un changement de distribution sur un exemple construit. |

## 6. « Où sont les tests et la livraison Docker ? »

Les tests Python utilisent `unittest`. Pour montrer une panne reproductible sans consommer de requête, ouvrir [test_feeds.py](../services/ingestion/test_feeds.py) et chercher `test_rate_limit`. Le test remplace l’appel réseau par une erreur 429 avec un délai de 24 heures.

| Contrôle demandé | Tests à ouvrir |
| --- | --- |
| Schéma, import et publication | [test_import_demo.py](../services/ingestion/test_import_demo.py), [test_import_candidates.py](../services/ingestion/test_import_candidates.py), [test_targeted.py](../services/ingestion/test_targeted.py) |
| Fournisseurs | [test_find_coverage.py](../services/ingestion/test_find_coverage.py), [test_event_registry.py](../services/ingestion/test_event_registry.py), [test_feeds.py](../services/ingestion/test_feeds.py) |
| Recherche, API, pays manquants et métriques | [test_search.py](../services/search/test_search.py), [test_api.py](../services/catalog-api/test_api.py) |
| Corpus et relecture des expériences | [test_corpus.py](../evaluation/test_corpus.py), [check_evaluation.py](../evaluation/check_evaluation.py) |

Dans GitHub Actions, ouvrir le [job test](../.github/workflows/ingestion.yml#L17), puis le [script Bash](../.github/scripts/test-images.sh). Il lance les tests et vérifie la recherche avec curl en passant par Nginx. Les noms des cinq images se trouvent dans [compose.images.yaml](../compose.images.yaml). L’outil actionlint vérifie la syntaxe du workflow.

Le [test de branche réussi](https://github.com/ziko247/FakeNews/actions/runs/52588782247) concerne le commit `63d9623`, antérieur au RSS. Les jobs [publish](../.github/workflows/ingestion.yml#L37) et [verify](../.github/workflows/ingestion.yml#L56) nécessitent un tag de version. La récupération des images a été testée sur un registre local. La livraison distante sur GHCR reste à vérifier.

Pour refaire les essais, suivre les [commandes de soutenance](DEMO_SOUTENANCE.md#vérification-technique-par-le-jury). Pour expliquer le choix des outils, consulter [Outils et microservices](OUTILS_ET_MICROSERVICES.md).
