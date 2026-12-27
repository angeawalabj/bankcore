# Jour 03 — Prévenir les clients

*Pattern découvert aujourd'hui : l'Observer.*

## « Qui a retiré de l'argent sur mon compte ? »

Alice appelle la banque, inquiète : 100 € ont disparu de son compte. En fait,
c'était son propre retrait de la veille. Elle l'avait oublié.

Des appels comme celui-là, la banque en reçoit tous les jours. Elle décide donc
d'envoyer un SMS après chaque retrait. L'équipe chargée de la fraude en profite :
elle aimerait être avertie des retraits de plus de 5 000 €.

---

## On envoie le SMS depuis le retrait

C'est le plus naturel : le retrait vient d'avoir lieu, on prévient tout de suite.

```python
def envoyer_sms(evenement):
    print(f"SMS à {evenement['client']} : retrait de {evenement['montant']} €")


def surveiller_fraude(evenement):
    if evenement["montant"] > 5_000:
        print(f"Fraude ? Vérifier le compte de {evenement['client']}")


def retirer(compte, montant):
    if montant > compte["solde"]:
        return "Refusé"
    compte["solde"] -= montant

    evenement = {"client": compte["nom"], "montant": montant}
    envoyer_sms(evenement)
    surveiller_fraude(evenement)
    return "Retrait effectué"


alice = {"nom": "Alice", "solde": 500}

print(retirer(alice, 100))
# SMS à Alice : retrait de 100 €
# Retrait effectué
```

Le code se lit de haut en bas et fait ce qu'on lui demande. Rien à redire.

### Un matin, les SMS tombent en panne

L'opérateur téléphonique ne répond plus :

```python
def envoyer_sms(evenement):
    raise ConnectionError("opérateur injoignable")


try:
    print(retirer(alice, 100))
except ConnectionError:
    print("Une erreur est survenue, veuillez réessayer.")

print(alice["solde"])  # 300
```

Alice lit « veuillez réessayer », alors que ses 100 € ont **déjà** quitté son
compte. Si elle recommence, elle sera débitée une deuxième fois.

Un simple SMS vient de perturber un retrait d'argent. Ces deux choses n'ont pas
la même importance, et pourtant elles sont attachées l'une à l'autre.

---

## On sort les alertes du retrait

Vous déplacez les alertes dans une fonction à part. Elle les lance une par une,
et une panne n'arrête plus les autres :

```python
def prevenir(evenement):
    for service in [envoyer_sms, surveiller_fraude]:
        try:
            service(evenement)
        except Exception as erreur:
            print(f"{service.__name__} en panne : {erreur}")


def retirer(compte, montant):
    if montant > compte["solde"]:
        return "Refusé"
    compte["solde"] -= montant
    prevenir({"client": compte["nom"], "montant": montant})
    return "Retrait effectué"


print(retirer(alice, 100))
# envoyer_sms en panne : opérateur injoignable
# Retrait effectué
```

Le retrait aboutit malgré la panne. Pour deux alertes qui ne changent jamais,
**c'est une très bonne solution**, et vous pouvez la garder.

Mais regardez où se trouve la liste des services : **à l'intérieur** de
`prevenir()`. Tant que la panne dure, la banque voudrait couper les SMS sans
toucher au reste. Impossible sans modifier la fonction et relancer le programme.
Et quand une nouvelle équipe voudra être avertie, il faudra encore passer par là.

---

## Et si chaque service s'inscrivait lui-même ?

Pensez à un journal. Sa rédaction ne choisit pas ses lecteurs : ceux que cela
intéresse s'abonnent, et se désabonnent quand ils veulent. Le journal, lui, se
contente de paraître.

Il suffit pour cela de sortir la liste de la fonction :

```python
abonnes = []


def s_abonner(service):
    abonnes.append(service)


def se_desabonner(service):
    abonnes.remove(service)


def annoncer(evenement):
    for service in abonnes:
        try:
            service(evenement)
        except Exception as erreur:
            print(f"{service.__name__} en panne : {erreur}")


def retirer(compte, montant):
    if montant > compte["solde"]:
        return "Refusé"
    compte["solde"] -= montant
    annoncer({
        "client": compte["nom"],
        "montant": montant,
        "solde": compte["solde"],
    })
    return "Retrait effectué"
```

Au démarrage, chacun s'inscrit :

```python
s_abonner(envoyer_sms)
s_abonner(surveiller_fraude)
```

Les SMS sont toujours en panne ? On les coupe, pendant que la banque continue de
travailler :

```python
se_desabonner(envoyer_sms)

entreprise = {"nom": "Acme", "solde": 20_000}
print(retirer(entreprise, 6_000))
# Fraude ? Vérifier le compte de Acme
# Retrait effectué
```

### Une petite différence qui change tout

`prevenir()` et `annoncer()` se ressemblent presque ligne pour ligne. Seule la
place de la liste a changé :

| | Qui décide des services avertis ? | Pour en ajouter ou en retirer un |
|---|---|---|
| Alertes dans `retirer()` | Le retrait | Modifier le retrait |
| Liste dans `prevenir()` | La fonction d'alerte | Modifier la fonction d'alerte |
| Liste d'abonnés | **Chaque service** | S'abonner ou se désabonner |

```mermaid
flowchart LR
    R[retirer] -->|annonce| A[annoncer]
    A -.-> S[SMS]
    A -.-> F[Fraude]
    A -.-> N["Un futur service"]
```

Le retrait dit simplement « il s'est passé ceci ». Il ne sait ni qui écoute, ni
même si quelqu'un écoute.

---

## Vous venez de mettre en place un **Observer**

Des observateurs s'abonnent, et ils sont avertis quand il se passe quelque chose.
Tout le pattern tient là.

Dans BankCore, c'est `AlertSystem` qui fait les annonces. Ses abonnés peuvent
choisir les événements qui les intéressent : `FraudDetector` suit les virements
et les retraits, tandis que `AuditLogger` note tout.

```python
from bankcore.alert_system import AlertSystem, AuditLogger
from bankcore.events import BankEvent, EventType

alertes = AlertSystem.get_instance()
journal = AuditLogger()
alertes.subscribe_all(journal)

alertes.publish(BankEvent(EventType.WITHDRAWAL, "compte-alice", 100.0))
print(journal.log_count())  # 1
```

Vous reconnaissez `get_instance()` : il n'y a qu'un seul système d'alertes pour
toute la banque, comme pour la configuration du [jour 1](../jour-01/README.md).

Le code se lit dans [alert_system.py](../../src/bankcore/alert_system.py), et les
événements dans [events.py](../../src/bankcore/events.py). Aucun vrai SMS n'est
envoyé : le projet se contente d'afficher les messages.

---

## Ce qu'il faut accepter en échange

- **On ne voit plus ce qui se passe après un retrait.** En lisant `retirer()`,
  impossible de savoir qui réagira. Il faut chercher les abonnements.
- **Un oubli ne fait aucun bruit.** Si personne n'a abonné le service de fraude,
  tout semble fonctionner, mais personne ne surveille.
- **Le client attend toujours.** Les services sont avertis l'un après l'autre. Si
  l'envoi du SMS prend cinq secondes, le retrait aussi.

---

## Faut-il tout transformer en annonce ?

Surtout pas. Avant de choisir, demandez-vous :

> **Si personne n'écoute, l'opération est-elle quand même terminée ?**

Un retrait sans SMS reste un vrai retrait : l'annonce convient.

### De bonnes raisons d'annoncer

- un compte est ouvert : on envoie un message de bienvenue ;
- un solde devient trop bas : on prévient le client ;
- un virement est fait : on l'ajoute aux statistiques.

### Le piège : annoncer ce qui est indispensable

Imaginons que, dans un virement, le crédit du destinataire soit un simple abonné :

```python
bob = {"nom": "Bob", "solde": 0}


def crediter_bob(evenement):
    raise RuntimeError("base de données indisponible")


s_abonner(crediter_bob)

print(retirer(alice, 50))
# crediter_bob en panne : base de données indisponible
# Retrait effectué
print(alice["solde"], bob["solde"])  # 150 0
```

Alice a perdu 50 €, Bob n'a rien reçu, et le programme affiche « Retrait
effectué ». Débiter et créditer forment **une seule opération** : il faut les
appeler directement et vérifier que les deux ont réussi.

Même chose quand vous attendez une réponse. « Ce client a-t-il le droit de
retirer cette somme ? » est une question, pas une annonce :

```python
def retrait_autorise(compte, montant):
    return montant <= compte["solde"]


print(retrait_autorise(alice, 1_000))  # False
```

Enfin, s'il n'y a qu'une seule réaction et qu'elle ne change jamais, un appel de
fonction reste plus simple à lire.

---

## À vous de jouer

La banque veut maintenant prévenir un client dès que son solde passe sous 100 €.
Ajoutez cette alerte **sans toucher à `retirer()`**.

<details>
<summary>Voir une solution</summary>

```python
se_desabonner(crediter_bob)  # on retire d'abord notre mauvais exemple


def surveiller_solde(evenement):
    if evenement["solde"] < 100:
        print(f"{evenement['client']}, il ne vous reste que {evenement['solde']} €")


s_abonner(surveiller_solde)

print(retirer(alice, 80))
# Alice, il ne vous reste que 70 €
# Retrait effectué
```

</details>

Pour voir comment BankCore vérifie tout cela, y compris qu'un abonné en panne ne
bloque pas les autres, lancez les tests du jour :

```bash
PYTHONPATH=src python -m pytest tests/test_alert_system.py
```

---

## La suite

Les clients sont prévenus, mais ils commencent à comparer les tarifs : pourquoi
une entreprise paierait-elle les mêmes frais qu'un particulier ? On s'en occupe
au [jour 4](../jour-04/README.md).

Quant aux SMS trop lents, ils devront patienter jusqu'au
[jour 18](../jour-18/README.md).

[← Jour 2](../jour-02/README.md) · [Accueil](../../README.md)
