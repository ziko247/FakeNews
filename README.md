# FakeNews

FakeNews permet de comparer la façon dont plusieurs médias racontent un même événement. Depuis le fil ou la recherche par phrase, on accède à une fiche qui réunit les articles et les liens vers leurs sources.

## Contexte

Après une attaque, deux gouvernements peuvent donner des versions différentes des faits. Un journal peut aussi citer une accusation sans la soutenir. Sur les fiches annotées, le graphique distingue les médias qui soutiennent une déclaration, ceux qui la contestent et ceux qui la rapportent sans prendre position. La rédaction justifie ce classement à partir des articles. Le pays du média indique où il est établi.

## Outils

| Outil | Rôle dans FakeNews |
|---|---|
| Docker Compose | Démarre les services du site et de supervision avec leurs dépendances. |
| Python, Pandas et Pandera | Préparent les articles et vérifient les colonnes, les types et les valeurs avant import. |
| Apache Airflow | Planifie les collectes et conserve les journaux de chaque import. La rédaction décide ensuite de la publication. |
| FastAPI et PostgreSQL | Les API du catalogue et de la recherche interrogent la base. PostgreSQL classe les résultats par pertinence. |
| Prometheus, Pushgateway et Grafana | Prometheus relève la latence et les erreurs des API. Pushgateway conserve le résultat du dernier import GDELT. Grafana affiche ces mesures. |
| DVC, MLflow et Evidently | DVC versionne le corpus d’évaluation. MLflow compare la recherche PostgreSQL au modèle multilingue E5. Evidently suit la répartition des langues et des pays des médias. |
| GitHub Actions | Lance les tests et construit les images Docker. Un tag de version déclenche le processus de publication. |

[Guide technique](GUIDE_TECHNIQUE_FAKENEWS.md) · [Architecture et rapport PDF](docs/Rapport_technique_FakeNews.pdf) · [Évaluation et commandes avancées](REFERENCE_TECHNIQUE.md)

## Première installation

Sous Windows, installez Git et Docker Desktop avec Docker Compose v2. Démarrez Docker Desktop en mode conteneurs Linux. Le premier lancement nécessite Internet pour télécharger les dépendances. La démo utilise des articles enregistrés et fonctionne sans clé API.

Si vous avez déjà le projet, ouvrez PowerShell dans le dossier contenant `compose.yaml`. Sinon, récupérez-le avec ces commandes.

```powershell
git clone https://github.com/ziko247/FakeNews.git
cd FakeNews
```

### 1. Charger les données

Exécutez les commandes dans l’ordre. Si l’une échoue, corrigez l’erreur avant de continuer.

```powershell
docker compose version
if (-not (Test-Path .env)) {
    Set-Content .env "POSTGRES_PASSWORD=$((New-Guid).Guid)" -Encoding ASCII
}
docker compose build ingestion search catalog-api frontend airflow
docker compose up -d --wait db
docker compose run --rm --no-deps ingestion
docker compose run --rm --no-deps ingestion python import_candidates.py /data/coverage_followup.json
docker compose run --rm --no-deps ingestion python publish_coverage.py /data/approved_amu_coverage.json
docker compose run --rm --no-deps ingestion python import_demo.py /data/targeted/baltimore_bridge.json
docker compose run --rm --no-deps ingestion python import_demo.py /data/dossiers.json
docker compose exec -T db psql -U fakenews -c "SELECT count(*) FROM events; SELECT count(*) FROM coverages;"
```

### 2. Créer le compte de rédaction

Vérifiez que les deux résultats sont **20 événements et 45 couvertures**. La création du compte bloque ensuite les imports de démonstration. Conservez le mot de passe affiché par la première commande. La seconde ajoute deux articles à examiner sur Minab.

```powershell
docker compose run --rm --no-deps catalog-api python admin.py
docker compose run --rm --no-deps ingestion python targeted.py --diversity
```

### 3. Démarrer le site et la supervision

Les deux dernières commandes activent puis lancent l’import du lot GDELT fourni. Si Airflow ne trouve pas encore `import_gdelt`, attendez une minute et répétez ces deux commandes.

```powershell
docker compose up -d --wait --wait-timeout 240 frontend airflow grafana
docker compose ps
docker compose exec -T airflow airflow dags unpause import_gdelt
docker compose exec -T airflow airflow dags trigger import_gdelt
```

Ouvrez [le site](http://localhost:8080) et cherchez « Minab ». Dans [la rédaction](http://localhost:8080/admin), utilisez le mot de passe de l’étape 2 pour consulter les deux propositions dans « À traiter ».

Vous pouvez aussi tester [l’API](http://localhost:8000/docs), saisir `up` dans [Prometheus](http://localhost:9090/query) ou consulter [Grafana](http://localhost:3000/d/fakenews/fakenews) après quelques recherches.

Pour ouvrir [Airflow](http://localhost:8081), utilisez le compte `admin`. La commande suivante affiche le mot de passe associé à ce compte.

```powershell
docker compose exec -T airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

## Relances

Démarrez Docker Desktop et ouvrez PowerShell dans le même dossier. Gardez le fichier `.env` et les volumes Docker. Les données et le compte de rédaction sont déjà enregistrés.

```powershell
docker compose up -d --wait --wait-timeout 240 frontend airflow grafana
docker compose ps
```

Une fois les huit services démarrés, ouvrez [le site](http://localhost:8080). Pour les arrêter en conservant les données, exécutez `docker compose --profile tools stop`.
