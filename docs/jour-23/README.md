# Jour 23 — Revenir sur ses pas

*Pattern du jour : la saga.*

## Cent euros pour Londres

Alice envoie 100 € à sa sœur, qui vit à Londres. Son compte est à Paris, chez BankCore. Celui de sa
sœur est ailleurs, dans un autre service, avec sa propre base.

L'argent quitte Paris. Londres répond : « ce compte est fermé ».

Et maintenant ? L'argent n'est plus chez Alice, et il n'est pas chez sa sœur. Il flotte quelque part
au-dessus de la Manche.

---

## Tout ou rien, mais à deux

Au [jour 14](../jour-14/README.md), nous avions une réponse : ouvrir une transaction, tout écrire, et
signer une seule fois. Mais cette signature appartient à **une** base de données. Paris ne peut pas
signer pour Londres.

```python
paris = {"Alice": 500}
londres = {"Emma": 0}


def crediter_londres(montant):
    raise ConnectionError("ce compte est fermé")


def virer(montant):
    paris["Alice"] -= montant
    crediter_londres(montant)


try:
    virer(100)
except ConnectionError as erreur:
    print(erreur)                # ce compte est fermé
print(paris, londres)            # {'Alice': 400} {'Emma': 0}
```

Cent euros ont disparu.

### Et si l'on se mettait d'accord avant ?

On peut imaginer un notaire. Il demande à chacun : « êtes-vous prêt ? » Tous répondent oui, et
s'engagent à ne plus bouger. Puis il annonce : « signez ». C'est la **validation en deux phases**, ou
2PC.

Elle fonctionne, et **elle suffit si** tous les participants savent la parler et répondent vite. Mais
pendant que l'on attend le notaire, chacun garde ses comptes bloqués. S'il s'évanouit entre les deux
questions, tout le monde reste figé, le stylo en l'air. Avec une banque étrangère que l'on ne maîtrise
pas, il faut trouver autre chose.

---

## Comment vous annulez un voyage

Vous réservez un vol, puis un hôtel, puis une voiture. Plus aucune voiture n'est disponible. Que
faites-vous ? Vous ne remontez pas le temps. Vous **annulez** l'hôtel, puis le vol.

Chaque réservation était définitive. Chacune a aussi son geste contraire. Écrivons cela :

```python
def executer(etapes):
    faites = []
    for nom, faire, defaire in etapes:
        try:
            faire()
        except Exception as erreur:
            print(f"{nom} : {erreur}")
            for nom_fait, annuler in reversed(faites):
                annuler()
                print(f"on annule : {nom_fait}")
            return "annulé"
        faites.append((nom, defaire))
    return "réussi"


paris = {"Alice": 500}


def debiter():
    paris["Alice"] -= 100


def rembourser():
    paris["Alice"] += 100


print(executer([
    ("débit à Paris", debiter, rembourser),
    ("crédit à Londres", lambda: crediter_londres(100), None),
]))
# crédit à Londres : ce compte est fermé
# on annule : débit à Paris
# annulé
print(paris)  # {'Alice': 500}
```

Une suite d'étapes, chacune définitive, chacune avec son geste contraire : cela s'appelle une **saga**.
Le geste contraire est une **compensation**. On les exécute dans l'ordre inverse, comme on défait une
pile d'assiettes.

---

## Compenser n'est pas effacer

Une transaction annulée n'a jamais existé aux yeux des autres. Une étape compensée, si. Pendant quelques
secondes, Alice a vraiment eu 400 €. Elle a pu le voir, et d'autres opérations ont pu passer.

Voici le piège qui en découle. Pour rembourser Alice, on pourrait avoir l'idée de remettre le solde
d'avant :

```python
solde_avant = paris["Alice"]    # 500
paris["Alice"] -= 100           # la saga débite

paris["Alice"] += 2000          # le salaire d'Alice arrive pendant ce temps

paris["Alice"] = solde_avant    # « on remet comme avant »
print(paris["Alice"])           # 500
```

Son salaire vient de disparaître. Il ne faut pas remettre la **photo** d'avant, il faut faire le
**mouvement** contraire :

```python
paris["Alice"] = 500
paris["Alice"] -= 100
paris["Alice"] += 2000
paris["Alice"] += 100           # on rend ce que l'on a pris
print(paris["Alice"])           # 2500
```

C'est la règle du comptable, vue au [jour 21](../jour-21/README.md) : on ne gomme pas, on ajoute une
ligne.

### Commencer par ce qui s'annule, finir par ce qui ne s'annule pas

Certains gestes n'ont pas de contraire. Un SMS envoyé est lu. Un billet sorti du distributeur est dans
une poche. Placez-les donc en **dernier**, quand plus rien ne peut échouer. Et commencez par ce qui ne
coûte rien : vérifier que le compte de Londres est ouvert, par exemple.

### « Je ne sais pas » est une réponse

Il existe pire qu'un refus : le silence. Vous demandez le débit, et aucune réponse ne vient. A-t-il eu
lieu ? Peut-être que oui, et que seule la réponse s'est perdue.

Si vous supposez que non, l'argent peut avoir disparu. Si vous remboursez à tout hasard, vous offrez
peut-être 100 € à Alice. La seule issue est de **redemander**, avec le même numéro d'opération : « si
vous avez déjà fait le débit n° 7, ne le refaites pas, dites-le-moi ». C'est l'idempotence du
[jour 18](../jour-18/README.md), et une saga ne tient pas debout sans elle.

### Et si l'annulation échoue ?

Paris tombe en panne au moment de rembourser. On ne peut pas annuler l'annulation. On réessaie donc,
encore et encore. Et si rien n'y fait, on prévient **un humain**, avec tous les détails. Une saga
sérieuse a toujours cette dernière page.

---

## Un chef ou une danse ?

Qui décide de l'étape suivante ? Il y a deux écoles :

| | **Orchestration** | **Chorégraphie** |
|---|---|---|
| L'image | Un chef d'orchestre | Des danseurs qui se regardent |
| Comment | Un programme appelle chaque étape | Chacun réagit au message du précédent |
| Pour comprendre l'ensemble | On lit un seul fichier | On lit tous les services |
| Le risque | Le chef finit par tout savoir | Plus personne ne sait qui fait quoi |
| Convient à | Un parcours long, avec des annulations | Deux ou trois réactions simples |

Pour de l'argent, le chef d'orchestre rassure. C'est le choix de BankCore.

---

## Dans BankCore

[SagaOrchestrator](../../src/bankcore/application/saga/saga.py) est notre fonction `executer`, avec un
journal en plus. Un virement international y devient quatre étapes : débiter, convertir, créditer,
prévenir.

```python
from bankcore.application.saga.saga import create_international_transfer_saga
from bankcore.services.account_service.service import AccountService
from bankcore.services.shared.service_client import ServiceClient

service = AccountService()
comptes = ServiceClient("account-service", service.handle)
alice = comptes.post("/accounts", {"owner_name": "Alice", "initial_deposit": 500}).body["account_id"]

saga = create_international_transfer_saga(service)
resultat = saga.execute({
    "from_account_id": alice, "to_account_id": "LONDRES-404", "amount": 100,
    "from_currency": "EUR", "to_currency": "GBP",
})

print(resultat.status.name, "à l'étape", resultat.failed_step)
# COMPENSATED à l'étape CreditDestination
print(comptes.get(f"/accounts/{alice}").body["balance"])  # 500.0
```

Une saga finit toujours dans l'un de ces états, et le dernier est celui qui réveille quelqu'un :

```mermaid
flowchart LR
    A[RUNNING] -->|tout réussit| B[COMPLETED]
    A -->|une étape échoue| C[COMPENSATING]
    C -->|tout est annulé| D[COMPENSATED]
    C -->|une annulation échoue| E[FAILED<br/>un humain doit intervenir]
```

### Le salaire effacé

Tous les pièges de cette page, BankCore y est tombé avant vous. Pour annuler un débit, la première
version remettait l'ancien solde. Un salaire arrivé entre-temps disparaissait avec. Et quand la
réponse au débit se perdait, la saga se déclarait « compensée », alors que l'argent était parti.

Ces deux défauts venaient de la même habitude : les autres services **dictaient** le solde au service
des comptes. Ils lui demandent désormais un mouvement, avec un numéro :

```python
debit = {"amount": -100, "operation_id": "op-7"}

premier = comptes.post(f"/accounts/{alice}/movements", debit)
second = comptes.post(f"/accounts/{alice}/movements", debit)  # pas de réponse ? on redemande
print(premier.body["applied"], second.body["applied"])  # True False

comptes.post(f"/accounts/{alice}/movements", {"amount": 2000, "operation_id": "salaire"})
comptes.post(f"/accounts/{alice}/reversals", {"operation_id": "op-7"})
print(comptes.get(f"/accounts/{alice}").body["balance"])  # 2500.0
```

Le débit répété n'a compté qu'une fois, et l'annulation a rendu 100 € sans toucher au salaire.

Mieux encore : on peut annuler une opération **sans savoir si elle a eu lieu**. Si le compte ne la
connaît pas, il note qu'elle est annulée, et la refusera si elle arrive en retard. « Je ne sais pas »
n'est plus un problème.

### Moins trois cents euros

Il y avait plus simple, et plus grave. Virer **-300 €** à Bob débitait Alice de -300 €, donc la
créditait, et prenait l'argent à Bob. Tous les autres chemins de la banque refusaient ce montant depuis
longtemps. Celui-ci, écrit plus tard, avait oublié.

Les [tests](../../tests/test_movements.py) font maintenant tomber la réponse à chaque moment possible
du virement, et ne posent qu'une question : le total est-il toujours le même ?

### Ce qu'il reste à améliorer

- **Le chef n'a pas de mémoire.** Son journal vit dans le programme. S'il s'arrête au milieu, personne
  ne saura qu'il restait quelqu'un à rembourser. L'exercice vous montre une issue.
- **Personne n'est prévenu** quand une saga finit en `FAILED`. L'état est juste, mais il attend que
  quelqu'un le lise.
- **Les comptes n'ont pas de devise.** On convertit 100 € en 87 £, puis on ajoute 87 au compte de
  l'arrivée, sans vérifier qu'il est bien en livres.

---

## Ce que coûte une saga

- **Chaque étape s'écrit deux fois**, à l'endroit et à l'envers. Et l'envers, rarement utilisé, est
  rarement testé.
- **Les états intermédiaires se voient.** Il faut prévoir un mot pour eux : « virement en cours ».
- **Le métier doit s'en mêler.** Que fait-on si l'argent rendu ne suffit plus ? Ce n'est pas une
  question de programmeur.

Avant d'en écrire une, demandez-vous :

> **Ces données ont-elles vraiment besoin d'être dans deux bases différentes ?**

Si elles changent toujours ensemble, remettez-les ensemble. Une transaction du jour 14 vaudra toujours
mieux qu'une saga bien écrite.

---

## À vous de jouer

Le chef d'orchestre s'évanouit au milieu du morceau. Heureusement, il note chaque étape terminée dans un
carnet qui survit :

```python
carnet = []
comptes_paris = {"Alice": 500}

annulations = {
    "débit": lambda: comptes_paris.update(Alice=comptes_paris["Alice"] + 100),
    "blocage du taux": lambda: print("taux libéré"),
}

comptes_paris["Alice"] -= 100
carnet.append("débit")
carnet.append("blocage du taux")
# ... coupure de courant ...
```

Écrivez `reprendre(carnet)`, appelée au redémarrage, qui annule ce qui avait été fait. Attention : le
courant peut être coupé **pendant** la reprise aussi.

<details>
<summary>Voir une solution</summary>

```python
def reprendre(carnet):
    while carnet:
        annulations[carnet[-1]]()
        carnet.pop()


reprendre(carnet)       # taux libéré
print(comptes_paris)    # {'Alice': 500}

reprendre(carnet)       # une seconde reprise ne fait rien
print(comptes_paris)    # {'Alice': 500}
```

On annule, **puis** on raye. Il reste une fente : si le courant est coupé juste entre les deux, le
remboursement sera fait deux fois. Dans l'autre ordre, il pourrait ne jamais être fait. C'est le dilemme
du facteur, au [jour 18](../jour-18/README.md), et la réponse est la même : donner un numéro à chaque
remboursement, pour que le compte refuse de le recevoir deux fois.

</details>

Les tests du jour vérifient les étapes, les annulations et les réponses perdues :

```bash
PYTHONPATH=src python -m pytest tests/test_saga.py tests/test_movements.py
```

---

## La suite

Londres ne répond plus. Chaque virement attend dix secondes, échoue, puis s'annule. Mille clients
patientent pour une réponse que l'on connaît déjà. Au [jour 24](../jour-24/README.md), on apprend à ne
plus insister.

[← Jour 22](../jour-22/README.md) · [Accueil](../../README.md)
