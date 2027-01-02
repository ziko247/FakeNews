# FakeNews — Comparer les récits médiatiques

Une recherche ou un clic dans le fil ouvre la même fiche. Le lecteur compare les angles des articles, les déclarations attribuées et les sources d’origine. La rédaction valide les publications. Le graphique repose sur des annotations éditoriales et ne détermine pas la véracité des nouvelles.

**Pour évaluer le projet**, suivre les sections 1 à 3. La démonstration contient 20 événements et 45 couvertures. Elle fonctionne sans clé d’actualité. La section 4 ajoute les expériences ML. Les tests et les autres commandes sont facultatifs.

[Guide technique](GUIDE_TECHNIQUE_FAKENEWS.md) | [Architecture et rapport PDF](docs/Rapport_technique_FakeNews.pdf) | [Parcours de soutenance](docs/DEMO_SOUTENANCE.md) | [Repères dans le code](docs/REPERES_CODE.md)

## 1. Préparer le poste

- Sous Windows, démarrer Docker Desktop en mode conteneurs Linux avec Docker Compose v2. Prévoir Internet pour télécharger les images et dépendances la première fois.
- Extraire complètement le ZIP fourni, y compris les dossiers cachés, ou utiliser une copie Git de la même version. Ouvrir PowerShell dans le dossier contenant `compose.yaml`. Garder ce dossier et son nom pour les relances.
- Vérifier que les ports locaux 8080, 8000, 8081, 3000 et 9090 sont disponibles. MLflow utilise aussi 5000. Si le projet est déjà installé, aller aux [relances](#relances).
- Exécuter chaque commande dans l’ordre. Si une commande échoue, corriger l’erreur avant de poursuivre. Dans PowerShell, un bloc collé peut continuer malgré un échec Docker.

```powershell
Test-Path .\compose.yaml
docker version
docker compose version
```

Attendre `True`, les informations Client et Server de Docker et la version de Compose.

## 2. Première installation

**1. Initialiser une base neuve.** Docker Compose v2 suffit pour le site et la supervision. Aucune clé fournisseur n’est nécessaire pour les données de démonstration. Conserver le fichier `.env` avec le volume PostgreSQL.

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

**2. Vérifier 20 événements et 45 couvertures avant de créer le compte.** La création du compte verrouille les imports de démonstration. Enregistrer le mot de passe affiché dans un gestionnaire de mots de passe. La dernière commande ajoute deux propositions privées sur Minab.

```powershell
docker compose run --rm --no-deps catalog-api python admin.py
docker compose run --rm --no-deps ingestion python targeted.py --diversity
```

**3. Démarrer la pile et alimenter le tableau de bord.** Attendre que les services soient prêts. Si Airflow ne trouve pas encore le DAG, attendre une minute puis répéter uniquement les deux dernières commandes.

```powershell
docker compose up -d --wait --wait-timeout 240 frontend airflow grafana
docker compose ps
docker compose exec -T airflow airflow dags unpause import_gdelt
docker compose exec -T airflow airflow dags trigger import_gdelt
```

Le DAG rejoue un lot GDELT fourni. Cinq candidats sont attendus après succès. Les nouvelles collectes NewsAPI et RSS restent facultatives et en pause à la première installation. Pour les configurer, consulter [les connecteurs](#actualités-récentes-et-groupes-provisoires).

## 3. Vérifier la démonstration

| Interface | Manipulation et résultat attendu |
|---|---|
| [Fil](http://localhost:8080) | 20 dossiers sur une base neuve. Chercher **Minab** puis ouvrir la fiche. En sélectionnant **Contestent**, The Guardian apparaît. |
| [Reko Diq](http://localhost:8080/?event=reko-diq-briefing-2026-12-21) | Quatre articles et une lacune pour l’Afghanistan. Alterner Pakistan et Inde puis sélectionner **Rapportent sans avis**. |
| [Rédaction](http://localhost:8080/admin) | Saisir le mot de passe généré en étape 2. Ouvrir **À traiter**, puis **Aperçu** pour New Lines Magazine ou Bellingcat. Publier modifierait les données locales. |
| [API FastAPI](http://localhost:8000/docs) | Tester `GET /events` ou `GET /search` avec `Minab`. |
| [Airflow](http://localhost:8081) | Compte `admin`, mot de passe distinct obtenu ci-dessous. Ouvrir `import_gdelt` et ses journaux. |
| [Prometheus](http://localhost:9090/query) | Saisir `up`, puis **Execute**. Les trois cibles doivent valoir 1. |
| [Grafana](http://localhost:3000/d/fakenews/fakenews) | Accès en lecture sans connexion. Attendre le succès du DAG et quelques relevés. Relancer des recherches pour alimenter les courbes. |

Pour lire le mot de passe Airflow, exécuter cette commande en privé et utiliser la valeur associée à `admin`.

```powershell
docker compose exec -T airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Le projet est prêt pour la démonstration web. Les chiffres des collectes et les expériences de l’auteur ne sont pas livrés comme base active.

## 4. DVC, MLflow et Evidently

Uniquement pour cette partie, installer [uv](https://docs.astral.sh/uv/getting-started/installation/). Laisser Docker actif. Prévoir Internet pour Python 3.12, les dépendances et le modèle E5. La première exécution peut prendre plusieurs minutes. Le bloc configure DVC sans Git si vous utilisez le ZIP. Le stockage DVC est local.

```powershell
uv --version
if (!(Test-Path .git) -and !(Test-Path .dvc/config.local)) {
    @('[core]', '    no_scm = true') | Set-Content .dvc/config.local -Encoding ASCII
}
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r evaluation/requirements.txt
uvx --python 3.12 dvc==3.66.1 repro evaluation/dvc.yaml
uvx --python 3.12 dvc==3.66.1 push
uvx --python 3.12 dvc==3.66.1 status -c
.\.venv\Scripts\python.exe -X utf8 evaluation/evaluate.py --without-search-titles
.\.venv\Scripts\python.exe -X utf8 evaluation/evaluate.py
.\.venv\Scripts\python.exe -X utf8 evaluation/check_evaluation.py -v
Start-Process .\evaluation\drift.html
```

Résultat attendu après la première installation complète, deux tests réussis et un rapport Evidently sur un lot simulé. Le ZIP produit la mention `archive-sans-git` dans MLflow. Le corpus reste identifié par son empreinte DVC.

Dans un second terminal ouvert à la racine, démarrer MLflow. Laisser la commande tourner et ouvrir [MLflow](http://127.0.0.1:5000) → **Model training** → **FakeNews** → **Runs**. Les deux évaluations produisent quatre exécutions PostgreSQL et E5.

```powershell
.\.venv\Scripts\mlflow.exe server --backend-store-uri sqlite:///evaluation/mlflow.db --host 127.0.0.1 --port 5000 --workers 1
```

## Relances

Ouvrir Docker Desktop puis PowerShell dans le même dossier. Conserver le fichier `.env` et les volumes. Ne pas recréer le compte ni réimporter la démo.

```powershell
docker compose up -d --wait --wait-timeout 240 frontend airflow grafana
docker compose ps
```

Huit conteneurs sont attendus. L’ingestion est ponctuelle. Pour retrouver MLflow, relancer uniquement la commande serveur de la section 4. Le rapport Evidently reste dans `evaluation/drift.html`.

**Arrêt** — utiliser `Ctrl+C` dans le terminal MLflow puis `docker compose --profile tools stop` pour Docker. Éviter `down -v`, qui supprime les volumes.

**Dépannage.** Si le port est occupé, arrêter le service concurrent ou modifier le port correspondant dans `.env` et adapter les liens. Si le mot de passe de la rédaction est perdu, suivre [la procédure de renouvellement](#administration-locale). Pour diagnostiquer un démarrage, utiliser `docker compose ps -a` puis `docker compose logs --tail 40 frontend catalog-api search`. Ne pas partager de journaux contenant des secrets.

---

## Référence technique

Les sections suivantes documentent des composants et des essais indépendants. **Ne pas exécuter tous les blocs à la suite.** Les imports initiaux et certaines commandes de publication en ligne de commande sont volontairement bloqués après la création du compte.

## Administration locale

La file **À traiter** vérifie les arrivées chaque minute quand la page est visible et sans modification en attente. Après publication ou refus, elle ouvre le dossier suivant. Les brouillons des dossiers sont enregistrés après 1,4 seconde sans saisie. Attendre la confirmation avant de fermer la page. La rédaction suggère le type et le pays connus du média ainsi que le genre quand le chemin de l’article l’indique. Vérifier ces propositions.

Dans **Déclarations et positions**, reprendre une déclaration déjà attribuée pour remplir le texte, l’auteur et la source. Contrôler le pays de l’autorité et les justifications. Le décompte évolue pendant la saisie. La comparaison est enregistrée uniquement lors de sa validation explicite.

Ouvrir [la rédaction](http://localhost:8080/admin). Le mot de passe est généré par `admin.py` à la première installation. Le compte unique utilise une empreinte scrypt en base. La session expire après deux heures. Une nouvelle connexion remplace la précédente. Cette configuration HTTP est réservée à la machine locale.

Pour renouveler volontairement le mot de passe, utiliser `docker compose exec -T catalog-api python admin.py --reset`. Cette commande invalide la session existante. Conserver le nouveau mot de passe hors du dépôt.

1. Choisir un dossier. Vérifier le titre, la catégorie, la date du fait, le lieu et le résumé. Saisir les pays en deux lettres, par exemple FR.
2. Ouvrir les liens, contrôler les crédits et rédiger un angle par source retenue. Les déclarations exigent un auteur. Les notes privées du brouillon ne sont jamais reprises automatiquement dans le graphique.
3. Enregistrer un brouillon ou ouvrir **Séparer ou fusionner des dossiers**. Séparer déplace les sources décochées. Fusionner reprend les sources du second dossier en conservant le texte du premier.
4. Vérifier **Aperçu**, puis **Publier** ou **Refuser** avec un motif. Dans **Publiés**, **Retirer du site** masque la fiche du fil, de la recherche et du lien public. Retirer une source complémentaire préserve la fiche d’origine.

## Comparer les médias à une déclaration

Sur [Reko Diq](http://localhost:8080/?event=reko-diq-briefing-2026-12-21), choisir le Pakistan puis **Rapportent sans avis**. Dawn et ABC News apparaissent. Choisir l’Inde puis la même barre pour retrouver The Statesman et ABC News. **Tout afficher** rétablit les quatre articles. Le lien sous la paraphrase mène au média qui rapporte la déclaration. La date affichée est celle de sa publication.

Dans [la rédaction](http://localhost:8080/admin), choisir **Déclarations et positions** dans la liste des états. Ouvrir une fiche publiée, ajouter une déclaration et renseigner son auteur, le pays et la provenance. Choisir un article de la fiche ou fournir le lien et la date du document officiel. Justifier chaque classement puis cliquer sur **Valider et publier la comparaison**. La validation remplace la comparaison publique et conserve la version précédente dans PostgreSQL.

Le [catalogue](services/catalog-api/comparisons.py) compte une fois chaque média analysé. Des classements divergents donnent une position indéterminée. Un article non analysé reste consultable hors filtre. Une tribune engage son auteur. Le pays du média ne détermine jamais sa position.

Les [annotations de démonstration](services/catalog-api/demo_comparisons.json) couvrent sept déclarations rapportées sur Reko Diq, Minab, Kakhovka et Gaza. Elles reposent sur les résumés du corpus et restent signalées comme telles jusqu’à validation. Les autres fiches conservent leurs articles sans graphique. Sur une base existante, appliquer la migration ci-dessous avant de redémarrer le catalogue.

## Filtrer le fil et la recherche

Le fil consulte le catalogue chaque minute quand la page est visible. L’heure indique la dernière vérification locale. Les suggestions de recherche reprennent les villes des dossiers affichés. **Plus de médias** trie la page selon le nombre de médias distincts. Le graphique indique les effectifs et les pourcentages parmi les médias analysés. Vert pour le soutien, rouge pour la contestation, bleu pour le récit sans avis et gris pour la position indéterminée.

Choisir [Incendies](http://localhost:8080/?category=incendies) ou essayer [Minab dans les conflits](http://localhost:8080/?q=Minab&category=conflits). Changer de rubrique conserve la phrase et revient à la première page. « Toutes les catégories » enlève le filtre.

`GET /events` et `GET /search` acceptent `category` avec les valeurs `conflits`, `catastrophes`, `accidents` ou `incendies`. PostgreSQL filtre avant la pagination et avant la sélection des dix meilleurs résultats. Une catégorie invalide renvoie HTTP 422.

Sur une base existante, exécuter une fois depuis la racine avec Docker Desktop et le fichier `.env` configuré.

```powershell
docker compose build ingestion airflow
docker compose run --rm ingestion python import_demo.py --migrate-categories
docker compose up -d --build --wait frontend
```

Cette séquence testée localement crée notamment la table `event_comparisons` et remplit les catégories manquantes des [dossiers connus](services/ingestion/import_demo.py). Les anciens dossiers inconnus restent visibles dans le fil général sous « Non classé ». Pour tout nouveau dossier, renseigner `category` dans l’objet événement du JSON. Une réimportation conserve la catégorie déjà enregistrée.

## Revues, sites indépendants et analyses

Dans [la rédaction](http://localhost:8080/admin), choisir **À traiter** puis **Complément · New Lines Magazine** ou **Complément · Bellingcat**. Vérifier le lien, la signature et le pays. Le type du média décrit l’éditeur, le genre décrit cet article. Les propositions restent modifiables. Une tribune exige une signature. Pour une reprise, renseigner le crédit et, si possible, le lien de la dépêche. Deux publications ayant la même origine connue ne peuvent pas être validées ensemble.

Les deux propositions de [Minab](http://localhost:8080/?event=minab-2026-02-28) viennent d’un [lot enregistré](data/demo/targeted/diversity.json). Après la migration ci-dessus et la création du compte, cette commande les dépose dans la file privée sans doublon.

```powershell
docker compose run --rm ingestion python targeted.py --diversity
```

Essai local sur base isolée le 1er janvier 2027. Après deux validations, la fiche passe de cinq à sept articles. Le graphique conserve cinq médias analysés jusqu’à la relecture des deux nouveaux articles dans **Déclarations et positions**.

## Actualités récentes et groupes provisoires

Pour les essais locaux, renseigner `NEWSAPI_KEY` dans le fichier ignoré `.env`. Le [forfait Developer](https://newsapi.org/pricing) réserve l’accès au développement, avec un délai de 24 h et 100 requêtes par jour. Le DAG `collect_news` démarre en pause sur une installation neuve. Après validation du forfait, l’activer dans Airflow. Le planificateur passe à 00 h 15, 06 h 15, 12 h 15 et 18 h 15 UTC. La commande manuelle partage le délai minimal de six heures avec le DAG.

```powershell
docker compose build ingestion airflow
docker compose up -d --wait airflow
docker compose run --rm ingestion python feeds.py --news
docker compose exec -T db psql -U fakenews -c "SELECT topic, anchor_url, count(*) FROM news_groups GROUP BY 1,2 HAVING count(*) > 1"
```

Le connecteur demande une page de 100 titres anglais récents sur une sélection de crises. L’option `--api` lit séparément les articles de Global Voices et partage le créneau RSS anglais. Les clés restent hors de Git. Les essais du 30 décembre ont importé 99 candidats NewsAPI de 62 sources et 100 candidats Global Voices via son API.

Le [DAG](infra/airflow/dags/collect_news.py) cible [16 domaines](services/ingestion/groups.py) aux passages de 00 h 15 et 12 h 15 UTC. Les deux autres passages gardent une recherche générale. Pour cibler les domaines manuellement, utiliser `docker compose run --rm ingestion python feeds.py --news --domains` à la place de la commande générale. Les deux modes partagent le même créneau. Le paramètre [domains de NewsAPI](https://newsapi.org/docs/endpoints/everything) limite les éditeurs. Le genre reste à vérifier lors de la relecture.

Le 1er janvier, la commande a respecté un créneau déjà consommé. Le filtrage a été testé avec une réponse simulée et mesuré sur les [99 candidats enregistrés](docs/PLAN_CONSIGNES_PROF.md#2-diversifier-les-publications). La collecte ciblée en direct reste à confirmer après le rétablissement du DNS dans Docker.

[groups.py](services/ingestion/groups.py) recalcule les groupes sur 30 jours. Il retient des thèmes par mots-clés, puis compare chaque titre au premier titre du groupe. Il faut trois termes communs et une similarité de Jaccard de 0,6 sur 48 h, ou deux noms commençant par une majuscule pour des titres d’attaque sur 12 h. Des chiffres incompatibles bloquent le rapprochement. Les groupes peuvent réunir à tort deux épisodes proches ou manquer une traduction.

Quand une recherche vide entraîne une demande, le traitement peut récupérer les titres associés au même groupe dans la limite de dix candidats récents. Le fil conserve les fiches relues. Les groupes ne prouvent ni la véracité ni l’indépendance des articles.

Le rapport technique présente l’architecture, l’import des articles et le classement des résultats avec sept schémas. Il est disponible en [PDF](docs/Rapport_technique_FakeNews.pdf) et en [Word](docs/Rapport_technique_FakeNews.docx).

FakeNews compare les récits de plusieurs médias sur les conflits, les catastrophes, les accidents et les incendies. Le [fil local](http://localhost:8080) et la recherche mènent aux mêmes fiches. Chaque angle renvoie à son article. Les affirmations contestées restent attribuées à leurs auteurs.

Le [guide de soutenance](docs/DEMO_SOUTENANCE.md) propose un parcours de huit minutes, avec les commandes PowerShell, les requêtes et les résultats attendus. La [grille MLOps](docs/GRILLE_MLOPS.md) détaille les 15 critères pédagogiques.

[Les outils et les microservices de FakeNews](docs/OUTILS_ET_MICROSERVICES.md) explique le rôle de chaque composant à partir du parcours d’une recherche et d’un article.

Pour retrouver une fonctionnalité devant le jury, consulter les [repères dans le code](docs/REPERES_CODE.md).

## Exemple d’utilisation

Tu entends à la télévision que deux pays donnent des versions différentes d’un incident frontalier. Tu saisis quelques mots sur l’incident ou tu le retrouves dans le fil. La fiche réunit les couvertures disponibles des médias des deux pays concernés et celles de médias tiers. Elle indique qui rapporte chaque version, quels éléments se recoupent et où la couverture manque. Le même parcours s’applique à un fait divers ou à une autre actualité.

## Première version proposée

- Un fil organisé par événement et une recherche à partir d’un titre ou d’une phrase courte.
- Une fiche avec les angles de couverture, les éléments rapportés en commun et les affirmations divergentes quand elles sont documentées.
- Pour chaque source, le média ou l’organisme, la date, la langue, le pays de rattachement quand il est connu, et le lien d’origine. Le pays sert de repère géographique. Chaque angle reste attribué à sa source.
- Des indications visibles quand la recherche est ambiguë ou que certaines perspectives manquent.

## Stack technique

| Technologie | Rôle prévu |
| --- | --- |
| Architecture microservices | Séparer la collecte, la recherche et l’API de consultation. |
| Docker | Faire tourner les services ensemble pour le développement et la démonstration. |
| DVC | Versionner le corpus de travail et les annotations servant à l’évaluation. |
| MLflow | Comparer les méthodes de recherche et tracer les expériences. |
| Evidently | Comparer les langues et les pays des médias du corpus avec un lot de test simulé. |
| GitHub Actions (CI/CD) | Exécuter les tests à chaque pull request et automatiser la livraison des images Docker. |
| Apache Airflow | Collecter les flux RSS, rejouer le lot GDELT et traiter les demandes du lecteur. |
| Pandera | Vérifier les colonnes, les types et les valeurs des données tabulaires avant l’import. |
| Prometheus | Mesurer la latence et les erreurs des API, puis lire le résultat des imports Airflow via Pushgateway. |
| Grafana | Afficher les métriques sur le tableau FakeNews. |

Les étapes vérifiées et les essais restants figurent dans le [suivi des tâches](tasks/todo.md).

## Structure du dépôt

```text
FakeNews/
├── services/
│   ├── ingestion/       # Import et normalisation des publications
│   ├── catalog-api/     # API du fil et des fiches événement
│   └── search/          # Recherche d’événements par phrase
├── frontend/            # Interface web
├── data/
│   └── demo/            # Corpus pilote annoté
├── evaluation/          # Corpus DVC, comparaison MLflow et rapport Evidently
├── infra/
│   ├── airflow/dags/    # Import planifié des candidats
│   └── monitoring/      # Configuration Prometheus et Grafana
└── docs/                # Fiche de conception technique
```

## Import local du corpus

Cette section détaille les imports de première installation. Si le compte existe, utiliser les [relances](#relances).

Depuis la racine du dépôt, lancer Docker Desktop puis exécuter ces commandes dans PowerShell.

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Set-Content -LiteralPath .env -Value "POSTGRES_PASSWORD=$((New-Guid).Guid)" -Encoding ASCII
}
docker compose run --rm --build ingestion
docker compose run --rm ingestion python import_candidates.py /data/coverage_followup.json
docker compose run --rm ingestion python publish_coverage.py /data/approved_amu_coverage.json
docker compose run --rm ingestion python import_demo.py /data/targeted/baltimore_bridge.json
docker compose run --rm ingestion python import_demo.py /data/dossiers.json
docker compose run --rm ingestion python -m unittest -v
```

Après l’import du pilote et la revue Amu TV, Baltimore et les [18 dossiers supplémentaires](data/demo/dossiers.json) portent le catalogue à **20 événements, 45 articles et 20 médias** sur une base neuve. Deux imports du lot supplémentaire ont conservé les mêmes identifiants. Pandera valide chaque fichier avant l’écriture. Le jeu DVC reste distinct pour garder les évaluations comparables.

Les nouveaux angles sont des paraphrases d’extraits. Les dates des fiches désignent les événements, celles des articles peuvent correspondre à un suivi ultérieur. Le nombre de médias ne mesure pas le nombre de confirmations indépendantes. Essayer [séisme Maroc](http://localhost:8080/?q=s%C3%A9isme+Maroc), [Minab](http://localhost:8080/?q=Minab) ou [Kakhovka](http://localhost:8080/?q=Kakhovka).

Pour arrêter PostgreSQL en gardant le catalogue dans son volume Docker, exécuter `docker compose stop db`.

## API du catalogue

Après l’import du corpus, démarrer le service depuis la racine du dépôt.

```powershell
docker compose up -d --build --wait catalog-api
Invoke-RestMethod http://localhost:8000/events
Invoke-RestMethod http://localhost:8000/events/reko-diq-briefing-2026-12-21
docker compose exec -T catalog-api python -m unittest -v
```

`GET /events` renvoie le fil par date décroissante avec `limit`, `offset` et `next_offset`. `GET /events/{event_id}` renvoie les angles, les articles d’origine, les déclarations attribuées et les pays concernés dont aucun média n’est présent dans le dossier. La [documentation interactive](http://localhost:8000/docs) décrit les réponses de l’API. Si le port 8000 est occupé, définir `CATALOG_API_PORT` dans `.env` et utiliser le port choisi dans les URL.

Pour arrêter les deux services en conservant les données, exécuter `docker compose stop catalog-api db`.

## Interface web

Après l’import du corpus, lancer `docker compose up -d --build --wait frontend` puis ouvrir [le fil d’actualité](http://localhost:8080). Docker démarre aussi l’API et la base. Le fil mène à une fiche partageable où chaque angle renvoie à sa publication. Les déclarations contestées indiquent qui les rapporte et la fiche signale les pays concernés dont la couverture manque dans le corpus.

Si le port 8080 est occupé, définir `FRONTEND_PORT` dans `.env`. Pour arrêter la pile en conservant les données, exécuter `docker compose stop`.

## Recherche locale

Dans le fil, saisir « Le Pakistan accuse l’Inde après une attaque contre une mine » puis ouvrir la fiche Reko Diq. La requête « éclipse solaire au Brésil » sert à vérifier l’état sans résultat.

`GET /search?q=…` interroge le service de recherche interne. Il compare les mots de la phrase au titre, au lieu, aux variantes anglaises et arabes rédigées à la main (`search_titles`) et au résumé des événements avec la configuration française de PostgreSQL. Les candidats sont classés par pertinence et mènent aux fiches existantes. La recherche interroge le corpus local. Une panne du moteur affiche un message d’indisponibilité et le fil reste accessible. [Recherche textuelle PostgreSQL](https://www.postgresql.org/docs/17/textsearch-controls.html)

Les tests Docker couvrent l’API et le proxy. Le formulaire et l’accès à la fiche depuis la recherche ont été testés dans Edge.

## Essai du connecteur Event Registry

Le connecteur permet de vérifier le regroupement des publications avant leur import. Il renvoie les métadonnées en JSON. Les commandes suivantes utilisent la configuration Docker du dépôt et une clé du [tableau de bord NewsAPI.ai](https://newsapi.ai/dashboard). La clé reste dans la session PowerShell pendant l’essai.

```powershell
$registrySecret = Read-Host "Clé NewsAPI.ai" -AsSecureString
$env:NEWSAPI_AI_KEY = [System.Net.NetworkCredential]::new('', $registrySecret).Password
docker compose run --rm --no-deps --build -e NEWSAPI_AI_KEY ingestion python event_registry.py --keyword "Reko Diq"
$eventUri = Read-Host "URI de l’événement retenu"
docker compose run --rm --no-deps -e NEWSAPI_AI_KEY ingestion python event_registry.py --event-uri $eventUri
Remove-Item Env:NEWSAPI_AI_KEY
```

Choisir l’URI du groupe en comparant son titre et sa date avec la conférence de presse du 21 décembre. Consigner ensuite les publications trouvées et les pays des médias. L’option `--source-location` filtre les articles sur l’URI géographique du média. La réponse peut contenir d’autres pages, indiquées par `total_results`. [Détail d’un événement](https://newsapi.ai/documentation?tab=eventDetails)

Les tests sur réponses simulées passent avec `docker compose run --rm --no-deps --build ingestion python -m unittest -v test_event_registry`. L’essai réel a renvoyé HTTP 401. L’accès et le coût restent à confirmer.

## Import des couvertures candidates

```powershell
docker compose run --rm --build ingestion python import_candidates.py /data/source_benchmark.json
```

Le lot d’essai GDELT fournit cinq rattachements candidats. Pandera valide le lot avant son écriture dans la table PostgreSQL `coverage_candidates`. Relancer le même fichier met à jour les lignes identifiées par le fournisseur, le groupe et l’URL. Un article reste candidat jusqu’à sa revue. Le fil et la recherche utilisent le catalogue publié.

L’import accepte aussi le JSON de la commande Event Registry `--event-uri`. Utiliser `data/incoming/`, ignoré par Git, pour conserver les lots téléchargés localement.

## Piloter l’import avec Airflow

Depuis la racine, avec le fichier `.env` créé plus haut, démarrer [Airflow local](http://localhost:8081). Le mode `standalone` conserve son historique et ses journaux dans le volume `airflow_data`.

```powershell
docker compose up -d --build --wait airflow
docker compose exec -T airflow airflow dags unpause import_gdelt
docker compose exec -T airflow airflow dags trigger import_gdelt
docker compose exec -T airflow airflow dags list-runs import_gdelt -o plain
```

Dans PowerShell, afficher le mot de passe local du compte `admin` avec `docker compose exec -T airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated`. Garder ce résultat privé. Dans **Dags → import_gdelt**, ouvrir une exécution puis la tâche `importer` et ses journaux. Pour tester un échec, déclencher le DAG avec **Simuler un lot absent** activé.

Le DAG rejoue `data/demo/source_benchmark.json` chaque jour à minuit UTC. L’activation peut lancer immédiatement la dernière échéance. Il appelle le même importeur Pandera que la commande autonome. Il ne contacte aucun fournisseur et ne publie aucune couverture. Pour arrêter Airflow seul, lancer `docker compose stop airflow`.

**Contrôle effectué.** Une exécution planifiée et deux manuelles ont réussi. La requête suivante a renvoyé 5 lignes et 5 clés distinctes. Le lot absent a produit `failed` après une reprise à 10 secondes. La fiche Reko Diq restait accessible avec quatre couvertures et la lacune `AF`.

```powershell
docker compose exec -T db psql -U fakenews -c "SELECT count(*), count(DISTINCT (provider, event_key, url)) FROM coverage_candidates WHERE provider = 'gdelt_doc_2' AND event_key IN ('reko-diq-briefing-2026-12-21', 'tokyo-oshiage-derailment-2026-12-23')"
```

## Suivre les services avec Grafana

Après l’import du corpus, démarrer la pile et déclencher un import depuis PowerShell. Activer le DAG au premier démarrage comme indiqué plus haut.

```powershell
docker compose up -d --build --wait frontend airflow grafana
docker compose exec -T airflow airflow dags trigger import_gdelt
docker compose exec -T catalog-api python -m unittest -v
```

Ouvrir [le tableau FakeNews](http://localhost:3000/d/fakenews/fakenews) en lecture seule, sans connexion. [Prometheus](http://localhost:9090/targets) interroge le catalogue, la recherche et Pushgateway toutes les 5 secondes. Les ports locaux sont réglables avec `GRAFANA_PORT` et `PROMETHEUS_PORT`.

- **Latence p95 et taux de réponses 5xx** par service sur 5 minutes. Sans trafic, les courbes peuvent être vides. Ouvrir le fil et lancer quelques recherches entre deux relevés. Les sondes Docker et les lectures de `/metrics` sont exclues.
- **État et dernier succès** du DAG sur fichier enregistré. Pushgateway conserve ces valeurs entre deux exécutions. La date mesure le dernier import Airflow réussi, pas la fraîcheur des articles. La commande autonome ne la modifie pas.

**Essai réalisé.** Après un succès, déclencher **Simuler un lot absent** dans Airflow. Après la reprise, `fakenews_import_success` passe de 1 à 0 dans Prometheus. Grafana affiche « Échec » et conserve la date précédente. Relancer le lot valide rétablit « Réussi ». Un arrêt temporaire de `search` a aussi provoqué deux réponses 503 sur `/search` visibles dans le taux d’erreur. La fiche est restée disponible.

Pour arrêter tous les services, y compris le profil de démonstration, utiliser `docker compose --profile tools stop`.

## Recherche de couvertures manquantes

Après l’import du corpus pilote, lancer cette commande depuis la racine du dépôt.

```powershell
docker compose run --rm --build ingestion python find_coverage.py reko-diq-briefing-2026-12-21 "Reko Diq" AF Afghanistan
docker compose run --rm ingestion python import_candidates.py /data/coverage_followup.json
```

La première commande vérifie si le pays du média est déjà représenté sur la fiche. Pour un pays manquant, elle demande à GDELT jusqu’à 20 liens autour de la date de l’événement et retourne un lot JSON. Une réponse vide indique l’absence de résultat dans cet index pour cette requête. Une erreur fournisseur interrompt la commande. Les résultats restent à vérifier pour le pays et l’épisode. [Documentation GDELT](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/)

La seconde commande importe le [lot de suivi vérifié](data/demo/coverage_followup.json). Amu TV couvre la conférence du 21 décembre et indique être basé aux États-Unis. Le Jacksonville Journal-Courier et ABC News reprennent la même dépêche d’Associated Press. Le lot conserve le lien AP pour associer les reprises à cette dépêche. L’article TOLOnews concerne l’épisode précédent. La fiche garde la lacune pour un média établi en Afghanistan. [Amu TV](https://amu.tv/259294/) · [Siège d’Amu TV](https://amu.tv/13233/) · [Dépêche et reprises](data/demo/coverage_followup.json)

## Publier une couverture relue

Cette procédure en terminal concerne la préparation des données de démonstration avant activation du compte. Ensuite, passer par [la rédaction](http://localhost:8080/admin).

Après l’import du corpus pilote et du lot de suivi, appliquer la [fiche de revue Amu TV](data/demo/approved_amu_coverage.json).

```powershell
docker compose run --rm --build ingestion python publish_coverage.py /data/approved_amu_coverage.json
```

La revue indique le média, l’article, l’événement, l’angle paraphrasé et la base de l’annotation. La commande vérifie les champs avec Pandera et exige un candidat importé pour cet événement et cette URL. Elle refuse une dépêche dont l’origine est déjà représentée sur la fiche lorsque le lot fournit ce lien. Après la publication, chercher `Reko Diq` dans le fil. La fiche contient quatre couvertures, dont Amu TV, et indique toujours la lacune pour un média établi en Afghanistan.

## Collecter des actualités par RSS

Le [connecteur](services/ingestion/feeds.py) lit trois éditions de Global Voices ([anglais](https://globalvoices.org/feed/), [français](https://fr.globalvoices.org/feed/), [arabe](https://ar.globalvoices.org/feed/)). Il conserve dans PostgreSQL les titres, liens, dates et métadonnées validés par Pandera. La langue indique l’édition. Les trois flux représentent **un seul média**, de pays non renseigné. Les candidats restent hors du fil et du corpus DVC.

Depuis la racine, avec `.env` configuré, mettre à jour le schéma et les images. Le [DAG collect_rss](infra/airflow/dags/collect_rss.py) est en pause à sa création.

```powershell
docker compose run --rm --build ingestion
docker compose up -d --build --wait frontend airflow
docker compose exec -T db psql -U fakenews -c "SELECT url,last_success,item_count,next_attempt,error FROM feed_state;"
```

Pour un passage manuel, lancer `docker compose run --rm ingestion python feeds.py`. Pour activer ou suspendre la planification, utiliser `docker compose exec -T airflow airflow dags unpause collect_rss` ou remplacer `unpause` par `pause`. L’activation peut déclencher un passage immédiat.

**Budget local.** Airflow vérifie les créneaux chaque heure. La commande et le DAG partagent la réservation PostgreSQL avant l’appel, y compris en cas d’échec. Délai minimal de 6 h par édition, soit au plus 12 appels sur 24 h pour les trois flux. Un `Retry-After` plus long repousse le prochain essai. Aucun quota officiel confirmé. Garder le DAG en pause hors essai tant que le budget et les conditions d’accès récurrent restent à valider.

**Essai du 30 décembre 2026.** Une exécution planifiée a enregistré 35 URL distinctes (15 EN, 10 FR, 10 AR). La relance immédiate a ignoré les trois flux. HTTP 429 et le rejeu sans doublon ont été testés sur réponses simulées. Le suivi RSS se lit dans `feed_state`. Le panneau Grafana d’import suit le lot GDELT.

## Demander une collecte ciblée

Après initialisation du catalogue, lancer les services depuis la racine. Les DAG partagent le même conteneur Airflow.

```powershell
docker compose up -d --build --wait frontend airflow
```

1. Chercher [incendie Paris](http://localhost:8080/?q=incendie+Paris) avant la première publication, puis cliquer sur **Demander une collecte**.
2. Le DAG `collect_requests` traite jusqu’à dix demandes par minute. Il consulte les [dossiers enregistrés](data/demo/targeted/), puis, pour une phrase sans réponse, jusqu’à dix titres RSS correspondants observés dans les sept derniers jours. Le lecteur ne déclenche aucun appel externe. Les demandes identiques partagent un suivi. Une demande vide peut être rejouée après une nouvelle collecte.

3. Dans [la rédaction](http://localhost:8080/admin), actualiser la file, examiner les deux articles du [dossier Notre-Dame](data/demo/targeted/notre_dame.json) et publier après relecture.
4. Cliquer sur **Vérifier l’état**, puis **Relancer la recherche**. Une fois la fiche publiée, le fil et la recherche y mènent directement.

**Essai initial sur les JO, désormais réservés à l’évaluation.** Six demandes concurrentes ont partagé un identifiant. Les deux articles sont restés invisibles avant publication. La demande pour l’Afghanistan sur Reko Diq n’a trouvé aucun média et la lacune est restée visible. Les demandes normalisées et leurs états sont conservés dans `collection_requests`. La durée de conservation reste à définir avant une ouverture au public.

Pour le fait divers, répéter le parcours avec **pont Baltimore** et le fichier `/data/targeted/baltimore_bridge.json`. La [fiche publiée](http://localhost:8080/?event=baltimore-pont-2024-03-26) compare les angles de CBS News et du Monde. Si la fiche existe déjà, la recherche la retrouve directement.

**Revue RSS historique avant activation du compte.** L’essai « Kit Rocha » a atteint `review` sans créer de fiche. Les résultats dépendent du jour.

```powershell
docker compose exec -T db psql -U fakenews -c "SELECT m.request_id,c.title,c.language,c.published_at,c.url FROM feed_matches m JOIN coverage_candidates c USING (url) WHERE c.provider='global_voices';"
```

Pour une publication relue, préparer `data/incoming/revue.json` hors Git sur le [modèle des dossiers](data/demo/targeted/baltimore_bridge.json). Utiliser une nouvelle fiche, un seul article avec son titre, sa langue et son URL collectés, une couverture attribuée et le média `{"id":"global-voices","name":"Global Voices","country_code":null}`. Remplacer `UUID` par l’identifiant de la demande. Parcours testé sur données fictives uniquement.

```powershell
docker compose run --rm -v "${PWD}/data/incoming:/review:ro" ingestion python targeted.py --request UUID --publish /review/revue.json
```

## Restaurer le corpus avec DVC

Le [pipeline DVC](evaluation/dvc.yaml) produit `evaluation/corpus.json` sans modifier PostgreSQL. Il réunit huit couvertures de Reko Diq, Baltimore et Paris et trois épisodes réservés à l’évaluation (`evaluation_only`). Ces derniers reprennent les [repères du plan](tasks/plan.md#premier-essai-de-couverture). La présence d’un dossier dans DVC ne le publie pas.

Les [20 requêtes de démonstration](evaluation/references.json) sont rédigées en français, anglais et arabe. `expected_ids` contient les épisodes pertinents, plusieurs en cas d’ambiguïté et aucun pour une requête hors corpus. Ce petit jeu sert à vérifier le protocole d’évaluation.

Depuis la racine, avec `uv`, reconstruire le fichier au premier clonage et enregistrer une copie locale.

```powershell
uvx --python 3.12 dvc==3.66.1 repro evaluation/dvc.yaml
uvx --python 3.12 dvc==3.66.1 push
```

Pour restaurer la version identifiée par [dvc.lock](evaluation/dvc.lock) quand le stockage local est disponible, puis la contrôler, exécuter les commandes suivantes.

```powershell
uvx --python 3.12 dvc==3.66.1 pull evaluation/dvc.yaml
uvx --python 3.12 dvc==3.66.1 status -c
uv run --python 3.12 python -m unittest discover -s evaluation -v
```

**Vérifié sous Windows.** La restauration sans cache et la reconstruction sans stockage ont produit le même SHA-256 dans deux dossiers distincts. Les trois tests vérifient les références, les requêtes et le rejet des doublons de dépêche. Le stockage `data/dvc-store/` reste sur cette machine, hors Git. Sur une autre machine, utiliser `repro` avec les entrées Git de la version voulue.

## Comparer les recherches avec MLflow et Evidently

Après restauration du corpus DVC, lancer ces commandes PowerShell depuis la racine. Les essais utilisent les conteneurs existants `db` et `search`. Pour leur première création, utiliser `docker compose up -d --build --wait search` à la place de `start`. MLflow et Evidently tournent dans Python sur la machine.

```powershell
if (-not (Test-Path .venv)) { uv venv --python 3.12 .venv }
uv pip install -r evaluation/requirements.txt
docker compose start db search
.\.venv\Scripts\python.exe evaluation/evaluate.py --without-search-titles
.\.venv\Scripts\python.exe evaluation/evaluate.py
.\.venv\Scripts\python.exe -X utf8 evaluation/check_evaluation.py -v
```

Le premier lancement peut télécharger [multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small) et son tokenizer. Essai effectué sur CPU avec les fichiers ONNX en cache. PostgreSQL exécute le SQL du service sur une table temporaire. Les deux méthodes utilisent les six événements du même [instantané DVC](evaluation/dvc.lock). Le seuil cosinus E5 de 0,8425 a été réglé sur deux événements fictifs séparés.

| Méthode | Rappel moyen à 3 | Premier résultat pertinent | Faux résultats hors corpus |
| --- | ---: | ---: | ---: |
| PostgreSQL avec variantes | 100 % | 16/16 | 0/4 |
| E5 avec variantes | 81,25 % | 12/16 | 0/4 |

Le rappel à 3 mesure la part des épisodes attendus retrouvés dans les trois premiers résultats, en moyenne sur 16 requêtes. Sur le même jeu, avant d’indexer les variantes, PostgreSQL obtenait 56,25 % et E5 50 %. PostgreSQL passe de 0/4 à 4/4 premiers résultats pertinents en arabe et de 2/5 à 5/5 en anglais. Ces exemples ont servi au développement. Il reste à mesurer la généralisation sur des requêtes inédites.

Ouvrir `evaluation/drift.html` dans un navigateur. Evidently compare les huit articles de référence à quatre observations simulées. Les distances de Jensen-Shannon atteignent 0,416 pour les langues et 0,530 pour les pays des médias, au-dessus du seuil de démonstration de 0,1 par colonne.

Pour consulter les résultats, lancer le serveur local puis ouvrir [MLflow](http://127.0.0.1:5000) et choisir **FakeNews**. Chaque exécution conserve les paramètres, la version DVC, le code utilisé, les classements dans `results.json` et le rapport. La commande occupe le terminal jusqu’à `Ctrl+C`.

```powershell
.\.venv\Scripts\mlflow.exe server --backend-store-uri sqlite:///evaluation/mlflow.db --host 127.0.0.1 --port 5000 --workers 1
```

**Contrôles effectués sous Windows.** Les deux tests d’évaluation relisent les résultats et vérifient les métriques. Le serveur a renvoyé deux exécutions terminées et le rapport HTML a été ouvert dans Edge. Si seuls les services d’évaluation ont été redémarrés, les arrêter avec `docker compose stop search db`.

## Livraison des images Docker

Le [workflow](.github/workflows/ingestion.yml) construit et teste cinq images sur les branches et les pull requests. Un tag Git au format `vX.Y.Z` déclenche les mêmes tests, puis la publication sur GitHub Container Registry (GHCR). Seul le job de publication reçoit le droit d’écriture. Un second runner récupère les images et relance [les tests](.github/scripts/test-images.sh) sans reconstruction.

**Vérifié.** Lors de l’essai local de livraison, les cinq images `v0.1.0` ont gardé les mêmes identifiants après téléchargement depuis un registre temporaire. Le workflow a passé `actionlint` 1.7.12. Le [test GitHub Actions sur main](https://github.com/ziko247/FakeNews/actions/runs/52588782247) concerne la version antérieure à l’ajout RSS. La publication GHCR reste à vérifier.

**Après publication sur GHCR**, utiliser le dépôt au même tag pour les DAG, les configurations et les lots montés par Compose. Depuis PowerShell avec `.env` configuré, remplacer la version d’exemple par un tag disponible. Si les images sont privées, se connecter au préalable avec `docker login ghcr.io`.

```powershell
$env:IMAGE_PREFIX = "ghcr.io/ziko247/fakenews"
$env:IMAGE_TAG = "v0.1.0"
$files = @("-f", "compose.yaml", "-f", "compose.images.yaml")
docker compose @files pull ingestion airflow search catalog-api frontend
docker compose @files up -d --no-build --wait db
docker compose @files run --rm --pull never ingestion
docker compose @files up -d --no-build --wait frontend airflow
```

La commande d’import initialise le corpus pilote à trois couvertures. Pour ajouter Amu TV, reprendre les commandes d’import du lot de suivi et de publication avec `docker compose @files run --rm --pull never ingestion` comme préfixe.

## Avancement

- [x] Dépôt Git initialisé.
- [x] Première version du cadrage rédigée.
- [x] Arborescence initiale créée.
- [x] Corpus pilote Reko Diq constitué et vérifié.
- [ ] Valider le corpus, les langues, les sources et les critères de réussite.
- [x] Importer le corpus pilote dans PostgreSQL avec validation Pandera.
- [x] Servir le fil et la fiche événement depuis PostgreSQL avec FastAPI.
- [x] Afficher le fil et la fiche événement dans l’interface web.
- [x] Vérifier la recherche locale par phrase et l’accès à la fiche par l’API.
- [x] Tester le connecteur Event Registry sur des réponses simulées.
- [x] Comparer un lot GDELT réel aux publications de référence sur Reko Diq et le déraillement de Tokyo.
- [x] Valider et rejouer l’import du lot candidat GDELT dans PostgreSQL avec Pandera.
- [x] Rechercher par pays et importer le lot de suivi Reko Diq avec les liens de dépêche vérifiés.
- [x] Publier la couverture relue d’Amu TV et vérifier l’accès à la fiche depuis le fil et la recherche.
- [x] Planifier et rejouer le lot enregistré avec Airflow, puis vérifier un échec sans interruption du catalogue.
- [x] Vérifier dans Prometheus et Grafana la latence p95, les erreurs 5xx, l’état du lot et la date du dernier import réussi.
- [x] Versionner et restaurer avec DVC le jeu d’évaluation et les requêtes de référence.
- [x] Comparer PostgreSQL et E5 dans MLflow et détecter un changement simulé avec Evidently.
- [x] Suivre une collecte ciblée sur dossier enregistré et retrouver la fiche après publication éditoriale.
- [x] Tester la livraison et la récupération des cinq images via un registre Docker local.
- [ ] Vérifier le workflow sur une pull request et la livraison d’un tag sur GHCR.
- [x] Collecter trois flux Global Voices avec Airflow et retrouver un titre réel en revue.
- [x] Évaluer six événements et vingt requêtes FR, EN et AR avec et sans variantes.
- [ ] Confirmer les conditions et le budget avant de laisser la collecte récurrente active.
- [ ] Vérifier la couverture réelle et le coût du premier lot Event Registry.
- [ ] Construire puis évaluer le parcours complet.
- [x] Répéter le parcours local sur Reko Diq et Baltimore avec les technologies imposées.

Le [corpus pilote](data/demo/events.json) relie la conférence de presse du 21 décembre 2026 sur Reko Diq à trois couvertures. Les angles et les déclarations attribuées sont des paraphrases annotées à partir des articles originaux. Les titres et les liens permettent de remonter aux publications. Le corpus contient un média pakistanais, un média indien et un média australien. La couverture par un média afghan reste à compléter.

Le [plan de développement](tasks/plan.md) et le [suivi des tâches](tasks/todo.md) couvrent la collecte, la recherche, l’évaluation et la livraison. La [fiche de conception technique](docs/FICHE_CONCEPTION_TECHNIQUE.md) décrit le périmètre proposé et les décisions ouvertes. Les consignes de travail sont dans [AGENTS.md](AGENTS.md).
