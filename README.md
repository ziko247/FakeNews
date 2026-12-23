# FakeNews

FakeNews est un projet étudiant de plateforme d’actualité qui réunit plusieurs couvertures médiatiques d’un même événement. Le lecteur peut parcourir un fil d’événements ou saisir une phrase entendue à la télévision. Il retrouve les sources, voit les aspects qu’elles mettent en avant et peut ouvrir les articles d’origine.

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
| GitHub Actions (CI/CD) | Exécuter les tests à chaque pull request et automatiser la livraison des images Docker. |
| Apache Airflow | Planifier et suivre le pipeline d’ingestion, de la collecte à l’import. |
| Pandera | Vérifier les colonnes, les types et les valeurs des données tabulaires avant l’import. |
| Prometheus | Collecter et stocker les métriques des services, comme la latence, le taux d’erreur et la fraîcheur du corpus. |
| Grafana | Interroger Prometheus et afficher les métriques dans des tableaux de bord. |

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
├── evaluation/          # Évaluation de la recherche et suivi MLflow
├── infra/
│   └── monitoring/      # Configuration Prometheus et Grafana
└── docs/                # Fiche de conception technique
```

Les dossiers réservés aux prochaines étapes contiennent un `.gitkeep` pour conserver l’arborescence dans Git. Le versionnement DVC est prévu pour les données et les annotations d’évaluation.

## Import local du corpus

Depuis la racine du dépôt, lancer Docker Desktop puis exécuter ces commandes dans PowerShell.

```powershell
if (-not (Test-Path -LiteralPath .env)) {
    Set-Content -LiteralPath .env -Value "POSTGRES_PASSWORD=$((New-Guid).Guid)" -Encoding ASCII
}
docker compose run --rm --build ingestion
docker compose run --rm ingestion python -m unittest -v
```

L’importeur valide les lignes avec Pandera et écrit l’événement, les médias, les articles et les couvertures dans une transaction. Le lot pilote produit un événement et trois couvertures. Les tests couvrent le réimport, les colonnes obligatoires et l’annulation d’un lot dont un rattachement est invalide. GitHub Actions exécute les mêmes tests sur les push et les pull requests.

Pour arrêter PostgreSQL en gardant le catalogue dans son volume Docker, exécuter `docker compose stop db`.

## Avancement

- [x] Dépôt Git initialisé.
- [x] Première version du cadrage rédigée.
- [x] Arborescence initiale créée.
- [x] Corpus pilote Reko Diq constitué et vérifié.
- [ ] Valider le corpus, les langues, les sources et les critères de réussite.
- [x] Importer le corpus pilote dans PostgreSQL avec validation Pandera.
- [ ] Construire puis évaluer le parcours complet.
- [ ] Vérifier la démonstration locale avec les technologies imposées.

Le [corpus pilote](data/demo/events.json) relie la conférence de presse du 21 décembre 2026 sur Reko Diq à trois couvertures. Les angles et les déclarations attribuées sont des paraphrases annotées à partir des articles originaux. Les titres et les liens permettent de remonter aux publications. Le corpus contient un média pakistanais, un média indien et un média australien. La couverture par un média afghan reste à compléter.

Le prochain incrément est l’API de consultation du fil et des fiches. La [fiche de conception technique](docs/FICHE_CONCEPTION_TECHNIQUE.md) décrit le périmètre proposé et les décisions ouvertes. Les consignes de travail sont dans [AGENTS.md](AGENTS.md).
