# Jour 10 — Deux banques sous le même toit

*Principe découvert aujourd'hui : l'inversion des dépendances (DIP, le D de SOLID).*

## BankCore Jeunes

La banque se porte si bien qu'elle lance une seconde marque : BankCore Jeunes. Même
programme, mêmes serveurs, mais des règles plus prudentes. Un virement ne peut pas
y dépasser 500 €, contre 50 000 € dans la banque classique.

Ce ne sont que deux chiffres différents. La mise en service est prévue pour lundi.

Le lundi à neuf heures, les entreprises appellent : tous leurs virements de plus de
500 € sont refusés.

---

## L'addition du jour 1

Rappelez-vous le [jour 1](../jour-01/README.md). Pour que tout le monde suive les
mêmes règles, nous avons affiché un seul règlement au mur :

```python
class Config:
    _instance = None

    def __init__(self):
        self.virement_max = 50_000

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance


def virer(source, destination, montant):
    if montant > Config.get_instance().virement_max:
        return False
    if montant > source["solde"]:
        return False
    source["solde"] -= montant
    destination["solde"] += montant
    return True


acme = {"nom": "Acme", "solde": 100_000}
alice = {"nom": "Alice", "solde": 1_000}

Config.get_instance().virement_max = 500  # pour BankCore Jeunes

print(virer(acme, alice, 2_000))  # False
```

Le Singleton a fait exactement ce qu'il promettait : une seule règle, pour tout le
monde. C'était une qualité avec une banque. Avec deux, c'est un piège.

Et l'on se souvient du prix annoncé ce jour-là : en lisant
`virer(source, destination, montant)`, rien ne disait que la fonction dépendait du
règlement.

### Changer la règle, puis la remettre ?

On pourrait passer la limite à 500 avant chaque virement d'un jeune, et la rétablir
juste après. Mais si une erreur survient entre les deux, elle n'est jamais
rétablie. Et si deux clients font un virement au même instant, l'un des deux aura
la limite de l'autre.

---

## Donner à chacun son règlement

Plutôt que d'aller chercher le règlement au mur, le service de virement va le
**recevoir** à sa création :

```python
class Reglement:
    def __init__(self, virement_max):
        self.virement_max = virement_max


class ServiceVirement:
    def __init__(self, reglement):
        self.reglement = reglement

    def virer(self, source, destination, montant):
        if montant > self.reglement.virement_max:
            return False
        if montant > source["solde"]:
            return False
        source["solde"] -= montant
        destination["solde"] += montant
        return True


banque_classique = ServiceVirement(Reglement(50_000))
banque_jeunes = ServiceVirement(Reglement(500))

print(banque_classique.virer(acme, alice, 2_000))  # True
print(banque_jeunes.virer(alice, acme, 2_000))     # False
```

Les deux banques vivent côte à côte sans se gêner. Et la dépendance n'est plus
cachée : elle est écrite dans `__init__`, à la vue de tous.

Cette façon de faire porte un nom un peu solennel, l'**injection de dépendances**.
Elle veut simplement dire : n'allez pas chercher ce dont vous avez besoin,
on vous l'apporte.

---

## Et les SMS ?

Le service doit aussi prévenir le client. Le réflexe serait de créer l'envoi de SMS
directement à l'intérieur :

```python
class AlerteSms:
    def envoyer(self, message):
        print(f"SMS envoyé : {message}")


class VirementBavard:
    def __init__(self, reglement):
        self.reglement = reglement
        self.alerte = AlerteSms()  # choisi une fois pour toutes
```

Comment essayer ce code sans envoyer de vrais SMS, facturés à l'unité ? Et le jour
où la banque préfère les e-mails ?

Pensez à une lampe. Elle ne réclame pas une ampoule de telle marque, achetée dans
tel magasin. Elle indique seulement le **culot** qu'il lui faut. N'importe quelle
ampoule qui s'y visse convient.

Le service peut faire de même. Tout ce qu'il demande, c'est un objet qui sache
`envoyer(message)` :

```python
class ServiceVirement:
    def __init__(self, reglement, alerte):
        self.reglement = reglement
        self.alerte = alerte  # peu importe laquelle, si elle sait envoyer()

    def virer(self, source, destination, montant):
        if montant > self.reglement.virement_max or montant > source["solde"]:
            return False
        source["solde"] -= montant
        destination["solde"] += montant
        self.alerte.envoyer(f"{montant} € virés à {destination['nom']}")
        return True
```

Pour la vraie banque, on visse les SMS. Pour un essai, un simple carnet :

```python
class CarnetDEssai:
    def __init__(self):
        self.messages = []

    def envoyer(self, message):
        self.messages.append(message)


carnet = CarnetDEssai()
service = ServiceVirement(Reglement(500), carnet)
service.virer(acme, alice, 100)

print(carnet.messages)  # ['100 € virés à Alice']
```

Aucun SMS n'est parti, et l'on sait précisément ce qui aurait été envoyé.

---

## Qu'est-ce qui est « inversé » ?

Regardez dans quel sens vont les flèches :

```mermaid
flowchart LR
    subgraph Avant
        V1[Virement] --> S1[AlerteSms]
    end
    subgraph Après
        V2[Virement] --> B["Un objet qui sait envoyer()"]
        S2[AlerteSms] --> B
        C2[CarnetDEssai] --> B
    end
```

Avant, le virement s'adaptait à l'opérateur de SMS. Maintenant, il annonce son
besoin, et c'est à l'opérateur de s'y conformer. Le métier de la banque ne dépend
plus d'un détail technique : c'est le détail qui dépend du métier.

Deux idées se ressemblent, et on les confond souvent :

| | Ce que cela veut dire |
|---|---|
| **Injection** de dépendances | *Comment* : on apporte les objets de l'extérieur |
| **Inversion** des dépendances | *De quoi* : on dépend d'un besoin, pas d'un produit précis |

On peut faire l'une sans l'autre. Recevoir un `AlerteSms` et n'accepter que lui,
c'est de l'injection sans inversion.

---

## Quelqu'un doit bien visser l'ampoule

Si chaque service attend qu'on lui apporte tout, qui s'en charge ? Un seul endroit,
au démarrage du programme :

```python
def ouvrir_banque_jeunes(alerte):
    return ServiceVirement(Reglement(500), alerte)


def ouvrir_banque_classique(alerte):
    return ServiceVirement(Reglement(50_000), alerte)
```

C'est là, et là seulement, que l'on choisit les pièces. Pour savoir comment la
banque est montée, il n'y a qu'un endroit à lire.

### Faut-il jeter le Singleton ?

Pas forcément. Il reste pratique pour charger la configuration une seule fois. La
différence est dans l'usage : on le consulte **au démarrage**, à l'endroit où l'on
assemble, puis on transmet. Le reste du programme ignore son existence.

---

## L'assemblage dans BankCore

Dans le projet, c'est `BankContainer` qui réunit les pièces. Ouvrons nos deux
banques avec lui :

```python
from bankcore.account_factory import AccountFactory
from bankcore.container import BankContainer
from bankcore.protocols import FakeConfig, SpyAlertSystem


def ouvrir_banque(limite):
    config = FakeConfig({"limits.max_transfer_amount": limite})
    return BankContainer(config=config, alert_system=SpyAlertSystem())


client = AccountFactory.create("pro", "Acme", 100_000.0)
autre = AccountFactory.create("current", "Alice", 0.0)

for limite in (500.0, 50_000.0):
    virement = ouvrir_banque(limite).build_pipeline(log=False)
    print(limite, virement.transfer(client, autre, 2_000.0)["success"])

# 500.0 False
# 50000.0 True
```

`FakeConfig` et `SpyAlertSystem` sont l'équivalent de notre carnet d'essai : ils
remplacent la vraie configuration et les vraies alertes. Les besoins sont décrits
dans [protocols.py](../../src/bankcore/protocols.py), et l'assemblage se fait dans
[container.py](../../src/bankcore/container.py).

### Une injection en trompe-l'œil

Pendant longtemps, BankCore a cru appliquer ce principe. On pouvait lui fournir une
configuration, et un test le vérifiait : avec une limite de 50 €, un virement de
100 € était bien refusé.

Nous avons alors essayé l'inverse, une limite **plus haute** que celle par défaut.
Le virement a été refusé quand même. L'une des couches continuait à lire le
Singleton en cachette. Avec une limite basse, on ne voyait rien, puisqu'une autre
couche refusait déjà.

> **Pour vérifier qu'un réglage est vraiment pris en compte, essayez-le dans les
> deux sens.**

---

## Ce que cela coûte

- **Il faut tout transmettre.** C'est plus long à écrire qu'un appel direct.
- **On suit moins facilement le fil.** Devant `self.alerte.envoyer(...)`, il faut
  remonter jusqu'à l'assemblage pour savoir ce qui sera appelé.
- **Un constructeur à huit paramètres** devient pénible. C'est surtout un signal :
  la classe fait sans doute trop de choses, comme au [jour 6](../jour-06/README.md).

## Que faut-il injecter ?

> **Pourrais-je vouloir autre chose à cette place, ne serait-ce que pendant un
> test ?**

| Oui, apportez-le | Non, utilisez-le directement |
|---|---|
| La base de données | `round()`, `len()`, une liste |
| L'envoi de messages | Un calcul qui dépend seulement de ses paramètres |
| L'heure et le hasard | Une classe simple qui ne fait que porter des données |
| Un service sur Internet | |

Pour un petit script que vous lancez à la main, un appel direct suffit largement.

---

## À vous de jouer

Le guichet est ouvert de 9 h à 17 h :

```python
from datetime import datetime


def guichet_ouvert():
    return 9 <= datetime.now().hour < 17
```

Écrivez un test pour cette fonction... Il réussira le matin et échouera le soir !
Modifiez-la pour pouvoir vérifier ce qui se passe à 8 h, à 9 h et à 17 h, sans
attendre devant l'horloge.

<details>
<summary>Voir une solution</summary>

L'heure est une dépendance comme une autre. Il suffit de l'apporter :

```python
def heure_actuelle():
    return datetime.now().hour


def guichet_ouvert(horloge=heure_actuelle):
    return 9 <= horloge() < 17


print(guichet_ouvert(lambda: 8))   # False
print(guichet_ouvert(lambda: 9))   # True
print(guichet_ouvert(lambda: 17))  # False
```

En temps normal, on appelle `guichet_ouvert()` comme avant. Pendant un test, on
fournit une horloge arrêtée à l'heure voulue.

</details>

Les tests du jour montent la banque avec des pièces d'essai, sans toucher à la
configuration globale :

```bash
PYTHONPATH=src python -m pytest tests/test_dip.py
```

---

## SOLID en cinq questions

La deuxième semaine s'achève. Voici ce qu'il faut en garder :

| | Principe | La question à se poser |
|---|---|---|
| **S** | [Responsabilité unique](../jour-06/README.md) | Qui pourrait me demander de modifier cette classe ? |
| **O** | [Ouvert/fermé](../jour-07/README.md) | Puis-je ajouter sans modifier ce qui marche ? |
| **L** | [Substitution de Liskov](../jour-08/README.md) | Puis-je remplacer l'un par l'autre sans prévenir ? |
| **I** | [Ségrégation des interfaces](../jour-09/README.md) | A-t-on besoin de tout ce que je montre ? |
| **D** | Inversion des dépendances | Est-ce que je dépends d'un besoin, ou d'un produit ? |

Ce ne sont pas des lois. Un code qui les respecte toutes peut rester mauvais, et un
petit script qui les ignore peut être excellent. Servez-vous-en quand quelque chose
résiste, pour comprendre pourquoi.

---

## La suite

Chaque classe est maintenant bien conçue. Mais ouvrez le dossier du projet : une
vingtaine de fichiers y sont posés côte à côte, sans que l'on sache par où
commencer. Il est temps de dessiner un plan, au [jour 11](../jour-11/README.md).

[← Jour 9](../jour-09/README.md) · [Accueil](../../README.md)
