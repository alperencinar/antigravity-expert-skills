# ACID Transactions, PL/pgSQL RPC & Financial Ledger Architecture

**Reference ID:** BE-REF-03  
**Target:** Supabase PostgreSQL 16+, PL/pgSQL Engines, Double-Entry Ledgers  
**Parent Skill:** `product-backend-clean-architecture-development`

---

## 1. ACID Transaction Boundaries & Race Condition Elimination

Financial applications cannot tolerate eventually consistent mutations or client-side orchestration across multiple database tables. 

### 1.1 The Fatal Client-Side Orchestration Anti-Pattern

```typescript
// FATAL ANTI-PATTERN: Client-side orchestration across multiple HTTP calls
const { data: card } = await supabase.from('credit_cards').select('current_balance').eq('id', cardId).single();
const newBalance = card.current_balance + amount;

await supabase.from('transactions').insert({ user_id, amount, card_id: cardId });
// Network drop here results in lost card balance update!
await supabase.from('credit_cards').update({ current_balance: newBalance }).eq('id', cardId);
```

**Why this fails:**
1. **Lost Updates:** Two simultaneous expenses read the same initial balance, overwriting each other.
2. **Partial Commits:** A network disconnect between the `insert` and `update` leaves orphaned transactions.
3. **Bypassed Invariants:** The client can be spoofed or manipulated to exceed card credit limits.

### 1.2 The Production Standard: Atomic PL/pgSQL RPC with Pessimistic Locking

Every financial operation spanning multiple tables must execute within an atomic stored procedure using `SELECT ... FOR UPDATE`:

```sql
CREATE OR REPLACE FUNCTION public.rpc_record_transaction(
  p_idempotency_key UUID,
  p_title TEXT,
  p_amount NUMERIC(18, 4),
  p_currency TEXT,
  p_category TEXT,
  p_card_id UUID DEFAULT NULL,
  p_transaction_date TIMESTAMPTZ DEFAULT NOW()
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = '' -- empty path: every object below is schema-qualified
AS $$
DECLARE
  v_user_id UUID := (SELECT auth.uid());
  v_tx_id UUID;
  v_cached_response JSONB;
  v_card_balance NUMERIC(18, 4);
  v_card_limit NUMERIC(18, 4);
  v_calculated_yield NUMERIC(18, 4) := 0.0000;
  v_days_to_due INT;
BEGIN
  -- 1. Security Check
  IF v_user_id IS NULL THEN
    RAISE EXCEPTION 'Unauthenticated invocation' USING ERRCODE = '42501';
  END IF;

  -- 2. Idempotency Check
  SELECT response_payload INTO v_cached_response
  FROM public.idempotency_keys
  WHERE key = p_idempotency_key AND user_id = v_user_id;

  IF FOUND THEN
    RETURN v_cached_response;
  END IF;

  -- 3. Pessimistic Row Lock on Card
  IF p_card_id IS NOT NULL THEN
    SELECT current_balance, total_limit, due_day
    INTO v_card_balance, v_card_limit, v_days_to_due
    FROM public.credit_cards
    WHERE id = p_card_id AND user_id = v_user_id
    FOR UPDATE; -- Locks the card row until transaction commits

    IF NOT FOUND THEN
      RAISE EXCEPTION 'Card not found or unauthorized' USING ERRCODE = 'P0002';
    END IF;

    -- Financial Invariant Validation
    IF (v_card_balance + p_amount) > v_card_limit THEN
      RAISE EXCEPTION 'Transaction exceeds card limit' USING ERRCODE = '23514';
    END IF;

    -- Masrafo Signature: Float Arbitrage Yield Calculation (45% Annual Takasbank PPF)
    v_calculated_yield := ROUND((p_amount * (0.45 / 365.0) * GREATEST(v_days_to_due, 1)), 4);
  END IF;

  -- 4. Atomic Insert Transaction
  INSERT INTO public.transactions (
    user_id, title, amount, currency, category, card_id, nemalanma_yield, transaction_date
  ) VALUES (
    v_user_id, p_title, p_amount, p_currency, p_category, p_card_id, v_calculated_yield, p_transaction_date
  ) RETURNING id INTO v_tx_id;

  -- 5. Atomic Update Card Balance
  IF p_card_id IS NOT NULL THEN
    UPDATE public.credit_cards
    SET current_balance = current_balance + p_amount, updated_at = NOW()
    WHERE id = p_card_id;
  END IF;

  -- 6. Build Result Payload
  v_cached_response := jsonb_build_object(
    'status', 'success',
    'transaction_id', v_tx_id,
    'amount', p_amount,
    'nemalanma_yield', v_calculated_yield,
    'new_card_balance', COALESCE(v_card_balance + p_amount, 0.0000)
  );

  -- 7. Persist Idempotency Record
  INSERT INTO public.idempotency_keys (key, user_id, response_payload, created_at)
  VALUES (p_idempotency_key, v_user_id, v_cached_response, NOW());

  RETURN v_cached_response;
END;
$$;
```

---

## 2. Double-Entry Immutable Ledger Architecture

In mission-critical fintech, balances are never stored as mutable numbers; they are derived from an immutable double-entry ledger enforced by deferred constraint triggers.

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        DOUBLE-ENTRY LEDGER MODEL                        │
│                                                                         │
│   [journal_entries] ────── 1:N ──────► [journal_postings]               │
│   - id                                 - id                             │
│   - user_id                            - entry_id                       │
│   - description                        - account_id                     │
│   - posted_at                          - amount (positive / negative)   │
│                                                                         │
│   CONSTRAINT: Sum(amount) across all postings in an entry MUST = 0      │
└─────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Database Schema
```sql
CREATE TYPE account_type_enum AS ENUM ('ASSET', 'LIABILITY', 'EQUITY', 'REVENUE', 'EXPENSE');

CREATE TABLE public.ledger_accounts (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  account_name TEXT NOT NULL,
  account_type account_type_enum NOT NULL,
  currency TEXT NOT NULL DEFAULT 'TRY',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE public.journal_entries (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  description TEXT NOT NULL,
  posted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE public.journal_postings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  entry_id UUID NOT NULL REFERENCES public.journal_entries(id) ON DELETE CASCADE,
  account_id UUID NOT NULL REFERENCES public.ledger_accounts(id),
  amount NUMERIC(18, 4) NOT NULL, -- Positive for Debit, Negative for Credit
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### 2.2 Mathematical Zero-Sum Deferred Constraint Trigger
The trigger guarantees that debits and credits balance to exactly zero before any transaction is allowed to commit:

```sql
CREATE OR REPLACE FUNCTION public.fn_enforce_zero_sum_ledger()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
  v_balance NUMERIC(18, 4);
BEGIN
  SELECT COALESCE(SUM(amount), 0.0000) INTO v_balance
  FROM public.journal_postings
  WHERE entry_id = NEW.entry_id;

  IF v_balance != 0.0000 THEN
    RAISE EXCEPTION 'Double-entry invariant violated: journal entry % does not sum to zero (net: %)',
      NEW.entry_id, v_balance USING ERRCODE = '23514';
  END IF;

  RETURN NEW;
END;
$$;

CREATE CONSTRAINT TRIGGER trg_verify_journal_entry_balance
AFTER INSERT OR UPDATE ON public.journal_postings
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION fn_enforce_zero_sum_ledger();
```

---

## 3. Strict Money & Invariant Typing

### Why IEEE 754 Floats are Strictly Forbidden
```javascript
// Floating point disaster in JavaScript / IEEE 754:
0.1 + 0.2 === 0.30000000000000004 // TRUE
// In financial ledgers, fractional pennies accumulate into real money discrepancies.
```

### The Rules of Financial Storage:
1. **PostgreSQL Column Types:** Always use `NUMERIC(18, 4)`. The 4 decimal places provide sub-cent accuracy for daily compound yields and currency conversions.
2. **Alternative Minor Units:** Storing integers representing minor units (e.g. `amount_minor BIGINT` in kuruş/cents) is approved for fast indexing.
3. **Application Domain:** Use the immutable `Money` value object. Never perform arithmetic on raw JS numbers.
