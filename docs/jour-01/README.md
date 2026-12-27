# Jour 01 — Une petite banque et ses premières règles

*Pattern découvert aujourd'hui : le Singleton.*

## BankCore, au premier jour

BankCore est une petite banque qui ouvre ses portes. Elle a deux clients, Alice
et Bob, et leur promet des choses simples :

- ouvrir un compte ;
- déposer et retirer de l'argent ;
- envoyer de l'argent à quelqu'un d'autre.

Comme toute banque, elle fixe aussi quelques règles :

- un virement ne peut pas dépasser 50 000 € ;
- un virement coûte 0,1 % de son montant ;
- un client est prévenu quand son solde passe sous 100 €.

C'est tout. Pour l'instant, il n'y a ni architecture ni pattern : seulement une
banque, des clients et des règles. Et aucune ligne de code.

---

## Premier réflexe : écrire la règle dans la fonction

On vous confie le projet. Que faites-vous ?

Sans doute ce que ferait tout développeur qui débute : ouvrir un fichier et
écrire la fonction la plus utile, le virement.

```python
def virer(source, destination, montant):
    if montant > 50_000:
        return "Refusé : montant trop élevé"

    frais = montant * 0.001
    if source["solde"] < montant + frais:
        return "Refusé : solde insuffisant"

    source["solde"] -= montant + frais
    destination["solde"] += montant
    return "Virement effectué"


alice = {"nom": "Alice", "solde": 1000}
bob = {"nom": "Bob", "solde": 200}

print(virer(alice, bob, 100))  # Virement effectué
```

**Ce réflexe est bon.** Le code est court, lisible, et il fonctionne. À ce stade,
ajouter de l'architecture n'apporterait rien.

### Puis la banque change

Les clients veulent maintenant programmer un virement à l'avance. Vous ajoutez
une fonction, et vous y recopiez la règle :

```python
def programmer_virement(montant, date):
    if montant > 50_000:
        return "Refusé : montant trop élevé"
    return f"Virement programmé pour le {date}"
```

Quelques semaines plus tard, la banque abaisse la limite à 30 000 €. Vous
modifiez `virer()`, mais vous oubliez `programmer_virement()`.

Un virement immédiat de 40 000 € est alors refusé, mais le même virement,
programmé pour demain, est accepté. Aucun message d'erreur ne s'affiche.

**Le problème : la règle est écrite à deux endroits.**

---

## Deuxième réflexe : écrire la règle une seule fois

Vous rangez les règles dans une classe, et chaque fonction s'en sert :

```python
class Config:
    def __init__(self):
        self.virement_max = 50_000
        self.taux_frais = 0.001
```

Pour changer la limite, il suffit maintenant de modifier une ligne de ce
fichier, puis de relancer le programme. Si cela vous convient, **vous pouvez
vous arrêter là** : le problème est réglé.

Mais la banque a une nouvelle exigence : changer la limite **sans fermer**,
pendant que le programme tourne. Faisons l'expérience avec deux services de la
banque, le guichet et les virements programmés :

```python
guichet = Config()
programmation = Config()

guichet.virement_max = 30_000

print(guichet.virement_max)        # 30000
print(programmation.virement_max)  # 50000  ← l'ancienne règle !
```

Surprenant ? Pourtant, Python a fait exactement ce qu'on lui a demandé. Une
classe est un modèle, et chaque `Config()` en fabrique
un **nouvel exemplaire**. C'est comme photocopier le règlement de la banque pour
chaque service : corriger une photocopie ne corrige pas les autres.

**Le problème : la règle est écrite une seule fois, mais elle existe en
plusieurs exemplaires.**

---

## Troisième réflexe : partager un seul exemplaire

Au lieu de donner une photocopie à chaque service, affichons **un seul
règlement au mur**, que tout le monde vient consulter.

Dans le code, les services ne fabriquent plus de configuration. Ils demandent
celle qui existe déjà :

```python
class Config:
    _instance = None  # le règlement affiché au mur, pas encore créé

    def __init__(self):
        self.virement_max = 50_000
        self.taux_frais = 0.001

    @classmethod
    def get_instance(cls):
        if cls._instance is None:   # première demande : on le crée
            cls._instance = cls()
        return cls._instance        # ensuite : on rend toujours le même
```

Refaisons exactement la même expérience :

```python
guichet = Config.get_instance()
programmation = Config.get_instance()

guichet.virement_max = 30_000

print(guichet.virement_max)        # 30000
print(programmation.virement_max)  # 30000  ← la même règle
```

`guichet` et `programmation` sont deux noms pour **le même objet**. Le modifier
d'un côté, c'est le modifier partout.

### Prenons un peu de recul

Les trois versions se ressemblent, mais elles ne protègent pas de la même erreur :

| Réflexe | La règle est écrite | La règle existe en mémoire | Ce qui peut mal tourner |
|---|---|---|---|
| 1. Dans chaque fonction | plusieurs fois | plusieurs fois | On oublie de modifier un endroit |
| 2. Dans une classe | **une fois** | plusieurs fois | Un changement en cours de route n'atteint pas tout le monde |
| 3. Dans un objet partagé | **une fois** | **une fois** | La règle est la même partout, mais voyez le prix plus bas |

```mermaid
flowchart LR
    subgraph R2["Deuxième réflexe"]
        G1[Guichet] --> C1["Config : 30 000"]
        P1[Programmation] --> C2["Config : 50 000"]
    end
    subgraph R3["Troisième réflexe"]
        G2[Guichet] --> C3["Config : 30 000"]
        P2[Programmation] --> C3
    end
```

---

## Bonne nouvelle : vous connaissez déjà le Singleton

Vous venez d'en écrire un. Un **Singleton**, c'est simplement une classe dont tout
le programme partage le même exemplaire.

Dans BankCore, cette classe s'appelle `ConfigManager`. L'idée est la même, et on
y lit une règle par son nom :

```python
from bankcore.config_manager import ConfigManager

config = ConfigManager.get_instance()
config.get("limits.max_transfer_amount")  # 50000.0
```

Le [vrai code](../../src/bankcore/config_manager.py) ajoute deux choses à notre
version : il peut lire certaines valeurs dans les variables d'environnement, et
il tient compte des programmes qui font plusieurs choses en même temps.

---

## Le prix à payer

Regardez la première ligne de `virer(source, destination, montant)`. Si la
fonction appelle `Config.get_instance()` à l'intérieur, rien ne l'indique ici :
il faut lire son contenu pour découvrir qu'elle dépend de la configuration. Et si
un test modifie la limite, le test suivant hérite de cette modification.

D'autres solutions existent :

| Solution | Avantage | Pourquoi pas aujourd'hui |
|---|---|---|
| Des variables dans un module `config.py` | La plus simple, et souvent suffisante en Python | Une classe permet de mieux contrôler le chargement des valeurs |
| Passer l'objet `config` en paramètre | La dépendance devient visible, les tests sont isolés | Il faut le transmettre partout, ce qui est lourd pour un si petit programme |
| **Le Singleton** | Un accès simple depuis n'importe où | Choisi, en acceptant son prix |

> **Le Singleton n'est pas la meilleure solution pour toujours. C'est une
> solution simple, suffisante pour le problème d'aujourd'hui.**

---

## Le Singleton : quand l'utiliser, quand l'éviter

Le Singleton fait deux promesses : il n'existe **qu'un seul exemplaire** de
l'objet, et **tout le programme peut y accéder**.

Avant de l'utiliser, posez-vous une question :

> **S'il existait deux exemplaires de cet objet, serait-ce une erreur ?**
>
> Si oui, le Singleton est envisageable. Si non, évitez-le.

### Là où il convient

| Objet | Pourquoi un seul exemplaire |
|---|---|
| La configuration | Deux versions des règles se contrediraient |
| Le journal des opérations | Toutes les opérations doivent se suivre au même endroit |
| La réserve de connexions à la base de données | Deux réserves ouvriraient trop de connexions |

Prenons le journal de la banque, qui numérote chaque opération :

```python
class Journal:
    _instance = None

    def __init__(self):
        self.lignes = []

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def noter(self, message):
        self.lignes.append(message)
        return f"n°{len(self.lignes)} : {message}"


print(Journal.get_instance().noter("Dépôt d'Alice"))   # n°1 : Dépôt d'Alice
print(Journal.get_instance().noter("Retrait de Bob"))  # n°2 : Retrait de Bob
```

Avec deux journaux, il y aurait deux opérations n°1. L'exemplaire unique a donc
un vrai sens pour la banque.

### Là où il faut l'éviter

**1. Pour ce qui appartient à une personne.** C'est l'erreur la plus grave.
Imaginons que l'on range le client connecté dans un Singleton :

```python
class ClientConnecte:
    _instance = None

    def __init__(self):
        self.nom = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance


ClientConnecte.get_instance().nom = "Alice"  # Alice se connecte
ClientConnecte.get_instance().nom = "Bob"    # Bob se connecte à son tour

# Alice demande son solde. Pour qui la banque la prend-elle ?
print(ClientConnecte.get_instance().nom)     # Bob
```

Alice voit le compte de Bob. Une banque a plusieurs clients en même temps : il
faut un objet par client, transmis à la fonction qui en a besoin.

**2. Pour éviter d'écrire un paramètre.** Comparez :

```python
def calculer_frais_cache(montant):
    return montant * Config.get_instance().taux_frais


def calculer_frais(montant, taux):
    return montant * taux


print(calculer_frais(1000, 0.001))  # 1.0
```

La seconde version dit tout ce dont elle a besoin et se teste en une ligne. Si
une valeur est facile à transmettre, transmettez-la.

**3. Pour partager entre plusieurs programmes.** Un Singleton est unique dans
**un** programme en cours d'exécution. Si la banque lance deux programmes, chacun
a le sien. Pour partager entre eux, il faut une ressource extérieure, comme une
base de données.

---

## À vous de jouer

Depuis la racine du projet, observez le partage en action, puis lancez les tests
du jour :

```bash
PYTHONPATH=src python -m bankcore.config_manager
PYTHONPATH=src python -m pytest tests/test_config_manager.py
```

**Exercice.** La banque limite désormais les retraits à 1 000 €. Ajoutez cette
règle à la classe `Config`, puis écrivez `retirer(compte, montant)`. Vérifiez
qu'en abaissant la limite à 500 € pendant l'exécution, un retrait de 800 € est
bien refusé.

<details>
<summary>Voir une solution</summary>

```python
class Config:
    _instance = None

    def __init__(self):
        self.virement_max = 50_000
        self.taux_frais = 0.001
        self.retrait_max = 1_000

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance


def retirer(compte, montant):
    if montant > Config.get_instance().retrait_max:
        return "Refusé : montant trop élevé"
    if compte["solde"] < montant:
        return "Refusé : solde insuffisant"
    compte["solde"] -= montant
    return "Retrait effectué"


alice = {"nom": "Alice", "solde": 5000}

print(retirer(alice, 800))  # Retrait effectué
Config.get_instance().retrait_max = 500
print(retirer(alice, 800))  # Refusé : montant trop élevé
```

</details>

---

## La suite

- **Demain :** la banque veut proposer plusieurs types de comptes, chacun avec
  ses propres règles. C'est le sujet du [jour 2](../jour-02/README.md).
- **Plus tard :** quand le prix du Singleton deviendra trop élevé, nous
  reviendrons sur cette décision au [jour 10](../jour-10/README.md).

[← Retour à l'accueil](../../README.md)
