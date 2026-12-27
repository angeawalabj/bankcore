# Jour 21 — Ne plus effacer le passé

*Architecture du jour : l'Event Sourcing.*

## « Pourquoi 400 € ? »

Alice regarde son compte. Il affiche 400 €. Elle pensait en avoir 500.

Elle ne se plaint de rien, elle pose une question toute simple : « Comment en est-on arrivé là ? »
Vous ouvrez la base de données, et vous y trouvez la réponse suivante :

```text
A1 | Alice | 400
```

Vous relisez la ligne. Elle n'en dit pas plus.

---

## Le dernier mot, et rien d'autre

Depuis le début, nous rangeons le solde comme on écrit sur une ardoise :

```python
comptes = {"A1": 500}

comptes["A1"] = comptes["A1"] - 100
print(comptes["A1"])  # 400
```

À chaque opération, on efface et on réécrit. Le nouveau solde est juste, mais l'ancien n'existe plus,
ni la raison du changement. Un retrait de 100 € ? Quatre fois 25 € de frais prélevés par erreur ? Les
deux histoires laissent exactement la même ardoise.

Pour un jeu ou une liste de courses, on s'en passe très bien. Pour une banque, c'est la question que
poseront le client, le juge et votre propre équipe, le jour où un défaut aura prélevé des frais en
double à trois cents personnes.

---

## Une idée raisonnable : noter à côté

Gardons le solde, et ajoutons un historique. C'est ce que nous avons fait au
[jour 13](../jour-13/README.md), et **cela suffit** à la plupart des applications, **si** tout le monde
pense à écrire aux deux endroits.

```python
solde = 500
historique = [+500]


def retirer(montant):
    global solde
    solde -= montant
    historique.append(-montant)


def corriger_le_solde(nouveau):  # ajoutée un vendredi soir, dans l'urgence
    global solde
    solde = nouveau


retirer(50)
corriger_le_solde(400)

print(solde, sum(historique))  # 400 450
```

Le solde dit 400, l'historique dit 450. Lequel a raison ? Vous avez deux vérités, donc vous n'en avez
plus aucune.

---

## Et si l'on ne gardait que l'histoire ?

Un joueur d'échecs ne photographie pas l'échiquier après chaque coup. Il note les coups. À partir de
cette liste, il peut reconstruire la position finale, ou n'importe quelle position intermédiaire.

Faisons pareil. On ne range plus le solde, on range **ce qui s'est passé** :

```python
journal = [
    (1, "ouverture", 500),
    (2, "retrait", 50),
    (3, "frais", 25),
    (4, "frais", 25),
]


def solde(journal):
    total = 0
    for numero, quoi, montant in journal:
        total += montant if quoi in ("ouverture", "depot", "remboursement") else -montant
    return total


print(solde(journal))      # 400
print(solde(journal[:2]))  # 450
```

Le solde n'est plus une donnée, c'est le résultat d'un calcul. Il ne peut pas contredire l'histoire,
puisqu'il en vient. Et la réponse à Alice est sous nos yeux : les frais ont été prélevés deux fois.
On sait même ce que contenait le compte avant l'erreur.

Cette façon de faire s'appelle l'**Event Sourcing**, « l'événement comme source ».

### Corriger sans gommer

Il faut rendre 25 € à Alice. La tentation est d'effacer la ligne 4. Ce serait mentir : ces frais ont
bien été prélevés. Un comptable ne gomme pas, il ajoute une ligne :

```python
journal.append((5, "remboursement", 25))
print(solde(journal))  # 425
```

On **ajoute**, on ne modifie jamais, on ne supprime jamais. C'est toute la règle.

---

## Trois pièges à connaître

### Rejouer n'est pas refaire

Pour retrouver le solde, on relit tout le journal. Si la fonction qui relit un retrait envoie aussi un
SMS, Alice recevra cinquante messages à chaque consultation de son compte. Même chose pour les
contrôles : l'histoire a déjà eu lieu, on ne la refuse pas après coup.

On sépare donc deux gestes :

| | La **demande** (commande) | Le **fait** (événement) |
|---|---|---|
| On dit | « Retirez 50 € » | « 50 € ont été retirés » |
| On vérifie les règles | Oui | Non, c'est déjà fait |
| Peut-on refuser ? | Oui | Non |
| On envoie le SMS | Oui, après coup | Jamais en relisant |

### Deux guichets, un seul compte

Alice a 100 €. À deux guichets, au même instant, on lit son journal, on y voit 100 €, et on accorde un
retrait de 80 €. Chacun ajoute sa ligne. Le compte tombe à -60 €.

Chaque guichet va donc annoncer jusqu'où il a lu :

```python
class Conflit(Exception):
    pass


def ajouter(journal, fait, deja_lus):
    if len(journal) != deja_lus:
        raise Conflit("quelqu'un a écrit entre-temps, relisez")
    journal.append(fait)


journal_a = [("ouverture", 100)]
lus_guichet_1 = lus_guichet_2 = len(journal_a)

ajouter(journal_a, ("retrait", 80), lus_guichet_1)
try:
    ajouter(journal_a, ("retrait", 80), lus_guichet_2)
except Conflit as erreur:
    print(erreur)  # quelqu'un a écrit entre-temps, relisez
```

Le second guichet relit, voit 20 €, et refuse le retrait. On appelle cela un **verrou optimiste** : on
ne bloque personne à l'avance, on vérifie au moment d'écrire.

### Le journal s'allonge

Un compte ouvert depuis vingt ans, c'est des milliers de lignes à relire. On prend donc de temps en
temps une **photo** : « à la ligne 4 000, le solde était de 312 € ». Il ne reste plus qu'à relire la
suite. Si la photo est perdue ou fausse, on la refait, car elle n'est pas la vérité, seulement un
raccourci.

---

## Ne pas confondre

Plusieurs notions de ce parcours parlent d'« événements » ou de « journal » :

| | Sa question | Si on le perd |
|---|---|---|
| **Événement du domaine** ([jour 12](../jour-12/README.md)) | Qui veut réagir à ce qui vient d'arriver ? | Une réaction manque |
| **Message dans une file** ([jour 18](../jour-18/README.md)) | Comment prévenir un autre service ? | Un service n'est pas prévenu |
| **Journal technique** ([jour 20](../jour-20/README.md)) | Que faisait le programme ? | L'enquête est plus difficile |
| **Event Sourcing** (aujourd'hui) | D'où vient l'état actuel ? | **Le solde lui-même est perdu** |

La dernière colonne fait toute la différence. Ici, le journal n'accompagne pas les données. Il *est*
les données.

---

## Dans BankCore

Deux pièces se partagent le travail, dans
[event_sourcing](../../src/bankcore/domain/event_sourcing) : `InProcessEventStore` est le journal,
et `AccountAggregate` est le compte, qui sait se reconstruire en le relisant.

```python
from bankcore.domain.event_sourcing.aggregate import AccountAggregate, BalanceHistoryProjection
from bankcore.domain.event_sourcing.event_store import ConcurrencyError, InProcessEventStore

registre = InProcessEventStore()

compte = AccountAggregate().open("ACC-001", "Alice", "current", 500)
compte.withdraw(50, "Distributeur")
registre.append_all(compte.pop_pending_events(), expected_version=0)

relu = AccountAggregate.from_events(registre.get_events("ACC-001"))
print(relu.balance, relu.version)  # 450 2
```

`compte.withdraw(50)` vérifie les règles et produit un événement, que `append_all` écrit. À la
relecture, `from_events` applique les faits sans rien revérifier. Ce sont nos deux gestes.

Le verrou optimiste est là aussi :

```python
guichet_1 = AccountAggregate.from_events(registre.get_events("ACC-001"))
guichet_2 = AccountAggregate.from_events(registre.get_events("ACC-001"))

guichet_1.withdraw(400)
registre.append_all(guichet_1.pop_pending_events(), expected_version=guichet_1.version)

guichet_2.withdraw(400)
try:
    registre.append_all(guichet_2.pop_pending_events(), expected_version=guichet_2.version)
except ConcurrencyError:
    print("on relit avant de réessayer")  # on relit avant de réessayer
```

Et l'on peut enfin répondre à Alice, ligne par ligne :

```python
for point in BalanceHistoryProjection.from_store(registre, "ACC-001").history:
    print(point.event_type, point.amount, "->", point.balance)
# AccountOpened 500 -> 500
# MoneyWithdrawn -50 -> 450
# MoneyWithdrawn -400 -> 50
```

Une vue calculée à partir du journal, comme celle-ci, s'appelle une **projection**. On peut en
inventer de nouvelles des années plus tard : le passé est toujours là pour les remplir.

### Le découvert oublié

Alice a négocié une autorisation de découvert de 200 €. Le compte la respectait bien… jusqu'à la
prochaine relecture. Ce choix avait été rangé dans une simple variable, à côté du journal. En
reconstruisant le compte, on obtenait donc le bon solde et la mauvaise limite, et Alice voyait sa carte
refusée.

La leçon tient en une phrase : **ce qui n'est pas dans le journal n'existe pas**. Un réglage qui change
est un événement comme un autre.

```python
compte = AccountAggregate().open("ACC-002", "Alice", "current", 100, min_balance=-200)
registre.append_all(compte.pop_pending_events())

relu = AccountAggregate.from_events(registre.get_events("ACC-002"))
relu.withdraw(250)
print(relu.balance)  # -150
```

### La ligne falsifiée

Chaque événement porte une empreinte, calculée à partir de son contenu. Si quelqu'un modifie un
montant, l'empreinte ne correspond plus. Tout était prêt, sauf un détail : personne ne la vérifiait en
relisant. Un journal falsifié donnait un solde faux, avec le plus grand calme.

Désormais, la lecture s'arrête et le dit. Pour une banque, mieux vaut une erreur bruyante qu'un solde
inventé.

### Ce qu'il reste à améliorer

- **L'empreinte arrête l'accident, pas le voleur.** Celui qui modifie un événement peut aussi
  recalculer son empreinte. Le [jour 26](../jour-26/README.md) reviendra sur ce problème.
- **Il n'y a pas encore de photo** : chaque lecture reprend l'histoire depuis le début.
- **Le registre est en mémoire**, et les services du [jour 16](../jour-16/README.md) ne s'en servent
  pas encore.

---

## Ce que coûte la mémoire

- **Un événement est éternel.** Dans cinq ans, votre programme devra encore comprendre ceux
  d'aujourd'hui, même si vous avez changé d'avis sur leur forme.
- **Effacer devient difficile.** Or, un client peut avoir le droit de faire supprimer ses données
  personnelles. Mieux vaut n'écrire dans le journal qu'un identifiant, et garder le nom ailleurs.
- **Les questions simples se compliquent.** « Quels comptes sont à découvert ? » demanderait de relire
  tous les journaux. Le [jour 22](../jour-22/README.md) s'en occupe.

Avant de vous lancer, demandez-vous :

> **Aurai-je besoin de savoir comment on en est arrivé là ?**

Pour les mouvements d'un compte, oui, toujours. Pour l'adresse e-mail du client, probablement pas. On
peut très bien utiliser l'Event Sourcing pour une seule partie du programme, et garder une simple
table pour le reste.

---

## À vous de jouer

Écrivez la photo. `photographier(journal)` retient le solde et le nombre de lignes déjà lues.
`solde_depuis(photo, journal)` ne relit que la suite. Vérifiez que le résultat est le même qu'en
relisant tout.

<details>
<summary>Voir une solution</summary>

```python
def photographier(journal):
    return {"solde": solde(journal), "lignes_lues": len(journal)}


def solde_depuis(photo, journal):
    return photo["solde"] + solde(journal[photo["lignes_lues"]:])


photo = photographier(journal)
journal.append((6, "depot", 100))
journal.append((7, "retrait", 30))

print(solde_depuis(photo, journal), solde(journal))  # 495 495
```

Deux lignes relues au lieu de sept. Et remarquez ce que la photo n'a **pas** changé : le journal est
intact. On peut la jeter et la refaire à tout moment, par exemple après avoir corrigé une erreur dans
`solde()`. C'est pourquoi on ne supprime pas les vieilles lignes, même photographiées.

</details>

Les tests du jour vérifient le journal, la relecture et le verrou :

```bash
PYTHONPATH=src python -m pytest tests/test_event_sourcing.py
```

---

## La suite

Votre journal sait tout, mais il répond lentement. La page d'accueil de la banque, elle, affiche des
milliers de soldes par minute, et n'a pas le temps de relire vingt ans d'histoire. Au
[jour 22](../jour-22/README.md), on écrit d'un côté et on lit de l'autre.

[← Jour 20](../jour-20/README.md) · [Accueil](../../README.md)
