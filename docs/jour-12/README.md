# Jour 12 — La banque change d'archives

*Architecture découverte aujourd'hui : la Clean Architecture.*

## Aucune règle n'a changé

Les classeurs débordent. BankCore range désormais ses dossiers dans une vraie base de
données. C'est un changement de meubles, rien de plus : les règles du virement restent
les mêmes, les écrans aussi.

L'équipe des archives installe la base pendant le week-end. Le lundi, plus aucun
virement ne passe. Et la panne ne vient pas des archives : elle vient du **service des
règles**, auquel personne n'a touché.

---

## Le dossier a changé de forme

Voici la règle du [jour 11](../jour-11/README.md), toujours à sa place dans le domaine :

```python
def virer(source, destination, montant):
    if montant > source["solde"]:
        return False
    source["solde"] -= montant
    destination["solde"] += montant
    return True
```

Et voici les nouvelles archives, avec SQLite, la base de données fournie avec Python :

```python
import sqlite3


def ouvrir_base():
    base = sqlite3.connect(":memory:")
    base.execute("CREATE TABLE comptes (numero TEXT, nom TEXT, solde REAL)")
    base.execute("INSERT INTO comptes VALUES ('A1', 'Alice', 500), ('B1', 'Bob', 200)")
    return base


def lire(base, numero):
    demande = "SELECT * FROM comptes WHERE numero = ?"
    return base.execute(demande, (numero,)).fetchone()


base = ouvrir_base()
print(lire(base, "A1"))  # ('A1', 'Alice', 500.0)

try:
    virer(lire(base, "A1"), lire(base, "B1"), 100)
except TypeError as erreur:
    print(erreur)  # tuple indices must be integers or slices, not str
```

Les anciennes archives rendaient un dictionnaire, la base rend une ligne de valeurs. La
règle cherche `source["solde"]` et ne le trouve plus.

Au jour 11, tout semblait bien rangé, chacun à son étage. Mais la règle avait pris une
habitude : lire les dossiers **dans la forme choisie par les archives**.

---

## On adapte la règle ?

Il est tentant de réparer là où ça casse. Le solde est la troisième valeur, donc :

```python
def solde_suffisant(compte, montant):
    return montant <= compte[2]


print(solde_suffisant(lire(base, "A1"), 100))    # True
print(solde_suffisant(lire(base, "A1"), 8_000))  # False
```

C'est juste, et la banque rouvre. Un mois plus tard, l'équipe des archives réorganise
sa table pour y ajouter les points de fidélité :

```python
base = sqlite3.connect(":memory:")
base.execute("CREATE TABLE comptes (numero TEXT, nom TEXT, points REAL, solde REAL)")
base.execute("INSERT INTO comptes VALUES ('A1', 'Alice', 9000, 500), ('B1', 'Bob', 0, 200)")

print(solde_suffisant(lire(base, "A1"), 8_000))  # True
```

Alice a 500 € et la banque l'autorise à en virer 8 000. La règle compare maintenant le
montant à ses **points de fidélité**. Cette fois, il n'y a même pas de message d'erreur.

Tant que la règle connaît la forme de la table, déplacer une colonne peut changer ce
qui est permis dans la banque.

---

## La banque choisit ses propres mots

Renversons la situation. Ce n'est pas à la base de dire à quoi ressemble un compte,
c'est à la banque :

```python
from dataclasses import dataclass


@dataclass
class Compte:
    numero: str
    nom: str
    solde: float


def virer(source, destination, montant):
    if montant > source.solde:
        return False
    source.solde -= montant
    destination.solde += montant
    return True
```

Il suffit alors que les archives fassent la traduction avant de répondre :

```python
def lire_compte(base, numero):
    demande = "SELECT numero, nom, solde FROM comptes WHERE numero = ?"
    return Compte(*base.execute(demande, (numero,)).fetchone())


alice, bob = lire_compte(base, "A1"), lire_compte(base, "B1")
print(virer(alice, bob, 8_000))  # False
```

C'est la même table, avec ses points de fidélité, et Alice ne peut plus virer que son
argent. Si vous n'avez qu'une base et peu de code, **vous pouvez vous arrêter ici** :
le plus important est déjà protégé.

### Et si l'on change encore d'archives ?

Pour choisir un fournisseur, une entreprise sérieuse rédige un **cahier des charges**.
Elle n'y décrit pas les meubles du fournisseur, elle y écrit ce dont elle a besoin :

```python
from abc import ABC, abstractmethod


class Archives(ABC):
    """Ce que la banque attend de ses archives, quelles qu'elles soient."""

    @abstractmethod
    def lire(self, numero): ...

    @abstractmethod
    def enregistrer(self, compte): ...


class Banque:
    def __init__(self, archives):
        self.archives = archives

    def effectuer_virement(self, de, vers, montant):
        source, destination = self.archives.lire(de), self.archives.lire(vers)
        if not virer(source, destination, montant):
            return False
        self.archives.enregistrer(source)
        self.archives.enregistrer(destination)
        return True
```

Remarquez **qui a écrit** `Archives` : la banque, avec ses mots à elle. Les fournisseurs
s'y conforment ensuite. En voici deux :

```python
class ArchivesSQLite(Archives):
    def __init__(self, base):
        self.base = base

    def lire(self, numero):
        return lire_compte(self.base, numero)

    def enregistrer(self, compte):
        self.base.execute(
            "UPDATE comptes SET solde = ? WHERE numero = ?", (compte.solde, compte.numero)
        )


class ArchivesEnMemoire(Archives):
    def __init__(self, *comptes):
        self.comptes = {compte.numero: compte for compte in comptes}

    def lire(self, numero):
        return self.comptes[numero]

    def enregistrer(self, compte):
        self.comptes[compte.numero] = compte


en_memoire = ArchivesEnMemoire(Compte("A1", "Alice", 500), Compte("B1", "Bob", 200))

for archives in (ArchivesSQLite(base), en_memoire):
    banque = Banque(archives)
    print(banque.effectuer_virement("A1", "B1", 8_000),
          banque.effectuer_virement("A1", "B1", 100),
          archives.lire("B1").solde)
# False True 300.0
# False True 300
```

`Banque` et `virer()` n'ont pas bougé d'une ligne entre les deux. Les archives en
mémoire serviront aux tests, qui n'auront plus besoin d'une base de données.

---

## Vous venez de retourner une flèche

Dans l'immeuble du jour 11, tout reposait sur les archives. Dans le nouveau plan, les
règles sont au centre, et le reste s'organise autour :

```mermaid
graph LR
    ECRANS["Présentation<br/>écrans, bornes"] --> APP["Application<br/>Banque, Archives (cahier des charges)"]
    SQL["Infrastructure<br/>ArchivesSQLite"] --> APP
    APP --> DOM["Domaine<br/>Compte, virer()"]
    SQL --> DOM

    style DOM fill:#d4a017,color:#000
```

Une flèche signifie ici « connaît » : ouvrez le fichier de départ, vous y lirez le nom
de l'arrivée. On dessine souvent ce plan sous forme de cercles, et il n'a qu'une règle :

> **Le centre ne connaît jamais le nom de ce qui l'entoure.**

C'est la **Clean Architecture**. Le cahier des charges s'appelle un **port**, et la
classe qui s'y conforme un **adapter**. Vous aviez déjà l'idée au
[jour 10](../jour-10/README.md), avec l'inversion des dépendances. On l'applique
maintenant au plan de toute l'application.

### Mais la banque appelle toujours les archives !

Oui, et c'est le point qui trouble le plus de monde. Deux choses sont à distinguer :

- **Qui appelle qui ?** Pendant un virement, `Banque` appelle bien `ArchivesSQLite`.
- **Qui connaît qui ?** Dans son code, `Banque` ne parle que d'`Archives`. Le mot
  « SQLite » n'y figure pas.

Vous téléphonez à un plombier sans savoir de quelle marque est sa caisse à outils.
L'appel part de vous, mais vous ne dépendez que de son métier.

| | En couches (jour 11) | Clean Architecture (jour 12) |
|---|---|---|
| L'image | Un immeuble | Des cercles |
| Ce sur quoi tout repose | Les archives | Les règles de la banque |
| Qui fixe la forme d'un compte ? | Souvent la base | Le domaine |
| Changer de base touche... | Les archives, et parfois les règles | Un adapter |

Le premier plan n'est pas mauvais. Le second lui ajoute une exigence.

---

## Couche, decorator, adapter : ne les confondez pas

Au [jour 5](../jour-05/README.md), nous posions des « couches » autour d'un virement :
le journal, la vérification. Au jour 11, nous parlions encore de « couches » pour les
étages de l'immeuble. Le mot est le même, **l'idée est tout à fait différente**.

Le plus simple est de les voir ensemble. Voici un decorator posé sur les archives :

```python
class ArchivesAvecJournal(Archives):
    def __init__(self, archives):
        self.archives = archives

    def lire(self, numero):
        print(f"[journal] lecture de {numero}")
        return self.archives.lire(numero)

    def enregistrer(self, compte):
        print(f"[journal] rangement de {compte.numero}")
        self.archives.enregistrer(compte)


banque = Banque(ArchivesAvecJournal(en_memoire))
print(banque.effectuer_virement("A1", "B1", 50))
# [journal] lecture de A1
# [journal] lecture de B1
# [journal] rangement de A1
# [journal] rangement de B1
# True
```

Retirez le journal : le virement fonctionne toujours, il est seulement plus discret.
Retirez l'étage des archives : il n'y a plus de comptes à lire.

| | Decorator (jour 5) | Couche d'architecture (jour 11) |
|---|---|---|
| L'image | Un manteau | Un étage |
| C'est... | un objet qui en enveloppe un autre | un ensemble de fichiers ayant le même rôle |
| Il sert à | ajouter un comportement | séparer les responsabilités |
| Vu de l'extérieur | la même forme que l'objet enveloppé | un travail différent de celui des voisins |
| Peut-on l'enlever ? | Oui, l'opération reste possible | Non, il manque une partie du travail |
| Peut-on changer l'ordre ? | Oui, en réfléchissant aux effets | Non, l'accueil ne passe pas sous les archives |

Un decorator **habite dans** une couche, comme un manteau dans un appartement. Le
journal ci-dessus se trouve à l'étage des archives.

### Decorator ou adapter ?

Les deux enveloppent quelque chose, d'où une autre confusion fréquente :

- un **decorator** garde la même forme et ajoute quelque chose. C'est un manteau ;
- un **adapter** change la forme pour que deux choses s'emboîtent. C'est l'adaptateur
  de prise que vous emportez en voyage.

`ArchivesAvecJournal` reçoit des `Archives` et se présente comme des `Archives` : c'est
un decorator. `ArchivesSQLite` reçoit une base de données et se présente comme des
`Archives` : c'est un adapter.

### Pattern, principe, architecture

Ces trois mots reviennent depuis douze jours. Ils ne parlent pas de la même échelle :

| Mot | Ce qu'il règle | Dans la banque |
|---|---|---|
| **Pattern** | Un problème précis, entre quelques objets | Singleton, Strategy, Decorator |
| **Principe** | Une façon de juger si un code est bien découpé | Les cinq lettres de SOLID |
| **Architecture** | Le plan d'ensemble : qui va où, qui connaît qui | En couches, Clean Architecture |

Un bon plan de maison ne choisit pas les poignées de porte, et de belles poignées ne
rattrapent pas un mauvais plan.

---

## Dans BankCore

Les cahiers des charges sont réunis dans
[ports.py](../../src/bankcore/application/ports.py). Celui des comptes a plusieurs
adapters. Essayons-en deux avec les mêmes cas d'usage :

```python
from bankcore.application.commands import CreateAccountCommand, DepositCommand
from bankcore.application.use_cases import BankApplicationService
from bankcore.container import BankContainer
from bankcore.infrastructure.persistence.in_memory_repository import InMemoryAccountRepository
from bankcore.infrastructure.persistence.schema import get_connection
from bankcore.infrastructure.persistence.sqlite_repository import SQLiteAccountRepository

for depot in (InMemoryAccountRepository(), SQLiteAccountRepository(get_connection())):
    service = BankApplicationService(BankContainer.build_for_testing(), registry=depot)
    alice = service.create_account(CreateAccountCommand("Alice", "current", 500.0, "demo"))
    numero = alice.data["account_id"]
    service.deposit(DepositCommand(numero, 100.0, "demo"))
    print(type(depot).__name__, service.get_account(numero)["balance"])
# InMemoryAccountRepository 600.0
# SQLiteAccountRepository 600.0
```

### Le centre soigne son vocabulaire

Le domaine possède aussi ses propres mots pour parler d'argent. `Money` associe un
montant à sa devise et refuse les mélanges absurdes :

```python
from bankcore.domain.value_objects import Money

print(Money(100, "EUR") + Money(50, "EUR"))  # 150.00 EUR

try:
    Money(100, "EUR") + Money(50, "USD")
except ValueError as erreur:
    print(erreur)  # Cannot operate on different currencies: EUR vs USD
```

Deux billets de 10 € ont la même valeur et vous acceptez de les échanger. `Money`
fonctionne ainsi : seule compte sa valeur, et elle ne se modifie pas. On appelle cela
un **value object**. Un compte, lui, n'est pas interchangeable : même avec 500 € chacun,
le compte d'Alice n'est pas celui de Bob.

Pour l'instant, `Money` sert surtout aux événements du domaine. La classe `Account`,
née au jour 2, compte encore avec de simples nombres.

### Une flèche dans le mauvais sens

BankCore s'est trompé, lui aussi. Pour compter les virements, les cas d'usage
commençaient par cette ligne :

```text
from bankcore.infrastructure.monitoring.metrics import MetricsRegistry
```

Le bureau des opérations connaissait la marque du compteur accroché au mur. Tout
fonctionnait, et les tests étaient verts. Aujourd'hui, l'application se contente de dire
ce qu'elle veut mesurer, grâce à un port nommé `MetricsPort`, et c'est le
[conteneur](../../src/bankcore/container.py) du jour 10 qui apporte le vrai compteur.

Un test lit maintenant les imports de tous les fichiers du domaine et de l'application.
Si une flèche se retourne vers l'infrastructure ou la présentation, il donne le fichier
et la ligne.

Tout n'est pas parfait pour autant : les fichiers des dix premiers jours, restés à la
racine, échappent à ce contrôle.

---

## Ce que cela coûte

- **Plus de fichiers.** Un port, un adapter et une traduction, là où une requête aurait
  suffi.
- **Des traductions à entretenir.** Ajouter une information à un compte oblige à passer
  aussi par les adapters.
- **Des ports inutiles.** Un cahier des charges pour une chose qui ne changera jamais,
  et qui ne gêne pas les tests, est de la paperasse.

Pour décider, posez-vous cette question :

> **Mes règles auraient-elles encore un sens si l'on changeait la base ou l'écran ?**

Pour une banque, oui : un virement sans argent est refusé depuis bien avant
l'informatique. Ces règles méritent d'être protégées. Pour une application qui affiche
le contenu d'une table et permet de le modifier, il n'y a presque pas de règles, et le
plan du jour 11 conviendra très bien.

---

## À vous de jouer

La banque veut prévenir Bob quand il reçoit de l'argent. Aujourd'hui par SMS, peut-être
par e-mail l'an prochain.

1. Qui doit écrire le cahier des charges, et dans quel cercle le ranger ?
2. Écrivez-le, avec un adapter SMS. `Banque` ne doit jamais contenir le mot « SMS ».

<details>
<summary>Voir une solution</summary>

C'est l'application qui a besoin de prévenir quelqu'un, donc c'est elle qui écrit le
port. L'adapter SMS va dans l'infrastructure.

```python
# --- Application ---
class Messagerie(ABC):
    @abstractmethod
    def prevenir(self, nom, message): ...


class BanqueQuiPrevient(Banque):
    def __init__(self, archives, messagerie):
        super().__init__(archives)
        self.messagerie = messagerie

    def effectuer_virement(self, de, vers, montant):
        if not super().effectuer_virement(de, vers, montant):
            return False
        self.messagerie.prevenir(self.archives.lire(vers).nom, f"+{montant} €")
        return True


# --- Infrastructure ---
class MessagerieSMS(Messagerie):
    def prevenir(self, nom, message):
        print(f"SMS à {nom} : {message}")


archives = ArchivesEnMemoire(Compte("A1", "Alice", 500), Compte("B1", "Bob", 200))
banque = BanqueQuiPrevient(archives, MessagerieSMS())
banque.effectuer_virement("A1", "B1", 100)    # SMS à Bob : +100 €
banque.effectuer_virement("A1", "B1", 8_000)  # aucun message
```

Si vous avez appelé votre méthode `envoyer_sms()`, relisez votre port : il décrit déjà
un fournisseur. Que ferait-elle le jour des e-mails ?

</details>

Les tests du jour vérifient les ports, l'échange des archives et le sens des flèches :

```bash
PYTHONPATH=src python -m pytest tests/test_clean_architecture.py
```

---

## La suite

La banque ne dépend plus de sa base de données. Cela ne dispense pas d'en construire une
bonne : dans la nôtre, rien n'empêche encore d'enregistrer un compte sans propriétaire.
Le [jour 13](../jour-13/README.md) descend aux archives pour y mettre de l'ordre.

[← Jour 11](../jour-11/README.md) · [Accueil](../../README.md)
