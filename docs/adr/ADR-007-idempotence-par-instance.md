# ADR-007 — id(consumer) vs consumer.name pour l'idempotency du MessageBus

**Statut :** Accepté (après correction de bug)  
**Date :** 2026-02-24 (J18)

## Décision
La clé d'idempotency du MessageBus est `f"{message_id}:{id(consumer)}"`,
**pas** `f"{message_id}:{consumer.name}"`.

## Raison (bug trouvé en tests)
```python
c1 = RecordingConsumer()  # name = "RecordingConsumer"
c2 = RecordingConsumer()  # name = "RecordingConsumer"

# Avec consumer.name :
key_c1 = f"{msg_id}:RecordingConsumer"  # ← COLLISION
key_c2 = f"{msg_id}:RecordingConsumer"  # ← MÊME CLÉ

# c2 voit la clé déjà dans processed_ids → skip → bug silencieux
```

```python
# Avec id(consumer) :
key_c1 = f"{msg_id}:{id(c1)}"  # ← unique par instance
key_c2 = f"{msg_id}:{id(c2)}"  # ← différent
```

## Conséquence
L'idempotency est garantie par paire (message, instance_consommateur).
Le même message peut être traité par deux instances différentes du même
type de consumer — comportement correct pour les consumers parallèles.
