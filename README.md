# BankCore : apprendre l'architecture logicielle en Python avec un système bancaire

[![Tests](https://github.com/angeawalabj/bankcore/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/angeawalabj/bankcore/actions/workflows/tests.yml)

**BankCore est un projet open source qui explique l'architecture logicielle par la pratique : 30 étapes, un seul système bancaire en Python, des design patterns aux microservices.** Chaque étape part d'un problème concret, présente une solution et la vérifie par des tests.

> *Learn software architecture in Python by building a banking system: design patterns, SOLID, Clean and Hexagonal Architecture, CQRS, Event Sourcing, Saga and microservices. Documentation in French.*

**Sommaire :** [Le projet](#le-projet) · [Pourquoi l'architecture compte](#pourquoi-larchitecture-compte) · [L'approche](#lapproche) · [Pour qui](#pour-qui) · [Utiliser BankCore](#utiliser-bankcore) · [Contenu](#contenu-les-30-étapes) · [Structure du code](#structure-du-code) · [Limites](#limites-connues)

## Le projet

BankCore simule le cœur d'une banque : ouvrir un compte, déposer, retirer, virer de l'argent, calculer des frais, verser des intérêts, détecter des opérations suspectes.

Le domaine bancaire est un bon terrain d'apprentissage. Ses règles sont faciles à comprendre, et les erreurs y ont des conséquences visibles : un virement débité mais jamais crédité, c'est de l'argent perdu.

Le code applicatif n'utilise que la bibliothèque standard de Python. Aucun framework ne cache les mécanismes : tout peut être lu.

## Pourquoi l'architecture compte

Un petit programme fonctionne très bien sans architecture. Les difficultés arrivent quand il grandit :

| Sans architecture | Ce que l'architecture apporte |
|---|---|
| Ajouter un type de compte oblige à modifier du code partout | On ajoute une classe, le reste ne bouge pas |
| Changer de base de données touche les règles métier | Les règles métier ignorent où sont stockées les données |
| Tester un virement demande tout le système | Chaque partie se teste seule |
| La panne d'un service bloque les autres | La panne reste isolée |

L'architecture a aussi un coût : plus de fichiers et plus d'indirection. Tout l'enjeu est de savoir **quand** un pattern vaut ce coût, et pas seulement comment l'écrire. Cette idée est développée dans [le manifeste du projet](docs/MANIFESTE.md).

## L'approche

- **Un seul projet, qui grandit.** Les patterns ne sont pas montrés dans des exemples séparés : ils s'ajoutent au même système.
- **Le problème avant la solution.** Chaque étape explique ce qui coince, puis compare les solutions possibles.
- **Du code et des tests.** Chaque concept technique est implémenté et testé.
- **Des décisions expliquées.** Les choix importants et leurs compromis sont consignés dans des [Architecture Decision Records](docs/adr/README.md).

Les 30 « jours » sont un découpage pédagogique, pas un calendrier : avancez à votre rythme.

## Pour qui

| Vous êtes | Commencez par |
|---|---|
| **Étudiant ou développeur débutant**, à l'aise avec les classes Python | [Jour 1 : Singleton](docs/jour-01/README.md), puis dans l'ordre |
| **Développeur** qui veut progresser en architecture | [Jour 11 : architecture en couches](docs/jour-11/README.md) |
| **Formateur** qui cherche des exemples | La [liste des 30 étapes](#contenu-les-30-étapes) |
| **Recruteur ou relecteur** technique | Les [cas d'usage](src/bankcore/application/use_cases.py) et les [décisions](docs/adr/README.md) |

BankCore est un support d'apprentissage. Il ne doit pas gérer de l'argent réel.

## Utiliser BankCore

### Installer et lancer les tests

Il faut Python 3.12 ou plus récent.

```bash
git clone https://github.com/angeawalabj/bankcore.git
cd bankcore
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=src python -m pytest tests/
```

GitHub lance ces mêmes tests à chaque modification proposée.

### Faire un premier virement

Enregistrez ce code dans `exemple.py`, à la racine du projet :

```python
from bankcore.application.commands import CreateAccountCommand, TransferCommand
from bankcore.application.use_cases import BankApplicationService
from bankcore.container import BankContainer

bank = BankApplicationService(BankContainer())

alice = bank.create_account(CreateAccountCommand("Alice", "current", 1000.0, "demo"))
bob = bank.create_account(CreateAccountCommand("Bob", "savings", 200.0, "demo"))

result = bank.transfer(TransferCommand(
    from_account_id=alice.data["account_id"],
    to_account_id=bob.data["account_id"],
    amount=150.0,
    initiated_by="demo",
))

print(result.data["from_balance_after"])  # 850.0
print(result.data["to_balance_after"])    # 350.0
```

```bash
PYTHONPATH=src python exemple.py
```

### Lancer les microservices avec Docker

```bash
cd docker
docker compose up --build account-service transaction-service
```

Les comptes sont gardés dans un volume. Pour tout effacer : `docker compose down -v`.

Puis, dans un autre terminal :

```bash
curl http://localhost:8001/health
curl -X POST http://localhost:8001/accounts \
  -H "Content-Type: application/json" \
  -d '{"owner_name": "Alice", "account_type": "current", "initial_deposit": 1000}'
```

### Étudier une étape

1. Lisez le problème et la solution dans `docs/jour-XX/README.md`.
2. Ouvrez le fichier source indiqué.
3. Lisez les tests correspondants dans `tests/`.
4. Modifiez le code et observez quels tests échouent.

## Contenu : les 30 étapes

### Design patterns
- [Jour 1 : Singleton](docs/jour-01/README.md), une configuration partagée
- [Jour 2 : Factory](docs/jour-02/README.md), créer les types de comptes
- [Jour 3 : Observer](docs/jour-03/README.md), alerter sans coupler
- [Jour 4 : Strategy](docs/jour-04/README.md), changer le calcul des frais
- [Jour 5 : Decorator](docs/jour-05/README.md), composer le traitement d'une transaction

Pour situer ces cinq patterns parmi tous les autres : [la carte des design patterns](docs/design-patterns.md).

### Principes SOLID
- [Jour 6 : Single Responsibility](docs/jour-06/README.md)
- [Jour 7 : Open/Closed](docs/jour-07/README.md)
- [Jour 8 : Liskov Substitution](docs/jour-08/README.md)
- [Jour 9 : Interface Segregation](docs/jour-09/README.md)
- [Jour 10 : Dependency Inversion](docs/jour-10/README.md)

### Architecture et données
- [Jour 11 : architecture en couches](docs/jour-11/README.md)
- [Jour 12 : Clean Architecture](docs/jour-12/README.md)
- [Jour 13 : modélisation de base de données](docs/jour-13/README.md)
- [Jour 14 : Repository et Unit of Work](docs/jour-14/README.md)
- [Jour 15 : architecture hexagonale](docs/jour-15/README.md)

Pour situer ces architectures parmi toutes les autres : [la carte des architectures](docs/architectures.md).

### Microservices et exploitation
- [Jour 16 : microservices](docs/jour-16/README.md)
- [Jour 17 : cache](docs/jour-17/README.md)
- [Jour 18 : file de messages](docs/jour-18/README.md)
- [Jour 19 : Docker](docs/jour-19/README.md)
- [Jour 20 : monitoring et tracing](docs/jour-20/README.md)

### Patterns avancés
- [Jour 21 : Event Sourcing](docs/jour-21/README.md)
- [Jour 22 : CQRS](docs/jour-22/README.md)
- [Jour 23 : Saga](docs/jour-23/README.md)
- [Jour 24 : Circuit Breaker](docs/jour-24/README.md)
- [Jour 25 : Bulkhead et Retry](docs/jour-25/README.md)
- [Jour 26 : journal d'audit immuable](docs/jour-26/README.md)
- [Jour 27 : contrôle d'accès par rôles (RBAC)](docs/jour-27/README.md)
- [Jour 28 : gestion des secrets](docs/jour-28/README.md)

### Documenter une architecture
- [Jour 29 : Architecture Decision Records](docs/jour-29/README.md)
- [Jour 30 : diagrammes C4 et rétrospective](docs/jour-30/README.md)

## Structure du code

```text
bankcore/
├── src/bankcore/
│   ├── *.py              Comptes, frais, alertes, configuration (jours 1 à 10)
│   ├── domain/           Objets métier et événements
│   ├── application/      Cas d'usage, ports, CQRS, saga, RBAC
│   ├── infrastructure/   SQLite, cache, messages, résilience, audit, secrets
│   ├── presentation/     Gestionnaire d'API et tâches planifiées
│   └── services/         Services de comptes et de transactions
├── tests/                Tests automatisés
├── docs/                 Les 30 étapes, les ADR et le manifeste
└── docker/               Conteneurs des deux services
```

Pour comprendre l'ensemble, suivez un virement à partir de `TransferUseCase`, dans [use_cases.py](src/bankcore/application/use_cases.py).

## Limites connues

- Dans Docker, les comptes sont conservés dans SQLite. L'historique du service des virements reste en mémoire et se perd au redémarrage.
- Le cache, la file de messages, la saga, CQRS, RBAC, l'audit, les nouveaux essais et la cloison (Bulkhead) sont implémentés et testés, mais pas encore branchés sur ces services. Le disjoncteur, lui, l'est.
- Personne n'est authentifié, chaque serveur traite un client à la fois, et les montants sont des nombres à virgule flottante.
- Redis et RabbitMQ figurent dans Docker Compose à titre d'illustration : le code ne s'y connecte pas.

Chaque étape a sa section « Ce qu'il reste à améliorer », et le [jour 30](docs/jour-30/README.md) en fait le bilan.

## Licence

BankCore est distribué sous [licence MIT](LICENSE) : vous pouvez le réutiliser, le modifier et le partager, à condition de conserver la mention de copyright.
