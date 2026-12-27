# ADR-006 — Orchestration vs Choreography pour la Saga (J23)

**Statut :** Accepté  
**Date :** 2026-03-03 (J23)

## Décision
Implémenter le Saga Pattern avec **orchestration** (SagaOrchestrator centralisé)
plutôt qu'avec **choreography** (chaque service réagit aux événements).

## Raison

**Choreography :**
```
DebitSource → publie TransferDebited
                     → ConvertCurrency écoute, publie CurrencyConverted
                                              → CreditDestination écoute...
```
Avantage : découplé. Inconvénient : le flux est invisible dans le code.
En cas de bug, il faut analyser les logs de tous les services.

**Orchestration :**
```python
saga.add_step(DebitSourceStep)
saga.add_step(ConvertCurrencyStep)
saga.add_step(CreditDestinationStep)
result = saga.execute(context)
```
Le flux complet est lisible en un coup d'œil.
La compensation est explicite et testable en isolation.

## Conséquence
`SagaOrchestrator` est un point de défaillance unique. En production,
il doit être persistent (état de la saga survit aux redémarrages).
BankCore J23 est in-memory — à compléter avec `EventSourcedSagaOrchestrator` (J21+J23).
