# Suivi du développement FakeNews

Les tâches suivent le [plan](plan.md). La colonne Contrôle décrit la preuve attendue avant de cocher une tâche.

| État | Tâche | Dépendance | Contrôle |
| --- | --- | --- | --- |
| [x] | **1. Connecteur Event Registry.** Interroger les événements par mot-clé, puis les articles d’un identifiant choisi. Sortir des métadonnées en JSON. | Corpus pilote existant | Quatre tests Docker passent sur des réponses simulées. Ils vérifient les paramètres d’authentification, la sélection du groupe, la localisation du média, la projection des métadonnées et la gestion d’une réponse invalide ou d’un quota atteint. |
| [ ] | **2. Lot réel et sélection de la source.** Comparer les groupes renvoyés avec les publications connues sur Reko Diq et un fait divers. | 1, clé API | Faire deux appels par dossier. Relever les médias trouvés, les pays couverts, les épisodes mélangés et le quota consommé. Confirmer le fournisseur et le périmètre du pilote. |
| [ ] | **3. Import de candidats.** Normaliser les métadonnées, valider avec Pandera et enregistrer les rattachements proposés en PostgreSQL. | 2 | Deux imports du même lot donnent les mêmes comptes. Un lot invalide laisse la base intacte. Les fiches existantes restent lisibles. |
| [ ] | **4. Recherche de couvertures manquantes.** Compléter par pays du média et enregistrer les origines de dépêche. | 3 | Un média de plus rejoint la bonne fiche. Une reprise conserve son origine commune, et un pays sans publication reste signalé. |
| [ ] | **5. Validation et publication.** Rendre visibles les angles sourcés après revue des candidats. | 4 | Une fiche issue de la collecte apparaît dans le fil et via la recherche. Chaque angle a un lien et chaque déclaration officielle est attribuée à son organisme. |
| [ ] | **6. DAG Airflow.** Exécuter le même import sur des fenêtres définies, avec un budget de requêtes et des reprises bornées. | 3, cadence issue de 2 | Déclencher une collecte manuelle et une collecte planifiée. Rejouer une fenêtre sans doublon et simuler un échec fournisseur en gardant le catalogue disponible. |
| [ ] | **7. Observabilité Prometheus et Grafana.** Exposer la latence, le taux d’erreur, la fraîcheur et l’état des collectes. | 6 | Provoquer un échec dans la pile de test, retrouver la mesure dans Prometheus et la voir sur le tableau Grafana. |
| [ ] | **8. Corpus d’évaluation DVC.** Versionner les événements, leurs rattachements validés et les requêtes de référence autorisées. | 5 | Restaurer un instantané et obtenir les mêmes données et requêtes. Vérifier les cas ambigus, multilingues et hors corpus. |
| [ ] | **9. Comparaison MLflow.** Évaluer mots-clés et embeddings sur le même jeu réservé. | 8 | Lire deux exécutions MLflow avec version DVC, paramètres, rappel à trois résultats et taux de faux résultats. Justifier la méthode retenue. |
| [ ] | **10. Collecte ciblée à la demande.** Enrichir le catalogue en arrière-plan lorsqu’une recherche locale manque de résultats ou de couvertures. | 5, 6 | Deux demandes identiques partagent une collecte. Le lecteur voit son état, et une recherche ultérieure retrouve les résultats importés. |
| [ ] | **11. Livraison GitHub Actions.** Étendre la CI déjà en place et publier les images versionnées. | 6, 7, 9, 10 | Une pull request exécute les tests avec des données contrôlées. Un tag publie les images et la pile démarre à partir de ces images. |
| [ ] | **12. Répétition de soutenance.** Exécuter la démonstration avec un dossier international et un fait divers. | 11 | Démontrer la collecte, la comparaison, la recherche, la restauration DVC, les expériences MLflow, Grafana et la livraison Docker. |

Après la tâche 3, vérifier le premier lot de bout en bout et confirmer le coût avant de programmer sa collecte. Après la tâche 7, vérifier la publication d’une fiche et une collecte en échec. Après la tâche 12, répéter la démonstration à partir de la procédure du README.
