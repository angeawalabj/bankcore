# Les décisions d'architecture de BankCore

Le code dit ce que le programme fait. Ces pages disent **pourquoi**, et ce qui a été écarté. Le
[jour 29](../jour-29/README.md) explique la méthode.

| ADR | Décision | Jour | Statut |
|---|---|---|---|
| [001](ADR-001-stdlib-only.md) | Python, et rien d'autre | J01 | Accepté |
| [002](ADR-002-backward-compatibility.md) | Ne pas casser les jours précédents | J01 | Accepté, assoupli au J29 |
| [003](ADR-003-protocol-vs-abc.md) | `Protocol` plutôt que classe abstraite | J10 | Accepté |
| [004](ADR-004-port-dans-application.md) | L'interface du dépôt appartient à l'application | J12 | Accepté |
| [005](ADR-005-identifiants-uuid.md) | Des UUID entiers comme identifiants | J13 | Accepté, précisé au J29 |
| [006](ADR-006-saga-orchestration.md) | Un orchestrateur pour la saga | J23 | Accepté |
| [007](ADR-007-idempotence-par-instance.md) | Reconnaître un consommateur par instance, pas par nom | J18 | Accepté |
| [008](ADR-008-disjoncteur-sans-exception.md) | Le disjoncteur répond, il ne lève pas d'exception | J24 | Accepté |
| [009](ADR-009-taux-dans-les-evenements.md) | Le taux d'intérêt est un événement | J21 | Résolu (ancienne dette) |
| [010](ADR-010-configuration-et-secrets.md) | Configuration d'un côté, secrets de l'autre | J28 | Accepté |
| [011](ADR-011-mouvements-numerotes.md) | Numéroter chaque mouvement d'argent | J23 | Accepté |
| [012](ADR-012-un-seul-etage-insiste.md) | Un seul étage réessaie | J25 | Accepté |

## Ajouter une décision

Copiez ce modèle dans `ADR-NNN-titre-court.md`, puis ajoutez une ligne au tableau.

```text
# ADR-NNN — Titre

**Statut :** Proposé | Accepté | Remplacé par ADR-NNN
**Jour :** NN

## Contexte         Quelle situation demandait un choix ?
## Décision         Qu'avons-nous choisi ?
## Conséquences     Ce que l'on gagne, et ce que cela coûte.
## À revoir si      Qu'est-ce qui rendrait ce choix mauvais ?
## Validation       Comment sait-on que le code la respecte ?
```

On n'efface pas une décision abandonnée. On change son statut, et l'on écrit la suivante.
`tests/test_decisions.py` vérifie que chaque page figure au sommaire et porte un statut.
