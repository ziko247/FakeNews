# FakeNews · Fiche de conception technique

**Statut** — Première proposition pour validation. Le dépôt contient la documentation de cadrage.

## 1. Problème et public cible

**Comment aider une personne qui découvre une actualité à retrouver le même événement dans plusieurs médias et à comprendre les différences de couverture en remontant aux sources ?**

Le public initial proposé est un lecteur francophone qui suit l’actualité et dispose parfois de quelques mots entendus à la télévision, à la radio ou dans une conversation. Il doit pouvoir retrouver l’événement, identifier qui rapporte chaque version et vérifier ce qu’un article dit en ouvrant la publication d’origine. La comparaison peut éclairer les choix de titre, de vocabulaire, de personnes citées ou de contexte. Une accusation de propagande demanderait des éléments et une méthode d’analyse supplémentaires.

## 2. Options étudiées et direction proposée

| Approche | Apport | Difficulté principale |
| --- | --- | --- |
| Fil par événement | Découvrir une actualité et ses différentes couvertures en quelques clics. | Maintenir un fil où plusieurs articles parlent réellement du même fait. |
| Recherche par phrase | Retrouver une actualité à partir de ce qu’on a retenu. | Désambiguïser les événements proches et les formulations imprécises. |
| Comparaison côte à côte | Voir rapidement ce que chaque source met en avant et ouvrir le passage associé. | Produire des angles fidèles, surtout avec des extraits courts. |
| Chronologie des couvertures | Voir comment les formulations évoluent au fil des publications. | Distinguer l’évolution des faits et celle des récits. |
| Dossiers préparés pour un cours | Comparer plusieurs sources sur des cas choisis à l’avance. | Maintenir la sélection manuellement et couvrir les recherches spontanées. |

La direction proposée combine le fil et la recherche avec une fiche commune. Un premier corpus préparé manuellement permet de tester la comparaison avant d’automatiser le rapprochement des articles. La chronologie devient pertinente une fois que le système dispose de plusieurs publications datées sur un même événement. Le risque principal est la disponibilité de sources assez diverses et d’extraits assez riches pour une comparaison utile.

## 3. Parcours et périmètre de la première version

1. Le lecteur ouvre un événement du fil ou entre une phrase courte, par exemple « incident à la frontière entre le pays A et le pays B ». Le scénario est fictif.
2. La recherche propose des événements du corpus. S’ils se ressemblent, le lecteur choisit en voyant leur date, leur lieu et leur titre. En l’absence de résultat pertinent, l’interface affiche une absence de correspondance et permet de reformuler.
3. La fiche présente les éléments rapportés en commun, les affirmations divergentes attribuées et les angles de couverture documentés. Chaque élément comparatif renvoie à ses sources. Un accord entre médias renseigne sur leur couverture. La corroboration d’un fait demande d’examiner l’indépendance des sources et les éléments qu’elles apportent.
4. Pour un conflit entre deux pays, la fiche cherche à présenter des médias établis dans chacun des pays concernés et des médias tiers du panel. Une catégorie vide indique « couverture absente dans le corpus ». Les éventuelles déclarations officielles restent attribuées à l’organisme qui les a publiées.

Le MVP proposé utilise une interface en français, un corpus limité et des articles collectés par lots. Le panel de médias est choisi selon sa diversité géographique et éditoriale, sa couverture du sujet et l’accès aux publications. Les pays et langues du corpus restent à déterminer. Chaque couverture indique si la fiche s’appuie sur le texte accessible, le titre ou un extrait. Les angles du corpus de démonstration sont annotés et relus avant publication.

| Reporté après le MVP | Raison |
| --- | --- |
| Couverture mondiale en continu | Un panel borné permet de mesurer les lacunes et de stabiliser la collecte. |
| Transcription de journaux télévisés, import d’audio ou de vidéo | La saisie de texte suffit pour tester le parcours décrit. |
| Verdict automatisé sur la propagande ou la vérité d’un article | Ces conclusions exigent une méthode et des preuves au-delà de la comparaison des couvertures. |
| Synthèse générative et traduction intégrale | Les angles sourcés et relus suffisent pour évaluer l’utilité de la fiche. |

## 4. Architecture cible

Docker Compose est proposé pour la démonstration locale. Les trois services métier ont des responsabilités distinctes et tournent dans des conteneurs séparés. Le MVP peut utiliser une instance PostgreSQL avec un schéma par service propriétaire de données et des droits adaptés. L’interface publique passe par l’API de consultation.

```mermaid
flowchart LR
    Sources[Flux de médias et corpus de démonstration] --> Collecte[Service de collecte]
    Collecte --> Catalogue[(Catalogue PostgreSQL)]
    Catalogue --> Recherche[Service de recherche]
    Catalogue --> API[API de consultation]
    API --> Recherche
    Lecteur[Lecteur] --> Web[Interface web]
    Web --> API
    DVC[Corpus et annotations versionnés avec DVC] --> Eval[Évaluation hors ligne]
    Eval --> MLflow[Suivi des expériences MLflow]
    Eval -. Configuration retenue .-> Recherche
    Collecte --> Prom[Prometheus]
    Recherche --> Prom
    API --> Prom
    Prom --> Grafana[Tableau de bord Grafana]
```

| Composant | Responsabilité et échanges |
| --- | --- |
| Collecte | Importe les flux autorisés et les fixtures de démonstration. Normalise les métadonnées et inscrit les articles, événements, rattachements et annotations importées dans le catalogue. Utilise une clé d’origine stable pour rendre l’import rejouable. |
| Recherche | Lit les événements publiés, classe les candidats pour une requête et retourne leurs identifiants et scores à l’API. Utilise un index dérivé reconstruisible si la méthode retenue en a besoin. |
| API de consultation | Lit le catalogue pour servir le fil et les fiches. Appelle le moteur de recherche avec un délai maximal. Le fil et les fiches restent consultables si le moteur de recherche tombe. |
| Interface web | Affiche le fil, les résultats de recherche et la comparaison des sources. |

Contrats proposés pour l’API publique.

| Route | Comportement |
| --- | --- |
| `GET /events` | Liste paginée des événements publiés. |
| `GET /events/{id}` | Fiche, couvertures, attributions et lacunes. Renvoie `404` si l’événement est absent. |
| `GET /search?q=…` | Candidats pertinents du corpus, liste vide en l’absence de correspondance et état distinct si la recherche est indisponible. |

## 5. Cycle des données et modèle

1. **Collecter.** Importer les titres, liens, dates et extraits permis par la source. Enregistrer le type de contenu exploitable, la langue, le média et le pays de rattachement connu. Conserver la date de collecte et l’origine d’import.
2. **Normaliser.** Traiter les URLs répétées et signaler les reprises identifiables d’une même dépêche. Une URL d’origine reste consultable même si plusieurs publications reprennent le même contenu.
3. **Rattacher à un événement.** Pour les dossiers initiaux, valider les rattachements manuellement. Pour l’automatisation progressive, proposer des candidats d’après la proximité des titres, des lieux, des acteurs et des dates. Les cas incertains restent en attente de validation.
4. **Publier la fiche.** Importer les angles relus, attribués et associés à des passages ou aux métadonnées disponibles. Mettre à jour la fiche et sa date d’actualisation. Si une source devient indisponible, conserver le dernier catalogue valide avec l’indication de fraîcheur.
5. **Évaluer et réviser.** Tester les nouvelles règles de recherche sur un jeu réservé, comparer les résultats et reconstruire l’index si la configuration évolue.

| Entité | Données essentielles |
| --- | --- |
| Média ou organisme | Nom, type de source, domaine et pays de rattachement connu. |
| Article ou déclaration | Source, URL, titre, date de publication, date de collecte, langue, type de contenu disponible et groupe de reprise éventuel. |
| Événement | Titre, date ou période, lieu, acteurs concernés et statut de publication. |
| Couverture | Lien entre un événement et une publication, angle décrit, nature du passage utilisé et statut de validation. |
| Élément comparé | Énoncé, références aux couvertures, attribution et état de comparaison, par exemple rapporté en commun ou versions divergentes. |

## 6. MLOps et observabilité

| Outil | Usage prévu | Preuve attendue en démonstration |
| --- | --- | --- |
| DVC | Versionner les données autorisées et les annotations de rattachement et de pertinence. Fixer la version du corpus pour chaque évaluation. | Restaurer un instantané et retrouver les jeux d’évaluation attendus. |
| MLflow | Comparer une recherche lexicale et une recherche par embeddings multilingues. Journaliser la version du corpus, les paramètres, la version du code, les métriques et des exemples d’erreurs. | Afficher deux exécutions comparables sur le même jeu réservé et justifier la méthode proposée. |
| Grafana | Visualiser les métriques collectées par Prometheus, dont la latence p95, le taux d’erreur de l’API, la dernière collecte réussie et le taux de recherches sans résultat. | Montrer le tableau de bord pendant une requête et lors d’un échec de collecte simulé. |
| Docker et microservices | Démarrer la pile locale avec Docker Compose et fournir un corpus de démonstration reproductible. | Ouvrir le fil, retrouver un événement par phrase et consulter sa fiche à partir de la pile locale. |

Pour la recherche, constituer des paires requête–événement annotées, avec des titres, des paraphrases et des requêtes hors corpus. Séparer les événements de réglage et de test pour éviter les doublons entre les jeux, tout en gardant les événements de test dans le catalogue consulté lors de l’évaluation. Mesurer le rappel à trois résultats (`Recall@3`) et le taux de faux résultats sur les requêtes hors corpus. Retenir le seuil de correspondance sur le jeu de réglage. Pour le rapprochement des articles, vérifier à part les rattachements erronés entre événements proches. Les mesures initiales guideront les seuils d’acceptation.

## 7. Critères de réussite et hypothèses

| Hypothèse à valider | Essai proposé |
| --- | --- |
| Les lecteurs comprennent la différence entre un média, une déclaration officielle et un élément rapporté en commun. | Faire tester une fiche par quelques lecteurs et leur demander d’identifier qui dit quoi en ouvrant la source correspondante. |
| Le corpus permet une comparaison substantielle et des articles suffisamment distincts sont accessibles. | Préparer au moins un dossier international avec les deux pays concernés et un média tiers, puis un dossier de fait divers. Vérifier les extraits, les liens et les reprises. |
| Une phrase entendue à la télévision suffit parfois à retrouver l’événement. | Tester des paraphrases, des requêtes ambiguës et des requêtes hors corpus. Vérifier que les dates et les lieux permettent de choisir entre événements similaires. |
| Les lacunes du corpus sont compréhensibles. | Retirer un groupe de sources d’un dossier de test et vérifier que la fiche affiche ce manque sans inférer une position. |

La démonstration est réussie si les deux entrées mènent à la même fiche pour un cas de référence, si chaque angle affiché renvoie à sa source et si les états ambigu, sans résultat et couverture absente sont visibles dans les cas prévus. Les preuves techniques attendues figurent dans la section précédente.

## 8. Ordre de réalisation et décisions ouvertes

1. Choisir les événements de démonstration, les langues et le panel de médias. Vérifier quels contenus sont accessibles et utilisables.
2. Préparer le petit corpus annoté et valider le fil, la fiche et l’attribution des angles sur des données fixes.
3. Mettre en place la collecte rejouable, la recherche et les échanges entre services. Comparer les méthodes avec DVC et MLflow.
4. Répéter le parcours complet sous Docker Compose, observer les services dans Grafana et tester les cas d’échec.

Avant l’implémentation, valider le public initial, les langues à prendre en charge, la taille du panel et la durée de conservation des articles. Le niveau d’automatisation attendu à la soutenance et les métriques éventuellement imposées par l’enseignant restent à préciser.
