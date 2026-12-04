---
name: product-backend-clean-architecture-development
description: Use clean architecture, domain-driven design (DDD), and modern Supabase/PostgreSQL patterns to build modular, high-performance, and mathematically deterministic backend systems. Enforces strict layering, subquery RLS optimization, atomic PL/pgSQL RPC transactions, offline-first monotonic sync, pgmq event-driven messaging, and Idempotency-Key header idempotency (IETF draft-ietf-httpapi-idempotency-key-header).
category: development
triggers:
  - develop backend feature
  - write supabase edge function
  - create postgres rls policy
  - implement clean backend architecture
  - write plpgsql rpc transaction
  - setup offline sync protocol
  - configure pgmq or pg_net event queue
user-invocable: true
---

# product-backend-clean-architecture-development

## Purpose & Architectural Mission
To guide the creation, refactoring, and maintenance of clean, modular, scalable, and mathematically deterministic backend architectures using **Supabase**, **PostgreSQL 16+**, and **Deno Edge Functions (Hono v4)**. 

This skill enforces strict Clean Architecture and Domain-Driven Design (DDD) principles, eliminating the traditional pitfalls of Backend-as-a-Service (BaaS) platforms: leaky PostgREST builder abstractions, untestable SQL-embedded business logic, cold-start latency spikes, race conditions in multi-table financial operations, and $O(N)$ sequential scan vulnerabilities in Row Level Security (RLS).

---

## Applicability & Precedence

*   **Host project rules win.** When the project's own instructions (`CLAUDE.md`, `AGENTS.md`, rule files, lint config) define limits, stack or folder layout, follow them over this skill and report the conflict instead of silently choosing.
*   **Reference stack, not a mandate.** Hono v4, Drizzle ORM, PowerSync and `pgmq` are the reference implementation. Do not add any of them to a project that has not adopted them without asking first.
*   **RPC-first profile** (static export, SPA, Capacitor or mobile client that calls PostgREST RPC plus a few Edge Functions, with no long-lived API server): laws 2, 3, 4, 6 and 7 apply as written; law 3 is satisfied by PL/pgSQL `rpc_*` functions alone; laws 1 and 5 apply only to the Edge Functions that actually exist.
*   **SQL security baseline for every example in this skill:** `SECURITY DEFINER` functions use `SET search_path = ''` with fully schema-qualified object names; every table in an exposed schema has RLS enabled; and a function never trusts a client-supplied user id — identity comes from `auth.uid()` or a server-issued single-use token.

---

## 🚫 CRITICAL ARCHITECTURAL CONSTRAINTS (STRICT & MANDATORY)

Every backend component, edge function, database schema, and migration must strictly adhere to these seven non-negotiable architectural laws:

### 1. The 150-Line Rule & File Modularity (No Monoliths)
*   **The 150-Line Limit:** No file in `supabase/functions/` (routers, use-cases, entities, repositories, or middlewares) or migration script may exceed **150 lines of code**.
*   **Single Responsibility Boundaries:**
    *   **HTTP Routers (`routes/`):** $\le 120$ lines. Handles route registration, auth extraction, and status mapping only.
    *   **Application Use-Cases (`use-cases/`):** $\le 120$ lines. Orchestrates single business transaction flow only.
    *   **Domain Entities & Engines (`domain/`):** $\le 100$ lines. Pure TypeScript business invariants and calculation formulas.
    *   **Repository Adapters (`repositories/`):** $\le 140$ lines. Data mapping and persistence execution only.
*   **Anti-Pattern:** Monolithic Edge Functions (e.g., an 800-line script handling multiple routes, inline SQL queries, and financial math) and multi-megabyte "god migrations" are strictly forbidden.

### 2. Anti-Leakage Rule (PostgREST Isolation & Repository Pattern)
*   **Zero BaaS Leakage into Domain:** Business entities and use-cases must **never** import `@supabase/supabase-js` or use chained PostgREST builder syntax (`.from().select().eq()`).
*   **Ports & Adapters (Dependency Inversion):** Application use-cases interact exclusively with Domain Repository Interfaces (Ports). Concrete persistence using the Supabase client or Drizzle ORM is isolated inside Infrastructure Adapters (`infrastructure/repositories/`).
*   **Error Abstraction:** Raw database errors (e.g., PostgREST `PGRST116`, PostgreSQL `23505`) must be caught and translated into typed Domain Exceptions before reaching application code.

### 3. ACID Transaction Boundary Rule (No Client Orchestration)
*   **Database-Level Atomicity:** Multi-table mutations (e.g., recording a transaction, deducting card limits, and accruing float yield) must **never** be orchestrated via sequential client-side HTTP calls.
*   **Atomic Execution:** All multi-table or balance-modifying operations must execute either:
    1. Inside a PostgreSQL **PL/pgSQL stored procedure (`rpc_*`)** using pessimistic row locks (`SELECT ... FOR UPDATE`), or
    2. Within an atomic Drizzle ORM transaction via the **Supavisor Transaction Pooler (Port 6543)**.
*   **Zero Toleration for Race Conditions:** Read-modify-write patterns on client devices are strictly banned for financial state.

### 4. RLS Performance & Scalar Subquery Optimization
*   **The Naked `auth.uid()` Ban:** Writing RLS policies as `USING (user_id = auth.uid())` is strictly forbidden because it forces PostgreSQL to re-evaluate the volatile function for every scanned row ($O(N)$ sequential scan).
*   **Scalar Subquery InitPlan:** All RLS policies must wrap the authentication call in a scalar subquery: `USING (user_id = (SELECT auth.uid()))`. This forces PostgreSQL to compile an `InitPlan`, executing the function once per query ($O(1)$) and enabling index scans.
*   **Mandatory B-Tree Indexes:** Every tenant column referenced in an RLS policy (`user_id`, `household_id`) must have a supporting B-tree index.
*   **Role Targeting & Recursion Prevention:** Policies must target specific roles (`TO authenticated`) and break recursive cross-table checks using `SECURITY DEFINER` helper functions.

### 5. No Business Logic in Presentation (Edge Controllers)
*   **Edge Functions as Thin Controllers:** Edge Functions powered by Hono v4 act strictly as API Gateways and HTTP controllers.
*   **Controller Responsibilities:** Extract bearer JWT, validate request payloads using Zod schemas (`@hono/zod-validator`), delegate execution to Application Use-Cases, and format responses into RFC 7807 Problem Details.
*   **No Direct SQL/Formulas:** No tax calculations, float yield algorithms, or direct database mutations may live inside route handlers.

### 6. Strict Money & Invariant Typing (No Floats)
*   **Zero IEEE 754 Floating-Point:** Using JavaScript `number` or PostgreSQL `FLOAT`/`DOUBLE PRECISION` for currency or monetary balances is strictly banned due to precision loss.
*   **PostgreSQL Persistence:** Use `NUMERIC(18, 4)` for high-precision financial balances or integer columns (`amount_minor` / `cents` / `kuruş`).
*   **Domain Value Object:** All monetary operations must pass through an immutable `Money` Value Object enforcing minor-unit integer arithmetic and ISO 4217 currency matching.

### 7. `Idempotency-Key` on All Mutations (IETF Draft)
*   **Standard:** The `Idempotency-Key` header is specified by the IETF Internet-Draft `draft-ietf-httpapi-idempotency-key-header`; it is not an RFC yet (RFC 9440 is the unrelated `Client-Cert` header). A missing key returns `400`, a key reused with a different payload returns `422`, a concurrent duplicate returns `409`.
*   **Network Partition Resilience:** Every state-mutating HTTP endpoint (`POST`, `PUT`, `PATCH`) and RPC function must accept a mandatory `Idempotency-Key` UUID header.
*   **State Machine:** Keys must be tracked via an atomic state machine (`IN_FLIGHT` $\rightarrow$ `COMMITTED` / `FAILED`) in PostgreSQL. Duplicate requests with the same key must return the cached response without re-executing mutations.

---

## Core Pillars of Clean Backend Architecture

```
┌─────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                   CLEAN BACKEND ARCHITECTURE                                    │
│                                                                                                 │
│   ┌─────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │                                   PRESENTATION LAYER                                    │   │
│   │   - Hono v4 Edge API Gateway (Deno Runtime, Deno.serve)                                 │   │
│   │   - PostgREST Direct Read-Model Gateway (Strict RLS Cached Queries)                     │   │
│   │   - Database Webhook Dispatchers (pg_net, Supabase Webhooks)                            │   │
│   │   - RFC 7807 Problem Details Error Formatting                                           │   │
│   └─────────────────────────────────────────────────────────────────────────────────────────┘   │
│                                                │                                                │
│                                                ▼                                                │
│   ┌─────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │                              APPLICATION / USE-CASE LAYER                               │   │
│   │   - CQRS Command Handlers (RecordTransaction, SettleStatement)                          │   │
│   │   - CQRS Query Handlers (GetSafeToSpendRunway, GetCashflowForecast)                     │   │
│   │   - Zod Input/Output DTO Validation Schemas                                             │   │
│   │   - Repository Interfaces (Ports) & Unit of Work Contracts                              │   │
│   └─────────────────────────────────────────────────────────────────────────────────────────┘   │
│                                                │                                                │
│                                                ▼                                                │
│   ┌─────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │                               CORE DOMAIN LAYER (Pure TS)                               │   │
│   │   - Domain Entities (Transaction, CreditCard, FiscalCycle)                              │   │
│   │   - Value Objects (Money, Currency, GracePeriodDays, InterestRate)                      │   │
│   │   - Domain Financial Engines (FloatArbitrageEngine, SafeToSpendEngine)                  │   │
│   │   - Zero External Dependencies (No Supabase, No SQL, No Deno HTTP)                      │   │
│   └─────────────────────────────────────────────────────────────────────────────────────────┘   │
│                                                ▲                                                │
│                                                │ implements ports                               │
│   ┌─────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │                                  INFRASTRUCTURE LAYER                                   │   │
│   │   - Supabase Client Repositories (PostgREST Adapters, Error Translators)                │   │
│   │   - Supavisor Direct Client (postgres.js / Drizzle on Port 6543)                         │   │
│   │   - External Banking & FX Gateways (TCMB, Open Banking APIs)                            │   │
│   │   - Push Notification Dispatchers (Expo Push API, Resend)                               │   │
│   └─────────────────────────────────────────────────────────────────────────────────────────┘   │
│                                                │                                                │
│                                                ▼                                                │
│   ┌─────────────────────────────────────────────────────────────────────────────────────────┐   │
│   │                                POSTGRESQL 16+ CORE ENGINE                               │   │
│   │   - Subquery InitPlan RLS Policies (Index Scans, Zero Sequential Scans)                 │   │
│   │   - PL/pgSQL Atomic RPC Stored Procedures (Pessimistic Row Locking)                     │   │
│   │   - Immutable Double-Entry Ledger (Zero-Sum Invariant Deferred Trigger)                 │   │
│   │   - Asynchronous Queues & Crons (pgmq, pg_net, pg_cron)                                 │   │
│   │   - Monotonic Timestamping (clock_timestamp()) & CDC Replication                        │   │
│   └─────────────────────────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## The 7 Sub-Specialty Breakdowns

When executing tasks under this skill, identify and adopt the appropriate sub-specialty persona:

### 1. Edge & API Layer Specialist (`edge-hono`)
*   **Domain:** Supabase Edge Functions, Hono v4 routing, Deno runtime, sub-millisecond cold starts.
*   **Standards:** Modular router mounting, JWT authentication extraction, Zod validation middleware, RFC 7807 standard error formatting.
*   **Reference:** [`references/01_layering_and_edge_functions.md`](references/01_layering_and_edge_functions.md)

### 2. Pure Domain & Financial Models Specialist (`domain-models`)
*   **Domain:** Enterprise business rules, entity models, value objects, and mathematical calculation engines.
*   **Standards:** Zero framework dependencies, integer-based `Money` arithmetic, immutable entity models, and domain event dispatching.
*   **Reference:** [`references/01_layering_and_edge_functions.md`](references/01_layering_and_edge_functions.md)

### 3. PostgreSQL Database & Stored Procedures Specialist (`postgres-acid`)
*   **Domain:** Database-level ACID boundaries, PL/pgSQL RPC procedures, concurrency control, and ledger accounting.
*   **Standards:** Pessimistic locking (`FOR UPDATE`), double-entry bookkeeping with deferred zero-sum triggers, and `NUMERIC(18, 4)` precision.
*   **Reference:** [`references/03_acid_transactions_and_ledger.md`](references/03_acid_transactions_and_ledger.md)

### 4. Identity, Security & RLS Specialist (`security-rls`)
*   **Domain:** Row Level Security (RLS) query plan optimization, RBAC claims, and anonymous onboarding.
*   **Standards:** `(SELECT auth.uid())` InitPlan compilation, B-tree tenant indexing, Custom Access Token Hooks, and zero-data-loss anonymous-to-OAuth account linking.
*   **Reference:** [`references/02_rls_security_and_identity.md`](references/02_rls_security_and_identity.md)

### 5. Offline-First & Delta Sync Specialist (`offline-sync`)
*   **Domain:** Local-first synchronization, CDC streaming, monotonic clock cursors, and conflict-free ledgers.
*   **Standards:** PowerSync logical replication or custom monotonic delta sync (`sync_pull_v1`/`sync_push_v1`), `clock_timestamp()` triggers, soft-delete tombstones, and SQLite outbox queues.
*   **Reference:** [`references/04_offline_first_sync_and_events.md`](references/04_offline_first_sync_and_events.md)

### 6. Event-Driven Messaging & Queues Specialist (`event-queues`)
*   **Domain:** Asynchronous background processing, message queues, and scheduled jobs inside PostgreSQL.
*   **Standards:** Non-blocking async HTTP via `pg_net`, durable message queues with visibility timeouts via `pgmq`, and scheduled background jobs via `pg_cron`.
*   **Reference:** [`references/04_offline_first_sync_and_events.md`](references/04_offline_first_sync_and_events.md)

### 7. Idempotency & Zero-Downtime Migrations Specialist (`idempotency-migrations`)
*   **Domain:** Network retry safety, transactional idempotency, and non-blocking database schema evolution.
*   **Standards:** `Idempotency-Key` (IETF draft) with SHA-256 payload fingerprinting and mismatch rejection, 4-step expand-and-contract column additions, and `-- supabase:no-transaction` concurrent indexing.
*   **Reference:** [`references/05_idempotency_and_migrations.md`](references/05_idempotency_and_migrations.md)

---

## Directory Structure Reference

All backend code in `supabase/` must follow this modular structure:

```
supabase/
├── config.toml                              # Supabase local environment configuration
├── seed.sql                                 # Deterministic test fixtures & mock ledger
├── migrations/                              # Zero-downtime, version-controlled DDL scripts
│   ├── 20260910000001_core_schema.sql       # Initial tables & constraints (<= 150 lines)
│   ├── 20260910000002_rls_policies.sql      # InitPlan subquery RLS policies (<= 150 lines)
│   ├── 20260910000003_ledger_and_rpc.sql    # PL/pgSQL atomic procedures (<= 150 lines)
│   └── 20260910000004_cron_and_queues.sql   # pgmq & pg_cron orchestrations (<= 150 lines)
└── functions/                               # Serverless Deno Edge Functions
    ├── _shared/                             # Pure Domain & Infrastructure Layer
    │   ├── domain/
    │   │   ├── models/                      # TransactionEntity, CreditCardEntity (<= 100 lines)
    │   │   ├── value-objects/               # Money, GracePeriod, Currency (<= 80 lines)
    │   │   ├── engines/                     # FloatArbitrageEngine, SafeToSpendEngine (<= 120 lines)
    │   │   ├── errors/                      # DomainErrors (<= 60 lines)
    │   │   └── repositories/                # ITransactionRepository Ports (<= 40 lines)
    │   ├── application/
    │   │   ├── dtos/                        # Zod Schemas & DTO Types (<= 70 lines)
    │   │   └── use-cases/                   # RecordExpenseUseCase (<= 110 lines)
    │   └── infrastructure/
    │       ├── database/                    # Supabase client & Supavisor config (<= 50 lines)
    │       ├── repositories/                # SupabaseTransactionRepo (<= 130 lines)
    │       └── middlewares/                 # authMiddleware, errorHandler (<= 70 lines)
    └── api/                                 # HTTP Gateway Entrypoint
        ├── index.ts                         # Master Hono Gateway (<= 60 lines)
        └── routes/                          # Modular Sub-Routers (<= 110 lines each)
```

---

## Verification & Architecture Audit Checklist

Before declaring any backend task complete, verify against this strict checklist:

1. **Monolith Audit:** Are all modified files in `supabase/functions/` and migrations $\le 150$ lines?
2. **PostgREST Leakage Audit:** Is `@supabase/supabase-js` imported ONLY inside `infrastructure/repositories/`?
3. **RLS Performance Audit:** Does every RLS policy use `(SELECT auth.uid())` instead of naked `auth.uid()`? Does every filtered column have a B-tree index?
4. **ACID Boundary Audit:** Are all multi-table mutations enclosed in PL/pgSQL RPC stored procedures with `FOR UPDATE` row locks?
5. **Money Precision Audit:** Are all monetary values typed as `NUMERIC(18, 4)` in SQL and handled as integer minor units via `Money` in TypeScript?
6. **Idempotency Audit:** Do mutating endpoints enforce `Idempotency-Key` (IETF draft) with replay guarantees and rejection of a key reused with a different payload?
7. **Zero-Downtime Migration Audit:** Do index creations use `CONCURRENTLY`? Are new `NOT NULL` columns added via the 4-step validate pattern?

---

## Detailed Reference Guides

*   [Layering, Hono v4 & Edge Functions](references/01_layering_and_edge_functions.md)
*   [RLS Security, Subqueries & Identity Transition](references/02_rls_security_and_identity.md)
*   [ACID Transactions, PL/pgSQL RPC & Ledgers](references/03_acid_transactions_and_ledger.md)
*   [Offline-First Delta Sync, Queues & Events](references/04_offline_first_sync_and_events.md)
*   [Idempotency-Key & Zero-Downtime Migrations](references/05_idempotency_and_migrations.md)
