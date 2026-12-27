# Jour 05 — Tout ce qu'il faut autour d'un virement

*Pattern découvert aujourd'hui : le Decorator.*

## Le virement de -100 €

Ce matin, un client curieux a tapé « -100 » dans le montant d'un virement. Voici
ce qui s'est passé :

```python
def virer(source, destination, montant):
    if montant > source["solde"]:
        return False
    source["solde"] -= montant
    destination["solde"] += montant
    return True


alice = {"nom": "Alice", "solde": 1_000}
bob = {"nom": "Bob", "solde": 200}

virer(alice, bob, -100)
print(alice["solde"], bob["solde"])  # 1100 100
```

Alice a gagné 100 €, pris directement sur le compte de Bob. Et comme rien n'est
noté nulle part, la banque l'a découvert par hasard.

Elle demande donc deux choses : vérifier chaque montant, et garder une trace de
**toutes** les tentatives, surtout celles qui sont refusées.

---

## On complète `virer()`

Une vérification au début, une note à la fin :

```python
journal = []


def virer(source, destination, montant):
    if montant <= 0:
        return False
    if montant > source["solde"]:
        return False
    source["solde"] -= montant
    destination["solde"] += montant
    journal.append(f"{montant} € : accepté")
    return True


alice = {"nom": "Alice", "solde": 1_000}
bob = {"nom": "Bob", "solde": 200}

print(virer(alice, bob, -100))  # False
print(journal)                  # []
```

La fraude est bloquée. Mais le journal est vide : au premier `return False`, la
fonction s'arrête et n'atteint jamais la ligne qui note.

On pourrait ajouter une note avant chaque `return`. Il y en a trois aujourd'hui,
il y en aura six le mois prochain, et il suffira d'en oublier un.

---

## On remet le virement au calme

Laissons `virer()` déplacer l'argent, et plaçons le reste dans une autre
fonction :

```python
def virer(source, destination, montant):
    if montant > source["solde"]:
        return False
    source["solde"] -= montant
    destination["solde"] += montant
    return True


def virer_pour_un_client(source, destination, montant):
    accepte = montant > 0 and virer(source, destination, montant)
    journal.append(f"{montant} € : {'accepté' if accepte else 'refusé'}")
    return accepte


print(virer_pour_un_client(alice, bob, -100))  # False
print(journal)                                 # ['-100 € : refusé']
```

Cette fois, le refus est noté. S'il n'existe qu'une sorte de virement, **ce code
est très bien ainsi**.

Seulement, la banque fait aussi des virements entre ses propres comptes. Ceux-là
doivent être notés, mais pas vérifiés de la même manière. Les virements
programmés, eux, demandent encore autre chose. Faut-il écrire
`virer_entre_nos_comptes()`, puis `virer_programme()`, en recopiant chaque fois
le journal ?

---

## Des couches que l'on pose et que l'on retire

Quand il fait froid, vous ajoutez un pull. S'il pleut, un manteau par-dessus. Vous
restez la même personne, et vous n'avez pas besoin d'un vêtement différent pour
chaque météo possible.

Le virement peut fonctionner ainsi. Voici la couche « journal » :

```python
def avec_journal(operation):
    def operation_notee(source, destination, montant):
        accepte = operation(source, destination, montant)
        journal.append(f"{montant} € : {'accepté' if accepte else 'refusé'}")
        return accepte

    return operation_notee
```

Prenez le temps de la lire, car elle surprend la première fois :

1. `avec_journal` **reçoit** une opération, par exemple `virer` ;
2. elle fabrique une nouvelle fonction qui lance cette opération, puis note le
   résultat ;
3. elle **rend** cette nouvelle fonction, sans l'exécuter.

La couche « vérification » suit le même modèle :

```python
def avec_verification(operation):
    def operation_verifiee(source, destination, montant):
        if montant <= 0:
            return False  # on n'atteint même pas l'opération
        return operation(source, destination, montant)

    return operation_verifiee
```

Il ne reste qu'à habiller le virement selon les besoins :

```python
virement_client = avec_journal(avec_verification(virer))
virement_interne = avec_journal(virer)

journal.clear()
print(virement_client(alice, bob, -100))  # False
print(virement_client(alice, bob, 100))   # True
print(journal)                            # ['-100 € : refusé', '100 € : accepté']
```

Vue de l'extérieur, `virement_client` s'utilise exactement comme `virer`. C'est
pour cela que les couches s'empilent sans se gêner.

```mermaid
flowchart LR
    C[Client] --> J[Journal]
    J --> V[Vérification]
    V --> O[virer]
```

---

## Et si on inverse les couches ?

Mettre son écharpe avant ou après son bonnet ne change rien. Mettre ses
chaussettes après ses chaussures, si. Avec les couches d'un programme, c'est
pareil : parfois l'ordre n'a aucune importance, parfois il change tout.

### On inverse, et rien ne bouge

Ajoutons une couche qui refuse les virements de plus de 500 € :

```python
def avec_plafond_500(operation):
    def operation_plafonnee(source, destination, montant):
        if montant > 500:
            return False
        return operation(source, destination, montant)

    return operation_plafonnee


a = avec_verification(avec_plafond_500(virer))
b = avec_plafond_500(avec_verification(virer))

print([a(alice, bob, m) for m in (-100, 50, 600)])  # [False, True, False]
print([b(alice, bob, m) for m in (-100, 50, 600)])  # [False, True, False]
```

Les deux couches se contentent de dire oui ou non, chacune pour sa propre raison.
Peu importe qui parle en premier.

### On inverse, et le journal devient aveugle

Reprenons maintenant le journal et la vérification, dans l'autre sens :

```python
virement_inverse = avec_verification(avec_journal(virer))

journal.clear()
print(virement_inverse(alice, bob, -100))  # False
print(journal)                             # []
```

La vérification refuse avant que le journal ne soit atteint. Nous voilà revenus au
problème du début, alors que chaque couche est correcte.

### On inverse, et Bob lit le compte d'Alice

Celui-ci est plus grave. Pour consulter un solde, la banque utilise deux couches :
l'une vérifie que l'on demande bien **son** compte, l'autre retient les réponses
pour aller plus vite.

```python
soldes = {"alice": 950, "bob": 350}


def lire_solde(demandeur, titulaire):
    return soldes[titulaire]


def avec_controle_acces(operation):
    def operation_protegee(demandeur, titulaire):
        if demandeur != titulaire:
            return "Accès refusé"
        return operation(demandeur, titulaire)

    return operation_protegee


def avec_memoire(operation):
    memoire = {}

    def operation_memorisee(demandeur, titulaire):
        if titulaire not in memoire:
            memoire[titulaire] = operation(demandeur, titulaire)
        return memoire[titulaire]

    return operation_memorisee
```

Avec le contrôle à l'extérieur, tout va bien :

```python
consulter = avec_controle_acces(avec_memoire(lire_solde))

print(consulter("alice", "alice"))  # 950
print(consulter("bob", "alice"))    # Accès refusé
```

Inversons :

```python
consulter = avec_memoire(avec_controle_acces(lire_solde))

print(consulter("alice", "alice"))  # 950
print(consulter("bob", "alice"))    # 950
```

Alice consulte son solde, et la réponse est retenue. Bob arrive ensuite : la
mémoire lui répond directement, sans passer par le contrôle. Les mêmes couches,
le même code, et pourtant le secret bancaire vient de tomber.

### Comment savoir ?

| Les couches... | L'ordre |
|---|---|
| disent seulement oui ou non, sans rien modifier | ne change pas le résultat |
| notent ou mesurent ce qui passe | décide de ce qu'elles voient |
| peuvent répondre à la place de l'opération | décide des contrôles qui sont sautés |
| modifient quelque chose, comme un solde ou un prix | peut changer le résultat |

### Une erreur que BankCore a vraiment commise

Dans ce projet, la couche qui prélève les frais agissait **avant** le virement :

```python
def avec_frais(operation):
    def operation_facturee(source, destination, montant):
        source["solde"] -= montant * 0.001           # d'abord les frais...
        return operation(source, destination, montant)  # ...puis le virement

    return operation_facturee


client = {"nom": "Client", "solde": 1_000}

print(avec_frais(virer)(client, bob, 1_000))  # False
print(client["solde"])                        # 999.0
```

Une fois les frais retirés, il ne reste plus assez pour le virement. Il est
refusé, mais le client a payé 1 € pour rien. La couche vérifie maintenant que
le solde suffit pour tout, et ne facture qu'après un virement réussi.

Tous les tests passaient, malgré cette erreur. L'un d'eux vérifiait bien que le
virement était refusé, mais aucun ne regardait combien il restait sur le compte.

---

## Vous venez d'utiliser un **Decorator**

Une couche qui enveloppe une opération, lui ajoute quelque chose et se présente
comme elle : voilà un Decorator.

Python lui réserve même une écriture, que vous avez peut-être déjà croisée :

```python
@avec_journal
def virer_vers_epargne(source, destination, montant):
    return virer(source, destination, montant)
```

Le `@` revient à écrire `virer_vers_epargne = avec_journal(virer_vers_epargne)`.
La couche est alors posée une fois pour toutes, alors que l'empilage à la main
laisse le choix au moment de l'assemblage.

Quand il y a plusieurs `@`, celui du haut est la couche la plus à l'extérieur.

---

## Vous en croisez tous les jours

**Dans la vie courante**, vous ajoutez sans cesse une couche à quelque chose qui
reste le même :

- un café, auquel on ajoute du lait, puis du sucre : cela reste un café ;
- un téléphone dans sa coque : il s'utilise comme avant, mais résiste aux chutes ;
- un cadeau dans son papier : l'emballage ajoute la surprise, pas le contenu ;
- une lettre recommandée : c'est la même lettre, avec un suivi en plus.

**Dans le code**, vous en avez peut-être déjà utilisé sans y penser :

| Écriture | Ce qu'elle ajoute à la fonction | Où la trouver |
|---|---|---|
| `@lru_cache` | Elle retient les résultats déjà calculés | Python |
| `@login_required` | Elle exige d'être connecté | Django |
| `@retry` | Elle réessaie après un échec | La bibliothèque Tenacity |

Voici le premier en action :

```python
from functools import lru_cache


@lru_cache
def taux_de_change(devise):
    print(f"(appel à la banque centrale pour {devise})")
    return {"USD": 1.1, "GBP": 0.85}[devise]


taux_de_change("USD")  # affiche : (appel à la banque centrale pour USD)
taux_de_change("USD")  # n'affiche rien : la réponse est déjà connue
```

> **Un `@` n'est pas toujours une couche.** `@property` transforme une méthode en
> attribut, et `@app.route` de Flask inscrit une fonction dans une liste de
> pages. Python utilise la même écriture, mais rien n'est enveloppé.

---

## Donner des paramètres à un decorator

Notre plafond de 500 € est écrit en dur. Pour un étudiant, la banque voudrait
100 €, et 10 000 € pour une entreprise. On aimerait écrire :

```text
@avec_plafond(100)
```

Regardez bien : ici, `avec_plafond(100)` est **appelée d'abord**, et c'est son
résultat qui sert de decorator. Il faut donc une étape de plus :

```python
def avec_plafond(maximum):                    # 1. reçoit le réglage
    def decorator(operation):                 # 2. reçoit l'opération
        def operation_plafonnee(source, destination, montant):  # 3. fait le travail
            if montant > maximum:
                return False
            return operation(source, destination, montant)

        return operation_plafonnee

    return decorator


@avec_plafond(100)
def virer_etudiant(source, destination, montant):
    return virer(source, destination, montant)


print(virer_etudiant(alice, bob, 150))  # False
print(virer_etudiant(alice, bob, 50))   # True
```

Trois fonctions emboîtées, trois questions : **quel réglage ? quelle opération ?
quel appel ?** D'où la différence, qui piège tout le monde au début :

| Le decorator | S'écrit |
|---|---|
| n'a pas de réglage | `@avec_journal`, sans parenthèses |
| a un réglage | `@avec_plafond(100)`, avec sa valeur |

### Envelopper n'importe quelle fonction

Nos couches n'acceptent que `(source, destination, montant)`. Pour envelopper
aussi un dépôt ou une consultation, on laisse passer tous les paramètres, quels
qu'ils soient :

```python
from functools import wraps


def avec_annonce(message):
    def decorator(operation):
        @wraps(operation)  # la fonction garde son nom d'origine
        def operation_annoncee(*args, **kwargs):
            print(message)
            return operation(*args, **kwargs)

        return operation_annoncee

    return decorator


@avec_annonce("Dépôt en cours")
def deposer(compte, montant):
    compte["solde"] += montant
    return compte["solde"]


tirelire = {"solde": 10}
deposer(tirelire, montant=5)  # affiche : Dépôt en cours
print(tirelire["solde"])      # 15
print(deposer.__name__)       # deposer
```

`*args` recueille les valeurs simples, comme `tirelire`, et `**kwargs` les valeurs
nommées, comme `montant=5`. Sans `@wraps`, la fonction s'appellerait
`operation_annoncee`, ce qui rendrait les messages d'erreur difficiles à suivre.

---

## Dans BankCore

Chaque couche est une classe, et `build_pipeline` les empile. Les réglages, comme
le nombre de virements autorisés, sont donnés au moment de l'assemblage :

```python
from bankcore.account_factory import AccountFactory
from bankcore.transaction_decorators import build_pipeline
from bankcore.transaction_service import TransactionService

compte_alice = AccountFactory.create("current", "Alice", 1_000.0)
compte_bob = AccountFactory.create("current", "Bob", 200.0)

virement = build_pipeline(TransactionService(), log=False)

print(virement.transfer(compte_alice, compte_bob, -100.0)["success"])  # False
print(virement.transfer(compte_alice, compte_bob, 100.0)["fee"])       # 0.1
```

De l'extérieur vers l'intérieur, on traverse la limite de fréquence, le journal,
la vérification, les frais, puis le virement. Les couches sont dans
[transaction_decorators.py](../../src/bankcore/transaction_decorators.py), et le
modèle qu'elles suivent toutes dans
[transaction_processor.py](../../src/bankcore/transaction_processor.py).

---

## Le revers de la médaille

- **L'ordre est une règle invisible.** Rien n'empêche d'empiler les couches à
  l'envers, et aucune erreur ne s'affiche.
- **Une panne est plus longue à localiser.** Un virement est refusé : par quelle
  couche ? Il faut les remonter une par une.
- **Toutes les couches doivent garder la même forme**, avec les mêmes paramètres
  et le même genre de réponse.

---

## Couche ou pas couche ?

Posez-vous la question suivante :

> **Si je retire cette couche, l'opération reste-t-elle correcte ?**

Sans journal, un virement déplace toujours l'argent comme il faut. Le journal peut
donc être une couche. C'est aussi le cas de la mesure du temps, de la limite de
fréquence ou d'une nouvelle tentative après une panne.

En revanche, « le solde doit suffire » n'est pas un vêtement : c'est le corps du
virement. Regardez ce qui arrive si on en fait une couche :

```python
def virer_sans_controle(source, destination, montant):
    source["solde"] -= montant
    destination["solde"] += montant
    return True


def avec_controle_du_solde(operation):
    def operation_controlee(source, destination, montant):
        if montant > source["solde"]:
            return False
        return operation(source, destination, montant)

    return operation_controlee


paul = {"nom": "Paul", "solde": 50}

virer_sans_controle(paul, bob, 500)  # quelqu'un a oublié la couche
print(paul["solde"])                 # -450
```

Une règle dont dépend l'argent des clients ne doit pas pouvoir être oubliée.
Laissez-la dans l'opération.

Et si vous n'avez qu'une seule combinaison, sans raison d'en changer, la simple
fonction `virer_pour_un_client()` reste le meilleur choix.

---

## À vous de jouer

**1. Écrire un decorator avec un réglage.** Le service des taux de change tombe
parfois en panne quelques instants. Écrivez `avec_essais(nombre)`, qui relance
une fonction jusqu'à réussir, dans la limite du nombre d'essais.

<details>
<summary>Voir une solution</summary>

```python
def avec_essais(nombre):
    def decorator(operation):
        @wraps(operation)
        def operation_relancee(*args, **kwargs):
            for essai in range(1, nombre + 1):
                try:
                    return operation(*args, **kwargs)
                except ConnectionError:
                    if essai == nombre:
                        raise  # plus d'essai possible : on laisse voir l'erreur

        return operation_relancee

    return decorator


appels = []


@avec_essais(3)
def lire_taux(devise):
    appels.append(devise)
    if len(appels) < 3:
        raise ConnectionError("service indisponible")
    return 1.1


print(lire_taux("USD"))  # 1.1
print(len(appels))       # 3
```

Attention : relancer une **lecture** est sans danger. Relancer un virement peut
débiter le client deux fois.

</details>

**2. Mener l'enquête.** Lancez la démonstration du projet :

```bash
PYTHONPATH=src python -m bankcore.transaction_decorators
```

Le quatrième virement est bloqué, mais aucune ligne `[LOG]` ne l'indique.
Pourquoi ?

<details>
<summary>Voir la réponse</summary>

La limite de fréquence est la couche la plus à l'extérieur. Elle refuse le
virement avant qu'il n'atteigne le journal. Une banque qui veut repérer les abus
aurait intérêt à placer le journal tout autour.

</details>

Les tests du jour vérifient chaque couche seule, puis l'ensemble :

```bash
PYTHONPATH=src python -m pytest tests/test_transaction_pipeline.py
```

---

## Cinq patterns, et après ?

Vous venez de terminer la semaine des design patterns. Il n'en existe pas
seulement cinq : le livre qui les a rendus célèbres, paru en 1994, en décrit
**23**. Alors, à quoi servent-ils tous ?

Un design pattern est une solution connue à un problème qui revient souvent. Ce
n'est pas du code à recopier, mais une idée à adapter, et un nom que toute
l'équipe comprend. Dire « mets un Observer ici » évite dix minutes d'explication.

Derrière les 23, il y a une même question :

> **Qu'est-ce qui risque de changer, et comment éviter que ce changement se
> répande partout ?**

Chaque pattern y répond pour un cas précis :

| Jour | Pattern | Ce qui change | La question à laquelle il répond |
|---|---|---|---|
| 1 | Singleton | Une valeur partagée | Comment être sûr que tous utilisent la même ? |
| 2 | Factory | Le type d'objet à créer | Qui décide quel objet fabriquer ? |
| 3 | Observer | Ceux qui veulent réagir | Comment prévenir sans connaître tout le monde ? |
| 4 | Strategy | La façon de calculer | Comment remplacer une méthode par une autre ? |
| 5 | Decorator | Ce qu'on ajoute autour | Comment compléter une opération sans la modifier ? |

Si rien ne risque de changer, vous n'avez pas besoin de pattern. C'est même le
premier signe d'un pattern inutile.

Et les autres ? Plusieurs se cachent déjà dans BankCore, et certains, comme la
Saga ou le Circuit Breaker, sont apparus plus tard, avec les systèmes répartis.
Ils sont tous présentés, avec leur question, dans la
[carte des design patterns](../design-patterns.md).

---

## La suite

Une configuration partagée, plusieurs comptes, des alertes, des tarifs et des
couches : en cinq jours, BankCore est devenue une vraie petite banque.

Elle a aussi pris du poids. Certaines classes commencent à s'occuper de tout, et
les modifier devient délicat. Il est temps de faire du rangement, dès le
[jour 6](../jour-06/README.md).

[← Jour 4](../jour-04/README.md) · [Accueil](../../README.md)
