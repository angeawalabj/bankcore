# Jour 07 — La règle qui ne se déclenche jamais

*Principe découvert aujourd'hui : ouvert/fermé (OCP, le O de SOLID).*

## Huit retraits de 20 €

Un voleur a trouvé une carte bancaire. Pour savoir si elle fonctionne encore, il
retire 20 €. Puis encore 20 €. Huit fois en une minute.

Après cette affaire, l'équipe chargée de la fraude demande une nouvelle règle :
cinq retraits ou plus en une minute, c'est suspect. La règle est écrite, livrée,
et tout le monde passe à autre chose.

Deux semaines plus tard, même vol, même méthode. Aucune alerte.

---

## Une ligne de plus dans une fonction qui marche

Voici la fonction qui surveille les retraits, avec la nouvelle règle :

```python
def est_suspecte(operation):
    if operation["montant"] <= 100:  # on n'inquiète personne pour si peu
        return False
    if operation["montant"] > 5_000:
        return True
    if operation["retraits_par_minute"] >= 5:  # la nouvelle règle
        return True
    return False


carte_volee = {"montant": 20, "retraits_par_minute": 8, "heure": 14}

print(est_suspecte(carte_volee))  # False
```

La nouvelle règle est juste. Mais un retrait de 20 € quitte la fonction dès la
première ligne, écrite des mois plus tôt par quelqu'un d'autre.

Pour ajouter une règle, il aurait fallu relire et comprendre toutes les autres.
Avec trois règles, c'est faisable. Avec trente, personne ne le fera.

---

## Une fonction par règle

Séparons-les, comme nous l'avons appris au [jour 6](../jour-06/README.md) :

```python
def montant_eleve(operation):
    return operation["montant"] > 5_000


def retraits_en_rafale(operation):
    return operation["retraits_par_minute"] >= 5


def est_suspecte(operation):
    return montant_eleve(operation) or retraits_en_rafale(operation)


print(est_suspecte(carte_volee))  # True
```

La carte volée est repérée, et aucune règle ne peut plus en cacher une autre. Si
la banque n'a que deux ou trois règles stables, **restez-en là**.

Mais l'équipe fraude invente une règle par mois. Et chaque mois, il faudra rouvrir
`est_suspecte()`, la fonction dont dépend toute la surveillance.

---

## Prévoir une prise plutôt que percer le mur

Quand vous achetez une lampe, vous n'ouvrez pas le mur pour la raccorder aux
fils. Quelqu'un a prévu une prise, et vous branchez.

Donnons une prise à notre surveillance :

```python
REGLES = []


def regle_de_fraude(fonction):
    REGLES.append(fonction)
    return fonction


def est_suspecte(operation):
    return any(regle(operation) for regle in REGLES)
```

`est_suspecte()` parcourt les règles branchées et s'arrête à la première qui
répond oui. Elle ne sait ni combien il y en a, ni ce qu'elles vérifient.

Pour brancher une règle, on la signale avec un `@`. Il n'enveloppe rien : il
inscrit seulement la fonction dans la liste.

```python
@regle_de_fraude
def montant_eleve(operation):
    return operation["montant"] > 5_000


@regle_de_fraude
def retraits_en_rafale(operation):
    return operation["retraits_par_minute"] >= 5


retrait_nocturne = {"montant": 900, "retraits_par_minute": 1, "heure": 3}

print(est_suspecte(carte_volee))       # True
print(est_suspecte(retrait_nocturne))  # False
```

Le mois suivant, l'équipe veut surveiller les gros retraits de nuit. Elle écrit sa
règle, dans son propre fichier si elle le souhaite :

```python
@regle_de_fraude
def gros_retrait_de_nuit(operation):
    return operation["heure"] < 5 and operation["montant"] > 500


print(est_suspecte(retrait_nocturne))  # True
```

Personne n'a rouvert `est_suspecte()`, ni les règles existantes.

| Version | Pour ajouter une règle | Ce que l'on risque d'abîmer |
|---|---|---|
| Tout dans une fonction | Modifier la fonction, au bon endroit | Toutes les autres règles |
| Une fonction par règle | L'écrire, puis modifier `est_suspecte()` | Le point d'entrée de la surveillance |
| Une prise | **L'écrire et la brancher** | Presque rien : le code existant n'a pas bougé |

---

## Ouvert et fermé à la fois

C'est le principe **ouvert/fermé**, *Open/Closed Principle* en anglais :

- **ouvert** : on peut ajouter un comportement ;
- **fermé** : on n'a pas besoin de modifier le code qui marche déjà.

« Fermé » ne veut pas dire interdit. S'il y a une erreur dans `est_suspecte()`,
corrigez-la. Le principe parle des nouveautés, pas des réparations.

### Vous l'appliquez depuis une semaine

Les patterns des premiers jours sont, presque tous, des façons de prévoir une
prise :

| Jour | Ce que l'on branche | Ce qui ne bouge pas |
|---|---|---|
| [2](../jour-02/README.md) | Un nouveau compte dans la liste | `ouvrir_compte()` |
| [3](../jour-03/README.md) | Un nouvel abonné | `retirer()` |
| [4](../jour-04/README.md) | Un nouveau tarif | `virer()` |
| [5](../jour-05/README.md) | Une nouvelle couche | L'opération enveloppée |

Voilà ce qui relie un pattern à un principe : le principe dit **quoi** viser, le
pattern montre **comment** y arriver.

---

## Les prises de BankCore

Le projet en a deux principales : l'une pour les types de comptes, l'autre pour
les tarifs. Ajoutons un compte jeune, limité à 500 € par retrait :

```python
from bankcore.account import CurrentAccount
from bankcore.account_factory import AccountFactory
from bankcore.account_type_registry import AccountTypeRegistry, ConfigProfile


class YouthAccount(CurrentAccount):
    @property
    def account_type(self):
        return "youth"


AccountTypeRegistry.register(
    name="youth",
    creator=lambda nom, depot: YouthAccount(nom, depot, daily_limit=500.0),
    profile=ConfigProfile("youth", daily_limit=500.0),
)

charlie = AccountFactory.create("youth", "Charlie", 800.0)

print(charlie.withdraw(600.0))  # False : plus de 500 €
print(charlie.withdraw(100.0))  # True
```

`AccountFactory` sait créer ce compte, alors qu'aucun de ses fichiers n'a changé.
Les deux registres sont dans
[account_type_registry.py](../../src/bankcore/account_type_registry.py) et
[fee_strategy_registry.py](../../src/bankcore/fee_strategy_registry.py).

---

## Ce qu'il faut surveiller

- **Une règle jamais chargée n'existe pas.** Python n'exécute un fichier que s'il
  est importé. Écrire une règle dans un nouveau fichier sans l'importer nulle
  part, c'est poser une lampe à côté de la prise.
- **On ne voit plus la liste complète en un seul endroit.** Il faut la demander au
  programme.
- **Un nom peut en écraser un autre.** Si deux équipes choisissent le même, la
  seconde peut remplacer la première sans prévenir. BankCore refuse donc un type
  de compte dont le nom est déjà pris.

---

## Faut-il des prises partout ?

Une maison avec une prise tous les dix centimètres coûterait cher et n'aiderait
personne. On les place là où l'on branche vraiment quelque chose.

> **Cette sorte de demande est-elle déjà revenue ?**

1. **La première fois**, écrivez le plus simplement possible.
2. **La deuxième fois**, remarquez la ressemblance.
3. **La troisième fois**, vous savez ce qui change : prévoyez une prise.

Les comptes, les tarifs et les règles de fraude reviennent sans cesse dans une
banque. À l'inverse, ceci n'a besoin de rien :

```python
def est_majeur(age):
    return age >= 18
```

Si la loi change un jour, vous modifierez un chiffre. Un registre de règles de
majorité serait plus long à lire que le problème qu'il résout.

---

## À vous de jouer

**1. Brancher une règle.** Un retrait exactement égal à 5 000 € passe juste sous la
limite, et les fraudeurs l'ont compris. Signalez les montants compris entre
4 900 € et 5 000 €, sans rien modifier d'existant.

<details>
<summary>Voir une solution</summary>

```python
@regle_de_fraude
def juste_sous_la_limite(operation):
    return 4_900 <= operation["montant"] <= 5_000


malin = {"montant": 5_000, "retraits_par_minute": 1, "heure": 14}
print(est_suspecte(malin))  # True
```

</details>

**2. Protéger la prise.** Écrivez une fonction `proposer(nom, compte)` qui ajoute
un compte à une liste, mais refuse un nom déjà pris.

<details>
<summary>Voir une solution</summary>

```python
COMPTES = {}


def proposer(nom, compte):
    if nom in COMPTES:
        raise ValueError(f"Le compte « {nom} » existe déjà")
    COMPTES[nom] = compte


proposer("courant", "Compte courant")

try:
    proposer("courant", "Un autre compte")
except ValueError as erreur:
    print(erreur)  # Le compte « courant » existe déjà
```

Une erreur bruyante au démarrage vaut mieux qu'un compte remplacé en silence.

</details>

Les tests du jour ajoutent un compte et un tarif, puis vérifient que le reste
fonctionne comme avant :

```bash
PYTHONPATH=src python -m pytest tests/test_ocp.py
```

---

## La suite

N'importe qui peut maintenant brancher un nouveau compte. Mais que se passe-t-il
si ce compte ne se comporte pas comme les autres ? C'est le piège du
[jour 8](../jour-08/README.md).

[← Jour 6](../jour-06/README.md) · [Accueil](../../README.md)
