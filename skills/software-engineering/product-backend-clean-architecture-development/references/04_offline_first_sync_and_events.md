# Offline-First Delta Sync, Queues & Event-Driven Architecture

**Reference ID:** BE-REF-04  
**Target:** Supabase PostgreSQL 16+, PowerSync, `pg_net`, `pgmq`, `pg_cron`  
**Parent Skill:** `product-backend-clean-architecture-development`

---

## 1. Offline-First Bi-Directional Synchronization

In mobile personal finance, network connectivity is intermittent. Users log transactions underground in transit or abroad without cellular data. Applications must write locally with zero latency, sync delta changes when online, and maintain mathematical consistency.

```
[Local Mutation in App]
           │
           ▼
[1. Local SQLite Write] ──► Immediate 60fps UI Update
           │
           ▼
[2. Local sync_outbox]  ──► Append mutation with Client UUID & Idempotency Key
           │
           ▼
     (Network Online?)
      ├── NO  ──► Wait for NetInfo connectivity trigger
      └── YES ──► POST /rpc/sync_push_v1 ──► Server Reconciles with clock_timestamp()
                     │
                     ▼
                  POST /rpc/sync_pull_v1 ◄── Server returns delta changes & tombstones
```

### 1.1 The Monotonic Server Clock Standard (Eliminating Phantom Cursors)

A fatal flaw in delta sync architectures is using PostgreSQL `now()`. In PostgreSQL, `now()` returns the start time of the transaction, freezing during execution. If Transaction A starts, Transaction B commits with a later `now()`, and Transaction A commits later, a client querying `WHERE updated_at > last_pulled` **will permanently skip Transaction A**!

#### The Enterprise Monotonic Trigger Pattern:
Use `clock_timestamp()` combined with a monotonic increment to guarantee strictly increasing timestamps across all transactions:

```sql
CREATE OR REPLACE FUNCTION public.fn_set_monotonic_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
  NEW.updated_at := GREATEST(
    clock_timestamp(),
    OLD.updated_at + INTERVAL '1 microsecond'
  );
  RETURN NEW;
END;
$$;

CREATE TRIGGER trg_transactions_monotonic_clock
BEFORE UPDATE ON public.transactions
FOR EACH ROW EXECUTE FUNCTION fn_set_monotonic_updated_at();
```

### 1.2 Tombstone Pattern for Soft Deletions
Hard deletions in PostgreSQL break sync engines because clients can never discover that a record was removed. Use generated tombstone flags:

```sql
ALTER TABLE public.transactions 
  ADD COLUMN deleted_at TIMESTAMPTZ NULL,
  ADD COLUMN is_deleted BOOLEAN GENERATED ALWAYS AS (deleted_at IS NOT NULL) STORED;

-- Delta sync index covering both updates and tombstones
CREATE INDEX idx_transactions_sync_delta 
ON public.transactions (user_id, updated_at ASC);
```

---

## 2. Event-Driven Messaging with Native Supabase Extensions

Modern Supabase architectures decouple expensive background tasks (push notifications, email delivery, FX rate updates) from user-facing transactions using native PostgreSQL extensions.

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        SUPABASE EVENT-DRIVEN CORE                       │
│                                                                         │
│   [SQL Mutation] ──► [pgmq: Send Queue Message] ──► [Deno Consumer]     │
│                            ▲                                            │
│   [pg_cron: Scheduled] ────┘                                            │
│   [pg_cron: Hourly FX] ───────────────────────────► [pg_net: Async HTTP]│
└─────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Non-Blocking Asynchronous HTTP via `pg_net`
Never make blocking HTTP calls inside a database transaction. Use `pg_net` to fire asynchronous requests:

```sql
-- Trigger external webhook without blocking the committing transaction
SELECT net.http_post(
  url := 'https://your-project.supabase.co/functions/v1/dispatch-push',
  body := jsonb_build_object('event', 'NEW_EXPENSE', 'user_id', NEW.user_id),
  headers := '{"Content-Type": "application/json"}'::jsonb
);
```

### 2.2 Native Message Queuing with `pgmq` (Supabase Queues)
`pgmq` provides durable message queues inside PostgreSQL with visibility timeouts and poison message handling:

```sql
-- 1. Initialize Queue
SELECT pgmq.create('masrafo_push_notifications');

-- 2. Producer: Enqueue message from PL/pgSQL
PERFORM pgmq.send(
  'masrafo_push_notifications',
  jsonb_build_object(
    'user_id', v_user_id,
    'title', 'Harcama Onayı',
    'body', format('%s harcamanız başarıyla kaydedildi.', p_title)
  )
);
```

#### Consumer Worker (Deno Edge Function):
```typescript
import { createClient } from 'npm:@supabase/supabase-js@2.49.1';

const supabase = createClient(Deno.env.get('SUPABASE_URL')!, Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!);

// Read batch of messages with 30-second visibility timeout
const { data: messages } = await supabase.rpc('pgmq_read', {
  queue_name: 'masrafo_push_notifications',
  vt: 30,
  qty: 10,
});

for (const msg of messages ?? []) {
  try {
    await sendExpoPushNotification(msg.message);
    await supabase.rpc('pgmq_delete', { queue_name: 'masrafo_push_notifications', msg_id: msg.msg_id });
  } catch (err) {
    console.error(`Failed to process message ${msg.msg_id}:`, err);
  }
}
```

### 2.3 Deterministic Scheduled Jobs with `pg_cron`

```sql
-- Daily 09:00 UTC - Credit Card Statement Cut-Off & Float Arbitrage Alert
SELECT cron.schedule(
  'masrafo_statement_due_alerts',
  '0 9 * * *',
  $$
  DO $cron_body$
  DECLARE
    v_card RECORD;
    v_today SMALLINT := EXTRACT(DAY FROM clock_timestamp());
  BEGIN
    FOR v_card IN
      SELECT user_id, card_name, grace_period_days
      FROM public.credit_cards
      WHERE statement_day = v_today AND deleted_at IS NULL
    LOOP
      PERFORM pgmq.send(
        'masrafo_push_notifications',
        jsonb_build_object(
          'type', 'STATEMENT_CUTOFF_ALERT',
          'user_id', v_card.user_id,
          'title', 'Hesap Kesim Günü Bildirimi',
          'body', format('%s kartınızın hesap kesimi bugün yapıldı. %s gün faizsiz nakit nemalanma fırsatından yararlanın.', v_card.card_name, v_card.grace_period_days)
        )
      );
    END LOOP;
  END;
  $cron_body$;
  $$
);

-- Weekly Sunday 03:00 UTC - Tombstone & Idempotency Vacuum
SELECT cron.schedule(
  'masrafo_weekly_vacuum_purge',
  '0 3 * * 0',
  $$
  DELETE FROM public.transactions WHERE deleted_at < clock_timestamp() - INTERVAL '90 days';
  DELETE FROM public.idempotency_keys WHERE expires_at < clock_timestamp();
  $$
);
```
