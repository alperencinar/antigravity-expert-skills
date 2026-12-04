# Idempotency-Key & Zero-Downtime Migrations Guide

**Reference ID:** BE-REF-05  
**Target:** PostgreSQL 16+, Supabase CLI, Zero-Downtime DDL  
**Parent Skill:** `product-backend-clean-architecture-development`

---

## 1. Idempotency-Key Architecture (IETF Draft)

> **Standard note:** The `Idempotency-Key` HTTP header is defined by the IETF Internet-Draft `draft-ietf-httpapi-idempotency-key-header` ("The Idempotency-Key HTTP Header Field"). It is **not** an RFC yet; RFC 9440 is the unrelated *Client-Cert HTTP Header Field*. Per the draft: missing key → `400`, same key with a different payload → `422`, concurrent request with the same key → `409`.

In mobile networks, packet loss occurs frequently during HTTP response transmission. If a user taps "Pay" and the network times out before receiving the 201 Created response, the mobile app automatically retries. Without strict idempotency, this results in **duplicate charges and double ledger debits**.

```
[Client Request: POST /transactions]
(Header: Idempotency-Key: <UUID>)
               │
               ▼
[PostgreSQL: public.idempotency_keys]
               │
               ├── Exists, other payload hash? ──► Reject 22023 → HTTP 422 (key reused)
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
CREATE TYPE public.idempotency_status_enum AS ENUM ('IN_FLIGHT', 'COMMITTED', 'FAILED');

CREATE TABLE public.idempotency_keys (
  key UUID NOT NULL,
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  request_hash VARCHAR(64) NOT NULL, -- SHA-256 fingerprint of request body
  status public.idempotency_status_enum NOT NULL DEFAULT 'IN_FLIGHT',
  response_payload JSONB NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '24 hours'),
  PRIMARY KEY (user_id, key)
);

CREATE INDEX idx_idempotency_expiry ON public.idempotency_keys (expires_at);

-- No policies on purpose: only the SECURITY DEFINER RPCs below read or write this table.
ALTER TABLE public.idempotency_keys ENABLE ROW LEVEL SECURITY;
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
SET search_path = '' -- empty path: every object below is schema-qualified
AS $$
DECLARE
  v_user_id UUID := (SELECT auth.uid());
  v_hash VARCHAR(64);
  v_existing_hash VARCHAR(64);
  v_status public.idempotency_status_enum;
  v_cached JSONB;
  v_result JSONB;
BEGIN
  IF v_user_id IS NULL THEN
    RAISE EXCEPTION 'Unauthenticated invocation' USING ERRCODE = '42501';
  END IF;

  -- pgcrypto lives in the "extensions" schema on Supabase
  v_hash := encode(extensions.digest(p_payload::text, 'sha256'), 'hex');

  -- 1. Claim the key. A concurrent request with the same key blocks here until this transaction ends.
  INSERT INTO public.idempotency_keys (key, user_id, request_hash, status)
  VALUES (p_idempotency_key, v_user_id, v_hash, 'IN_FLIGHT')
  ON CONFLICT (user_id, key) DO NOTHING;

  IF NOT FOUND THEN
    -- 2. The key already exists: never re-execute. Compare the fingerprint, then replay or reject.
    --    (Do NOT use ON CONFLICT ... DO UPDATE here: it would let the duplicate run the mutation again.)
    SELECT status, response_payload, request_hash INTO v_status, v_cached, v_existing_hash
    FROM public.idempotency_keys
    WHERE user_id = v_user_id AND key = p_idempotency_key
    FOR UPDATE;

    IF v_existing_hash <> v_hash THEN
      RAISE EXCEPTION 'Idempotency key % was reused with a different payload', p_idempotency_key
        USING ERRCODE = '22023'; -- controller maps to HTTP 422
    ELSIF v_status = 'COMMITTED' THEN
      RETURN jsonb_build_object('status', 'REPLAYED', 'data', v_cached);
    END IF;

    RAISE EXCEPTION 'Request still in flight for key %', p_idempotency_key
      USING ERRCODE = '40001'; -- controller maps to HTTP 409
  END IF;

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
