# Jour 02 — La banque propose plusieurs comptes

*Pattern découvert aujourd'hui : la Factory.*

## BankCore, au deuxième jour

La banque fonctionne, et ses clients ont maintenant des besoins différents :

- Alice veut un compte de tous les jours ;
- Bob veut mettre de l'argent de côté ;
- une entreprise veut pouvoir passer un mauvais mois.

La banque crée donc trois comptes, chacun avec sa règle :

| Compte | Règle |
|---|---|
| Courant | Le solde ne descend jamais sous 0 € |
| Épargne | Il doit toujours rester 50 € |
| Pro | Le découvert est autorisé jusqu'à -5 000 € |

---

## Premier réflexe : tester le type dans chaque fonction

Vous ajoutez un type à chaque compte, puis vous le testez au moment du retrait :

```python
def retirer(compte, montant):
    if compte["type"] == "epargne":
        minimum = 50
    elif compte["type"] == "pro":
        minimum = -5_000
    else:
        minimum = 0

    if compte["solde"] - montant < minimum:
        return "Refusé"
    compte["solde"] -= montant
    return "Retrait effectué"
```

L'application doit aussi afficher ce que le client peut dépenser. Vous reprenez
le même test :

```python
def solde_disponible(compte):
    if compte["type"] == "epargne":
        return compte["solde"] - 50
    elif compte["type"] == "pro":
        return compte["solde"] + 5_000
    else:
        return compte["solde"]
```

**Ce réflexe est compréhensible.** Avec trois comptes et une seule fonction, il
suffirait.

### Puis la banque change

Elle lance un **compte jeune**, où il doit toujours rester 10 €. Vous mettez à
jour `retirer()` :

```python
def retirer(compte, montant):
    if compte["type"] == "epargne":
        minimum = 50
    elif compte["type"] == "pro":
        minimum = -5_000
    elif compte["type"] == "jeune":  # la nouvelle règle
        minimum = 10
    else:
        minimum = 0

    if compte["solde"] - montant < minimum:
        return "Refusé"
    compte["solde"] -= montant
    return "Retrait effectué"
```

Mais vous oubliez `solde_disponible()` :

```python
charlie = {"nom": "Charlie", "type": "jeune", "solde": 100}

print(solde_disponible(charlie))  # 100
print(retirer(charlie, 100))      # Refusé
```

L'application annonce 100 € à Charlie, puis lui refuse son retrait de 100 €.

**Le problème : les règles d'un compte sont dispersées dans plusieurs
fonctions.**

---

## Deuxième réflexe : une classe par type de compte

Vous rangez chaque règle dans le compte qu'elle concerne :

```python
class Compte:
    minimum = 0

    def __init__(self, nom, solde=0):
        self.nom = nom
        self.solde = solde

    def solde_disponible(self):
        return self.solde - self.minimum

    def retirer(self, montant):
        if montant > self.solde_disponible():
            return "Refusé"
        self.solde -= montant
        return "Retrait effectué"


class CompteCourant(Compte):
    minimum = 0


class CompteEpargne(Compte):
    minimum = 50


class ComptePro(Compte):
    minimum = -5_000


class CompteJeune(Compte):
    minimum = 10
```

Les `if` ont disparu, et l'oubli de tout à l'heure n'est plus possible :

```python
charlie = CompteJeune("Charlie", 100)

print(charlie.solde_disponible())  # 90
print(charlie.retirer(100))        # Refusé
```

Si vos comptes sont créés à un seul endroit, **vous pouvez vous arrêter là**.

Mais la banque ouvre des comptes au guichet **et** sur son site. Dans les deux
cas, le client choisit un type dans une liste, et le programme reçoit un texte.
Il faut bien traduire ce texte en classe :

```python
def ouvrir_au_guichet(type_compte, nom):
    if type_compte == "courant":
        return CompteCourant(nom)
    elif type_compte == "epargne":
        return CompteEpargne(nom)
    elif type_compte == "pro":
        return ComptePro(nom)
    elif type_compte == "jeune":
        return CompteJeune(nom)


def ouvrir_sur_le_site(type_compte, nom):
    if type_compte == "courant":
        return CompteCourant(nom)
    elif type_compte == "epargne":
        return CompteEpargne(nom)
    elif type_compte == "pro":
        return ComptePro(nom)


print(ouvrir_au_guichet("jeune", "Charlie") is not None)   # True
print(ouvrir_sur_le_site("jeune", "Charlie") is not None)  # False  ← oublié !
```

Les `if` sont revenus. Ils ne servent plus à **appliquer** les règles, mais à
**choisir** la classe.

**Le problème : chaque règle est à sa place, mais le choix du compte est écrit à
plusieurs endroits.**

---

## Troisième réflexe : un seul service qui ouvre les comptes

Dans une vraie banque, le guichet et le site ne fabriquent pas les comptes. Ils
transmettent la demande à **un service unique**, qui sait quel compte ouvrir.

Dans le code, ce service tient une liste des comptes proposés :

```python
COMPTES_PROPOSES = {
    "courant": CompteCourant,
    "epargne": CompteEpargne,
    "pro": ComptePro,
}


def ouvrir_compte(type_compte, nom, solde=0):
    if type_compte not in COMPTES_PROPOSES:
        raise ValueError(f"Type de compte inconnu : {type_compte}")
    classe = COMPTES_PROPOSES[type_compte]
    return classe(nom, solde)
```

Le guichet et le site lui font confiance :

```python
def ouvrir_au_guichet(type_compte, nom):
    return ouvrir_compte(type_compte, nom)


def ouvrir_sur_le_site(type_compte, nom):
    return ouvrir_compte(type_compte, nom)
```

Refaisons la même expérience. Pour lancer le compte jeune, une ligne suffit :

```python
COMPTES_PROPOSES["jeune"] = CompteJeune

print(ouvrir_au_guichet("jeune", "Charlie") is not None)   # True
print(ouvrir_sur_le_site("jeune", "Charlie") is not None)  # True
```

### Ce qui a changé d'une version à l'autre

| Réflexe | Où sont les règles | Où est choisi le compte | Pour ajouter un compte |
|---|---|---|---|
| 1. Des `if` partout | Dans chaque fonction | Nulle part : c'est un simple texte | Modifier toutes les fonctions |
| 2. Une classe par compte | **Dans le compte** | À chaque endroit qui en ouvre un | Écrire une classe, puis modifier tous ces endroits |
| 3. Un service unique | **Dans le compte** | **À un seul endroit** | Écrire une classe et l'ajouter à la liste |

```mermaid
flowchart LR
    G[Guichet] -->|"jeune"| O[ouvrir_compte]
    S[Site web] -->|"jeune"| O
    O --> C[CompteCourant]
    O --> E[CompteEpargne]
    O --> P[ComptePro]
    O --> J[CompteJeune]
```

---

## Ce que vous venez d'écrire, c'est une **Factory**

Un endroit unique qui reçoit une demande et fabrique le bon objet, rien de plus.

Dans BankCore, elle s'appelle `AccountFactory` :

```python
from bankcore.account_factory import AccountFactory

compte = AccountFactory.create("savings", "Bob", 200.0)

print(compte.account_type)     # savings
print(compte.withdraw(180.0))  # False : il doit rester 50 €
```

Les classes de comptes sont dans [account.py](../../src/bankcore/account.py), et
la fabrique dans [account_factory.py](../../src/bankcore/account_factory.py). Le
projet a grandi depuis : la liste des comptes proposés se trouve maintenant dans
un fichier à part,
[account_type_registry.py](../../src/bankcore/account_type_registry.py).

> **Une question de vocabulaire.** Cette forme est souvent appelée *Simple
> Factory*. Le livre de référence sur les design patterns décrit deux variantes
> plus élaborées, *Factory Method* et *Abstract Factory*. L'intention est la
> même : séparer la création d'un objet de son utilisation.

---

## Le prix à payer

- **Une faute de frappe n'est visible qu'à l'exécution.** Votre éditeur signale
  `CompteEpagne`, mais pas `ouvrir_compte("epagne", "Bob")`.
- **Tous les comptes se créent de la même façon.** Si le compte pro exige un
  numéro d'entreprise, il entre mal dans `ouvrir_compte(type_compte, nom, solde)`.
- **Il y a un détour de plus** entre celui qui demande un compte et la classe qui
  le décrit.

---

## La Factory : quand l'utiliser, quand l'éviter

> **Le type exact est-il connu seulement pendant l'exécution, et choisi à
> plusieurs endroits ?**
>
> Si oui, la Factory est utile. Si non, appelez directement la classe.

### Là où elle convient

| Situation | Ce qui décide du type |
|---|---|
| Ouvrir un compte | Le choix du client |
| Prévenir un client | Sa préférence : SMS ou e-mail |
| Exporter un relevé | Le format demandé : PDF ou CSV |

```python
class Sms:
    def envoyer(self, texte):
        return f"SMS : {texte}"


class Email:
    def envoyer(self, texte):
        return f"E-mail : {texte}"


MOYENS = {"sms": Sms, "email": Email}


def creer_moyen(preference):
    return MOYENS[preference]()


print(creer_moyen("sms").envoyer("Solde bas"))  # SMS : Solde bas
```

### Là où il faut l'éviter

**1. Quand vous connaissez déjà la classe.** Le détour n'apporte rien :

```python
compte = ouvrir_compte("epargne", "Bob")  # inutile si c'est toujours une épargne
compte = CompteEpargne("Bob")             # plus clair
```

**2. Quand il n'existe qu'un seul type.** Une fabrique qui ne fabrique qu'une
chose prépare un futur qui n'arrivera peut-être jamais. Attendez le deuxième
type.

**3. Pour y ranger tout le reste.** Une fabrique crée des objets. Si elle envoie
aussi un e-mail de bienvenue et calcule des frais, elle devient l'endroit que
tout le monde doit modifier, ce que l'on voulait justement éviter.

---

## À vous de jouer

Depuis la racine du projet, lancez la démonstration, puis les tests du jour :

```bash
PYTHONPATH=src python -m bankcore.account_factory
PYTHONPATH=src python -m pytest tests/test_account_factory.py
```

**Exercice.** La banque propose un compte pour les associations, où il doit
toujours rester 100 €. Ajoutez-le **sans modifier aucune fonction existante**,
puis vérifiez que le guichet et le site peuvent tous les deux l'ouvrir.

<details>
<summary>Voir une solution</summary>

```python
class CompteAssociation(Compte):
    minimum = 100


COMPTES_PROPOSES["association"] = CompteAssociation

print(ouvrir_au_guichet("association", "Club de lecture").minimum)   # 100
print(ouvrir_sur_le_site("association", "Club de lecture").minimum)  # 100
```

</details>

---

## La suite

- **Demain :** la banque veut prévenir ses clients quand il se passe quelque
  chose sur leur compte. C'est le sujet du [jour 3](../jour-03/README.md).
- **Plus tard :** ajouter un compte sans toucher au code existant est un principe
  à part entière. Nous l'étudierons au [jour 7](../jour-07/README.md).

[← Jour 1](../jour-01/README.md) · [Accueil](../../README.md)
