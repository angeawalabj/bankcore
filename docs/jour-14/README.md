# Jour 14 — Tout enregistrer, ou rien du tout

*Patterns découverts aujourd'hui : Repository, Unit of Work et Specification.*

## 100 € se sont évaporés

Samedi, 23 h 12. Alice envoie 100 € à Bob. À la même seconde, le serveur de la banque
redémarre pour une mise à jour.

Dimanche, Alice a 100 € de moins. Bob n'a rien reçu. Et cette fois, personne n'a oublié
de ligne dans le code : le virement est correct, testé, et fonctionne depuis des
semaines.

Il a seulement été **interrompu au milieu**.

---

## Deux gestes, et un espace entre les deux

Voici nos archives, telles que nous les avons construites aux jours
[12](../jour-12/README.md) et [13](../jour-13/README.md). Pour rejouer l'incident, on
leur ajoute un interrupteur : `panne_sur` choisit le compte dont l'enregistrement échoue.

```python
import sqlite3
from dataclasses import dataclass


@dataclass
class Compte:
    numero: str
    solde: float


class Coupure(Exception):
    """Le serveur s'arrête."""


def ouvrir_base():
    base = sqlite3.connect(":memory:")
    base.execute("CREATE TABLE comptes (numero TEXT PRIMARY KEY, solde REAL NOT NULL)")
    base.execute("INSERT INTO comptes VALUES ('A1', 500), ('B1', 200)")
    base.commit()
    return base


class Archives:
    def __init__(self, base, panne_sur=()):
        self.base = base
        self.panne_sur = panne_sur

    def lire(self, numero):
        demande = "SELECT numero, solde FROM comptes WHERE numero = ?"
        return Compte(*self.base.execute(demande, (numero,)).fetchone())

    def enregistrer(self, compte):
        if compte.numero in self.panne_sur:
            raise Coupure
        self.base.execute(
            "UPDATE comptes SET solde = ? WHERE numero = ?", (compte.solde, compte.numero)
        )
        self.base.commit()


def soldes(base):
    return base.execute("SELECT numero, solde FROM comptes").fetchall()
```

Le virement enregistre Alice, puis Bob :

```python
def virer(archives, de, vers, montant):
    source, destination = archives.lire(de), archives.lire(vers)
    source.solde -= montant
    destination.solde += montant
    archives.enregistrer(source)
    # <- la coupure arrive ici
    archives.enregistrer(destination)


base = ouvrir_base()
try:
    virer(Archives(base, panne_sur=["B1"]), "A1", "B1", 100)
except Coupure:
    print(soldes(base))  # [('A1', 400.0), ('B1', 200.0)]
```

La banque avait 700 €, elle n'en a plus que 600.

---

## Rendre l'argent en cas de problème

On pense aussitôt à réparer : si le second enregistrement échoue, on rembourse Alice.

```python
def virer_et_reparer(archives, de, vers, montant):
    source, destination = archives.lire(de), archives.lire(vers)
    source.solde -= montant
    destination.solde += montant
    archives.enregistrer(source)
    try:
        archives.enregistrer(destination)
    except Coupure:
        source.solde += montant
        archives.enregistrer(source)
        raise


base = ouvrir_base()
try:
    virer_et_reparer(Archives(base, panne_sur=["B1"]), "A1", "B1", 100)
except Coupure:
    print(soldes(base))  # [('A1', 500.0), ('B1', 200.0)]
```

C'est mieux, à une condition : que le programme soit encore là pour réparer. Or un
serveur éteint n'exécute plus rien, pas même un `except`. La réparation est elle aussi un
enregistrement, qui peut échouer comme les autres.

---

## Le crayon et le stylo

Chez le notaire, on prépare l'acte au crayon. On relit, on corrige. Puis tout le monde
signe, et l'acte existe. Si quelqu'un quitte la pièce avant la signature, il n'y a pas
d'acte « à moitié vrai » : il n'y en a pas du tout.

Une base de données sait faire cela. On écrit d'abord au crayon, puis on signe avec
`commit()`, ou l'on jette la feuille avec `rollback()`. C'est une **transaction**.

Notre erreur était de signer après chaque compte. Séparons les deux gestes :

```python
class ArchivesAuCrayon(Archives):
    def enregistrer(self, compte):
        if compte.numero in self.panne_sur:
            raise Coupure
        self.base.execute(
            "UPDATE comptes SET solde = ? WHERE numero = ?", (compte.solde, compte.numero)
        )  # plus de commit() ici

    def signer(self):
        self.base.commit()

    def abandonner(self):
        self.base.rollback()
```

Et si le courant est coupé avant la signature ? Personne n'appelle `rollback()`, mais ce
n'est pas nécessaire : à son réveil, la base ignore tout ce qui n'était pas signé.

*(En français, « transaction » désigne aussi une opération bancaire. Ici, il s'agit bien
d'un groupe d'écritures inséparables.)*

### Qui tient le stylo ?

Pas les archives : elles reçoivent un compte à la fois, sans savoir s'il en viendra un
autre. Pas les règles du domaine non plus, puisqu'elles ignorent qu'une base existe.

Il nous faut quelqu'un qui suive **l'opération entière**. Pensez à la caisse d'un
magasin : vous remplissez le panier dans les rayons, et vous payez tout en une fois.

```python
class UniteDeTravail:
    def __init__(self, archives):
        self.archives = archives
        self.panier = []

    def noter(self, *comptes):
        self.panier.extend(comptes)

    def valider(self):
        try:
            for compte in self.panier:
                self.archives.enregistrer(compte)
            self.archives.signer()
        except Exception:
            self.archives.abandonner()
            raise


def virer(archives, de, vers, montant):
    source, destination = archives.lire(de), archives.lire(vers)
    source.solde -= montant
    destination.solde += montant

    travail = UniteDeTravail(archives)
    travail.noter(source, destination)
    travail.valider()
```

On rejoue la coupure, exactement au même endroit :

```python
base = ouvrir_base()
try:
    virer(ArchivesAuCrayon(base, panne_sur=["B1"]), "A1", "B1", 100)
except Coupure:
    print(soldes(base))  # [('A1', 500.0), ('B1', 200.0)]

virer(ArchivesAuCrayon(base), "A1", "B1", 100)
print(soldes(base))      # [('A1', 400.0), ('B1', 300.0)]
```

Avant, 500 et 200. Après, 400 et 300. Aucun autre état n'est possible, et il n'y a rien
à réparer.

---

## Deux noms pour deux métiers

Vous venez d'écrire une **Unit of Work**, l'« unité de travail ». Quant à nos archives,
elles portent depuis le jour 12 un nom que nous n'avions pas donné : ce sont un
**Repository**. On lui parle comme à une collection de comptes, sans jamais voir de SQL.

| | Repository | Unit of Work |
|---|---|---|
| Il répond à | « Où sont les comptes ? » | « Quand les enregistrer, et lesquels ensemble ? » |
| L'image | L'archiviste | La caisse du magasin |
| Il s'occupe | d'un compte à la fois | d'une opération entière |
| Il ignore | ce que l'on fait des comptes | comment ils sont rangés |

---

## L'agence veut des listes

La direction appelle : « Il me faut les comptes épargne. » Puis : « ceux d'Alice ». Puis :
« les comptes épargne d'Alice, au-dessus de 1 000 € ». Le Repository grossit :

```text
trouver_par_type()
trouver_par_titulaire()
trouver_par_type_et_titulaire()
trouver_par_type_et_titulaire_au_dessus_de()
...
```

Avec trois critères, il y a déjà sept combinaisons, et l'on n'a pas encore demandé « tous
sauf... ». Le problème ressemble à celui des frais du [jour 4](../jour-04/README.md) :
quelque chose varie sans cesse au milieu d'un code qui, lui, ne change pas.

Faisons de chaque critère un petit objet, que l'on assemble :

```python
class Critere:
    def __init__(self, accepte):
        self.accepte = accepte

    def __and__(self, autre):
        return Critere(lambda c: self.accepte(c) and autre.accepte(c))

    def __invert__(self):
        return Critere(lambda c: not self.accepte(c))


def de_type(type_voulu):
    return Critere(lambda c: c["type"] == type_voulu)


def appartient_a(nom):
    return Critere(lambda c: c["nom"] == nom)


def au_moins(montant):
    return Critere(lambda c: c["solde"] >= montant)


comptes = [
    {"numero": "A1", "nom": "Alice", "type": "courant", "solde": 500},
    {"numero": "A2", "nom": "Alice", "type": "épargne", "solde": 2_000},
    {"numero": "B1", "nom": "Bob", "type": "épargne", "solde": 300},
]


def trouver(critere):
    return [c["numero"] for c in comptes if critere.accepte(c)]


print(trouver(de_type("épargne") & appartient_a("Alice") & au_moins(1_000)))  # ['A2']
print(trouver(de_type("épargne") & ~appartient_a("Alice")))                   # ['B1']
```

Une seule méthode `trouver()` répond à toutes les demandes. Python appelle `__and__`
quand il rencontre `&`, et `__invert__` quand il rencontre `~` : la recherche se lit
presque comme une phrase. Ce pattern s'appelle **Specification**.

Un critère a aussi un nom et un sens pour la banque. « Peut recevoir des intérêts »
s'écrit une fois, se teste seul, et sert partout.

---

## Dans BankCore

La [Unit of Work](../../src/bankcore/application/unit_of_work.py) est utilisée par chaque
virement. Provoquons la même coupure avec les vraies archives SQLite :

```python
from bankcore.account_factory import AccountFactory
from bankcore.application.unit_of_work import UnitOfWork
from bankcore.infrastructure.persistence.schema import get_connection
from bankcore.infrastructure.persistence.sqlite_repository import SQLiteAccountRepository


class ArchivesFragiles(SQLiteAccountRepository):
    panne_sur = None

    def save(self, compte):
        if compte.account_id == self.panne_sur:
            raise Coupure
        super().save(compte)


archives = ArchivesFragiles(get_connection())
alice = AccountFactory.create("current", "Alice", 500.0)
bob = AccountFactory.create("savings", "Bob", 200.0)
archives.save(alice)
archives.save(bob)

archives.panne_sur = bob.account_id
try:
    with UnitOfWork(archives) as travail:
        source = travail.find(alice.account_id)
        destination = travail.find(bob.account_id)
        source.withdraw(100.0)
        destination.deposit(100.0)
        travail.register_dirty(source)
        travail.register_dirty(destination)
        travail.commit()
except Coupure:
    print(archives.find_by_id(alice.account_id).balance)  # 500.0
```

« Dirty » (sale) désigne un compte modifié et pas encore enregistré. Le `with` se charge
d'abandonner si une erreur survient en chemin.

Les critères sont dans
[specifications.py](../../src/bankcore/application/specifications.py), et le résultat
arrive par pages, comme sur un site marchand :

```python
from bankcore.application.specifications import BalanceSpec, TypeSpec

page = archives.find(TypeSpec("savings") & BalanceSpec(min=100), page=1, page_size=20)
print([compte.owner_name for compte in page.items], page.total)  # ['Bob'] 1
```

### Le SMS partait trop tôt

BankCore faisait bien ses deux enregistrements ensemble, mais il annonçait le virement
**avant** de les faire. Si l'enregistrement échouait, l'argent ne bougeait pas, et
l'annonce « Virement effectué » était déjà partie. Une base sait revenir en arrière ; un
SMS, non. D'où cette règle :

> **On signe d'abord, on annonce ensuite.**

Les annonces attendent désormais dans un petit objet,
[PendingAlerts](../../src/bankcore/application/pending_alerts.py), que l'on ouvre une fois
les comptes enregistrés. Si l'enregistrement échoue, personne ne l'ouvre.

Il reste un cas : une coupure juste après la signature, avant l'annonce. L'argent est
alors bien arrivé, mais le SMS manque. C'est l'erreur la moins grave des deux.

### Ce qu'il reste à améliorer

**La recherche relit tout.** Avec SQLite, `find()` charge tous les comptes, puis les trie
en Python. C'est simple et suffisant pour apprendre. Avec un million de clients, il
faudrait traduire les critères en `WHERE`, pour profiter des index du jour 13.

---

## Ce que ces patterns ne font pas

- **Ils ne règlent pas les gestes simultanés.** Si deux virements lisent 500 € au même
  instant, puis enregistrent chacun leur résultat, le dernier écrase le premier. Chacun
  est pourtant complet. C'est un autre problème, qui demande des verrous ou des numéros
  de version.
- **Ils s'arrêtent à une seule base.** Si Alice et Bob ont leur compte dans deux systèmes
  différents, aucun `commit()` ne peut signer pour les deux.
- **Ils ajoutent des classes.** Pour un programme qui enregistre une seule chose à la
  fois, `commit()` suffit. Et pour trois recherches qui ne changent jamais, trois méthodes
  bien nommées sont plus claires que des critères à assembler.

Pour savoir si vos écritures vont ensemble, demandez-vous :

> **Si seule la moitié passe, est-ce acceptable ?**

Pour un virement, non. Pour mille e-mails publicitaires, oui : mieux vaut en envoyer 999
que tout annuler à cause d'une adresse incorrecte.

---

## À vous de jouer

La banque prélève maintenant 1 € par virement, versé sur son propre compte, `BANQUE`.
Trois comptes sont donc modifiés.

Écrivez `virer_avec_frais()`, puis vérifiez qu'une coupure sur le compte de la banque
laisse Alice et Bob intacts.

<details>
<summary>Voir une solution</summary>

```python
def virer_avec_frais(archives, de, vers, montant):
    source, destination = archives.lire(de), archives.lire(vers)
    banque = archives.lire("BANQUE")
    source.solde -= montant + 1
    destination.solde += montant
    banque.solde += 1

    travail = UniteDeTravail(archives)
    travail.noter(source, destination, banque)
    travail.valider()


base = ouvrir_base()
base.execute("INSERT INTO comptes VALUES ('BANQUE', 0)")
base.commit()

try:
    virer_avec_frais(ArchivesAuCrayon(base, panne_sur=["BANQUE"]), "A1", "B1", 100)
except Coupure:
    print(soldes(base))  # [('A1', 500.0), ('B1', 200.0), ('BANQUE', 0.0)]

virer_avec_frais(ArchivesAuCrayon(base), "A1", "B1", 100)
print(soldes(base))      # [('A1', 399.0), ('B1', 300.0), ('BANQUE', 1.0)]
```

`UniteDeTravail` n'a pas changé : elle ne sait pas combien de comptes elle transporte.

Un bon contrôle : la somme des soldes est la même avant et après, 700 €.

</details>

Les tests du jour coupent eux aussi l'enregistrement en plein milieu :

```bash
PYTHONPATH=src python -m pytest tests/test_repository_pattern.py
```

---

## La suite

Du côté des archives, la banque est solide, et l'on peut en changer sans toucher aux
règles. Et du côté des clients ? Guichet, téléphone, tâche de nuit : au
[jour 15](../jour-15/README.md), on s'occupe de toutes les portes d'entrée.

[← Jour 13](../jour-13/README.md) · [Accueil](../../README.md)
