# ADR-005 — SQLite UUID (TEXT) vs INTEGER auto-increment pour les PKs

**Statut :** Accepté, précisé au jour 29  
**Date :** 2026-02-17 (J13)

## Décision
Les clés primaires de toutes les tables sont `TEXT` contenant des UUID,
générés par le Domaine Python, pas par SQLite.

## Raison
1. **Pas de fuite d'information** : `account_id=7` révèle qu'il y a ~7 comptes.
   Un UUID n'est pas devinable.
2. **Génération distribuée** : des UUID peuvent être générés par n'importe quel
   service sans coordination avec la BDD.
3. **Portabilité** : en migration vers PostgreSQL, les UUID restent valides.
4. **Le Domaine reste maître de son identité** : `AccountId.generate()` (J12)
   génère l'ID avant la persistence, pas après.

## Conséquences négatives
- Index légèrement moins performants qu'INTEGER sur SQLite
- Les UUID sont moins lisibles dans les logs

## Précision (jour 29) : le numéro entier

Pendant longtemps, le code n'a gardé que les huit premiers caractères de l'UUID. Il en contredisait
l'intérêt : à 77 000 comptes, il y avait une chance sur deux que deux d'entre eux partagent un numéro, et
le second écrasait le premier.

- `new_id()` (`bankcore/domain/identifiers.py`) est le seul endroit où l'on tire un numéro. Il en rend les
  32 caractères.
- Un compte **nouveau** s'enregistre avec `add()`, qui refuse un numéro déjà pris. `save()` sert à mettre à
  jour un compte existant.
- Les comptes ouverts auparavant gardent leur numéro court. Il reste valable.
- Les numéros de trace du monitoring restent courts : ils servent à lire un journal, et un doublon n'y
  abîme rien.

**Validation :** `tests/test_identifiers.py`.
