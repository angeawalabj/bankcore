# Jour 22 — Un guichet pour écrire, un écran pour lire

*Architecture du jour : CQRS.*

## La question du directeur

Le journal du [jour 21](../jour-21/README.md) est une merveille : il explique chaque centime d'Alice.
Le directeur entre alors dans votre bureau avec une demande de rien du tout.

« Je voudrais voir, sur mon écran, les dix comptes les mieux remplis. »

Il y a deux cent mille comptes. Pour connaître le solde d'un seul, il faut relire son journal. Pour
connaître les dix plus gros, il faut donc relire **tous les journaux de la banque**. Et il voudrait que
l'écran se rafraîchisse toutes les dix secondes.

---

## Compter ce que l'on relit

Commençons petit, avec quatre lignes de journal. On compte chaque ligne relue :

```python
journal = [
    ("Alice", 500), ("Bob", 200), ("Alice", -100), ("Chloé", 900),
]
lignes_relues = 0


def solde(titulaire):
    global lignes_relues
    total = 0
    for nom, montant in journal:
        lignes_relues += 1
        if nom == titulaire:
            total += montant
    return total


titulaires = {nom for nom, _ in journal}
classement = sorted(titulaires, key=solde, reverse=True)

print(classement)      # ['Chloé', 'Alice', 'Bob']
print(lignes_relues)   # 12
```

Quatre lignes de journal, douze lectures. Le tout pour afficher trois noms.

---

## « Il suffit d'optimiser »

Premier réflexe : ranger mieux. On classe le journal par client, on ajoute un index. Bonne idée, et
**cela suffit** très souvent, **si** vos lectures ressemblent à vos écritures.

Ce n'est pas le cas ici. Regardez ce que chacun attend de la même donnée :

| | Le guichet qui **écrit** | L'écran qui **lit** |
|---|---|---|
| Il s'occupe | D'un compte à la fois | De tous les comptes |
| Il a besoin | Des règles : solde, plafond, découvert | De colonnes prêtes à afficher |
| Il tolère un léger retard | Jamais | Souvent |
| En une minute | Quelques virements | Des milliers de consultations |

Une seule structure ne peut pas être parfaite pour les deux. À force de compromis, elle devient
moyenne partout.

---

## Deux modèles pour une même banque

Dans un restaurant, la cuisine et la salle ne partagent pas le même document. Le chef a ses fiches
techniques, avec les pesées et les cuissons. Le client a la carte, avec les noms et les prix. Personne
ne demande au client de lire les fiches, et la carte est réimprimée quand la cuisine change.

Donnons sa carte au directeur : un tableau des soldes, toujours prêt, mis à jour à chaque nouvelle
ligne.

```python
tableau = {}


def mettre_a_jour(nom, montant):
    tableau[nom] = tableau.get(nom, 0) + montant


def ecrire(nom, montant):
    journal.append((nom, montant))
    mettre_a_jour(nom, montant)


for nom, montant in journal:  # on rattrape le passé, une seule fois
    mettre_a_jour(nom, montant)

ecrire("Bob", 1000)

print(sorted(tableau, key=tableau.get, reverse=True))  # ['Bob', 'Chloé', 'Alice']
```

Plus aucune ligne à relire. Le travail n'a pas disparu, il a changé de moment : on le fait une fois à
l'écriture, au lieu de le refaire à chaque lecture.

Cette séparation s'appelle **CQRS**, pour *Command Query Responsibility Segregation*. Une **commande**
change quelque chose, une **requête** demande quelque chose, et chacune a son propre modèle.

```mermaid
flowchart LR
    A[Virement] -->|commande| B[Modèle d'écriture<br/>les règles]
    B --> C[(Journal)]
    C -->|mise à jour| D[(Tableau prêt à lire)]
    E[Écran du directeur] -->|requête| D
```

### Le tableau est jetable

Demain, le directeur voudra le nombre d'opérations par client. Pas besoin d'y avoir pensé à l'avance :
on ajoute une seconde carte, et on relit le journal **une fois** pour la remplir.

```python
from collections import Counter

operations = Counter(nom for nom, _ in journal)
print(operations["Alice"], operations["Bob"])  # 2 2
```

Et si un tableau est faux, à cause d'un défaut dans son calcul ? On corrige, on l'efface, on le
reconstruit. La vérité est restée dans le journal.

---

## Trois confusions fréquentes

- **CQRS n'exige pas l'Event Sourcing.** Les deux vont bien ensemble, mais l'un existe sans l'autre.
  Une base classique avec une table préparée pour l'écran d'accueil, c'est déjà du CQRS.
- **CQRS n'exige pas deux bases de données.** Deux classes, l'une pour écrire, l'autre pour lire,
  suffisent pour commencer.
- **Ce n'est pas un cache.** Le cache du [jour 17](../jour-17/README.md) garde la copie d'une
  réponse, et l'oublie au bout d'un moment. Un modèle de lecture a sa propre forme, et il est mis à
  jour par les événements, pas par l'horloge.

---

## Le virement qui n'est pas encore là

Dans notre exemple, le tableau est mis à jour aussitôt. Dans une grande banque, il l'est un peu plus
tard, par un message du [jour 18](../jour-18/README.md). Alice vire 100 €, revient à l'accueil, et voit
son ancien solde. Elle recommence le virement.

On dit que les données sont **cohérentes à terme** : elles seront justes, mais pas tout de suite.
Trois règles évitent les ennuis :

1. **On ne décide jamais d'après l'écran.** « Alice a-t-elle assez d'argent ? » se demande toujours au
   modèle d'écriture.
2. **On montre à l'auteur ce qu'il vient de faire.** La réponse au virement contient déjà le nouveau
   solde : affichez-le, sans repasser par le tableau.
3. **On affiche l'heure.** « Solde à 14 h 05 » est une phrase honnête.

---

## Dans BankCore

Tout se trouve dans [cqrs.py](../../src/bankcore/application/cqrs/cqrs.py). `CQRSFacade` a deux portes,
et il faut choisir la bonne :

```python
from bankcore.application.cqrs.cqrs import (
    CQRSFacade, GetBalanceQuery, GetTransactionHistoryQuery, ListAccountsQuery,
    OpenAccountCommand, TransferCommand,
)

banque = CQRSFacade()
banque.handle_command(OpenAccountCommand("ACC-A", "Alice", "current", 500))
banque.handle_command(OpenAccountCommand("ACC-B", "Bob", "current", 200))

resultat = banque.handle_command(TransferCommand("ACC-A", "ACC-B", 100))
print(resultat.success, resultat.version)  # True 2

print(banque.handle_query(GetBalanceQuery("ACC-A")))  # 400
for compte in banque.handle_query(ListAccountsQuery())["accounts"]:
    print(compte["owner_name"], compte["balance"])
# Alice 400
# Bob 300
```

La commande ne renvoie que son résultat, pas les données du compte. Les requêtes, elles, lisent trois
tableaux préparés d'avance : les soldes, les résumés et les historiques. Elles n'ouvrent jamais le
journal.

### Eve prend la place d'Alice

Pendant un temps, ouvrir un compte avec un numéro déjà pris fonctionnait très bien. Eve demandait le
numéro d'Alice, déposait 5 €, et le journal notait sagement une seconde ouverture. À la relecture, le
compte s'appelait Eve et contenait 5 €. Les économies d'Alice n'étaient plus nulle part.

La banque vérifiait les montants, les découverts, les taux. Personne n'avait pensé à vérifier que le
compte n'existait pas déjà.

```python
resultat = banque.handle_command(OpenAccountCommand("ACC-A", "Eve", "current", 5))
print(resultat.success, resultat.error)  # False Account ACC-A already exists.
```

Du côté de l'écriture, deux autres règles protègent maintenant l'argent. Un virement écrit le débit et
le crédit **d'un seul bloc**. Et si quelqu'un a écrit entre-temps, la commande relit le compte et
recommence, règles comprises : de quatre retraits simultanés de 80 € sur 100 €, un seul passe.

### Le tableau qui se répare

Le tableau de lecture oubliait les frais et comptait deux fois un événement reçu deux fois. Il
fonctionne désormais autrement : il retient la dernière version connue de chaque compte, et demande au
journal **ce qui s'est passé depuis**. Un doublon ne lui apprend rien. Un retard se rattrape tout seul.

Et s'il est faux malgré tout, on le refait :

```python
banque.read_store.get_balance("ACC-A").balance = 1_000_000  # une fausse manœuvre
print(banque.handle_query(GetBalanceQuery("ACC-A")))  # 1000000

banque.rebuild_read_models()
print(banque.handle_query(GetBalanceQuery("ACC-A")))  # 400
```

Essayez donc d'en faire autant avec un solde rangé dans une simple table.

### Ce qu'il reste à améliorer

- **Le tableau est mis à jour tout de suite**, dans le même programme. C'est confortable, mais
  l'écriture attend la fin de ce travail.
- **Tout est en mémoire**, le journal comme les tableaux.
- **Les services du [jour 16](../jour-16/README.md) ne s'en servent pas encore.** Ils gardent un seul
  modèle, et ce n'est pas un défaut : ils n'ont pas d'écran de directeur à nourrir.

---

## Ce que coûte la séparation

- **Deux modèles à entretenir.** Une nouvelle information doit être ajoutée des deux côtés. Oubliez-en
  un, et l'écran contredira le guichet.
- **Un retard à expliquer**, à vos utilisateurs comme à vos collègues.
- **Une tentation**, celle d'en mettre partout. La plupart des écrans d'une application se contentent
  très bien d'une table.

Avant de séparer, demandez-vous :

> **Ceux qui lisent et ceux qui écrivent ont-ils vraiment besoin de la même chose ?**

Si oui, gardez un seul modèle. Si une seule page est lente, donnez-lui son tableau, à elle seulement.

---

## À vous de jouer

Voici un modèle de lecture minuscule. Le message « +50 € » lui parvient deux fois, comme au
[jour 18](../jour-18/README.md) :

```python
class Tableau:
    def __init__(self):
        self.soldes = {}

    def recevoir(self, compte, version, montant):
        self.soldes[compte] = self.soldes.get(compte, 0) + montant


tableau = Tableau()
for message in [("A", 1, 500), ("A", 2, 50), ("A", 2, 50)]:
    tableau.recevoir(*message)

print(tableau.soldes["A"])  # 600
```

1. Servez-vous du numéro de version pour obtenir 550.
2. Que devrait faire le tableau s'il reçoit la version 4 juste après la version 2 ?

<details>
<summary>Voir une solution</summary>

```python
class Tableau:
    def __init__(self):
        self.soldes = {}
        self.versions = {}

    def recevoir(self, compte, version, montant):
        connue = self.versions.get(compte, 0)
        if version <= connue:
            return  # déjà vu
        if version != connue + 1:
            raise LookupError(f"il manque la version {connue + 1}")
        self.soldes[compte] = self.soldes.get(compte, 0) + montant
        self.versions[compte] = version


tableau = Tableau()
for message in [("A", 1, 500), ("A", 2, 50), ("A", 2, 50)]:
    tableau.recevoir(*message)

print(tableau.soldes["A"])  # 550

try:
    tableau.recevoir("A", 4, 10)
except LookupError as erreur:
    print(erreur)  # il manque la version 3
```

Un numéro déjà vu s'ignore. Un numéro sauté est plus grave : si on l'acceptait, le solde resterait faux
pour toujours, sans que personne le sache. Mieux vaut s'arrêter, puis relire le journal, qui a gardé la
version 3.

Le même numéro protège aussi l'écriture. Un compte neuf en est à la version 0. Exiger cette version au
moment d'ouvrir un compte suffit à laisser Eve à la porte.

</details>

Les tests du jour vérifient les commandes, les requêtes et leur séparation :

```bash
PYTHONPATH=src python -m pytest tests/test_cqrs.py
```

---

## La suite

Un virement tient en une seule écriture tant que les deux comptes sont dans le même journal. Mais si le
compte de Bob est dans un autre service, ou dans une autre banque ? Le débit réussit, le crédit échoue,
et aucune transaction ne peut couvrir les deux. Au [jour 23](../jour-23/README.md), on apprend à revenir
sur ses pas.

[← Jour 21](../jour-21/README.md) · [Accueil](../../README.md)
