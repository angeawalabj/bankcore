# Jour 04 — À chacun son tarif

*Pattern découvert aujourd'hui : la Strategy.*

## « Je fais cent virements par jour, et je paie comme tout le monde ? »

La question vient d'Acme, la première entreprise cliente de BankCore. Elle n'a
pas tort : jusqu'ici, chaque virement coûte 0,1 %, quel que soit le client.

La banque sort donc une vraie grille de tarifs :

| Tarif | Prix d'un virement |
|---|---|
| Particulier | 0,1 % |
| Entreprise | 0,05 % |
| International | 2 %, avec un minimum de 5 € |

Pourquoi ce minimum de 5 € ? C'est ce que la banque étrangère facture à
BankCore. En dessous, BankCore perd de l'argent. Gardez ce détail en tête.

---

## Une fonction qui connaît tous les prix

Trois tarifs, trois cas : on écrit la grille telle qu'on la lit.

```python
def calculer_frais(montant, formule):
    if formule == "entreprise":
        return montant * 0.0005
    elif formule == "international":
        return max(montant * 0.02, 5)
    else:
        return montant * 0.001


print(calculer_frais(1_000, "particulier"))  # 1.0
print(calculer_frais(1_000, "entreprise"))   # 0.5
print(calculer_frais(100, "international"))  # 5
```

Tout est au même endroit et tient sur un écran. Pour une grille qui bouge peu,
c'est parfait.

### Le week-end à moitié prix

Le service commercial lance une promotion pour les particuliers : le samedi et le
dimanche, les frais sont divisés par deux. Vous ajoutez une ligne à la fin :

```python
def calculer_frais(montant, formule, promo=False):
    if formule == "entreprise":
        frais = montant * 0.0005
    elif formule == "international":
        frais = max(montant * 0.02, 5)
    else:
        frais = montant * 0.001

    if promo:
        frais = frais / 2
    return frais


print(calculer_frais(1_000, "particulier", promo=True))  # 0.5
print(calculer_frais(100, "international", promo=True))  # 2.5
```

La promotion fonctionne. Mais elle s'applique aussi aux virements
internationaux : la banque encaisse 2,50 € et en doit 5. Tous les week-ends, elle
paie pour que ses clients envoient de l'argent à l'étranger.

Personne n'a touché au tarif international. Il a pourtant changé, parce que tous
les tarifs vivent dans la même fonction.

---

## Séparer les tarifs

Donnons à chacun sa propre fonction :

```python
def tarif_particulier(montant):
    return montant * 0.001


def tarif_entreprise(montant):
    return montant * 0.0005


def tarif_international(montant):
    return max(montant * 0.02, 5)


def tarif_weekend(montant):
    return tarif_particulier(montant) / 2
```

La promotion ne concerne plus que les particuliers, et chaque tarif se vérifie
tout seul. Un vrai progrès.

Reste à choisir le bon au moment du virement :

```python
def virer(source, destination, montant, formule):
    if formule == "entreprise":
        frais = tarif_entreprise(montant)
    elif formule == "international":
        frais = tarif_international(montant)
    elif formule == "weekend":
        frais = tarif_weekend(montant)
    else:
        frais = tarif_particulier(montant)

    if source["solde"] < montant + frais:
        return "Refusé : solde insuffisant"
    source["solde"] -= montant + frais
    destination["solde"] += montant
    return f"Virement effectué, frais : {frais} €"
```

Voyez-vous ce qui gêne ? `virer()` devrait déplacer de l'argent. Or la moitié de
son code parle de tarifs. Chaque nouvelle offre commerciale obligera à rouvrir la
fonction la plus sensible de la banque.

---

## Le virement reçoit son tarif

Imaginez un guichetier. On ne lui demande pas d'apprendre toutes les offres par
cœur : on lui remet la grille à appliquer, et il s'en sert.

Faisons pareil avec `virer()`. En Python, une fonction se transmet comme
n'importe quelle valeur :

```python
def virer(source, destination, montant, tarif):
    frais = tarif(montant)  # il applique la grille, sans savoir laquelle

    if source["solde"] < montant + frais:
        return "Refusé : solde insuffisant"
    source["solde"] -= montant + frais
    destination["solde"] += montant
    return f"Virement effectué, frais : {frais} €"


alice = {"nom": "Alice", "solde": 5_000}
acme = {"nom": "Acme", "solde": 50_000}

print(virer(alice, acme, 1_000, tarif_particulier))  # Virement effectué, frais : 1.0 €
print(virer(alice, acme, 1_000, tarif_weekend))      # Virement effectué, frais : 0.5 €
print(virer(acme, alice, 1_000, tarif_entreprise))   # Virement effectué, frais : 0.5 €
```

Attention à un détail : on écrit `tarif_weekend`, sans parenthèses. On ne demande
pas un prix, on confie la façon de le calculer.

### Où est passé le choix ?

Il n'a pas disparu. Quelqu'un doit toujours décider du tarif, mais ce n'est plus
le virement :

| | `virer()` connaît les prix ? | `virer()` choisit le tarif ? |
|---|---|---|
| Une seule fonction de calcul | Non | Non, mais tous les tarifs sont mélangés |
| Des tarifs séparés | Non | **Oui**, avec ses `if` |
| Un tarif reçu | Non | Non, **on le lui donne** |

La décision revient à celui qui connaît la situation : par exemple l'écran où
Alice prépare son virement, un samedi.

```mermaid
flowchart LR
    E["Écran de virement"] -->|remet un tarif| V[virer]
    P[tarif_particulier] -.-> E
    W[tarif_weekend] -.-> E
    I[tarif_international] -.-> E
```

---

## Une **Strategy**, c'est ça

Plusieurs façons de faire la même chose, et on remet la bonne à celui qui en a
besoin. Ici, la « stratégie » est un tarif.

Dans BankCore, chaque tarif est une classe, et `FeeCalculator` applique celui
qu'on lui donne :

```python
from bankcore.fee_calculator import FeeCalculator
from bankcore.fee_strategy import StandardFeeStrategy, ZeroFeeStrategy

calculateur = FeeCalculator(StandardFeeStrategy())
print(calculateur.estimate(1_000, "current"))  # 1.0

calculateur.set_strategy(ZeroFeeStrategy())
print(calculateur.estimate(1_000, "current"))  # 0.0
```

Pourquoi des classes plutôt que des fonctions ? Parce qu'un tarif du projet sait
aussi se décrire, et que certains ont des réglages, comme le pourcentage d'une
promotion. Quand un simple calcul suffit, une fonction fait très bien l'affaire.

Tous les tarifs sont dans [fee_strategy.py](../../src/bankcore/fee_strategy.py),
et le calculateur dans [fee_calculator.py](../../src/bankcore/fee_calculator.py).

> **À ne pas confondre avec la Factory du [jour 2](../jour-02/README.md).** La
> Factory répond à « quel objet faut-il créer ? ». La Strategy répond à « quelle
> méthode faut-il appliquer ? ».

---

## Ce que l'on y perd

- **La grille n'est plus visible d'un coup d'œil.** Les tarifs sont éparpillés
  dans plusieurs fonctions.
- **On peut se tromper de tarif.** `virer()` applique ce qu'on lui remet, même si
  c'est le tarif entreprise pour un particulier.
- **Toutes les stratégies doivent se ressembler.** Elles reçoivent ici un montant
  et rendent un prix, sans exception.

---

## Une Strategy, ou un simple `if` ?

Tout dépend de ce qui change vraiment.

**C'est le calcul lui-même qui change ?** Une Strategy a du sens. Un pourcentage,
un minimum de 5 € et un prix par paliers ne se calculent pas de la même façon.
Autres exemples : trier des opérations par date ou par montant, exporter un
relevé en PDF ou en CSV.

**C'est seulement un chiffre qui change ?** Un dictionnaire suffit. Entre un
particulier et une entreprise, la formule est identique :

```python
TAUX = {"particulier": 0.001, "entreprise": 0.0005}


def frais_simples(montant, client):
    return montant * TAUX[client]


print(frais_simples(1_000, "entreprise"))  # 0.5
```

BankCore fait d'ailleurs les deux : son tarif standard contient un petit
dictionnaire de taux.

**Les variantes n'ont pas besoin des mêmes informations ?** Méfiez-vous. Si un
tarif demande le pays et un autre l'âge du client, ils ne sont pas vraiment
interchangeables. Les forcer dans le même moule compliquera tout.

**Il n'y a qu'une façon de faire ?** Alors il n'y a rien à choisir.

---

## À vous de jouer

BankCore veut séduire les étudiants : leurs virements sont gratuits jusqu'à
200 €, puis coûtent 0,1 % du montant. Ajoutez ce tarif et faites un virement
avec, **sans modifier `virer()`**.

<details>
<summary>Voir une solution</summary>

```python
def tarif_etudiant(montant):
    if montant <= 200:
        return 0
    return tarif_particulier(montant)


lea = {"nom": "Léa", "solde": 2_000}

print(virer(lea, alice, 150, tarif_etudiant))    # Virement effectué, frais : 0 €
print(virer(lea, alice, 1_000, tarif_etudiant))  # Virement effectué, frais : 1.0 €
```

</details>

La démonstration du projet compare plusieurs tarifs sur les mêmes montants, et
les tests vérifient chacun d'eux :

```bash
PYTHONPATH=src python -m bankcore.fee_calculator
PYTHONPATH=src python -m pytest tests/test_fee_calculator.py
```

---

## La suite

Les tarifs sont réglés, mais le virement n'a pas fini d'attirer les demandes : il
faudrait vérifier les montants, garder une trace de chaque opération et empêcher
les abus. Tout mettre dans `virer()` ? Réponse au
[jour 5](../jour-05/README.md).

[← Jour 3](../jour-03/README.md) · [Accueil](../../README.md)
