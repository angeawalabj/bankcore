# Jour 29 — « Qui a décidé ça ? »

*Sujet du jour : les ADR (Architecture Decision Records), ou la mémoire des décisions.*

## La nouvelle

Nora est arrivée lundi. Elle a lu le code pendant deux jours, avec attention, et elle a des questions.

— Pourquoi SQLite, et pas PostgreSQL ?

— C'était là quand je suis arrivé, dit l'un.

— Et RabbitMQ ? Il figure dans le fichier Docker, mais rien ne s'y connecte.

— Il doit y avoir une raison, dit l'autre.

Il y en avait une. Elle avait pris une heure de discussion, un an plus tôt, entre deux personnes. L'une a
quitté la banque. L'autre se souvient surtout qu'il faisait chaud.

Le code dit ce que le programme fait. Il ne dit pas **ce que vous avez refusé de faire**, ni pourquoi.

---

## La barrière au milieu du champ

Vous vous promenez, et une barrière coupe le chemin. Elle ne garde rien. Votre premier réflexe est de
l'enlever.

L'écrivain G. K. Chesterton donnait ce conseil : n'enlevez une barrière que lorsque vous savez pourquoi on
l'a mise. Il y a peut-être un taureau.

Nora trouve la sienne dans le code des messages :

```text
idempotency_key = f"{current.message_id}:{id(consumer)}"
```

Pourquoi `id(consumer)`, ce numéro illisible, quand chaque consommateur a un joli nom ? Elle remplace, tout
a l'air de marcher, elle enregistre. Or deux consommateurs du même type portent le **même nom**. Le premier
reçoit le message. Le second passe pour l'avoir déjà lu, et ne le reçoit jamais. Sans la moindre erreur.

Il y avait un taureau.

---

## Où l'écrire ?

Le premier réflexe est un commentaire, au-dessus de la ligne. **Cela suffit si** la décision tient dans
cette ligne. Mais « nous n'utiliserons aucun framework » ne se trouve sur aucune ligne en particulier.

| L'endroit | Répond bien à | Ce qui lui manque |
|---|---|---|
| Un commentaire | Pourquoi cette ligne est-elle bizarre ? | La vue d'ensemble |
| Un message de commit | Pourquoi ce changement ? | On le trouve seulement si l'on sait quoi chercher |
| Le README | Comment utiliser le projet ? | Il décrit le présent, pas les choix écartés |
| Une discussion | Tout, sur le moment | Elle s'envole |
| **Un ADR** | Pourquoi ce choix, et pas un autre ? | Quelqu'un doit l'écrire |

Un ADR est une page, rangée **avec le code**, dans le même dépôt. Une décision, une page.

---

## Ce qu'elle contient

```text
# ADR-042 — Garder les comptes dans SQLite

Statut : accepté, 12 mars 2026

## Contexte
Une agence, quelques milliers de comptes, un seul serveur qui écrit.
Personne dans l'équipe n'administre de base de données.

## Décision
Les comptes sont dans un fichier SQLite.

## Conséquences
+ Rien à installer. Une sauvegarde est une copie de fichier.
- Un seul programme peut écrire à la fois.

## Écarté
PostgreSQL : il faudrait l'installer, le surveiller et le mettre à jour.

## À revoir si
Un second serveur doit écrire dans les mêmes comptes.
```

Trois lignes font presque toute sa valeur :

- **Le contexte**, car une bonne décision peut devenir mauvaise sans que personne ne se soit trompé.
- **Le signe moins.** Un ADR qui n'a que des avantages est une publicité. Tout choix a un prix, et c'est ce
  prix que Nora veut connaître.
- **« À revoir si ».** Le jour où un second serveur arrive, personne n'aura à se demander si l'on a le droit
  d'en reparler.

### On n'efface pas, on remplace

La décision change ? L'ancienne page reste, avec un nouveau statut : « remplacée par l'ADR-031 ». C'est la
leçon du [jour 21](../jour-21/README.md), appliquée à vos idées. Savoir que l'on a déjà essayé, et
pourquoi l'on a renoncé, évite de recommencer la même erreur deux ans plus tard.

### Faut-il tout écrire ?

Surtout pas. Écrivez un ADR quand au moins l'une de ces réponses est oui :

- Revenir en arrière coûterait-il cher ?
- Avions-nous plusieurs solutions raisonnables ?
- Un nouveau venu trouvera-t-il cela étrange ?

Le nom d'une variable n'en mérite pas. La façon dont la banque numérote ses comptes, si.

---

## Une décision qui se vérifie

Un document ne proteste pas quand on le contredit. Certaines décisions peuvent pourtant se vérifier
**toutes seules**. L'[ADR-001](../adr/ADR-001-stdlib-only.md) de BankCore dit : « aucune bibliothèque
extérieure ». Demandons au code s'il est d'accord, depuis la racine du projet :

```python
import ast
import sys
from pathlib import Path


def modules_importes(fichier):
    for noeud in ast.walk(ast.parse(fichier.read_text())):
        if isinstance(noeud, ast.Import):
            yield from (alias.name for alias in noeud.names)
        elif isinstance(noeud, ast.ImportFrom) and noeud.level == 0:
            yield noeud.module


permis = set(sys.stdlib_module_names) | {"bankcore"}
intrus = {
    module
    for fichier in Path("src").rglob("*.py")
    for module in modules_importes(fichier)
    if module.split(".")[0] not in permis
}
print(intrus)  # set()
```

Aucun intrus. Cette vérification fait maintenant partie des
[tests](../../tests/test_decisions.py). Elle répondra à celui qui importe une bibliothèque un soir de
fatigue, avant même qu'un collègue ne s'en aperçoive.

---

## Dans BankCore

Le dossier [docs/adr](../adr/README.md) contient douze décisions. En voici quelques-unes, avec la question à
laquelle elles répondent :

| ADR | La question de Nora |
|---|---|
| [001](../adr/ADR-001-stdlib-only.md) | Pourquoi ni FastAPI, ni SQLAlchemy, ni vrai RabbitMQ ? |
| [004](../adr/ADR-004-port-dans-application.md) | Pourquoi l'interface du dépôt n'est-elle pas rangée à côté de SQLite ? |
| [006](../adr/ADR-006-saga-orchestration.md) | Pourquoi un chef d'orchestre pour les virements internationaux ? |
| [007](../adr/ADR-007-idempotence-par-instance.md) | Pourquoi `id(consumer)` ? Le taureau est là. |
| [009](../adr/ADR-009-taux-dans-les-evenements.md) | Pourquoi un compte rechargé pouvait-il perdre son taux d'intérêt ? |

La première donne enfin la raison de RabbitMQ. Le projet veut montrer comment fonctionne une file de
messages, et non comment se connecter à celle d'un autre. SQLite, lui, est fourni avec Python.

L'ADR-009 a une histoire à part. Elle a commencé par un aveu : « ce taux se perd, et nous ne le corrigeons
pas encore ». Des mois plus tard, on y a ajouté la solution. Un ADR peut aussi porter une **dette**,
pourvu qu'elle soit écrite.

### Quand le code n'a pas lu la décision

Relire ces pages réserve des surprises. L'ADR-005 explique que les comptes sont numérotés par des UUID. Un
UUID est un très long numéro tiré au hasard, si long qu'en pratique on ne tire jamais deux fois le même. La
décision est bonne, et bien argumentée.

Le code, lui, n'en gardait que les **huit premiers caractères**. C'est plus joli à l'écran. Calculons :

```python
import math


def risque_de_doublon(comptes, caracteres):
    possibles = 16 ** caracteres
    return 1 - math.exp(-comptes * (comptes - 1) / (2 * possibles))


print(f"{risque_de_doublon(77_000, 8):.0%}")   # 50%
print(f"{risque_de_doublon(77_000, 32):.0%}")  # 0%
```

Avec soixante-dix-sept mille clients, il y avait une chance sur deux que deux personnes reçoivent le même
numéro de compte. Ce jour-là, le second compte aurait **pris la place** du premier.

Personne n'a menti. L'un a écrit la décision, l'autre a écrit le code, et rien ne les comparait.

Le numéro est maintenant complet. Et si le hasard s'en mêlait tout de même, le second compte serait
refusé :

```python
from bankcore.account_factory import AccountFactory
from bankcore.application.ports import DuplicateAccountError
from bankcore.infrastructure.persistence.in_memory_repository import InMemoryAccountRepository

comptes = InMemoryAccountRepository()
alice = AccountFactory.create("current", "Alice", 5_000)
print(len(alice.account_id))  # 32

comptes.add(alice)
try:
    comptes.add(alice)
except DuplicateAccountError:
    print("numéro déjà pris")  # numéro déjà pris
```

### La règle que nous n'avions pas suivie

L'[ADR-002](../adr/ADR-002-backward-compatibility.md) promettait que les anciens tests ne changeraient
jamais. C'était devenu faux. Certains décrivaient un défaut, et le protégeaient. Une route dangereuse a
aussi été retirée, exprès.

Nous aurions pu effacer la promesse. Nous avons préféré écrire, à la suite, ce que nous avions vraiment
fait, et pourquoi. Une décision qui avoue avoir changé reste plus utile qu'une décision parfaite que
personne ne respecte.

### Ce qu'il reste à améliorer

- **Toutes les décisions ne se vérifient pas.** Un test surveille l'ADR-001, et un autre l'ADR-005.
  Personne ne surveille les choix qui tiennent en une phrase, comme « nous garderons un seul étage qui
  insiste » le jour où un troisième service arrivera.
- **La reconnaissance par `id(consumer)` a ses limites.** Ce numéro change à chaque démarrage. Avec une
  vraie file de messages, il faudrait un nom stable, choisi pour chaque consommateur.

---

## Ce que coûte la mémoire

- **Une demi-heure par décision.** C'est beaucoup, jusqu'au jour où l'on en économise trois.
- **Des pages qui vieillissent.** Un ADR faux est pire que pas d'ADR, car on lui fait confiance.
- **Le risque du cérémonial.** Si chaque choix demande une page et trois signatures, on finira par décider
  dans le couloir.

Avant de clore une discussion, demandez-vous :

> **Si quelqu'un défait ce choix dans un an, que devrait-il savoir d'abord ?**

Écrivez cette réponse. C'est votre ADR.

---

## À vous de jouer

Au [jour 23](../jour-23/README.md), BankCore a cessé de modifier directement les soldes. Chaque mouvement
d'argent porte désormais un numéro, et le service des comptes refuse d'appliquer deux fois le même. Écrivez
l'ADR de cette décision, en une quinzaine de lignes. N'oubliez ni le signe moins, ni « à revoir si ».

<details>
<summary>Voir une solution</summary>

```text
# ADR-011 — Numéroter chaque mouvement d'argent

Statut : accepté

## Contexte
Le service des virements demandait : « mets le solde à 900 € ».
Quand la réponse se perdait, il ne savait pas si l'argent avait bougé.
Répéter la demande pouvait effacer un dépôt arrivé entre-temps.

## Décision
On demande un mouvement (« retire 100 €, opération OP-7 »), jamais un solde.
Le service des comptes applique chaque numéro une seule fois.

## Conséquences
+ Une demande sans réponse peut être répétée sans danger.
+ Un mouvement peut être annulé par son numéro.
- Il faut conserver les numéros déjà vus.
- L'ancienne route, qui modifiait le solde, disparaît : ses clients doivent changer.

## Écarté
Vérifier le solde avant de répéter : un autre mouvement a pu passer entre les deux.

## À revoir si
La liste des numéros devient trop grande. Il faudra décider combien de temps les garder.
```

La vôtre est sûrement différente, et c'est normal. Celle de BankCore est
[dans le dossier](../adr/ADR-011-mouvements-numerotes.md). Posez-vous une seule question : Nora, en la lisant,
saurait-elle ce qui casserait si elle remettait l'ancienne route ?

</details>

---

## La suite

Nora a lu les décisions. Elle comprend les choix, un par un. « Et vous auriez un plan ? demande-t-elle.
Quelque chose qui tienne sur une feuille, pour que je voie tout d'un coup ? » C'est le dernier jour, et il
est temps de prendre un peu de hauteur. Rendez-vous au [jour 30](../jour-30/README.md).

[← Jour 28](../jour-28/README.md) · [Accueil](../../README.md)
