# Jour 27 — Le trousseau de clés

*Sujet du jour : les rôles et les permissions (RBAC, Role-Based Access Control).*

## « Pourquoi en avait-il le droit ? »

Bob travaille au guichet 4. Il a viré 9 000 €, et vous pouvez désormais le prouver. L'inspecteur attend
la suite : pourquoi un guichetier pouvait-il faire cela ?

La réponse est embarrassante. Il n'y avait rien à contourner. Dans votre banque, celui qui sait appeler
la fonction `virer` peut virer. Bob, le stagiaire, ou le programme qui imprime les relevés.

Dans une agence, pourtant, personne ne trouverait cela normal. Le guichetier a la clé de son tiroir. Le
directeur a celle du coffre. Et la personne qui fait le ménage a celle de la porte d'entrée.

---

## Trois questions à ne pas mélanger

| La question | Son nom | Au guichet |
|---|---|---|
| **Qui êtes-vous ?** | Authentification | On regarde votre badge |
| **En avez-vous le droit ?** | Autorisation | On regarde quelles portes il ouvre |
| **Qu'avez-vous fait ?** | Audit ([jour 26](../jour-26/README.md)) | On relit le registre |

Un mot de passe correct ne donne **aucun droit**. Il prouve seulement que Bob est bien Bob. Aujourd'hui,
nous nous occupons de la deuxième question.

---

## Le premier réflexe : écrire des noms

Seule Carla, la directrice, doit pouvoir virer ? Écrivons-le :

```python
def virer(utilisateur, montant):
    if utilisateur != "carla":
        return "refusé"
    return f"{montant} € virés"


print(virer("bob", 9000))    # refusé
print(virer("carla", 9000))  # 9000 € virés
```

**Cela suffit si** vous êtes trois, et pour toujours. Puis Carla part en congé, et David la remplace. On
ajoute `or utilisateur == "david"`. Carla revient, on oublie David. Un an plus tard, David travaille
ailleurs, mais le programme lui fait toujours confiance.

### Donner des clés, et non des noms

Le code ne devrait pas demander « êtes-vous Carla ? », mais « avez-vous la clé des virements ? » :

```python
cles = {
    "bob": {"voir", "déposer", "retirer"},
    "carla": {"voir", "déposer", "retirer", "virer"},
}


def a_le_droit(utilisateur, action):
    return action in cles.get(utilisateur, set())


print(a_le_droit("bob", "virer"))      # False
print(a_le_droit("inconnu", "voir"))   # False
```

Remarquez la dernière ligne. Un inconnu n'a pas droit à une erreur, ni à un « peut-être ». Il n'a droit à
rien. En sécurité, **ce qui n'est pas permis est refusé**. L'inverse, une liste d'interdits, vous
condamnerait à n'en oublier aucun.

### Quarante guichetiers

La banque grandit. Quarante guichetiers, quarante listes identiques à tenir à jour. Un jour, on leur
retire une clé, et la trente-septième liste est oubliée.

Dans une agence, on ne compose pas un trousseau pour chaque employé. Il existe **un trousseau de
guichetier**, et on le remet à l'arrivée :

```python
trousseaux = {
    "guichetier": {"voir", "déposer", "retirer"},
    "directeur": {"voir", "déposer", "retirer", "virer"},
}
postes = {"bob": "guichetier", "eve": "guichetier", "carla": "directeur"}


def a_le_droit(utilisateur, action):
    return action in trousseaux.get(postes.get(utilisateur), set())


print(a_le_droit("eve", "virer"))   # False
postes["eve"] = "directeur"         # une promotion
print(a_le_droit("eve", "virer"))   # True
```

```mermaid
flowchart LR
    B["Bob"] --> G["Guichetier"]
    E["Eve"] --> G
    C["Carla"] --> D["Directeur"]
    G --> V["voir, déposer, retirer"]
    D --> V
    D --> T["virer"]
```

Une promotion change une ligne. Un départ en efface une. C'est le **RBAC** : les droits vont aux rôles,
et les rôles aux personnes.

---

## Là où le rôle ne suffit plus

### « Oui, mais combien ? »

Bob peut retirer de l'argent pour un client. 200 €, très bien. 200 000 € ? La permission dit **quoi**, il
faut encore dire **combien** :

```python
plafonds = {"guichetier": 5_000, "directeur": 50_000}


def peut_retirer(utilisateur, montant):
    if not a_le_droit(utilisateur, "retirer"):
        return False
    return montant <= plafonds[postes[utilisateur]]


print(peut_retirer("bob", 200), peut_retirer("bob", 200_000))  # True False
print(all(peut_retirer("bob", 5_000) for _ in range(40)))      # True
```

La dernière ligne devrait vous arrêter. Quarante fois 5 000 €, et les 200 000 € sont sortis quand même,
sans que personne ne lève les yeux. Une limite **par opération** arrête l'erreur de frappe. Pour arrêter
une personne patiente, il faut une limite **par jour**.

### « Oui, mais lequel ? »

Alice, cliente, peut consulter un compte. Le sien. « Client » est un rôle ; « ce compte est à elle » n'en
est pas un. Aucun trousseau ne le dira, il faut regarder le compte lui-même. Oublier cette vérification
est l'une des failles les plus répandues du web : on change le numéro dans l'adresse de la page, et l'on
lit le compte du voisin.

### « Oui, mais seul ? »

Le coffre d'une banque s'ouvre avec deux clés, confiées à deux personnes. Ce n'est pas du mépris pour la
directrice. C'est qu'une seule personne peut se tromper, être menacée, ou être tentée. Pour les gestes
graves, celui qui demande n'est pas celui qui approuve.

---

## Où poser la question ?

Si chaque fonction vérifie à sa manière, l'une d'elles oubliera. Masquer le bouton « Virer » dans la page
de Bob ne suffit pas non plus : le bouton disparaît, pas la fonction derrière. C'est une politesse, pas
une serrure.

On place donc **un seul gardien**, au passage que toutes les demandes empruntent.

---

## Dans BankCore

[rbac.py](../../src/bankcore/application/rbac/rbac.py) prévoit quatre rôles :

| | Guichetier | Directeur | Administrateur | Système |
|---|---|---|---|---|
| Voir, déposer, retirer | Oui | Oui | Oui | Oui |
| Virer, fermer un compte | Non | Oui | Oui | Oui |
| Lire les rapports et l'audit | Non | Oui | Oui | Oui |
| Ouvrir un compte, configurer | Non | Non | Oui | Oui |

Une personne identifiée est un `Principal`, avec son rôle et ses limites. Le gardien s'appelle
`AuthorizationService`. Il répond oui en silence, ou non par une exception. Dans les deux cas, il l'écrit
dans le journal du jour 26 :

```python
from bankcore.application.rbac.rbac import (
    AuthorizationError, AuthorizationService, LimitExceededError, Permission, manager, teller,
)
from bankcore.infrastructure.audit.audit_log import ImmutableAuditLog

registre = ImmutableAuditLog(secret_key="une cle de demonstration")
gardien = AuthorizationService(audit_log=registre)
bob = teller("E4", "bob")
carla = manager("E1", "carla")

gardien.authorize(bob, Permission.WITHDRAW, resource="A1", amount=200)

for personne, montant in [(bob, 9_000), (carla, 80_000)]:
    try:
        gardien.authorize(personne, Permission.TRANSFER, resource="A1", amount=montant)
    except (AuthorizationError, LimitExceededError) as refus:
        print(type(refus).__name__)
# AuthorizationError
# LimitExceededError

print([(e.actor, e.event_type) for e in registre.all_entries()])
# [('E4', 'AUTHZ_GRANTED'), ('E4', 'AUTHZ_DENIED'), ('E1', 'AUTHZ_LIMIT_EXCEEDED')]
```

`SecuredBankApplicationService` place ce gardien devant les cas d'usage du
[jour 11](../jour-11/README.md). Il a la même forme que le service qu'il protège, avec une question de
plus : qui demande ?

### Un million, sous un plafond de cent

La première version refusait bien ce qu'on lui demandait de refuser. Encore fallait-il qu'elle comprenne
la demande.

Un décorateur devait lire le montant et le comparer au plafond. Mais le montant était rangé **dans** la
commande, et il ne regardait pas dedans. Ne trouvant rien, il concluait qu'il n'y avait rien à vérifier.
Un million d'euros passait ainsi sous un plafond de cent. Aujourd'hui, il regarde dedans, et un montant
introuvable est un refus. Un gardien qui ne comprend pas la question ne doit pas répondre oui.

Les 200 000 € sortis en quarante fois ont aussi leur réponse. Chaque limite par opération s'accompagne
d'une limite par jour :

```python
essais = 0
try:
    while True:
        gardien.authorize(bob, Permission.WITHDRAW, resource="A1", amount=5_000)
        essais += 1
except LimitExceededError:
    print(essais)  # 3
```

Trois, et non quatre : les 200 € de tout à l'heure comptent aussi dans les 20 000 € de la journée.

Le trousseau est désormais fermé. Auparavant, n'importe quel code pouvait y glisser une clé :

```python
try:
    bob.limits["withdraw"] = 1_000_000
except TypeError:
    print("trousseau scellé")  # trousseau scellé
```

### C'est le badge qui signe

Dernière surprise : Bob pouvait présenter un ordre de retrait signé « carla ». Le gardien laissait passer
Bob, et l'opération était attribuée à Carla. Maintenant, le badge l'emporte sur ce que dit le papier :

```python
from bankcore.application.commands import CreateAccountCommand, WithdrawCommand
from bankcore.application.rbac.rbac import SecuredBankApplicationService, admin
from bankcore.application.use_cases import BankApplicationService
from bankcore.container import BankContainer

registre = ImmutableAuditLog(secret_key="une cle de demonstration")
banque = SecuredBankApplicationService(
    BankApplicationService(BankContainer.build_for_testing()), AuthorizationService(registre),
)
compte = banque.create_account(
    CreateAccountCommand("Alice", "current", 1_000, initiated_by="?"), admin("E0", "root"),
).data["account_id"]

banque.withdraw(WithdrawCommand(compte, 50, initiated_by="carla"), bob)
banque.withdraw(WithdrawCommand(compte, 4_900, initiated_by="carla"), bob)

for entree in registre.all_entries()[2:]:
    print(entree.actor, entree.event_type)
# E4 AUTHZ_GRANTED
# E4 OPERATION_DONE
# E4 AUTHZ_GRANTED
# E4 OPERATION_REFUSED
```

Chaque demande laisse deux lignes : ce que le gardien a répondu, puis ce qu'il est advenu. Bob avait le
droit de retirer 4 900 €, mais l'argent n'y était pas. La première ligne est écrite **avant**
l'opération : si le registre est en panne, rien ne bouge.

### Ce qu'il reste à améliorer

- **Personne ne vérifie les badges.** Tout code peut fabriquer un `Principal` administrateur.
  L'authentification reste à construire.
- **Les totaux du jour sont en mémoire.** Un redémarrage les remet à zéro, et deux serveurs auraient
  chacun les leurs.
- **Il n'y a pas de rôle « client »**, ni de double approbation. Ces règles regardent le compte et la
  demande, pas seulement le trousseau.
- **Les services des conteneurs n'ont pas encore de gardien.**

---

## Ce que coûtent les rôles

- **Ils se multiplient.** « Guichetier », « guichetier du samedi », « guichetier qui peut virer »… Quand
  il y a autant de rôles que d'employés, on est revenu au point de départ.
- **Les droits s'accumulent.** On pense à donner une clé, rarement à la reprendre. Relisez la liste
  régulièrement.
- **Trop serré, on contourne.** Si le travail devient impossible, les mots de passe finissent sur un
  papier, sous le clavier.

Avant d'accorder un droit, demandez-vous :

> **Si ce badge était volé ce soir, que pourrait-on faire avec avant demain matin ?**

Donnez ce qu'il faut pour travailler, et rien de plus. C'est le principe du **moindre privilège**.

---

## À vous de jouer

Posez la seconde serrure du coffre. Au-delà de 10 000 €, un virement doit être approuvé par une **autre**
personne, qui a elle aussi le droit de virer. Écrivez la classe `Virement`, avec `approuver(utilisateur)`
et `executer()`. Servez-vous de `a_le_droit`.

<details>
<summary>Voir une solution</summary>

```python
class Virement:
    SEUIL = 10_000

    def __init__(self, demandeur, montant):
        if not a_le_droit(demandeur, "virer"):
            raise PermissionError(f"{demandeur} ne peut pas virer")
        self.demandeur, self.montant = demandeur, montant
        self.approbateur = None

    def approuver(self, utilisateur):
        if utilisateur == self.demandeur:
            raise PermissionError("on n'approuve pas sa propre demande")
        if not a_le_droit(utilisateur, "virer"):
            raise PermissionError(f"{utilisateur} ne peut pas approuver")
        self.approbateur = utilisateur

    def executer(self):
        if self.montant > self.SEUIL and self.approbateur is None:
            raise PermissionError("il faut une seconde personne")
        return f"{self.montant} € virés"


def essayer(action, *arguments):
    try:
        return action(*arguments)
    except PermissionError as refus:
        return f"refus : {refus}"


virement = Virement("carla", 80_000)
print(essayer(virement.executer))            # refus : il faut une seconde personne
print(essayer(virement.approuver, "carla"))  # refus : on n'approuve pas sa propre demande
print(essayer(virement.approuver, "bob"))    # refus : bob ne peut pas approuver

virement.approuver("eve")                    # Eve a été promue plus haut
print(essayer(virement.executer))            # 80000 € virés
```

La question « est-ce la même personne ? » ne concerne aucun rôle. Carla et Eve ont exactement les mêmes
droits. C'est leur **différence** qui protège la banque.

</details>

Les tests du jour vérifient les rôles, les limites et la trace laissée dans l'audit :

```bash
PYTHONPATH=src python -m pytest tests/test_rbac.py
```

---

## La suite

Chacun a son trousseau, et l'inspecteur range enfin son stylo. En partant, il désigne votre écran du
menton. « Et cette clé-là, celle qui scelle tout votre registre… elle est écrite où, exactement ? »
Rendez-vous au [jour 28](../jour-28/README.md).

[← Jour 26](../jour-26/README.md) · [Accueil](../../README.md)
