# Plan de développement FakeNews

Les [quatre consignes du professeur](../docs/PLAN_CONSIGNES_PROF.md) fixent les prochaines priorités. La publication des nouvelles fiches passe par une validation administrative. Les groupes automatiques restent privés.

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
Corpus de référence et lots récents → Rapport de dérive Evidently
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
| Qualité de la recherche | 8 à 10 | DVC restaure le jeu annoté, MLflow compare les méthodes, Evidently suit les changements de distribution et la collecte ciblée enrichit le catalogue. |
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

## Premier essai de couverture

Le [lot d’essai](../data/demo/source_benchmark.json) conserve les requêtes GDELT, les URL renvoyées, le pays déclaré par l’index et les contrôles par épisode. `seen_at` est l’horodatage fourni par GDELT. `candidate` désigne un article qui reste à relire. Les deux requêtes utilisent le mode `ArtList`, qui fournit des publications à examiner. [Documentation GDELT](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/)

| Cas | Résultat observé |
| --- | --- |
| Conférence de presse Reko Diq du 21 décembre 2026 | Après un HTTP 429, la requête a renvoyé **11 liens et 0 des 3 URL de référence**. Daily Pakistan couvre la conférence publique et Business Standard reprend une dépêche ANI sur le démenti indien. Un autre article de Daily Pakistan couvre le briefing aux diplomates. Des reportages sur les frappes des jours suivants et une page thématique remontent aussi. [Conférence publique](https://en.dailypakistan.com.pk/21-Dec-2026/no-one-behind-reko-diq-attack-will-be-spared-dg-ispr-vows-accountability) · [Démenti indien](https://www.business-standard.com/external-affairs-defence-security/news/india-rejects-pakistan-s-allegations-over-reko-diq-attack-as-baseless-126122200030_1.html) · [Briefing aux diplomates](https://en.dailypakistan.com.pk/21-Dec-2026/dg-ispr-says-india-made-no-secret-of-its-designs-against-pakistan-during-reko-diq-briefing) |
| Déraillement de la ligne Keisei Oshiage à Tokyo le 23 décembre 2026 | **1 lien et 0 des 3 URL de référence**. Le titre indexé par GDELT concerne les travaux de remise en service. Les reportages de Nippon TV, de Jiji Press via Nippon.com et d’AP servent de référence pour l’accident initial. [Nippon TV](https://www.ntv.co.jp/englishnews/articles/202193gtsyw5fsdui319.html) · [Jiji Press](https://www.nippon.com/en/articles/-/59426) · [Associated Press](https://apnews.com/article/29daca18d9ffca2a9829b2743cac7e1d) · [Suivi de l’opérateur Keisei](https://www.keisei.co.jp/cms/files/keisei/MASTER/0110/2IWrAqsY.pdf) |

Amu TV a aussi couvert la conférence Reko Diq et rappelé la position de Kaboul. Sa rédaction vise un public afghan et son siège est aux États-Unis. Ce cas permet de tester la différence entre la localisation du média et l’angle de l’article. [Couverture Amu TV](https://amu.tv/259331/) · [Présentation du média](https://amu.tv/13233/)

GDELT sert à découvrir des liens. Les résultats de cet essai exigent une validation de l’épisode et du média avant rattachement. La comparaison avec les groupes Event Registry et la mesure de leur coût restent ouvertes après le HTTP 401. Le lot GDELT donne des entrées réelles pour travailler sur l’import des candidats.
