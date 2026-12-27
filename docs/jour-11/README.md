# Jour 11 — Trois guichets, une seule banque

*Architecture découverte aujourd'hui : l'architecture en couches.*

## Les 100 € de Bob

BankCore a maintenant une application mobile. Alice l'essaie aussitôt et envoie
100 € à Bob. L'écran affiche « Virement effectué ». Son solde a bien baissé.

Trois jours plus tard, Bob n'a toujours rien reçu.

Au guichet, pourtant, les virements fonctionnent très bien. C'est la même banque,
ce sont les mêmes comptes. Pourquoi l'application se tromperait-elle ?

---

## Chacun refait le virement à sa façon

Les comptes sont rangés dans des archives. On en sort une copie, on la modifie,
puis on la range :

```python
archives = {
    "A1": {"nom": "Alice", "solde": 500},
    "B1": {"nom": "Bob", "solde": 200},
}


def lire(numero):
    return dict(archives[numero])  # une copie du dossier


def enregistrer(numero, compte):
    archives[numero] = compte
```

Voici l'écran du guichet :

```python
def guichet(de, vers, montant):
    source, destination = lire(de), lire(vers)
    if montant > source["solde"]:
        return "Solde insuffisant"
    source["solde"] -= montant
    destination["solde"] += montant
    enregistrer(de, source)
    enregistrer(vers, destination)
    return "Virement effectué"
```

Et celui de l'application mobile, écrit par une autre équipe :

```python
def mobile(demande):
    source, destination = lire(demande["de"]), lire(demande["vers"])
    if demande["montant"] > source["solde"]:
        return {"statut": "refus"}
    source["solde"] -= demande["montant"]
    destination["solde"] += demande["montant"]
    enregistrer(demande["de"], source)
    return {"statut": "ok"}


print(mobile({"de": "A1", "vers": "B1", "montant": 100}))  # {'statut': 'ok'}
print(archives["A1"]["solde"], archives["B1"]["solde"])    # 400 200
```

Vous l'avez trouvé ? Le dossier de Bob a été modifié, mais jamais rangé.

L'équipe mobile connaît très bien les écrans. On lui a demandé, en plus, de savoir
faire un virement. Et bientôt, la banque installera des bornes dans les gares.

---

## Écrire le virement une fois pour toutes

Sortons-le des écrans :

```python
def effectuer_virement(de, vers, montant):
    source, destination = lire(de), lire(vers)
    if montant > source["solde"]:
        return False
    source["solde"] -= montant
    destination["solde"] += montant
    enregistrer(de, source)
    enregistrer(vers, destination)
    return True


def guichet(de, vers, montant):
    return "Virement effectué" if effectuer_virement(de, vers, montant) else "Refusé"


def mobile(demande):
    accepte = effectuer_virement(demande["de"], demande["vers"], demande["montant"])
    return {"statut": "ok" if accepte else "refus"}


print(mobile({"de": "A1", "vers": "B1", "montant": 100}))  # {'statut': 'ok'}
print(archives["A1"]["solde"], archives["B1"]["solde"])    # 300 300
```

Chaque écran ne fait plus que son métier : comprendre la demande, puis présenter la
réponse. Pour une petite application, **cette séparation suffit souvent**.

Il reste pourtant deux choses mêlées dans `effectuer_virement()` : une règle de la
banque (« le solde doit suffire ») et la façon de ranger les dossiers. Le jour où
l'on remplacera les archives par une vraie base de données, il faudra rouvrir le
code qui contient la règle.

---

## Un immeuble à quatre étages

Imaginez le siège de la banque :

| Étage | Qui y travaille | Son rôle | Son nom en architecture |
|---|---|---|---|
| 4 | L'accueil | Parler avec le client | **Présentation** |
| 3 | Le bureau des opérations | Suivre la procédure, étape par étape | **Application** |
| 2 | Le service des règles | Dire ce qui est permis | **Domaine** |
| 1 | Les archives | Ranger et retrouver | **Infrastructure** |

L'accueil ne descend jamais fouiller dans les archives. Il transmet la demande au
bureau des opérations, qui s'occupe du reste.

Voici le même immeuble, en code. D'abord les règles, qui ne connaissent que
l'argent :

```python
# --- Domaine ---
def virer(source, destination, montant):
    if montant > source["solde"]:
        return False
    source["solde"] -= montant
    destination["solde"] += montant
    return True
```

Puis les archives, qui rangent sans rien juger :

```python
# --- Infrastructure ---
class Archives:
    def __init__(self, dossiers):
        self.dossiers = dossiers

    def lire(self, numero):
        return dict(self.dossiers[numero])

    def enregistrer(self, numero, compte):
        self.dossiers[numero] = compte
```

Le bureau des opérations déroule la procédure :

```python
# --- Application ---
class Banque:
    def __init__(self, archives):
        self.archives = archives  # on les lui apporte, comme au jour 10

    def effectuer_virement(self, de, vers, montant):
        source = self.archives.lire(de)
        destination = self.archives.lire(vers)
        if not virer(source, destination, montant):
            return False
        self.archives.enregistrer(de, source)
        self.archives.enregistrer(vers, destination)
        return True
```

Et l'accueil traduit, dans un sens puis dans l'autre :

```python
# --- Présentation ---
def ecran_mobile(banque, demande):
    accepte = banque.effectuer_virement(demande["de"], demande["vers"], demande["montant"])
    return {"statut": "ok" if accepte else "refus"}


def borne_de_gare(banque, de, vers, montant):
    accepte = banque.effectuer_virement(de, vers, montant)
    return "BON VOYAGE" if accepte else "OPERATION REFUSEE"


banque = Banque(Archives({
    "A1": {"nom": "Alice", "solde": 500},
    "B1": {"nom": "Bob", "solde": 200},
}))

print(ecran_mobile(banque, {"de": "A1", "vers": "B1", "montant": 100}))  # {'statut': 'ok'}
print(borne_de_gare(banque, "A1", "B1", 9_000))                          # OPERATION REFUSEE
print(banque.archives.lire("B1")["solde"])                               # 300
```

La borne a demandé trois lignes. L'équipe qui l'a écrite n'a pas eu besoin de savoir
comment se fait un virement.

---

## La règle de l'immeuble

> **On s'adresse aux étages du dessous, jamais à ceux du dessus.**

Pourquoi tant de rigueur ? Voyez ce qui arrive quand une règle s'occupe d'affichage :

```python
def virer_et_afficher(source, montant):
    if montant > source["solde"]:
        return "<b>Solde insuffisant</b>"  # joli sur le site web


def envoyer_par_sms(message):
    return f"SMS : {message}"


print(envoyer_par_sms(virer_et_afficher({"solde": 10}, 50)))
# SMS : <b>Solde insuffisant</b>
```

Le service des règles a parlé la langue du site web. Le client reçoit des balises
sur son téléphone.

> **Ces étages ne sont pas les couches du jour 5.** On parle aussi d'architecture « en
> couches », mais un decorator est un manteau posé sur une opération, alors qu'un étage
> est une partie de l'immeuble. Le [jour 12](../jour-12/README.md) compare les deux.

### À quel étage ranger mon code ?

Demandez-vous ce qui pourrait le faire changer :

| Si ce code change parce que... | Il va dans |
|---|---|
| l'écran est redessiné | la présentation |
| une étape s'ajoute à la procédure | l'application |
| la banque modifie une règle | le domaine |
| on change de base de données | l'infrastructure |

C'est la question du [jour 6](../jour-06/README.md), posée cette fois à des dossiers
entiers.

---

## Le plan de BankCore

Le bureau des opérations se trouve dans
[use_cases.py](../../src/bankcore/application/use_cases.py). Chaque procédure y a sa
classe, appelée **cas d'usage** : `TransferUseCase`, `DepositUseCase`... Et
`BankApplicationService` les réunit derrière un seul comptoir :

```python
from bankcore.application.commands import CreateAccountCommand, TransferCommand
from bankcore.application.use_cases import BankApplicationService
from bankcore.container import BankContainer

service = BankApplicationService(BankContainer.build_for_testing())

alice = service.create_account(CreateAccountCommand("Alice", "current", 500.0, "demo"))
bob = service.create_account(CreateAccountCommand("Bob", "current", 200.0, "demo"))

demande = TransferCommand(alice.data["account_id"], bob.data["account_id"], 9_000.0, "demo")
reponse = service.transfer(demande)

print(reponse.success, reponse.error_code)  # False TRANSFER_REJECTED
```

La demande voyage dans un petit objet, une **commande**, et la réponse dans un
autre. Aucun des deux ne parle d'écran. Une page web, une application ou une borne
peuvent les utiliser sans rien changer.

### Où sont les autres étages ?

Si vous ouvrez [src/bankcore](../../src/bankcore), vous trouverez bien les dossiers
`presentation`, `application`, `domain` et `infrastructure`. Mais les fichiers des dix
premiers jours sont restés à l'extérieur : les déplacer aurait cassé tout le code
qui les utilise. Voici à quel étage ils habitent en réalité :

| Étage | Fichiers restés à la racine |
|---|---|
| Domaine | `account.py`, `fee_strategy.py`, `transaction_history.py`, `events.py` |
| Application | `transaction_service.py`, `transaction_decorators.py`, `account_factory.py` |
| Infrastructure | `config_manager.py`, `alert_system.py` |

Certains se discutent, et c'est normal. Un vrai projet qui a grandi ressemble plus
souvent à cela qu'à un schéma parfait.

---

## Le prix des étages

- **Une petite nouveauté traverse tout l'immeuble.** Ajouter un champ à l'écran peut
  demander de toucher à quatre fichiers.
- **Certains étages ne font parfois que passer le message.** Si toutes vos fonctions
  d'application se contentent d'en appeler une autre, un étage est de trop.
- **Le plan ne se défend pas tout seul.** Rien n'empêche Python d'importer les
  archives depuis l'accueil. BankCore a des tests pour surveiller une partie de ces
  règles.

Les étages valent la peine dès que la même opération est demandée depuis plusieurs
endroits, ou que plusieurs personnes travaillent sur le projet. Pour un script qui
lit un fichier et affiche un total, une seule pièce suffit.

---

## À vous de jouer

La borne de gare doit maintenant accepter les dépôts. Ajoutez la règle « un dépôt
doit être positif », la procédure et l'écran, **chacun à son étage**.

<details>
<summary>Voir une solution</summary>

```python
# --- Domaine ---
def deposer(compte, montant):
    if montant <= 0:
        return False
    compte["solde"] += montant
    return True


# --- Application ---
class BanqueAvecDepot(Banque):
    def effectuer_depot(self, numero, montant):
        compte = self.archives.lire(numero)
        if not deposer(compte, montant):
            return False
        self.archives.enregistrer(numero, compte)
        return True


# --- Présentation ---
def borne_depot(banque, numero, montant):
    return "MERCI" if banque.effectuer_depot(numero, montant) else "MONTANT INVALIDE"


banque = BanqueAvecDepot(Archives({"A1": {"nom": "Alice", "solde": 500}}))

print(borne_depot(banque, "A1", 50))         # MERCI
print(borne_depot(banque, "A1", -50))        # MONTANT INVALIDE
print(banque.archives.lire("A1")["solde"])   # 550
```

Les archives n'ont pas bougé : elles savaient déjà ranger un compte.

</details>

Les tests du jour interrogent la banque comme le ferait un écran, à travers ses cas
d'usage :

```bash
PYTHONPATH=src python -m pytest tests/test_layered_architecture.py
```

---

## La suite

Un détail vous a peut-être gêné : les archives sont tout en bas, donc tout
l'immeuble repose sur elles. Une banque devrait-elle vraiment être bâtie sur sa base
de données ? Le [jour 12](../jour-12/README.md) redessine le plan autour de ce qui
compte le plus.

[← Jour 10](../jour-10/README.md) · [Accueil](../../README.md)
