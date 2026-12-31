# Suivi du développement FakeNews

## Consignes du professeur

- [x] **Phase A, 31 décembre 2026.** Migrer les catégories et filtrer le fil et la recherche côté serveur. Les 20 événements et 45 couvertures sont conservés. L’unique incendie en position 101 remonte dans le fil et la recherche filtrés. Parcours Edge vérifié à 320, 375 et 1 280 px, y compris une recherche vide, le retour depuis Minab et un ancien lien de rubrique. Les 39 tests locaux passent.
- [ ] **Phase B.** Ajouter la file privée et la validation administrative selon le [plan](../docs/PLAN_CONSIGNES_PROF.md).

## Collecte et regroupement

- [x] 13. Comparer deux API sur « earthquake ». NewsData.io a renvoyé 10 articles de 5 sources et NewsAPI.org 96 de 65. Import thématique NewsAPI testé dans Airflow avec 99 candidats de 62 sources.
- [x] 14. Tester le DAG collect_news et le verrou de six heures. Exécution manuelle réussie et deuxième appel bloqué en test.
- [ ] 14. Vérifier deux créneaux automatiques successifs et la fraîcheur des articles.
- [ ] 15. E5 et Model Registry reportés.
- [x] 16. Regrouper les titres et étendre les demandes locales aux groupes. 32 titres retenus dans 24 groupes provisoires sur la base locale. 21 tests ingestion et 8 tests API réussis.
- [ ] 16. Mesurer les erreurs de regroupement sur des épisodes annotés et des traductions.

- [x] Ajouter automatiquement les sources locales relues. Après réimport, Edge affiche 5 articles sur Minab et 4 sur Reko Diq avec la lacune AF. Les 18 tests d’ingestion et les 8 tests API passent.

Les tâches suivent le [plan](plan.md). La colonne Contrôle décrit la preuve attendue avant de cocher une tâche.

| État | Tâche | Dépendance | Contrôle |
| --- | --- | --- | --- |
| [x] | **1. Connecteur Event Registry.** Interroger les événements par mot-clé, puis les articles d’un identifiant choisi. Sortir des métadonnées en JSON. | Corpus pilote existant | Quatre tests Docker passent sur des réponses simulées. Ils vérifient les paramètres d’authentification, la sélection du groupe, la localisation du média, la projection des métadonnées et la gestion d’une réponse invalide ou d’un quota atteint. |
| [ ] | **2. Lot réel et sélection de la source.** Comparer les groupes renvoyés avec les publications connues sur Reko Diq et un fait divers. | 1, accès NewsAPI.ai | [Essai GDELT effectué sur les deux dossiers](plan.md#premier-essai-de-couverture). Event Registry a répondu HTTP 401. La comparaison de ses groupes et la mesure du coût restent ouvertes. |
| [x] | **3. Import de candidats.** Normaliser les métadonnées, valider avec Pandera et enregistrer les rattachements proposés en PostgreSQL. | Lot GDELT de la tâche 2 | Deux imports ont conservé 5 candidats, 1 événement publié et 3 couvertures publiées. Pandera a rejeté une URL invalide et une erreur PostgreSQL a annulé le lot entier. Le format Event Registry a été testé sur des données simulées. |
| [x] | **4. Recherche de couvertures manquantes.** Compléter par pays du média et enregistrer les origines de dépêche. | 3 | Quatre candidats rattachés au dossier Reko Diq, dont deux reprises avec un lien AP commun. La fiche garde la lacune AF. Recherche GDELT testée sur réponses simulées. L’essai réel pour AF a répondu HTTP 429. |
| [x] | **5. Validation et publication.** Rendre visibles les angles sourcés après revue des candidats. | 4 | Amu TV est publié sur la fiche Reko Diq, accessible depuis le fil et la recherche. Les tests vérifient la source, le crédit, la base de l’annotation, la lacune AF et le refus d’une dépêche déjà représentée. |
| [x] | **6. Airflow sur lot enregistré.** Planifier et rejouer l’import Pandera sans publication. | 3 | [DAG import_gdelt](../README.md#piloter-limport-avec-airflow) testé sous Docker. Une exécution quotidienne et deux manuelles réussies, 5 clés GDELT distinctes. Lot absent en échec après une reprise à 10 s. Fiche accessible pendant et après l’échec, 4 couvertures et lacune AF. |
| [x] | **6. Essai RSS réel.** Collecter Global Voices avec Airflow et réserver le créneau en base. | 3, 6 locale | [Essai du 30 décembre 2026](../README.md#collecter-des-actualités-par-rss). 35 URL distinctes sur 3 éditions. Relance immédiate ignorée. Doublons et HTTP 429 avec attente de 24 h simulés. |
| [ ] | **6. Collecte récurrente en continu.** Confirmer les conditions d’accès et le budget. | Accord sur la fréquence | DAG RSS remis en pause. Le plafond local de 12 appels par 24 h ne constitue pas un quota officiel. Vérifier plusieurs cycles. |
| [x] | **7. Observabilité Prometheus et Grafana.** Suivre les deux API et les imports Airflow sur lot enregistré. | 6 locale | [Tableau vérifié dans Edge](../README.md#suivre-les-services-avec-grafana). Trois cibles actives, latence p95 et taux 5xx visibles. Deux réponses 503 pendant l’arrêt de la recherche, fiche toujours accessible avec 4 couvertures. Lot absent en échec dans Prometheus et Grafana, date du dernier succès conservée. |
| [x] | **8. Corpus d’évaluation DVC.** Versionner et restaurer le jeu enrichi. | 5 | [Restauration isolée](../README.md#restaurer-le-corpus-avec-dvc) avec SHA-256 identique. 6 événements, 8 couvertures, 20 requêtes FR, EN et AR, dont 2 ambiguës et 4 hors corpus. 3 tests réussis. |
| [x] | **9. Évaluation avec MLflow et Evidently.** Comparer les deux méthodes sur le même jeu. | 8 | [Rappel à 3](../README.md#comparer-les-recherches-avec-mlflow-et-evidently) avant et après variantes EN et AR. PostgreSQL de 56,25 % à 100 %, E5 de 50 % à 81,25 %. 2 tests réussis. Deux colonnes en dérive sur un lot simulé. |
| [ ] | **9. Généralisation.** Évaluer la recherche sur des événements et formulations inédits. | 9 | Les requêtes actuelles ont servi au développement. |
| [x] | **10. Collecte ciblée locale.** Traiter les demandes en arrière-plan avec Airflow sur dossiers enregistrés. | 5, 6 locale | [Essai dans Edge](../README.md#demander-une-collecte-ciblée). Six demandes simultanées partagent un identifiant. Deux candidats Paris privés avant publication, fiche accessible ensuite par le fil et la recherche. Lacune AF maintenue. 12 tests ingestion et 6 tests API réussis. |
| [x] | **10. Rapprochement RSS.** Chercher dans les titres collectés quand le dossier manque. | 6 RSS | Demande « Kit Rocha » traitée par Airflow, URL réelle en revue sans publication. Publication manuelle et rejet d’une URL hors demande testés sur données fictives. 15 tests ingestion et 7 tests API réussis. |
| [ ] | **10. Requête directe auprès d’un fournisseur.** Vérifier le coût et la reprise après indisponibilité. | 2, quota et budget | Les demandes consultent le stock local. Définir aussi leur durée de conservation. |
| [x] | **11. Livraison locale.** Construire, tester et récupérer les cinq images versionnées. | 6 locale, 7, 9, 10 locale | [Registre temporaire](../README.md#livraison-des-images-docker). Mêmes identifiants après téléchargement, démarrage sans reconstruction, 18 tests réussis, deux DAG chargés et proxy vérifié. Workflow validé par actionlint 1.7.12. |
| [ ] | **11. Livraison GitHub Actions et GHCR.** Vérifier le workflow à distance. | 11 locale | [Test de branche réussi sur 63d9623](https://github.com/ziko247/FakeNews/actions/runs/52588782247). Tester une pull request, publier les cinq images avec un tag Git et vérifier leur démarrage sur un second runner. |
| [x] | **12. Répétition locale de soutenance.** Comparer un dossier international et un fait divers. | 11 locale | [Guide de démonstration](../docs/DEMO_SOUTENANCE.md). Reko Diq et Baltimore vérifiés dans Edge, collecte puis publication séparée, échec et reprise visibles dans Grafana, restauration DVC identique, deux exécutions MLflow et rapport Evidently vérifiés. 23 tests réussis. Livraison locale testée à l’étape 11. |
| [x] | **Fil thématique et comparaison.** Ajouter 18 dossiers et afficher les médias dès le fil. | 12 locale | [Lot annoté](../data/demo/dossiers.json) rejoué deux fois. 20 fiches ouvertes dans Edge, 42 liens distincts et 18 médias. Rubriques, retour au fil, recherches FR, EN et AR contrôlés à 320, 375 et 1 280 px. 29 tests locaux réussis. DVC conserve son jeu de six événements. |
| [x] | **Suivi des demandes locales.** Reprendre le suivi et relancer une recherche vide. | 10 | Minab, Iran testé dans Edge avec rechargement, un seul POST et passage à `review` via Airflow. Délai de 90 s et reprise après résultat vide testés avec réponses simulées. 17 tests ingestion et 8 tests API réussis. |
| [ ] | **Grille MLOps.** Versionner le moteur E5 puis servir une prédiction avec cette version. | 9 | [Audit des 15 critères](../docs/GRILLE_MLOPS.md). MLflow Tracking fonctionne, registre vide et E5 hors ligne. |

Après la tâche 3, vérifier le premier lot de bout en bout et confirmer le coût avant de programmer sa collecte. Après la tâche 7, vérifier la publication d’une fiche et une collecte en échec. Après la tâche 12, répéter la démonstration à partir de la procédure du README.
