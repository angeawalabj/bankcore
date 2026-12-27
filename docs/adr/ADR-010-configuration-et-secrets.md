# ADR-010 — Séparation ConfigManager / SecretsProvider

**Statut :** Accepté  
**Date :** 2026-03-06 (J28)

## Décision
`ConfigManager` (J01) gère les **paramètres non-sensibles**.
`SecretsProvider` (J28) gère les **valeurs sensibles**.

La ligne de démarcation :
- ConfigManager : `limits.max_transfer_amount`, `environment`, `database.url`
- SecretsProvider : clé HMAC, mot de passe BDD, JWT signing key

## Raison
Les valeurs de ConfigManager peuvent apparaître dans les logs sans risque.
Les valeurs de SecretsProvider ne doivent **jamais** apparaître dans les logs,
les traces, ou les crashdumps.

Séparer les deux permet d'appliquer des politiques différentes :
- ConfigManager : modifiable à chaud, versionnable dans git
- SecretsProvider : rotation possible, audit d'accès, HSM en production

## Conséquence
```python
# Non-sensible → ConfigManager
max_transfer = config.get("limits.max_transfer_amount")

# Sensible → SecretsProvider
keys      = secrets.get_versions(SecretKeys.AUDIT_HMAC_KEY)
audit_log = ImmutableAuditLog(secret_key=keys)
```

Le code de production ne mélange jamais les deux sources.

Une adresse de base de données qui contiendrait un mot de passe est un secret, et change donc de camp.
