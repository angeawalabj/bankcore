# Jour 20 — Deux secondes, mais où ?

*Sujet du jour : l'observabilité (journaux, métriques et traces).*

## « Votre site est lent »

Lundi matin, Alice écrit à la banque : « Votre site est lent. » C'est tout. Pas d'heure, pas de
numéro, pas de message d'erreur.

Vous essayez de votre côté : le virement part en une fraction de seconde. Vous répondez que tout va
bien. Alice, elle, attend toujours.

Tant que BankCore était un seul programme, vous pouviez l'ouvrir et suivre le code ligne à ligne.
Aujourd'hui, un virement traverse deux services enfermés dans deux conteneurs. Il s'est passé
quelque chose, ailleurs, il y a une heure. Et personne ne regardait.

---

## Le premier réflexe : des `print` partout

On ajoute donc des messages à chaque étape. Avec un seul client, c'est très lisible. Avec deux clients
en même temps, voici ce que l'on obtient :

```text
virement commencé
virement commencé
compte débité
solde insuffisant
virement terminé
```

Qui a été débité ? Qui s'est vu refuser son virement ? Ces cinq lignes sont exactes, et elles ne
répondent à aucune question.

Il leur manque un fil conducteur. Au pressing, on agrafe le même numéro sur chaque vêtement d'un
client. Faisons pareil :

```python
import json


def noter(demande, message, **details):
    print(json.dumps({"demande": demande, "message": message, **details}, ensure_ascii=False))


noter("D-41", "virement commencé", montant=100)
noter("D-42", "virement commencé", montant=9000)
noter("D-41", "compte débité")
noter("D-42", "virement refusé", raison="solde insuffisant")
noter("D-41", "virement terminé")
```

Il suffit maintenant de chercher `D-42` pour lire son histoire, et elle seule. Et comme chaque ligne
est en JSON, un outil peut aussi retrouver « tous les refus de plus de 5 000 € ».

C'est un **journal structuré**. **Il suffit si** vous savez déjà quelle demande chercher.

> **Un journal se lit, donc il se protège.** Beaucoup de monde y a accès, et il est souvent copié
> ailleurs. N'y écrivez jamais un mot de passe, un numéro de carte ou le nom d'un client. Un
> identifiant suffit.

---

## Compter, sans se laisser endormir par la moyenne

Alice n'a pas donné de numéro. Avant de chercher une demande précise, il faudrait savoir si le site
est vraiment lent, et pour combien de personnes. On mesure donc la durée de chaque virement, en
millisecondes :

```python
durees = [20] * 94 + [2000] * 6  # cent virements ce matin

print(sum(durees) / len(durees))  # 138.8
```

139 millisecondes en moyenne : tout va bien, vous pouvez refermer le ticket. Sauf que **personne n'a
attendu 139 millisecondes**. Quatre-vingt-quatorze clients en ont attendu 20, et six ont attendu deux
secondes. Alice fait partie des six.

Rangeons plutôt les durées de la plus courte à la plus longue, et demandons : combien de temps ont
attendu, au plus, 95 clients sur 100 ?

```python
import math


def centile(valeurs, p):
    rang = math.ceil(len(valeurs) * p / 100)
    return sorted(valeurs)[rang - 1]


print(centile(durees, 50))  # 20
print(centile(durees, 95))  # 2000
```

Ce second chiffre est le **95e centile**, que l'on écrit souvent p95. Il donne raison à Alice.

Ces nombres que l'on suit dans le temps sont des **métriques**. Trois formes suffisent presque
toujours :

| Forme | Ce qu'elle fait | Dans une voiture | Dans une banque |
|---|---|---|---|
| **Compteur** | Ne fait que monter | Le kilométrage | Virements effectués |
| **Jauge** | Monte et descend | Le niveau d'essence | Messages en attente |
| **Histogramme** | Garde la répartition | — | Durée des virements |

---

## Suivre un virement à la trace

Six virements sur cent prennent deux secondes. Où passent-elles ? Dans quel service ?

Reprenons le numéro du pressing, et ajoutons un chronomètre à chaque étape. Pour que l'exemple donne
toujours le même résultat, une fausse horloge remplace la vraie :

```python
from contextlib import contextmanager


class Horloge:
    ms = 0

    def attendre(self, duree):
        self.ms += duree


class Trace:
    def __init__(self, horloge):
        self.horloge = horloge
        self.etapes = []
        self.niveau = 0

    @contextmanager
    def etape(self, nom):
        etape = {"nom": nom, "niveau": self.niveau}
        self.etapes.append(etape)
        debut = self.horloge.ms
        self.niveau += 1
        try:
            yield
        finally:
            self.niveau -= 1
            etape["duree"] = self.horloge.ms - debut

    def afficher(self):
        for e in self.etapes:
            print("   " * e["niveau"] + f"{e['nom']} : {e['duree']} ms")


horloge = Horloge()
trace = Trace(horloge)

with trace.etape("virement"):
    with trace.etape("lire le compte d'Alice"):
        horloge.attendre(10)
    with trace.etape("lire le compte de Bob"):
        horloge.attendre(10)
    with trace.etape("débiter Alice"):
        with trace.etape("attendre la base de données"):
            horloge.attendre(1950)
        horloge.attendre(10)
    with trace.etape("créditer Bob"):
        horloge.attendre(20)

trace.afficher()
# virement : 2000 ms
#    lire le compte d'Alice : 10 ms
#    lire le compte de Bob : 10 ms
#    débiter Alice : 1960 ms
#       attendre la base de données : 1950 ms
#    créditer Bob : 20 ms
```

La réponse saute aux yeux. Ce n'est ni le réseau ni Python : le virement fait la queue devant la
base de données.

Ce récit complet s'appelle une **trace**, et chacune de ses étapes un **span**. Pour que la trace
continue d'un service à l'autre, le premier transmet son numéro au second, dans les en-têtes de la
requête HTTP. Si un seul service oublie de le faire suivre, le récit s'arrête à sa porte.

---

## Trois fenêtres, trois questions

| | La question | Alice dit que c'est lent |
|---|---|---|
| **Métriques** | Combien ? Depuis quand ? | « 6 % des virements, depuis 9 h » |
| **Traces** | Où ? | « En attendant la base, au moment du débit » |
| **Journaux** | Pourquoi ? | « La sauvegarde de nuit tourne encore » |

On les ouvre souvent dans cet ordre. La métrique donne l'alerte, la trace montre la pièce, le journal
raconte ce qui s'y est passé.

C'est aussi ce qui distingue deux mots souvent confondus. La **surveillance** répond aux questions
que vous aviez prévues. L'**observabilité** permet de répondre à celles que vous découvrez le lundi
matin.

---

## « Êtes-vous vivant ? » n'est pas « Êtes-vous prêt ? »

Au [jour 19](../jour-19/README.md), Docker demandait régulièrement à chaque service s'il allait bien.
Il y a en réalité deux questions, et les confondre coûte cher :

| | `/health` : êtes-vous **vivant** ? | `/ready` : êtes-vous **prêt** ? |
|---|---|---|
| On vérifie | Que le programme répond | Qu'il peut travailler : base, autres services |
| Si la réponse est non | On le redémarre | On cesse de lui envoyer des clients, un moment |

Imaginez que la base tombe en panne et que `/health` la vérifie. Tous vos services se déclarent
malades, et tous sont redémarrés, en boucle. Cela ne répare pas la base, et vous avez maintenant
deux pannes.

*(Docker seul se contente de noter qu'un conteneur est malade. Ce sont des outils comme Kubernetes qui
redémarrent les services ou détournent les clients.)*

---

## Dans BankCore

Trois classes se partagent le travail, dans
[monitoring](../../src/bankcore/infrastructure/monitoring) : `MetricsRegistry` compte, `Tracer`
chronomètre et `HealthChecker` prend le pouls.

Le téléphone du [jour 16](../jour-16/README.md) chronomètre chacun de ses appels, et chaque service
chronomètre ses réponses. Personne n'a eu à y penser dans le code du virement :

```python
from bankcore.infrastructure.monitoring.tracer import assemble
from bankcore.services.account_service.service import AccountService
from bankcore.services.shared.service_client import ServiceRegistry
from bankcore.services.transaction_service.service import TransactionMicroservice

annuaire = ServiceRegistry()
comptes = annuaire.register("account-service", AccountService().handle)
service = TransactionMicroservice(comptes)
virements = annuaire.register("transaction-service", service.handle)

alice = comptes.post("/accounts", {"owner_name": "Alice", "initial_deposit": 500}).body["account_id"]
bob = comptes.post("/accounts", {"owner_name": "Bob", "initial_deposit": 200}).body["account_id"]


def virer(montant):
    return virements.post(
        "/transfers", {"from_account_id": alice, "to_account_id": bob, "amount": montant}
    )


reponse = virer(100)
numero = reponse.headers["X-Trace-ID"]
recit = assemble(numero, service.observer.tracer, comptes.tracer)

print(recit.span_count())  # 5
print(recit.tree())
# transaction-service | POST /transfers
#    account-service | GET account-service/accounts/…
#    account-service | GET account-service/accounts/…
#    account-service | PATCH account-service/accounts/…/balance
#    account-service | PATCH account-service/accounts/…/balance
```

La réponse porte le numéro de la demande. Si Alice le recopie dans son message, vous retrouvez son
virement dans les journaux des deux services.

### Un récit déchiré en quatre

Ce bel arbre n'a pas toujours existé. Chaque appel ouvrait sa propre trace, avec son propre numéro :
quatre morceaux de papier pour un seul virement, et rien pour les recoller. Tout était mesuré, et
rien n'était lié.

Il a suffi d'une règle : une étape qui commence **pendant** une autre reprend son numéro, et une
requête qui part l'emporte dans ses en-têtes.

### Un refus n'est pas une panne

Chaque service compte ses demandes, et les donne à l'adresse `/metrics` :

```python
virer(9000)  # Alice n'a pas cette somme

compteurs = virements.get("/metrics").body["counters"]
print(compteurs["transfers_total"], compteurs["transfers_refused_total"])  # 1 1
print(compteurs.get("requests_failed_total", 0))                           # 0
```

La distinction compte. Refuser un virement sans provision, c'est la banque qui **fonctionne**. Le
tableau de bord mélangeait autrefois les deux, et il lui arrivait d'annoncer un taux d'erreur de
150 %. Ce calcul fait l'objet de l'exercice.

### Prendre le pouls

`HealthChecker` réunit plusieurs examens et donne un seul verdict, celui du plus malade. C'est lui
qui répond à la question `/ready` du service des comptes :

```python
from bankcore.infrastructure.monitoring.health_check import HealthChecker, RepositoryHealthCheck


class BaseEnPanne:
    def count(self):
        raise ConnectionError("la base ne répond pas")


pouls = HealthChecker("account-service")
pouls.add_check("base", RepositoryHealthCheck(BaseEnPanne(), name="base"))

rapport = pouls.check()
print(rapport.status)             # unhealthy
print(rapport.checks[0].message)  # Repository error: la base ne répond pas
```

### Ce qu'il reste à améliorer

- **Personne ne recolle les morceaux.** Chaque service garde ses propres étapes en mémoire, et
  seulement les mille dernières traces. Entre deux conteneurs, il faut encore rapprocher les journaux
  à la main, avec le numéro. Un outil comme Jaeger les rassemblerait.
- **Les chiffres repartent de zéro** à chaque redémarrage. C'est l'usage : un outil extérieur, comme
  Prometheus, vient les relever régulièrement et garde l'historique. Il attend toutefois un autre
  format que notre JSON.
- **Personne n'est prévenu.** Les chiffres existent, mais aucune alarme ne les surveille.

---

## Le prix de la lumière

- **Tout noter coûte cher.** Les journaux d'un site fréquenté peuvent occuper plus de place que ses
  données. On garde donc toutes les erreurs, mais seulement une partie des succès.
- **Trop d'alarmes tuent l'alarme.** Si le téléphone sonne chaque nuit pour rien, on finit par ne
  plus se lever. Une alerte ne devrait réveiller quelqu'un que s'il a quelque chose à faire.
- **Un tableau de bord n'est pas un trophée.** Quarante courbes que personne ne regarde valent moins
  que trois que l'on comprend.

Avant d'ajouter une mesure, demandez-vous :

> **À trois heures du matin, quelle décision ce chiffre m'aidera-t-il à prendre ?**

Pour un petit programme, un journal clair avec un numéro par demande suffit longtemps. Dans une vraie
banque, on s'appuierait sur des outils comme Prometheus et Grafana pour les métriques, ou
OpenTelemetry pour les traces.

---

## À vous de jouer

Ce matin, BankCore a réussi 4 virements et en a refusé 6. Voici comment son tableau de bord calculait
le taux d'erreur :

```python
reussis, refuses = 4, 6

print(f"{refuses / reussis:.0%}")  # 150%
```

1. Corrigez le calcul.
2. Sur ces 6 refus, 5 viennent de clients qui n'avaient pas assez d'argent, et 1 d'une base de données
   en panne. Faut-il réveiller quelqu'un ?

<details>
<summary>Voir une solution</summary>

On divise par le nombre total de **tentatives**, et non par celui des succès :

```python
print(f"{refuses / (reussis + refuses):.0%}")  # 60%
```

Le nom du compteur avait tendu le piège. `transfers_total` laisse croire à un total, mais il ne compte
que les virements réussis.

Reste la seconde question. Cinq refus pour manque d'argent ne sont pas cinq pannes :

```python
sans_provision, pannes = 5, 1
tentatives = reussis + sans_provision + pannes

print(f"{pannes / tentatives:.0%}")  # 10%
```

C'est ce dernier chiffre qui mérite une alarme. Le web fait la même différence : un code 4xx dit
« votre demande pose problème », un code 5xx dit « c'est nous ».

</details>

Les tests du jour vérifient les compteurs, les traces et les bilans de santé :

```bash
PYTHONPATH=src python -m pytest tests/test_monitoring.py
```

---

## La suite

Vous savez maintenant dire combien, où et pourquoi. Mais un client pose une question d'un autre genre :
« Mon compte affiche 400 €. Comment en est-on arrivé là ? » La base ne connaît que le dernier solde.
Au [jour 21](../jour-21/README.md), on cesse d'effacer le passé.

[← Jour 19](../jour-19/README.md) · [Accueil](../../README.md)
