# RFC 9440 Idempotency & Zero-Downtime Migrations Guide

**Reference ID:** BE-REF-05  
**Target:** PostgreSQL 16+, Supabase CLI, Zero-Downtime DDL  
**Parent Skill:** `product-backend-clean-architecture-development`

---

## 1. RFC 9440 Idempotency Architecture

In mobile networks, packet loss occurs frequently during HTTP response transmission. If a user taps "Pay" and the network times out before receiving the 201 Created response, the mobile app automatically retries. Without strict idempotency, this results in **duplicate charges and double ledger debits**.

```
[Client Request: POST /transactions]
(Header: Idempotency-Key: <UUID>)
               │
               ▼
[PostgreSQL: public.idempotency_keys]
               │
               ├── Exists & COMMITTED? ──► Replay cached JSON response (No mutation)
               ├── Exists & IN_FLIGHT?  ──► Raise 40001 (Concurrent race rejected)
               └── New Key?
                    │
                    ▼
               1. Insert row with status = 'IN_FLIGHT' (Row Lock)
               2. Execute financial business logic (RPC / Ledger)
               3. Update row to status = 'COMMITTED' with response body
               4. Return result to client
```

### 1.1 Idempotency Key Schema
```sql
CREATE TYPE idempotency_status_enum AS ENUM ('IN_FLIGHT', 'COMMITTED', 'FAILED');

CREATE TABLE public.idempotency_keys (
  key UUID NOT NULL,
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  request_hash VARCHAR(64) NOT NULL, -- SHA-256 fingerprint of request body
  status idempotency_status_enum NOT NULL DEFAULT 'IN_FLIGHT',
  response_payload JSONB NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '24 hours'),
  PRIMARY KEY (user_id, key)
);

CREATE INDEX idx_idempotency_expiry ON public.idempotency_keys (expires_at);
```

### 1.2 Atomic Idempotent Transaction Execution (PL/pgSQL)
```sql
CREATE OR REPLACE FUNCTION public.fn_execute_idempotent_mutation(
  p_idempotency_key UUID,
  p_payload JSONB
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_user_id UUID := (SELECT auth.uid());
  v_hash VARCHAR(64);
  v_status idempotency_status_enum;
  v_cached JSONB;
  v_result JSONB;
BEGIN
  v_hash := encode(digest(p_payload::text, 'sha256'), 'hex');

  -- 1. Check existing key with pessimistic lock
  SELECT status, response_payload INTO v_status, v_cached
  FROM public.idempotency_keys
  WHERE user_id = v_user_id AND key = p_idempotency_key
  FOR UPDATE;

  IF FOUND THEN
    IF v_status = 'COMMITTED' THEN
      RETURN jsonb_build_object('status', 'REPLAYED', 'data', v_cached);
    ELSIF v_status = 'IN_FLIGHT' THEN
      RAISE EXCEPTION 'Concurrent request in flight for key %', p_idempotency_key USING ERRCODE = '40001';
    END IF;
  END IF;

  -- 2. Register IN_FLIGHT
  INSERT INTO public.idempotency_keys (key, user_id, request_hash, status)
  VALUES (p_idempotency_key, v_user_id, v_hash, 'IN_FLIGHT')
  ON CONFLICT (user_id, key) DO UPDATE SET status = 'IN_FLIGHT';

  -- 3. Execute core business logic
  v_result := jsonb_build_object('tx_id', gen_random_uuid(), 'processed_at', clock_timestamp());

  -- 4. Mark COMMITTED with response
  UPDATE public.idempotency_keys
  SET status = 'COMMITTED', response_payload = v_result
  WHERE user_id = v_user_id AND key = p_idempotency_key;

  RETURN jsonb_build_object('status', 'COMMITTED', 'data', v_result);
END;
$$;
```

---

## 2. Zero-Downtime Migration Governance (Expand & Contract)

Naive DDL statements (e.g. `ALTER TABLE ... ADD COLUMN ... NOT NULL`) acquire `AccessExclusiveLock`, blocking all reads and writes and causing application outages under traffic.

### 2.1 The 4-Step Non-Blocking Column Addition
```sql
-- STEP 1: Add column as NULLABLE (Instant metadata update, zero table lock)
ALTER TABLE public.transactions ADD COLUMN status TEXT DEFAULT 'cleared';

-- STEP 2: Asynchronous backfill in small batches (if default expression is dynamic)
-- UPDATE public.transactions SET status = 'cleared' WHERE status IS NULL;

-- STEP 3: Add CHECK constraint as NOT VALID (Instant, no scan lock)
ALTER TABLE public.transactions
  ADD CONSTRAINT chk_transactions_status_not_null
  CHECK (status IS NOT NULL) NOT VALID;

-- STEP 4: Validate constraint concurrently (Reads and writes continue uninterrupted)
ALTER TABLE public.transactions
  VALIDATE CONSTRAINT chk_transactions_status_not_null;
```

### 2.2 Zero-Lock Concurrent Indexing
Standard `CREATE INDEX` locks writes for the duration of the index build. Use `CONCURRENTLY` outside of a transaction block:

```sql
-- supabase:no-transaction
CREATE INDEX CONCURRENTLY idx_transactions_amount_currency
ON public.transactions (user_id, currency, amount);
```

### 2.3 Safe Column Renaming
Directly renaming a column breaks clients running the previous code version during deployment.
1. **Expand:** Add new column, sync writes to both columns via trigger.
2. **Backfill:** Copy existing values from old column to new column.
3. **Migrate Clients:** Update Edge Functions and Mobile code to read/write new column.
4. **Contract:** Drop trigger and remove old column.

---

## 3. Supabase CLI Migration Lifecycle

Every schema change must be version-controlled, automated, and tested:

```bash
# 1. Start local Dockerized Supabase stack
supabase start

# 2. Generate timestamped migration file
supabase migration new add_takasbank_float_ledger

# 3. Verify clean replay from scratch with seed fixtures
supabase db reset

# 4. Generate DDL diff against local modifications
supabase db diff -f add_takasbank_float_ledger

# 5. Push migrations safely to remote environment
supabase db push
```
