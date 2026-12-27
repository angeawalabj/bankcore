# Jour 09 — Un courrier de trop

*Principe découvert aujourd'hui : la ségrégation des interfaces (ISP, le I de SOLID).*

## « Félicitations, vous avez gagné 0 € »

Le 1er janvier, BankCore verse les intérêts de l'année et envoie un courrier à
chaque client concerné. Du moins, c'était l'idée.

Le lendemain, le téléphone n'arrête pas de sonner. Alice, qui n'a qu'un compte
courant, a reçu une belle lettre à en-tête : « Vos intérêts de l'année s'élèvent à
0 €. » Tous les clients dans son cas l'ont reçue aussi.

La banque a payé des timbres pour annoncer à ses clients qu'ils n'avaient rien
gagné.

---

## Une méthode pour tout le monde

Seul le compte épargne rapporte des intérêts. Mais il fallait bien que le
programme puisse parcourir tous les comptes de la même façon. Le développeur a
donc ajouté la méthode à `Compte`, avec une réponse par défaut :

```python
class Compte:
    def __init__(self, nom, solde):
        self.nom = nom
        self.solde = solde

    def verser_interets(self):
        return 0  # la plupart des comptes ne rapportent rien


class CompteEpargne(Compte):
    def verser_interets(self):
        interets = self.solde * 0.025
        self.solde += interets
        return interets


def campagne_interets(comptes):
    for compte in comptes:
        gain = compte.verser_interets()
        print(f"Courrier à {compte.nom} : {gain} € d'intérêts")


campagne_interets([Compte("Alice", 1_000), CompteEpargne("Bob", 1_000)])
# Courrier à Alice : 0 € d'intérêts
# Courrier à Bob : 25.0 € d'intérêts
```

Rien ne plante. Le compte d'Alice tient même la promesse du
[jour 8](../jour-08/README.md) : il répond un nombre, comme prévu. Le problème est
qu'on lui a demandé de promettre quelque chose qui ne le regarde pas.

### « On n'a qu'à ignorer les zéros »

Un `if gain > 0`, et les courriers inutiles disparaissent. Pour un besoin isolé,
c'est une réponse raisonnable.

Mais un zéro peut vouloir dire deux choses : « ce compte ne rapporte jamais rien »
ou « ce livret était vide cette année ». La banque voudrait peut-être écrire au
second client. Avec un simple zéro, impossible de les distinguer.

Et la liste ne s'arrête pas là. Le découvert ne concerne que les comptes pro, la
date de déblocage que les comptes bloqués... Si tout atterrit dans `Compte`, il
finira comme ces télécommandes à cinquante boutons, dont quarante ne font rien sur
votre télévision.

---

## Séparer ce que chacun sait faire

Gardons dans `Compte` ce qui vaut pour tous, et décrivons les intérêts à part :

```python
from abc import ABC, abstractmethod


class Compte:
    def __init__(self, nom, solde):
        self.nom = nom
        self.solde = solde


class Remunere(ABC):
    """Ce qui rapporte des intérêts."""

    @abstractmethod
    def verser_interets(self):
        """Ajoute les intérêts au solde et rend leur montant."""


class CompteEpargne(Compte, Remunere):
    def verser_interets(self):
        interets = self.solde * 0.025
        self.solde += interets
        return interets
```

`Remunere` ne fait rien par lui-même. C'est une **interface** : la description
d'une capacité, que l'on déclare posséder. `CompteEpargne` est un compte, **et**
il est rémunéré.

La campagne ne s'adresse plus qu'à ceux que cela concerne :

```python
def campagne_interets(comptes):
    for compte in comptes:
        if isinstance(compte, Remunere):
            gain = compte.verser_interets()
            print(f"Courrier à {compte.nom} : {gain} € d'intérêts")


campagne_interets([Compte("Alice", 1_000), CompteEpargne("Bob", 1_000)])
# Courrier à Bob : 25.0 € d'intérêts
```

Alice est tranquille. Et un livret vide recevrait bien son courrier.

### Mais hier, `isinstance` était une mauvaise idée !

Bien vu. La différence tient à la question posée :

| Question | Quand arrive un nouveau compte rémunéré |
|---|---|
| « **Es-tu** un compte épargne ? » | Il faut l'ajouter au test |
| « **Sais-tu** verser des intérêts ? » | Il répond oui tout seul |

La preuve, avec un compte que `campagne_interets()` n'a jamais vu :

```python
class LivretJeune(Compte, Remunere):
    def verser_interets(self):
        self.solde += 10
        return 10


campagne_interets([LivretJeune("Charlie", 200)])
# Courrier à Charlie : 10 € d'intérêts
```

### Un oubli repéré tout de suite

`@abstractmethod` apporte un petit bonus. Si l'on se déclare rémunéré sans écrire
la méthode, Python refuse de créer l'objet :

```python
class LivretInacheve(Compte, Remunere):
    pass


try:
    LivretInacheve("Zoé", 100)
except TypeError:
    print("Création refusée : il manque verser_interets()")

# Création refusée : il manque verser_interets()
```

Mieux vaut l'apprendre en l'essayant que le 1er janvier.

---

## Ne demander que le nécessaire

Le principe vaut aussi dans l'autre sens. Pour poster ses courriers, la banque
fait appel à un imprimeur. De quoi a-t-il besoin ? D'un nom et d'un montant.

```python
def imprimer_courrier(compte):
    return f"Cher·e {compte.nom}, vous avez gagné {compte.dernier_gain} €"


def imprimer_courrier_simple(nom, gain):
    return f"Cher·e {nom}, vous avez gagné {gain} €"


print(imprimer_courrier_simple("Bob", 25.0))  # Cher·e Bob, vous avez gagné 25.0 €
```

La première version reçoit le compte entier. Elle pourrait lire son solde, voire
le modifier par erreur. Pour l'essayer, il faut fabriquer un compte complet. La
seconde ne reçoit que deux informations, et rien d'autre ne peut lui arriver.

Vous ne confiez pas les clés de votre maison au facteur. Une boîte aux lettres
suffit.

---

## Des petites interfaces plutôt qu'une grande

Voilà le principe de ségrégation des interfaces, *Interface Segregation Principle*
en anglais. Pour l'appliquer, posez-vous cette question :

> **Celui qui utilise cet objet a-t-il besoin de tout ce qu'on lui montre ?**

Il complète les deux jours précédents :

| Jour | Le conseil |
|---|---|
| [6](../jour-06/README.md) | Une classe n'a qu'une raison de changer |
| [8](../jour-08/README.md) | On tient les promesses que l'on hérite |
| 9 | **On ne promet que ce qui nous concerne** |

---

## Qui sait faire quoi dans BankCore ?

Le projet décrit les capacités de ses comptes dans
[interfaces.py](../../src/bankcore/interfaces.py) :

| Interface | Capacité | Comptes concernés |
|---|---|---|
| `Readable` | Être consulté | Tous |
| `Transactable` | Recevoir et retirer de l'argent | Tous |
| `InterestBearing` | Rapporter des intérêts | Épargne |
| `Overdraftable` | Passer en découvert | Pro |

```python
from bankcore.account_factory import AccountFactory
from bankcore.interfaces import InterestBearing

for type_compte in ("current", "savings", "pro"):
    compte = AccountFactory.create(type_compte, "Test", 1_000.0)
    print(type_compte, isinstance(compte, InterestBearing))

# current False
# savings True
# pro False
```

Un détail si vous lisez le code : `SavingsAccount` n'hérite pas directement
d'`InterestBearing`. Le projet le déclare après coup, avec
`InterestBearing.register(SavingsAccount)`. C'est une déclaration sur l'honneur,
car Python ne vérifie pas alors que les méthodes existent.

---

## Attention à l'excès inverse

Une interface par méthode, et l'on se retrouve avec `PeutDeposer`, `PeutRetirer`,
`PeutAfficherSonNom`... Pour comprendre un compte, il faudrait ouvrir dix fichiers.

- **Gardez ensemble ce qui s'utilise ensemble.** Presque tous ceux qui déposent
  retirent aussi.
- **Attendez un vrai besoin.** Le bon moment, c'est quand une classe doit répondre
  « ça ne me concerne pas », ou qu'une fonction n'utilise qu'une petite partie de
  ce qu'elle reçoit.
- **Dans un petit programme**, une seule classe bien nommée fait souvent
  l'affaire.

---

## À vous de jouer

Certaines cartes permettent le paiement sans contact, d'autres non. Aujourd'hui,
toutes ont la méthode :

```python
class Carte:
    def __init__(self, titulaire):
        self.titulaire = titulaire

    def payer_sans_contact(self, montant):
        return "Fonction indisponible"


class CartePremium(Carte):
    def payer_sans_contact(self, montant):
        return f"{montant} € payés sans contact"


print(Carte("Alice").payer_sans_contact(20))  # Fonction indisponible
```

Séparez cette capacité, puis écrivez `titulaires_sans_contact(cartes)`, qui rend
les noms des clients pouvant s'en servir.

<details>
<summary>Voir une solution</summary>

```python
class SansContact(ABC):
    @abstractmethod
    def payer_sans_contact(self, montant):
        """Paie en approchant la carte du terminal."""


class Carte:
    def __init__(self, titulaire):
        self.titulaire = titulaire


class CartePremium(Carte, SansContact):
    def payer_sans_contact(self, montant):
        return f"{montant} € payés sans contact"


def titulaires_sans_contact(cartes):
    return [c.titulaire for c in cartes if isinstance(c, SansContact)]


print(titulaires_sans_contact([Carte("Alice"), CartePremium("Bob")]))  # ['Bob']
```

La carte d'Alice n'a plus à s'excuser : elle n'a tout simplement pas cette méthode.

</details>

Les tests du jour vérifient qui possède quelle capacité, et surtout qui ne l'a
pas :

```bash
PYTHONPATH=src python -m pytest tests/test_isp.py
```

---

## La suite

Au [jour 1](../jour-01/README.md), nous avons choisi une solution simple en
acceptant son prix : des fonctions qui dépendent de la configuration sans le dire.
La banque a bien grandi depuis, et l'heure de payer est venue. C'est le sujet du
[jour 10](../jour-10/README.md).

[← Jour 8](../jour-08/README.md) · [Accueil](../../README.md)
