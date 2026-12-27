# Jour 28 — La clé sous le paillasson

*Sujet du jour : la gestion des secrets.*

## « Et cette clé-là, elle est écrite où ? »

Votre registre est scellé. Votre personnel a des badges. La banque est un coffre, et vous en êtes assez
fier.

L'inspecteur, déjà sur le pas de la porte, vous demande où se trouve la clé du sceau. Vous ouvrez le
projet, vous cherchez, et vous la trouvez sans peine :

```python
CLE_DU_SCEAU = "sesame-2026"
```

Au milieu du code. Le stagiaire l'a sur son portable. Elle est dans chaque sauvegarde, dans chaque image
Docker. Et comme ce dépôt est public, elle est aussi sur Internet.

Vous avez posé une porte blindée, et laissé la clé sous le paillasson.

---

## Le premier réflexe : l'effacer

On supprime la ligne, on enregistre, et l'on respire. Essayez, dans un dossier vide :

```bash
git init -q .
echo 'CLE = "sesame-2026"' > config.py
git add . && git commit -qm "configuration"

echo 'CLE = ""' > config.py
git commit -qam "retirer la clé"

git log -p | grep sesame
# -CLE = "sesame-2026"
# +CLE = "sesame-2026"
```

La clé a disparu du fichier, pas de l'histoire. Git n'oublie rien, c'est même pour cela qu'on l'aime.
Des programmes parcourent les dépôts publics jour et nuit, à la recherche de ce genre de lignes.

> **Un secret publié n'est plus un secret.** On ne le cache pas, on le **remplace**. D'abord fabriquer une
> nouvelle clé et désactiver l'ancienne, ensuite seulement faire le ménage.

---

## La sortir du code

Le code dit **de quoi** il a besoin. La machine qui l'exécute fournit la valeur. Le moyen le plus simple
est une variable d'environnement :

```python
import os

cle = os.environ.get("CLE_DU_SCEAU", "cle-par-defaut")
print(cle)  # cle-par-defaut
```

La clé n'est plus dans Git. Mais relisez la seconde moitié de la ligne. Le jour où quelqu'un oublie la
variable en production, tout démarre normalement. Les sceaux sont posés avec `cle-par-defaut`, que le
monde entier peut lire. Aucune erreur, aucune alerte.

Une valeur par défaut convient à une couleur, ou à un délai. **Un secret n'en a jamais.** Mieux vaut une
banque qui n'ouvre pas ce matin qu'une banque ouverte à tous :

```python
class SecretManquant(Exception):
    pass


def lire_secret(nom):
    valeur = os.environ.get(nom, "").strip()
    if not valeur:
        raise SecretManquant(f"la variable {nom} est absente ou vide")
    return valeur


try:
    lire_secret("CLE_DU_SCEAU")
except SecretManquant as erreur:
    print(erreur)  # la variable CLE_DU_SCEAU est absente ou vide
```

Le message donne le **nom** du secret, jamais sa valeur.

### Et la clé elle-même ?

« sesame-2026 » se devine. Une clé ne s'invente pas, elle se tire au hasard :

```python
import secrets

cle = secrets.token_hex(32)
print(len(cle))  # 64
```

Employez bien `secrets`, et non `random`. Le second convient pour lancer un dé dans un jeu, mais la suite
de ses tirages peut se prédire.

---

## Où la ranger ?

| L'endroit | Cela convient… | Qui peut la lire ? |
|---|---|---|
| Le code | Jamais | Tous ceux qui ont le dépôt, pour toujours |
| Un fichier `.env` ignoré par Git | Sur votre poste | Qui utilise votre ordinateur |
| Une variable d'environnement | Pour un petit serveur | L'administrateur, par exemple avec `docker inspect` |
| Un fichier monté dans le conteneur (`/run/secrets`) | En production | Le programme, et l'administrateur |
| Un coffre (Vault, ou celui de votre hébergeur) | À plusieurs, en production | Ceux que le coffre autorise, et il **note** chaque lecture |

Descendez d'une ligne quand vous avez une raison de le faire. Un coffre pour un projet du dimanche, c'est
un serrurier pour une boîte à chaussures.

Vous aurez remarqué que le problème ne disparaît jamais tout à fait. Il faut bien une clé pour ouvrir le
coffre. On réduit le nombre de paillassons, jusqu'à n'en garder qu'un, bien surveillé.

---

## Les secrets sont bavards

La clé est bien rangée. Un développeur, un vendredi soir, cherche une panne :

```python
from dataclasses import dataclass


@dataclass
class Reglages:
    port: int
    cle: str


print(Reglages(port=8001, cle="7f3a9c"))  # Reglages(port=8001, cle='7f3a9c')
```

La voilà dans le journal technique, qui est copié, archivé, et lu par une dizaine de personnes. Personne
n'a été négligent : on a affiché un objet. Apprenons donc au secret à se taire :

```python
class Secret:
    def __init__(self, valeur):
        self._valeur = valeur

    def reveler(self):
        return self._valeur

    def __repr__(self):
        return "Secret(***)"


print(Reglages(port=8001, cle=Secret("7f3a9c")))  # Reglages(port=8001, cle=Secret(***))
```

Il faut maintenant écrire `reveler()` pour lire la valeur. On ne l'écrit pas par distraction, et le mot se
retrouve d'une simple recherche dans le code.

---

## Changer la serrure sans fermer la banque

Une clé se change. Parce qu'elle a fui, parce que quelqu'un est parti, ou simplement parce qu'elle a servi
longtemps. C'est la **rotation**.

Mais votre registre contient trois ans de sceaux posés avec l'ancienne. Remplacez la clé, et ces trois
années paraissent falsifiées :

```python
import hashlib
import hmac


def sceau(texte, cle):
    return hmac.new(cle.encode(), texte.encode(), hashlib.sha256).hexdigest()


vieille_page = ("virement de 9000 €", sceau("virement de 9000 €", "cle-2023"))

texte, marque = vieille_page
print(hmac.compare_digest(sceau(texte, "cle-2026"), marque))  # False
```

La solution est celle du serrurier : numéroter les clés. Chaque sceau dit **avec laquelle** il a été posé.
On signe avec la dernière, on vérifie avec celle de l'époque :

```python
cles = {1: "cle-2023", 2: "cle-2026"}


def signer(texte):
    numero = max(cles)
    return texte, numero, sceau(texte, cles[numero])


def verifier(texte, numero, marque):
    return numero in cles and hmac.compare_digest(sceau(texte, cles[numero]), marque)


ancienne = ("virement de 9000 €", 1, sceau("virement de 9000 €", cles[1]))
nouvelle = signer("dépôt de 50 €")

print(verifier(*ancienne), verifier(*nouvelle), nouvelle[1])  # True True 2
```

L'ancienne clé ne sert plus qu'à **relire**. Attention, si elle a été volée, même cela devient douteux :
le voleur peut fabriquer de fausses pages d'autrefois. Il faut alors le témoin du
[jour 26](../jour-26/README.md), qui se souvient de ce que le registre contenait avant le vol.

---

## Dans BankCore

[secrets_provider.py](../../src/bankcore/infrastructure/secrets/secrets_provider.py) définit une petite
interface, `SecretsProvider`. Le reste du code demande un secret par son nom, sans savoir d'où il vient.
C'est l'inversion de dépendance du [jour 10](../jour-10/README.md) :

```python
from bankcore.infrastructure.secrets.secrets_provider import (
    EnvSecretsProvider, InMemorySecretsProvider, RotatingSecretsProvider, SecretKeys, SecretNotFoundError,
)

os.environ["BANKCORE_AUDIT_HMAC_KEY"] = "7f3a9c"
print(EnvSecretsProvider().get(SecretKeys.AUDIT_HMAC_KEY))  # 7f3a9c

try:
    InMemorySecretsProvider().get(SecretKeys.AUDIT_HMAC_KEY)
except SecretNotFoundError as erreur:
    print(erreur)  # Secret 'bankcore.audit.hmac_key' not found in InMemorySecretsProvider.
```

- `EnvSecretsProvider` lit les variables d'environnement.
- `InMemorySecretsProvider` sert aux tests. Il note quels secrets ont été demandés, sans leur valeur.
- `RotatingSecretsProvider` garde les versions successives d'une clé :

```python
cles_du_sceau = RotatingSecretsProvider()
cles_du_sceau.add_version(SecretKeys.AUDIT_HMAC_KEY, "cle-2023")
cles_du_sceau.add_version(SecretKeys.AUDIT_HMAC_KEY, "cle-2026")

print(cles_du_sceau.get(SecretKeys.AUDIT_HMAC_KEY))             # cle-2026
print(cles_du_sceau.get_version(SecretKeys.AUDIT_HMAC_KEY, 1))  # cle-2023
```

`SecretKeys` rassemble les noms. Une faute de frappe dans un texte passe inaperçue jusqu'au jour où l'on
cherche le secret. Une faute dans `SecretKeys.AUDIT_HMAC_KEY` arrête le programme sur la bonne ligne.

### Notre propre paillasson

En écrivant cette page, nous avons cherché les clés de BankCore, comme l'inspecteur. Nous en avons trouvé.

Au jour 26, le registre d'audit avait perdu sa clé par défaut. Il en restait une juste à côté, dans la fabrique
qui le construit. Elle s'appelait même `bankcore-default-dev-key-not-for-production`. Un nom très clair, que
personne n'aurait lu, puisque rien ne le signalait. Maintenant, sans clé, pas de registre :

```python
from bankcore.infrastructure.secrets.secrets_provider import SecretsAwareMixin

try:
    SecretsAwareMixin().create_audit_log(InMemorySecretsProvider())
except SecretNotFoundError:
    print("la banque n'ouvre pas")  # la banque n'ouvre pas
```

La rotation, elle, s'arrêtait à mi-chemin. Les clés avaient des versions, mais le registre n'en acceptait
qu'une, et tout le passé devenait suspect. Désormais, chaque ligne porte le numéro de sa clé :

```python
registre = SecretsAwareMixin().create_audit_log(cles_du_sceau)
print(registre.append("VIREMENT", "E1", "A1", {"montant": 50}).key_version)  # 2
print(registre.verify_chain().is_valid)  # True
```

Et une clé remplacée ne signe plus rien. Si une ligne signée avec la clé n° 1 apparaît **après** une ligne
signée avec la n° 2, la vérification le signale : quelqu'un a gardé un double.

Un mot de passe traînait aussi dans [docker-compose.yml](../../docker/docker-compose.yml), celui de
RabbitMQ. Le service n'est là qu'à titre d'exemple, mais les exemples sont faits pour être copiés. Il se
fournit maintenant dans un fichier `.env`, à partir du modèle
[.env.example](../../docker/.env.example). L'ancien reste visible dans l'historique de ce dépôt, comme
promis au début de cette page.

Enfin, `FileSecretsProvider` lit les fichiers de `/run/secrets`, et `FirstFoundSecretsProvider` essaie
plusieurs sources dans l'ordre. C'est l'exercice ci-dessous, en plus complet.

### Ce qu'il reste à améliorer

- **Les conteneurs n'utilisent pas encore ces fournisseurs.** Ils n'ont pas de secret aujourd'hui. Ils en
  auront un dès que le registre d'audit y sera branché.
- **Redis n'a pas de mot de passe**, et son port est ouvert. Il est là pour l'exemple, et n'est pas lancé
  par la commande du README.
- **Changer de clé demande un redémarrage.** Le registre lit ses clés une seule fois, à l'ouverture.

---

## Ce que coûtent les secrets

- **Démarrer devient plus difficile.** Le nouveau venu clone le projet, et rien ne marche. Donnez-lui un
  fichier `.env.example`, avec les noms et sans les valeurs.
- **Un secret perdu l'est vraiment.** Sans la clé du sceau, le registre devient invérifiable. Il faut une
  copie, donc un second endroit à protéger.
- **Une rotation qu'on ne répète jamais échoue le jour où elle est urgente.** Faites-la une fois par an,
  par un après-midi calme.

Avant d'écrire une valeur dans un fichier, demandez-vous :

> **Si ce fichier était affiché demain sur la vitrine de la banque, que faudrait-il changer ?**

Si la réponse est « rien », ce n'est pas un secret : sa place est dans la configuration du
[jour 1](../jour-01/README.md).

---

## À vous de jouer

Docker dépose les secrets dans des fichiers, un par secret. Écrivez `lire_secret_partout(nom, dossier)`.
Elle cherche d'abord un fichier de ce nom, puis une variable d'environnement, et refuse les valeurs vides.
Un piège vous attend : la plupart des éditeurs ajoutent un retour à la ligne à la fin des fichiers.

<details>
<summary>Voir une solution</summary>

```python
import tempfile
from pathlib import Path


def lire_secret_partout(nom, dossier="/run/secrets"):
    fichier = Path(dossier) / nom
    if fichier.is_file():
        valeur = fichier.read_text().strip()
        if not valeur:
            raise SecretManquant(f"le fichier {fichier} est vide")
        return valeur
    return lire_secret(nom)


dossier = Path(tempfile.mkdtemp())
(dossier / "CLE_DU_SCEAU").write_text("cle-du-fichier\n")
os.environ["CLE_DU_SCEAU"] = "cle-de-la-variable"

print(repr(lire_secret_partout("CLE_DU_SCEAU", dossier)))  # 'cle-du-fichier'
print(lire_secret_partout("CLE_DU_SCEAU", "/nulle/part"))  # cle-de-la-variable
```

Sans le `strip()`, la clé contiendrait un caractère invisible de plus. Tous les sceaux seraient refusés,
et vous passeriez la soirée à comparer deux clés identiques à l'œil nu.

Pourquoi un fichier **vide** est-il une erreur, au lieu de passer à la variable ? Parce que quelqu'un a
voulu mettre un secret là. Continuer avec un autre cacherait son erreur.

</details>

Les tests du jour vérifient les fournisseurs, la rotation et les secrets qui se taisent :

```bash
PYTHONPATH=src python -m pytest tests/test_secrets.py
```

---

## La suite

L'inspecteur est parti, satisfait. Le lundi suivant, une nouvelle développeuse rejoint l'équipe. Elle lit
le code pendant deux jours, puis lève la main : « Pourquoi SQLite ? Pourquoi pas de RabbitMQ ? Qui a
décidé cela, et pour quelle raison ? » Autour de la table, chacun regarde ses chaussures. Rendez-vous au
[jour 29](../jour-29/README.md).

[← Jour 27](../jour-27/README.md) · [Accueil](../../README.md)
