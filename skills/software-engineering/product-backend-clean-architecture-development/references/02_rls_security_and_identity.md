# RLS Security, Subquery Optimization & Identity Architecture

**Reference ID:** BE-REF-02  
**Target:** Supabase PostgreSQL 16+, GoTrue Auth v2, PostgREST 12  
**Parent Skill:** `product-backend-clean-architecture-development`

---

## 1. Row Level Security (RLS) Performance Engine

Row Level Security is PostgreSQL's row-level firewall. Because Supabase exposes the database directly via PostgREST, **RLS is your primary authorization gate**. An inefficient policy will cause severe sequential scan bottlenecks and CPU exhaustion under load.

### 1.1 The Naked Function Trap vs Scalar Subquery InitPlan

In naive Supabase code, RLS policies are frequently written as:

```sql
-- DANGEROUS ANTI-PATTERN: Evaluated per-row (O(N) sequential scan)
CREATE POLICY "user_isolation" ON transactions
  FOR ALL
  USING (user_id = auth.uid());
```

#### Why Naked `auth.uid()` Kills Database Performance
PostgreSQL's query planner treats `auth.uid()` as a volatile function expression. For a query scanning 100,000 transaction rows, `auth.uid()` is executed **100,000 times**, forcing full table sequential scans.

#### The 2026 Enterprise Solution: Scalar Subquery
Wrapping the function in a scalar subquery forces the PostgreSQL planner to compile an **`InitPlan`**:

```sql
-- PRODUCTION-GRADE PATTERN: Evaluated once as an InitPlan (O(1) index scan)
CREATE POLICY "transactions_user_isolation" ON transactions
  FOR ALL
  TO authenticated
  USING (user_id = (SELECT auth.uid()))
  WITH CHECK (user_id = (SELECT auth.uid()));
```

```
-- EXPLAIN ANALYZE Comparison
-- Naked auth.uid():
Seq Scan on transactions (cost=0.00..5420.00 rows=100)
  Filter: (user_id = auth.uid()) -> 100,000 function evaluations! (148 ms)

-- Scalar Subquery (SELECT auth.uid()):
InitPlan 1 (returns $0)
  -> Result (cost=0.00..0.01 rows=1) -> Evaluated ONCE at startup
Index Scan using idx_transactions_user_id on transactions (cost=0.42..8.45 rows=100)
  Index Cond: (user_id = $0) -> 0.82 ms (180x speedup!)
```

---

## 2. Mandatory Indexing & Role Targeting

### 2.1 B-Tree Indexing on All Tenant Keys
Every column filtered in an RLS `USING` or `WITH CHECK` clause **must** have a B-tree index. For queries involving sorting or filtering:

```sql
-- Primary tenant index for RLS lookup
CREATE INDEX idx_transactions_user_id ON public.transactions USING btree (user_id);

-- Composite index for chronological feeds (covering RLS + ORDER BY)
CREATE INDEX idx_transactions_user_date_created ON public.transactions USING btree (
  user_id,
  transaction_date DESC,
  created_at DESC
);

-- Partial index for active credit card allocations
CREATE INDEX idx_transactions_user_card ON public.transactions USING btree (user_id, card_id)
WHERE card_id IS NOT NULL;
```

### 2.2 Explicit Role Scoping (`TO authenticated`)
Specifying `TO authenticated` causes PostgreSQL to immediately reject unauthenticated requests before running RLS expressions, saving connection and CPU cycles:

```sql
CREATE POLICY "credit_cards_authenticated_isolation" ON public.credit_cards
  FOR ALL
  TO authenticated
  USING (user_id = (SELECT auth.uid()))
  WITH CHECK (user_id = (SELECT auth.uid()));
```

### 2.3 Breaking Infinite Recursion via `SECURITY DEFINER`
When an RLS policy references another table (e.g. shared household budgets), reciprocal queries cause infinite recursion. Solve this by isolating cross-table checks inside a `SECURITY DEFINER` function with an **empty** `search_path` and schema-qualified names (a non-empty path lets an object created in another schema shadow yours):

```sql
CREATE OR REPLACE FUNCTION public.is_household_member(p_household_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
SECURITY DEFINER
SET search_path = ''
STABLE
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.household_members
    WHERE household_id = p_household_id
      AND user_id = (SELECT auth.uid())
  );
$$;

CREATE POLICY "household_transactions_access" ON public.transactions
  FOR SELECT
  TO authenticated
  USING (
    user_id = (SELECT auth.uid())
    OR
    (household_id IS NOT NULL AND public.is_household_member(household_id))
  );
```

---

## 3. RBAC & Custom Access Token (Auth) Hook

Avoid joining a `subscriptions` or `roles` table inside every RLS check. In 2026, use the **Custom Access Token Hook** to inject user permissions directly into the JWT:

```sql
CREATE OR REPLACE FUNCTION public.custom_access_token_hook(event JSONB)
RETURNS JSONB
LANGUAGE plpgsql
STABLE
SET search_path = ''
AS $$
DECLARE
  claims JSONB;
  user_tier TEXT;
  user_role TEXT;
BEGIN
  SELECT subscription_tier, role INTO user_tier, user_role
  FROM public.profiles
  WHERE id = (event->>'user_id')::uuid;

  claims := event->'claims';
  claims := jsonb_set(claims, '{app_metadata, tier}', to_jsonb(COALESCE(user_tier, 'free')));
  claims := jsonb_set(claims, '{app_metadata, role}', to_jsonb(COALESCE(user_role, 'user')));

  event := jsonb_set(event, '{claims}', claims);
  RETURN event;
END;
$$;

GRANT EXECUTE ON FUNCTION public.custom_access_token_hook TO supabase_auth_admin;
REVOKE EXECUTE ON FUNCTION public.custom_access_token_hook FROM authenticated, anon, public;
```

With custom claims minted into the JWT, premium feature access is evaluated in **0.00 ms**:

```sql
CREATE POLICY "pro_features_access" ON public.advanced_analytics
  FOR SELECT
  TO authenticated
  USING (
    user_id = (SELECT auth.uid())
    AND (auth.jwt() -> 'app_metadata' ->> 'tier') IN ('pro', 'family_admin')
  );
```

---

## 4. Anonymous Onboarding to Permanent Identity Transition

### 4.1 Anonymous Session Initialization
Masrafo allows users to start logging expenses instantly as guests using Supabase Anonymous Authentication:

```typescript
// Client-side initialization
const { data, error } = await supabase.auth.signInAnonymously();
// User receives a valid JWT with a permanent UUID in auth.users
```

### 4.2 Seamless OAuth Linking (Preferred Zero-Migration Path)
When the user decides to create a permanent account, link their Google or Apple identity directly to the existing anonymous UUID:

```typescript
const { data, error } = await supabase.auth.linkIdentity({
  provider: 'google',
  options: { redirectTo: 'masrafo://auth/callback' }
});
// Preserves the existing user UUID! Zero table data migration required.
```

### 4.3 Deterministic Account Merging RPC (Fallback Path)
If the user logs into an existing distinct account, execute an atomic server-side merge procedure to transfer records and deactivate the anonymous guest.

> **Security (IDOR):** The merge RPC must **never** take the source user id from the client. A `SECURITY DEFINER` function that accepts `p_anonymous_user_id` and only checks that the caller is the target lets any signed-in user pass someone else's UUID and take over their records. The source account is proven with a **single-use merge token** minted by the guest session itself.

```sql
-- Single-use proof that the caller once controlled the guest session
CREATE TABLE public.account_merge_tokens (
  token_hash TEXT PRIMARY KEY, -- SHA-256 of the secret; the secret itself is never stored
  anonymous_user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  expires_at TIMESTAMPTZ NOT NULL DEFAULT (NOW() + INTERVAL '10 minutes'),
  consumed_at TIMESTAMPTZ NULL
);
-- No policies on purpose: reachable only through the two RPCs below.
ALTER TABLE public.account_merge_tokens ENABLE ROW LEVEL SECURITY;

-- Step 1: called WHILE STILL SIGNED IN AS THE GUEST, before signing in to the existing account
CREATE OR REPLACE FUNCTION public.rpc_create_account_merge_token()
RETURNS TEXT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_user_id UUID := (SELECT auth.uid());
  v_secret TEXT := encode(extensions.gen_random_bytes(32), 'hex');
BEGIN
  IF v_user_id IS NULL
     OR COALESCE(((SELECT auth.jwt()) ->> 'is_anonymous')::boolean, FALSE) IS NOT TRUE THEN
    RAISE EXCEPTION 'Only an anonymous session can mint a merge token' USING ERRCODE = '42501';
  END IF;

  INSERT INTO public.account_merge_tokens (token_hash, anonymous_user_id)
  VALUES (encode(extensions.digest(v_secret, 'sha256'), 'hex'), v_user_id);

  RETURN v_secret; -- the client keeps it in memory only and hands it to step 2
END;
$$;

-- Step 2: called AFTER signing in to the existing permanent account
CREATE OR REPLACE FUNCTION public.rpc_merge_anonymous_account(p_merge_token TEXT)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_target_user_id UUID := (SELECT auth.uid());
  v_anonymous_user_id UUID;
  v_transferred_cards INT;
  v_transferred_txs INT;
BEGIN
  -- Security 1: the caller is a signed-in, permanent (non-anonymous) account
  IF v_target_user_id IS NULL
     OR COALESCE(((SELECT auth.jwt()) ->> 'is_anonymous')::boolean, FALSE) THEN
    RAISE EXCEPTION 'Unauthorized account merge attempt' USING ERRCODE = '42501';
  END IF;

  -- Security 2: the source account comes from the single-use token, never from a client-supplied id
  UPDATE public.account_merge_tokens
  SET consumed_at = NOW()
  WHERE token_hash = encode(extensions.digest(p_merge_token, 'sha256'), 'hex')
    AND consumed_at IS NULL
    AND expires_at > NOW()
  RETURNING anonymous_user_id INTO v_anonymous_user_id;

  IF v_anonymous_user_id IS NULL THEN
    RAISE EXCEPTION 'Invalid, expired or already used merge token' USING ERRCODE = '42501';
  END IF;

  -- Security 3: the source must still be an anonymous account, so a permanent account can never be drained
  IF v_anonymous_user_id = v_target_user_id OR NOT EXISTS (
    SELECT 1 FROM auth.users WHERE id = v_anonymous_user_id AND is_anonymous IS TRUE
  ) THEN
    RAISE EXCEPTION 'Merge source is not an anonymous account' USING ERRCODE = '42501';
  END IF;

  -- 1. Transfer Credit Cards
  UPDATE public.credit_cards
  SET user_id = v_target_user_id, updated_at = NOW()
  WHERE user_id = v_anonymous_user_id;
  GET DIAGNOSTICS v_transferred_cards = ROW_COUNT;

  -- 2. Transfer Transactions
  UPDATE public.transactions
  SET user_id = v_target_user_id, updated_at = NOW()
  WHERE user_id = v_anonymous_user_id;
  GET DIAGNOSTICS v_transferred_txs = ROW_COUNT;

  -- 3. Deactivate Anonymous Profile
  UPDATE public.profiles
  SET is_active = FALSE, merged_into_user_id = v_target_user_id, updated_at = NOW()
  WHERE id = v_anonymous_user_id;

  RETURN jsonb_build_object(
    'status', 'success',
    'cards_transferred', v_transferred_cards,
    'transactions_transferred', v_transferred_txs
  );
END;
$$;

REVOKE EXECUTE ON FUNCTION public.rpc_create_account_merge_token() FROM PUBLIC, anon;
REVOKE EXECUTE ON FUNCTION public.rpc_merge_anonymous_account(TEXT) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.rpc_create_account_merge_token() TO authenticated;
GRANT EXECUTE ON FUNCTION public.rpc_merge_anonymous_account(TEXT) TO authenticated;
```

```typescript
// 1) Still the guest: mint the proof
const { data: mergeToken } = await supabase.rpc('rpc_create_account_merge_token');
// 2) Sign in to the existing account (the session now belongs to the permanent user)
await supabase.auth.signInWithIdToken({ provider: 'google', token: idToken });
// 3) Redeem. Keep mergeToken in memory only: never in storage, logs or a URL.
await supabase.rpc('rpc_merge_anonymous_account', { p_merge_token: mergeToken });
```
