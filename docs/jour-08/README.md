# Jour 08 — Le compte qui a arrêté la banque

*Principe découvert aujourd'hui : la substitution de Liskov (LSP, le L de SOLID).*

## Trois heures du matin

Chaque nuit de fin de mois, un programme parcourt tous les comptes et prélève 2 €
de frais. Il fait si bien son travail que plus personne n'y pense.

La semaine dernière, la banque a lancé un nouveau produit : le compte bloqué. Il
rapporte plus, mais l'argent ne peut pas sortir avant une date donnée. Il a été
ajouté proprement, sans modifier une seule ligne existante, comme au
[jour 7](../jour-07/README.md).

À trois heures du matin, le programme s'arrête sur le compte de Bob. Tous les
clients qui le suivent dans la liste sont oubliés.

---

## Que s'est-il passé ?

Voici le programme de nuit, et un compte ordinaire :

```python
class Compte:
    def __init__(self, nom, solde):
        self.nom = nom
        self.solde = solde

    def retirer(self, montant):
        if montant > self.solde:
            return False
        self.solde -= montant
        return True


def prelever_frais(comptes):
    for compte in comptes:
        if compte.retirer(2):
            print(f"{compte.nom} : 2 € prélevés")
        else:
            print(f"{compte.nom} : refusé")
```

Et voici le compte bloqué. Un retrait y est interdit, il lève donc une erreur :

```python
class CompteBloque(Compte):
    def retirer(self, montant):
        raise PermissionError("compte bloqué jusqu'en juin")


comptes = [Compte("Alice", 100), CompteBloque("Bob", 500), Compte("Chloé", 100)]

try:
    prelever_frais(comptes)
except PermissionError as erreur:
    print(f"ARRÊT : {erreur}")

# Alice : 2 € prélevés
# ARRÊT : compte bloqué jusqu'en juin
```

Chloé n'apparaît nulle part.

Pris séparément, tout se défend. Le programme de nuit est correct, et interdire un
retrait sur un compte bloqué l'est aussi. C'est leur rencontre qui échoue :
`CompteBloque` se présente comme un compte, mais il ne répond pas comme un compte.

---

## Deux réparations tentantes

### « On va l'éviter »

```python
def prelever_frais_prudent(comptes):
    for compte in comptes:
        if isinstance(compte, CompteBloque):
            continue
        compte.retirer(2)
```

Cela règle cette nuit. Mais le virement, le retrait au guichet et le paiement par
carte appellent eux aussi `retirer()`. Il faudra ajouter ce test partout, puis
recommencer au prochain compte un peu particulier.

### « On va faire comme si »

Plus discret : ne plus lever d'erreur, et répondre que tout va bien.

```python
class CompteBloqueMenteur(Compte):
    def retirer(self, montant):
        return True  # on ne touche à rien


bob = CompteBloqueMenteur("Bob", 500)

prelever_frais([bob])  # affiche : Bob : 2 € prélevés
print(bob.solde)       # 500
```

Le programme va jusqu'au bout, mais il annonce un prélèvement qui n'a jamais eu
lieu. Une panne se voit le lendemain. Un mensonge peut durer des mois.

---

## Tenir la même promesse

Quand vous louez une voiture, vous ne lisez pas le manuel avant de démarrer. Peu
importe la marque : le frein est à gauche de l'accélérateur. Imaginez un modèle où
les deux seraient inversés. Ce serait bien une voiture, mais personne ne pourrait
la conduire sans danger.

`retirer()` fait elle aussi une promesse. Personne ne l'avait écrite, alors
faisons-le :

1. si elle répond `True`, le montant exact a quitté le compte ;
2. si elle répond `False`, rien n'a changé ;
3. un simple refus ne provoque pas d'erreur.

Le compte bloqué peut très bien la tenir :

```python
class CompteBloque(Compte):
    def retirer(self, montant):
        return False  # refusé, et rien n'a bougé


comptes = [Compte("Alice", 100), CompteBloque("Bob", 500), Compte("Chloé", 100)]
prelever_frais(comptes)

# Alice : 2 € prélevés
# Bob : refusé
# Chloé : 2 € prélevés
```

`prelever_frais()` n'a pas changé d'une ligne. Chloé est de retour, et le prochain
compte passera aussi, à condition de tenir la même promesse.

---

## Remplacer sans prévenir

C'est ce que demande le principe de substitution, formulé par l'informaticienne
Barbara Liskov en 1987 :

> **Puis-je remplacer un compte par un autre sans prévenir le code qui
> l'utilise ?**

Hériter d'une classe ne donne pas seulement ses méthodes. On reprend aussi ses
engagements.

### « Mais mon compte épargne refuse plus souvent ! »

Bonne objection : il garde toujours 50 €, donc il refuse des retraits qu'un compte
courant accepterait. Est-ce une promesse rompue ?

Non, car la promesse dit qu'un retrait **peut** être refusé. Le code qui l'utilise
s'y attend. Un compte a le droit d'avoir ses propres règles, pas celui de
surprendre.

### Quatre façons de rompre une promesse

| Ce que fait le remplaçant | Ce qui arrive |
|---|---|
| Il lève une erreur que personne n'attend | Le programme s'arrête |
| Il répond `True` sans rien faire | Le programme ment |
| Il répond `False`, mais modifie quand même le solde | L'argent disparaît |
| Il répond autre chose que prévu | Le programme comprend de travers |

La dernière est sournoise en Python. Regardez :

```python
class CompteBavard(Compte):
    def retirer(self, montant):
        return "Refusé, désolé"


prelever_frais([CompteBavard("Zoé", 500)])  # affiche : Zoé : 2 € prélevés
```

Un texte non vide compte comme « vrai » dans un `if`. Le refus, pourtant écrit en
toutes lettres, est pris pour un accord.

---

## Vérifier la promesse

Puisque la promesse est la même pour tous, un seul test peut servir à tous les
comptes, y compris ceux qui n'existent pas encore :

```python
def tient_sa_promesse(compte):
    avant = compte.solde
    reponse = compte.retirer(10)

    if reponse is True:
        return compte.solde == avant - 10
    if reponse is False:
        return compte.solde == avant
    return False  # ni oui ni non : ce n'était pas prévu


print(tient_sa_promesse(Compte("Alice", 100)))             # True
print(tient_sa_promesse(CompteBloque("Bob", 500)))         # True
print(tient_sa_promesse(CompteBloqueMenteur("Bob", 500)))  # False
print(tient_sa_promesse(CompteBavard("Zoé", 500)))         # False
```

BankCore possède un outil semblable, `AccountContractVerifier`. Il contrôle six
engagements, par exemple qu'un dépôt augmente toujours le solde :

```python
from bankcore.account_contract import AccountContractVerifier
from bankcore.account_factory import AccountFactory

compte_essai = AccountFactory.create("savings", "Test", 1_000.0)
print(AccountContractVerifier().check(compte_essai))  # []
```

Une liste vide signifie qu'aucun manquement n'a été trouvé. Utilisez toujours un
compte d'essai : le contrôle effectue de vrais dépôts et de vrais retraits.

La promesse elle-même est décrite dans
[account.py](../../src/bankcore/account.py), et son contrôle dans
[account_contract.py](../../src/bankcore/account_contract.py).

---

## Jusqu'où aller ?

- **Écrivez la promesse.** Une phrase sous le nom de la méthode suffit. Une
  promesse que personne ne connaît sera rompue par accident.
- **Ne promettez pas trop.** Si `Compte` garantissait que le solde reste positif,
  le compte pro et son découvert n'auraient plus leur place.
- **Un test ne prouve pas tout.** `tient_sa_promesse()` essaie un seul montant. Un
  compte peut bien se tenir à 10 € et surprendre à 20 000 €.

### BankCore s'est fait prendre aussi

Chaque compte du projet a deux méthodes qui doivent toujours être d'accord :
`can_withdraw()` dit si un retrait est possible, `withdraw()` l'effectue. Un test
les comparait avec cinq montants, et tout semblait en ordre.

Puis nous avons essayé 20 000 € sur un compte courant bien rempli. La première
répondait oui, la seconde refusait : l'une avait oublié le plafond de 10 000 €. Le
test utilisait un compte de 1 000 €, si bien que le solde refusait toujours avant
que le plafond n'ait son mot à dire.

C'est corrigé, et des montants placés juste avant et juste après chaque limite ont
rejoint les tests. C'est là que les promesses se rompent.

### Quand s'en soucier ?

Le principe ne vous concerne que si du code utilise **indifféremment** l'un ou
l'autre. Deux classes que personne n'échange n'ont rien à se promettre.

Et si un remplaçant ne peut vraiment pas tenir la promesse ? C'est souvent qu'il ne
devrait pas hériter de cette classe.

---

## À vous de jouer

La banque lance un compte premium. Chaque retrait coûte 1 € de service :

```python
class ComptePremium(Compte):
    def retirer(self, montant):
        self.solde -= 1
        return super().retirer(montant)


print(tient_sa_promesse(ComptePremium("Léa", 100)))  # False
```

Quelles promesses sont rompues ? Corrigez la classe sans renoncer aux frais.

<details>
<summary>Voir une solution</summary>

Il y en a deux. Un retrait accepté de 10 € en retire 11, et un retrait refusé coûte
quand même 1 €. Les frais méritent leur propre opération :

```python
class ComptePremium(Compte):
    def facturer_service(self):
        return super().retirer(1)


lea = ComptePremium("Léa", 100)
print(tient_sa_promesse(lea))  # True

lea.facturer_service()
print(lea.solde)  # 89
```

Celui qui facture le fait désormais ouvertement, au lieu de le cacher dans un
retrait.

</details>

Les tests du jour font passer les mêmes épreuves à tous les types de comptes :

```bash
PYTHONPATH=src python -m pytest tests/test_lsp.py
```

---

## La suite

Tous les comptes savent recevoir et retirer de l'argent. Mais seul le compte
épargne rapporte des intérêts. Faut-il obliger les autres à faire semblant ?
Rendez-vous au [jour 9](../jour-09/README.md).

[← Jour 7](../jour-07/README.md) · [Accueil](../../README.md)
