# Jour 16 — Faut-il couper la banque en deux ?

*Architecture découverte aujourd'hui : les microservices.*

## Une faute d'orthographe un jour de paie

Vendredi 28, jour des salaires. L'équipe des comptes corrige une faute sur un écran :
« Vos comtes » devient « Vos comptes ». Pour mettre la correction en ligne, on redémarre la
banque. Comme elle tient dans **un seul programme**, les virements s'arrêtent aussi. Des
milliers de salaires attendent, à cause d'une lettre.

L'équipe des virements est furieuse. Elle fait une proposition radicale : « Coupons la
banque en deux. Vous d'un côté, nous de l'autre. »

---

## Deux équipes, un seul tiroir

La première idée consiste à séparer le code, en laissant les données où elles sont. Tout le
monde sait déjà les lire :

```python
base = {
    "A1": {"nom": "Alice", "solde": 500},
    "B1": {"nom": "Bob", "solde": 200},
}


# --- Équipe des comptes ---
def afficher(numero):
    compte = base[numero]
    return f"{compte['nom']} : {compte['solde']} €"


# --- Équipe des virements ---
def virer(de, vers, montant):
    if montant > base[de]["solde"]:
        return False
    base[de]["solde"] -= montant
    base[vers]["solde"] += montant
    return True


print(virer("A1", "B1", 100), afficher("A1"))  # True Alice : 400 €
```

Chaque équipe livre quand elle veut. Un mois plus tard, celle des comptes décide de compter
en centimes, comme nous en parlions au [jour 13](../jour-13/README.md). Elle adapte son
écran, teste, et met en ligne :

```python
for compte in base.values():
    compte["solde_centimes"] = compte.pop("solde") * 100


def afficher(numero):
    compte = base[numero]
    return f"{compte['nom']} : {compte['solde_centimes'] / 100:.0f} €"


print(afficher("A1"))  # Alice : 400 €

try:
    virer("A1", "B1", 100)
except KeyError as erreur:
    print("virement impossible :", erreur)  # virement impossible : 'solde'
```

L'équipe des comptes n'a touché qu'à ses fichiers, et les virements sont tombés. Les deux
programmes sont séparés, mais toujours attachés par le tiroir qu'ils partagent. On a gardé
le problème du début, et il est devenu plus difficile à voir.

---

## Chacun ses données, et l'on demande

Dans un restaurant, le serveur n'entre pas dans la cuisine ouvrir les placards. Il passe
une commande, et la cuisine s'organise comme elle veut.

Le service des comptes devient donc le **seul** à toucher aux comptes. Les autres lui
envoient un message, sous forme de texte, et reçoivent un texte en réponse :

```python
import json


class ServiceComptes:
    def __init__(self):
        self._centimes = {"A1": 50_000, "B1": 20_000}  # son affaire, et la sienne seule

    def recevoir(self, message):
        demande = json.loads(message)
        numero, centimes = demande["compte"], int(demande.get("euros", 0) * 100)

        if demande["action"] == "debiter":
            if centimes > self._centimes[numero]:
                return json.dumps({"ok": False, "raison": "solde insuffisant"})
            self._centimes[numero] -= centimes
        elif demande["action"] == "crediter":
            self._centimes[numero] += centimes

        return json.dumps({"ok": True, "solde": self._centimes[numero] / 100})
```

Entre les deux programmes, il y a désormais un réseau. Le nôtre compte les messages, et peut
tomber en panne sur commande :

```python
class Reseau:
    def __init__(self, service, panne_au_message=None):
        self.service = service
        self.panne_au_message = panne_au_message
        self.messages = 0

    def demander(self, **demande):
        self.messages += 1
        if self.messages == self.panne_au_message:
            raise ConnectionError("le service ne répond pas")
        return json.loads(self.service.recevoir(json.dumps(demande)))


class ServiceVirements:
    def __init__(self, comptes):
        self.comptes = comptes
        self.journal = []  # ses données à lui

    def virer(self, de, vers, euros):
        debit = self.comptes.demander(action="debiter", compte=de, euros=euros)
        if not debit["ok"]:
            return debit["raison"]
        self.comptes.demander(action="crediter", compte=vers, euros=euros)
        self.journal.append((de, vers, euros))
        return "effectué"


comptes = ServiceComptes()
virements = ServiceVirements(Reseau(comptes))

print(virements.virer("A1", "B1", 100))    # effectué
print(virements.virer("A1", "B1", 9_000))  # solde insuffisant
print(Reseau(comptes).demander(action="lire", compte="A1"))  # {'ok': True, 'solde': 400.0}
```

Le service des comptes compte en centimes, et celui des virements ne l'a jamais su. Demain,
il pourra changer encore, tant que ses messages gardent la même forme.

Deux programmes autonomes, chacun avec ses données, qui se parlent par messages : ce sont
des **microservices**. Celui des comptes peut redémarrer sans que l'on touche à l'autre.

### Demander, pas dicter

Remarquez la forme de la demande : « débite 100 € ». Nous aurions pu écrire « le nouveau
solde est 400 € ». C'est plus court, et dangereux :

```python
solde = {"A1": 500}

lu_par_carte = solde["A1"]    # deux programmes lisent au même instant
lu_par_virement = solde["A1"]

solde["A1"] = lu_par_carte - 50
solde["A1"] = lu_par_virement - 100
print(solde["A1"])  # 400
```

Alice a dépensé 150 € et n'en a perdu que 100. Celui qui possède la donnée doit aussi faire
le calcul et vérifier la règle. Les autres expriment une intention.

---

## Ce que la coupure a cassé

Débranchons maintenant le réseau, entre le débit et le crédit :

```python
comptes = ServiceComptes()
virements = ServiceVirements(Reseau(comptes, panne_au_message=2))

try:
    virements.virer("A1", "B1", 100)
except ConnectionError as erreur:
    print(erreur)  # le service ne répond pas

lecture = Reseau(comptes)
print([lecture.demander(action="lire", compte=c)["solde"] for c in ("A1", "B1")])  # [400.0, 200.0]
```

Vous reconnaissez cette image : les 100 € du [jour 14](../jour-14/README.md) viennent de
s'évaporer une seconde fois. L'Unit of Work ne peut plus nous sauver, car elle signait dans
**une** base. Ici, chaque message est signé séparément.

Et la panne pose une question plus gênante encore. « Pas de réponse » veut-il dire que le
crédit n'a pas eu lieu, ou qu'il a eu lieu et que la réponse s'est perdue ? Si l'on
recommence, on risque de payer Bob deux fois.

Voilà ce que l'on achète en coupant un programme en deux :

| Dans un seul programme | Entre deux services |
|---|---|
| Un appel de fonction aboutit toujours | Un message peut se perdre, ou arriver deux fois |
| Il prend moins d'une microseconde | Il prend souvent mille fois plus de temps, ou davantage |
| Une transaction couvre tout | Chacun signe pour soi |
| Une erreur se lit dans un seul journal | Il faut suivre la demande de service en service |

La seconde moitié du parcours répond en grande partie à cette colonne de droite.

---

## Et sans couper ?

Revenons au vendredi. Que voulait-on, au juste ? Que deux équipes puissent avancer sans se
gêner. Il existe un chemin intermédiaire : le **monolithe modulaire**.

On garde un seul programme, mais avec des cloisons. Chaque module a ses données et une
entrée officielle, et personne ne passe par la fenêtre. BankCore sait déjà faire respecter
ce genre de règle, avec le test du [jour 12](../jour-12/README.md) qui surveille les
`import`.

Reste le redémarrage. Beaucoup d'équipes le règlent sans rien couper : elles font tourner
deux copies du programme, et les remplacent l'une après l'autre.

| | Monolithe | Monolithe modulaire | Microservices |
|---|---|---|---|
| Les équipes se gênent | Souvent | Peu | Peu |
| Livrer séparément | Non | Non | **Oui** |
| Une transaction pour tout | **Oui** | **Oui** | Non |
| Pannes du réseau entre modules | Aucune | Aucune | À prévoir partout |
| Ce qu'il faut savoir gérer | Un programme | Un programme et des cloisons | Des serveurs, un réseau, une surveillance |

Dans notre histoire, le monolithe modulaire aurait sans doute suffi. Il a un autre
avantage : si l'on doit vraiment couper un jour, on coupe **le long des cloisons**.

---

## Où passer le couteau ?

Une bonne coupure se reconnaît à ce que l'on n'entend pas : les deux côtés se parlent peu.
Pour la trouver, imaginez l'un des deux en panne :

> **Si ce service s'arrête, l'autre peut-il encore faire son travail ?**

Les SMS envoyés aux clients passent le test : sans eux, on peut toujours virer de l'argent,
et prévenir plus tard. C'est un excellent premier service à sortir.

Les comptes et les virements échouent : sans les comptes, aucun virement n'est possible. Les
séparer, c'est couper là où passent le plus de messages.

---

## Dans BankCore

C'est pourtant là que BankCore a coupé. Pour apprendre, c'est un choix intéressant : toutes
les difficultés apparaissent aussitôt. Pour une vraie banque, commencez ailleurs.

Les deux services se trouvent dans [services](../../src/bankcore/services). Aujourd'hui, le
réseau est simulé, comme le nôtre. Ils deviendront de vrais programmes séparés au
[jour 19](../jour-19/README.md) :

```python
from bankcore.services.account_service.service import AccountService
from bankcore.services.shared.service_client import ServiceRegistry
from bankcore.services.transaction_service.service import TransactionMicroservice

annuaire = ServiceRegistry()
comptes = annuaire.register("account-service", AccountService().handle)
virements = annuaire.register("transaction-service", TransactionMicroservice(comptes).handle)

alice = comptes.post("/accounts", {"owner_name": "Alice", "initial_deposit": 500}).body["account_id"]
bob = comptes.post("/accounts", {"owner_name": "Bob", "initial_deposit": 200}).body["account_id"]

comptes.reset_stats()
reponse = virements.post(
    "/transfers", {"from_account_id": alice, "to_account_id": bob, "amount": 100}
)
print(reponse.status_code, comptes.call_count)  # 200 3
```

`ServiceRegistry` est l'annuaire : on y demande un service par son nom, sans connaître son
adresse. Et le dernier chiffre confirme notre remarque sur la coupure : **trois messages
pour un seul virement**. Un pour vérifier que Bob peut recevoir l'argent, un pour débiter Alice,
un pour créditer Bob.

### Les règles perdues dans le déménagement

En passant d'un programme à deux, il a fallu réécrire les contrôles du virement de l'autre
côté. Deux ont été oubliés.

Le premier refusait de virer un compte vers lui-même. Sans lui, le service lisait deux fois
500 €, écrivait 400 au départ, puis 600 à l'arrivée. C'était le même compte : Alice venait
de **gagner 100 €**. Le second était le plafond de retrait, que l'on pouvait dépasser
librement.

Le programme unique refusait les deux depuis longtemps, et ses tests étaient verts. Mais
ils ne testaient pas le nouveau chemin. Les règles sont rétablies, et chacune a maintenant
son test du côté des services :

```python
reponse = virements.post(
    "/transfers", {"from_account_id": alice, "to_account_id": alice, "amount": 100}
)
print(reponse.status_code, reponse.body["error"])
# 422 Source and destination accounts must differ.
```

Quand vous coupez un programme, faites la liste de ses refus. Ce sont eux que l'on oublie.

### Les virements qui s'effaçaient

Les premières versions de ces services tombaient dans le piège de notre exemple. Celui des
virements calculait le nouveau solde et l'envoyait tout fait : « le compte d'Alice contient
400 € ». Deux opérations simultanées s'effaçaient.

Il demande maintenant un **mouvement** : « débitez 100 € ». Le service des comptes est seul à
connaître le solde, et seul à appliquer ses règles : découvert, plafond, compte fermé. Elles ne
vivent plus qu'à un endroit.

Reste une question. Que se passe-t-il si le débit réussit, puis que le crédit échoue ? Le
[jour 23](../jour-23/README.md) lui est consacré.

---

## Quand se lancer ?

| Une bonne raison | Une mauvaise raison |
|---|---|
| Plusieurs équipes s'attendent sans cesse pour livrer | « Tout le monde le fait » |
| Une partie reçoit beaucoup plus de demandes que le reste | Le code est mal rangé : il le sera aussi en deux morceaux |
| Une partie doit rester debout quand une autre tombe | Le projet commence, et l'on ne connaît pas encore les frontières |

Ce dernier point est le plus important. Déplacer une cloison dans un programme prend une
journée. Déplacer une frontière entre deux services, avec leurs données et leurs équipes,
peut prendre des mois.

---

## À vous de jouer

Sortez maintenant le bon morceau : les notifications.

Écrivez un `ServiceNotifications` qui garde la liste des SMS envoyés. Prévenez Bob après
chaque virement, à travers un `Reseau`. Si les notifications sont en panne, **le virement
doit quand même réussir**.

<details>
<summary>Voir une solution</summary>

```python
class ServiceNotifications:
    def __init__(self):
        self.envoyes = []

    def recevoir(self, message):
        self.envoyes.append(json.loads(message)["texte"])
        return json.dumps({"ok": True})


class VirementsQuiPreviennent(ServiceVirements):
    def __init__(self, comptes, notifications):
        super().__init__(comptes)
        self.notifications = notifications
        self.a_renvoyer = []

    def virer(self, de, vers, euros):
        resultat = super().virer(de, vers, euros)
        if resultat == "effectué":
            texte = f"{vers} a reçu {euros} €"
            try:
                self.notifications.demander(texte=texte)
            except ConnectionError:
                self.a_renvoyer.append(texte)
        return resultat


notifications = ServiceNotifications()
service = VirementsQuiPreviennent(
    Reseau(ServiceComptes()), Reseau(notifications, panne_au_message=2)
)

print(service.virer("A1", "B1", 10))  # effectué
print(service.virer("A1", "B1", 20))  # effectué
print(notifications.envoyes)          # ['B1 a reçu 10 €']
print(service.a_renvoyer)             # ['B1 a reçu 20 €']
```

Le second SMS n'est pas parti, mais l'argent, si. Comparez avec la panne du service des
comptes : ici, la coupure est au bon endroit.

La liste `a_renvoyer` est l'ébauche d'une file d'attente, le sujet du
[jour 18](../jour-18/README.md).

</details>

Les tests du jour vérifient que les services se parlent bien, et que leurs données restent
séparées :

```bash
PYTHONPATH=src python -m pytest tests/test_microservices.py
```

---

## La suite

Quatre messages par virement, et un autre à chaque fois qu'un écran affiche le nom du client.
Il ne change pourtant presque jamais. Au [jour 17](../jour-17/README.md), la banque apprend à
se souvenir de ce qu'on vient de lui dire, et découvre qu'un souvenir peut mentir.

[← Jour 15](../jour-15/README.md) · [Accueil](../../README.md)
