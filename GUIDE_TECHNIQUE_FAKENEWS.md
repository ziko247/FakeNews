# FakeNews — Guide technique de la collecte à la publication

**D’où viennent les événements ?** Le service interroge principalement NewsAPI.org pour obtenir des articles. Le code Python rapproche les titres qui pourraient décrire le même fait. La rédaction vérifie le groupe, rédige une fiche et décide de la publier. Le lecteur interroge ensuite le catalogue PostgreSQL. Les fiches initiales ont aussi une autre origine, les fichiers de démonstration importés avant la création du compte.

[Installation et relance](README.md) · [Boîte de réception](#2-comment-la-boîte-de-réception-se-remplit) · [Outils](#6-les-outils-et-leurs-preuves) · [Diagnostic](#7-suivre-une-arrivée-et-diagnostiquer-un-retard)

## 1. Architecture et provenance

```mermaid
flowchart TD
  AF[Airflow] --> F[feeds.py]
  F -->|HTTPS| N[NewsAPI ou Global Voices]
  N -->|JSON ou XML| P[Normalisation puis Pandera]
  P --> C[(coverage_candidates)]
  C --> G[groups.py / regroup]
  G --> NG[(news_groups)]
  NG --> Q[enqueue]
  Q --> R[(reviews)]
  AF --> T[targeted.py]
  T -->|Dossier local à relire| R
  T -->|Association à une demande| M[(feed_matches)]
  R --> A[FastAPI /admin/reviews]
  A --> B[Boîte de réception]
  B -->|Décision authentifiée| V[admin.py / decide et publish]
  V --> D[(events, media, articles, coverages)]
  J[Import initial JSON] --> D
  U[Lecteur] --> W[Nginx et JavaScript]
  W --> K[catalog-api]
  K -->|Recherche par phrase| S[search]
  S --> D
  K --> D
```

Les cylindres représentent des tables d’une même base. Les deux microservices HTTP sont **catalog-api**, qui construit les réponses publiques et gère les décisions privées, et **search**, qui classe les événements. Ils partagent PostgreSQL. Le frontend est livré par Nginx. Les scripts d’ingestion s’exécutent à la demande ou dans Airflow. La rédaction fait partie du catalogue. Elle n’a pas de conteneur dédié.

### Les sources externes

| Entrée | Ce que le projet demande | Destination |
|---|---|---|
| [NewsAPI.org, Everything](https://newsapi.org/docs/endpoints/everything) | Une page d’articles anglais, au maximum 100 par appel, triés par date de publication | Candidats, puis regroupement des titres admissibles |
| Global Voices RSS | [Anglais](https://globalvoices.org/feed/), [français](https://fr.globalvoices.org/feed/) et [arabe](https://ar.globalvoices.org/feed/), jusqu’à 30 entrées par édition | Même parcours. Trois éditions d’un seul média |
| [Global Voices WordPress](https://globalvoices.org/wp-json/wp/v2/posts?per_page=100&_fields=id,date_gmt,link,title) | Variante manuelle `feeds.py --api`, jusqu’à 100 articles anglais, sans champ auteur dans cette requête | Même clé de lot et même créneau que le RSS anglais |
| [GDELT enregistré](data/demo/source_benchmark.json) | Le DAG rejoue le fichier local | Cinq rattachements candidats. Ce DAG ne remplit pas à lui seul la boîte de réception |
| [Corpus initial](README.md#première-installation) et [compléments Minab](data/demo/targeted/diversity.json) | Fichiers JSON préparés, avec liens et annotations | Import initial du catalogue, puis propositions privées pour les deux compléments |

[Event Registry](services/ingestion/event_registry.py) et [la recherche de couvertures](services/ingestion/find_coverage.py) sont des essais distincts. Le DAG courant utilise **NewsAPI.org**. NewsAPI.ai, NewsData.io et Guardian Open Platform ne sont pas les fournisseurs de ce DAG. Un article du Guardian peut néanmoins apparaître via un agrégateur ou un fichier relu.

### Requête réellement construite

Voir [feeds.py](services/ingestion/feeds.py), constantes `NEWS`, `SELECTED_NEWS`, fonctions `fetch` et `parse_news`. Représentation lisible avant encodage des paramètres, sans secret.

```http
GET /v2/everything HTTP/1.1
Host: newsapi.org
X-Api-Key: <valeur locale de NEWSAPI_KEY>
```

| Paramètre de l’URL | Valeur |
|---|---|
| q | earthquake OR floods OR bombing OR airstrike OR propaganda OR disinformation OR war OR crash |
| language | en |
| sortBy | publishedAt |
| pageSize | 100 |
| domains | Seulement en mode ciblé. Les 16 domaines de [DOMAINS](services/ingestion/groups.py) incluent BBC, Reuters, The Atlantic, New Lines Magazine, Bellingcat et Snopes |

La clé vient de `.env` via [Compose](compose.yaml). Le navigateur n’en a pas besoin. Le client refuse les redirections, attend au maximum 15 secondes pour les opérations réseau et lit jusqu’à 3 000 000 octets. Il ne télécharge pas le texte complet des articles. Il ne parcourt pas les pages suivantes. Des articles peuvent donc manquer entre deux collectes.

| Champ reçu | Stockage ou traitement |
|---|---|
| `source.name` | `source_name`, nom de l’éditeur proposé |
| `author` | `reporting_credit`, signature ou crédit à vérifier |
| `title`, `url` | Titre et lien d’origine. Les URL invalides, sources sans nom et titres absents ou supprimés sont écartés |
| `publishedAt` | `published_at`, date de parution de l’article |
| Horloge du collecteur | `observed_at`, moment où le système a vu le candidat |
| Configuration de la requête | `provider=newsapi`, `event_key=news:en`, langue anglaise |

**Trois dates différentes.** Une enquête publiée en mars sur un fait de février peut être collectée en avril. Le tri du fil utilise la date du fait saisie par la rédaction. La boîte utilise la date de création du dossier. Le fournisseur trie ses résultats par parution.

## 2. Comment la boîte de réception se remplit

### Les horloges indépendantes

| Mécanisme | Fréquence prévue en UTC | Travail réel |
|---|---|---|
| [collect_news](infra/airflow/dags/collect_news.py) | 00 h 15, 06 h 15, 12 h 15, 18 h 15 | Lance `feeds.py --news`. Ajoute `--domains` aux passages normaux de minuit et midi |
| [collect_rss](infra/airflow/dags/collect_rss.py) | Chaque heure si actif | Essaie les trois éditions, avec un délai minimal de six heures par édition |
| [collect_requests](infra/airflow/dags/collect_requests.py) | Chaque minute | Examine jusqu’à dix demandes locales puis les compléments enregistrés |
| [import_gdelt](infra/airflow/dags/import_gdelt.py) | Quotidien | Rejoue le lot enregistré et transmet ses métriques |
| [Boîte privée](services/catalog-api/admin.js) | Toutes les 60 secondes sous conditions | Relit les dossiers déjà présents dans PostgreSQL |
| [Fil public](frontend/app.js) | Toutes les 60 secondes sur le fil visible | Relit les événements visibles. La recherche et les fiches ouvertes ne suivent pas ce minuteur |

Les DAG NewsAPI et RSS sont créés en pause sur une installation neuve. Au contrôle local du 2 janvier 2027, NewsAPI, les demandes et GDELT étaient actifs, RSS en pause. Les DAG utilisent `catchup=False`. Un redémarrage ne rejoue pas toute la période d’arrêt. Le mode ciblé dépend de l’heure réelle d’exécution UTC, y compris lors d’un déclenchement manuel.

### Les neuf opérations du serveur

1. **Planifier.** Airflow exécute le script Python dans son environnement d’import. Le même script fonctionne en ligne de commande. Le planificateur peut se déclencher sans qu’une requête externe soit autorisée.
2. **Réserver le créneau.** Dans `feeds.refresh`, PostgreSQL insère ou met à jour `feed_state` uniquement si `next_attempt` est atteint. La réservation est validée avant le réseau. Appel manuel et DAG partagent le même délai de six heures, y compris les deux variantes NewsAPI. Une tentative échouée consomme aussi le créneau. Un en-tête HTTP `Retry-After` peut prolonger l’attente. Un DAG vert peut donc signifier « créneau déjà consommé ».
3. **Lire et nettoyer.** Python décode le JSON ou lit le XML avec defusedxml. Le mode ciblé vérifie aussi les noms de domaine reçus. Un dictionnaire indexé par URL conserve une entrée par lien dans la réponse. Deux URL différentes peuvent encore reprendre la même dépêche.
4. **Normaliser et valider.** [import_candidates.py](services/ingestion/import_candidates.py) transforme les résultats en lignes avec `discovery_rows`. Pandas crée un DataFrame. Pandera vérifie les colonnes, types, fournisseurs, URL, dates et l’unicité. Les dates fournies doivent avoir un fuseau. Les champs facultatifs peuvent rester nuls. Ces contrôles ne vérifient pas la véracité d’une affirmation.
5. **Écrire les candidats.** `import_batch` utilise un `INSERT ... ON CONFLICT DO UPDATE` sur `(provider, event_key, url)`. Pour NewsAPI, `news:en` représente un flux de découverte. Ce champ ne désigne pas un événement publié. Un lot de 88 lignes traitées peut contenir des mises à jour.
6. **Sélectionner.** [groups.regroup](services/ingestion/groups.py) prend les titres NewsAPI et Global Voices publiés dans les 30 derniers jours. Il reconstruit `news_groups` sous verrou. Les titres sans thème reconnu ou contenant certains termes parasites comme « bitcoin » ou « trailer » sont écartés. Les thèmes sont conflit, catastrophe, accident et information. Une piste liée à la désinformation peut rester « À classer ». Le mot « fire » peut suggérer la rubrique incendies.
7. **Regrouper.** `cluster` compare chaque titre au titre d’ancrage de chaque groupe de même thème sur 48 heures. Deux jeux de nombres présents et différents bloquent le rapprochement. Après retrait de mots courants et thématiques, il faut au moins trois termes partagés et une similarité de Jaccard d’au moins 0,6. Elle vaut la taille de l’intersection divisée par celle de l’union. Trois termes communs sur cinq donnent 0,6. Pour certains titres d’attaques, deux noms propres communs sur douze heures peuvent suffire. Sans correspondance, le titre devient une nouvelle ancre. Cette règle peut séparer des traductions ou réunir deux faits proches.
8. **Créer le dossier privé.** `enqueue` verrouille `reviews`, lit les URL des dossiers existants, y compris refusés, et regroupe les nouvelles URL par `anchor_url`. Il crée une ligne `pending` avec un UUID, une date, une version et un brouillon JSONB. Le brouillon reprend le premier titre, la catégorie proposée et les sources. Une nouvelle URL liée à un dossier connu peut produire un dossier associé par `parent`. Les anciennes décisions survivent au recalcul des groupes.
9. **Valider la transaction.** L’import, le regroupement, la mise en file et la mise à jour de `last_success` et `item_count` sont enregistrés ensemble. En cas d’erreur, la transaction est annulée, le diagnostic est inscrit séparément dans `feed_state.error` et l’exception remonte à Airflow.

### Pourquoi les compteurs diffèrent

État lu dans PostgreSQL le **2 janvier 2027 à 11 h 56 UTC**. Les compteurs évolueront aux prochaines collectes.

| Niveau | Valeur observée | Interprétation |
|---|---:|---|
| Dernier succès NewsAPI à 11 h 51 UTC | 88 | Lignes traitées dans cette exécution générale |
| Candidats conservés | 323 | 187 NewsAPI, 120 Global Voices, 11 de revue manuelle et 5 GDELT |
| Titres regroupés | 51 | 38 groupes provisoires après sélection |
| Dossiers privés à traiter | 40 | 38 groupes et deux compléments de Minab à cette date |
| Catalogue public | 20 fiches, 45 couvertures | Contenu déjà publié |

**Exemple observé.** Dans le dossier dont l’identifiant commence par `e081e1a6`, Biztoc.com et Zerohedge.com avaient le même titre sur un plan militaire allemand. Les deux URL ont été observées à 11 h 51 min 48 s UTC, puis associées à un seul dossier « conflit ». Il faut encore vérifier l’origine commune éventuelle. Deux liens ne démontrent pas deux confirmations.

## 3. Que fait la page d’administration ?

Ouvrir [la rédaction](http://localhost:8080/admin). Les fichiers à montrer sont [admin.html](services/catalog-api/admin.html), [admin.js](services/catalog-api/admin.js) et [admin.py](services/catalog-api/admin.py).

### Connexion et rafraîchissement

1. Nginx transmet `/admin` au catalogue. En l’absence de session valide, celui-ci sert le formulaire de connexion. Le mot de passe est vérifié avec scrypt et un sel. Cinq échecs déclenchent un blocage d’une minute.
2. L’API crée un jeton aléatoire et conserve son empreinte en base dans `editor_account`. Le cookie `fn_editor` est HttpOnly et SameSite strict. Une session dure deux heures. Une nouvelle connexion remplace la précédente. Les écritures exigent aussi l’en-tête `X-FakeNews: editor` et rejettent les requêtes intersites détectées. Le compte unique est prévu pour la démo locale.
3. Au chargement, `refresh()` appelle `GET /api/admin/reviews` sans cache. Le [proxy Nginx](frontend/default.conf) retire `/api`. La fonction Python `reviews()` vérifie la session, lit les dossiers par date de création décroissante et joint l’historique de `review_log`. La réponse contient la liste complète, sans pagination.
4. Pour les dossiers en attente, le serveur propose les métadonnées déjà connues du média. À défaut, il peut reconnaître son domaine. Des segments d’URL comme `analysis`, `editorial`, `fact-check` ou `news` suggèrent le genre. Le pays de l’éditeur ne détermine aucune prise de position.
5. Dans le navigateur, `list()` filtre les résultats. **À traiter** réunit les statuts `pending` et `draft`. **Brouillons** ne montre que `draft`. `render()` copie le dossier sélectionné pour remplir les champs.
6. Chaque minute, `setInterval` vérifie que l’onglet est visible, que **À traiter** est sélectionné et qu’aucune modification ni sauvegarde n’est en attente. Il redemande la liste au serveur. À la réception, il vérifie aussi que le dossier choisi n’a pas changé et qu’aucune décision ne bloque le formulaire.
7. La liste se redessine automatiquement seulement si un nouvel identifiant modifiable apparaît. La sélection est conservée si possible. Une simple modification d’un dossier existant ne provoque pas ce redessin. **Actualiser** force la relecture et peut demander de confirmer l’abandon d’une saisie. Cette action ne déclenche aucun appel NewsAPI.

**Déclarations et positions** utilise un autre parcours. Le navigateur parcourt les fiches publiées par pages de 100 via `GET /api/events`, puis lit le détail de la fiche choisie. Le minuteur de la boîte ne s’applique pas à cette vue.

### Du brouillon à la publication

| Action | Effet technique |
|---|---|
| Modifier un champ du dossier | Après 1,4 seconde sans nouvelle saisie, le navigateur envoie `action=save`. La version augmente et le statut devient `draft`. Le motif de refus reste une saisie séparée |
| Aperçu | Le JavaScript présente les sources retenues sans écrire de fiche publique |
| Séparer | Les sources décochées créent un dossier enfant. Utile si deux événements ont été regroupés à tort |
| Fusionner | Les sources du second dossier rejoignent le premier. Le second prend le statut `merged` |
| Refuser | Motif obligatoire, statut `rejected`. L’URL reste mémorisée |
| Publier | Vérification, écriture transactionnelle, journalisation, statut `published`. Dans À traiter, la page ouvre le prochain dossier disponible |
| Retirer | Une fiche passe à `visible=false`. Pour un complément, seul le rattachement à la fiche est retiré |

Les décisions passent par `POST /api/admin/reviews/{id}`. La fonction `decide` compare la version envoyée à celle en base. Une ancienne version entraîne HTTP 409. Les URL collectées sont protégées contre le remplacement. `publish` exige notamment le titre, la date du fait, le lieu, le pays, la rubrique, le résumé et un angle par source retenue. Une tribune ou une reprise identifiée exige un crédit. Deux URL partageant une origine connue ne doivent pas être validées ensemble. Pandera contrôle les données avant leur écriture. Une erreur annule la transaction.

**Ce que le rédacteur vérifie encore.** Le premier titre peut être en anglais. La date de publication ne suffit pas à dater l’événement. Il faut relire les liens, distinguer auteur, agence et éditeur, choisir le niveau de lecture et attribuer les déclarations. L’automatisation ne traduit pas systématiquement les textes et ne détermine pas qui dit vrai.

## 4. Que voit le lecteur ?

### Les routes et le classement

| Requête du navigateur | Traitement |
|---|---|
| `GET /api/events?limit=100&offset=0` | [catalog-api](services/catalog-api/app.py) sélectionne les fiches visibles, applique la catégorie avant pagination et trie par date de l’événement décroissante puis identifiant. Le tri « Plus de médias » réordonne la page chargée dans le navigateur |
| `GET /api/search?q=Minab` | Le catalogue transmet la phrase au [service search](services/search/app.py) sur le réseau Docker. Celui-ci renvoie des identifiants classés. Le catalogue complète les fiches dans le même ordre |
| `GET /api/events/{id}` | Lecture cohérente en transaction SQL de la fiche, des articles, des médias et de la comparaison. Une fiche retirée ou absente renvoie 404 |
| `POST /api/collections` | Crée ou retrouve une demande dans `collection_requests`. Réponse HTTP 202 avec identifiant et état |
| `GET /api/collections/{id}` | Suit la demande. L’identifiant de la fiche est exposé en cas de publication |

**Calcul de recherche.** PostgreSQL applique `to_tsvector('french', ...)` puis compare les termes distincts normalisés. Un terme présent dans le titre ou la ville rapporte quatre points au total. Un terme uniquement présent dans le résumé ou les variantes `search_titles` en rapporte un. Les répétitions ne multiplient pas le score. Trois termes trouvés dont deux dans le titre donnent 3 + 3 × 2 = 9 points. Il faut au moins la moitié des termes et au moins deux correspondances, ou une seule pour une requête d’un terme. Une requête sans terme utile ne passe pas. Départage par date décroissante puis identifiant, limite de dix fiches. La configuration linguistique reste française. Les variantes multilingues aident sur certains exemples.

### Si une information vue à la télévision manque

Le lecteur cherche d’abord dans les fiches publiées. Si aucun résultat ne convient, la demande proposée sur une recherche vide hors rubrique interroge ensuite les données disponibles localement. Le texte est normalisé et la paire requête/pays est unique. Une demande identique peut donc retrouver un état existant.

[process_pending](services/ingestion/targeted.py) réserve jusqu’à dix demandes par passage avec `FOR UPDATE SKIP LOCKED`. Il vérifie d’abord les fichiers locaux de démonstration. Sinon, pour une phrase, il cherche dans les titres observés depuis sept jours avec la configuration PostgreSQL `simple`, inclut les titres du même groupe et garde jusqu’à dix URL dans `feed_matches`. Les candidats NewsAPI doivent appartenir à un groupe. Une demande par pays utilise les fichiers locaux prévus à cet effet. Une correspondance ne garantit pas la création d’un nouveau dossier privé.

- `queued` signifie en attente du traitement. Le navigateur vérifie toutes les quatre secondes puis toutes les trente secondes après 90 secondes.
- `review` indique des pistes à relire. Le suivi continue toutes les trente secondes. Une décision éditoriale peut être nécessaire.
- `published` indique une fiche accessible. `empty` indique l’absence de piste admissible et `failed` une erreur de traitement.

Le suivi utilise `sessionStorage` lorsque le navigateur le permet. Une recherche ou un clic sur Actualiser n’envoie pas automatiquement la phrase au fournisseur. Une actualité très récente peut donc rester absente, même avec tous les services opérationnels.

## 5. Comment lire le graphique ?

Sur [Minab](http://localhost:8080/?event=minab-2026-02-28), choisir la déclaration puis une position. Sur [Reko Diq](http://localhost:8080/?event=reko-diq-briefing-2026-12-21), changer d’autorité pour comparer les articles qui rapportent chaque version.

- [comparisons.py](services/catalog-api/comparisons.py) charge la dernière révision de `event_comparisons`. En l’absence de révision, seules les [annotations de démonstration](services/catalog-api/demo_comparisons.json) prévues pour la fiche peuvent s’afficher.
- Chaque référence précise l’autorité, le pays, le texte et sa nature. La provenance est un document officiel daté ou un article qui rapporte la déclaration. Dans ce second cas, la date affichée est celle de l’article.
- Une annotation associe un article à cette déclaration avec une position, une justification et une attribution. Chaque média analysé compte une fois. Plusieurs classements différents pour le même média donnent une position indéterminée. Une tribune engage son auteur.
- [showPositions](frontend/app.js) calcule chaque part par effectif divisé par nombre de médias analysés. Le CSS dessine l’anneau et les barres. Vert pour le soutien, rouge pour la contestation, bleu pour le récit sans avis, gris pour l’indétermination. Les boutons filtrent les cartes. Un article non analysé reste consultable avec **Tout afficher** et reste hors du dénominateur.
- Le graphique compte des médias, y compris des reprises signalées. Il ne fournit ni score de vérité, ni nombre de confirmations indépendantes, ni sondage d’opinion. La lacune Afghanistan reste possible même si un média installé aux États-Unis traite de ce pays.

La validation passe par `POST /api/admin/comparisons/{event_id}`. Les révisions conservent la date et le compte local de validation. Le brouillon automatique du dossier et cette validation sont deux opérations séparées.

## 6. Les outils et leurs preuves

### Exécution et stockage

| Outil | Rôle dans ce dépôt | Où le montrer |
|---|---|---|
| Docker et Docker Compose | Construisent les images, relient les services par leur nom DNS, montent les données et démarrent les dépendances | [compose.yaml](compose.yaml), `docker compose ps`. Huit services permanents dans la pile complète. `ingestion` est ponctuel |
| Nginx, HTML, CSS, JavaScript | Nginx sert les fichiers et relaie les requêtes. Le navigateur construit les cartes, gère les filtres et actualise le fil | [index.html](frontend/index.html), [app.js](frontend/app.js), [styles.css](frontend/styles.css), port 8080 |
| Python, FastAPI, Uvicorn et Pydantic | Python exécute le code métier. Uvicorn sert les applications HTTP. FastAPI associe routes et fonctions. Pydantic contrôle les objets reçus et les réponses typées | [Swagger du catalogue](http://localhost:8000/docs). Les routes privées sont exclues de cette documentation. Le service search reste interne |
| PostgreSQL et psycopg | Stockage relationnel, JSONB, recherche textuelle, transactions, contraintes et verrous. psycopg envoie le SQL paramétré | [schema.sql](services/ingestion/schema.sql). `events` décrit le fait, `media` l’éditeur, `articles` la publication et `coverages` le lien événement/article avec angle et niveau de lecture |
| Pandas et Pandera | Pandas prépare les tableaux. Pandera refuse un lot au schéma invalide. Les schémas diffèrent pour un candidat et un article publiable | [import_candidates.py](services/ingestion/import_candidates.py), [import_demo.py](services/ingestion/import_demo.py), [test_import_demo.py](services/ingestion/test_import_demo.py) |
| Airflow | Lance, trace et permet de relancer les traitements. Une exécution contient des tâches et leurs journaux | [Airflow](http://localhost:8081) → Dags → collect_news → exécution → tâche → Logs. Les scripts restent exécutables séparément |
| PowerShell, Bash, uv et venv | PowerShell pilote Docker sous Windows. Bash exécute les scénarios CI. uv prépare Python 3.12, les dépendances locales et la CLI DVC | [README](README.md), [dépendances ML](evaluation/requirements.txt), [image Airflow](services/ingestion/Dockerfile.airflow) |

Les volumes Docker conservent notamment PostgreSQL, Airflow, Prometheus, Grafana et Pushgateway. Le dossier `evaluation` contient les résultats locaux sur Windows. Supprimer un conteneur, supprimer un volume et effacer les fichiers d’évaluation ont des conséquences différentes.

### Qualité, modèles et reproductibilité

| Outil | Entrée et calcul | Résultat à montrer |
|---|---|---|
| Git et GitHub | Historique du code, des tests et des fichiers de configuration | `git log -1 --oneline`. Les secrets locaux restent hors Git |
| DVC | [dvc.yaml](evaluation/dvc.yaml) exécute [build_corpus.py](evaluation/build_corpus.py). [dvc.lock](evaluation/dvc.lock) référence les entrées et la sortie. Le stockage configuré est local | `evaluation/corpus.json`, six événements et vingt requêtes. `repro` reconstruit, `push` copie dans `data/dvc-store`, `pull` restaure. Le catalogue public a son propre cycle de vie |
| Hugging Face Hub, Tokenizers, ONNX Runtime et NumPy | [embeddings.py](evaluation/embeddings.py) charge une révision fixée de multilingual-e5-small, limite à 512 jetons, exécute le modèle quantifié sur CPU, moyenne les vecteurs hors remplissage puis les normalise | Le produit scalaire donne la similarité cosinus. Les trois meilleurs résultats au-dessus du seuil calibré sur deux événements fictifs sont retenus. Expérience hors ligne |
| MLflow Tracking | [evaluate.py](evaluation/evaluate.py) vérifie l’empreinte du corpus, exécute [le classement PostgreSQL](evaluation/postgres_rank.py) et E5 avec ou sans variantes de titres. Chaque exécution enregistre version Git, empreinte DVC, paramètres, scores et fichiers | [MLflow](http://127.0.0.1:5000) → Model training → FakeNews → Runs. Ouvrir `results.json`, le SQL et le rapport dans les artefacts. Métadonnées dans `evaluation/mlflow.db` |
| Evidently | Compare les fréquences de langues et de pays de huit articles de référence avec quatre observations simulées. Distance de Jensen-Shannon, seuil de démonstration 0,1 | Ouvrir `evaluation/drift.html`. Une variation de répartition peut justifier une enquête. Elle ne démontre pas un biais politique |
| unittest et GitHub Actions | [Le workflow](.github/workflows/ingestion.yml) et [le script](.github/scripts/test-images.sh) construisent et testent les images sur une base éphémère | En local, tests d’ingestion, du catalogue et de recherche. Les tests utilisent notamment des transactions annulées et des réponses simulées |
| GitHub Container Registry | Le workflow prévoit une livraison sur tag de version puis un téléchargement de contrôle sur un autre runner | Images ingestion, airflow, search, catalog-api et frontend. La publication distante n’a pas été vérifiée lors de cette revue |

**Lire les scores MLflow.** `recall_at_3` est la moyenne des fractions de fiches attendues retrouvées dans les trois premières. `hit_at_1` mesure la fréquence d’un premier choix pertinent. Ces deux scores concernent les requêtes avec résultat attendu. `false_positive_rate` mesure la part des requêtes hors corpus pour lesquelles le moteur renvoie quand même un résultat.

**Périmètre réel.** Le site sert une recherche SQL. E5 sert à l’évaluation. Le classement des opinions est éditorial. Le code examiné utilise MLflow Tracking sans inscription de modèle dans Model Registry. Il n’y a pas de prédiction de vérité, d’entraînement de classifieur scikit-learn ou de traitement CLIP dans ce parcours. Ne pas présenter ces fonctions comme opérationnelles.

### Supervision

1. Les deux API exposent `/metrics` avec `prometheus-fastapi-instrumentator`. Le catalogue est consultable sur [le port 8000](http://localhost:8000/metrics).
2. L’import GDELT est une tâche courte. Après son exécution, `record_result` pousse deux jauges vers Pushgateway. Un échec met le résultat à zéro tout en conservant la dernière date de réussite. Le DAG prévoit un nouvel essai après dix secondes en cas d’échec.
3. [Prometheus](infra/monitoring/prometheus.yml) interroge les deux API et Pushgateway toutes les cinq secondes avec un délai maximal de quatre secondes. Dans [Query](http://localhost:9090/query), saisir `up` et cliquer sur Execute. Une valeur de 1 indique que la cible expose ses métriques.
4. [Grafana](http://localhost:3000/d/fakenews/fakenews) lit Prometheus. Le [tableau de bord](infra/monitoring/dashboards/fakenews.json) montre la latence p95, la proportion de réponses HTTP 5xx sur cinq minutes, le statut du lot GDELT et la date de son dernier succès. Un p95 de 25 ms signifie qu’environ 95 % des observations sont inférieures ou égales à 25 ms. Sans trafic, une courbe peut être vide.

**Point de vigilance.** Une réussite de GDELT atteste la relecture du lot enregistré. Pour prouver que NewsAPI a répondu, regarder les journaux de `collect_news` et les dates de `feed_state`.

## 7. Suivre une arrivée et diagnostiquer un retard

Depuis la racine dans PowerShell, ces commandes consultent uniquement les données. Les heures renvoyées par la base locale sont en UTC.

```powershell
docker compose ps
docker compose exec -T db psql -U fakenews -c "SELECT split_part(url,'?',1) AS flux, attempted_at, last_success, next_attempt, item_count, error FROM feed_state ORDER BY attempted_at DESC"
docker compose exec -T db psql -U fakenews -c "SELECT provider, count(*) AS lignes, count(DISTINCT url) AS liens FROM coverage_candidates GROUP BY provider"
docker compose exec -T db psql -U fakenews -c "SELECT count(*) AS titres, count(DISTINCT anchor_url) AS groupes FROM news_groups"
docker compose exec -T db psql -U fakenews -c "SELECT status,count(*) FROM reviews GROUP BY status"
docker compose exec -T db psql -U fakenews -c "SELECT status,count(*) FROM collection_requests GROUP BY status"
docker compose exec -T db psql -U fakenews -c "SELECT count(*) FROM events WHERE visible"
```

Pour remonter d’un dossier vers son fournisseur, la requête suivante déplie les sources du brouillon JSONB et retrouve leurs URL. Une source manuelle peut ne plus avoir de groupe actif. Le même lien peut appartenir à plusieurs lots.

```powershell
@'
SELECT left(r.id::text,8) AS dossier, r.status, r.created_at,
       s->>'name' AS editeur, c.provider, c.observed_at,
       g.topic, s->>'url' AS lien
FROM reviews r
CROSS JOIN jsonb_array_elements(r.draft->'sources') s
LEFT JOIN coverage_candidates c ON c.url = s->>'url'
LEFT JOIN news_groups g ON g.url = s->>'url'
ORDER BY r.created_at DESC, r.id
LIMIT 12;
'@ | docker compose exec -T db psql -U fakenews
```

| Symptôme | Vérification utile |
|---|---|
| Boîte inchangée après Actualiser | Vérifier le filtre, le dernier succès et le prochain créneau. Une réponse de 100 articles peut ne contenir aucune URL nouvelle admissible |
| DAG vert et aucune nouvelle ligne | Lire les logs, puis comparer `attempted_at` et `last_success`. Un créneau réservé peut empêcher un appel |
| Erreur DNS, 401 ou 429 | Contrôler la résolution réseau, la clé du bon service ou le délai de quota selon le diagnostic. Ne jamais afficher la clé pendant la soutenance |
| Demande bloquée en attente | Vérifier que `collect_requests` est actif, puis distinguer `queued` de `review`. Une recherche locale peut attendre une décision humaine |
| Article publié absent du graphique | Vérifier qu’il est annoté pour la déclaration sélectionnée. Le nombre d’articles peut dépasser le nombre de médias analysés |
| Article récent loin dans le fil | Vérifier la date de l’événement et le tri choisi. Ajouter une analyse à un fait ancien ne change pas cette date |

**Pour la soutenance.** Montrer le dernier succès NewsAPI, retrouver une URL dans la requête de traçabilité, ouvrir son dossier dans la rédaction et afficher l’aperçu. Sur une fiche publiée, changer la déclaration et filtrer les articles. Terminer avec les métriques de service et l’expérience MLflow. Ce parcours distingue l’acquisition, le contrôle humain, le service public et l’évaluation hors ligne.
