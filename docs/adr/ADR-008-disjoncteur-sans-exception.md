# ADR-008 — CircuitBreakerClient catch-all vs re-raise

**Statut :** Accepté  
**Date :** 2026-03-04 (J24)

## Décision
`CircuitBreakerClient._call()` capture **toutes les exceptions** du service
et retourne `ServiceResponse(503, ...)` au lieu de les propager.

## Raison
`TransactionMicroservice` dépend de `ServiceClient` et s'attend à toujours
recevoir un `ServiceResponse` — jamais une exception.
Si `AccountService` plante avec `RuntimeError("Network error")`,
`TransactionMicroservice` ne doit pas planter par ricochet.

```python
# Avant fix : RuntimeError propagée → TransactionService crash
# Après fix : RuntimeError → ServiceResponse(503) → TransactionService continue
```

## Conséquence
Le Circuit Breaker garantit l'isolation des pannes. `TransactionService` reçoit
toujours un objet exploitable, même en cas de panne complète d'AccountService.
