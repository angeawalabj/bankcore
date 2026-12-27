# Jour 19 — « Chez moi, ça marche »

*Sujet du jour : les conteneurs, avec Docker.*

## Le premier matin de votre collègue

Une nouvelle collègue rejoint BankCore. Vous lui envoyez le code, elle le lance, et rien ne
démarre. Sa version de Python est trop ancienne. Elle l'installe. Il manque un dossier. Elle le
crée. Le port 8001 est déjà pris par un autre logiciel. À midi, elle n'a toujours pas vu un seul
virement.

Vous passez la tête derrière son écran et vous prononcez la phrase la plus célèbre du métier :
« C'est bizarre, chez moi, ça marche. »

Vous avez raison. Mais ce n'est pas votre ordinateur que l'on va installer à la banque.

---

## Le premier réflexe : écrire une notice

On rédige donc un document : installez telle version de Python, créez tel dossier, définissez
telle variable, lancez telle commande. C'est utile, et cela tient quelques semaines. Puis
quelqu'un ajoute une étape chez lui et oublie de la noter.

Le problème d'une notice, c'est que personne ne l'exécute. Rien ne vous prévient quand elle
devient fausse.

Python propose un pas de plus, l'environnement virtuel (`venv`). Il isole les bibliothèques d'un
projet, et **il suffit si** toute l'équipe a déjà le même Python et le même système. Il ne
transporte en effet ni l'un ni l'autre :

| Ce dont le programme a besoin | Notice | `venv` | Conteneur |
|---|---|---|---|
| Les bibliothèques Python | à la main | ✅ | ✅ |
| La bonne version de Python | à la main | ❌ | ✅ |
| Les outils du système, les dossiers | à la main | ❌ | ✅ |
| La commande de démarrage | à la main | ❌ | ✅ |

---

## Livrer la cuisine avec le plat

Plutôt que d'envoyer la recette en espérant que chacun ait les mêmes ingrédients, on va livrer
le plat déjà préparé, dans sa boîte.

Prenons le distributeur de tickets à l'entrée de l'agence. Il tient dans un fichier,
`guichet.py`, et il note le dernier numéro dans un carnet :

```python
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

CARNET = Path("data/dernier_ticket.txt")


class Guichet(BaseHTTPRequestHandler):
    def do_GET(self):
        numero = int(CARNET.read_text()) + 1 if CARNET.exists() else 1
        CARNET.parent.mkdir(exist_ok=True)
        CARNET.write_text(str(numero))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(f"Vous avez le ticket {numero}\n".encode())


print("Le guichet est ouvert")
HTTPServer(("0.0.0.0", 8000), Guichet).serve_forever()
```

À côté, un fichier nommé `Dockerfile` remplace la notice. Cette fois, une machine l'exécute :

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY guichet.py .
CMD ["python", "guichet.py"]
```

On part d'un système où Python 3.12 est installé, on se place dans `/app`, on y copie le
programme, et on indique comment le démarrer.

```bash
docker build -t guichet .
docker run -d --name guichet -p 127.0.0.1:8000:8000 guichet
curl localhost:8000   # Vous avez le ticket 1
curl localhost:8000   # Vous avez le ticket 2
```

Votre collègue n'a pas besoin de Python. Il lui faut Docker, et ces deux premières lignes.

### Trois mots à ne pas mélanger

| Mot | Ce que c'est | Si vous connaissez les classes |
|---|---|---|
| **Dockerfile** | La recette, un fichier texte | Le code source |
| **Image** | La boîte fermée, que l'on ne modifie plus | La classe |
| **Conteneur** | Une boîte ouverte, en train de servir | Un objet |

D'une même image, on peut lancer dix conteneurs, comme on crée dix comptes à partir d'une classe.

Et une machine virtuelle ? Elle embarque un système d'exploitation entier. Un conteneur partage
le noyau de la machine qui l'accueille : il démarre donc en quelques instants, mais il en est
moins isolé.

---

## Quatre surprises derrière le comptoir

### 1. Le carnet disparaît

Votre guichet a distribué deux tickets. Vous le remplacez par une version plus récente :

```bash
docker rm -f guichet
docker run -d --name guichet -p 127.0.0.1:8000:8000 guichet
curl localhost:8000   # Vous avez le ticket 1
```

Le compteur est revenu à un. Ce qu'un conteneur écrit vit et meurt avec lui. Pour des tickets,
c'est gênant. Pour des comptes bancaires, imaginez l'ambiance au guichet.

Un **volume** est un dossier que Docker garde en dehors du conteneur :

```bash
docker rm -f guichet
docker run -d --name guichet -p 127.0.0.1:8000:8000 -v tickets:/app/data guichet
curl localhost:8000   # Vous avez le ticket 1

docker rm -f guichet
docker run -d --name guichet -p 127.0.0.1:8000:8000 -v tickets:/app/data guichet
curl localhost:8000   # Vous avez le ticket 2
```

Le guichet est neuf, le carnet est le même. Retenez la règle : **un conteneur se jette, un volume
se garde.**

### 2. Le journal est vide

Notre programme affiche « Le guichet est ouvert ». Pourtant, `docker logs guichet` ne montre pas
cette ligne. Quand il n'écrit pas dans un terminal, Python met ses `print` de côté et les envoie
par paquets. Une ligne dans le Dockerfile suffit à le rendre bavard :

```dockerfile
ENV PYTHONUNBUFFERED=1
```

### 3. Le guichet ne veut pas fermer

Tapez `docker stop guichet`. La commande met plus de dix secondes. Docker demande poliment au
programme de s'arrêter, avec un signal appelé `SIGTERM`. Notre programme ne répond pas. Au bout
de dix secondes, Docker le débranche.

Un virement en cours serait coupé net. Il faut donc apprendre au programme à entendre la
demande :

```python
import signal
import sys


def fermer(signal_recu, contexte):
    print("On finit et on ferme")
    sys.exit(0)


signal.signal(signal.SIGTERM, fermer)
```

Avec ces lignes, le guichet se ferme tout de suite, et de lui-même.

### 4. `localhost` a changé de sens

Dans un conteneur, `localhost` désigne le conteneur lui-même, et non votre ordinateur ni le
conteneur voisin. C'est aussi pourquoi notre guichet écoute sur `0.0.0.0`, c'est-à-dire « tout le
monde » : sur `127.0.0.1`, il ne parlerait qu'à lui-même.

Mais alors, comment deux conteneurs se trouvent-ils ?

---

## Ouvrir toute l'agence d'un coup

Une banque compte plusieurs pièces. **Docker Compose** les décrit dans un seul fichier,
`compose.yaml` :

```yaml
services:
  guichet:
    build: .
    volumes:
      - tickets:/app/data
    healthcheck:
      test: ["CMD", "python", "-c", "import socket; socket.create_connection(('localhost', 8000))"]
      interval: 2s

  client:
    image: python:3.12-slim
    command: python -c "import urllib.request as web; print(web.urlopen('http://guichet:8000').read().decode())"
    depends_on:
      guichet:
        condition: service_healthy

volumes:
  tickets:
```

```bash
docker compose up -d --build
docker compose logs client   # Vous avez le ticket 1
docker compose down          # ferme tout, garde le volume
```

Regardez l'adresse utilisée par le client : `http://guichet:8000`. **Le nom du service sert
d'adresse.** C'est l'annuaire du [jour 16](../jour-16/README.md), tenu cette fois par Docker.

### Démarré ne veut pas dire prêt

À neuf heures moins cinq, l'employé est arrivé, mais son guichet est encore fermé. Un programme
aussi met un moment à s'installer. Sans précaution, le client frapperait trop tôt.

Le `healthcheck` pose régulièrement la question « êtes-vous ouvert ? », et
`condition: service_healthy` fait attendre le client jusqu'au premier oui.

---

## Une boîte bien rangée

Voici le Dockerfile du guichet après ces découvertes :

```dockerfile
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
RUN useradd guichetier && mkdir data && chown guichetier data
COPY guichet.py .
USER guichetier
CMD ["python", "guichet.py"]
```

Deux détails comptent plus qu'ils n'en ont l'air.

- **`USER guichetier`.** Par défaut, un conteneur travaille en `root`, l'administrateur du
  système. Si un pirate entre par le guichet, autant qu'il n'y trouve pas toutes les clés.
- **L'ordre des lignes.** Docker garde le résultat de chaque étape et ne refait que ce qui suit la
  première qui a changé. Le code change dix fois par jour : on le copie donc le plus tard
  possible.

Et ce qui varie d'un endroit à l'autre, comme l'adresse de la base ou la limite d'un virement ? On
ne l'enferme pas dans l'image. On le donne au démarrage, par des variables d'environnement. La
`ConfigManager` du [jour 1](../jour-01/README.md) sait déjà les lire.

Pour savoir où ranger une chose, demandez-vous :

> **Si je jette ce conteneur maintenant, qu'est-ce que je perds ?**

Le programme est dans l'image. Les données vont dans un volume. Les réglages arrivent de
l'extérieur. Si la réponse n'est pas « rien », quelque chose est mal rangé.

---

## Dans BankCore

Le dossier [docker](../../docker) contient une image pour chaque service du jour 16, et un
[docker-compose.yml](../../docker/docker-compose.yml) qui les réunit. Entre les deux, le téléphone
est devenu réel : [server.py](../../docker/transaction-service/server.py) remplace l'appel de
fonction par une vraie requête HTTP. Le service des virements, lui, n'a pas changé d'une ligne.

Redis et RabbitMQ figurent aussi dans le fichier, pour montrer leur place. BankCore ne leur parle
pas encore.

### Quarante tests verts, et rien ne marchait

Ces fichiers Docker avaient leurs tests, une quarantaine, tous verts. Ils ouvraient les scripts et
vérifiaient que certains mots y figuraient. Puis quelqu'un a lancé les conteneurs pour la première
fois.

- Le service des virements ne démarrait **jamais**. Son script demandait aux comptes « êtes-vous
  prêts ? », et prenait chaque oui pour un non. L'exercice ci-dessous vous dira pourquoi.
- La sonde de santé contenait une erreur de syntaxe : un conteneur en pleine forme était déclaré
  malade.
- Le programme entendait bien `SIGTERM`, mais le script qui l'avait lancé partait sans l'attendre,
  et Docker coupait tout.
- Le volume restait vide : les comptes vivaient en mémoire, et un redémarrage effaçait la banque.

Relire une notice, même avec un programme, ce n'est pas l'exécuter. De nouveaux
[tests](../../tests/test_docker_services.py) lancent donc les vrais scripts et les vrais serveurs,
ouvrent un compte, arrêtent le service et vérifient que l'argent est toujours là au retour.

Pour l'arrêt, un seul mot a suffi : `exec python server.py`. Le script ne lance plus Python à côté de
lui, il lui cède sa place, et Python reçoit le signal directement.

Le volume a réservé une dernière surprise. Une fois les comptes rangés dans SQLite, la liste des
comptes **fermés** était, elle, restée en mémoire. Chaque redémarrage les aurait rouverts. Quand vous
déplacez des données, cherchez toujours celles qui dorment à côté.

### Ce qu'il reste à améliorer

- **L'historique des virements reste en mémoire.** Les comptes survivent à un redémarrage, la liste
  des opérations tenue par le service des virements, non.
- **Un mot de passe traîne dans le fichier Compose**, celui de RabbitMQ. Le
  [jour 28](../jour-28/README.md) lui trouvera un meilleur endroit.

---

## Ce que coûte un conteneur

- **Un outil de plus à apprendre**, avec ses réseaux, ses volumes et ses propres pannes.
- **De l'espace.** L'image de base dépasse ici cent mégaoctets, pour un programme de vingt lignes.
- **De l'entretien.** Une image est figée : les failles de sécurité de son système aussi. Il faut
  la reconstruire régulièrement, même si votre code n'a pas bougé.

Pour un script que vous êtes seul à lancer, un `venv` et trois lignes d'explication suffisent.

---

## À vous de jouer

Voici, en plus court, la question que le service des virements posait avant de démarrer. Un code de
sortie `0` veut dire « tout va bien », et `1` « réessayez » :

```python
import subprocess
import sys

question = """
import sys
try:
    # ... ici, le service des comptes a bien répondu ...
    sys.exit(0)
except:
    sys.exit(1)
"""

print(subprocess.run([sys.executable, "-c", question]).returncode)  # 1
```

Tout s'est bien passé, et le script répond `1`. Pourquoi ? Corrigez-le.

<details>
<summary>Voir une solution</summary>

`sys.exit(0)` n'arrête pas directement le programme : il lève une exception, `SystemExit`. Et un
`except:` sans rien derrière attrape **toutes** les exceptions, y compris celle-là. La bonne
nouvelle est interceptée, puis transformée en mauvaise.

```python
question = """
import sys
try:
    pass  # ... ici, le service des comptes a bien répondu ...
except Exception:
    sys.exit(1)
"""

print(subprocess.run([sys.executable, "-c", question]).returncode)  # 0
```

Un programme qui se termine normalement répond déjà `0`. Et `except Exception` laisse passer
`SystemExit`, ainsi que le `Ctrl+C` de l'utilisateur. Gardez cette habitude partout : nommez ce que
vous attrapez.

</details>

Les premiers tests relisent les fichiers Docker, les seconds lancent les services. Aucun n'a besoin
de Docker :

```bash
PYTHONPATH=src python -m pytest tests/test_docker_config.py tests/test_docker_services.py
```

---

## La suite

La banque tourne maintenant dans plusieurs boîtes fermées. Un matin, un virement met deux secondes
au lieu d'une fraction. Dans quelle boîte faut-il regarder ? Au [jour 20](../jour-20/README.md), on
leur pose des fenêtres.

[← Jour 18](../jour-18/README.md) · [Accueil](../../README.md)
