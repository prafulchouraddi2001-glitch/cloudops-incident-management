# CloudOps System Architecture

## 1. Architectural Style

CloudOps initially uses a **modular monolith**.

The application is divided into modules with explicit responsibilities. The API, business logic, persistence, and background processing are separated without introducing independently deployed microservices.

This approach keeps the initial system manageable while allowing individual modules to evolve independently.

## 2. Main Components

### FastAPI Application
- HTTP API and request validation.
- Authentication and authorization.
- Service and incident management.
- Integration endpoints.
- Application health and metrics endpoints.

### PostgreSQL
- Persistent operational data.
- User and role information.
- Services and health-check history.
- Alerts and incidents.
- Notifications and audit records.

### Redis
- Celery message broker.
- Optional application caching.
- Task result backend where required.

### Celery Beat
- Schedules recurring background tasks.
- Triggers periodic health checks.
- Schedules other time-based operational jobs.

### Celery Workers
- Execute scheduled health checks.
- Process incoming alerts.
- Deliver notifications.
- Execute asynchronous operational tasks.

### Prometheus and Grafana
- Prometheus collects application and infrastructure metrics.
- Grafana provides operational dashboards.
- Metrics support performance and reliability monitoring.

## 3. Component Interaction

```mermaid
flowchart TD
    Client[API Clients]
    API[FastAPI Application]
    DB[(PostgreSQL)]
    Redis[(Redis)]
    Beat[Celery Beat Scheduler]
    Worker[Celery Workers]
    Target[Registered Services]
    Prom[Prometheus]
    Grafana[Grafana]

    Client --> API
    API --> DB
    API --> Redis

    Beat --> Redis
    Redis --> Worker

    Worker --> DB
    Worker --> Target
    Worker --> Redis

    Prom -->|Scrapes metrics| API
    Prom -->|Scrapes metrics| Worker
    Prom --> Grafana
```

## 4. Application Module Responsibilities

| Module | Responsibility |
|---|---|
| API | HTTP routes, request validation and response handling |
| Core | Configuration, security, logging and shared infrastructure |
| Models | SQLAlchemy database models |
| Schemas | Request and response validation |
| Services | Business rules and application workflows |
| Repositories | Database access and persistence operations |
| Workers | Background task definitions and execution |

## 5. Background Processing

Celery handles asynchronous operations using Redis as its message broker.

Celery Beat schedules recurring tasks, while Celery workers execute them.

Initial background tasks include:

- Periodic service health checks.
- Alert processing and deduplication.
- Notification delivery.
- Retry handling for failed asynchronous operations.

## 6. Monitoring and Observability

Prometheus collects metrics exposed by the application and relevant infrastructure components.

Grafana uses Prometheus as a data source for dashboards.

Initial monitoring objectives include:

- API request count and latency.
- Application error rates.
- Background task execution and failures.
- Health-check success and failure rates.
- Incident and alert activity.

## 7. Deployment Evolution

The initial development environment uses Docker Compose to run the application and supporting infrastructure.

Later deployment stages introduce:

- Kubernetes for container orchestration.
- AWS for cloud infrastructure.
- Terraform for infrastructure provisioning.
- CI/CD automation for repeatable deployments.
- Prometheus and Grafana for operational monitoring.

## 8. Design Status

This document describes the system architecture, implementation status, and planned deployment evolution. Components are marked implemented only after development and testing.
## 9. Dhyasora AWS Deployment Architecture

The planned AWS deployment uses a single EC2 instance running the existing
application stack through Docker Compose.

### 9.1 Deployment Components

| Component | Planned configuration |
|---|---|
| Cloud provider | AWS |
| Region | Asia Pacific (Mumbai), ap-south-1 |
| Compute | EC2, t3.small |
| Operating system | Amazon Linux 2023 |
| Container runtime | Docker |
| Application orchestration | Docker Compose |
| Persistent storage | Encrypted 8 GiB gp3 root volume |
| Infrastructure provisioning | Terraform |
| Instance administration | AWS Systems Manager (SSM) |

### 9.2 Network and Security

- The EC2 instance is placed in the selected default VPC subnet.
- The instance receives a public IPv4 address for outbound connectivity.
- The security group has no inbound rules in the initial private deployment.
- Outbound connectivity is permitted for required external services.
- SSH access is not configured; instance administration is intended to use
  AWS Systems Manager.
- EC2 metadata access requires IMDSv2.

The public IPv4 address does not mean the application is publicly accessible:
the security group does not permit inbound application traffic.

### 9.3 Infrastructure Management

Terraform manages the proposed AWS resources:

- EC2 security group.
- EC2 instance and encrypted root volume.
- IAM role and instance profile.
- AWS Systems Manager managed-instance permissions.

Resource names and tags use the Dhyasora project identity and the dev
environment.

### 9.4 Deployment Boundary

The AWS infrastructure configuration is currently a Terraform plan only.
No Dhyasora AWS resources have been provisioned.

Application installation, Docker deployment, environment configuration,
and production traffic routing remain future deployment tasks.

The initial deployment intentionally avoids public application access.
A domain, TLS configuration, and an approved ingress design are required
before considering external application access.

## 10. Implementation and Deployment Status

The local Docker Compose and Kubernetes development deployments have been
implemented and validated.

The AWS infrastructure configuration has been written and validated with
Terraform. Its current plan proposes five resources for creation, with no
changes or deletions. This does not mean those resources have been deployed.

The AWS application deployment and external access configuration remain
pending.
