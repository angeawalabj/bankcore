# Jour 13 — Alice a changé de téléphone

*Sujet du jour : la modélisation d'une base de données.*

## Le code est parti chez un inconnu

Alice Martin a un nouveau numéro de téléphone. Elle passe à l'agence, le conseiller le
corrige devant elle, tout va bien.

Le soir, elle veut retirer de l'argent de son compte épargne. La banque lui envoie un
code de confirmation... à son **ancien numéro**, qui appartient maintenant à quelqu'un
d'autre.

Le conseiller a pourtant bien fait la modification. Où est l'erreur ?

---

## Tout dans un seul tableau

Au moment de ranger des informations, on pense d'abord à une feuille de tableur : une
ligne par compte, et tout ce qu'il faut savoir dessus.

```python
import sqlite3

base = sqlite3.connect(":memory:")
base.execute("""
    CREATE TABLE comptes (numero TEXT, type TEXT, solde REAL, client TEXT, telephone TEXT)
""")
base.executemany("INSERT INTO comptes VALUES (?, ?, ?, ?, ?)", [
    ("A1", "courant", 500, "Alice Martin", "06 11"),
    ("A2", "épargne", 2_000, "Alice Martin", "06 11"),
    ("B1", "courant", 200, "Bob Durand", "06 22"),
])
```

*(Si vous découvrez SQL : `CREATE TABLE` crée un tableau, `INSERT` ajoute des lignes,
`SELECT` les lit et `UPDATE` les modifie.)*

Le conseiller avait le compte courant d'Alice sous les yeux. C'est lui qu'il a corrigé :

```python
base.execute("UPDATE comptes SET telephone = '06 99' WHERE numero = 'A1'")

for ligne in base.execute("SELECT numero, telephone FROM comptes WHERE client = 'Alice Martin'"):
    print(ligne)
# ('A1', '06 99')
# ('A2', '06 11')
```

Alice a deux comptes, donc son téléphone est écrit deux fois. La base contient
maintenant deux réponses à une question qui ne devrait en avoir qu'une.

---

## Corriger toutes les lignes d'Alice

La réparation semble évidente : modifier toutes les lignes à son nom.

```python
base.execute("UPDATE comptes SET telephone = '06 99' WHERE client = 'Alice Martin'")
```

Cela fonctionne, jusqu'au jour où une **autre** Alice Martin ouvre un compte :

```python
base.execute("INSERT INTO comptes VALUES ('M1', 'courant', 900, 'Alice Martin', '06 77')")

# Notre Alice change encore de numéro
base.execute("UPDATE comptes SET telephone = '06 55' WHERE client = 'Alice Martin'")

print(base.execute("SELECT telephone FROM comptes WHERE numero = 'M1'").fetchone())
# ('06 55',)
```

La seconde Alice n'a rien demandé, et ses codes partent désormais chez la première.

Deux problèmes se cachent ici : une information **recopiée** à plusieurs endroits, et
une personne reconnue à son **nom**, alors que deux personnes peuvent porter le même.

---

## Une fiche par client

Une secrétaire bien organisée ne recopierait pas le téléphone sur chaque dossier. Elle
ferait une fiche par client, numérotée, et noterait sur chaque compte : « voir fiche
C1 ».

```python
base = sqlite3.connect(":memory:")
base.executescript("""
    CREATE TABLE clients (
        id        TEXT PRIMARY KEY,
        nom       TEXT NOT NULL,
        telephone TEXT NOT NULL
    );
    CREATE TABLE comptes (
        numero    TEXT PRIMARY KEY,
        client_id TEXT NOT NULL REFERENCES clients(id),
        type      TEXT NOT NULL,
        solde     REAL NOT NULL
    );
    INSERT INTO clients VALUES
        ('C1', 'Alice Martin', '06 11'),
        ('C2', 'Alice Martin', '06 77');
    INSERT INTO comptes VALUES
        ('A1', 'C1', 'courant', 500),
        ('A2', 'C1', 'épargne', 2000),
        ('M1', 'C2', 'courant', 900);
""")
```

Recommençons le changement de numéro :

```python
base.execute("UPDATE clients SET telephone = '06 99' WHERE id = 'C1'")

demande = """
    SELECT comptes.numero, clients.telephone
    FROM comptes JOIN clients ON clients.id = comptes.client_id
"""
for ligne in base.execute(demande):
    print(ligne)
# ('A1', '06 99')
# ('A2', '06 99')
# ('M1', '06 77')
```

Une seule ligne modifiée, les deux comptes d'Alice sont à jour et l'autre Alice est
tranquille. `JOIN` fait ce que ferait la secrétaire : prendre le compte, lire le numéro
de fiche, puis aller chercher la fiche.

Deux mots à retenir :

- la **clé primaire** (`PRIMARY KEY`) identifie une ligne et une seule. C'est le numéro
  de la fiche ;
- la **clé étrangère** (`REFERENCES`) renvoie vers une ligne d'une autre table. C'est
  le « voir fiche C1 ».

Répartir ainsi les informations pour que chacune ne soit écrite qu'une fois s'appelle la
**normalisation**.

---

## Dans quel sens ?

Notre première réparation cherchait Alice par son nom. Elle supposait, sans le dire, que
« un nom donne un client ». C'est l'inverse qui est vrai : **un client donne un nom**.

En modélisation, on écrit cela avec une flèche. `A → B` se lit : « si je connais A, je
connais B, sans hésitation possible ». Et la flèche ne se retourne pas toujours :

| Si je connais... | je connais... | Et dans l'autre sens ? |
|---|---|---|
| la fiche client | le nom | Non : deux Alice Martin |
| le numéro de compte | le titulaire | Non : Alice a deux comptes |
| la fiche client | le numéro de sécurité sociale | **Oui** : chacun a le sien |

On peut interroger nos tables pour voir quelles flèches tiennent :

```python
def donne(table, a, b):
    """Chaque valeur de A mène-t-elle à une seule valeur de B ?"""
    exceptions = f"SELECT 1 FROM {table} GROUP BY {a} HAVING COUNT(DISTINCT {b}) > 1"
    return base.execute(exceptions).fetchone() is None


print(donne("clients", "id", "nom"))            # True
print(donne("clients", "nom", "id"))            # False
print(donne("comptes", "numero", "client_id"))  # True
print(donne("comptes", "client_id", "numero"))  # False
```

Les données peuvent démentir une flèche, jamais la prouver. Avant l'arrivée de la
seconde Alice, `nom → id` aurait répondu `True`. Ce qui décide, c'est la réalité du
métier, pas les lignes présentes ce matin.

### À quoi servent ces flèches ?

**À savoir où ranger une information.** Elle va dans la table dont la clé la désigne
directement. Le téléphone dépend du client et non du compte : voilà pourquoi il n'avait
rien à faire dans le tableau des comptes. Il reste facile à retrouver, car les flèches se
suivent : `compte → client → téléphone`.

**À choisir la forme du lien :**

| La flèche tient... | Exemple | Dans la base |
|---|---|---|
| dans un seul sens | un client, plusieurs comptes | La clé étrangère va du côté « plusieurs » : dans `comptes` |
| dans les deux sens | un client, un numéro de sécurité sociale | Une colonne `UNIQUE` |
| dans aucun sens | un compte joint | Une table entre les deux |

Le compte joint mérite un exemple. Bob a deux comptes, dont un avec Carla. Aucun des deux
ne « donne » l'autre, donc on ne peut écrire le lien ni chez le client, ni sur le compte.
On lui fait sa propre table :

```python
base.executescript("""
    CREATE TABLE titulaires (
        compte TEXT NOT NULL,
        client TEXT NOT NULL,
        depuis TEXT NOT NULL,
        PRIMARY KEY (compte, client)
    );
    INSERT INTO titulaires VALUES
        ('B1', 'Bob', '2020'), ('J1', 'Bob', '2024'), ('J1', 'Carla', '2025');
""")

print(donne("titulaires", "compte", "client"))  # False
print(donne("titulaires", "client", "compte"))  # False
```

La date se trouve ici, car elle ne dépend ni du compte seul, ni du client seul, mais de
**la paire**. C'est pourquoi la clé primaire contient deux colonnes.

---

## Le compte de personne

Que se passe-t-il si l'on renvoie vers une fiche qui n'existe pas ?

```python
base.execute("INSERT INTO comptes VALUES ('X1', 'C404', 'courant', 10000)")
print(base.execute("SELECT * FROM comptes WHERE numero = 'X1'").fetchone())
# ('X1', 'C404', 'courant', 10000.0)
```

10 000 € appartiennent à un client introuvable. Nous avions pourtant écrit
`REFERENCES` ! SQLite connaît cette règle, mais il ne la fait respecter que si on le lui
demande, à chaque connexion :

```python
base.execute("DELETE FROM comptes WHERE numero = 'X1'")
base.commit()
base.execute("PRAGMA foreign_keys = ON")

try:
    base.execute("INSERT INTO comptes VALUES ('X1', 'C404', 'courant', 10000)")
except sqlite3.IntegrityError as erreur:
    print(erreur)  # FOREIGN KEY constraint failed
```

C'est un piège classique : la règle est bien écrite, tout le monde la croit active, et
personne ne l'a vue refuser quoi que ce soit. **Une règle que l'on n'a jamais vue dire
non reste à vérifier.**

---

## Le guichetier et le coffre

Le domaine refuse déjà de vider un compte au-delà de son solde. Faut-il que la base le
vérifie aussi ?

Tout le monde ne passe pas par le domaine. Un script de nettoyage lancé un dimanche ou
une correction tapée à la main vont directement dans la base. Elle peut donc porter
elle-même les règles les plus graves :

```python
base.executescript("""
    CREATE TABLE coffre (
        numero  TEXT PRIMARY KEY,
        solde   REAL NOT NULL,
        minimum REAL NOT NULL DEFAULT 0,
        CHECK (solde >= minimum)
    );
    INSERT INTO coffre VALUES ('A1', 500, 0), ('ACME', 1000, -5000);
""")

base.execute("UPDATE coffre SET solde = -300 WHERE numero = 'ACME'")  # découvert autorisé

try:
    base.execute("UPDATE coffre SET solde = -300 WHERE numero = 'A1'")
except sqlite3.IntegrityError as erreur:
    print(erreur)  # CHECK constraint failed: solde >= minimum
```

Les deux contrôles ne font pas double emploi :

| | Le domaine | La base |
|---|---|---|
| Son rôle | Le guichetier | La porte du coffre |
| Il répond | « Votre solde est insuffisant » | « Non » |
| Il connaît | Toutes les règles, même les plus fines | Quelques règles, simples et vitales |
| Il protège contre | Les demandes refusées par la banque | Les erreurs de nos propres programmes |

---

## « Pourquoi me reste-t-il 400 € ? »

Un solde répond à « combien ? », jamais à « pourquoi ? ». Pour expliquer un solde, il
faut garder les opérations :

```python
base.executescript("""
    CREATE TABLE operations (
        id      INTEGER PRIMARY KEY,
        compte  TEXT NOT NULL REFERENCES comptes(numero),
        montant REAL NOT NULL CHECK (montant != 0),
        libelle TEXT NOT NULL
    );
    INSERT INTO operations (compte, montant, libelle) VALUES
        ('A1', 500, 'Ouverture'),
        ('A1', -130, 'Restaurant'),
        ('A1', 130, 'Annulation : restaurant compté par erreur'),
        ('A1', -100, 'Virement à Bob');
""")

print(base.execute("SELECT SUM(montant) FROM operations WHERE compte = 'A1'").fetchone())
# (400.0,)
```

Regardez le restaurant. L'opération était une erreur, mais on ne l'a pas effacée : on en
a ajouté une autre, qui l'annule. Votre relevé bancaire fait la même chose. **On
n'efface pas l'histoire, on la complète.**

---

## Faut-il toujours une jointure ?

Après l'histoire du téléphone, on a envie de ne plus jamais rien recopier. Ce serait
tomber dans l'excès inverse.

La banque facture ses virements 1 €. L'an prochain, ce sera 2 €. Pour le relevé, on peut
soit renvoyer vers le tarif, soit noter le prix :

```python
base.executescript("""
    CREATE TABLE tarifs (nom TEXT PRIMARY KEY, prix REAL NOT NULL);
    INSERT INTO tarifs VALUES ('virement', 1);

    CREATE TABLE frais (
        id        INTEGER PRIMARY KEY,
        tarif     TEXT NOT NULL REFERENCES tarifs(nom),
        prix_paye REAL NOT NULL
    );
    INSERT INTO frais (tarif, prix_paye) VALUES ('virement', 1);

    UPDATE tarifs SET prix = 2 WHERE nom = 'virement';  -- un an plus tard
""")

print(base.execute("""
    SELECT tarifs.prix, frais.prix_paye
    FROM frais JOIN tarifs ON tarifs.nom = frais.tarif
""").fetchone())
# (2.0, 1.0)
```

La jointure répond 2 €, alors qu'Alice en a payé 1. Elle vient de **réécrire le passé**.
Ici, c'est la valeur recopiée qui dit la vérité.

Les deux colonnes ne contiennent d'ailleurs pas la même information : l'une est le prix
**d'aujourd'hui**, l'autre le prix **payé ce jour-là**. Elles avaient seulement la même
valeur au départ. Pour les distinguer, demandez-vous :

> **Quand l'original changera, cette valeur devra-t-elle changer aussi ?**

| Réponse | Ce que l'on stocke | Exemples |
|---|---|---|
| Oui, toujours | Un renvoi vers la fiche (l'id) | Le téléphone, l'adresse actuelle |
| Non, c'est un souvenir | La valeur elle-même | Le prix payé, l'adresse imprimée sur une facture, le nom du bénéficiaire sur un reçu |
| Il n'y a pas d'original chez nous | La valeur elle-même | Le nom d'un bénéficiaire client d'une autre banque |
| C'est un simple mot parmi quelques-uns | Le mot, avec un `CHECK` | `courant`, `épargne`, `active` |

Rien n'interdit de garder les deux, comme dans la table `frais` : l'id pour savoir de
quel tarif il s'agit, la valeur pour savoir ce qui a été payé.

### Le solde, une copie pour aller vite

Notre solde est lui aussi écrit deux fois : dans le compte, et dans la somme des
opérations. Cette fois, les deux doivent toujours être égaux. On accepte pourtant la
copie, car recalculer dix ans d'opérations à chaque affichage serait lent. Cela s'appelle
la **dénormalisation**.

La différence avec le téléphone tient en un mot : ce double est **voulu**. On sait qu'il
existe, on modifie les deux en même temps, et l'on peut les comparer pour détecter une
anomalie. Celui du téléphone, personne ne l'avait décidé.

---

## Retrouver vite

Sans aide, la base relit toutes les opérations de la banque pour trouver celles d'Alice.
Un **index** joue le même rôle qu'à la fin d'un livre : il indique la page.

```python
def comment_cherche_t_on():
    plan = "EXPLAIN QUERY PLAN SELECT * FROM operations WHERE compte = 'A1'"
    return base.execute(plan).fetchone()[3]


print(comment_cherche_t_on())  # SCAN operations
base.execute("CREATE INDEX operations_par_compte ON operations(compte)")
print(comment_cherche_t_on())  # SEARCH operations USING INDEX operations_par_compte (compte=?)
```

`SCAN` signifie « je lis tout », `SEARCH` « je vais droit au but ». L'index prend
cependant de la place et se met à jour à chaque écriture : on en crée pour les
recherches fréquentes, pas pour toutes les colonnes.

---

## Dans BankCore

Le schéma complet se trouve dans
[schema.py](../../src/bankcore/infrastructure/persistence/schema.py). Vous y
reconnaîtrez nos tables :

```mermaid
erDiagram
    OWNER ||--o{ ACCOUNT : "possède"
    ACCOUNT ||--o{ TRANSACTION : "garde l'histoire de"
    TRANSACTION ||--o| TRANSFER : "est le débit ou le crédit de"
    ACCOUNT ||--o{ FEE_RECORD : "a payé"

    OWNER {
        TEXT owner_id PK
        TEXT full_name
    }
    ACCOUNT {
        TEXT account_id PK
        TEXT owner_id FK
        REAL balance
        REAL min_possible_balance
    }
    TRANSACTION {
        TEXT tx_id PK
        TEXT account_id FK
        REAL amount
        REAL balance_after
    }
    TRANSFER {
        TEXT transfer_id PK
        TEXT debit_tx_id FK
        TEXT credit_tx_id FK
    }
    FEE_RECORD {
        TEXT fee_id PK
        TEXT account_id FK
        REAL fee_amount
    }
```

Le symbole `||--o{` se lit « un pour plusieurs » : un propriétaire possède plusieurs
comptes. Un virement a sa propre table, car il **relie deux opérations** : l'argent qui
part de chez Alice et celui qui arrive chez Bob.

Essayons d'y faire entrer un compte sans propriétaire :

```python
from bankcore.infrastructure.persistence.schema import schema_connection

with schema_connection() as banque:
    try:
        banque.execute(
            "INSERT INTO account (account_id, owner_id, account_type) VALUES ('X1', 'C404', 'current')"
        )
    except sqlite3.IntegrityError as erreur:
        print(erreur)  # FOREIGN KEY constraint failed
```

### Le taux qui fondait pendant la nuit

Un schéma peut aussi se tromper par oubli. BankCore acceptait de négocier un taux
d'épargne avec un client, mais la table des comptes n'avait **aucune colonne** pour le
noter. Aucune erreur ne s'affichait : le compte était enregistré à 5 % et ressortait à
2,5 %, le taux ordinaire. Un découvert limité à 1 000 € repassait, lui, à 5 000 €.

Les colonnes existent maintenant :

```python
from bankcore.account import SavingsAccount
from bankcore.infrastructure.persistence.sqlite_repository import SQLiteAccountRepository

with schema_connection() as banque:
    archives = SQLiteAccountRepository(banque)
    epargne = SavingsAccount("Alice", 500.0, interest_rate=0.05)
    archives.save(epargne)
    print(archives.find_by_id(epargne.account_id).interest_rate)  # 0.05
```

Il fallait aussi penser aux bases déjà remplies, car `CREATE TABLE IF NOT EXISTS` ne
touche pas à une table existante. BankCore leur ajoute donc les colonnes manquantes avec
`ALTER TABLE`. Faire évoluer une base sans perdre son contenu s'appelle une
**migration**.

La leçon tient en un geste : **enregistrez, relisez, comparez**. C'est ce que font
désormais les tests.

### Les deux Alice Martin

La table `owner` avait bien une clé, mais le programme retrouvait les propriétaires par leur
**nom**. Nos deux Alice Martin partageaient donc la même fiche. Désormais, chaque client a son
numéro. Pour ouvrir un second compte à la même personne, il faut le présenter :

```python
from bankcore.application.commands import CreateAccountCommand
from bankcore.application.use_cases import BankApplicationService
from bankcore.container import BankContainer

banque = BankApplicationService(BankContainer.build_for_testing())


def ouvrir(nom, numero_client=None):
    commande = CreateAccountCommand(nom, "current", 100.0, "guichet", owner_id=numero_client)
    return banque.create_account(commande).data["owner_id"]


alice = ouvrir("Alice Martin")
print(ouvrir("Alice Martin") == alice)         # False : une autre Alice
print(ouvrir("Alice Martin", alice) == alice)  # True : la même, avec un second compte
```

Un nom sert à parler à quelqu'un. Il ne sert pas à le reconnaître.

### Ce qu'il reste à améliorer

- **Deux tables en attente.** `transfer` et `fee_record` sont prêtes, mais aucun
  programme ne les remplit encore.
- **Les anciens homonymes.** Deux clients déjà confondus dans une base existante le restent : aucun
  programme ne peut deviner lequel possédait quel compte.
- **Les montants à virgule.** Pour un ordinateur, `0.1 + 0.2` donne
  `0.30000000000000004`. Beaucoup de systèmes financiers comptent donc en centimes
  entiers. BankCore utilise des nombres à virgule pour rester lisible.

---

## Jusqu'où découper ?

Chaque table ajoutée protège une information, mais oblige à faire une jointure de plus
pour la lire. Une adresse peut devenir cinq tables : rue, ville, code postal, région,
pays. C'est rarement utile.

Devant chaque colonne, posez-vous cette question :

> **Si cette information change, à combien d'endroits devrai-je la corriger ?**

Un seul : elle est à sa place. Plusieurs : elle mérite sans doute sa propre table. Zéro,
parce que la copie doit garder l'ancienne valeur : c'est un souvenir, recopiez-la.

Et pour une liste de courses ou les réglages d'un petit script, un simple fichier fait
très bien l'affaire.

---

## À vous de jouer

La banque distribue des cartes. Un compte peut en avoir plusieurs. Chaque carte a un
numéro, un plafond strictement positif, et un statut : `active` ou `bloquée`.

Créez la table, puis vérifiez que la base refuse une carte sans compte et une carte au
plafond négatif.

<details>
<summary>Voir une solution</summary>

```python
base.execute("""
    CREATE TABLE cartes (
        numero  TEXT PRIMARY KEY,
        compte  TEXT NOT NULL REFERENCES comptes(numero),
        plafond REAL NOT NULL CHECK (plafond > 0),
        statut  TEXT NOT NULL DEFAULT 'active' CHECK (statut IN ('active', 'bloquée'))
    )
""")

essais = [("4970-1", "A1", 300), ("4970-2", "A1", 1_000), ("4970-3", "Z9", 300), ("4970-4", "A1", -5)]

for carte in essais:
    try:
        base.execute("INSERT INTO cartes (numero, compte, plafond) VALUES (?, ?, ?)", carte)
        print(carte[0], "acceptée")
    except sqlite3.IntegrityError as erreur:
        print(carte[0], erreur)
# 4970-1 acceptée
# 4970-2 acceptée
# 4970-3 FOREIGN KEY constraint failed
# 4970-4 CHECK constraint failed: plafond > 0
```

Aviez-vous pensé à ajouter des colonnes `carte_1` et `carte_2` dans la table des comptes ?
C'est un réflexe courant. Il tient jusqu'au client qui demande une troisième carte.

</details>

Les tests du jour essaient de faire entrer de mauvaises données dans la base, et
vérifient qu'elle les refuse :

```bash
PYTHONPATH=src python -m pytest tests/test_database_schema.py
```

---

## La suite

Un virement modifie deux comptes. Imaginez une coupure de courant juste après le premier :
l'argent a quitté Alice sans arriver chez Bob. Le [jour 14](../jour-14/README.md) apprend
à la banque à tout enregistrer, ou rien du tout.

[← Jour 12](../jour-12/README.md) · [Accueil](../../README.md)
