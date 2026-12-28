
# ReconIQ

**An Intelligent Payment Reconciliation Engine**

![Status](https://img.shields.io/badge/Status-Under%20Development-blue)
![Phase](https://img.shields.io/badge/Phase%205-Completed-brightgreen)
![Tests](https://img.shields.io/badge/Tests-129%20Passed-brightgreen)
![Coverage](https://img.shields.io/badge/Backend%20Coverage-94%25-brightgreen)
![Validation](https://img.shields.io/badge/Validation%20Coverage-98%25-brightgreen)
![Python](https://img.shields.io/badge/Python-3.14-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-336791)

ReconIQ is an independent engineering project exploring how modern backend
engineering, banking domain knowledge, event-driven architecture, and
Artificial Intelligence can be combined to build an intelligent payment
reconciliation platform.

The project focuses on reliable financial transaction processing,
data integrity, auditability, concurrency safety, deterministic
reconciliation, and AI-assisted exception investigation.

> **Project status:** Under active development.
> Phase 5 — Transaction Validation Foundation is implemented and tested.
> Reconciliation, AI integration, and frontend capabilities are planned
> for subsequent phases.

---

## Why ReconIQ?

Financial institutions process transactions across multiple systems,
including payment gateways, core banking platforms, settlement systems,
and general ledgers.

Payment reconciliation compares transaction records across these systems
to identify matches, discrepancies, duplicate records, and exceptions.

ReconIQ explores how this process can be supported through:

- Reliable and idempotent transaction ingestion.
- Deterministic business validation.
- Transaction integrity and auditability.
- Configurable reconciliation and matching strategies.
- Structured exception management.
- AI-assisted investigation and recommendations.
- Operational reporting and reconciliation insights.

Financial decisions will remain governed by deterministic business rules.
AI will assist with investigation and recommendations rather than
independently approve financial decisions.

---

## Project Highlights

| Metric | Current Result |
|---|---:|
| Completed development phases | 5 |
| Database tables | 5 |
| Transaction validation rules | 6 |
| Automated test cases | 129 |
| Backend code coverage | 94% |
| Validation module coverage | 98% |
| Repeated concurrency test executions | 95 passed |
| Database schema consistency | Verified |

Coverage includes statement and branch coverage.

These metrics represent the local Phase 5 verification results.

---

## Development Roadmap

| Phase | Milestone | Status |
|---|---|---|
| 1 | Backend Foundation | Completed |
| 2 | Source System Management | Completed |
| 3 | Payment Ingestion | Completed |
| 4 | Ingestion Audit Hardening | Completed |
| 5 | Transaction Validation Foundation | Completed |
| 6 | Reconciliation and Matching Engine | Planned |
| 7 | Exception Management | Planned |
| 8 | AI-Assisted Investigation | Planned |
| 9 | Frontend and Operational Dashboard | Planned |
| 10 | Production Architecture and Deployment | Planned |

The roadmap may evolve as the project develops.

---

## Current Architecture

```mermaid
flowchart TD
    A[Financial Source Systems] --> B[FastAPI REST APIs]

    B --> C[Source System Management]
    B --> D[Payment Ingestion]
    B --> E[Transaction Validation]

    D --> F[Idempotency and Duplicate Protection]
    F --> G[Ingestion Batch Audit Tracking]
    G --> H[Raw Transactions]

    E --> I[Business Validation Rules]
    H --> I

    I --> J[Validation Run Tracking]
    I --> K[Transaction Validation Results]

    C --> DB[(PostgreSQL)]
    G --> DB
    H --> DB
    J --> DB
    K --> DB

    H -. Planned .-> L[Reconciliation Engine]
    L -. Planned .-> M[Exception Management]
    M -. Planned .-> N[AI-Assisted Investigation]
    N -. Planned .-> O[Operational Dashboard]
```

Solid connections represent implemented components.

Dashed connections represent planned components.

### Target Architecture

The long-term architecture is intended to include:

1. Financial source system simulators using Java and Spring Boot.
2. API-based and event-driven transaction ingestion.
3. Apache Kafka for asynchronous event communication.
4. Python-based transaction processing and reconciliation services.
5. PostgreSQL for transaction and application data.
6. AI-assisted investigation using LangGraph, LLMs, and retrieval.
7. A React-based operational dashboard.
8. Automated CI/CD and containerized deployment.

---

## Technology Stack

| Area | Technology | Status |
|---|---|---|
| Backend language | Python 3.14 | Implemented |
| REST APIs | FastAPI | Implemented |
| Data validation | Pydantic | Implemented |
| Application configuration | Pydantic Settings | Implemented |
| Database | PostgreSQL 17 | Implemented |
| ORM | SQLAlchemy | Implemented |
| Database migrations | Alembic | Implemented |
| Database driver | Psycopg | Implemented |
| API server | Uvicorn | Implemented |
| Local database infrastructure | Docker Compose | Implemented |
| Automated testing | pytest | Implemented |
| Code coverage | pytest-cov | Implemented |
| Test evidence | pytest-html, JUnit XML | Implemented |
| Financial system simulation | Java, Spring Boot | Planned |
| Event streaming | Apache Kafka | Planned |
| AI orchestration | LangGraph | Planned |
| Local LLM experimentation | Ollama | Planned |
| Contextual retrieval | RAG / Vector Search | Planned |
| Frontend | React | Planned |
| CI/CD | Automated pipelines | Planned |

---

## Implemented Capabilities

### Phase 1 — Backend Foundation

- FastAPI application foundation.
- Modular backend architecture.
- Centralized application configuration.
- SQLAlchemy database integration.
- PostgreSQL database infrastructure.
- Alembic database migration management.
- Health check endpoints.
- Automated testing foundation.

### Phase 2 — Source System Management

- Register financial source systems.
- Retrieve source system information.
- Activate and deactivate source systems.
- Maintain unique source system identifiers.
- Persist source system configuration.
- Validate source system availability during ingestion.

### Phase 3 — Payment Ingestion

- Batch-based payment transaction ingestion.
- Source-system-level transaction identification.
- SHA-256 request hashing.
- Idempotent request processing.
- Duplicate transaction detection.
- Concurrent request handling.
- Atomic database transactions.
- Preservation of original transaction payloads.
- Ingestion batch and raw transaction retrieval.

#### Idempotency Behaviour

| Scenario | Behaviour |
|---|---|
| New idempotency key | Create ingestion batch |
| Existing key with identical payload | Replay existing response |
| Existing key with different payload | Return HTTP 409 Conflict |
| Duplicate transaction identifier within a source | Prevent duplicate storage |
| Concurrent identical requests | Protect against duplicate ingestion |

Database uniqueness constraints and transactional processing
support data integrity during concurrent ingestion.

### Phase 4 — Ingestion Audit Hardening

Introduced audit tracking for ingestion batches to improve
processing visibility and operational traceability.

Audit information includes:

- Batch processing status.
- Processing start timestamp.
- Processing completion timestamp.
- Error message field.
- Total transaction count.
- Accepted transaction count.
- Duplicate transaction count.

Additional improvements:

- Explicit ingestion processing lifecycle.
- Batch status filtering.
- Database indexing for status-based queries.
- Database migration verification.
- Regression testing of existing ingestion functionality.

### Phase 5 — Transaction Validation Foundation

Introduced a dedicated transaction validation module that evaluates
persisted transactions after successful ingestion.

Validation is intentionally separated from ingestion to preserve
original transaction data and support independent validation runs.

#### Key Features

- Independent transaction validation service.
- Rule-based business validation.
- Batch-level validation execution.
- Transaction-level validation status.
- Individual rule execution results.
- Validation run history.
- Revalidation support.
- PostgreSQL batch-level locking.
- Atomic validation processing.
- Rollback on technical failures.
- Best-effort failed validation run tracking.
- Preservation of previous successful validation results.
- Structured exception logging.
- REST APIs for validation execution and investigation.

---

## Transaction Validation Rules

The current validation engine implements six deterministic business rules.

| Rule Code | Validation |
|---|---|
| TXN_AMOUNT_POSITIVE | Amount must be finite and greater than zero |
| TXN_CURRENCY_SUPPORTED | Currency must belong to the supported currency list |
| TXN_TYPE_SUPPORTED | Transaction type must be supported |
| TXN_EXTERNAL_ID_VALID | External transaction identifier must not be blank |
| TXN_TIMESTAMP_VALID | Timestamp must include valid timezone information |
| TXN_SOURCE_ACTIVE | Associated source system must be active |

### Supported Currencies

INR, USD, EUR, GBP, AED, SGD, JPY, AUD, CAD.

### Supported Transaction Types

- PAYMENT
- REFUND
- REVERSAL
- FEE

The supported currencies and transaction types represent the current
project configuration rather than an exhaustive financial industry standard.

Some validation rules also provide defensive checks for data already
persisted in the database, even when ingestion performs similar checks.

---

## Transaction Validation Lifecycle

```mermaid
flowchart TD
    A[Payment Ingestion] --> B[Raw Transaction Stored]
    B --> C[PENDING]
    C --> D[Execute Validation Run]

    D --> E{All Rules Passed?}

    E -->|Yes| F[VALIDATED]
    E -->|No| G[INVALID]

    F --> H[Persist Validation History]
    G --> H

    H --> I[Revalidation Requested]
    I --> D
```

### Transaction Status

| Status | Description |
|---|---|
| PENDING | Transaction has not completed validation |
| VALIDATED | All rules passed in the latest completed validation run |
| INVALID | One or more rules failed in the latest completed validation run |

### Validation Run Status

| Status | Description |
|---|---|
| RUNNING | Validation processing is in progress |
| COMPLETED | Validation processing completed successfully |
| FAILED | A technical failure interrupted validation processing |

A completed validation run may contain invalid transactions.

Business validation failures are different from technical processing failures.

### Rule Result Status

| Status | Description |
|---|---|
| PASSED | Individual validation rule passed |
| FAILED | Individual validation rule failed |

---

## Database Design

The current backend contains five primary application tables.

| Table | Responsibility |
|---|---|
| source_systems | Financial source system configuration |
| ingestion_batches | Ingestion processing and audit information |
| raw_transactions | Original financial transaction records |
| transaction_validation_runs | Batch-level validation execution history |
| transaction_validation_results | Individual transaction rule outcomes |

### Entity Relationships

```mermaid
erDiagram
    SOURCE_SYSTEMS ||--o{ INGESTION_BATCHES : contains
    SOURCE_SYSTEMS ||--o{ RAW_TRANSACTIONS : originates
    INGESTION_BATCHES ||--o{ RAW_TRANSACTIONS : includes
    INGESTION_BATCHES ||--o{ TRANSACTION_VALIDATION_RUNS : undergoes
    TRANSACTION_VALIDATION_RUNS ||--o{ TRANSACTION_VALIDATION_RESULTS : produces
    RAW_TRANSACTIONS ||--o{ TRANSACTION_VALIDATION_RESULTS : receives
```

### Data Integrity

- UUID-based entity identifiers.
- Foreign key relationships.
- Database uniqueness constraints.
- Indexed lookup fields.
- Decimal-based financial amounts.
- Timezone-aware timestamps.
- JSONB storage for original transaction payloads.
- Unique validation results per run, transaction, and rule.

### Validation Auditability

Each validation execution creates a separate validation run.

Individual rule results are associated with both the validation run
and the corresponding raw transaction.

Revalidation preserves previous execution history while updating
the transaction status according to the latest completed run.

Original financial transaction data remains unchanged during validation.

---

## Concurrency and Transaction Integrity

ReconIQ uses database-level mechanisms to protect transaction processing
against concurrent requests.

### Payment Ingestion

- Database uniqueness constraints.
- Source-system-level idempotency keys.
- Request payload hashing.
- Duplicate transaction protection.
- Atomic ingestion processing.

### Transaction Validation

- PostgreSQL row-level locking using SELECT FOR UPDATE.
- Serialization of validation runs for the same ingestion batch.
- Independent locking for different ingestion batches.
- Atomic persistence of validation results and transaction statuses.
- Rollback of partial changes when validation encounters a technical failure.

Failed revalidation attempts preserve the transaction status and
results from previous completed validation runs.

Failed validation run recording is performed separately after rollback
and is best-effort if the database is unavailable.

---

## REST API

FastAPI provides interactive API documentation through Swagger UI.

### Source System Management

Supports source system registration, retrieval, activation,
and deactivation.

### Payment Ingestion

| Method | Endpoint | Description |
|---|---|---|
| POST | /api/v1/ingestion/batches | Ingest payment transactions |
| GET | /api/v1/ingestion/batches | Retrieve ingestion batches |
| GET | /api/v1/ingestion/batches/{batch_id} | Retrieve batch details |

### Transaction Validation

| Method | Endpoint | Description |
|---|---|---|
| POST | /api/v1/validation/batches/{batch_id}/run | Execute batch validation |
| GET | /api/v1/validation/batches/{batch_id}/summary | Retrieve latest validation run |
| GET | /api/v1/validation/transactions/{transaction_id} | Retrieve transaction validation history |

### Validation API Behaviour

| HTTP Status | Description |
|---|---|
| 200 | Validation information retrieved successfully |
| 201 | Validation run completed and created |
| 404 | Requested batch or transaction does not exist |
| 409 | Ingestion batch is not ready for validation |
| 422 | Invalid API request |
| 500 | Unexpected technical processing failure |

Individual business rule failures do not result in an HTTP 500 response.

Refer to Swagger UI for the complete endpoint list,
request schemas, and response schemas.

---

## Repository Structure

```text
ReconIQ/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   │   ├── source_system.py
│   │   │   ├── ingestion_batch.py
│   │   │   ├── raw_transaction.py
│   │   │   ├── transaction_validation_run.py
│   │   │   └── transaction_validation_result.py
│   │   ├── modules/
│   │   │   ├── source_systems/
│   │   │   ├── ingestion/
│   │   │   └── validation/
│   │   │       ├── repository.py
│   │   │       ├── router.py
│   │   │       ├── rules.py
│   │   │       ├── schemas.py
│   │   │       └── service.py
│   │   └── main.py
│   ├── migrations/
│   │   ├── versions/
│   │   └── env.py
│   ├── tests/
│   │   ├── helpers/
│   │   ├── conftest.py
│   │   ├── test_validation_rules.py
│   │   ├── test_validation_service.py
│   │   ├── test_validation_api.py
│   │   └── test_validation_concurrency.py
│   ├── alembic.ini
│   └── requirements.txt
├── .gitignore
└── README.md
```

The structure above highlights the primary backend components
and is not an exhaustive listing of every repository file.

---

## Getting Started

### Prerequisites

- Python 3.14
- Docker and Docker Compose
- Git

### Clone the Repository

```bash
git clone https://github.com/avdhutworks/ReconIQ.git
cd ReconIQ
```

### Backend Setup

```bash
cd backend

python3 -m venv .venv

source .venv/bin/activate

python -m pip install -r requirements.txt
```

Configure the required local environment variables using the
project's environment example or configuration documentation.

Never commit real credentials or confidential information.

### Start PostgreSQL

```bash
docker compose up -d db
```

Verify the database container:

```bash
docker compose ps
```

### Apply Database Migrations

```bash
alembic upgrade head
```

Verify the current migration revision:

```bash
alembic current
```

Check database schema consistency:

```bash
alembic check
```

### Run the Backend

```bash
uvicorn app.main:app --reload
```

### API Documentation

| Resource | URL |
|---|---|
| Swagger UI | http://127.0.0.1:8000/docs |
| ReDoc | http://127.0.0.1:8000/redoc |
| OpenAPI Specification | http://127.0.0.1:8000/openapi.json |

---

## Automated Testing

ReconIQ uses pytest for automated unit, service, API,
integration, regression, and concurrency testing.

Database-backed tests execute against a dedicated PostgreSQL
test database named reconiq_test.

Safety mechanisms prevent automated tests from accidentally
using the development database.

The test infrastructure includes:

- Dedicated test database configuration.
- Database availability checks.
- Automatic Alembic migration execution.
- Transaction-based test isolation.
- Savepoint-based session management.
- Independent sessions for concurrency testing.
- Database cleanup after test execution.

### Test Suite Results

| Test Category | Passed |
|---|---:|
| Existing regression tests | 52 |
| Validation rule tests | 37 |
| Validation service tests | 17 |
| Validation API tests | 19 |
| Validation concurrency tests | 4 |
| Total | 129 |

### Test Growth

```mermaid
xychart-beta
    title "Automated Test Suite Growth"
    x-axis ["Phase 4", "Phase 5"]
    y-axis "Automated Tests" 0 --> 140
    bar [52, 129]
```

Phase 5 introduced 77 additional automated tests.

### Run All Tests

Ensure PostgreSQL is running and the dedicated test database
is available before executing the test suite.

```bash
python -m pytest -v
```

### Run Validation Tests

```bash
python -m pytest \
    tests/test_validation_rules.py \
    tests/test_validation_service.py \
    tests/test_validation_api.py \
    tests/test_validation_concurrency.py -v
```

### Run Concurrency Tests

```bash
python -m pytest \
    tests/test_ingestion_concurrency.py \
    tests/test_validation_concurrency.py -v
```

### Repeated Concurrency Verification

| Test Suite | Iterations | Test Executions | Result |
|---|---:|---:|---|
| Validation concurrency | 10 | 40 | Passed |
| Combined ingestion and validation concurrency | 5 | 55 | Passed |
| Total | 15 | 95 | Passed |

No intermittent failures were observed during these repeated executions.

These results represent concurrency verification under the tested
scenarios, not production load or stress testing.

---

## Code Coverage

The Phase 5 backend achieved the following combined
statement and branch coverage results:

| Component | Coverage |
|---|---:|
| Overall backend | 94% |
| Validation module | 98% |
| Validation rules | 100% |
| Validation repository | 100% |
| Validation router | 100% |
| Validation schemas | 100% |
| Validation service | 95% |

### Generate Coverage Report

```bash
python -m pytest \
    --cov=app \
    --cov-branch \
    --cov-report=term-missing
```

Coverage metrics indicate the extent of code exercised by tests
and do not guarantee the absence of defects.

---

## Automated Test Evidence

ReconIQ supports generating human-readable and machine-readable
test execution reports.

### Generate Complete Test Evidence

```bash
mkdir -p test-reports

python -m pytest -v \
    --junitxml=test-reports/junit-report.xml \
    --html=test-reports/test-report.html \
    --self-contained-html \
    --cov=app \
    --cov-branch \
    --cov-report=term-missing \
    --cov-report=html:test-reports/coverage \
    --cov-report=xml:test-reports/coverage.xml
```

### Generated Reports

```text
test-reports/
├── junit-report.xml
├── test-report.html
├── coverage.xml
└── coverage/
    ├── index.html
    └── ...
```

| Report | Purpose |
|---|---|
| junit-report.xml | Machine-readable test execution evidence |
| test-report.html | Human-readable test execution results |
| coverage.xml | Machine-readable code coverage metrics |
| coverage/index.html | Detailed statement and branch coverage |

### View Reports on macOS

```bash
open test-reports/test-report.html

open test-reports/coverage/index.html
```

Generated test reports are excluded from Git source control.

Future CI/CD pipelines are intended to generate and retain
these reports as build artifacts.

---

## Engineering Principles

ReconIQ is being developed with the following principles:

- Modular and maintainable architecture.
- Separation of API, service, repository, and domain logic.
- Financial data integrity.
- Idempotent transaction processing.
- Deterministic business validation.
- Explicit database transaction boundaries.
- Concurrency-safe processing.
- Auditability and historical traceability.
- Preservation of original financial transaction data.
- Automated regression testing.
- Reproducible database migrations.
- Evidence-based software quality verification.
- Responsible AI integration with human oversight.

---

## Known Limitations

- Reconciliation and matching are not implemented yet.
- Validation rules are currently defined in application code.
- Validation execution is synchronous.
- Failed validation run recording is best-effort.
- Production-scale performance and security testing are pending.
- Automated CI/CD pipelines are planned.
- A Starlette TestClient dependency deprecation warning remains
  a known maintenance item.

ReconIQ is a learning and engineering portfolio project,
not a production-ready financial processing platform.

---

## Next Milestone

### Phase 6 — Reconciliation and Matching Engine

The next phase will focus on designing and implementing
deterministic financial transaction matching.

Planned capabilities include:

- Selection of eligible validated transactions.
- Cross-source transaction comparison.
- Exact transaction matching.
- Configurable matching criteria.
- Reconciliation execution tracking.
- Matched and unmatched transaction identification.
- Reconciliation result persistence.
- Reconciliation audit history.
- Automated testing of matching scenarios.

The detailed implementation scope will be finalized
during Phase 6 design.

---

## Development Approach

ReconIQ is developed incrementally through independently
defined implementation milestones.

Each major milestone includes:

1. Requirement analysis.
2. Technical design.
3. Database design and migrations.
4. Application implementation.
5. Automated testing.
6. Concurrency and data integrity verification where applicable.
7. Documentation.
8. Git-based development and pull request review.

Development progress is also shared through a LinkedIn project series.

---

## Learning Objectives

- Apply banking and payment domain knowledge to practical engineering.
- Build maintainable Python and FastAPI backend services.
- Design reliable financial transaction processing workflows.
- Explore database concurrency and transaction management.
- Implement deterministic reconciliation strategies.
- Develop event-driven financial system integrations.
- Explore Generative AI and Agentic AI for financial investigations.
- Apply automated testing and software quality engineering practices.
- Design responsible AI-assisted workflows with human oversight.

---

## Disclaimer

ReconIQ is an independent learning and engineering portfolio project.

It is not affiliated with, endorsed by, or intended to represent
any bank, payment network, or financial institution.

Use synthetic data only.

Do not add confidential, customer, proprietary, or production
financial information to this repository.