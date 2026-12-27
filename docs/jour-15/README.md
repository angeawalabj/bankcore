# Jour 15 — La banque qui parlait trop de langues

*Architecture découverte aujourd'hui : l'architecture hexagonale, ou « ports et adapters ».*

## Virer de l'argent par SMS

Madame Petit n'a pas de smartphone. Elle aimerait pourtant envoyer de l'argent à son
petit-fils sans prendre le bus jusqu'à l'agence. BankCore lui propose une solution
simple : envoyer un SMS.

```text
VIR B1 100
```

La même semaine, une boutique en ligne veut elle aussi déclencher des virements. Son
logiciel envoie des messages d'un tout autre genre, avec des montants **en centimes** :

```text
{"from": "A1", "to": "B1", "amount": 10000}
```

Deux nouveaux clients, deux nouvelles langues. Comment les accueillir ?

---

## La banque apprend toutes les langues

Le virement existe déjà. On se dit qu'il suffit de lui apprendre à reconnaître chaque
visiteur :

```python
soldes = {"A1": 500, "B1": 200}


def virer(canal, message):
    if canal == "guichet":
        de, vers, montant = message
    elif canal == "sms":
        de = message["compte"]
        _, vers, montant = message["texte"].split()
        montant = float(montant)
    elif canal == "boutique":
        de, vers, montant = message["from"], message["to"], message["amount"]
    if montant > soldes[de]:
        return "refusé"
    soldes[de] -= montant
    soldes[vers] += montant
    return "accepté"


print(virer("guichet", ("A1", "B1", 100)))                            # accepté
print(virer("boutique", {"from": "A1", "to": "B1", "amount": 10000}))  # refusé
```

La boutique voulait virer 100 €, et la banque a compris 10 000 €. On a oublié les
centimes. Un développeur pressé ajoute la conversion... une ligne trop bas :

```python
def virer(canal, message):
    if canal == "guichet":
        de, vers, montant = message
    elif canal == "sms":
        de = message["compte"]
        _, vers, montant = message["texte"].split()
        montant = float(montant)
    elif canal == "boutique":
        de, vers, montant = message["from"], message["to"], message["amount"]
    montant = montant / 100  # les centimes de la boutique
    if montant > soldes[de]:
        return "refusé"
    soldes[de] -= montant
    soldes[vers] += montant
    return "accepté"


soldes = {"A1": 500, "B1": 200}
print(virer("boutique", {"from": "A1", "to": "B1", "amount": 10000}), soldes)
# accepté {'A1': 400.0, 'B1': 300.0}

print(virer("guichet", ("A1", "B1", 100)), soldes)
# accepté {'A1': 399.0, 'B1': 301.0}
```

La boutique est satisfaite. Mais au guichet, un virement de 100 € n'en déplace plus
qu'**un**.

L'erreur est petite. Ce qui inquiète, c'est l'endroit : pour accueillir une boutique, il
a fallu ouvrir le code qui déplace l'argent de tout le monde.

---

## Un interprète à chaque porte

Une conférence internationale n'exige pas des orateurs qu'ils parlent vingt langues. Ils
en parlent une seule, et des interprètes traduisent.

La banque fixe donc **sa** façon de recevoir une demande :

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class DemandeDeVirement:
    de: str
    vers: str
    euros: float


class Banque:
    def __init__(self, archives):
        self.archives = archives

    def virer(self, demande):
        if demande.euros > self.archives.lire(demande.de):
            return False
        self.archives.ecrire(demande.de, self.archives.lire(demande.de) - demande.euros)
        self.archives.ecrire(demande.vers, self.archives.lire(demande.vers) + demande.euros)
        return True


class ArchivesEnMemoire:
    def __init__(self, soldes):
        self.soldes = soldes

    def lire(self, numero):
        return self.soldes[numero]

    def ecrire(self, numero, solde):
        self.soldes[numero] = solde
```

*(Pour rester court, nous laissons de côté l'Unit of Work du
[jour 14](../jour-14/README.md).)*

Chaque porte reçoit ensuite son interprète. Il traduit la demande, puis la réponse :

```python
class PorteSMS:
    def __init__(self, banque, annuaire):
        self.banque = banque
        self.annuaire = annuaire  # à qui appartient ce téléphone ?

    def recevoir(self, telephone, texte):
        _, vers, montant = texte.split()
        demande = DemandeDeVirement(self.annuaire[telephone], vers, float(montant))
        return "Virement effectue" if self.banque.virer(demande) else "Virement refuse"


class PorteBoutique:
    def __init__(self, banque):
        self.banque = banque

    def recevoir(self, message):
        demande = DemandeDeVirement(message["from"], message["to"], message["amount"] / 100)
        return {"status": 200 if self.banque.virer(demande) else 422}


banque = Banque(ArchivesEnMemoire({"A1": 500, "B1": 200}))
sms = PorteSMS(banque, annuaire={"06 11": "A1"})
boutique = PorteBoutique(banque)

print(boutique.recevoir({"from": "A1", "to": "B1", "amount": 10000}))  # {'status': 200}
print(sms.recevoir("06 11", "VIR B1 100"))                             # Virement effectue
print(sms.recevoir("06 11", "VIR B1 9000"))                            # Virement refuse
print(banque.archives.soldes)  # {'A1': 300.0, 'B1': 400.0}
```

La division par 100 se trouve chez la boutique, et nulle part ailleurs. Même mal écrite,
elle ne pourrait tromper que la boutique.

Et la classe `Banque` ne contient plus le mot « SMS », ni « centimes », ni aucun `if` sur
la provenance.

---

## Des prises tout autour

Regardez ce que nous avons des deux côtés de la banque. À gauche, des interprètes pour
ceux qui **demandent** quelque chose. À droite, depuis le [jour 12](../jour-12/README.md),
des adapters pour les services dont la banque **a besoin**.

C'est la même idée, appliquée partout : la banque choisit la forme de ses prises, et le
monde extérieur s'y branche.

```mermaid
graph LR
    SMS["SMS"] --> E(["virer une somme"])
    SHOP["Boutique"] --> E
    NUIT["Tâche de nuit"] --> E
    TEST["Tests"] --> E
    E --> B{{"BANQUE<br/>règles et opérations"}}
    B --> S1(["ranger un compte"])
    B --> S2(["prévenir un client"])
    S1 --> SQL["SQLite"]
    S1 --> MEM["Mémoire"]
    S2 --> MSG["Opérateur SMS"]

    style B fill:#d4a017,color:#000
```

Les prises s'appellent des **ports**, ce qui s'y branche des **adapters**, et l'ensemble
l'**architecture hexagonale**. Pourquoi un hexagone ? Pour avoir la place de dessiner
plusieurs prises autour. Le chiffre six n'a aucune importance.

*(Dans ce dessin, les flèches indiquent qui appelle qui. Au jour 12, elles indiquaient qui
connaît qui.)*

### Qui passe le coup de fil ?

Les deux côtés ne sont pas tout à fait symétriques. Pour les distinguer, demandez-vous
**qui appelle l'autre** :

| | Côté gauche | Côté droit |
|---|---|---|
| Qui appelle ? | L'extérieur appelle la banque | La banque appelle l'extérieur |
| Exemples | SMS, boutique, tests | Base de données, opérateur SMS |
| L'adapter | traduit une demande, puis appelle la banque | se conforme au cahier des charges de la banque |
| On dit aussi | port **primaire** | port **secondaire** |

Le SMS apparaît des deux côtés, et ce n'est pas une erreur. Quand Madame Petit écrit à la
banque, il est à gauche. Quand la banque prévient Bob, il est à droite. Ce n'est pas la
technologie qui décide du côté, c'est le sens de l'appel.

### Couches, Clean, hexagonale : trois plans ?

C'est plutôt trois façons de regarder le même bâtiment :

| Architecture | La question qu'elle pose |
|---|---|
| En couches (jour 11) | Quel est le rôle de ce code ? |
| Clean (jour 12) | Qui a le droit de connaître qui ? |
| Hexagonale (jour 15) | Par où entre-t-on, et par où sort-on ? |

Une application peut respecter les trois à la fois, et c'est ce que BankCore essaie de
faire. Dans un projet, personne ne vous demandera de choisir un camp : on vous demandera
où ranger un fichier.

---

## Les tests ont leur propre porte

Les tests sont des visiteurs comme les autres. Ils entrent par la gauche, et l'on branche
à droite des archives en mémoire. La banque complète fonctionne alors sans écran, sans
téléphone et sans base de données :

```python
def test_un_virement_refuse_ne_change_rien():
    archives = ArchivesEnMemoire({"A1": 50, "B1": 0})
    accepte = Banque(archives).virer(DemandeDeVirement("A1", "B1", 100))
    assert not accepte
    assert archives.soldes == {"A1": 50, "B1": 0}


test_un_virement_refuse_ne_change_rien()
print("test réussi")  # test réussi
```

C'est aussi une bonne façon de vérifier votre plan :

> **Puis-je faire fonctionner toute la banque sans écran et sans base de données ?**

Si la réponse est non, quelque chose de l'extérieur s'est glissé au centre.

---

## Le plafond caché dans une porte

Un téléphone se vole facilement. La banque décide qu'on ne peut pas virer plus de 50 €
par message. On l'écrit là où arrivent les messages :

```python
class PorteSMSPlafonnee(PorteSMS):
    def recevoir(self, telephone, texte):
        if float(texte.split()[2]) > 50:
            return "Virement refuse"
        return super().recevoir(telephone, texte)
```

Six mois plus tard, une autre équipe ajoute WhatsApp. Elle écrit une belle porte, bien
traduite, et ne sait rien de cette limite. Le voleur, lui, la découvre vite.

« 50 € au maximum par message » n'est pas une traduction, c'est une **règle de la
banque**. Elle doit donc rejoindre le centre. L'interprète indique par quel moyen la
demande est arrivée, et la banque décide :

```python
@dataclass(frozen=True)
class DemandeSignee(DemandeDeVirement):
    par_message: bool = False


class BanquePrudente(Banque):
    PLAFOND_PAR_MESSAGE = 50

    def virer(self, demande):
        if demande.par_message and demande.euros > self.PLAFOND_PAR_MESSAGE:
            return False
        return super().virer(demande)


banque = BanquePrudente(ArchivesEnMemoire({"A1": 500, "B1": 200}))
print(banque.virer(DemandeSignee("A1", "B1", 100, par_message=True)))   # False
print(banque.virer(DemandeSignee("A1", "B1", 100, par_message=False)))  # True
```

`par_message` ne nomme aucune technologie : SMS, WhatsApp ou ce qui viendra ensuite sont
concernés de la même façon.

Pour savoir de quel côté ranger un `if`, demandez-vous :

> **Si j'ouvre une nouvelle porte demain, faudra-t-il recopier ce `if` ?**

Oui : c'est une règle, elle va au centre. Non : c'est de la traduction, elle reste à la
porte.

---

## Dans BankCore

Trois portes donnent sur la même banque, dans
[presentation](../../src/bankcore/presentation).

**La porte des programmes.** [BankAPIHandler](../../src/bankcore/presentation/api_handler.py)
parle comme un site web, avec des codes de réponse :

```python
from bankcore.application.use_cases import BankApplicationService
from bankcore.container import BankContainer
from bankcore.infrastructure.persistence.in_memory_repository import InMemoryAccountRepository
from bankcore.presentation.api_handler import BankAPIHandler

archives = InMemoryAccountRepository()
service = BankApplicationService(BankContainer.build_for_testing(), registry=archives)
api = BankAPIHandler(service)

cree = api.create_account(
    {"owner_name": "Alice", "account_type": "savings", "initial_deposit": 1000}
)
numero = cree.body["account_id"]

print(cree.status_code)                                    # 201
print(api.get_account("INCONNU").status_code)              # 404
print(api.deposit(numero, {"amount": "abc"}).status_code)  # 422
```

Il n'y a pas de vrai serveur derrière : c'est l'interprète seul. Le jour où l'on
installera un serveur web, il n'aura plus qu'à lui transmettre les messages.

**La porte de l'horloge.** Personne ne clique pour verser les intérêts.
[InterestScheduler](../../src/bankcore/presentation/scheduler.py) entre à heure fixe, et
utilise la même banque que les autres :

```python
from bankcore.presentation.scheduler import InterestScheduler

rapport = InterestScheduler(service, archives).run()
print(rapport.accounts_processed, rapport.total_credited)  # 1 25.0
print(api.get_account(numero).body["balance"])             # 1025.0
```

Les intérêts versés par l'horloge sont aussitôt visibles depuis l'API. Et si l'horloge sonne
deux fois ? C'est courant : une machine redémarre, une tâche est relancée. La première version
versait alors les intérêts annuels une seconde fois. Maintenant, chaque versement est noté avec
son année, en même temps que le solde :

```python
rapport = InterestScheduler(service, archives).run()
print(rapport.accounts_processed, rapport.accounts_skipped)  # 0 1
print(api.get_account(numero).body["balance"])               # 1025.0
```

**La porte des tests.** [TestDriver](../../src/bankcore/presentation/test_driver.py)
permet d'écrire un scénario avec des prénoms :

```python
from bankcore.presentation.test_driver import TestDriver

banque = TestDriver.create()
banque.create_account("Alice", "current", 500.0)
banque.create_account("Bob", "current", 200.0)
banque.transfer("Alice", "Bob", 100.0)
print(banque.balance("Alice"), banque.balance("Bob"))  # 400.0 300.0
```

### Le virement qui n'était pas un nombre

Une porte traduit, mais le centre reste responsable de ses règles. BankCore l'a appris
avec un montant étrange : `"nan"`, pour *not a number*. Python sait le transformer en
nombre, et il répond « faux » à toutes les comparaisons :

```python
montant = float("nan")
print(montant <= 0, montant > 500)  # False False
```

Ni négatif, ni supérieur au solde : le virement était accepté, et les deux soldes
devenaient `nan`. On aurait pu réparer l'API. Mais la porte suivante aurait eu le même
problème, donc la règle est écrite au centre, dans
[amounts.py](../../src/bankcore/domain/amounts.py). Toutes les portes en profitent :

```python
print(api.deposit(numero, {"amount": "nan"}).status_code)  # 422
```

### Ce qu'il reste à améliorer

- **L'horloge a une clé des archives.** Pour trouver les comptes épargne,
  `InterestScheduler` interroge le Repository lui-même au lieu de le demander à la banque.
  Une porte d'entrée ne devrait pas connaître la réserve.
- **Une prise n'est pas branchée.** `NotificationPort`, prévu pour prévenir les clients,
  n'a encore aucun adapter.

---

## Le prix des prises

- **Une traduction à l'entrée, une autre à la sortie.** Pour chaque porte, il faut écrire
  et tester ces quelques lignes.
- **Un détour pour le lecteur.** Entre le SMS et le virement, on traverse plusieurs
  fichiers.
- **Des ports pour rien.** Si votre application n'a qu'un écran et n'en aura jamais
  d'autre, une séparation en couches suffit.

L'hexagone devient intéressant à partir de la deuxième porte, ou dès que vos tests ont
besoin de se passer de la base de données. La deuxième porte est d'ailleurs souvent...
celle des tests.

---

## À vous de jouer

Une entreprise veut payer ses salariés. Chaque mois, elle envoie un fichier :

```text
ACME;A1;2000
ACME;B1;1800
ACME;C1;9000
```

Ouvrez-lui une porte. Elle doit rendre un compte rendu, ligne par ligne, et un refus ne
doit pas arrêter les salaires suivants. Vous n'avez pas le droit de toucher à `Banque`.

<details>
<summary>Voir une solution</summary>

```python
class PorteFichier:
    def __init__(self, banque):
        self.banque = banque

    def recevoir(self, contenu):
        compte_rendu = []
        for ligne in contenu.split():
            de, vers, euros = ligne.split(";")
            accepte = self.banque.virer(DemandeDeVirement(de, vers, float(euros)))
            compte_rendu.append(f"{vers} : {'payé' if accepte else 'REFUSÉ'}")
        return compte_rendu


banque = Banque(ArchivesEnMemoire({"ACME": 5_000, "A1": 0, "B1": 0, "C1": 0}))

for ligne in PorteFichier(banque).recevoir("ACME;C1;9000\nACME;A1;2000\nACME;B1;1800"):
    print(ligne)
# C1 : REFUSÉ
# A1 : payé
# B1 : payé
```

Le refus est placé en premier dans l'essai : c'est la seule façon de voir que les
salaires suivants passent quand même.

Et si l'entreprise exigeait « tous les salaires, ou aucun » ? Ce ne serait plus une
affaire de traduction. Il faudrait une nouvelle opération dans la banque, avec l'Unit of
Work d'hier.

</details>

Les tests du jour vérifient que chaque porte obtient les mêmes réponses :

```bash
PYTHONPATH=src python -m pytest tests/test_hexagonal_architecture.py
```

---

## Trois architectures, et après ?

En couches, Clean, hexagonale : n'y en a-t-il que trois ? Non, et il n'existe même pas de
liste officielle. Mais comme pour les patterns du [jour 5](../jour-05/README.md), une même
question se cache derrière toutes :

> **Comment découper le système pour pouvoir en changer une partie sans casser le reste ?**

« Découper le système » peut vouloir dire plusieurs choses. C'est pourquoi les architectures
ne sont pas toutes concurrentes :

| La question posée | Quelques réponses | Dans le parcours |
|---|---|---|
| Comment ranger le code ? | En couches, Clean, hexagonale | Jours 11, 12 et 15 |
| En combien de programmes ? | Monolithe, microservices | Jour 16 |
| Comment se parlent-ils ? | Demande et réponse, événements | Jours 16 et 18 |
| Comment garder l'information ? | Base partagée, Event Sourcing, CQRS | Jours 21 et 22 |

On choisit donc une réponse **par ligne**, et non une seule architecture pour tout. Un
microservice peut très bien être hexagonal à l'intérieur.

Et les jours 13 et 14 ? La modélisation d'une base et le Repository ne sont pas des
architectures. Ils règlent un point précis, celui des données, dont toutes les
architectures ont besoin.

Les autres noms que vous croiserez, comme MVC, serverless ou monolithe modulaire, sont
présentés avec leur question dans la [carte des architectures](../architectures.md).

---

## La suite

Voilà quinze jours que toute la banque tient dans un seul programme. Mais les équipes
grandissent : pour corriger une faute dans un écran de compte, il faut désormais arrêter
aussi les virements. Au [jour 16](../jour-16/README.md), on se demande s'il faut couper la
banque en deux.

[← Jour 14](../jour-14/README.md) · [Accueil](../../README.md)
