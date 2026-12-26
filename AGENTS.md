# Consignes pour FakeNews

## Objectif produit

FakeNews aide un lecteur à comparer la couverture médiatique d’un événement. Les deux parcours de référence sont le fil d’actualité et la recherche par phrase. Tous deux mènent à une fiche événement commune. Le [README](README.md) présente le projet. La [fiche de conception](docs/FICHE_CONCEPTION_TECHNIQUE.md) décrit l’architecture envisagée et les hypothèses à valider.

## Exigences confirmées

- Couvrir des actualités variées, avec un conflit entre deux pays comme scénario de référence.
- Comparer plusieurs sources sur le même événement. Pour un événement international, rechercher des couvertures des pays concernés et de médias tiers dans le périmètre retenu.
- Utiliser DVC, MLflow, Grafana, Docker et une architecture microservices. Associer chaque outil à un usage démontrable.
- Rendre explicites l’attribution des points de vue et les lacunes de couverture. Le pays de rattachement d’un média est une métadonnée. Une position officielle doit être identifiée par sa propre source.

## Intégrations prévues

- Utiliser **GitHub Actions** pour la CI/CD du dépôt. Exécuter les tests et les builds sur les pull requests, puis automatiser la livraison des images Docker.
- Utiliser **Apache Airflow** pour planifier, suivre et relancer les lots d’ingestion. Le DAG appelle le code d’import, qui doit aussi pouvoir être exécuté et testé localement.
- Utiliser **Pandera** pour valider les données tabulaires normalisées avant leur import. Prévoir un essai avec une colonne manquante ou un type de donnée invalide.
- Utiliser **Evidently** pour comparer les distributions des langues et des pays des médias entre un corpus de référence et un lot récent.
- Utiliser **Prometheus** pour collecter les métriques des services et **Grafana** pour les visualiser. Démontrer au minimum la latence de l’API, le taux d’erreur et la dernière collecte réussie.

## Travail par étapes

- Faire valider le périmètre de la première version avant de démarrer l’implémentation. Utiliser la fiche pour consigner les décisions et leurs raisons.
- Avancer par parcours testable. À chaque étape, préciser les entrées, la sortie attendue et le contrôle effectué.
- Tenir le README à jour. Cocher uniquement les étapes vérifiées et signaler les essais encore à faire.
- Garder la documentation principale concise et en français. Documenter les commandes de démarrage lorsqu’elles existent et indiquer lesquelles ont été testées.

## Données et vérification

- Conserver le lien d’origine et les métadonnées disponibles. Tracer l’origine des données d’évaluation et la version du corpus utilisée dans chaque expérience.
- Identifier clairement les citations, les paraphrases et les données de démonstration. Indiquer quand une comparaison repose sur un titre ou un extrait.
- Éviter de compter les reprises d’une même dépêche comme des confirmations indépendantes. Présenter les déclarations contestées avec leur attribution et leur contexte.
- Tester en priorité les requêtes ambiguës, les événements similaires, les doublons, les perspectives manquantes et les sources temporairement indisponibles.
- Conserver les secrets hors de Git. Vérifier les droits d’usage avant de redistribuer des textes dans un corpus ou un stockage partagé.
