# ADR-003 — Protocol (duck typing) vs ABC pour le DIP

**Statut :** Accepté  
**Date :** 2026-02-12 (J10)

## Décision
Utiliser `typing.Protocol` pour les interfaces injectées (`ConfigProtocol`,
`AlertProtocol`) plutôt que des ABC.

## Raison
`ConfigManager` et `AlertSystem` existaient avant le DIP (J10).
Les forcer à hériter d'une nouvelle ABC aurait cassé tous les tests existants.
`Protocol` permet le duck typing structurel : toute classe avec les bonnes
méthodes satisfait le protocole, sans déclaration explicite.

## Conséquence
`FakeConfig` et `SpyAlertSystem` satisfont `ConfigProtocol`/`AlertProtocol`
sans héritage → injection dans les tests sans patching global.

## Alternative rejetée
ABC avec `ABCMeta` → nécessitait de modifier `ConfigManager` et `AlertSystem`,
cassant 200+ tests existants.
