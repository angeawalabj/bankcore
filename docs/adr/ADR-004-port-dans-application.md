# ADR-004 — Port dans Application, Adapter dans Infrastructure

**Statut :** Accepté  
**Date :** 2026-02-16 (J12)

## Décision
`AccountRepositoryPort` est défini dans `bankcore/application/ports.py`,
**pas** dans `bankcore/infrastructure/`.

## Raison
La Clean Architecture exige que les dépendances pointent vers l'intérieur.
Si le Port était dans Infrastructure, Application dépendrait d'Infrastructure.
Le Port appartient à celui qui le **définit** (Application), pas à celui
qui l'**implémente** (Infrastructure).

## Conséquence
```
Application  → définit AccountRepositoryPort
Infrastructure → importe et implémente AccountRepositoryPort
```
`InMemoryAccountRepository` et `SQLiteAccountRepository` dépendent toutes
deux du Port défini dans Application — jamais l'inverse.

## Preuve
`test_infrastructure_imports_application_ports` vérifie programmatiquement
que la direction de dépendance est correcte.
