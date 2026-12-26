# Plan de développement FakeNews

Référence produit et architecture envisagée dans la [fiche de conception technique](../docs/FICHE_CONCEPTION_TECHNIQUE.md). Le [suivi des tâches](todo.md) indique les critères et les vérifications de chaque incrément.

## Point de départ

Le corpus Reko Diq est importable dans PostgreSQL avec validation Pandera. FastAPI sert le fil et les fiches, et le service de recherche locale retrouve les événements du corpus. Le frontend et les services démarrent sous Docker Compose. Le workflow GitHub Actions contient déjà les contrôles d’import, d’API et du proxy web.

## Architecture cible

```text
Event Registry → Collecte planifiée par Airflow → Validation Pandera
                                                → Candidats à vérifier
                                                → Catalogue PostgreSQL
Catalogue PostgreSQL → API de catalogue et service de recherche → Interface web
Corpus et annotations → DVC → Évaluation de la recherche → MLflow
Services et collecte → Prometheus → Grafana
GitHub Actions → Tests d’intégration → Construction et livraison des images Docker
```

### Collecte et publication

- Tester d’abord **NewsAPI.ai (Event Registry)** sur un lot borné. `getEvents` fournit des groupes candidats. `getEvent` récupère les publications d’un groupe. Le filtre `sourceLocationUri` permet de demander des médias établis dans les pays sous-représentés. [Recherche d’événements](https://newsapi.ai/documentation?tab=searchEvents) · [Détail d’un événement](https://newsapi.ai/documentation?tab=eventDetails)
- Conserver l’identifiant du fournisseur pour retrouver le candidat à chaque collecte. Associer les articles à un épisode FakeNews après contrôle de la date, du lieu et des acteurs. L’attaque de Reko Diq et la conférence de presse sur l’enquête restent deux épisodes distincts.
- Garder séparés le lieu de l’événement, les pays concernés et le pays du média. Chaque angle affiché renvoie à un article. Une citation officielle garde le nom de son auteur ou de son organisme. Un pays sans couverture vérifiée reste signalé sur la fiche.
- Préserver l’URL d’origine, la langue, les dates et le crédit d’agence disponible. Dédupliquer une même URL et regrouper les reprises connues d’une dépêche. Le catalogue public présente les fiches validées et peut enrichir une fiche existante après une nouvelle collecte.
- Garder les appels au fournisseur côté serveur. La collecte périodique enrichit PostgreSQL. La recherche locale réutilise ce catalogue. Une recherche ciblée à la demande sera ajoutée après stabilisation de l’ingestion.

## Ordre de développement

| Phase | Tâches | Résultat attendu |
| --- | --- | --- |
| Source et premier lot | 1 à 3 | Le connecteur est testé, la couverture réelle est mesurée et un lot candidat est rejouable avec Pandera et PostgreSQL. |
| Publication des couvertures | 4 à 5 | Une fiche issue de la collecte apparaît dans l’interface avec des sources vérifiées et les lacunes visibles. |
| Automatisation et suivi | 6 à 7 | Airflow produit des lots planifiés. Prometheus et Grafana montrent le délai depuis le dernier succès et les erreurs. |
| Qualité de la recherche | 8 à 10 | DVC restaure le jeu annoté, MLflow compare les méthodes et une collecte ciblée est réutilisable après import. |
| Livraison et soutenance | 11 à 12 | Les images sont publiées par GitHub Actions et le scénario complet est reproductible sous Docker. |

## Décisions à confirmer avec le premier lot

| Décision | Ce qu’il faut mesurer ou valider |
| --- | --- |
| Fournisseur et quota | Vérifier sur un dossier international et un fait divers la variété des médias, la qualité des groupes, le coût des pages et les modalités d’usage. La cadence découle de ce résultat. L’essai sert à évaluer le service. [Conditions de l’essai](https://help.newsapi.ai/how-does-the-free-trial-work/) |
| Panel de médias | Choisir des pays, des langues et des médias assez divers pour obtenir des angles distincts. Si la couverture est insuffisante, évaluer GDELT ou des flux RSS dont l’usage est autorisé. [GDELT DOC API](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/) |
| Qualité éditoriale | Revoir un échantillon des groupes avant publication. Mesurer séparément les mauvais rattachements et les pays sans couverture. |
| Données conservées | Définir la durée de conservation des candidats. Garder les liens et métadonnées nécessaires aux fiches publiées. Vérifier les droits avant de conserver ou redistribuer des extraits. |

## Définition de fin du MVP

Dans une pile Docker démarrée à partir du dépôt, une exécution Airflow ajoute des candidats vérifiables. Après validation, le même événement est accessible depuis le fil et la recherche par phrase. Chaque angle mène à sa source, les reprises d’agence sont identifiables et les lacunes sont visibles. Un échec de collecte laisse le catalogue consultable et apparaît dans Grafana. Le jeu d’évaluation est restaurable avec DVC, les résultats sont comparables dans MLflow et GitHub Actions automatise les tests et la livraison des images.
