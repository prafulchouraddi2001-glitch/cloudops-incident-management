# Dhyasora

### Operational awareness for everything you build.

**Stay aware. Stay operational.**

Dhyasora is a cloud operations and incident management platform designed to monitor registered services, execute automated health checks, process operational alerts, manage incident lifecycles, and provide visibility into service reliability.

The platform combines a REST API, asynchronous background processing, persistent operational data, notification delivery, audit logging, analytics, and infrastructure automation.

The project is built around a modular monolith architecture, with clear separation between API routes, business logic, persistence, and background workers.

> Public product identity: Dhyasora. The existing `cloudops` Python package and CloudOps runtime identifiers are retained for implementation compatibility.

---

## Features

### Authentication and authorization
- User registration and authentication.
- JWT access and refresh-token management.
- Refresh-token rotation and revocation.
- Argon2 password hashing.
- Role-based access control with ADMIN, OPERATOR, and VIEWER roles.
- Authentication and authorization audit events.

### Service management
- Register and manage monitored services.
- Update service configurations.
- Assign operators to services.
- Soft deactivation and reactivation.
- Preserve historical operational records.

### Health monitoring
- Configurable HTTP health checks.
- Asynchronous execution through Celery workers.
- Configurable intervals, timeouts, and failure thresholds.
- Health-check execution history.
- Failure detection and recovery handling.
- Automated alert generation.
- Service health summaries.

### Alert processing
- Alert ingestion and validation.
- Asynchronous alert processing.
- Duplicate-event protection.
- Alert-to-incident correlation.
- Retry tracking and recovery handling.
- Transactional outbox-based dispatch.

### Incident management
- Incident creation and tracking.
- Severity and status management.
- Controlled incident lifecycle transitions.
- Incident event history.
- Health-check-driven incident creation and recovery.
- Incident analytics and resolution metrics.

### Notifications
- Asynchronous email notification delivery.
- Notifications for relevant incident lifecycle events.
- Recipient deduplication.
- Idempotent delivery creation.
- Delivery attempt history.
- Configurable retry policies.
- Delivery status tracking.

### Audit logging
- Security-sensitive operation auditing.
- Authentication and authorization failure auditing.
- User and service activity records.
- Audit-log filtering and retrieval.
- Database-level protection against audit-log updates and deletion.

### Analytics and observability
- Service health summaries.
- Incident summaries by severity and status.
- Incident resolution metrics.
- Average and median resolution time.
- Structured application logging.
- Prometheus metrics.
- Health, database-health, and readiness endpoints.
- Background worker observability.

---

## Architecture

Dhyasora follows a modular monolith architecture.

The FastAPI application handles HTTP requests and application workflows. PostgreSQL stores persistent data. Redis supports asynchronous messaging, and Celery workers execute background operations.

Celery Beat schedules recurring tasks such as health checks.

Prometheus collects metrics, while Grafana provides operational dashboards.

### Architecture overview

```mermaid
flowchart TD
    Client[API Clients]
    API[FastAPI Application]
    DB[(PostgreSQL)]
    Redis[(Redis)]
    Beat[Celery Beat]
    Worker[Celery Workers]
    Services[Registered Services]
    Prom[Prometheus]
    Grafana[Grafana]

    Client --> API
    API --> DB
    API --> Redis
    Beat --> Redis
    Redis --> Worker
    Worker --> DB
    Worker --> Services
    Worker --> Redis
    Prom --> API
    Prom --> Worker
    Prom --> Grafana
```

For more information, see [System Architecture](docs/architecture/system-architecture.md).

---

## Technology Stack

| Area | Technology |
|---|---|
| Language | Python 3.12+ |
| API framework | FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Database migrations | Alembic |
| Message broker | Redis |
| Background processing | Celery |
| Scheduling | Celery Beat |
| Authentication | JWT |
| Password hashing | Argon2 |
| Validation | Pydantic |
| Testing | Pytest |
| Code quality | Ruff |
| Containers | Docker |
| Local orchestration | Docker Compose |
| Container orchestration | Kubernetes |
| Cloud infrastructure | AWS |
| Infrastructure as Code | Terraform |
| Metrics | Prometheus |
| Dashboards | Grafana |
| CI | GitHub Actions |
| Deployment orchestration | Jenkins |

---

## API Overview

The API uses REST conventions, JSON responses, JWT Bearer authentication, and the `/api/v1` version prefix.

| Module | Base path | Purpose |
|---|---|---|
| Authentication | `/api/v1/auth` | Registration, login, refresh, logout, profile |
| Services | `/api/v1/services` | Service registration and management |
| Health checks | `/api/v1/services/{service_id}/health-checks` | Health-check configuration and results |
| Incidents | `/api/v1/incidents` | Incident management and history |
| Alerts | `/api/v1/alerts` | Alert retrieval and processing status |
| Analytics | `/api/v1/analytics` | Health and incident reporting |
| Audit logs | `/api/v1/audit-logs` | Audit record retrieval |

### Operational endpoints

| Endpoint | Purpose |
|---|---|
| `/health` | Application health |
| `/health/database` | Database connectivity |
| `/ready` | Application readiness |
| `/metrics` | Prometheus metrics |

Interactive API documentation is available through FastAPI's Swagger UI at `/docs` when the application is running.

For detailed endpoint conventions and authorization rules, see:

- [API Design](docs/api/api-design.md)
- [Authorization Matrix](docs/api/authorization-matrix.md)

---

## Repository Structure

```text
cloudops-incident-management/
├── .github/
│   └── workflows/
│       └── ci.yaml
├── docs/
│   ├── architecture/
│   ├── api/
│   ├── database/
│   └── requirements/
├── infrastructure/
│   ├── kubernetes/
│   └── terraform/
├── migrations/
│   └── versions/
├── scripts/
│   └── seed_roles.py
├── src/
│   └── cloudops/
│       ├── api/
│       │   ├── dependencies/
│       │   └── routes/
│       ├── core/
│       ├── models/
│       ├── repositories/
│       ├── schemas/
│       ├── services/
│       └── workers/
├── tests/
├── .dockerignore
├── .env.example
├── .gitattributes
├── .gitignore
├── alembic.ini
├── compose.yaml
├── compose.aws.yaml
├── Dockerfile
├── LICENSE
├── pyproject.toml
└── README.md
```

---

## Getting Started

### Prerequisites

Install the following:

- Python 3.12 or newer.
- Git.
- Docker and Docker Compose.
- WSL 2 with Ubuntu is suitable for Windows development.

### 1. Clone the repository

```bash
git clone https://github.com/prafulchouraddi2001-glitch/cloudops-incident-management.git

cd cloudops-incident-management
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

```bash
source .venv/bin/activate
```

### 3. Install the project

```bash
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

### 4. Configure environment variables

Create a local environment file:

```bash
cp .env.example .env
```

Update `.env` before starting the application.

At minimum, configure:

- PostgreSQL database name, username, and password.
- A strong, unique JWT secret.
- Database connection settings.
- Redis connection settings.
- SMTP settings if email notifications are required.

Generate a suitable JWT secret with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Never commit `.env` or expose credentials in source control.

### 5. Start the application stack

```bash
docker compose up --build -d
```

Docker Compose starts:

- PostgreSQL.
- Redis.
- Database migration service.
- FastAPI application.
- Celery worker.
- Celery Beat scheduler.

The migration service runs:

```bash
alembic upgrade head
```

before the API and background workers start.

### 6. Initialize default roles

After the database migrations complete, run:

```bash
python scripts/seed_roles.py
```

This creates the default ADMIN, OPERATOR, and VIEWER roles if they do not already exist.

The script is safe to run again; existing roles are retained.

### 7. Access the application

| Resource | Local address |
|---|---|
| API | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |
| ReDoc | http://localhost:8000/redoc |
| Health | http://localhost:8000/api/v1/health |
| Readiness | http://localhost:8000/api/v1/ready |
| Prometheus metrics | http://localhost:8000/metrics |

The local Compose configuration binds application and supporting-service ports to localhost.

### 8. Stop the application

```bash
docker compose down
```

This stops and removes the Compose containers and network but preserves named database and Redis volumes.

Do not use `docker compose down -v` unless you intentionally want to delete the persistent volumes and their data.

---

## Database Migrations

Dhyasora uses Alembic to manage database schema changes.

Apply migrations:

```bash
alembic upgrade head
```

Display migration history:

```bash
alembic history
```

Display the current database revision:

```bash
alembic current
```

The repository contains the initial database schema and subsequent migrations for service assignments, health-check scheduling, execution leases, alert processing, transactional outbox, notification delivery leases, and audit-log immutability.

---

## Testing and Code Quality

Run the complete test suite:

```bash
pytest
```

Run tests with coverage:

```bash
pytest --cov=cloudops --cov-report=term-missing
```

Run Ruff:

```bash
ruff check src tests scripts/seed_roles.py
```

The project has a verified test baseline of **377 passing tests**.

---

## Deployment and Infrastructure

### Docker Compose

Docker Compose is the primary local development environment and runs the API, PostgreSQL, Redis, Celery workers, and scheduler.

### Kubernetes

Kubernetes manifests are available under:

```text
infrastructure/kubernetes/
```

They cover the application components and supporting infrastructure for the development deployment.

#### Kubernetes Secret Management

Sensitive application configuration must be supplied through Kubernetes Secrets rather than hardcoded in application manifests or ConfigMaps.

The application workloads expect the following keys in the `cloudops-secrets` Secret:

| Key | Purpose |
|---|---|
| `DATABASE_URL` | Application database connection |
| `JWT_SECRET_KEY` | JWT signing secret |
| `POSTGRES_DB` | PostgreSQL database name |
| `POSTGRES_USER` | PostgreSQL username |
| `POSTGRES_PASSWORD` | PostgreSQL password |

**Generate a strong JWT secret:**

```bash
openssl rand -hex 32
```

Use the generated value for `JWT_SECRET_KEY`. Production requires at least 32 bytes and the HS256 signing algorithm.

**Provision Kubernetes Secrets:**

For a new deployment, create a temporary environment file outside the repository:

```bash
umask 077
secret_file=$(mktemp)
trap 'rm -f "$secret_file"' EXIT
vi "$secret_file"
```

Populate the file with the five required keys and their deployment-specific values. Ensure that the database connection URL uses URL-encoded credentials where necessary.

Create or update the Kubernetes Secret:

```bash
kubectl create secret generic cloudops-secrets \
  --namespace cloudops \
  --from-env-file="$secret_file" \
  --dry-run=client -o yaml \
  | kubectl apply -f -
```

The temporary file is removed when the shell exits.

Do not commit this file, print its contents in logs, or include credentials in deployment manifests. Only provision or rotate secrets during a planned deployment operation with matching database credentials and an appropriate workload restart plan.

**Production security requirements:**

- Configure Kubernetes encryption at rest for Secrets.
- Restrict Secret read and modification permissions using least-privilege RBAC.
- Use an appropriately managed secret store for production deployments.
- Restrict access to cluster administration credentials.
- Rotate application credentials using a controlled deployment procedure.

Kubernetes Secret objects are base64-encoded by default. Base64 encoding alone does not provide encryption at rest.

The local Kind development cluster currently does not have an API-server encryption provider configured. Production encryption at rest must therefore be configured separately before production use.

### AWS and Terraform

Terraform configuration is available under:

```text
infrastructure/terraform/
```

The proposed AWS architecture uses:

- Amazon EC2.
- Amazon Linux 2023.
- Docker and Docker Compose.
- Encrypted EBS storage.
- IAM instance roles.
- AWS Systems Manager.
- Amazon ECR.

**Deployment status:** The AWS Terraform configuration has been validated and a plan generated. AWS resources have not yet been provisioned. Application deployment, production configuration, and external traffic routing remain pending.

The initial AWS design intentionally keeps the application private, without inbound application access.

---

## Continuous Integration

The GitHub Actions workflow is located at:

```text
.github/workflows/ci.yaml
```

It is configured to run on pushes and pull requests.

The workflow performs:

1. Python dependency installation.
2. Ruff linting.
3. Pytest execution.
4. Docker image build validation.

Jenkins is intended for the subsequent deployment workflow. CI and deployment responsibilities remain separate.

---

## Security

Security practices implemented or incorporated into the project include:

- Password hashing using Argon2.
- JWT-based authentication.
- Refresh-token rotation and revocation.
- Role-based access control.
- Dedicated alert integration credential handling.
- Input validation and URL security checks.
- Audit logging for sensitive operations.
- Database-level audit-log immutability.
- Environment-based configuration.
- No committed production credentials.
- Non-root Docker container execution.
- Kubernetes Secret references for sensitive configuration.
- AWS instance metadata protection through IMDSv2.

Production deployments should use secure secret management, HTTPS, restricted network access, and appropriately configured SMTP credentials.

---

## Project Status

Dhyasora has progressed beyond its initial architecture and scaffolding stage.

The core application, background processing, incident management, notifications, audit logging, analytics, testing, containerization, Kubernetes development deployment, and infrastructure configuration have been implemented to varying degrees and validated.

The current verified automated test baseline is 377 passing tests.

AWS provisioning and the final cloud deployment workflow remain future work.

---

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.

Copyright (c) 2026 Praful Hanamantappa Chouraddi.