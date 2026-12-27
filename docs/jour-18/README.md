# Jour 18 — La boîte aux lettres

*Sujet du jour : la file de messages.*

## Trois secondes pour un SMS

Vendredi, dix-huit heures. Tout le pays envoie des messages, et l'opérateur téléphonique est
débordé : chaque SMS lui prend trois secondes.

Chez BankCore, les virements prennent maintenant trois secondes eux aussi. L'argent bouge
instantanément, comme d'habitude. Mais la banque attend que le SMS soit parti avant de
répondre à Alice.

Alice, elle, n'a jamais demandé à attendre un SMS destiné à Bob.

---

## Au téléphone avec l'opérateur

Voici la situation. Pour ne pas attendre vraiment, une horloge compte les secondes à notre
place :

```python
class Horloge:
    secondes = 0


class Operateur:
    def __init__(self, horloge):
        self.horloge = horloge
        self.en_panne = False
        self.envoyes = []

    def envoyer(self, texte):
        self.horloge.secondes += 3
        if self.en_panne:
            raise ConnectionError("l'opérateur ne répond pas")
        self.envoyes.append(texte)


horloge = Horloge()
operateur = Operateur(horloge)


def virer(montant):
    # ... l'argent est déplacé et enregistré ici ...
    operateur.envoyer(f"Bob a reçu {montant} €")
    return "effectué"


for montant in (10, 20, 30):
    virer(montant)

print(horloge.secondes)  # 9
```

Au [jour 16](../jour-16/README.md), nous avions déjà protégé le virement contre une panne des
notifications, avec un `try` et une liste de messages à renvoyer. C'était un bon début. Il
reste deux trous : on attend toujours les trois secondes avant de constater la panne, et la
liste est en mémoire. Si le programme redémarre, les messages en attente disparaissent.

---

## Poster une lettre

Quand vous écrivez à quelqu'un, vous n'attendez pas chez lui qu'il ouvre l'enveloppe. Vous la
glissez dans une boîte aux lettres, et vous rentrez chez vous. Le facteur passera. Si le
destinataire est absent, il repassera.

Installons cette boîte. Pour qu'elle survive à un redémarrage, elle sera dans la base :

```python
import sqlite3


class BoiteAuxLettres:
    def __init__(self, base):
        self.base = base
        base.execute("""
            CREATE TABLE IF NOT EXISTS lettres (
                id      INTEGER PRIMARY KEY,
                texte   TEXT NOT NULL,
                livree  INTEGER NOT NULL DEFAULT 0
            )
        """)

    def poster(self, texte):
        self.base.execute("INSERT INTO lettres (texte) VALUES (?)", (texte,))

    def en_attente(self):
        return self.base.execute(
            "SELECT id, texte FROM lettres WHERE livree = 0 ORDER BY id"
        ).fetchall()

    def rayer(self, numero):
        self.base.execute("UPDATE lettres SET livree = 1 WHERE id = ?", (numero,))
        self.base.commit()


def tournee_du_facteur(boite, livrer):
    for numero, texte in boite.en_attente():
        try:
            livrer(texte)
        except ConnectionError:
            return "je repasserai"
        boite.rayer(numero)
    return "tout est livré"
```

Le virement ne connaît plus l'opérateur. Il poste, et il répond :

```python
base = sqlite3.connect(":memory:")
boite = BoiteAuxLettres(base)
horloge.secondes = 0


def virer(montant):
    # ... l'argent est déplacé ici ...
    boite.poster(f"Bob a reçu {montant} €")
    base.commit()
    return "effectué"


for montant in (10, 20, 30):
    virer(montant)

print(horloge.secondes)          # 0
print(len(boite.en_attente()))   # 3
```

Alice n'attend plus. Et si l'opérateur tombe en panne ?

```python
operateur = Operateur(horloge)
operateur.en_panne = True
print(tournee_du_facteur(boite, operateur.envoyer))  # je repasserai

boite = BoiteAuxLettres(base)  # le programme redémarre
operateur.en_panne = False
print(tournee_du_facteur(boite, operateur.envoyer))  # tout est livré
print(operateur.envoyes)
# ['Bob a reçu 10 €', 'Bob a reçu 20 €', 'Bob a reçu 30 €']
```

Rien n'est perdu, et tout arrive dans l'ordre. Cette boîte s'appelle une **file de messages**.
Celui qui poste est le **producteur**, celui qui relève le **consommateur**.

### Une dette du jour 14 enfin réglée

Au [jour 14](../jour-14/README.md), une coupure juste après l'enregistrement faisait perdre le
SMS. Nous n'avions pas de solution. Regardez maintenant où se trouve la boîte : **dans la même
base que les comptes**. On peut donc signer les deux ensemble.

```python
base.execute("CREATE TABLE comptes (numero TEXT PRIMARY KEY, solde REAL)")
base.execute("INSERT INTO comptes VALUES ('A1', 500), ('B1', 200)")
base.commit()


def virer(montant, coupure=False):
    base.execute("UPDATE comptes SET solde = solde - ? WHERE numero = 'A1'", (montant,))
    base.execute("UPDATE comptes SET solde = solde + ? WHERE numero = 'B1'", (montant,))
    boite.poster(f"Bob a reçu {montant} €")
    if coupure:
        base.rollback()  # ce que fait la base à son réveil
        return
    base.commit()


def etat():
    return base.execute("SELECT solde FROM comptes").fetchall(), len(boite.en_attente())


virer(100, coupure=True)
print(etat())  # ([(500.0,), (200.0,)], 0)

virer(100)
print(etat())  # ([(400.0,), (300.0,)], 1)
```

L'argent et la lettre partent ensemble, ou pas du tout. Cette astuce s'appelle
l'**outbox** (« boîte d'envoi »).

---

## La lettre arrivée deux fois

Le facteur livre une lettre, puis la raye de sa liste. Que se passe-t-il s'il est interrompu
**entre les deux** ? Demain, la lettre est toujours sur la liste. Il la livre une seconde
fois.

On pourrait rayer avant de livrer. Mais alors, une coupure ferait perdre la lettre. Il faut
choisir son défaut :

| | On raye **avant** de livrer | On raye **après** |
|---|---|---|
| En cas de coupure | La lettre est perdue | La lettre arrive deux fois |
| Son nom | « Au plus une fois » | « Au moins une fois » |

La plupart des systèmes choisissent la seconde colonne : un doublon se repère, une perte ne se
voit pas. Recevoir deux fois un SMS est agaçant. Mais imaginez que la lettre dise « créditez
Bob de 100 € » :

```python
solde_de_bob = 0


def crediter(numero, montant):
    global solde_de_bob
    solde_de_bob += montant


for numero, montant in [(7, 100), (7, 100)]:  # la même lettre, livrée deux fois
    crediter(numero, montant)

print(solde_de_bob)  # 200
```

C'est au destinataire de s'en protéger. Il note les numéros déjà traités :

```python
solde_de_bob = 0
deja_traitees = set()


def crediter(numero, montant):
    global solde_de_bob
    if numero in deja_traitees:
        return
    solde_de_bob += montant
    deja_traitees.add(numero)


for numero, montant in [(7, 100), (7, 100), (8, 50)]:
    crediter(numero, montant)

print(solde_de_bob)  # 150
```

Une opération que l'on peut recevoir deux fois sans dommage est dite **idempotente**. Pensez
au bouton d'un ascenseur : appuyer dix fois ne fait pas venir dix ascenseurs.

*(Dans un vrai système, les numéros traités se rangent dans la base, et se signent avec le
crédit. Sinon, un redémarrage les oublierait.)*

---

## La lettre impossible à livrer

Une adresse illisible, et notre facteur s'arrêterait chaque jour devant la même porte. Toutes
les lettres suivantes attendraient derrière.

Après quelques essais, on met donc la lettre de côté, dans une corbeille que quelqu'un
examinera. C'est la **dead letter queue**, la « file des lettres mortes ». Deux règles pour
qu'elle soit utile :

- on y garde la **raison** de l'échec avec la lettre ;
- quelqu'un la regarde. Une corbeille que personne n'ouvre est une perte de messages avec une
  étape de plus.

---

## Appeler, prévenir ou poster ?

Vous connaissez maintenant trois façons de faire communiquer deux parties d'une banque :

| | Appeler (jour 16) | Observer (jour 3) | File de messages (jour 18) |
|---|---|---|---|
| L'image | Un coup de téléphone | Une annonce au micro | Une lettre |
| J'attends une réponse ? | Oui | Non, mais j'attends la fin des réactions | Non |
| Si l'autre est absent ? | J'échoue | Il rate l'annonce | Il la lira plus tard |
| Sa place | Entre deux services | Dans un programme | Entre deux services |

Pour choisir, demandez-vous :

> **Ai-je besoin de la réponse pour continuer ?**

« Le solde est-il suffisant ? » Oui, sans réponse je ne peux pas virer : on **appelle**.
« Préviens Bob » : non, on **poste**. Mettre la première question dans une file obligerait
Alice à attendre un courrier pour savoir si son virement est accepté.

### Un ordre ou une nouvelle ?

Sur l'enveloppe, on peut écrire deux choses très différentes :

- « **Envoie** un SMS à Bob » est un **ordre**, adressé à un destinataire précis ;
- « Bob **a reçu** 100 € » est une **nouvelle**. Celui qui l'annonce ignore qui la lira.

Le service des SMS, les statistiques et la détection de fraude peuvent tous s'abonner à la
seconde. En ajouter un quatrième ne demande de prévenir personne. Une nouvelle se reconnaît à
son verbe au passé : on n'annule pas ce qui a eu lieu, on y réagit.

---

## Dans BankCore

[MessageBus](../../src/bankcore/infrastructure/messaging/message_bus.py) reçoit des nouvelles
et les distribue aux abonnés. Chacun choisit ses sujets, et l'étoile veut dire « n'importe
lequel » :

```python
from bankcore.infrastructure.messaging.consumers import (
    AnalyticsConsumer, AuditConsumer, BrokenConsumer, NotificationConsumer, Topics,
)
from bankcore.infrastructure.messaging.message_bus import MessageBus

bus = MessageBus()
sms, statistiques, audit = NotificationConsumer(), AnalyticsConsumer(), AuditConsumer()

bus.subscribe(Topics.TRANSFER_COMPLETED, BrokenConsumer())  # toujours en panne
bus.subscribe(Topics.TRANSFER_COMPLETED, sms)
bus.subscribe("transaction.*", statistiques)
bus.subscribe("#", audit)  # tout

bus.publish(Topics.TRANSFER_COMPLETED, {
    "from_account_id": "A1", "amount": 100.0, "from_balance_after": 400.0,
})

print(sms.notifications[0].message)
# Transfer of 100.00 EUR completed. New balance: 400.00 EUR.
print(statistiques.total_volume, audit.log_count())  # 100.0 1
print(bus.dlq.all()[0]["error"])  # Simulated consumer failure
```

Le premier abonné est en panne, et les trois autres n'en ont rien su. Sa lettre l'attend dans
la file des lettres mortes, avec la raison.

### Le bureau de poste où personne ne postait

Pendant longtemps, tout cela a fonctionné à merveille… dans les tests. C'étaient eux qui
publiaient les messages. Le service des virements, lui, n'en a jamais envoyé un seul : la banque
avait des facteurs, des boîtes, des abonnés, et pas une lettre.

Il suffit désormais de lui confier un bus :

```python
from bankcore.services.account_service.service import AccountService
from bankcore.services.shared.service_client import ServiceRegistry
from bankcore.services.transaction_service.service import TransactionMicroservice

bus, audit = MessageBus(), AuditConsumer()
bus.subscribe("#", audit)

annuaire = ServiceRegistry()
comptes = annuaire.register("account-service", AccountService().handle)
virements = annuaire.register(
    "transaction-service", TransactionMicroservice(comptes, bus=bus).handle
)

alice = comptes.post("/accounts", {"owner_name": "Alice", "initial_deposit": 500}).body["account_id"]
bob = comptes.post("/accounts", {"owner_name": "Bob", "initial_deposit": 200}).body["account_id"]

for montant in (100, 9000):  # Alice n'a pas 9 000 €
    virements.post(
        "/transfers", {"from_account_id": alice, "to_account_id": bob, "amount": montant}
    )

for lettre in audit.log:
    print(lettre["topic"])
# transaction.completed
# account.balance.updated
# account.balance.updated
# transaction.failed
```

Un refus est aussi une nouvelle : il intéresse la détection de fraude. En revanche, il ne compte
plus dans le volume des virements. Les statistiques l'y ajoutaient, et se félicitaient donc d'un
argent qui n'avait jamais bougé.

### Ce qu'il reste à améliorer

- **Notre bus parle au micro.** Il distribue les messages aussitôt, dans le même programme, et
  les garde en mémoire. Il a les abonnés, les nouveaux essais et les lettres mortes, mais pas
  encore la boîte qui survit à un redémarrage. Dans un vrai système, ce rôle revient à un
  outil comme RabbitMQ ou Kafka.
- **La lettre part après l'argent, pas avec lui.** Le service déplace l'argent, puis publie. Une
  coupure entre les deux fait encore perdre la nouvelle : il lui manque l'outbox.

---

## Le prix d'une file

- **« C'est fait » devient « ce sera fait ».** Pendant quelques secondes, l'argent est arrivé
  et Bob ne le sait pas encore. Vos écrans doivent l'accepter.
- **Suivre une histoire est plus difficile.** L'erreur n'apparaît plus là où l'on a posté, mais
  ailleurs, plus tard. Le [jour 20](../jour-20/README.md) y reviendra.
- **Il faut surveiller la file.** Si elle se remplit plus vite qu'elle ne se vide, personne ne
  verra d'erreur : seulement des SMS de plus en plus en retard.

Si votre programme envoie dix e-mails par jour, une simple table et une tâche toutes les
minutes, comme notre boîte aux lettres, suffisent largement.

---

## À vous de jouer

Une nouvelle intéresse souvent plusieurs lecteurs. Or, avec une seule boîte, le premier facteur
raye la lettre, et le suivant ne la voit plus.

Écrivez un `CentreDeTri` : chacun s'y abonne avec sa propre boîte, et chaque message posté est
copié dans toutes. Vérifiez qu'une panne des SMS n'empêche pas les statistiques d'avancer.

<details>
<summary>Voir une solution</summary>

```python
class CentreDeTri:
    def __init__(self):
        self.boites = {}

    def abonner(self, nom):
        self.boites[nom] = BoiteAuxLettres(sqlite3.connect(":memory:"))
        return self.boites[nom]

    def poster(self, texte):
        for boite in self.boites.values():
            boite.poster(texte)


centre = CentreDeTri()
boite_sms, boite_stats = centre.abonner("sms"), centre.abonner("statistiques")

centre.poster("Bob a reçu 10 €")
centre.poster("Bob a reçu 20 €")

vus = []
operateur.en_panne = True
print(tournee_du_facteur(boite_sms, operateur.envoyer))  # je repasserai
print(tournee_du_facteur(boite_stats, vus.append))       # tout est livré
print(len(boite_sms.en_attente()), len(vus))             # 2 2
```

Chaque abonné avance à son rythme. C'est l'idée que l'on appelle **publier et s'abonner**.

Et si un abonné arrive en retard, faut-il lui remettre les anciens messages ? Avec notre centre
de tri, il ne recevra que les suivants. Certains outils, comme Kafka, gardent l'historique pour
cette raison.

</details>

Les tests du jour vérifient les abonnements, les nouveaux essais et les lettres mortes :

```bash
PYTHONPATH=src python -m pytest tests/test_message_queue.py
```

---

## La suite

Deux services, une base, un cache, une file : la banque commence à compter beaucoup de pièces.
Sur votre ordinateur, tout fonctionne. Sur celui de votre collègue, rien ne démarre. Au
[jour 19](../jour-19/README.md), on met chaque pièce dans une boîte qui s'ouvre de la même
façon partout.

[← Jour 17](../jour-17/README.md) · [Accueil](../../README.md)
