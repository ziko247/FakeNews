# FakeNews et la grille « Outils à maîtriser »

Contrôle du 30 décembre 2026 sur la version locale et le dernier passage de GitHub Actions. La colonne « Outils possibles » propose des choix. L’évaluation porte sur le besoin couvert et sur la preuve que l’on peut présenter au jury.

## Critères essentiels

| Besoin | État | Preuve à montrer |
| --- | --- | --- |
| Programmer et traiter les données | Couvert | Python et pandas préparent les tableaux dans [import_candidates.py](../services/ingestion/import_candidates.py). Le calcul vectoriel utilise NumPy et ONNX Runtime. Le projet n’utilise pas directement scikit-learn. |
| Utiliser un terminal et isoler les environnements | Couvert | PowerShell pour le poste local, [Bash](../.github/scripts/test-images.sh) sur le runner Linux, environnement Python `.venv` créé avec uv et [environnement d’import Airflow](../services/ingestion/Dockerfile.airflow). |
| Versionner le code | Couvert | Git et GitHub. Comparer `git rev-parse --short HEAD` avec le commit du [dernier test de branche vérifié](https://github.com/ziko247/FakeNews/actions/runs/52772496546). `git status --short` distingue les changements locaux. |
| Tester le code et les données | Couvert | [Tests Python avec unittest](../services/ingestion/test_import_demo.py), [contrôles Pandera](../services/ingestion/import_demo.py) et tests des API. Montrer le rejet d’une colonne absente. La suite utilise unittest plutôt que pytest. |
| Suivre les expériences | Couvert | [MLflow Tracking](../evaluation/evaluate.py) conserve les paramètres, les métriques et les classements. Dans [MLflow](http://127.0.0.1:5000), choisir **Model training**, **Experiments**, puis **FakeNews**. La base locale contient 18 exécutions au moment du contrôle. |
| Organiser les versions des modèles | Manquant | Les tables MLflow `registered_models` et `model_versions` sont vides. La révision Hugging Face fixée dans [embeddings.py](../evaluation/embeddings.py) identifie les poids téléchargés. Il reste à enregistrer le moteur E5 avec son prétraitement et à démontrer le chargement d’une version depuis Model Registry. |
| Exposer les prédictions | Partiel | [FastAPI](../services/search/app.py) expose un classement textuel PostgreSQL sur `/search`. [E5](../evaluation/embeddings.py) tourne uniquement pendant l’évaluation. Pour démontrer une inférence ML, une route de recherche sémantique devrait renvoyer les identifiants, les scores et la version du modèle réellement chargé. |
| Conteneuriser | Couvert | [Docker Compose](../compose.yaml) décrit huit services permanents observés en exécution et un importeur ponctuel. Montrer `docker compose ps`. |

## Autres critères

| Besoin | Priorité | État et preuve |
| --- | --- | --- |
| Versionner les données et les artefacts | À introduire rapidement | **Couvert** pour le jeu d’évaluation. [DVC](../evaluation/dvc.yaml) reconstruit le corpus de six événements. Le cache et le stockage local sont synchronisés. MLflow conserve les artefacts des expériences. Le catalogue PostgreSQL de 20 événements évolue séparément. |
| Automatiser CI/CD | Un outil pour commencer | **Partiel.** Le [workflow GitHub Actions](../.github/workflows/ingestion.yml) a réussi le job `test` sur `5a64a2a`. Les jobs `publish` et `verify` ont été ignorés sur cette branche. La publication GHCR et la récupération distante restent à valider. |
| Surveiller la qualité ML | Deuxième étape | **Partiel.** [Evidently](../evaluation/evaluate.py) compare huit articles à quatre observations simulées. Le rappel à 3 et les faux positifs sont vérifiés hors ligne. La surveillance de la qualité sur des lots réels successifs reste à faire. |
| Surveiller les services | Deuxième étape | **Couvert.** [Prometheus](http://localhost:9090/targets) a répondu `up` pour le catalogue, la recherche et Pushgateway. [Grafana](http://localhost:3000/d/fakenews/fakenews) affiche latence p95, erreurs 5xx et état du lot GDELT. Pour le RSS, consulter `feed_state`. |
| Orchestrer les traitements | Avancé | **Couvert.** [Airflow](../infra/airflow/dags/) exécute les DAG GDELT et de suivi des demandes. La collecte RSS a été testée puis suspendue pour respecter le budget. |
| Gérer une infrastructure plus importante | Avancé | **Absent.** Le déploiement local Compose ne comprend ni Kubernetes ni Terraform. |
| Partager des caractéristiques ML | Facultatif | **Absent.** E5 calcule ses vecteurs à la demande pendant l’évaluation. Aucun magasin de caractéristiques partagé avec Feast. |

## Démonstration à préparer en priorité

Enregistrer une version du moteur E5 dans MLflow Model Registry, la charger depuis une API FastAPI et comparer son classement à celui de PostgreSQL sur « séisme Maroc ». Le jury pourra alors relier la version affichée dans MLflow au résultat servi. Ce parcours reste à implémenter.
