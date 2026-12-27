# ADR-012 — Un seul étage réessaie

**Statut :** Accepté  
**Jour :** 25

## Contexte

Les virements réessayaient trois fois. Le client réseau, placé dessous, réessayait quatre fois. Avec
l'annulation, un seul retrait produisait 24 appels vers un service déjà en panne.

## Décision

L'étage le plus proche du réseau insiste, et le signale dans sa réponse (`X-Attempts`). Les étages du dessus
lisent ce signal et s'abstiennent. Ne se répète que ce qui peut l'être : une lecture, une suppression, ou
une opération numérotée ([ADR-011](ADR-011-mouvements-numerotes.md)).

## Conséquences

### Positives
- Huit appels au plus par retrait, annulation comprise.
- Aucun compte n'est ouvert deux fois à cause d'une réponse perdue.

### Négatives
- Un étage doit connaître le comportement de celui du dessous.
- Une demande sans numéro échoue au premier incident : à l'utilisateur de recommencer.

### Alternative rejetée
Ne réessayer qu'au sommet : chaque essai referait tout le chemin, y compris ce qui avait déjà réussi.

## À revoir si

Un troisième service s'ajoute à la chaîne : le signal ne traverse qu'un appel réseau à la fois.

## Validation

`tests/test_bulkhead_retry.py`, dans `TestWithTheOtherProtections`.
