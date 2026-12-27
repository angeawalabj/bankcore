# Jour 24 — Savoir ne plus insister

*Pattern du jour : le disjoncteur (Circuit Breaker).*

## Londres ne décroche plus

Quatorze heures. Le service de Londres est tombé. Il ne refuse rien, il ne dit rien : il ne répond
pas.

Alice envoie de l'argent à sa sœur. BankCore appelle Londres, attend dix secondes, abandonne, et
annule proprement, comme au [jour 23](../jour-23/README.md). Le client suivant arrive. BankCore appelle
Londres, attend dix secondes, abandonne.

À quatorze heures cinq, cinq cents personnes attendent une réponse que tout le monde connaît déjà. Et
le service des virements, occupé à patienter, ne répond plus non plus, même à ceux qui voulaient
simplement virer de l'argent à leur voisin. **La panne de Londres est devenue la vôtre.**

---

## Compter le temps perdu

```python
class Horloge:
    secondes = 0


horloge = Horloge()


class Londres:
    en_panne = True
    appels = 0

    def appeler(self):
        self.appels += 1
        if self.en_panne:
            horloge.secondes += 10
            raise TimeoutError("Londres ne répond pas")
        return "crédité"


londres = Londres()
for client in range(500):
    try:
        londres.appeler()
    except TimeoutError:
        pass

print(horloge.secondes)  # 5000
```

Cinq mille secondes, soit plus d'une heure vingt d'attente cumulée. Et pendant ce temps, Londres reçoit
cinq cents appels alors qu'il essaie de se relever. C'est comme sonner sans arrêt à la porte de
quelqu'un qui a la grippe.

### Attendre moins longtemps

Le premier réglage à faire est de raccourcir l'attente : une seconde au lieu de dix. Il faut **toujours**
le faire, et **cela suffit** pour un service appelé de temps en temps.

Mais cinq cents clients attendent encore une seconde chacun, pour rien. Le problème n'est pas la durée
de l'attente. C'est que l'on **oublie**, à chaque appel, ce que l'on vient d'apprendre.

---

## Le tableau électrique de la cuisine

Quand un appareil fait un court-circuit, votre disjoncteur saute. Il ne répare pas le grille-pain. Il
coupe le courant, pour que la maison ne brûle pas avec lui. Plus tard, vous le relevez, pour voir. S'il
saute encore, vous attendez.

Faisons de même. On compte les pannes de suite. À la troisième, on coupe :

```python
class CircuitCoupe(Exception):
    pass


class Disjoncteur:
    def __init__(self, seuil=3, repos=30):
        self.seuil = seuil
        self.repos = repos
        self.pannes = 0
        self.coupe_a = None

    def appeler(self, action):
        if self.coupe_a is not None and horloge.secondes < self.coupe_a + self.repos:
            raise CircuitCoupe("on n'appelle même pas")
        try:
            resultat = action()
        except TimeoutError:
            self.pannes += 1
            if self.pannes >= self.seuil:
                self.coupe_a = horloge.secondes
            raise
        self.pannes = 0
        self.coupe_a = None
        return resultat


horloge.secondes, londres.appels = 0, 0
disjoncteur = Disjoncteur()
for client in range(500):
    try:
        disjoncteur.appeler(londres.appeler)
    except (TimeoutError, CircuitCoupe):
        pass

print(horloge.secondes, londres.appels)  # 30 3
```

Trente secondes au lieu de cinq mille. Trois appels au lieu de cinq cents. Les 497 autres clients ont eu
leur réponse tout de suite, et Londres peut se soigner en paix.

Une demi-minute plus tard, on relève le disjoncteur, pour voir :

```python
horloge.secondes += 30
londres.en_panne = False

print(disjoncteur.appeler(londres.appeler))  # crédité
print(disjoncteur.pannes)                    # 0
```

Un **disjoncteur** a donc trois positions, et la troisième est celle que l'on oublie :

```mermaid
stateDiagram-v2
    direction LR
    Fermé --> Ouvert: trop de pannes de suite
    Ouvert --> Entrouvert: après un repos
    Entrouvert --> Fermé: l'essai réussit
    Entrouvert --> Ouvert: l'essai échoue
```

Le vocabulaire surprend toujours : comme en électricité, un circuit **fermé** laisse passer le courant,
un circuit **ouvert** l'arrête.

---

## Trois questions à se poser

### Qu'est-ce qu'une panne ?

« Ce compte n'existe pas » est une réponse. Londres va très bien, il vous dit non. Si l'on comptait les
refus comme des pannes, trois clients étourdis couperaient le service à tous les autres.

C'est la distinction du [jour 20](../jour-20/README.md) : un refus (4xx) prouve que l'autre fonctionne,
une panne (5xx, ou le silence) laisse penser le contraire.

### Que répondre quand c'est coupé ?

| Ce que l'on demandait | Une réponse honnête |
|---|---|
| Afficher le nom d'un client | La copie en cache du [jour 17](../jour-17/README.md) |
| Envoyer une notification | La poster dans la file du [jour 18](../jour-18/README.md) |
| Lire un solde pour décider | Aucune. « Service indisponible, réessayez plus tard » |

On peut remplacer une information secondaire. On n'invente jamais un solde.

### Combien d'essais quand on entrouvre ?

**Un seul.** Londres vient de se relever, encore fragile. Si les cinq cents clients se précipitent dès
que la porte s'entrouvre, il retombe. On envoie un éclaireur, et l'on attend son retour.

---

## Ne pas confondre

| | Son idée | Son rôle |
|---|---|---|
| **Délai maximum** | « Je n'attends pas plus d'une seconde » | Limiter **un** appel |
| **Nouvel essai** ([jour 25](../jour-25/README.md)) | « Peut-être que la prochaine fois… » | Survivre à un incident **bref** |
| **Disjoncteur** | « Inutile d'essayer pour l'instant » | Survivre à une panne **qui dure** |

Le nouvel essai est optimiste, le disjoncteur est réaliste. On les emploie ensemble, avec le délai en
dessous : sans lui, le disjoncteur attendrait l'échec aussi longtemps que les autres.

---

## Dans BankCore

[CircuitBreaker](../../src/bankcore/infrastructure/resilience/circuit_breaker.py) protège n'importe
quelle fonction. Ses trois états s'appellent `CLOSED`, `OPEN` et `HALF_OPEN` :

```python
from bankcore.infrastructure.resilience.circuit_breaker import CircuitBreaker, CircuitOpenError

disjoncteur = CircuitBreaker("londres", failure_threshold=3, recovery_timeout=30)
londres = Londres()

for _ in range(5):
    try:
        disjoncteur.call(londres.appeler)
    except TimeoutError:
        print("échec")
    except CircuitOpenError:
        print("coupé")
# échec
# échec
# échec
# coupé
# coupé
print(disjoncteur.state.name, londres.appels)  # OPEN 3
```

`CircuitBreakerClient` fait la même chose autour d'un `ServiceClient`. C'est un décorateur du
[jour 5](../jour-05/README.md) : le service des virements le reçoit à la place du vrai client, et ne
voit aucune différence.

### Le disjoncteur qui ne sautait jamais

La première version avait tout pour plaire : trois états, un verrou, des statistiques, et une
trentaine de tests verts. Branchée sur un vrai réseau, elle ne coupait **jamais**.

Dans les tests, une panne était une exception. Dans la réalité, elle arrive souvent sous la forme d'une
réponse polie : « 503, service indisponible ». Une réponse, donc un succès. Après vingt pannes de suite,
le disjoncteur affichait fièrement 0 % d'erreurs.

```python
from bankcore.infrastructure.resilience.circuit_breaker import CircuitBreakerClient
from bankcore.services.shared.service_client import ServiceClient, ServiceResponse

en_panne = ServiceClient("comptes", lambda demande: ServiceResponse(503, {"error": "indisponible"}))
protege = CircuitBreakerClient(en_panne, failure_threshold=3)

for _ in range(20):
    reponse = protege.get("/accounts/A1")

print(en_panne.call_count, reponse.body["code"])  # 3 CIRCUIT_OPEN
```

Il n'envoie plus, non plus, tous les clients à la fois vers un service convalescent. Et il ignore les
retardataires : un vieil appel, parti avant la coupure, n'apprend rien sur l'état d'aujourd'hui.

### « Je n'ai pas appelé » n'est pas « Je ne sais pas »

Quand le circuit est coupé, l'argent n'a pas pu bouger, puisque la demande n'est jamais partie. Le
service des virements l'annonce donc simplement, sans réclamer de vérification.

Mais attention au cas d'à côté. Un premier essai part et se perd, puis le circuit se coupe avant le
second. Celui-là reste **douteux** : le premier a peut-être abouti. Entre les deux situations, il n'y a
qu'un appel de différence, et c'est de l'argent.

Le disjoncteur protège maintenant les virements dans les conteneurs du
[jour 19](../jour-19/README.md). Quand il saute, le journal le dit, et `/metrics` aussi, sous le nom
`account_circuit_open`.

### Ce qu'il reste à améliorer

- **Les réglages sont dans le code** : cinq pannes, trente secondes. On devrait pouvoir les changer sans
  reconstruire l'image.
- **Une lenteur n'est pas une panne**, à ses yeux. Un service qui répond en quatre secondes, juste sous
  le délai maximum, ne fera jamais sauter le circuit.

---

## Le prix du fusible

- **On refuse des gens qui auraient pu passer.** Pendant le repos, le service est peut-être déjà
  revenu.
- **Il faut choisir des chiffres.** Trois pannes ou dix ? Trente secondes ou cinq ? Trop sensible, il
  saute pour un rien. Trop patient, il ne sert plus.
- **Un disjoncteur qui saute doit se voir.** Sinon, vous découvrirez au bout d'une semaine que Londres
  est coupé. Une jauge du jour 20 fait l'affaire.

Devant un service qui ne répond plus, demandez-vous :

> **Si j'insiste, est-ce que je l'aide ou est-ce que je l'achève ?**

Un disjoncteur ne sert qu'autour de ce qui peut tomber sans vous : un réseau, un autre service, une API
extérieure. N'en mettez pas autour d'une fonction de votre propre programme. Si elle échoue, il faut la
corriger.

---

## À vous de jouer

Notre `Disjoncteur` est trop accueillant. Pendant que l'éclaireur est en route, d'autres clients peuvent
passer. On peut le voir en faisant arriver un second client **pendant** le premier essai :

```python
disjoncteur = Disjoncteur(seuil=1, repos=30)
journal = []


def en_panne():
    raise TimeoutError


def second_client():
    journal.append("un second client est passé")


def eclaireur():
    try:
        disjoncteur.appeler(second_client)
    except CircuitCoupe:
        journal.append("le second client est refusé")


try:
    disjoncteur.appeler(en_panne)
except TimeoutError:
    horloge.secondes += 30

disjoncteur.appeler(eclaireur)
print(journal)  # ['un second client est passé']
```

Modifiez la classe pour que le second soit refusé tant que le premier n'est pas revenu.

<details>
<summary>Voir une solution</summary>

```python
class DisjoncteurPrudent(Disjoncteur):
    essai_en_cours = False

    def appeler(self, action):
        if self.coupe_a is None:
            return super().appeler(action)
        if self.essai_en_cours:
            raise CircuitCoupe("un éclaireur est déjà parti")
        self.essai_en_cours = True
        try:
            return super().appeler(action)
        finally:
            self.essai_en_cours = False


disjoncteur = DisjoncteurPrudent(seuil=1, repos=30)
journal = []
try:
    disjoncteur.appeler(en_panne)
except TimeoutError:
    horloge.secondes += 30

disjoncteur.appeler(eclaireur)
print(journal)  # ['le second client est refusé']
```

Le `finally` est indispensable. Si l'éclaireur échouait sans rendre sa place, plus personne ne serait
jamais envoyé, et le circuit resterait coupé pour toujours.

Dans un vrai serveur, plusieurs clients arrivent au même instant. Il faut alors un verrou autour du test
et de la réservation, comme dans la `ConfigManager` du [jour 1](../jour-01/README.md).

</details>

Les tests du jour vérifient les trois états et les passages de l'un à l'autre :

```bash
PYTHONPATH=src python -m pytest tests/test_circuit_breaker.py
```

---

## La suite

Le disjoncteur sait renoncer. Mais toutes les pannes ne durent pas : parfois, il suffisait de rappeler
une seconde plus tard. Et pourquoi une panne à Londres occuperait-elle tous vos guichets ? Au
[jour 25](../jour-25/README.md), on apprend à insister avec tact, et à cloisonner le navire.

[← Jour 23](../jour-23/README.md) · [Accueil](../../README.md)
