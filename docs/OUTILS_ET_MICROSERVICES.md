# Les outils et les microservices de FakeNews

Un lecteur saisit « Le Pakistan accuse l’Inde après une attaque contre une mine ». Il retrouve la même [fiche Reko Diq](http://localhost:8080/?event=reko-diq-briefing-2026-12-21) qu’en passant par le fil. Il peut y lire qui formule l’accusation, qui la conteste et quel article rapporte chaque déclaration. FakeNews aide à comparer ces récits. La plateforme ne rend aucun verdict automatique sur leur véracité.

## 1. Comment les microservices se partagent le travail

Un microservice est un programme qui prend en charge une fonction précise et communique avec les autres par une interface définie. Dans FakeNews, le catalogue demande au moteur de recherche quels événements correspondent à une phrase. Il lui transmet la phrase par HTTP et reçoit des identifiants classés. Le catalogue peut donc présenter les résultats sans connaître la formule de classement.

```mermaid
flowchart LR
    U[Navigateur] -->|HTTP| F[frontend · Nginx]
    F -->|/api/| C[catalog-api]
    C -->|GET /search| S[search]
    S -->|Recherche textuelle| B[(PostgreSQL)]
    C -->|Lecture des fiches et suivi des demandes| B
    A[Airflow] -->|Lance les scripts| I[Ingestion Python]
    I -->|Lit les demandes et écrit les candidats| B
    R[Responsable éditorial] -->|Commande de publication| I
```

### Que se passe-t-il quand on cherche « pont Baltimore » ?

1. Dans le [site](http://localhost:8080), HTML structure la page, CSS règle la présentation et JavaScript envoie la recherche. [Nginx](../frontend/default.conf) sert ces fichiers et transmet les appels qui commencent par `/api/` au catalogue.
2. [catalog-api](../services/catalog-api/app.py) reçoit la phrase. Il appelle [search](../services/search/app.py) sur le réseau interne de Docker. Les deux services utilisent Python et FastAPI pour définir leurs routes HTTP. Uvicorn exécute chaque application. Pydantic vérifie notamment les champs attendus par le catalogue.
3. Le moteur interroge PostgreSQL avec Psycopg, le pilote Python de la base. Il compare les mots au titre, à la ville, au résumé et aux variantes rédigées en anglais et en arabe. Un terme présent dans le titre ou la ville pèse davantage dans le classement.
4. Le catalogue récupère les fiches correspondant aux identifiants reçus. Le navigateur affiche les résultats. En ouvrant Baltimore, on peut comparer le récit du Monde sur l’alerte de l’équipage et celui de CBS News sur les inspections du pont.

Le fil utilise directement `GET /events`. Si le moteur s’arrête, la recherche renvoie une erreur 503 tandis que le fil et les fiches restent accessibles. En revanche, une panne de PostgreSQL touche les deux parcours. Les services partagent la même base et doivent donc rester compatibles avec son schéma.

### Pourquoi huit conteneurs pour deux API ?

Docker regroupe chaque programme avec ses dépendances dans une image. Un conteneur est une instance de cette image. [Docker Compose](../compose.yaml) décrit les services, leur réseau, leurs ports et les volumes qui conservent les données après un arrêt.

| Fonction | Services Compose | Nombre |
| --- | --- | ---: |
| Site et API | `frontend`, `catalog-api`, `search` | 3 |
| Données et planification | `db`, `airflow` | 2 |
| Suivi du fonctionnement | `pushgateway`, `prometheus`, `grafana` | 3 |

Le service `ingestion` s’exécute à la demande puis s’arrête. Airflow peut aussi lancer les scripts d’import dans son propre conteneur. MLflow tourne séparément sur Windows. Pour voir les conteneurs actifs, lancer `docker compose ps` à la racine du projet.

## 2. Comment un article arrive dans le catalogue

Lors de l’essai du 30 décembre 2026, les [flux RSS de Global Voices](../services/ingestion/feeds.py) ont fourni 35 liens distincts, dont 15 en anglais, 10 en français et 10 en arabe. Les trois éditions appartiennent au même média. La langue du flux ne permet pas de déduire le pays du média.

| Outil | Ce qu’il fait dans FakeNews |
| --- | --- |
| urllib et defusedxml | Le script Python télécharge les flux par HTTPS, puis lit le XML pour extraire le titre, le lien et la date de chaque article. |
| pandas | Transforme les métadonnées de formats différents en lignes et colonnes communes. |
| Pandera | Vérifie les colonnes et leurs types avant l’écriture. Une URL invalide suffit à faire rejeter un lot candidat. La vérification porte sur les données reçues, pas sur la véracité du récit. |
| PostgreSQL | Stocke les candidats dans `coverage_candidates`. La clé `(provider, event_key, url)` permet de rejouer un import sans créer deux fois le même rattachement. |
| Apache Airflow | Planifie les traitements, conserve l’état de chaque exécution et donne accès aux journaux. Un DAG décrit les tâches d’un traitement et leur ordre d’exécution. |

Dans [Airflow](http://localhost:8081), les trois [DAG](../infra/airflow/dags/) répondent à des besoins différents.

| DAG | Quand intervient-il ? | Exemple vérifié |
| --- | --- | --- |
| `import_gdelt` | Chaque jour ou sur commande, il rejoue un fichier enregistré. | Après deux imports, les cinq rattachements GDELT restent distincts. |
| `collect_rss` | Quand il est actif, il vérifie chaque heure si une édition peut être interrogée. | Une exécution planifiée a collecté les 35 liens. La relance immédiate a ignoré les trois flux. |
| `collect_requests` | Chaque minute, il traite jusqu’à dix demandes en attente. | La demande « Kit Rocha » a trouvé un titre RSS et atteint le statut `review`. |

Le projet impose six heures entre deux tentatives par édition. La table `feed_state` conserve le prochain créneau autorisé, y compris après un échec. Le plafond de douze appels par jour vient de ce choix local. Le DAG RSS reste en pause en attendant la confirmation des conditions d’accès récurrent.

Deux autres fournisseurs ont fait l’objet d’essais. GDELT a fourni le lot enregistré, puis a répondu 429 à la recherche ciblée sur l’Afghanistan. Event Registry (NewsAPI.ai) a répondu 401 lors du test d’accès. Ces deux erreurs expliquent pourquoi la démonstration garde des fichiers locaux.

### Qui décide de la publication ?

Quand la recherche ne trouve rien, le lecteur peut demander une collecte. Le catalogue inscrit la demande dans `collection_requests` et rend immédiatement un identifiant de suivi. Airflow consulte ensuite les dossiers enregistrés et, pour une phrase sans réponse, les titres RSS observés depuis sept jours. Le navigateur peut interroger l’état de la demande pendant ce temps.

Une personne relit l’article, vérifie l’événement et précise si l’angle repose sur le titre, un extrait ou le texte. Elle lance ensuite la [commande de publication](../services/ingestion/targeted.py). Les 35 liens collectés restent donc distincts des fiches publiques.

Sur Reko Diq, deux médias qui reprennent la même dépêche AP ne constituent qu’une seule origine pour cette information. La revue éditoriale doit retrouver ce lien même quand les URL diffèrent. Amu TV est basé aux États-Unis. Son ajout porte la fiche à quatre couvertures et laisse visible l’absence d’un média basé en Afghanistan.

## 3. Comment vérifier que le site fonctionne

Les deux API utilisent `prometheus-fastapi-instrumentator` pour exposer leurs mesures sur `/metrics`. [Prometheus](http://localhost:9090/targets) relève ces valeurs à intervalles réguliers. Il surveille aussi Pushgateway, qui garde les dernières mesures de l’import GDELT une fois la tâche terminée.

Le [tableau Grafana](http://localhost:3000/d/fakenews/fakenews) interroge Prometheus. La latence p95 estime le délai sous lequel se terminent 95 % des requêtes. Le taux d’erreur indique la part des réponses 5xx. En simulant un fichier absent dans Airflow, on peut observer l’échec de l’import alors que l’heure du dernier succès reste inchangée.

Cette heure concerne le fichier GDELT. Pour connaître la fraîcheur des flux RSS, consulter `last_success` dans PostgreSQL.

```powershell
docker compose exec -T db psql -U fakenews -c "SELECT url, last_success, item_count, next_attempt, error FROM feed_state;"
```

## 4. Comment comparer deux moteurs de recherche

Pour comparer les méthodes, il faut leur soumettre les mêmes phrases et les mêmes événements. Le [corpus d’évaluation](../evaluation/dvc.yaml) contient six événements, huit couvertures et vingt requêtes en français, anglais et arabe. Quatre requêtes n’ont aucune réponse attendue. Deux autres admettent plusieurs événements pertinents.

| Outil | Utilisation dans l’expérience |
| --- | --- |
| Git et DVC | Git suit le code, les annotations et la recette de construction. DVC reconstruit ou restaure `corpus.json` depuis le stockage local. L’empreinte dans `dvc.lock` permet de vérifier la version utilisée. |
| PostgreSQL | Exécute la requête SQL du site sur une table temporaire. Les épisodes réservés à l’évaluation restent hors du catalogue public. |
| Hugging Face Hub et Tokenizers | Téléchargent les fichiers du modèle `multilingual-e5-small` et découpent les phrases en unités que le modèle peut traiter. |
| E5, ONNX Runtime et NumPy | E5 représente chaque phrase par un vecteur de nombres. ONNX Runtime exécute le modèle sur le processeur. NumPy compare les vecteurs par similarité cosinus pour classer les événements. |
| MLflow et SQLite | MLflow enregistre les paramètres, les scores et les classements de chaque expérience. SQLite conserve les métadonnées locales. Dans [MLflow](http://127.0.0.1:5000), comparer les exécutions qui ont le même `dvc_md5`. |
| Evidently | Compare les langues et les pays des médias des huit articles de référence à quatre observations simulées. Le rapport local `evaluation/drift.html` montre un changement sur les deux colonnes. |

Le rappel à 3 mesure la part des événements attendus qu’on retrouve parmi les trois premiers résultats. Si une phrase correspond à deux épisodes et que le moteur en retrouve un, son rappel vaut 50 % pour cette phrase.

| Rappel moyen sur les 16 requêtes avec réponse | Sans variantes | Avec variantes anglaises et arabes |
| --- | ---: | ---: |
| PostgreSQL | 56,25 % | 100 % |
| E5 | 50 % | 81,25 % |

Les variantes ont été rédigées à la main. Sur les quatre requêtes arabes avec réponse, PostgreSQL passe de zéro à quatre premiers résultats pertinents. Le site conserve PostgreSQL et utilise E5 uniquement pour les essais hors ligne. Pour évaluer la recherche sur de nouvelles actualités, il faudra tester des formulations qui n’ont pas servi à préparer ces variantes.

## 5. Comment tester et livrer une version

Depuis PowerShell, `uv` prépare l’environnement Python local et `uvx` exécute DVC. PyYAML lit le verrou DVC pendant l’évaluation. Les tests Python utilisent `unittest` et `unittest.mock` pour reproduire certains incidents sans appeler un fournisseur. La suite compte 47 tests, dont 25 pour l’ingestion, 16 pour le catalogue, 1 pour la recherche, 3 pour le corpus et 2 pour l’évaluation.

Pour essayer une route à la main, ouvrir [Swagger UI](http://localhost:8000/docs), choisir `GET /search` et saisir « pont Baltimore ». FastAPI génère la description OpenAPI dont Swagger UI se sert pour proposer les champs et afficher la réponse JSON.

Sur GitHub, [GitHub Actions](../.github/workflows/ingestion.yml) construit les images du site, du catalogue, de la recherche, de l’ingestion et d’Airflow. Le [script Bash de test](../.github/scripts/test-images.sh) lance la pile et utilise curl pour vérifier que la recherche passe par Nginx. L’outil actionlint contrôle la syntaxe du workflow.

Le [test de branche du commit 63d9623](https://github.com/ziko247/FakeNews/actions/runs/52588782247) a réussi avant l’ajout du RSS. La livraison a été essayée avec un registre Docker local. Pour une version portant un tag Git comme `v0.1.0`, le workflow prévoit de publier les cinq images sur GitHub Container Registry (GHCR), puis de les télécharger et de les tester sur une autre machine. Cette publication distante reste à vérifier.

Le [guide de soutenance](DEMO_SOUTENANCE.md#vérification-technique-par-le-jury) donne les commandes pour reproduire les contrôles devant le jury.
