# ADR-009 — Event Sourcing : interest_rate non persisté comme événement

**Statut :** Résolu  
**Date :** 2026-03-01 (J21) — résolu 2026-09-17

## Contexte
`AccountAggregate.apply_interest()` nécessite `self._interest_rate > 0`.
Lors de la reconstruction depuis les événements (`from_events()`),
`_interest_rate` n'était pas restauré car `AccountOpened` ne le contient pas.

## Décision court terme (toujours en place)

`_apply(AccountOpened)` restaure un taux par défaut selon `account_type` :

```python
if event.account_type == "savings":
    self._interest_rate = 0.025
```

Ce fallback reste légitime pour le cas courant (un compte jamais reconfiguré) —
il correspond au taux par défaut déjà déclaré dans `ConfigProfile("savings", ...,
interest_rate=0.025)` (J07). Ce n'était pas le bug ; le bug était qu'il n'y
avait *aucun* mécanisme pour un taux différent du défaut.

## Dette technique (résolue)
`set_interest_rate(rate)` mutait `self._interest_rate` directement, sans
produire d'événement. Un taux promotionnel configuré à l'ouverture
(`OpenAccountCommand(interest_rate=0.04)`) était donc perdu dès le premier
rechargement de l'agrégat — remplacé silencieusement par le défaut 0.025.
Reproduit et confirmé avant correction : ouvrir un compte savings avec
`interest_rate=0.04`, recharger via `from_events()` → `interest_rate` valait
0.025, pas 0.04.

## Résolution

`InterestRateSet` existe maintenant dans `domain_events.py` et
`set_interest_rate()` l'enregistre via `_record()` au lieu de muter l'état
directement :

```python
@dataclass(frozen=True)
class InterestRateSet(DomainEvent):
    new_rate: float = 0.0
```

`_apply(InterestRateSet)` met à jour `_interest_rate` ; comme
`AccountOpened` est toujours le premier événement du flux, l'ordre de
replay garantit qu'un `InterestRateSet` ultérieur écrase correctement le
défaut de type. Testé par `TestInterestRateReconstruction` dans
`test_event_sourcing.py` (taux personnalisé, changement de taux en cours
de vie du compte, et non-régression du fallback par défaut).
