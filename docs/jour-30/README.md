# Jour 30 — Prendre de la hauteur

*Sujet du jour : dessiner une architecture avec le modèle C4, puis regarder le chemin parcouru.*

## « Vous auriez un plan ? »

Nora a lu les décisions, elle comprend chaque choix. Il lui manque l'ensemble. « Quelque chose qui tienne
sur une feuille », avait-elle demandé.

Vous prenez un feutre, et vous commencez par ce que vous connaissez le mieux. Une boîte pour `Account`. Une
pour `FeeCalculator`. Une flèche. Encore une boîte. Au bout d'un quart d'heure, le tableau est plein, et
Nora a poliment cessé de poser des questions.

Combien de boîtes faudrait-il, au juste ? Comptons les fichiers de BankCore, et les liens entre eux :

```python
import ast
from pathlib import Path

racine = Path("src/bankcore")


def imports_internes(fichier):
    for noeud in ast.walk(ast.parse(fichier.read_text())):
        if isinstance(noeud, ast.ImportFrom) and (noeud.module or "").startswith("bankcore."):
            yield noeud.module


fichiers = [f for f in racine.rglob("*.py") if f.name != "__init__.py"]
liens = {(f, module) for f in fichiers for module in imports_internes(f)}

print(len(fichiers) > 50, len(liens) > 100)  # True True
```

Plus de cinquante boîtes, et plus de cent flèches. Ce dessin serait exact. Il serait aussi parfaitement
inutile, comme une carte aussi grande que le pays.

---

## Une carte pour chaque question

Pour traverser un pays, vous n'emportez pas le plan des égouts. Une carte routière, puis un plan de la
ville, puis le nom d'une rue. Chacune oublie volontairement presque tout.

Le **modèle C4**, imaginé par Simon Brown, propose quatre échelles :

| Niveau | On y voit | La question | Pour qui ? |
|---|---|---|---|
| **1. Contexte** | Le système, et ceux qui l'entourent | À quoi sert-il, et à qui ? | Tout le monde |
| **2. Conteneurs** | Ce qui s'exécute séparément : services, bases | Qu'est-ce qui tourne, et qui parle à qui ? | Développeurs, exploitants |
| **3. Composants** | Les grandes parties d'un conteneur | Où vais-je modifier le code ? | Ceux qui y travaillent |
| **4. Code** | Les classes | Comment est-ce écrit ? | Presque personne : le code le dit déjà |

« Conteneur » est ici plus large que chez Docker. Une base de données en est un, une application mobile
aussi.

La plupart des projets n'ont besoin que des deux premiers.

---

## BankCore, vu du ciel

### Niveau 1 : le contexte

```mermaid
flowchart LR
    P(["Une personne qui essaie BankCore"]) -->|ouvre des comptes, vire de l'argent| B["<b>BankCore</b><br/>cœur bancaire pédagogique"]
```

C'est tout ? Oui. Pas d'autre banque, pas d'envoi de SMS, pas de service de change. BankCore en parle,
il ne s'y connecte pas. Il est tentant d'ajouter ces boîtes, car elles font sérieux. Mais un plan qui montre
un pont inexistant est plus dangereux que pas de plan du tout.

### Niveau 2 : les conteneurs

Voici ce que lance vraiment la commande Docker du README :

```mermaid
flowchart LR
    P(["Une personne"]) -->|HTTP 8002| V["<b>Service des virements</b><br/>Python"]
    P -->|HTTP 8001| C["<b>Service des comptes</b><br/>Python"]
    V -->|"HTTP, mouvements numérotés,<br/>derrière un disjoncteur"| C
    C --> D[("Comptes<br/>SQLite")]
    V -.-> H["Historique des virements<br/>en mémoire, perdu à l'arrêt"]
```

Une flèche porte un **verbe**, ou au moins un moyen. « HTTP, mouvements numérotés » vous apprend quelque
chose. Une flèche nue vous dit seulement que deux boîtes se connaissent.

Redis et RabbitMQ figurent dans le fichier Compose, mais pas ici : personne ne leur parle.

### Niveau 3 : à l'intérieur du service des comptes

```mermaid
flowchart TB
    S["<b>server.py</b><br/>comprend HTTP"] --> A["<b>AccountService</b><br/>les routes, les mouvements"]
    A --> B["<b>BankApplicationService</b><br/>les cas d'usage (jour 11)"]
    A --> R
    B --> M["<b>Account</b><br/>les règles de la banque"]
    B --> R["<b>AccountRepositoryPort</b><br/>ce dont on a besoin (jour 12)"]
    Q["<b>SQLiteAccountRepository</b><br/>comment on le fait (jour 14)"] -.->|réalise| R
```

Le jour où une règle change, vous allez vers `Account`. Le jour où l'on change de base, vers la boîte du
bas. C'est la question à laquelle ce niveau doit répondre.

---

## Un dessin qui ne ment pas

Un dessin vieillit dès qu'on range le feutre. La version précédente de cette page montrait le contrôle
d'accès et le journal d'audit à l'intérieur du service des comptes. Ils existent bien, ils sont testés, et
ils n'y ont jamais été branchés. Le dessin montrait la banque que nous aurions aimé avoir.

Deux habitudes aident à rester honnête :

- **Pointer du doigt.** Pour chaque boîte, quel est le fichier ? Pour chaque flèche, quelle est la ligne ?
  Si vous cherchez longtemps, effacez.
- **Vérifier ce qui peut l'être.** La règle la plus importante de nos dessins, celle de la
  [Clean Architecture](../jour-12/README.md), dit que le domaine ne dépend de personne :

```python
def couches_connues_de(couche):
    noms = {"domain", "application", "infrastructure", "presentation", "services"}
    connues = {
        module.split(".")[1]
        for fichier in (racine / couche).rglob("*.py")
        for module in imports_internes(fichier)
    }
    return sorted((connues & noms) - {couche})


print(couches_connues_de("domain"))                             # []
print("infrastructure" in couches_connues_de("application"))    # False
```

Le domaine ne connaît personne, et l'application ignore l'infrastructure. Un
[test](../../tests/test_decisions.py) le vérifie désormais à chaque fois.

---

## Le chemin parcouru

Au jour 1, BankCore était une idée, et vous écriviez une configuration partagée. Trente jours plus tard, la
banque sait virer de l'argent entre deux machines, renoncer, insister, se souvenir et se justifier.

Vous avez rencontré beaucoup de noms. Si vous deviez les oublier, gardez au moins ceci.

### Les noms viennent en dernier

Chaque jour a commencé de la même façon : une solution simple, puis quelque chose qui casse. Le pattern
n'arrivait qu'après. Dans votre travail, tenez-vous à cet ordre. Une solution dont vous ne savez pas
nommer le problème n'est pas une architecture, c'est une décoration.

### « Pas de réponse » ne veut pas dire « non »

C'est la phrase qui aura causé le plus de dégâts. Elle a failli faire payer Alice deux fois
([jour 23](../jour-23/README.md)), puis lui ouvrir deux comptes ([jour 25](../jour-25/README.md)). Dès que
deux machines se parlent, trois réponses sont possibles : oui, non, et le silence.

### Un test vert répond à la question qu'on lui a posée

Le disjoncteur avait une trentaine de tests, et ne sautait jamais ([jour 24](../jour-24/README.md)). Le
journal d'audit en avait autant, et ne remarquait pas une falsification ([jour 26](../jour-26/README.md)).
Personne n'avait posé la bonne question. Avant d'écrire un test, demandez-vous ce que ferait quelqu'un de
pressé, de malchanceux, ou de malhonnête.

### Mieux vaut s'arrêter que faire semblant

Une clé absente remplacée par une clé publique, un montant introuvable considéré comme permis. Les défauts
les plus graves de ce projet n'affichaient aucune erreur. Un programme qui refuse de démarrer vous gâche la
matinée. Un programme qui se tait peut vous coûter la banque.

---

## Et chez vous, par quoi commencer ?

Certainement pas par le jour 1, puis le jour 2, jusqu'au jour 30. Partez de ce qui vous gêne :

| Ce qui vous arrive | Regardez | En attendant, ceci suffit souvent |
|---|---|---|
| Une classe fait tout, personne n'ose y toucher | [Jour 6](../jour-06/README.md) | En sortir une seule responsabilité |
| Chaque nouveau cas ajoute un `elif` | [Jour 4](../jour-04/README.md), [jour 7](../jour-07/README.md) | Un dictionnaire |
| Les tests exigent une vraie base | [Jour 10](../jour-10/README.md), [jour 14](../jour-14/README.md) | Passer la dépendance en argument |
| C'est lent | [Jour 20](../jour-20/README.md), puis [jour 17](../jour-17/README.md) | Mesurer, puis ajouter un index |
| « Comment en est-on arrivé là ? » | [Jour 21](../jour-21/README.md) | Une table d'historique |
| Une panne en entraîne une autre | [Jour 24](../jour-24/README.md), [jour 25](../jour-25/README.md) | Un délai maximum |
| Plusieurs équipes se gênent | [Jour 16](../jour-16/README.md) | Des modules bien séparés, dans un seul programme |

La colonne de droite est la plus importante. Une petite application avec une base de données, des
fonctions claires et des tests n'est pas une architecture au rabais. C'est souvent la bonne.

---

## Ce qui manque à BankCore

BankCore est là pour apprendre. Ne lui confiez pas un vrai centime. Pour ouvrir demain, il faudrait au
moins :

- **Une porte d'entrée.** Personne n'est identifié. Le contrôle d'accès et l'audit existent, mais les
  services Docker ne les utilisent pas.
- **Une mémoire complète.** L'historique des virements disparaît à chaque arrêt.
- **Plusieurs guichets.** Chaque serveur traite un seul client à la fois.
- **Des centimes exacts.** Les montants sont des nombres à virgule flottante. Une vraie banque compte en
  centimes entiers, ou avec `Decimal`.
- **De vraies personnes.** Un client a un numéro, mais ni adresse, ni pièce d'identité, ni moyen de
  prouver qu'il est bien lui.

Aucun de ces points n'est un secret, et chacun est un excellent exercice. Si l'un d'eux vous tente, le
dépôt est ouvert.

---

## Le dernier exercice

Il est plus difficile que les autres, car il n'y a rien à ajouter.

Une association vous demande un outil pour gérer les cotisations de ses **deux cents** membres. Une
trésorière, un ordinateur, une vingtaine d'opérations par mois. Vous connaissez maintenant trente
techniques. Lesquelles gardez-vous ? Dessinez les niveaux 1 et 2, puis écrivez l'ADR de ce que vous avez
**refusé**.

<details>
<summary>Voir une proposition</summary>

```mermaid
flowchart LR
    T(["La trésorière"]) -->|note une cotisation| A["<b>Une application Python</b>"]
    A --> D[("SQLite,<br/>un fichier copié chaque soir")]
```

**On garde :**

- un seul programme, avec les règles séparées de l'affichage ([jour 11](../jour-11/README.md)) ;
- un accès aux données rangé à un seul endroit ([jour 14](../jour-14/README.md)) ;
- une table des opérations où l'on ajoute sans jamais effacer, l'idée du
  [jour 21](../jour-21/README.md), sans son mécanisme ;
- des tests sur les calculs d'argent.

**On refuse**, et on l'écrit :

```text
# ADR-001 — Un seul programme, un seul fichier

## Contexte
Deux cents membres, une utilisatrice, vingt opérations par mois.

## Décision
Ni microservices, ni file de messages, ni cache, ni CQRS.

## Conséquences
+ Un bénévole peut comprendre l'ensemble en une soirée.
- Deux personnes ne peuvent pas saisir en même temps depuis deux endroits.

## À revoir si
Une deuxième trésorière arrive, ou si les membres veulent payer en ligne.
```

Vous avez peut-être gardé autre chose. La seule mauvaise réponse serait d'avoir gardé trente techniques
parce que vous en connaissez trente.

</details>

---

## Et maintenant ?

Nora regarde la feuille. Deux boîtes, une base de données, quelques flèches avec des verbes. Elle pose le
doigt sur l'une d'elles.

— Et là, demande-t-elle, qu'est-ce qui se passe si la réponse n'arrive jamais ?

Vous souriez. Elle a compris.

[← Jour 29](../jour-29/README.md) · [Accueil](../../README.md) · [Les décisions](../adr/README.md) ·
[Le manifeste](../MANIFESTE.md)
