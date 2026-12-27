# Jour 26 — L'inspecteur et la ligne 2

*Sujet du jour : le journal d'audit, ou comment rendre une falsification visible.*

## « Qui a fait ce virement ? »

L'inspecteur est poli, et il a tout son temps. Mardi, 9 000 € ont quitté le compte d'Alice. Alice affirme
n'avoir rien demandé.

Vous ouvrez le journal de la banque. À la ligne 2, on lit : « Bob, guichet 4, virement de 90 € ». Quatre-vingt-dix
euros. Pas neuf mille.

— Qui peut modifier ce fichier ? demande l'inspecteur.

Vous réfléchissez. Les développeurs. L'administrateur. Le prestataire qui s'occupe des sauvegardes. Bob,
peut-être.

— Alors ce n'est pas une preuve, dit-il en refermant son carnet. C'est un texte.

---

## Le premier réflexe : tout noter

Noter est déjà une bonne habitude. Encore faut-il noter ce qui servira :

```python
import json


def journal_neuf():
    return [
        {"qui": "carla", "quoi": "virement", "compte": "A1", "montant": 100},
        {"qui": "bob", "quoi": "virement", "compte": "A1", "montant": 9000},
        {"qui": "carla", "quoi": "virement", "compte": "B7", "montant": 50},
    ]


journal = journal_neuf()
journal[1]["montant"] = 90  # un soir, quelqu'un passe par là

print(journal[1])  # {'qui': 'bob', 'quoi': 'virement', 'compte': 'A1', 'montant': 90}
```

Rien ne trahit le passage du visiteur. **Cela suffit si** le journal sert à comprendre une panne :
personne n'a intérêt à mentir sur une panne. Pour une preuve, il faut supposer que quelqu'un essaiera.

Et soyons honnêtes tout de suite : on ne peut pas empêcher un administrateur de modifier un fichier. On
peut faire en sorte que **cela se voie**.

---

## Une empreinte par ligne

Une fonction de hachage transforme un texte en une courte **empreinte**. Changez une virgule, l'empreinte
change entièrement. On ne peut pas revenir de l'empreinte au texte, mais n'importe qui peut la recalculer.

```python
import hashlib


def empreinte(contenu, precedente=""):
    texte = json.dumps(contenu, sort_keys=True) + precedente
    return hashlib.sha256(texte.encode()).hexdigest()


ligne = journal_neuf()[1]
note = empreinte(ligne)

ligne["montant"] = 90
print(empreinte(ligne) == note)  # False
```

La fraude se voit. Du moins si le fraudeur est distrait. S'il recalcule aussi l'empreinte, tout concorde.
Et s'il **supprime** la ligne avec son empreinte, il ne manque rien à personne.

## Attacher les lignes entre elles

Un registre en papier a un avantage : ses pages sont reliées et numérotées. En arracher une laisse une
trace. Faisons de même. Chaque ligne emporte l'empreinte de la **précédente** :

```python
def enchainer(contenus):
    chaine, precedente = [], ""
    for contenu in contenus:
        precedente = empreinte(contenu, precedente)
        chaine.append({"contenu": contenu, "empreinte": precedente})
    return chaine


def chaine_intacte(chaine):
    precedente = ""
    for ligne in chaine:
        if empreinte(ligne["contenu"], precedente) != ligne["empreinte"]:
            return False
        precedente = ligne["empreinte"]
    return True


chaine = enchainer(journal_neuf())
print(chaine_intacte(chaine))  # True

del chaine[1]
print(chaine_intacte(chaine))  # False
```

```mermaid
flowchart LR
    A["Ligne 1<br/>empreinte : a3f9"] -->|a3f9| B["Ligne 2<br/>empreinte : b7c2"]
    B -->|b7c2| C["Ligne 3<br/>empreinte : e1d4"]
```

Toucher à la ligne 2 oblige à refaire la 3, puis la 4, et toutes les suivantes. Pénible à la main. Mais
notre fraudeur a un ordinateur :

```python
faux = journal_neuf()
faux[1]["montant"] = 90

print(chaine_intacte(enchainer(faux)))  # True
```

La recette est publique, et il l'a suivie. Son faux journal est impeccable.

## Un sceau que l'on ne peut pas imiter

Il manque un ingrédient secret. On mêle au calcul une **clé** que le fraudeur ne possède pas. Cette
empreinte à clé s'appelle un **HMAC**. C'est le sceau de cire d'autrefois : tout le monde peut le regarder,
mais il faut la bague pour le refaire.

```python
import hmac

CLE = b"rangee ailleurs, jamais dans le code"


def sceller(chaine, cle):
    return [{**l, "sceau": hmac.new(cle, l["empreinte"].encode(), "sha256").hexdigest()} for l in chaine]


def sceaux_valides(chaine, cle):
    return all(
        hmac.compare_digest(attendu["sceau"], ligne["sceau"])
        for attendu, ligne in zip(sceller(chaine, cle), chaine)
    )


vrai = sceller(enchainer(journal_neuf()), CLE)
contrefait = sceller(enchainer(faux), b"une cle au hasard")

print(sceaux_valides(vrai, CLE))        # True
print(sceaux_valides(contrefait, CLE))  # False
```

*(`compare_digest` compare en un temps qui ne dépend pas de la réponse. Un `==` ordinaire s'arrête à la
première différence, et sa durée peut renseigner un attaquant.)*

## Et si l'on arrache la dernière page ?

Il reste une fraude, d'une simplicité désarmante. Ne rien modifier. Juste s'arrêter plus tôt :

```python
coupe = vrai[:1]

print(chaine_intacte(coupe), sceaux_valides(coupe, CLE))  # True True
```

Ce journal est parfaitement authentique, il est seulement plus court. **Aucun calcul fait sur le journal
lui-même** ne peut révéler ce qui manque à la fin.

Il faut un témoin **ailleurs**. Chaque soir, on confie à quelqu'un d'autre le nombre de lignes et la
dernière empreinte : un autre service, un support qu'on ne peut pas réécrire, le notaire de la banque. Une
seule ligne à garder, et tout le passé est fixé.

---

## Qui arrête quoi ?

| La protection | Modifier une ligne | En retirer une au milieu | Tout recalculer | Couper la fin |
|---|---|---|---|---|
| Un simple journal | Invisible | Invisible | Invisible | Invisible |
| Une empreinte par ligne | **Visible** | Invisible | Invisible | Invisible |
| La chaîne | **Visible** | **Visible** | Invisible | Invisible |
| La chaîne et le sceau | **Visible** | **Visible** | **Visible** | Invisible |
| … et un témoin extérieur | **Visible** | **Visible** | **Visible** | **Visible** |

Aucune ne remplace la précédente. Chacune ferme la porte que l'autre laissait ouverte.

### Ce qu'un journal ne prouvera jamais

- **Que ce qui a été écrit était vrai.** Si le programme note « Bob » alors que Carla utilisait sa session,
  le mensonge sera scellé, enchaîné, et conservé avec soin.
- **Que celui qui détient la clé est honnête.** Il peut refaire tous les sceaux. D'où le témoin, confié à
  quelqu'un d'autre.

---

## Trois journaux qui se ressemblent

On les confond souvent, car tous les trois « notent ce qui se passe » :

| | Le journal technique | Les événements ([jour 21](../jour-21/README.md)) | Le journal d'audit |
|---|---|---|---|
| Question | Pourquoi cela a-t-il planté ? | Comment en est-on arrivé à ce solde ? | **Qui** a fait quoi ? |
| Lecteur | Un développeur | Le programme lui-même | Un inspecteur, un juge |
| Si on l'efface | Tant pis | On perd les soldes | On perd la preuve |
| Contient les refus | Parfois | Non : rien n'a changé | **Oui** |

Cette dernière ligne compte. Dix tentatives refusées sur le compte d'Alice ne changent aucun solde. Pour
un inspecteur, c'est pourtant la page la plus intéressante.

### Que faut-il écrire ?

Qui, quoi, sur quel compte, quand, et avec quel résultat. **Jamais** un mot de passe, une clé ou un numéro
de carte complet : ce journal est fait pour être conservé longtemps, et lu par d'autres.

Préférez aussi un numéro de client à son nom. On ne peut pas effacer une ligne sans rompre la chaîne ;
mieux vaut donc ne pas y mettre ce qu'on devra peut-être effacer un jour.

---

## Dans BankCore

[audit_log.py](../../src/bankcore/infrastructure/audit/audit_log.py) réunit la chaîne et le sceau :

```python
from bankcore.infrastructure.audit.audit_log import ImmutableAuditLog

registre = ImmutableAuditLog(secret_key="une cle de demonstration")
registre.append("VIREMENT", actor="carla", resource="A1", payload={"montant": 100})
registre.append("VIREMENT", actor="bob", resource="A1", payload={"montant": 9000})
registre.append("VIREMENT", actor="carla", resource="B7", payload={"montant": 50})

for entree in registre.get_by_resource("A1"):
    print(entree.sequence, entree.actor, entree.payload)
# 1 carla {'montant': 100}
# 2 bob {'montant': 9000}

print(registre.verify_chain().is_valid)  # True
```

Chaque `AuditEntry` est figée (`frozen=True`). Un verrou garantit que deux écritures simultanées ne
prennent pas la même place dans la chaîne.

### Le gardien qui ne lisait pas

La première version avait la chaîne, les sceaux, et des tests verts. Elle aurait pourtant laissé passer la
fraude de l'inspecteur.

Elle vérifiait que chaque ligne suivait bien la précédente, et que chaque sceau correspondait à son
empreinte. Mais elle ne comparait jamais l'empreinte **au contenu**. Un gardien qui examine le cachet de
l'enveloppe, sans remarquer qu'on a changé la lettre. Refaisons la fraude, directement dans le fichier :

```python
import tempfile
from pathlib import Path

fichier = Path(tempfile.mkdtemp()) / "audit.jsonl"
registre = ImmutableAuditLog("une cle de demonstration", path=fichier)
for auteur, montant in [("carla", 100), ("bob", 9000), ("carla", 50)]:
    registre.append("VIREMENT", actor=auteur, resource="A1", payload={"montant": montant})

fichier.write_text(fichier.read_text().replace("9000", "90"))

relu = ImmutableAuditLog("une cle de demonstration", path=fichier)
for anomalie in relu.verify_chain().violations:
    print(anomalie.sequence, anomalie.violation_type)  # 2 TAMPERED_CONTENT
```

La ligne 2, celle de Bob. L'exemple montre au passage que le journal survit maintenant à un redémarrage :
chaque ligne est sur le disque avant que `append` ne rende la main.

Une entrée « figée » se laissait aussi modifier par l'intérieur. `frozen` protège l'entrée, pas le
dictionnaire qu'elle contient. C'est réparé :

```python
try:
    registre.get_entry(2).payload["montant"] = 90
except TypeError as erreur:
    print(erreur)  # An audit entry cannot be modified.
```

Quant à la fin coupée, `checkpoint()` prépare ce qu'il faut confier au témoin, et `verify_chain` sait s'en
servir :

```python
from bankcore.infrastructure.audit.audit_log import AuditCheckpoint

hier = AuditCheckpoint(entry_count=4, head_hash="ce que le notaire a recopié")
print(registre.verify_chain().is_valid)                        # True
print(registre.verify_chain(hier).violations[0].violation_type)  # MISSING_ENTRIES
```

Enfin, la clé est devenue obligatoire. Il y en avait une par défaut, écrite dans le code, donc publiée
avec lui. Le sceau du roi, en vente à la boutique.

### Ce qu'il reste à améliorer

- **« Qui ? » reste souvent sans réponse.** `AuditLogger`, l'observateur du [jour 3](../jour-03/README.md),
  peut maintenant remplir ce journal, il suffit de le lui confier. Mais une opération
  lancée sans dire qui la demande y est notée `unknown`. Le [jour 27](../jour-27/README.md) s'en occupe.
- **L'argent part avant la preuve.** L'événement est publié une fois l'opération terminée. Si le disque est
  plein à cet instant, le virement est fait et rien n'est écrit.
- **Un fichier, un seul programme.** Le journal refuse d'écrire si quelqu'un d'autre a touché au fichier.
  C'est prudent, mais plusieurs serveurs auront chacun le leur.
- **Personne ne dépose encore le témoin** quelque part, chaque soir.

---

## Ce que coûte une preuve

- **Le journal ne fait que grandir.** Il faut l'archiver, et savoir vérifier une archive.
- **On écrit l'un après l'autre.** Chaque ligne attend l'empreinte de la précédente.
- **La clé devient précieuse.** Perdue, on ne peut plus rien vérifier. Volée, on ne peut plus rien croire.
- **Il faut vérifier vraiment**, régulièrement, et savoir qui prévenir. Une alarme que personne n'écoute
  ne protège pas mieux qu'un journal ordinaire.

Avant de construire un tel journal, demandez-vous :

> **Qui aurait intérêt à modifier cette ligne, et qu'est-ce qui le trahirait ?**

Si personne n'y a intérêt, un journal ordinaire suffit.

---

## À vous de jouer

Écrivez la classe `Temoin`. Sa méthode `noter(chaine)` retient le nombre de lignes et la dernière
empreinte. Sa méthode `confirme(chaine)` dit si le journal présenté **prolonge** bien celui qu'elle a vu.
Attention : depuis hier soir, le journal a le droit d'avoir grandi.

<details>
<summary>Voir une solution</summary>

```python
class Temoin:
    def __init__(self):
        self.nombre, self.derniere = 0, ""

    def noter(self, chaine):
        if not self.confirme(chaine):
            raise ValueError("ce journal ne prolonge pas celui d'hier")
        self.nombre = len(chaine)
        self.derniere = chaine[-1]["empreinte"] if chaine else ""

    def confirme(self, chaine):
        if not chaine_intacte(chaine) or len(chaine) < self.nombre:
            return False
        return self.nombre == 0 or chaine[self.nombre - 1]["empreinte"] == self.derniere


contenus = journal_neuf()
notaire = Temoin()
notaire.noter(enchainer(contenus))

print(notaire.confirme(enchainer(contenus)[:1]))  # False : la fin a disparu
print(notaire.confirme(enchainer(faux)))          # False : tout a été recalculé

contenus.append({"qui": "bob", "quoi": "dépôt", "compte": "A1", "montant": 20})
print(notaire.confirme(enchainer(contenus)))      # True : il a seulement grandi
```

On ne compare pas la **dernière** empreinte du journal, mais celle qui se trouve à la place notée hier.
C'est ce qui permet au journal de grandir.

Remarquez aussi que le notaire démasque le journal recalculé sans posséder la moindre clé. Il ne connaît
aucun secret. Il a simplement une bonne mémoire, et il n'habite pas chez vous.

</details>

Les tests du jour vérifient la chaîne, les signatures et les écritures simultanées :

```bash
PYTHONPATH=src python -m pytest tests/test_audit_log.py
```

---

## La suite

L'inspecteur rouvre son carnet. Vous pouvez enfin lui prouver que Bob a viré 9 000 €. Il hoche la tête,
puis pose la question que vous redoutiez : « Et pourquoi un guichetier avait-il le droit de le faire ? »
Rendez-vous au [jour 27](../jour-27/README.md).

[← Jour 25](../jour-25/README.md) · [Accueil](../../README.md)
