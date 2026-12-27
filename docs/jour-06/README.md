# Jour 06 — Il manque 75 centimes

*Principe découvert aujourd'hui : la responsabilité unique (SRP, le S de SOLID).*

## Une petite demande sans danger

Le service clientèle a une idée : les relevés seraient plus agréables à lire
sans les centimes. Afficher « 10 € » plutôt que « 10,25 € », rien de plus.

La modification prend deux minutes. Le lendemain, la comptabilité appelle : il
manque 75 centimes dans les totaux.

Personne n'a touché à la comptabilité. Que s'est-il passé ?

---

## La classe qui faisait tout

Depuis le premier jour, tout ce qui concerne un compte se range dans la classe
`Compte`. C'est logique, et au début, c'est même pratique :

```python
class Compte:
    def __init__(self, nom):
        self.nom = nom
        self.solde = 0
        self.operations = []

    def deposer(self, montant):
        self.solde += montant
        self.operations.append(montant)

    def _montants(self):
        return self.operations

    def releve(self):  # pour le service clientèle
        return " | ".join(f"{m} €" for m in self._montants())

    def total(self):  # pour la comptabilité
        return sum(self._montants())


alice = Compte("Alice")
for montant in (10.25, 20.25, 30.25):
    alice.deposer(montant)

print(alice.releve())  # 10.25 € | 20.25 € | 30.25 €
print(alice.total())   # 60.75
```

Le relevé et le total utilisent la même méthode, `_montants()`. Un bon réflexe :
on évite de se répéter.

Arrive la demande du service clientèle. Vous arrondissez les montants là où ils
sont lus :

```python
class CompteArrondi(Compte):
    def _montants(self):
        return [round(m) for m in self.operations]


alice = CompteArrondi("Alice")
for montant in (10.25, 20.25, 30.25):
    alice.deposer(montant)

print(alice.releve())  # 10 € | 20 € | 30 €
print(alice.total())   # 60
```

*(On crée ici une deuxième classe pour garder les deux versions sous les yeux.
Dans la vraie vie, vous auriez modifié `Compte`.)*

Le relevé est parfait. Le total, lui, est passé de 60,75 à 60. Deux services qui
ne se parlent jamais partageaient une ligne de code sans le savoir.

---

## Réparer vite, ou réparer pour de bon ?

La réparation rapide consiste à arrondir seulement dans `releve()`. Elle marche,
et si le compte n'évolue presque plus, **elle suffit**.

Mais regardez qui peut demander de modifier cette seule classe :

| Service | Ce qu'il peut vouloir changer |
|---|---|
| La direction de la banque | Les règles de dépôt et de retrait |
| La comptabilité | Le calcul des totaux, ce que l'on conserve |
| Le service clientèle | L'aspect du relevé |

Trois services, trois rythmes, un seul fichier. Pour changer la présentation
d'un relevé, on ouvre le code qui déplace l'argent des clients. Un jour ou
l'autre, quelqu'un renversera quelque chose.

---

## À chacun son métier

Dans un restaurant, le cuisinier prépare, le serveur sert et le caissier encaisse.
On peut changer la décoration de l'addition sans entrer en cuisine.

Donnons un métier à chaque morceau de code :

```python
class Historique:
    """Conserve les opérations. Demandé par la comptabilité."""

    def __init__(self):
        self._montants = []

    def noter(self, montant):
        self._montants.append(montant)

    def montants(self):
        return list(self._montants)

    def total(self):
        return sum(self._montants)


class Compte:
    """Applique les règles de la banque."""

    def __init__(self, nom):
        self.nom = nom
        self.solde = 0
        self.historique = Historique()

    def deposer(self, montant):
        self.solde += montant
        self.historique.noter(montant)


def imprimer_releve(compte):
    """Présente les opérations. Demandé par le service clientèle."""
    return " | ".join(f"{round(m)} €" for m in compte.historique.montants())
```

Le relevé est arrondi, comme demandé. Et la comptabilité ?

```python
alice = Compte("Alice")
for montant in (10.25, 20.25, 30.25):
    alice.deposer(montant)

print(imprimer_releve(alice))    # 10 € | 20 € | 30 €
print(alice.historique.total())  # 60.75
```

Les 75 centimes sont revenus. Surtout, le service clientèle peut désormais
changer d'avis chaque semaine : son code ne touche plus ni l'argent ni les
comptes.

```mermaid
flowchart LR
    D[Direction] --> C[Compte]
    K[Comptabilité] --> H[Historique]
    S[Service clientèle] --> R[imprimer_releve]
    C --> H
    R --> H
```

---

## Une seule raison de changer

C'est le principe de responsabilité unique, *Single Responsibility Principle* en
anglais. On le résume souvent par « une classe ne doit faire qu'une chose », et
c'est ce qui le rend difficile à appliquer : qu'est-ce qu'**une** chose ?

La question suivante est bien plus utile :

> **Qui pourrait me demander de modifier cette classe ?**

Une seule équipe ? Tout va bien, même si la classe est longue. Plusieurs équipes,
pour des raisons différentes ? Il y a sans doute plusieurs classes cachées dans
la même.

---

## Le rangement dans BankCore

Trois classes du projet ont été allégées :

| Avant | Ce qui en est sorti |
|---|---|
| `Account` conservait aussi l'historique | `TransactionHistory`, dans [transaction_history.py](../../src/bankcore/transaction_history.py) |
| `AccountFactory` cherchait aussi les limites de chaque compte | `AccountConfigResolver`, dans [account_config.py](../../src/bankcore/account_config.py) |
| `TransactionService` rédigeait aussi les annonces | `EventBuilder`, dans [event_builder.py](../../src/bankcore/event_builder.py) |

Pour celui qui utilise un compte, rien n'a changé :

```python
from bankcore.account_factory import AccountFactory

compte = AccountFactory.create("current", "Alice", 100.0)
compte.deposit(50.0)

print(len(compte.get_transactions()))  # 2
```

`Account` ne conserve plus rien lui-même : il transmet la demande à
`TransactionHistory`. Changer l'intérieur sans changer la façon de s'en servir,
c'est ce que l'on appelle **refactoriser**.

### Comment s'y prendre sans tout casser

1. Vérifiez que des tests couvrent la classe. Sinon, écrivez-les d'abord.
2. Déplacez **une seule** responsabilité.
3. Relancez les tests. S'ils passent, enregistrez, puis passez à la suivante.

Profiter du rangement pour ajouter une nouveauté est tentant. Résistez : si un
test échoue, vous ne sauriez plus lequel des deux changements en est la cause.

---

## Ranger, mais jusqu'où ?

On peut aussi trop ranger. Voici ce que donne le principe pris au pied de la
lettre :

```python
class Depot:
    def executer(self, compte, montant):
        compte.solde += montant


class Retrait:
    def executer(self, compte, montant):
        compte.solde -= montant
```

Une classe par verbe. Mais le jour où la banque revoit ses règles de solde, il
faudra modifier les deux, ensemble, et pour la même raison. Elles n'auraient
jamais dû être séparées.

> **Ce qui change ensemble reste ensemble. Ce qui change pour des raisons
> différentes se sépare.**

Dans un food-truck, une seule personne cuisine, sert et encaisse, et tout le monde
est content. Un petit programme écrit par une seule personne peut faire pareil.
Séparez quand le mélange commence à gêner : deux personnes modifient toujours le
même fichier, ou une correction en casse une autre.

Séparer a aussi un prix : plus de fichiers, et un détour de plus pour suivre ce
qui se passe.

---

## À vous de jouer

Le programme de fidélité a sa propre classe :

```python
class ClientFidele:
    def __init__(self, nom, achats):
        self.nom = nom
        self.achats = achats

    def points(self):
        return sum(self.achats) // 10

    def etiquette(self):
        return f"{self.nom.upper()} ({self.points()} points)"


print(ClientFidele("Léa", [120, 80]).etiquette())  # LÉA (20 points)
```

Le marketing décide du calcul des points. Le service du courrier décide de
l'aspect des étiquettes. Séparez les deux, puis doublez les points **sans ouvrir
le code des étiquettes**.

<details>
<summary>Voir une solution</summary>

```python
class ClientFidele:
    def __init__(self, nom, achats):
        self.nom = nom
        self.achats = achats


def calculer_points(client):  # le marketing
    return sum(client.achats) // 5


def imprimer_etiquette(nom, points):  # le courrier
    return f"{nom.upper()} ({points} points)"


lea = ClientFidele("Léa", [120, 80])
print(imprimer_etiquette(lea.nom, calculer_points(lea)))  # LÉA (40 points)
```

L'étiquette reçoit un nombre de points. Elle ne sait pas d'où il vient, et c'est
très bien ainsi.

</details>

**Pour aller plus loin.** Dans [account.py](../../src/bankcore/account.py), la
méthode `get_info()` prépare un résumé du compte pour l'extérieur. Est-elle à sa
place ? Il n'y a pas de réponse unique : cherchez qui pourrait demander de la
modifier, et faites-vous votre avis.

Les tests du jour vérifient chaque morceau séparément :

```bash
PYTHONPATH=src python -m pytest tests/test_srp_refactoring.py
```

---

## La suite

Tout est mieux rangé, et la banque a déjà de nouvelles demandes. Peut-on y
répondre sans rouvrir un code qui marche ? C'est ce que nous verrons au
[jour 7](../jour-07/README.md).

[← Jour 5](../jour-05/README.md) · [Accueil](../../README.md)
