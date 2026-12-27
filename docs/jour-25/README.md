# Jour 25 — Insister avec tact

*Patterns du jour : le nouvel essai (Retry) et le cloisonnement (Bulkhead).*

## Deux dixièmes de seconde

Mardi, 11 h 04. Le service des comptes redémarre après une mise à jour. Il est absent pendant deux
dixièmes de seconde.

Alice, qui n'a pas de chance, vire 100 € exactement à ce moment-là. « Service indisponible. » Elle
soupire, recommence, et cela marche.

Pourquoi est-ce à Alice de recommencer ?

---

## « Il suffit de réessayer »

Le premier réflexe est excellent. Le service a échoué ? On rappelle :

```python
def reessayer(action, essais=4):
    for numero in range(essais):
        try:
            return action()
        except ConnectionError:
            if numero == essais - 1:
                raise


class ServiceQuiRedemarre:
    def __init__(self, pannes):
        self.pannes = pannes
        self.appels = 0

    def appeler(self):
        self.appels += 1
        if self.appels <= self.pannes:
            raise ConnectionError("je redémarre")
        return "effectué"


print(reessayer(ServiceQuiRedemarre(pannes=2).appeler))  # effectué
```

**Cela suffit si** vous êtes seul à appeler. Mais ces quatre essais tiennent dans une milliseconde. Si le
service met deux dixièmes de seconde à revenir, vous avez frappé quatre fois à une porte fermée, et vous
êtes déjà reparti.

### Attendre, et attendre de plus en plus

Laissons-lui du temps. Un peu d'abord, puis davantage :

```python
def attente(numero, depart=100, maximum=5000):
    return min(depart * 2 ** numero, maximum)


print([attente(n) for n in range(8)])
# [100, 200, 400, 800, 1600, 3200, 5000, 5000]
```

Un incident bref est surmonté en une fraction de seconde. S'il dure, on dérange de moins en moins. C'est
l'**attente exponentielle** (*exponential backoff*).

### Tous en même temps

Il reste un problème, invisible quand on teste seul. Le service tombe, et mille clients échouent **au
même instant**. Tous attendent 400 ms. Tous reviennent… au même instant. Le service, à peine debout,
reçoit mille demandes d'un coup, et retombe.

Au moment de sortir d'une salle de concert, on ne dit pas à tout le monde « revenez dans dix minutes ».
On étale les départs. Ajoutons donc du hasard :

```python
import random
from collections import Counter

random.seed(1)


def bousculade(attentes):
    """Le plus grand nombre de clients arrivés pendant la même tranche de 10 ms."""
    return max(Counter(int(a // 10) for a in attentes).values())


sans_hasard = [attente(2) for _ in range(1000)]
avec_hasard = [random.uniform(0, attente(2)) for _ in range(1000)]

print(bousculade(sans_hasard))       # 1000
print(bousculade(avec_hasard) < 50)  # True
```

Mille arrivées simultanées deviennent quelques dizaines. Ce hasard a un nom, la **gigue** (*jitter*).

---

## Tout ne se réessaie pas

Avant de rappeler, il faut répondre à deux questions.

**Est-ce que cela peut changer quelque chose ?** « Solde insuffisant » le sera toujours dans une seconde.
Un refus (4xx) ne se réessaie pas. Un défaut dans votre propre code non plus.

**Est-ce sans danger, si la première demande avait abouti ?** Rappelez-vous le
[jour 23](../jour-23/README.md) : l'absence de réponse ne veut pas dire que rien n'a eu lieu.

| La demande | La répéter… |
|---|---|
| « Quel est le solde d'Alice ? » | Sans danger |
| « Le compte s'appelle Alice » | Sans danger : le résultat est le même |
| « Débitez 100 €, opération n° 7 » | Sans danger : le numéro sera reconnu |
| « Débitez 100 € » | **Alice paie deux fois** |
| « Ouvrez un compte pour Alice » | **Alice a deux comptes** |

---

## Un compartiment par danger

Passons à un autre problème, qui se présente souvent le même jour. Votre banque a huit guichets. Londres
devient lent : trente secondes par appel. Il n'échoue pas, il traîne.

Un client pour Londres occupe un guichet. Puis un deuxième. Au huitième, plus personne n'est servi. Même
Bob, qui voulait seulement consulter son solde, attend dans la rue. Pour une ville où il n'a jamais mis
les pieds.

Les navires connaissent ce danger. Leur coque est divisée par des cloisons étanches : une brèche inonde
un compartiment, pas le bateau. Réservons donc **au plus trois guichets** à Londres :

```python
class CompartimentPlein(Exception):
    pass


class Compartiment:
    def __init__(self, places):
        self.places = places
        self.occupees = 0

    def __enter__(self):
        if self.occupees >= self.places:
            raise CompartimentPlein
        self.occupees += 1

    def __exit__(self, *erreur):
        self.occupees -= 1


londres = Compartiment(places=3)
guichets_libres = 8
refuses = 0

for client in range(8):  # huit clients pour Londres, qui ne finissent pas
    try:
        londres.__enter__()
        guichets_libres -= 1
    except CompartimentPlein:
        refuses += 1

print(guichets_libres, refuses)  # 5 5
```

Cinq clients pour Londres sont refusés tout de suite. En échange, cinq guichets restent ouverts à tous
les autres. On appelle cela une **cloison** (*bulkhead*). On n'empêche pas la fuite, on décide jusqu'où
elle peut aller.

*(Notre classe compte sans verrou, pour rester lisible. Avec de vrais guichets en parallèle, on emploie un
`threading.Semaphore`.)*

---

## Quatre protections, quatre réponses

Avec le [jour 24](../jour-24/README.md), la trousse est complète :

| La protection | Répond à |
|---|---|
| **Délai maximum** | Combien de temps j'attends **cet** appel ? |
| **Nouvel essai** | Et si ce n'était qu'un hoquet ? |
| **Disjoncteur** | Et si la panne dure ? |
| **Cloison** | Et si c'est lent, combien de monde j'y laisse ? |

On les emboîte comme les décorateurs du [jour 5](../jour-05/README.md), et l'ordre compte. Le nouvel
essai se place **autour** du disjoncteur, et doit savoir renoncer quand celui-ci est coupé. Sinon il
insiste auprès d'un fusible.

### Attention à la multiplication

Votre page web réessaie trois fois. Elle appelle un service, qui réessaie trois fois. Il en appelle un
autre, qui réessaie trois fois :

```python
print(3 * 3 * 3)  # 27
```

Un clic, vingt-sept appels, vers un service qui n'en pouvait déjà plus. Choisissez **un seul étage** qui
réessaie, et laissez les autres transmettre l'échec.

---

## Dans BankCore

[bulkhead_retry.py](../../src/bankcore/infrastructure/resilience/bulkhead_retry.py) contient les deux
outils. `RetryPolicy` insiste, et raconte ce qu'il a fait :

```python
from bankcore.infrastructure.resilience.bulkhead_retry import Bulkhead, BulkheadFullError, RetryPolicy

politique = RetryPolicy(max_retries=3, base_delay=0.01)
resultat = politique.execute(ServiceQuiRedemarre(pannes=2).appeler)

print(resultat.value, resultat.attempt_count)      # effectué 3
print([politique.compute_wait(n) for n in range(4)])  # [0.01, 0.02, 0.04, 0.08]
```

`Bulkhead` compte les places, avec un vrai sémaphore :

```python
londres = Bulkhead("londres", max_concurrent=1)

with londres:
    try:
        londres.call(lambda: "un second client")
    except BulkheadFullError:
        print("complet")  # complet
```

`BulkheadRetryClient` réunit les deux autour d'un `ServiceClient`.

### Un retrait, vingt-quatre appels

La première version de ce client appliquait consciencieusement tout ce que cette page déconseille.

Un 503 ne l'émouvait pas : c'était une réponse, donc une réussite. En revanche, si la réponse à « ouvrez
un compte » se perdait, il recommençait, et Alice se retrouvait avec deux comptes. Aujourd'hui, il se pose
la question du tableau avant de répéter quoi que ce soit :

```python
from bankcore.infrastructure.resilience.bulkhead_retry import BulkheadRetryClient, is_repeatable
from bankcore.services.shared.service_client import ServiceClient, ServiceResponse

print(is_repeatable("GET"))                                               # True
print(is_repeatable("POST", {"owner_name": "Alice"}))                     # False
print(is_repeatable("POST", {"amount": -100, "operation_id": "OP-7"}))    # True

en_panne = ServiceClient("comptes", lambda demande: ServiceResponse(503, {"error": "absent"}))
client = BulkheadRetryClient(en_panne, max_retries=3, base_delay=0.01)

client.post("/accounts", {"owner_name": "Alice"})
print(en_panne.call_count)  # 1
client.get("/accounts/A1")
print(en_panne.call_count)  # 5, soit quatre de plus
```

Le plus beau restait la multiplication. Les virements insistaient déjà trois fois, ce client quatre, et il
fallait encore annuler l'opération, avec la même obstination. Total : **24 appels** pour un seul retrait,
vers un service à terre. Désormais, il indique sur chaque réponse combien de fois il a essayé. L'étage du
dessus le lit, et s'abstient. Il en reste huit : quatre pour le retrait, quatre pour l'annuler.

Enfin, il rend sa place **avant** de patienter. On n'attend pas l'heure du prochain essai assis au guichet.

### Ce qu'il reste à améliorer

- **Il n'est pas encore branché dans les conteneurs**, et ce n'est pas un oubli. Nos deux serveurs
  traitent un seul client à la fois : une pause y ferait patienter tout le monde, et une cloison n'aurait
  rien à séparer. Il faudra d'abord leur apprendre à servir plusieurs clients.
- **La durée totale n'est pas limitée.** On borne le nombre d'essais, pas le temps que passe le client à
  attendre.

---

## Ce que coûte l'insistance

- **Le client attend plus longtemps** avant d'apprendre une mauvaise nouvelle. Fixez une durée totale, pas
  seulement un nombre d'essais.
- **Les incidents se cachent.** Si tout réussit au troisième essai, tout semble aller bien. Comptez les
  essais, comme au [jour 20](../jour-20/README.md).
- **Une cloison refuse des gens alors qu'il reste de la place** à côté. C'est son rôle, mais il faudra
  l'expliquer.

Avant d'écrire `retry`, demandez-vous :

> **Si ma première demande avait réussi sans que je le sache, que ferait la seconde ?**

Si la réponse vous inquiète, donnez d'abord un numéro à l'opération.

---

## À vous de jouer

Écrivez `reessayer_avec_tact(action, budget)`. Elle utilise `attente()`, abandonne tout de suite devant un
`ValueError` (un refus), et n'attend jamais au-delà d'un **budget** total, en millisecondes. Pour tester
sans patienter, notez les attentes dans une liste au lieu de dormir.

<details>
<summary>Voir une solution</summary>

```python
pauses = []


def reessayer_avec_tact(action, budget):
    numero = 0
    while True:
        try:
            return action()
        except ConnectionError:
            pause = attente(numero)
            if sum(pauses) + pause > budget:
                raise
            pauses.append(pause)  # ici, un vrai programme dormirait
            numero += 1


print(reessayer_avec_tact(ServiceQuiRedemarre(pannes=2).appeler, budget=1000), pauses)
# effectué [100, 200]

pauses.clear()
try:
    reessayer_avec_tact(ServiceQuiRedemarre(pannes=99).appeler, budget=1000)
except ConnectionError:
    print("abandon", pauses)  # abandon [100, 200, 400]


def solde_insuffisant():
    raise ValueError("solde insuffisant")


pauses.clear()
try:
    reessayer_avec_tact(solde_insuffisant, budget=1000)
except ValueError:
    print("refus", pauses)  # refus []
```

Il n'y a rien à écrire pour le `ValueError` : puisqu'on n'attrape que `ConnectionError`, il traverse tout
seul. Nommer précisément ce que l'on attrape est, une fois de plus, la meilleure protection.

Il manque encore la gigue. À vous de l'ajouter autour de `attente(numero)`.

</details>

Les tests du jour vérifient les essais, les attentes et les places :

```bash
PYTHONPATH=src python -m pytest tests/test_bulkhead_retry.py
```

---

## La suite

Votre banque sait maintenant tenir debout quand tout vacille. Un inspecteur se présente à l'accueil. La
technique ne l'intéresse pas. Il pose une seule question : « Qui a fait ce virement, et pouvez-vous le
prouver ? » Rendez-vous au [jour 26](../jour-26/README.md).

[← Jour 24](../jour-24/README.md) · [Accueil](../../README.md)
