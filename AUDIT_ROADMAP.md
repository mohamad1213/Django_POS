# Audit & Product Roadmap — PPJ Pralon Management System

> **Audit date:** 23 December 2026  
> **Repository:** https://github.com/mohamad1213/Django_POS  
> **Reviewed branch:** `main`  
> **Review type:** Static code review of repository structure and selected Django settings, models, views, URLs, requirements, and README. The application was not executed; database contents, templates, browser behavior, deployment environment, and every endpoint were not independently tested. Treat findings as review priorities to verify, not as proof that every issue is exploitable in the deployed instance.

## 1. Executive summary

The project already has a useful business foundation for a PVC/pralon grinding and recycling operation: sales and purchases, products, customers, stock, employee attendance/payroll, afkiran/sorting, cash transactions, debts/receivables, reports, OCR receipt processing, and a ChimiAI assistant entry point.

The next step should **not** be adding many new features immediately. First make financial records reliable, enforce per-user data boundaries, and stabilize stock/accounting behavior. Those foundations determine whether the dashboard and future AI insights can be trusted.

### Recommended order

1. **P0 — Data integrity and tenant isolation:** ownership filters, transaction atomicity, stock movement correctness, monetary precision.
2. **P1 — Production and security:** settings, database configuration, static/media handling, authentication and authorization.
3. **P1 — Testing and observability:** meaningful tests, error logging, backup/restore verification.
4. **P2 — Business workflow improvements:** inventory ledger, supplier/customer balances, accurate cost of goods sold and profit reporting.
5. **P3 — Differentiating innovations:** operational analytics, OCR-assisted entry, AI business copilot, alerts and mobile-friendly workflows.

---

## 2. Findings from the code review

### A. Critical / high priority

#### A1. Inconsistent owner scoping can expose or mix business data
**Evidence observed**
- `afkiran_list` queries `Afkiran.objects.all()` rather than filtering by `owner=request.user`.
- `afkiran_create` fetches a `Sale` by ID without checking that the sale belongs to the current user.
- `afkiran_update`, `afkiran_detail`, and `afkiran_settle` also fetch afkiran records by ID without consistently checking the owner.
- `profile_edit` is not protected by `login_required` in the reviewed view.
- Several business models have owner fields, but related records such as stock/stock-in do not consistently carry or validate an owner relationship.

**Why it matters**  
A user should only see and modify their own sales, afkiran, customers, products, employees, and financial records. Hiding links in templates is not authorization.

**Plan**
- Apply `login_required` to every private page and action.
- Scope every object lookup to the authenticated user, e.g. `get_object_or_404(Afkiran, pk=pk, owner=request.user)`.
- Scope related lookups too: a sale, product, customer, employee, or category submitted by the browser must belong to the same user.
- Add tests proving User A cannot list, view, edit, settle, delete, or attach User B's records.
- Review every URL/view, not only the sampled modules, before declaring tenant isolation complete.

#### A2. Stock updates are not safely reversible or idempotent
**Evidence observed**
- `StockIn.save()` increases stock every time the object is saved, not only when a new stock-in record is created.
- The reviewed implementation does not reverse stock when a stock-in record is edited or deleted.
- Stock is also updated in purchase/sales workflows, so multiple stock-changing pathways need a single consistent rule.
- Stock and stock-in models do not visibly enforce that the product belongs to the same user as the acting user.

**Why it matters**  
Repeated saves, edits, retries, or deletion can cause stock balances to drift from the actual movement history.

**Plan**
- Introduce a single stock movement service and a `StockMovement` ledger (IN, OUT, ADJUSTMENT, RETURN).
- Each movement should record product, quantity, source document, actor, timestamp, and reason.
- Create the source document, its detail rows, and stock movements in one `transaction.atomic()` block.
- Prevent duplicate processing using a unique source-document/movement key or idempotency key.
- Do not mutate stock again when an existing document is merely edited; calculate and apply the delta, or use a controlled reversal-and-repost workflow.
- Make deletion use a documented reversal process; preserve an audit trail instead of silently erasing history.
- Add reconciliation tests for create, edit, delete, duplicate submission, and concurrent updates.

#### A3. Financial amounts use floating-point fields in core transactions
**Evidence observed**
- Sales, purchases, afkiran details, and several operational cost fields use `FloatField`.

**Why it matters**  
Binary floating-point can introduce rounding errors in currency totals and reports.

**Plan**
- Migrate currency and exact weight/quantity values to `DecimalField` with explicit precision.
- Use Python `Decimal` from validated input through calculation and persistence; avoid converting money to `float`.
- Define one rounding policy (for example, whole rupiah or two decimal places) and apply it consistently.
- Add regression tests for totals, discounts, down payments, change, debt/receivable, operational costs, and profit.
- Prepare a data migration and backup before changing existing columns.

#### A4. Model `save()` methods create financial side effects that can become inconsistent
**Evidence observed**
- `Sale.save()` and `Purchase.save()` create cash transaction and debt/receivable rows only when the record is first created.
- Errors in these side effects are caught and printed, while the main transaction may already have been saved.
- Updating payment amounts later does not visibly synchronize the original ledger rows in these methods.

**Why it matters**  
The source document and financial ledger can disagree, especially after edits or partial failures.

**Plan**
- Move accounting side effects out of model `save()` into explicit application services (e.g. `post_sale()`, `post_purchase()`, `record_payment()`).
- Use `transaction.atomic()` around the complete business operation.
- Prefer a ledger with linked source documents and immutable posted entries; corrections should create reversal/adjustment entries.
- Support multiple payments and payment history instead of relying only on one `amount_payed` field.
- Add a reconciliation report: source totals vs ledger totals vs cash balance.
- Do not silently swallow exceptions; log them and fail the operation if required accounting entries cannot be written.

### B. Production and security

#### B1. Database URL configuration appears unused
**Evidence observed**
- `dj_database_url` is imported in `zeta/settings.py`, but `DATABASES` is assembled from `DB_ENGINE` and `DB_NAME`; `DATABASE_URL` is not visibly parsed.
- The default database name is the literal `sqlite3`.

**Plan**
- Use one explicit environment-based database configuration, preferably `dj_database_url.config()` when `DATABASE_URL` is supplied, with a deliberate local-development fallback.
- Fail fast if production database configuration is missing.
- Document environment variables in `.env.example`; never commit real secrets.
- Test migrations and backup/restore against the same database engine used in production.

#### B2. Static/media and development middleware need a production review
**Evidence observed**
- WhiteNoise is present in requirements but its middleware is not enabled in the reviewed settings.
- `django_browser_reload` is installed and included in middleware without a visible DEBUG-only guard.
- `zeta/urls.py` and `zetaapp/urls.py` append static/media serving when DEBUG is enabled; this is appropriate for development, not a production media strategy.

**Plan**
- Configure WhiteNoise (or the hosting provider's static-file mechanism) deliberately and run `collectstatic` during deployment.
- Enable browser reload middleware and routes only in development.
- Serve uploaded media through a controlled storage backend; validate file types and sizes.
- Run Django's `check --deploy` and resolve all relevant warnings for the actual hosting setup.

#### B3. Harden production security settings
**Evidence observed**
- `SECRET_KEY` is read from the environment but has no explicit fail-fast validation in the reviewed settings.
- `ALLOWED_HOSTS` is split without trimming whitespace.
- Secure cookie, HTTPS redirect, HSTS, and CSRF trusted-origin settings are not visible in the reviewed settings.

**Plan**
- Require a non-empty production secret key and parse allowed hosts with whitespace trimming.
- Configure HTTPS, secure session/CSRF cookies, HSTS, proxy SSL headers, and CSRF trusted origins according to the real reverse-proxy/hosting setup.
- Keep DEBUG off in production and separate development/production settings.
- Review password reset, session expiry, login throttling, and permission behavior.

#### B4. Dependency lists need cleanup and reproducibility
**Evidence observed**
- `requirements.txt` contains development and production dependencies together, including heavy OCR/image/PDF packages.
- `requirements-prod.txt` is a smaller production list, but dependency compatibility and installability were not tested in this review.
- The entry `opencv` should be checked against the intended installable package (commonly `opencv-python-headless` for server use, if needed).

**Plan**
- Separate base, development, and production dependencies only where it improves deployment clarity.
- Pin tested versions and generate a reproducible lock/constraints file.
- Remove unused packages after checking imports and deployment needs.
- Test clean installation in the target Python version and hosting environment.

### C. Maintainability and quality

#### C1. Automated tests appear incomplete
**Evidence observed**
- Several app-level `tests.py` files in the repository tree are only placeholder-sized.
- The settings file disables migrations during tests, which can make test behavior differ from real deployment migration behavior.

**Plan**
- Add tests around business-critical services first: sales, purchases, stock, debt/receivable, afkiran settlement, payroll, and ownership permissions.
- Keep a small integration test suite using real migrations.
- Add CI to run formatting/linting, Django system checks, and tests on each pull request.
- Test against the production database engine in CI where feasible.

#### C2. README installation instructions are stale/inconsistent
**Evidence observed**
- README says `cd template`, while the repository root contains `manage.py`.
- It does not document required environment variables, production deployment, OCR setup, or current project architecture.
- The README describes features but not workflows, data relationships, or known limitations.

**Plan**
- Rewrite setup instructions for the actual root directory and supported operating systems.
- Document environment setup, migrations, static files, test commands, deployment, backups, and troubleshooting.
- Add an architecture diagram and screenshots that match the current UI.

#### C3. Data model boundaries need clarification
**Evidence observed**
- Product and category names are globally unique in reviewed models despite records having an owner; this may prevent different businesses from using the same product name.
- Product/category relationships use cascading deletion in places where historical transaction records may need to remain readable.
- Multiple overlapping concepts exist for stock, manual transactions, purchases, and profit calculations.

**Plan**
- Decide whether the app is single-business or multi-tenant. If multi-tenant, use per-owner uniqueness constraints (e.g. unique owner + product name/code).
- Protect historical transaction lines from accidental product deletion; prefer inactive/archived products or `PROTECT` where appropriate.
- Define the source of truth for stock, cash, debt, receivables, and profit.
- Document model relationships and add database constraints for valid values and positive quantities.

---

## 3. Product innovations worth prioritizing

These are product proposals, not features confirmed to exist today.

| Priority | Innovation | Business value | Suggested first version |
|---|---|---|---|
| P1 | Stock movement ledger | Accurate inventory and traceability | IN/OUT/ADJUSTMENT history with source document |
| P1 | Customer/supplier account ledger | Clear unpaid balances and payment history | Per-party statement, due date, payment entries |
| P1 | Profit & HPP engine | Know real margin after shrinkage and operating costs | Costing by batch/lot, configurable cost allocation |
| P2 | Low-stock and unusual-stock alerts | Reduce missed replenishment and stock discrepancies | Thresholds and daily dashboard notifications |
| P2 | Batch/production tracking | Follow material from incoming PVC to sorting/grinding/output | Batch ID, input weight, shrinkage, output weight, yield |
| P2 | Barcode/QR on products and invoices | Faster counter workflow and fewer typing errors | Generate and scan product code / invoice QR |
| P2 | OCR-assisted purchase/sales entry | Reduce manual typing | OCR extracts draft items; user confirms before saving |
| P2 | Mobile-first weighing workflow | Easier use near the scale/warehouse | Large numeric input, quick item selection, offline draft |
| P3 | AI business copilot (ChimiAI) | Turn records into actionable insights | Read-only answers with date range, source totals, and links |
| P3 | WhatsApp invoice/reminder workflow | Faster customer communication | User-approved invoice sharing and payment reminders |
| P3 | Role-based access and approval | Safer operations as staff count grows | Owner, admin, cashier, warehouse, finance roles |
| P3 | Multi-branch support | Support growth beyond one operating location | Branch-scoped stock, users, and reporting |

### Strongest differentiator: batch-level recycling profitability

For a PVC/pralon grinding operation, a generic POS is not enough. Build a traceable flow:

1. Record incoming material by supplier, material type, gross/net weight, purchase price, and date.
2. Assign a batch/lot number.
3. Record sorting results and rejected/afkiran material.
4. Record grinding output, shrinkage, labor, fuel, transport, and other costs.
5. Record outgoing product by buyer, weight, and selling price.
6. Calculate yield, cost per kg, gross margin, net margin, and cash realization for each batch.

This would make the product more specialized and valuable than a generic point-of-sale application.

### AI assistant guardrails

ChimiAI should initially be a **read-only analyst**, not an unrestricted agent that edits money or inventory.

- Answer only from authorized, owner-scoped records.
- Always show date range, definitions, and source totals behind a number.
- Distinguish revenue, cash received, unpaid receivable, gross profit, and net profit.
- Say when data is incomplete or inconsistent.
- Require explicit human confirmation for any future write action.
- Log prompts/actions and never expose another user's data.

---

## 4. Implementation roadmap

### Phase 0 — Stabilize and protect data (Week 1)
- [ ] Create a verified database backup and test restoring it to a separate environment.
- [ ] Inventory all views/URLs and map which models they read/write.
- [ ] Fix owner scoping for afkiran, profile, sales, purchases, products, customers, employees, and related objects.
- [ ] Add tests for cross-user access denial.
- [ ] Disable development-only middleware/routes in production.
- [ ] Verify current production settings and run Django deployment checks.

**Exit criteria:** no cross-user object access in tested critical flows; backup restore demonstrated; production configuration documented.

### Phase 1 — Financial and inventory correctness (Weeks 2–3)
- [ ] Design a stock movement ledger and migrate existing stock balances safely.
- [ ] Centralize stock changes in one service.
- [ ] Move sale/purchase ledger creation out of model `save()` methods.
- [ ] Make sales, purchases, details, payments, ledger entries, and stock movements atomic.
- [ ] Add payment history and debt/receivable reconciliation.
- [ ] Plan and test FloatField-to-DecimalField migration.

**Exit criteria:** repeated requests do not duplicate movements; edited/reversed transactions reconcile; totals are deterministic.

### Phase 2 — Testing, deployment, and maintainability (Week 4)
- [ ] Add unit and integration tests for the critical workflows.
- [ ] Add CI checks for tests, Django checks, and code quality.
- [ ] Clean dependency files and test a clean deployment install.
- [ ] Improve logs and user-safe error handling.
- [ ] Update README and environment documentation.
- [ ] Verify scheduled backups and recovery procedure.

**Exit criteria:** clean setup works from README; CI passes; production deployment and restore steps are repeatable.

### Phase 3 — Business intelligence and workflow improvements (Weeks 5–6)
- [ ] Implement batch/lot tracking from incoming material to outgoing product.
- [ ] Implement yield, shrinkage, HPP, and margin calculations.
- [ ] Add supplier/customer statements and payment reminders.
- [ ] Add low-stock alerts and operational dashboard.
- [ ] Improve mobile usability for weighing and warehouse work.

**Exit criteria:** owner can trace a batch and explain its actual cost, output, margin, and unpaid balance.

### Phase 4 — Controlled innovation (After core stability)
- [ ] Improve OCR into a reviewable draft workflow with validation.
- [ ] Upgrade ChimiAI to read-only business analytics with citations to internal records.
- [ ] Add barcode/QR workflows.
- [ ] Add role-based permissions and approval flows.
- [ ] Consider multi-branch support only when the business requires it.

**Exit criteria:** each feature has measurable time saved, error reduction, or improved decision quality.

---

## 5. Suggested technical structure

Avoid a large rewrite. Refactor incrementally around business services:

```text
apps/
  accounts/
  catalog/
  customers/
  inventory/
    models.py
    services.py       # stock movement and reconciliation
  sales/
    models.py
    services.py       # create sale, payment, reversal
  purchases/
    models.py
    services.py       # receive purchase, payment, reversal
  finance/
    models.py
    services.py       # cash ledger, debt, receivable, reports
  production/
    models.py         # batches, sorting, grinding, yield
  workforce/
  analytics/
  assistant/
config/
  settings/
    base.py
    development.py
    production.py
```

This is a target direction, not a requirement to rename all current apps immediately. Preserve existing URLs and data while extracting services and tests.

---

## 6. First sprint task list

Start with these small, reviewable changes:

1. Audit every private view for `login_required` and owner-scoped querysets.
2. Fix afkiran list/detail/update/settle/create authorization.
3. Protect profile editing and ensure a user can edit only their own profile.
4. Add tests for cross-user access in sales, purchases, afkiran, products, customers, and employees.
5. Remove repeated stock mutations from `StockIn.save()`; introduce a tested stock service.
6. Add a test proving stock does not change when an existing stock-in record is saved twice.
7. Make production database parsing explicit and guard development-only middleware.
8. Add logging for failures in financial posting; stop swallowing accounting exceptions.
9. Add a reconciliation command/report for stock and cash ledger.
10. Update README setup and deployment instructions.

## 7. Metrics to track

- Stock discrepancy: system quantity vs physical count.
- Unreconciled financial entries: source documents without matching ledger postings.
- Transaction correction rate.
- Average time to record a purchase/sale.
- OCR draft acceptance and correction rate.
- Batch yield and shrinkage percentage.
- Gross and net margin by material/batch.
- Outstanding receivables and average collection time.
- Backup restore success and duration.

## 8. Audit limitations and next review

This review is based on selected source files on the default branch. It did not run the application, execute migrations, inspect production database data, test templates/JavaScript, inspect every endpoint, or validate live hosting configuration. In particular, the complete sales/purchase flows, ChimiAI implementation, OCR service, and all report calculations deserve a second focused review before deployment decisions.

**Recommendation:** do not start with AI features or a visual redesign. First secure tenant boundaries and make stock/cash/profit calculations trustworthy. Those improvements will benefit every later feature.
