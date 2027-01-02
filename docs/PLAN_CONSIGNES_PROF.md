# FakeNews — Plan de conception pour les quatre consignes du professeur

Au 1er janvier 2027, les phases A, B et C sont vérifiées localement. Le parcours de la phase D fonctionne sur lot enregistré. La collecte ciblée NewsAPI reste à confirmer en direct. L’étape 15 reste reportée.

## 1. Comparer les médias à une déclaration officielle

En haut de la fiche, afficher le titre, la date et le contexte en deux phrases. Présenter ensuite la déclaration de référence avec le pays, l’organisme ou la personne qui s’exprime, la date, le lien et la nature du texte (citation ou paraphrase). Si plusieurs autorités se prononcent, proposer un sélecteur par déclaration. Une position ministérielle ne représente pas nécessairement la population.

Sur Reko Diq, les accusations des autorités pakistanaises et le démenti du ministère indien constituent deux références distinctes. Les attributions existent dans `data/demo/events.json`. Avant de proposer une comparaison, vérifier le document officiel ou signaler explicitement que la déclaration a été rapportée par un média. Sans référence vérifiable, afficher « Position officielle non documentée » et conserver les articles.

### Maquette de la fiche

Exemple fictif pour huit médias, sans lien avec les données de Reko Diq.

```text
Déclaration étudiée   [ Pays A — ministère des Transports ▾ ]
Le ministère attribue la fermeture du port à la tempête.
Communiqué du 12 mai — Consulter le document original

Comment les 8 médias étudiés traitent-ils cette explication ?
Soutiennent             ███   3
Contestent              ██    2
Rapportent sans avis    ██    2
Position indéterminée   █     1

                         Voir les 8 médias ↓
-----------------------------------------------------------
Nom du média — Pays — Revue — Analyse — Date
Position, justification et niveau de lecture
Auteur ou agence — Lire la publication originale
```

Choisir des barres horizontales avec une échelle commune. Le lecteur compare les effectifs à partir du même axe. Chaque barre filtre les cartes situées plus bas. Prévoir un bouton « Tout afficher », des libellés lisibles sans couleur et une navigation au clavier.

### Règles de comptage

- Annoter chaque article par rapport à une déclaration précise. Enregistrer la justification et la personne qui valide. Citer une accusation ou son démenti ne suffit pas à classer le média pour ou contre.
- Compter chaque média une fois par déclaration. Si ses articles expriment des avis incompatibles, le classer en position indéterminée et expliquer la divergence. Garder les articles individuels consultables.
- Un titre ambigu ou un extrait insuffisant reste indéterminé. Ne jamais déduire la position du pays du média. Une tribune signée exprime l’avis de son auteur. L’indiquer sans l’attribuer à la rédaction.
- Signaler les reprises d’agence. Le graphique dénombre les médias représentés dans la sélection. Il ne mesure ni les confirmations indépendantes ni l’opinion publique. Si aucun média n’est analysé, afficher un état vide.

**Contrôle réalisé.** Sur Reko Diq, deux médias rapportent chaque déclaration sans avis et deux restent indéterminés. Changer de référence change les cartes associées à chaque barre. Les tests couvrent les articles divergents d’un même média, la reprise d’agence et la fiche sans déclaration. La publication d’une tribune fictive puis le retrait de la comparaison ont été vérifiés sur base isolée. Les sept références de démonstration sont des paraphrases rapportées par des médias.

## 2. Diversifier les publications

Interprétation retenue pour « reviews » : revues, analyses, éditoriaux et tribunes. Les avis anonymes de particuliers sont hors du périmètre proposé.

Séparer le type de média (chaîne, journal, revue, site indépendant, agence) du genre de la publication (actualité, analyse, éditorial, tribune, vérification). Une revue peut publier plusieurs genres. Prévoir une valeur inconnue.

1. Utiliser d’abord [NewsAPI Everything](https://newsapi.org/docs/endpoints/everything) avec une liste de domaines sélectionnés. Mesurer la couverture des revues et des sites indépendants sur deux événements. Conserver Global Voices.
2. Si les analyses manquent, tester [The Guardian Open Platform](https://open-platform.theguardian.com/documentation/search) par rubrique et étiquette, sous réserve d’accès et de quota. Ce second connecteur reste à tester.
3. Conserver titre, lien, auteur, date, langue et crédit. Vérifier le genre et l’origine dans l’administration. Dédupliquer les URL et identifier les reprises avant publication.

**Contrôle sur Minab.** En base isolée, la rédaction a ajouté à CBS News et à [l’analyse de Tess McClure](https://www.theguardian.com/global-development/2026/mar/10/iran-minab-school-bombing-shajareh-tayyebeh-primary-what-evidence-us-responsible) deux publications vérifiées sur leurs sites. [New Lines Magazine](https://newlinesmag.com/running-notes/investigation-debunks-claims-irgc-bombed-iranian-school/) publie l’analyse de Nilo Tabrizy. [Bellingcat](https://www.bellingcat.com/news/2026/03/27/new-videos-reveal-more-details-about-iran-girls-school-strike/) crédite son équipe Conflict and Human Rights Team. Les pays reprennent les adresses de [New Lines à Washington](https://newlinesmag.com/write-to-new-lines/) et de [Bellingcat à Amsterdam](https://www.bellingcat.com/contact).

**Mesure hors ligne.** Parmi les 99 URL NewsAPI déjà enregistrées, les domaines sélectionnés repèrent 7 articles de revues, 5 de chaînes et 1 de site indépendant. Les 86 autres restent à qualifier. Le tableau compte les URL distinctes par mots du titre anglais, sans distinction de casse. Un titre est une piste à vérifier.

| Sélection dans les titres | URL | Revues | Sites indépendants | Chaînes | Hors sélection |
|---|---:|---:|---:|---:|---:|
| Cuba et strike ou attack | 16 | 5 | 1 | 1 | 9 |
| Ukraine ou Russia, avec prisoner ou exchange | 2 | 0 | 0 | 0 | 2 |

Une sélection stricte aurait écarté les deux pistes du second sujet. Le DAG conserve donc deux passages généralistes sur quatre. Le dernier appel général a échoué sur le DNS de Docker. Le filtre par domaine a été simulé et la protection du créneau vérifiée. Le connecteur Guardian reste conditionnel et n’a pas été activé.

## 3. Filtrer par catégorie

La phase A remplace le classement par préfixe dans le navigateur. La colonne `events.category` porte la catégorie et les deux services filtrent en SQL. La correction depuis l’administration relève de la phase B.

- Enregistrer une catégorie principale par événement. Reprendre les quatre rubriques actuelles, conflits et tensions, catastrophes, accidents et incendies. Migrer les anciennes fiches, puis laisser l’administrateur corriger la suggestion avant publication.
- Ajouter un paramètre facultatif `category` à `GET /events` et `GET /search`. Appliquer le filtre SQL avant la pagination du fil et avant la limite des dix résultats du moteur de recherche.
- Conserver la catégorie dans l’URL, la recherche et le retour au fil. Repartir de la première page au changement de filtre. Prévoir « Toutes les catégories » et un message si aucun résultat ne correspond.

**Contrôle réalisé.** Deux tables temporaires de 101 fiches isolent les essais. L’unique incendie placé en dernier apparaît en premier après filtrage du fil et de la recherche.

## 4. Valider les événements dans une administration privée

Les groupes de `news_groups` sont recalculés. Une file durable doit conserver la décision de l’administrateur même si le groupe change ou disparaît. Le dépôt dispose déjà de contrôles d’import et de publication en ligne de commande.

```mermaid
flowchart TD
    A[API et RSS] --> B[Airflow et validation Pandera]
    B --> C[Regroupement provisoire]
    C --> D[File privée des dossiers à relire]
    D --> E[Administrateur authentifié]
    E --> F[Corriger, fusionner ou séparer]
    F --> D
    E --> G[Refuser avec motif]
    E --> H[Valider la publication]
    H --> I[Transaction PostgreSQL]
    I --> J[Fil, recherche et fiche publique]
```

**Réception.** Proposer une boîte de réception dans `/admin` avec compteur, date de collecte, catégorie suggérée, nombre de médias et état. Aucun envoi de courriel requis. Conserver les URL déjà examinées et rattacher les nouvelles pistes à une révision sans écraser une décision.

**Relecture.** Montrer les liens côte à côte, les doublons possibles et un aperçu de la fiche. Permettre de modifier le titre, le résumé, les sources, la catégorie, les déclarations et les positions. Offrir les actions enregistrer un brouillon, refuser, publier et retirer.

**Accès.** Protéger la page et toutes les routes d’administration côté serveur. Prévoir un compte local, un mot de passe haché, une session expirante, une protection contre les requêtes intersites et un historique des décisions. Ne placer aucun secret dans le JavaScript.

**Publication.** Réutiliser les validations Python. Écrire la fiche et ses relations en une transaction après accord. Les fiches actuelles restent accessibles. Soumettre les nouvelles couvertures automatiques à validation avant leur affichage et empêcher les imports de démonstration de contourner cette règle en exploitation.

**Contrôle réalisé localement.** Un visiteur ne peut ni ouvrir un brouillon par son URL ni valider un article. Une publication apparaît une seule fois dans le fil et la recherche. Un refus survit au prochain passage Airflow. Deux clics de validation ou une erreur SQL ne créent aucune fiche partielle.

## Ordre de réalisation proposé

| Lot | Travail | Démonstration attendue |
|---|---|---|
| A | Modèle de données, migration, catégories et filtres | Retrouver les anciennes fiches et filtrer le fil et la recherche |
| B | Administration, réception des groupes et publication | Suivre un dossier privé jusqu’à sa publication, puis le retirer |
| C | Déclarations, annotations et graphique | Comparer deux déclarations et retrouver les articles derrière chaque barre |
| D | Diversification des sources et essai complet | Collecter plusieurs types de médias, valider puis consulter une fiche |

Conserver Docker Compose, FastAPI, PostgreSQL et Airflow. Aucun nouveau microservice ni modèle ML n’est requis pour ce parcours. Le premier test de bout en bout utilisera des données fictives, puis un dossier réel dont les références auront été vérifiées.
