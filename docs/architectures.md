# La carte des architectures logicielles

Cette page sert de repère, comme la [carte des design patterns](design-patterns.md).
Inutile de tout retenir : revenez-y quand un nom vous est inconnu.

Un pattern règle un problème entre quelques objets. Une architecture organise
**l'ensemble**. Toutes partent de la même question :

> **Comment découper le système pour pouvoir en changer une partie sans casser le reste ?**

Il n'existe pas de liste officielle, comme les 23 patterns du livre de 1994. Et surtout,
ces architectures ne sont pas toutes en concurrence : elles répondent à **quatre questions
différentes**. Une application réelle en combine plusieurs.

## 1. Comment ranger le code dans un programme ?

| Architecture | Sa question | Dans BankCore |
|---|---|---|
| **En couches** | Quel est le rôle de ce code ? | [Jour 11](jour-11/README.md) |
| **Clean Architecture** | Qui a le droit de connaître qui ? | [Jour 12](jour-12/README.md) |
| **Hexagonale** (ports et adapters) | Par où entre-t-on, par où sort-on ? | [Jour 15](jour-15/README.md) |
| **En oignon** | Comment garder le métier au centre ? | Très proche de la Clean Architecture |
| **MVC** | Comment séparer un écran, ses données et les actions de l'utilisateur ? | Non abordé : BankCore n'a pas d'écran |
| **Tranches verticales** | Et si l'on rangeait par fonctionnalité plutôt que par rôle technique ? | Non abordé |
| **Micro-noyau** (plugins) | Comment laisser d'autres personnes ajouter des fonctions ? | L'idée est au [jour 7](jour-07/README.md), à petite échelle |
| **Pipeline** | Comment faire passer une donnée par une suite d'étapes ? | Non abordé |

Les trois premières se ressemblent, et les noms « Clean », « hexagonale » et « en oignon »
désignent presque la même idée : protéger les règles du métier.

## 2. En combien de programmes le découper ?

| Architecture | Sa question | Dans BankCore |
|---|---|---|
| **Monolithe** | Et si tout restait ensemble ? | Jours 1 à 15 |
| **Monolithe modulaire** | Comment séparer les équipes sans séparer les programmes ? | Présenté au [jour 16](jour-16/README.md) |
| **Microservices** | Comment livrer une partie sans arrêter les autres ? | [Jour 16](jour-16/README.md) |
| **Orientée services** (SOA) | Comment partager de gros services dans toute une entreprise ? | Non abordé |
| **Serverless** | Et si l'on ne gérait plus aucun serveur ? | Non abordé |

« Monolithe » n'est pas une insulte. C'est le meilleur point de départ pour la plupart des
projets.

## 3. Comment les morceaux se parlent-ils ?

| Architecture | Sa question | Dans BankCore |
|---|---|---|
| **Client-serveur** | Comment demander quelque chose et attendre la réponse ? | [Jour 16](jour-16/README.md), puis [jour 19](jour-19/README.md) |
| **Orientée événements** | Comment annoncer un fait sans attendre personne ? | [Jour 3](jour-03/README.md) en petit, [jour 18](jour-18/README.md) en grand |
| **Pair à pair** | Comment se passer d'un serveur central ? | Non abordé |

## 4. Comment garder et relire l'information ?

| Approche | Sa question | Dans BankCore |
|---|---|---|
| **Une base partagée** | Et si tout le monde lisait la même base ? | Ses limites sont montrées au [jour 16](jour-16/README.md) |
| **Une base par service** | Comment rester maître de ses données ? | [Jour 16](jour-16/README.md) |
| **CQRS** | Et si lire et écrire suivaient deux chemins ? | [Jour 22](jour-22/README.md) |
| **Event Sourcing** | Et si l'on gardait l'histoire plutôt que le résultat ? | [Jour 21](jour-21/README.md) |

CQRS et Event Sourcing sont souvent rangés parmi les patterns. La frontière est floue :
ils ne concernent qu'une partie du système, mais ils la transforment en profondeur.

## Elles se combinent

Pour décrire une application, on donne une réponse à chaque question. Voici deux exemples
fictifs :

| | Une boutique en ligne qui débute | Une grande banque |
|---|---|---|
| Le code | En couches | Hexagonale |
| Les programmes | Un monolithe | Des microservices |
| Les échanges | Client-serveur | Client-serveur et événements |
| Les données | Une seule base | Une base par service, Event Sourcing pour les comptes |

La colonne de droite n'est pas « mieux » que celle de gauche. Elle coûte beaucoup plus cher,
et ne se justifie que si l'on a les problèmes qu'elle résout.

## Ce qui n'est pas une architecture

- **SOLID** est un ensemble de [principes](jour-06/README.md) pour juger un découpage.
- **Le DDD** (*Domain-Driven Design*) est une façon d'étudier un métier et d'en tirer un
  vocabulaire commun. Il aide à trouver où couper, puis se marie avec plusieurs
  architectures.
- **Docker, Redis ou un framework web** sont des outils. En changer ne devrait pas changer
  le plan.

## Avant d'en choisir une

1. **Qu'est-ce qui me fait souffrir aujourd'hui ?** Une architecture résout un problème.
   Sans problème, elle n'est qu'un coût.
2. **Quelle est la solution la plus simple qui le règle ?** On ajoute facilement une
   séparation, on en retire rarement une.
3. **Qui va l'entretenir ?** Un plan prévu pour cinquante développeurs peut étouffer une
   équipe de trois.

[← Accueil](../README.md)
