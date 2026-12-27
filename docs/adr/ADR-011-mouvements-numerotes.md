# ADR-011 — Numéroter chaque mouvement d'argent

**Statut :** Accepté  
**Jour :** 23

## Contexte

Le service des virements demandait au service des comptes : « mets le solde à 900 € ». Quand la réponse se
perdait, il ne savait pas si l'argent avait bougé. Répéter la demande pouvait effacer un dépôt arrivé
entre-temps.

## Décision

On demande un **mouvement**, jamais un solde : `POST /accounts/{id}/movements`, avec un montant et un
`operation_id`. Le service des comptes applique chaque numéro une seule fois. `POST /accounts/{id}/reversals`
annule un mouvement par son numéro, même si l'on ignore s'il a eu lieu.

## Conséquences

### Positives
- Une demande restée sans réponse peut être répétée sans danger.
- Deux mouvements simultanés ne s'effacent plus.

### Négatives
- Il faut conserver les numéros déjà vus.
- La route `PATCH /accounts/{id}/balance` disparaît. Ses clients doivent changer.

### Alternative rejetée
Relire le solde avant de répéter : un autre mouvement a pu passer entre les deux.

## À revoir si

La liste des numéros devient trop grande. Il faudra décider combien de temps les garder.

## Validation

`tests/test_movements.py`.
