# Layering, Hono v4 & Edge Functions Guide

**Reference ID:** BE-REF-01  
**Target:** Supabase Edge Functions (Deno Runtime, `Deno.serve`, Hono v4, TypeScript 6.0)  
**Parent Skill:** `product-backend-clean-architecture-development`

---

## 1. Architectural Philosophy & Dependency Inversion

In enterprise backend engineering, Edge Functions must not become chaotic dumping grounds for direct database queries, ad-hoc calculations, and HTTP logic. We enforce the **Clean Architecture & Domain-Driven Design (DDD)** concentric layer model:

```
[Presentation: Hono Routers, Middlewares, DTOs]
                  │
                  ▼
[Application: Command/Query Use-Cases, Orchestration]
                  │
                  ▼
[Domain: Entities, Value Objects, Financial Engines]  <-- ZERO DEPENDENCIES
                  ▲
                  │ implements repository ports
[Infrastructure: Supabase Adapters, Supavisor, APIs]
```

### The Inviolable Dependency Inversion Principle (DIP)
- **Inner layers know nothing of outer layers:** The Domain Layer contains zero imports from `@supabase/supabase-js`, Deno HTTP, or database drivers.
- **Repository Interfaces (Ports) live in the Domain:** Application use-cases depend solely on these interfaces.
- **Infrastructure Adapters implement the Ports:** Only infrastructure files import external libraries and database clients.

---

## 2. Directory Structure & The 150-Line Modularity Mandate

To prevent monolithic sprawl while avoiding nano-function cold-start overhead, Masrafo organizes all Edge code under a single entrypoint with modular sub-routers:

```
supabase/functions/
├── _shared/
│   ├── domain/
│   │   ├── models/
│   │   │   ├── TransactionEntity.ts         # <= 100 lines (Pure TS)
│   │   │   ├── CreditCardEntity.ts          # <= 110 lines (Pure TS)
│   │   │   └── FiscalCycleEntity.ts         # <= 80 lines (Pure TS)
│   │   ├── value-objects/
│   │   │   ├── Money.ts                     # <= 90 lines (Integer minor units)
│   │   │   └── GracePeriod.ts               # <= 60 lines (Validation logic)
│   │   ├── engines/
│   │   │   ├── FloatArbitrageEngine.ts      # <= 80 lines (Takasbank PPF math)
│   │   │   └── SafeToSpendEngine.ts         # <= 120 lines (3-Lens runway math)
│   │   ├── errors/
│   │   │   └── DomainErrors.ts              # <= 60 lines (RFC 7807 base)
│   │   └── repositories/
│   │       ├── ITransactionRepository.ts    # <= 40 lines (Port interface)
│   │       └── ICreditCardRepository.ts     # <= 40 lines (Port interface)
│   ├── application/
│   │   ├── dtos/
│   │   │   ├── TransactionDTOs.ts           # <= 70 lines (Zod schemas & types)
│   │   │   └── SafeToSpendDTOs.ts           # <= 60 lines (Zod schemas & types)
│   │   └── use-cases/
│   │       ├── RecordExpenseUseCase.ts      # <= 110 lines (CQRS Command)
│   │       └── GetSafeToSpendUseCase.ts     # <= 100 lines (CQRS Query)
│   └── infrastructure/
│       ├── database/
│       │   ├── supabaseClient.ts            # <= 50 lines (Client factory)
│       │   └── connectionPooler.ts          # <= 60 lines (Supavisor port 6543)
│       ├── repositories/
│       │   ├── SupabaseTransactionRepo.ts   # <= 130 lines (Port adapter)
│       │   └── SupabaseCreditCardRepo.ts    # <= 120 lines (Port adapter)
│       └── middlewares/
│           ├── authMiddleware.ts            # <= 60 lines (JWT extractor)
│           └── errorHandlerMiddleware.ts    # <= 70 lines (RFC 7807 translator)
└── api/
    ├── index.ts                             # <= 60 lines (Master Gateway)
    └── routes/
        ├── transactionRoutes.ts             # <= 110 lines (HTTP Controller)
        └── safeToSpendRoutes.ts             # <= 90 lines (HTTP Controller)
```

---

## 3. Presentation Layer: Hono v4 Edge Gateway

### Master Entrypoint: `supabase/functions/api/index.ts`
```typescript
import { Hono } from 'npm:hono@4.7.2';
import { cors } from 'npm:hono@4.7.2/cors';
import { logger } from 'npm:hono@4.7.2/logger';
import { transactionRoutes } from './routes/transactionRoutes.ts';
import { safeToSpendRoutes } from './routes/safeToSpendRoutes.ts';
import { errorHandlerMiddleware } from '../_shared/infrastructure/middlewares/errorHandlerMiddleware.ts';

const app = new Hono().basePath('/api/v1');

app.use('*', logger());
app.use('*', cors({
  origin: '*',
  allowHeaders: ['Content-Type', 'Authorization', 'Idempotency-Key', 'x-client-info'],
  allowMethods: ['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'],
}));

app.route('/transactions', transactionRoutes);
app.route('/safe-to-spend', safeToSpendRoutes);
app.onError(errorHandlerMiddleware);

Deno.serve(app.fetch);
```

### Route Controller: `supabase/functions/api/routes/transactionRoutes.ts`
```typescript
import { Hono } from 'npm:hono@4.7.2';
import { zValidator } from 'npm:@hono/zod-validator@0.4.2';
import { authMiddleware, AuthContext } from '../../_shared/infrastructure/middlewares/authMiddleware.ts';
import { RecordTransactionSchema } from '../../_shared/application/dtos/TransactionDTOs.ts';
import { RecordExpenseUseCase } from '../../_shared/application/use-cases/RecordExpenseUseCase.ts';
import { SupabaseTransactionRepo } from '../../_shared/infrastructure/repositories/SupabaseTransactionRepo.ts';
import { SupabaseCreditCardRepo } from '../../_shared/infrastructure/repositories/SupabaseCreditCardRepo.ts';
import { createSupabaseScopedClient } from '../../_shared/infrastructure/database/supabaseClient.ts';

export const transactionRoutes = new Hono<AuthContext>();

transactionRoutes.use('*', authMiddleware);

transactionRoutes.post('/', zValidator('json', RecordTransactionSchema), async (c) => {
  const userId = c.get('userId');
  const userJwt = c.get('userJwt');
  const idempotencyKey = c.req.header('Idempotency-Key');
  const dto = c.req.valid('json');

  const client = createSupabaseScopedClient(userJwt);
  const txRepo = new SupabaseTransactionRepo(client);
  const cardRepo = new SupabaseCreditCardRepo(client);

  const useCase = new RecordExpenseUseCase(txRepo, cardRepo);
  const result = await useCase.execute({ ...dto, userId, idempotencyKey });

  return c.json({ data: result, status: 'success' }, 201);
});
```

---

## 4. Application Layer: CQRS Use-Case

### `supabase/functions/_shared/application/use-cases/RecordExpenseUseCase.ts`
```typescript
import { ITransactionRepository } from '../../domain/repositories/ITransactionRepository.ts';
import { ICreditCardRepository } from '../../domain/repositories/ICreditCardRepository.ts';
import { TransactionEntity } from '../../domain/models/TransactionEntity.ts';
import { Money } from '../../domain/value-objects/Money.ts';
import { FloatArbitrageEngine } from '../../domain/engines/FloatArbitrageEngine.ts';
import { RecordTransactionDTO, TransactionResultDTO } from '../dtos/TransactionDTOs.ts';
import { EntityNotFoundError, InvariantViolationError } from '../../domain/errors/DomainErrors.ts';

export class RecordExpenseUseCase {
  constructor(
    private readonly txRepo: ITransactionRepository,
    private readonly cardRepo: ICreditCardRepository,
  ) {}

  async execute(dto: RecordTransactionDTO): Promise<TransactionResultDTO> {
    const expenseMoney = Money.fromMinorUnits(dto.amountMinor, dto.currency);
    let nemalanmaYield: Money | undefined;

    if (dto.cardId) {
      const card = await this.cardRepo.findById(dto.cardId, dto.userId);
      if (!card) throw new EntityNotFoundError(`Credit card ${dto.cardId} not found`);

      if (!card.canCharge(expenseMoney)) {
        throw new InvariantViolationError('Expense exceeds available card limit');
      }

      const graceDays = card.calculateGraceDaysRemaining(dto.transactionDate);
      nemalanmaYield = FloatArbitrageEngine.calculateAccruedYield(expenseMoney, graceDays);
      card.charge(expenseMoney);
      await this.cardRepo.updateBalance(card);
    }

    const transaction = TransactionEntity.create({
      userId: dto.userId,
      title: dto.title,
      category: dto.category,
      money: expenseMoney,
      cardId: dto.cardId,
      nemalanmaYield,
      transactionDate: dto.transactionDate,
    });

    await this.txRepo.save(transaction, dto.idempotencyKey);

    return {
      transactionId: transaction.id,
      amountMinor: transaction.money.minorUnits,
      currency: transaction.money.currency,
      nemalanmaYieldMinor: nemalanmaYield?.minorUnits ?? 0,
      createdAt: transaction.createdAt.toISOString(),
    };
  }
}
```

---

## 5. Domain Layer: Pure Value Objects & Entities

### `supabase/functions/_shared/domain/value-objects/Money.ts`
```typescript
export type SupportedCurrency = 'TRY' | 'USD' | 'EUR' | 'GBP';

export class Money {
  private readonly _minorUnits: number; // Stored as integer kuruş / cents
  private readonly _currency: SupportedCurrency;

  private constructor(minorUnits: number, currency: SupportedCurrency) {
    if (!Number.isInteger(minorUnits)) {
      throw new Error(`Money minor units must be integer, got: ${minorUnits}`);
    }
    this._minorUnits = minorUnits;
    this._currency = currency;
  }

  public static fromMinorUnits(units: number, currency: SupportedCurrency = 'TRY'): Money {
    return new Money(Math.round(units), currency);
  }

  public static fromMajorUnits(amount: number, currency: SupportedCurrency = 'TRY'): Money {
    return new Money(Math.round(amount * 100), currency);
  }

  get minorUnits(): number { return this._minorUnits; }
  get majorUnits(): number { return this._minorUnits / 100; }
  get currency(): SupportedCurrency { return this._currency; }

  public add(other: Money): Money {
    this.assertCurrency(other);
    return new Money(this._minorUnits + other._minorUnits, this._currency);
  }

  public subtract(other: Money): Money {
    this.assertCurrency(other);
    return new Money(this._minorUnits - other._minorUnits, this._currency);
  }

  private assertCurrency(other: Money): void {
    if (this._currency !== other._currency) {
      throw new Error(`Currency mismatch: ${this._currency} !== ${other._currency}`);
    }
  }
}
```

### `supabase/functions/_shared/domain/engines/FloatArbitrageEngine.ts`
```typescript
import { Money } from '../value-objects/Money.ts';

export class FloatArbitrageEngine {
  private static readonly ANNUAL_NET_YIELD = 0.45; // 45% annual compound yield

  /**
   * Calculates daily compound Takasbank Money Market float yield:
   * Yield = Principal * ((1 + r_daily)^graceDays - 1)
   */
  public static calculateAccruedYield(principal: Money, graceDaysRemaining: number): Money {
    if (graceDaysRemaining <= 0) return Money.fromMinorUnits(0, principal.currency);

    const dailyRate = Math.pow(1 + this.ANNUAL_NET_YIELD, 1 / 365) - 1;
    const compoundFactor = Math.pow(1 + dailyRate, graceDaysRemaining) - 1;
    const yieldMinor = Math.round(principal.minorUnits * compoundFactor);

    return Money.fromMinorUnits(yieldMinor, principal.currency);
  }
}
```

---

## 6. Infrastructure Layer: Repository Adapter

### `supabase/functions/_shared/infrastructure/repositories/SupabaseTransactionRepo.ts`
```typescript
import { SupabaseClient } from 'npm:@supabase/supabase-js@2.49.1';
import { ITransactionRepository } from '../../domain/repositories/ITransactionRepository.ts';
import { TransactionEntity } from '../../domain/models/TransactionEntity.ts';
import { DatabaseOperationError } from '../../domain/errors/DomainErrors.ts';

export class SupabaseTransactionRepo implements ITransactionRepository {
  constructor(private readonly client: SupabaseClient) {}

  async save(entity: TransactionEntity, idempotencyKey?: string): Promise<void> {
    const { error } = await this.client.rpc('rpc_record_transaction', {
      p_idempotency_key: idempotencyKey ?? crypto.randomUUID(),
      p_title: entity.title,
      p_amount: entity.money.majorUnits,
      p_currency: entity.money.currency,
      p_category: entity.category,
      p_card_id: entity.cardId ?? null,
      p_transaction_date: entity.transactionDate.toISOString(),
    });

    if (error) {
      if (error.code === '23505') {
        throw new DatabaseOperationError('Idempotent request already processed');
      }
      throw new DatabaseOperationError(`Persistence failure: ${error.message}`);
    }
  }
}
```

---

## 7. Testing & Verification

1. **Domain Unit Tests:** Pure TS tests require zero database or network mocking. Run with `deno test` or `bun test`.
2. **Infrastructure Tests:** Run against local Supabase CLI (`supabase start`) using seeded test users.
