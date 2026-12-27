# Jour 17 — Un souvenir peut mentir

*Sujet du jour : le cache.*

## Neuf heures, tout le monde ouvre l'application

Chaque matin à neuf heures, des milliers de clients regardent leur compte. L'application
affiche « Bonjour Alice, compte courant », et demande pour cela le nom et le type de compte
au service des comptes. Elle les redemande à chaque écran, à chaque visite, toute la
journée.

Alice s'appelait Alice hier. Elle s'appellera sans doute Alice demain. Le service des
comptes, lui, commence à fatiguer à force de le répéter.

---

## Noter la réponse sur un post-it

Au bureau, quand un collègue vous donne pour la troisième fois le même numéro de poste, vous
finissez par le noter sur un post-it. Faisons pareil. Voici le service des comptes, qui
compte les questions qu'on lui pose :

```python
class ServiceComptes:
    def __init__(self):
        self._comptes = {"A1": {"nom": "Alice", "solde": 500}}
        self.questions = 0

    def lire(self, numero):
        self.questions += 1
        return dict(self._comptes[numero])

    def modifier(self, numero, **changements):
        self._comptes[numero].update(changements)
```

Et un guichet qui note ce qu'on lui a répondu :

```python
class Guichet:
    def __init__(self, comptes):
        self.comptes = comptes
        self.post_it = {}

    def fiche(self, numero):
        if numero not in self.post_it:
            self.post_it[numero] = self.comptes.lire(numero)
        return self.post_it[numero]


comptes = ServiceComptes()
guichet = Guichet(comptes)

for _ in range(1_000):
    guichet.fiche("A1")

print(comptes.questions)  # 1
```

Mille affichages, une seule question. Quatre lignes de code, et le service respire. C'est
tellement efficace que l'on s'en sert aussitôt pour les retraits.

---

## Alice retire 900 € avec 500 € en poche

La fiche contient le solde, alors autant l'utiliser :

```python
def retirer(guichet, numero, montant):
    solde = guichet.fiche(numero)["solde"]
    if montant > solde:
        return "refusé"
    guichet.comptes.modifier(numero, solde=solde - montant)
    guichet.post_it.pop(numero)  # le solde a changé, on jette le post-it
    return "accepté"


comptes = ServiceComptes()
nord, sud = Guichet(comptes), Guichet(comptes)

nord.fiche("A1")  # Alice passe au guichet nord consulter son compte

print(retirer(sud, "A1", 450))      # accepté
print(retirer(nord, "A1", 450))     # accepté
print(comptes.lire("A1")["solde"])  # 50
```

Le développeur avait pourtant pensé à jeter le post-it après un retrait. Le guichet sud a
jeté le sien. Mais celui du guichet nord disait toujours 500 €.

Le pire est la dernière ligne. Le solde affiche 50 €, une valeur parfaitement normale. Aucun
message d'erreur, aucun découvert : seulement 450 € sortis de nulle part.

---

## Des post-it qui s'effacent

On peut limiter les dégâts en donnant à chaque post-it une durée de vie. Pour l'essayer sans
attendre, prenons une horloge que l'on avance à la main :

```python
class Horloge:
    secondes = 0


class GuichetPrudent(Guichet):
    def __init__(self, comptes, horloge, duree=60):
        super().__init__(comptes)
        self.horloge = horloge
        self.duree = duree
        self.ecrit_a = {}

    def fiche(self, numero):
        age = self.horloge.secondes - self.ecrit_a.get(numero, 0)
        if numero in self.post_it and age >= self.duree:
            self.post_it.pop(numero)
        if numero not in self.post_it:
            self.ecrit_a[numero] = self.horloge.secondes
        return super().fiche(numero)


comptes, horloge = ServiceComptes(), Horloge()
nord = GuichetPrudent(comptes, horloge)
nord.fiche("A1")
comptes.modifier("A1", solde=50)  # un retrait, ailleurs

horloge.secondes = 30
print(nord.fiche("A1")["solde"])  # 500

horloge.secondes = 60
print(nord.fiche("A1")["solde"])  # 50
```

Le mensonge ne dure plus qu'une minute. Pour un nom, c'est très bien. Pour un solde, une
minute suffit largement à passer d'un guichet à l'autre.

Réduire à dix secondes ? À une ? On rend le problème plus rare, donc plus difficile à
reproduire, sans le supprimer.

---

## Qu'a-t-on le droit de noter ?

La bonne question n'est pas « combien de temps ? », mais :

> **Si cette information est en retard d'une minute, que se passe-t-il ?**

| Information | En retard d'une minute... | On la note ? |
|---|---|---|
| Le nom du client | Il voit son ancien nom un instant | Oui |
| L'adresse des agences | Rien, ou presque | Oui, une journée |
| Une opération passée | Elle ne change plus jamais | Oui, sans limite |
| Le solde **affiché** | Le client voit un ancien montant | Avec prudence, en indiquant l'heure |
| Le solde qui **autorise un retrait** | La banque perd de l'argent | **Jamais** |

Les deux dernières lignes parlent du même nombre. Ce qui change, c'est ce que l'on en fait.
**On peut afficher un souvenir. On ne décide pas sur un souvenir.**

Séparons donc la fiche, qui change rarement, de la décision, qui revient au service des
comptes :

```python
class ServiceComptesSur(ServiceComptes):
    def profil(self, numero):
        self.questions += 1
        return {"nom": self._comptes[numero]["nom"]}  # pas de solde ici

    def debiter(self, numero, montant):
        if montant > self._comptes[numero]["solde"]:
            return False
        self._comptes[numero]["solde"] -= montant
        return True


class GuichetSur:
    def __init__(self, comptes):
        self.comptes = comptes
        self.post_it = {}

    def profil(self, numero):
        if numero not in self.post_it:
            self.post_it[numero] = self.comptes.profil(numero)
        return self.post_it[numero]

    def retirer(self, numero, montant):
        return "accepté" if self.comptes.debiter(numero, montant) else "refusé"


comptes = ServiceComptesSur()
nord, sud = GuichetSur(comptes), GuichetSur(comptes)

for _ in range(1_000):
    nord.profil("A1")

print(sud.retirer("A1", 450))   # accepté
print(nord.retirer("A1", 450))  # refusé
print(comptes.questions)        # 1
```

On garde le gain du matin, et Alice garde 50 € sur son compte. Remarquez `debiter` : c'est
la leçon du [jour 16](../jour-16/README.md), « demander, pas dicter ».

---

## Les mots du métier

Le post-it s'appelle un **cache**. Il vient avec son vocabulaire, que vous croiserez partout :

| Mot | Avec un post-it |
|---|---|
| **Hit** | La réponse était notée |
| **Miss** | Elle ne l'était pas, il a fallu demander |
| **Taux de hit** | Combien de fois sur cent le post-it a servi |
| **TTL** (*time to live*) | La durée de vie du post-it |
| **Invalider** | Jeter le post-it, parce que l'information a changé |

Le plus difficile est le dernier. Celui qui modifie l'information doit prévenir **tous**
ceux qui l'ont notée, et il ne sait pas toujours qui ils sont.

### Vous en utilisez toute la journée

- **Votre navigateur** garde les images des sites. C'est pour cela qu'un nouveau logo met
  parfois du temps à apparaître, et que l'on vous dit de « vider le cache ».
- **Votre téléphone** se souvient de la correspondance entre un nom de site et son adresse.
- **Python** propose un cache tout prêt, sous la forme d'un decorator :

```python
from functools import lru_cache

calculs = 0


@lru_cache(maxsize=128)
def cle_de_controle(numero_de_compte):
    global calculs
    calculs += 1
    return 97 - int(numero_de_compte) % 97


for _ in range(1_000):
    cle_de_controle("30002005500000157841")

print(calculs)  # 1
```

Ici, aucun risque de mensonge : le même numéro donnera toujours la même clé. Les calculs qui
ne dépendent que de leurs paramètres sont les candidats idéaux. `maxsize` limite le nombre
de post-it : quand il n'y a plus de place, on jette celui qui n'a pas servi depuis le plus
longtemps.

### Cache, copie, archive

Au [jour 13](../jour-13/README.md), nous avions déjà recopié des informations. Ce n'était pas
la même chose :

| | Le cache | Le prix payé (jour 13) | La base de données |
|---|---|---|---|
| Pourquoi la copie ? | Pour aller vite | Pour garder un souvenir exact | C'est l'original |
| Peut-elle différer de l'original ? | Oui, et c'est un défaut | Oui, et c'est voulu | - |
| Si on la perd ? | On redemande | L'information disparaît | L'information disparaît |

La dernière ligne donne un bon test : **effacez votre cache. Si vous perdez quelque chose, ce
n'était pas un cache.**

---

## Dans BankCore

[CachingServiceClient](../../src/bankcore/infrastructure/cache/caching_service_client.py) se
place devant le client du jour 16. Il a les mêmes méthodes, si bien que le service des
virements ne sait pas s'il parle au vrai client ou à celui qui prend des notes :

```python
from bankcore.infrastructure.cache.caching_service_client import CachingServiceClient
from bankcore.services.account_service.service import AccountService
from bankcore.services.shared.service_client import ServiceClient

direct = ServiceClient("account-service", AccountService().handle)
alice = direct.post("/accounts", {"owner_name": "Alice", "initial_deposit": 500}).body["account_id"]
direct.reset_stats()

avec_cache = CachingServiceClient(direct, ttl=60)
for _ in range(10):
    avec_cache.get(f"/accounts/{alice}/profile")

print(direct.call_count, avec_cache.stats.hit_rate)  # 1 0.9
```

C'est un objet qui en enveloppe un autre en gardant sa forme, comme au
[jour 5](../jour-05/README.md). Quand l'enveloppe décide si l'on a besoin de déranger
l'original, on l'appelle plutôt un **Proxy**. Les deux patterns se ressemblent beaucoup : le
decorator ajoute un comportement, le proxy contrôle l'accès.

Les statistiques ne sont pas un détail. Un cache dont personne ne mesure le taux de hit peut
ne servir à rien pendant des années.

### Le test qui ne pouvait pas échouer

La première version de ce cache portait un commentaire en majuscules : « ne JAMAIS garder le
solde ». Elle le gardait pourtant. La réponse mise de côté était la fiche entière, solde
compris. Une fois branché, ce cache aurait rejoué l'histoire de nos deux guichets.

Un test s'appelait même « le solde est toujours à jour ». Il lisait le solde, le modifiait
ailleurs, le relisait... puis vérifiait la **première** lecture. Il était vert depuis le
premier jour, et le serait resté pour toujours.

Le service propose maintenant une fiche sans solde, `/profile`. Et le cache ne garde que les
adresses inscrites sur une courte liste. Tout le reste passe toujours :

```python
from bankcore.services.transaction_service.service import TransactionMicroservice

direct = ServiceClient("account-service", AccountService().handle)
alice = direct.post("/accounts", {"owner_name": "Alice", "initial_deposit": 500}).body["account_id"]

cache_nord, cache_sud = CachingServiceClient(direct), CachingServiceClient(direct)
nord = ServiceClient("nord", TransactionMicroservice(cache_nord).handle)
sud = ServiceClient("sud", TransactionMicroservice(cache_sud).handle)

cache_nord.get(f"/accounts/{alice}")
retrait = {"account_id": alice, "amount": 450}
print(sud.post("/withdrawals", retrait).status_code)   # 200
print(nord.post("/withdrawals", retrait).status_code)  # 422
```

Pourquoi une liste de ce qui est **permis**, et non de ce qui est interdit ? Parce que l'on
oubliera forcément une adresse un jour. Avec cette liste, l'oubli rend la banque un peu plus
lente. Avec l'autre, il la rend fausse.

Et la leçon pour vos tests : avant de faire confiance à un test vert, **voyez-le rouge au
moins une fois**.

### Ce qu'il reste à améliorer

**Le cache n'est branché sur aucun service.** Il est écrit et testé, mais les deux services se
parlent encore directement.

**Redis n'est pas utilisé.** Dans un vrai système, plusieurs guichets partagent souvent un
même tableau de post-it, avec un outil comme Redis. BankCore garde le sien en mémoire, et le
code est prêt à en accueillir un autre.

---

## Avant d'ajouter un cache

Un cache rend un programme plus rapide, et plus difficile à comprendre : la même question
peut désormais recevoir deux réponses différentes selon le moment et l'endroit.

1. **Mesurez d'abord.** Une requête lente à cause d'un index oublié se répare avec un index,
   pas avec un cache.
2. **Vérifiez que l'on repose souvent la même question.** Si chaque client ne regarde son
   relevé qu'une fois par mois, le post-it ne sera jamais relu.
3. **Décidez qui le jettera**, et quand, avant de l'écrire.
4. **Méfiez-vous des réponses négatives.** Si l'on note « ce compte n'existe pas », un compte
   ouvert à l'instant restera introuvable jusqu'à l'expiration.

---

## À vous de jouer

La banque affiche des taux de change, fournis par un service lent et payant. Un retard d'une
minute est acceptable **pour l'affichage**.

Écrivez un decorator `@memoriser(duree=60)`, comme au jour 5, qui fonctionne pour n'importe
quelle fonction. Utilisez l'`Horloge` pour le vérifier.

<details>
<summary>Voir une solution</summary>

```python
from functools import wraps


def memoriser(duree, horloge):
    def decorator(fonction):
        notes = {}

        @wraps(fonction)
        def enveloppe(*args):
            if args in notes:
                valeur, ecrit_a = notes[args]
                if horloge.secondes - ecrit_a < duree:
                    return valeur
            valeur = fonction(*args)
            notes[args] = (valeur, horloge.secondes)
            return valeur

        return enveloppe
    return decorator


horloge = Horloge()
appels = []


@memoriser(duree=60, horloge=horloge)
def taux(devise):
    appels.append(devise)
    return {"USD": 1.08, "GBP": 0.85}[devise]


taux("USD"), taux("USD"), taux("GBP")
print(appels)  # ['USD', 'GBP']

horloge.secondes = 60
taux("USD")
print(appels)  # ['USD', 'GBP', 'USD']
```

Chaque devise a son propre post-it, car `args` sert de clé. L'oublier est une erreur
classique : tout le monde recevrait le taux du premier qui a demandé.

Et si `taux()` servait à **exécuter** un change plutôt qu'à l'afficher ? Le cache devrait
disparaître. C'est le même nombre, mais on déciderait sur un souvenir.

</details>

Les tests du jour couvrent la durée de vie, les statistiques et l'invalidation :

```bash
PYTHONPATH=src python -m pytest tests/test_cache.py
```

---

## La suite

Prévenir tous ceux qui ont noté une information, renvoyer les SMS restés en attente au jour
16 : dans les deux cas, il faut faire passer un message sans attendre que quelqu'un réponde.
Au [jour 18](../jour-18/README.md), la banque installe une boîte aux lettres.

[← Jour 16](../jour-16/README.md) · [Accueil](../../README.md)
