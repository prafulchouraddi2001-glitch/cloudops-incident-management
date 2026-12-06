
# CloudOps Database Design

## 1. Database Technology

- Database: PostgreSQL
- ORM: SQLAlchemy
- Migration management: Alembic
- Primary key strategy: UUID
- Timestamp standard: UTC

## 2. Database Entities

### 2.1 Users

Stores platform user information.

- id: UUID, PRIMARY KEY
- email: VARCHAR(255), NOT NULL, case-insensitive UNIQUE
- password_hash: VARCHAR(255), NOT NULL
- full_name: VARCHAR(150), NOT NULL
- is_active: BOOLEAN, NOT NULL, DEFAULT TRUE
- created_at: TIMESTAMPTZ, NOT NULL
- updated_at: TIMESTAMPTZ, NOT NULL

### 2.2 Roles

Stores authorization roles.

- id: UUID, PRIMARY KEY
- name: VARCHAR(50), NOT NULL, UNIQUE
- description: TEXT, NULL

Initial roles:
- ADMIN
- OPERATOR
- VIEWER

### 2.3 User Roles

Associates users with roles.

- user_id: UUID, FOREIGN KEY to users, NOT NULL
- role_id: UUID, FOREIGN KEY to roles, NOT NULL

Composite PRIMARY KEY: user_id + role_id.

### 2.4 Refresh Token Sessions

Stores refresh-token session information for authentication, token rotation, and revocation.

- id: UUID, PRIMARY KEY
- user_id: UUID, FOREIGN KEY to users, NOT NULL
- token_hash: VARCHAR(255), NOT NULL, UNIQUE
- token_family_id: UUID, NOT NULL
- expires_at: TIMESTAMPTZ, NOT NULL
- created_at: TIMESTAMPTZ, NOT NULL
- revoked_at: TIMESTAMPTZ, NULL
- replaced_by_id: UUID, NULL, self-referencing FOREIGN KEY to refresh_token_sessions

Constraints:
- token_hash must contain only a securely generated token hash, never a plaintext refresh token.
- Each refresh token session must belong to exactly one user.
- Each token session must belong to exactly one token family.
- Replaced or revoked refresh tokens must not be accepted for authentication.
- A refresh token must not be reused after successful rotation.
- Reuse of a previously rotated token must revoke the associated token family.
- A refresh token session may reference at most one replacement session.
- Enforce a UNIQUE constraint on replaced_by_id to prevent multiple predecessor sessions from referencing the same replacement session.
- Expired, revoked, or replaced refresh tokens must not be accepted.

### 2.5 Services

Stores registered applications and services.

- id: UUID, PRIMARY KEY
- name: VARCHAR(150), NOT NULL
- slug: VARCHAR(150), NOT NULL, UNIQUE
- description: TEXT, NULL
- base_url: VARCHAR(2048), NOT NULL
- owner_id: UUID, FOREIGN KEY to users, NOT NULL
- is_active: BOOLEAN, NOT NULL, DEFAULT TRUE
- created_at: TIMESTAMPTZ, NOT NULL
- updated_at: TIMESTAMPTZ, NOT NULL

Constraints:
- Each service must belong to exactly one registered user.
- The service slug must be unique and normalized before storage.
- The base_url must be a valid absolute HTTP or HTTPS URL.
- Services must be deactivated rather than physically deleted during normal application operations.
- Deactivated services must not receive new scheduled health checks.
- Existing incidents, alerts, and historical health-check results must remain associated with the service after deactivation.

### 2.6 Health Check Configurations

Stores monitoring configurations.

- id: UUID, PRIMARY KEY
- service_id: UUID, FOREIGN KEY to services, NOT NULL
- name: VARCHAR(150), NOT NULL
- endpoint_path: VARCHAR(2048), NOT NULL
- http_method: VARCHAR(10), NOT NULL, DEFAULT GET
- expected_status_code: INTEGER, NOT NULL, DEFAULT 200
- interval_seconds: INTEGER, NOT NULL
- timeout_seconds: INTEGER, NOT NULL
- failure_threshold: INTEGER, NOT NULL, DEFAULT 3
- consecutive_failure_count: INTEGER, NOT NULL, DEFAULT 0
- is_enabled: BOOLEAN, NOT NULL, DEFAULT TRUE
- created_at: TIMESTAMPTZ, NOT NULL
- updated_at: TIMESTAMPTZ, NOT NULL

Constraints:
- interval_seconds must be greater than zero.
- timeout_seconds must be greater than zero.
- failure_threshold must be greater than zero.
- consecutive_failure_count must be zero or greater.
- expected_status_code must be between 100 and 599.
- http_method must be either GET or HEAD.
- Enforce a composite UNIQUE constraint on (id, service_id) to support health-check result references.
- Enforce a composite UNIQUE constraint on (service_id, name) so a service cannot have duplicate health-check configuration names.
- timeout_seconds must not exceed interval_seconds.
- A health-check configuration must not have multiple executions running concurrently.
- Background workers must use a distributed locking mechanism to prevent duplicate concurrent executions across worker instances.
- Consecutive failure count must increment after a failed health check.
- A successful health check must reset consecutive_failure_count to zero.

### 2.7 Health Check Results

Stores historical health-check results.

- id: UUID, PRIMARY KEY
- config_id: UUID, NULL
- service_id: UUID, FOREIGN KEY to services, NOT NULL
- status: VARCHAR(20), NOT NULL
- response_time_ms: INTEGER, NULL
- http_status_code: INTEGER, NULL
- error_message: TEXT, NULL
- checked_at: TIMESTAMPTZ, NOT NULL

Allowed status values:
- SUCCESS
- FAILURE
- TIMEOUT

Constraints:
- response_time_ms must be zero or greater when provided.
- http_status_code must be between 100 and 599 when provided.
- The result's service_id must match the service associated with config_id.
- A composite foreign key on (config_id, service_id) must reference the corresponding (id, service_id) key in health_check_configs.
- The referenced (id, service_id) combination in health_check_configs must have a UNIQUE constraint.
- When config_id is NULL, service_id must still reference a valid service.
- When a health-check configuration is physically deleted under an approved retention process, config_id must be set to NULL while service_id remains unchanged.
- The composite foreign key must use PostgreSQL column-specific ON DELETE SET NULL (config_id) behaviour.
- SUCCESS indicates that the health check received the configured expected HTTP status code.
- FAILURE indicates an unsuccessful check, including unexpected HTTP status codes or connection errors.
- TIMEOUT indicates that the health check exceeded its configured timeout.
- Health-check result records must not be modified or deleted through ordinary application operations.
- Every health-check execution must create a separate historical result record.

### 2.8 Incidents

Stores operational incidents.

- id: UUID, PRIMARY KEY
- service_id: UUID, FOREIGN KEY to services, NOT NULL
- assigned_to: UUID, nullable FOREIGN KEY to users
- title: VARCHAR(200), NOT NULL
- description: TEXT, NULL
- severity: VARCHAR(20), NOT NULL
- status: VARCHAR(30), NOT NULL
- opened_at: TIMESTAMPTZ, NOT NULL
- acknowledged_at: TIMESTAMPTZ, NULL
- resolved_at: TIMESTAMPTZ, NULL
- closed_at: TIMESTAMPTZ, NULL
- created_at: TIMESTAMPTZ, NOT NULL
- updated_at: TIMESTAMPTZ, NOT NULL

Allowed severity values:
- LOW
- MEDIUM
- HIGH
- CRITICAL

Allowed status values:
- OPEN
- ACKNOWLEDGED
- INVESTIGATING
- RESOLVED
- CLOSED


Constraints:
- Incident status and severity must use documented values.
- Every newly created incident must start with OPEN status.
- Valid status transitions are OPEN → ACKNOWLEDGED → INVESTIGATING → RESOLVED → CLOSED.
- Invalid status transitions must be rejected.
- Reopening RESOLVED or CLOSED incidents is not supported in the initial version.
- If an issue recurs after resolution or closure, a new incident must be created.
- acknowledged_at must be populated when an incident transitions to ACKNOWLEDGED and must remain unchanged afterward.
- resolved_at must be populated when an incident transitions to RESOLVED.
- closed_at must be populated when an incident transitions to CLOSED.
- Lifecycle timestamps must be consistent with the incident's status and transition history.
- resolved_at must not precede acknowledged_at when acknowledged_at is present.
- closed_at must not precede resolved_at.
- Multiple simultaneous OPEN incidents may exist for the same service.
- assigned_to may be NULL when an incident is unassigned.
- When assigned_to is populated, it must reference a valid user.
- Incident assignment and reassignment must be restricted to authorized ADMIN and OPERATOR users.
- Every lifecycle transition must create an immutable incident_events record containing the actor, previous status, new status, description, and timestamp.
- Incident history must be preserved in incident_events.
- Incident records must not be physically deleted through ordinary application operations.
- The combination (id, service_id) must have a UNIQUE constraint to support the composite foreign key from alerts.


### 2.9 Alerts

Stores incoming monitoring alerts from internal health checks and external monitoring integrations.

- id: UUID, PRIMARY KEY
- service_id: UUID, FOREIGN KEY to services, NOT NULL
- integration_id: UUID, NULL
- incident_id: UUID, NULL
- source_type: VARCHAR(20), NOT NULL
- external_event_id: VARCHAR(255), NULL
- severity: VARCHAR(20), NOT NULL
- title: VARCHAR(200), NOT NULL
- payload: JSONB, NOT NULL
- processing_status: VARCHAR(30), NOT NULL
- received_at: TIMESTAMPTZ, NOT NULL
- processed_at: TIMESTAMPTZ, NULL

Allowed source types:
- INTERNAL
- EXTERNAL

Allowed severity values:
- LOW
- MEDIUM
- HIGH
- CRITICAL

Allowed processing statuses:
- PENDING
- PROCESSING
- PROCESSED
- FAILED


Constraints:
- INTERNAL alerts must have a NULL integration_id.
- EXTERNAL alerts must reference a valid alert integration.
- An alert's service_id must match the service associated with its alert integration.
- A composite foreign key on (integration_id, service_id) must reference (id, service_id) in alert_integrations and use MATCH SIMPLE semantics so that INTERNAL alerts with a NULL integration_id are permitted.
- When integration_id is NULL, service_id must still reference a valid service.
- The composite foreign key must use ON DELETE RESTRICT to preserve alert integration provenance.
- external_event_id may be NULL for alerts without an external event identifier.
- External events must be deduplicated using integration_id and external_event_id.
- A partial unique index must enforce uniqueness on (integration_id, external_event_id) when both values are NOT NULL.
- Alert payloads must not contain integration credentials, passwords, or other secrets.
- Alert records must preserve their original payload and processing outcome.
- Enforce a CHECK constraint requiring (source_type = 'INTERNAL' AND integration_id IS NULL) OR (source_type = 'EXTERNAL' AND integration_id IS NOT NULL).
- Alert processing status must use the documented values PENDING, PROCESSING, PROCESSED, and FAILED.
- Newly ingested alerts must start with PENDING status.
- Valid processing transitions are PENDING → PROCESSING → PROCESSED or FAILED.
- FAILED alerts may return to PENDING for controlled retries.
- Concurrent workers must not process the same alert simultaneously.
- Processing must be idempotent so that retries do not create duplicate incidents or duplicate processing outcomes.
- processed_at must remain NULL while an alert is PENDING or PROCESSING.
- processed_at must be populated when processing reaches PROCESSED or FAILED.
- Alert incident associations must reference an incident belonging to the same service as the alert.
- A composite foreign key on (incident_id, service_id) must reference (id, service_id) in incidents.
- The referenced (id, service_id) combination in incidents must have a UNIQUE constraint.
- The composite incident foreign key must use ON DELETE RESTRICT.


### 2.10 Alert Integrations

Stores credentials and configuration for external monitoring systems authorized to submit alerts for a service.

- id: UUID, PRIMARY KEY
- service_id: UUID, FOREIGN KEY to services, NOT NULL
- name: VARCHAR(150), NOT NULL
- source: VARCHAR(100), NOT NULL
- credential_hash: VARCHAR(255), NOT NULL, UNIQUE
- is_active: BOOLEAN, NOT NULL, DEFAULT TRUE
- created_by: UUID, FOREIGN KEY to users, NULL
- last_used_at: TIMESTAMPTZ, NULL
- created_at: TIMESTAMPTZ, NOT NULL
- updated_at: TIMESTAMPTZ, NOT NULL
- revoked_at: TIMESTAMPTZ, NULL


Constraints:
- Enforce a composite UNIQUE constraint on (service_id, name).
- Enforce a composite UNIQUE constraint on (id, service_id) to support the composite foreign key from alerts.
- Each integration must belong to exactly one service.
- Only hashed integration credentials may be stored.
- Raw credentials must be displayed only once when created or rotated and must never be stored.
- Credential rotation must replace the previous credential hash and immediately invalidate the previous credential.
- The credential_hash must be unique across all integrations.
- Revoked integrations must not authenticate new alert submissions.
- Deactivated integrations must not accept new alert submissions.
- A revoked integration must remain inactive and must not be reactivated.
- Deactivated integrations that have not been revoked may be reactivated by an authorized ADMIN.
- When revoked_at is populated, is_active must be FALSE.
- created_by identifies the user who created the integration and may become NULL if that user is physically deleted.
- Integrations must be revoked or deactivated rather than physically deleted, preserving alert provenance.


### 2.11 Notification Deliveries

Tracks notification delivery requests generated by incident events.

- id: UUID, PRIMARY KEY
- incident_id: UUID, FOREIGN KEY to incidents, NOT NULL
- incident_event_id: UUID, NOT NULL
- channel: VARCHAR(30), NOT NULL
- recipient: VARCHAR(255), NOT NULL
- delivery_status: VARCHAR(30), NOT NULL
- attempt_count: INTEGER, NOT NULL, DEFAULT 0
- next_attempt_at: TIMESTAMPTZ, NULL
- last_attempt_at: TIMESTAMPTZ, NULL
- delivered_at: TIMESTAMPTZ, NULL
- last_error: TEXT, NULL
- created_at: TIMESTAMPTZ, NOT NULL
- updated_at: TIMESTAMPTZ, NOT NULL

Allowed delivery statuses:
- PENDING
- PROCESSING
- DELIVERED
- FAILED
- CANCELLED


Constraints:
- attempt_count must be zero or greater.
- Each delivery must be associated with an incident.
- Each notification delivery must reference the incident event that triggered it.
- The referenced incident event must belong to the same incident as incident_id.
- A composite foreign key on (incident_event_id, incident_id) must reference (id, incident_id) in incident_events.
- The composite foreign key must use ON DELETE RESTRICT to preserve incident event history.
- The referenced (id, incident_id) combination in incident_events must have a UNIQUE constraint.
- Enforce a composite UNIQUE constraint on (incident_event_id, channel, recipient) to prevent duplicate deliveries.
- Delivery status must use the documented values PENDING, PROCESSING, DELIVERED, FAILED, and CANCELLED.
- Newly created deliveries must start with PENDING status.
- Valid delivery transitions are PENDING → PROCESSING → DELIVERED or FAILED.
- FAILED deliveries may return to PENDING when another retry is permitted by the configured retry policy.
- PENDING and FAILED deliveries may transition to CANCELLED when delivery is no longer required.
- DELIVERED and CANCELLED deliveries must be treated as terminal states.
- Failed deliveries must be retried according to configurable retry limits and delays.
- Permanent failures and exhausted retries must remain recorded as FAILED.
- Concurrent workers must not process the same delivery simultaneously.
- attempt_count represents the total number of recorded delivery attempts.
- Each attempt must create a separate notification_attempts record.
- Creating a notification attempt and incrementing attempt_count must happen atomically within the same database transaction.
- last_attempt_at must be updated whenever a delivery attempt begins.
- next_attempt_at must represent the scheduled time of the next retry and must be NULL when no retry is scheduled.
- delivered_at must remain NULL until delivery succeeds and must be populated when status becomes DELIVERED.
- last_error must record the latest delivery failure and must not contain credentials or other secrets.
- Notification delivery failures must not interrupt incident creation or lifecycle updates.
- Delivery history must be preserved for troubleshooting and auditing.

### 2.12 Notification Attempts

Records each individual attempt to deliver a notification.

- id: UUID, PRIMARY KEY
- notification_delivery_id: UUID, FOREIGN KEY to notification_deliveries, NOT NULL
- attempt_number: INTEGER, NOT NULL
- status: VARCHAR(30), NOT NULL
- attempted_at: TIMESTAMPTZ, NOT NULL
- response_code: VARCHAR(50), NULL
- error_message: TEXT, NULL

Allowed statuses:
- PROCESSING
- DELIVERED
- FAILED


Constraints:
- attempt_number must be greater than zero.
- Each attempt must belong to exactly one notification delivery.
- Enforce a composite UNIQUE constraint on (notification_delivery_id, attempt_number).
- Every retry must create a new attempt record with the next sequential attempt_number for that delivery.
- Attempt numbers must be unique within a notification delivery.
- Newly created attempts must start with PROCESSING status.
- Valid attempt status transitions are PROCESSING → DELIVERED or FAILED.
- DELIVERED and FAILED attempts must be treated as terminal states.
- Each attempt must record its start time in attempted_at.
- The parent notification delivery's attempt_count must equal the total number of recorded attempt records.
- Creating an attempt and incrementing the parent delivery's attempt_count must happen atomically within the same database transaction.
- The attempt status and parent delivery status must be updated consistently when an attempt finishes.
- Previous attempt records must not be overwritten when a retry occurs.
- Attempt history must be preserved for troubleshooting and auditing.
- response_code may store the response status or provider-specific result code when available.
- error_message must record relevant failure information without exposing credentials, tokens, or other secrets.
- Attempts must not be physically deleted through ordinary application operations.
- Concurrent workers must not allocate duplicate attempt numbers for the same delivery.


### 2.13 Audit Logs

Records security-sensitive and important operational actions performed by users or system processes.

- id: UUID, PRIMARY KEY
- actor_id: UUID, FOREIGN KEY to users, NULL
- action: VARCHAR(100), NOT NULL
- resource_type: VARCHAR(100), NOT NULL
- resource_id: UUID, NULL
- metadata: JSONB, NOT NULL, DEFAULT '{}'
- request_id: VARCHAR(100), NULL
- created_at: TIMESTAMPTZ, NOT NULL


Constraints:
- actor_id may be NULL for system-generated actions.
- If an actor_id is provided, it must reference a valid user.
- If a referenced user is physically deleted under an approved process, actor_id must be set to NULL; the audit record must be preserved (ON DELETE SET NULL).
- Audit records must identify the action and resource type.
- metadata must contain a valid JSON object and must not contain passwords, tokens, credentials, or other secrets.
- request_id may be NULL; when provided, it must support correlation with the corresponding API request or background operation.
- Audit records must be generated for important security-sensitive and operational actions.
- Authentication and authorization failures must be recorded where appropriate.
- Audit-log access must itself generate an audit record.
- Audit records must not be modified or deleted through ordinary application operations.
- Audit history must be retained according to the platform's retention policy.
- Access to audit logs must be restricted to ADMIN users.
- Audit records must support investigation through actor, action, resource, request ID, and timestamp.
- Audit records must preserve historical information even when the referenced resource or actor is no longer available.

### 2.14 Incident Events

Stores the historical timeline of incident activity and status changes.

- id: UUID, PRIMARY KEY
- incident_id: UUID, FOREIGN KEY to incidents, NOT NULL
- actor_id: UUID, FOREIGN KEY to users, NULL
- event_type: VARCHAR(50), NOT NULL
- previous_status: VARCHAR(30), NULL
- new_status: VARCHAR(30), NULL
- description: TEXT, NULL
- metadata: JSONB, NOT NULL, DEFAULT '{}'
- created_at: TIMESTAMPTZ, NOT NULL


Constraints:
- Each event must belong to exactly one incident.
- incident_id must reference a valid incident and must not be changed after event creation.
- actor_id may be NULL for system-generated events.
- If a referenced user is physically deleted under an approved process, actor_id must be set to NULL; the event must be preserved (ON DELETE SET NULL).
- Status values must use the documented incident statuses.
- Status-change events must include both previous_status and new_status.
- previous_status and new_status must represent valid forward lifecycle transitions.
- Non-status events may have NULL previous_status and new_status.
- Event types must use documented event categories.
- Every incident lifecycle transition must generate an event.
- Event creation must be atomic with the corresponding incident lifecycle update.
- Event history must not be modified or deleted through ordinary application operations.
- metadata must contain a valid JSON object and must not contain passwords, tokens, credentials, or other secrets.
- Incident events must be retained according to the platform's retention policy.
- Enforce a composite UNIQUE constraint on (id, incident_id) to support notification delivery references.


## 3. Entity Relationships

- One user can own multiple services; each service has exactly one owner.
- Users and roles have a many-to-many relationship through the user_roles association table.
- One user can have multiple refresh-token sessions.
- One refresh-token session can be replaced by zero or one subsequent session.
- Each refresh-token session belongs to exactly one user.
- One service can have multiple health-check configurations.
- One service can have multiple health-check results.
- One health-check configuration can have multiple health-check results.
- Each health-check result belongs to exactly one service and may reference zero or one health-check configuration.
- One service can have multiple incidents.
- Each incident belongs to exactly one service.
- One user can be assigned multiple incidents; an incident can be assigned to zero or one user.
- One service can receive multiple alerts.
- Each alert belongs to exactly one service.
- One incident can be associated with multiple alerts.
- One alert can be associated with zero or one incident.
- One service can have multiple alert integrations.
- One user can create multiple alert integrations.
- One alert integration can submit multiple alerts.
- One alert can originate from zero or one alert integration.
- Each alert integration and its submitted alerts must belong to the same service.
- Each alert and its associated incident must belong to the same service.
- One incident can generate multiple notification deliveries.
- Each notification delivery belongs to exactly one incident.
- One notification delivery can have multiple notification attempts.
- One incident can have multiple notification attempts through its notification deliveries.
- One incident can have multiple incident events.
- Each incident event belongs to exactly one incident.
- One user can generate multiple incident events.
- One incident event can generate multiple notification deliveries.
- Each notification delivery is associated with exactly one incident event.
- The incident event and notification delivery must belong to the same incident.
- One user can generate multiple audit records.
- Audit records can have zero or one associated user actor.
- One user can create multiple alert integrations.

## 4. Indexing Strategy

Initial index candidates:

**Users and access control**
- users.email: unique index
- roles.name: unique index
- user_roles: composite primary key on (user_id, role_id)
- user_roles.role_id
- refresh_token_sessions.user_id
- refresh_token_sessions.token_family_id

**Services**
- services.slug: unique index
- services.owner_id
- services.is_active

**Health monitoring**
- health_check_configs.service_id
- health_check_configs.is_enabled
- health_check_results.service_id and checked_at (composite index)
- health_check_results (config_id, service_id): composite index
- health_check_results.checked_at

**Incidents**
- incidents.severity
- incidents.service_id
- incidents.assigned_to
- incidents.created_at
- incidents.status and created_at (composite index)

**Alerts and integrations**
- alerts.service_id
- alerts (incident_id, service_id): composite index
- alerts.processing_status
- alerts.received_at
- alert_integrations.service_id
- alert_integrations.credential_hash: unique index
- alerts (integration_id, service_id): composite index
- alert_integrations.created_by

**Notifications**
- notification_deliveries.incident_id
- notification_deliveries.created_at
- notification_deliveries.delivery_status and next_attempt_at (composite index)
- notification_deliveries (incident_event_id, incident_id): composite index
- notification_attempts: unique composite index on (notification_delivery_id, attempt_number)

**Audit and incident history**
- audit_logs.actor_id
- audit_logs.action
- audit_logs.resource_type and resource_id (composite index)
- audit_logs.request_id
- audit_logs.created_at
- incident_events.incident_id and created_at (composite index)
- incident_events.actor_id

**Alert deduplication**
- Enforce a partial unique index on alerts (integration_id, external_event_id) where both values are NOT NULL.

Indexes will be validated against actual query patterns and database performance. Avoid unnecessary indexes because they increase storage requirements and write overhead.

## 5. Data Integrity

- Use foreign keys.
- Enforce unique constraints.
- Use database transactions to ensure related database changes succeed or fail atomically.
- Incident lifecycle updates and their corresponding incident events must be committed in the same transaction.
- Notification attempt creation and the corresponding delivery attempt-count update must be committed in the same transaction.
- Preserve incident history.
- Store timestamps in UTC.
- Prevent ordinary application operations from modifying audit records.
- Implement safe alert deduplication.
- Ensure alert incident references remain valid through foreign key constraints.
- Incident records must not be physically deleted through ordinary application operations.
- Foreign keys from alerts, incident_events, and notification_deliveries to incidents must use ON DELETE RESTRICT.
- Historical alerts, incident events, and notification deliveries must retain their incident associations.
- INTERNAL alerts must have a NULL integration_id.
- EXTERNAL alerts must reference a valid alert integration.
- An alert's service_id must match the service associated with its alert integration.
- Alert integrations must be deactivated or revoked rather than physically deleted, preserving historical alert provenance.
- Database constraints must prevent invalid alert source_type and integration_id combinations.

### Database Constraints and Defaults

- Primary keys must use UUID values.
- Required fields must explicitly use NOT NULL constraints.
- Optional fields must explicitly allow NULL values.
- Boolean fields must have documented defaults where appropriate.
- Numeric thresholds, intervals, timeouts, counters, and retry counts must have appropriate CHECK constraints.
- Enumerated fields such as incident status, incident severity, health-check status, alert source type, and notification delivery status must accept only documented values.
- Email addresses must be normalized before storage and protected by case-insensitive uniqueness.
- JSON payloads and structured metadata must use PostgreSQL JSONB where appropriate.
- All timestamps must use timezone-aware TIMESTAMPTZ columns and be stored in UTC.
- Foreign-key constraints must explicitly define their deletion behavior.
- Database constraints must enforce data integrity even when records are inserted or updated outside the API.
- Application-level validation and database-level constraints must complement each other.

### Deletion and Retention Policy

### Foreign-Key Deletion Behaviour

All foreign-key relationships must explicitly define their `ON DELETE` behaviour. The following rules protect historical records and prevent accidental data loss.

| Referencing table and column | Referenced table | ON DELETE behaviour |
|---|---|---|
| user_roles.user_id | users.id | CASCADE |
| user_roles.role_id | roles.id | CASCADE |
| refresh_token_sessions.user_id | users.id | RESTRICT |
| refresh_token_sessions.replaced_by_id | refresh_token_sessions.id | RESTRICT |
| services.owner_id | users.id | RESTRICT |
| health_check_configs.service_id | services.id | RESTRICT |
| health_check_results.service_id | services.id | RESTRICT |
| health_check_results.(config_id, service_id) | health_check_configs.(id, service_id) | SET NULL (config_id only) |
| incidents.service_id | services.id | RESTRICT |
| incidents.assigned_to | users.id | SET NULL |
| alerts.service_id | services.id | RESTRICT |
| alerts.(integration_id, service_id) | alert_integrations.(id, service_id) | RESTRICT |
| alerts.(incident_id, service_id) | incidents.(id, service_id) | RESTRICT |
| alert_integrations.service_id | services.id | RESTRICT |
| alert_integrations.created_by | users.id | SET NULL |
| notification_deliveries.incident_id | incidents.id | RESTRICT |
| notification_deliveries.(incident_event_id, incident_id) | incident_events.(id, incident_id) | RESTRICT |
| notification_attempts.notification_delivery_id | notification_deliveries.id | RESTRICT |
| audit_logs.actor_id | users.id | SET NULL |
| incident_events.incident_id | incidents.id | RESTRICT |
| incident_events.actor_id | users.id | SET NULL |

**Implementation requirements:**

- CASCADE is permitted for user-role association records because they are dependent join-table records, not independent historical records.
- RESTRICT protects operational and historical records from being deleted while dependent records exist.
- SET NULL preserves historical records when an optional user association or health-check configuration is removed.
- The health-check composite foreign key must use PostgreSQL's column-specific `ON DELETE SET NULL (config_id)` behaviour so that `service_id` remains populated. This requires PostgreSQL 15 or later.
- Composite foreign keys must enforce that health-check results reference configurations belonging to the same service, alerts reference integrations and incidents belonging to the same service, and notification deliveries reference events belonging to the same incident.
- These rules must be implemented as database constraints, not only as application-level validation.
- Physical deletion of historical records remains subject to the approved retention and archival process.
- Users must be deactivated rather than physically deleted during normal platform operations.
- User deactivation must revoke all active refresh-token sessions.
- User-role assignments may be removed when their parent user or role is physically deleted.
- Services must be deactivated rather than physically deleted during normal platform operations.
- Health-check configurations must be disabled rather than physically deleted during normal operations.
- Historical health-check results must be preserved. If a health-check configuration is physically deleted under an approved retention process, the foreign key `health_check_results.config_id` must use ON DELETE SET NULL.
- Incidents must not be physically deleted while dependent historical records exist.
- Incident events and notification delivery records must be preserved.
- Alert records must remain associated with their incidents and must not be deleted or detached through ordinary application operations.
- Incident events, notification deliveries, and notification attempts must not be physically deleted through ordinary application operations.
- Historical records must only be removed through an explicitly approved retention or archival process that preserves required auditability.
- Alert integrations must be revoked or deactivated rather than physically deleted.
- Audit logs must be protected from ordinary deletion and retained according to the platform's retention policy.
- Foreign-key deletion behavior must be explicitly configured for every relationship to prevent accidental historical data loss.

## 6. Design Considerations

- Service operational health must be derived from health-check results and configured failure thresholds, independently of the service's administrative active status.
- Historical health-check data can grow rapidly.
- Implement pagination for historical records.
- Avoid storing credentials in alert payloads.
- Use database migrations for schema changes.
- Alert deduplication must be enforced by database uniqueness constraints and handled safely during concurrent submissions.
- Alert processing must be idempotent so that retries do not create duplicate incidents or processing outcomes.
- Use PostgreSQL 15 or later to support the column-specific ON DELETE SET NULL behaviour required by health-check result relationships.
- Validate incident lifecycle transitions in application logic.
- Alert workers must claim pending alerts atomically, using appropriate database locking or an equivalent concurrency-control mechanism.
- Health-check scheduling must prevent overlapping executions for the same configuration when overlap is not intended.
- Distributed health-check execution locks must use expiration, safe renewal, and safe release mechanisms.
- Concurrent health-check workers must update failure counters atomically to prevent lost updates.
- Define retry limits and failure handling for background jobs.
- Notification workers must claim deliveries atomically to prevent simultaneous processing of the same delivery.
- Ensure concurrent notification workers allocate unique attempt numbers and update delivery counters atomically.
- External notification requests cannot participate in the database transaction; use provider idempotency where supported and reconciliation for uncertain delivery outcomes.
- Notification processing must account for retries and possible duplicate external delivery attempts.

## 7. Design Status

This is the initial logical database design.

Final SQLAlchemy models, relationships, constraints, indexes, and Alembic migrations will be implemented and tested during development.
