# La carte des design patterns

Cette page sert de repère. Inutile de l'apprendre par cœur : revenez-y quand un
problème vous semble familier.

Tous les patterns partent de la même question :

> **Qu'est-ce qui risque de changer, et comment éviter que ce changement se
> répande partout ?**

Le livre *Design Patterns*, paru en 1994, en décrit 23, rangés en trois familles.
La dernière colonne indique où les trouver dans BankCore.

## Créer des objets

*La question de la famille : comment fabriquer un objet sans lier tout le
programme à la façon dont il est fabriqué ?*

| Pattern | La question à laquelle il répond | Dans BankCore |
|---|---|---|
| **Singleton** | Comment n'avoir qu'un seul exemplaire ? | [Jour 1](jour-01/README.md) |
| **Factory Method** | Comment laisser chaque sous-classe choisir l'objet à créer ? | [Jour 2](jour-02/README.md), dans une version plus simple |
| **Abstract Factory** | Comment créer plusieurs objets qui vont ensemble ? | Non abordé |
| **Builder** | Comment construire pas à pas un objet compliqué ? | Non abordé |
| **Prototype** | Comment créer un objet en copiant un modèle ? | Non abordé |

`EventBuilder` porte le mot *Builder*, mais ce n'est pas le pattern du même nom :
il crée chaque événement en une seule fois.

## Assembler des objets

*La question de la famille : comment faire travailler des objets ensemble sans
les souder l'un à l'autre ?*

| Pattern | La question à laquelle il répond | Dans BankCore |
|---|---|---|
| **Decorator** | Comment ajouter un comportement autour d'un objet ? | [Jour 5](jour-05/README.md) |
| **Adapter** | Comment brancher deux éléments qui ne parlent pas la même langue ? | [Jour 12](jour-12/README.md), puis [jour 15](jour-15/README.md) |
| **Facade** | Comment offrir une entrée simple à un système compliqué ? | `BankApplicationService`, [jour 11](jour-11/README.md) |
| **Composite** | Comment traiter un groupe comme un seul élément ? | Les critères de recherche combinés, [jour 14](jour-14/README.md) |
| **Proxy** | Comment contrôler l'accès à un objet à sa place ? | `CachingServiceClient`, [jour 17](jour-17/README.md) |
| **Bridge** | Comment faire évoluer deux aspects d'un objet séparément ? | Non abordé |
| **Flyweight** | Comment partager des données entre des milliers d'objets ? | Non abordé |

## Faire communiquer des objets

*La question de la famille : qui fait quoi, et qui prévient qui ?*

| Pattern | La question à laquelle il répond | Dans BankCore |
|---|---|---|
| **Observer** | Comment prévenir sans connaître ceux qui écoutent ? | [Jour 3](jour-03/README.md) |
| **Strategy** | Comment remplacer une façon de faire par une autre ? | [Jour 4](jour-04/README.md) |
| **Command** | Comment transformer une demande en objet ? | Les étapes de la Saga, qui savent aussi s'annuler, [jour 23](jour-23/README.md) |
| **State** | Comment changer de comportement selon son état ? | L'idée est présente au [jour 24](jour-24/README.md), sans une classe par état |
| **Chain of Responsibility** | Comment faire passer une demande de main en main ? | Non abordé, mais proche des couches du jour 5 |
| **Iterator** | Comment parcourir une collection sans connaître son contenu ? | Déjà dans Python : c'est la boucle `for` |
| **Template Method** | Comment fixer les étapes et laisser varier les détails ? | Non abordé |
| **Mediator** | Comment éviter que tout le monde parle à tout le monde ? | Non abordé |
| **Memento** | Comment revenir à un état précédent ? | Non abordé |
| **Visitor** | Comment ajouter une opération à des classes sans les modifier ? | Non abordé |
| **Interpreter** | Comment comprendre un petit langage ? | Non abordé |

## Les patterns venus plus tard

Les 23 premiers organisent des objets dans **un** programme. D'autres ont été
décrits ensuite, pour organiser une application entière ou plusieurs services.
Ils occupent la seconde moitié du parcours :

| Pattern | La question à laquelle il répond | Jour |
|---|---|---|
| **Repository** | Comment retrouver des données sans savoir où elles sont ? | [14](jour-14/README.md) |
| **Unit of Work** | Comment enregistrer plusieurs changements, ou aucun ? | [14](jour-14/README.md) |
| **Specification** | Comment combiner des critères de recherche ? | [14](jour-14/README.md) |
| **Ports et adaptateurs** | Comment protéger le métier de la technique ? | [15](jour-15/README.md) |
| **Outbox** | Comment envoyer un message seulement si l'enregistrement a réussi ? | [18](jour-18/README.md) |
| **Event Sourcing** | Comment savoir par quelles étapes on est arrivé là ? | [21](jour-21/README.md) |
| **CQRS** | Comment lire et écrire de deux façons différentes ? | [22](jour-22/README.md) |
| **Saga** | Comment annuler une opération répartie sur plusieurs services ? | [23](jour-23/README.md) |
| **Circuit Breaker** | Comment cesser d'appeler un service en panne ? | [24](jour-24/README.md) |
| **Bulkhead et Retry** | Comment limiter une panne, et réessayer au bon moment ? | [25](jour-25/README.md) |

## Patterns et principes

Un **pattern** est une solution. Un **principe** aide à juger si une solution est
bonne. Les principes SOLID, étudiés à partir du [jour 6](jour-06/README.md),
expliquent pourquoi ces patterns fonctionnent.

Une **architecture**, enfin, organise l'ensemble du système. Elles ont leur propre
page : la [carte des architectures](architectures.md).

## Avant d'en utiliser un

1. **Quel changement ai-je déjà vu arriver ?** S'il est seulement imaginaire,
   attendez.
2. **Une fonction ou un dictionnaire suffirait-il ?** En Python, c'est souvent le
   cas.
3. **Mon code sera-t-il plus facile à expliquer ?** Sinon, le pattern coûte plus
   qu'il ne rapporte.

[← Accueil](../README.md)
