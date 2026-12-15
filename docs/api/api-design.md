# CloudOps API Design

## 1. API Overview

CloudOps exposes a RESTful API for cloud operations,
service monitoring, alert processing, and incident management.

The API will be implemented using FastAPI.

## 2. API Conventions

- API style: REST
- Data format: JSON
- API version prefix: /api/v1
- Authentication: JWT Bearer tokens
- Identifier format: UUID
- Timestamp format: ISO 8601 in UTC
- Content-Type: application/json
- HTTPS required in production.

## 3. HTTP Methods

- GET: Retrieve resources.
- POST: Create resources or initiate operations.
- PUT: Replace resources.
- PATCH: Partially update resources.
- DELETE: Delete resources where permitted.

## 4. Authentication and Authorization

- Users authenticate using email and password.
- Successful authentication returns a short-lived access token and a refresh token.
- Protected endpoints require a valid JWT Bearer access token.
- Refresh tokens must support rotation when used.
- Refresh tokens must be stored securely and revocable.
- Logout must revoke the active refresh-token session.
- Expired, revoked, and reused refresh tokens must be rejected.
- Role-based access control determines permitted operations.
- Initial roles: ADMIN, OPERATOR, VIEWER.
- Newly registered users must not receive administrative privileges automatically.
- Passwords and refresh tokens must never be stored in plaintext.

## 5. API Modules

### 5.1 Authentication

Base path: /api/v1/auth

- POST /register
- POST /login
- POST /refresh
- POST /logout
- GET /me

### 5.2 User Management

Base path: /api/v1/users

- POST /
- GET /
- GET /{user_id}
- PATCH /{user_id}
- DELETE /{user_id}


### 5.3 Service Management

Base path: /api/v1/services

- POST /
- GET /
- GET /{service_id}
- PATCH /{service_id}
- DELETE /{service_id}
- POST /{service_id}/reactivate


Service lifecycle rules:

- DELETE /{service_id} performs soft deactivation rather than physical deletion.
- Deactivated services must retain their historical incidents, alerts, and health-check results.
- Deactivated services must not receive new scheduled health checks.
- Only ADMIN can register or deactivate services.
- ADMIN and authorized OPERATOR users can update service configurations.
- Deactivated services can be reactivated by ADMIN.
- Only ADMIN can reactivate deactivated services.
- Reactivation sets is_active to true without deleting or recreating the service.
- Reactivating an already-active service must be idempotent.
- Successful reactivation must generate a SERVICE_REACTIVATED audit record.
- Successful reactivation returns HTTP 200 with the updated service.

### 5.4 Health Monitoring

Base path: /api/v1/services/{service_id}/health-checks

- POST /
- GET /
- GET /{check_id}
- PATCH /{check_id}
- DELETE /{check_id}
- GET /results

Health monitoring rules:

- Each health-check configuration must belong to an active registered service.
- Health checks must support configurable HTTP methods, endpoint paths, intervals, and timeouts.
- Expected HTTP status codes and failure thresholds must be configurable.
- Health checks must execute asynchronously through background workers.
- Consecutive failures must be tracked for each health-check configuration.
- A service must be marked unhealthy when its configured failure threshold is reached.
- Operational service health must be derived from health-check results and configured failure thresholds, independently of the service's administrative active status.
- Successful checks must reset the consecutive failure count.
- Every execution must create a health-check result with its status, response time, HTTP status code, and timestamp.
- Disabled health checks must not be scheduled for execution.
- Deactivated services must not receive new scheduled health checks.
- Health-check failures must generate alerts without creating duplicate incidents for the same ongoing failure.

### 5.5 Incident Management

Base path: /api/v1/incidents

- POST /
- GET /
- GET /{incident_id}
- PATCH /{incident_id}
- POST /{incident_id}/acknowledge
- POST /{incident_id}/investigate
- POST /{incident_id}/resolve
- POST /{incident_id}/close
- GET /{incident_id}/history

Incident lifecycle rules:

- Newly created incidents must start with OPEN status.
- OPEN incidents can transition to ACKNOWLEDGED.
- ACKNOWLEDGED incidents can transition to INVESTIGATING.
- INVESTIGATING incidents can transition to RESOLVED.
- RESOLVED incidents can transition to CLOSED.
- Invalid lifecycle transitions must be rejected with HTTP 409.
- Only authorized ADMIN and OPERATOR users can change incident lifecycle status.
- Every lifecycle transition must record the actor, previous status, new status, description, and timestamp.
- Incident history must be preserved in the incident_events table.
- Direct status changes through the generic PATCH endpoint must not bypass lifecycle validation.
- Resolved and CLOSED incidents cannot be reopened in the initial version.
- If the same issue occurs again after resolution or closure, a new incident must be created.
- Incident lifecycle transitions must follow the documented forward-only transition rules.

### 5.6 Alert Processing

Base path: /api/v1/alerts

- POST /ingest
- GET /
- GET /{alert_id}
- GET /{alert_id}/status

Alert ingestion security and processing rules:

- External alert submissions must use dedicated integration credentials.
- Integration credentials must be stored securely as hashes and must be revocable.
- Credential rotation must replace the previous credential hash and immediately invalidate the previous credential.
- Raw integration credentials must be displayed only once when created or rotated and must never be stored.
- Revoked integrations must remain inactive and cannot be reactivated.
- Deactivated integrations that have not been revoked may be reactivated by an authorized ADMIN.
- Each integration must be associated with an authorized service.
- Alert ingestion must validate the source, payload, severity, and service association.
- Support an Idempotency-Key header or a unique source and external_event_id combination to prevent duplicate alert processing.
- Repeated submissions of the same event must not create duplicate alerts or incidents.
- Apply rate limits to alert ingestion endpoints.
- Redact sensitive information from alert payloads before logging or displaying them.
- Return HTTP 202 when an alert is accepted for asynchronous processing.
- Preserve the original alert payload and processing outcome according to the platform's retention policy.

### 5.7 Notifications

Base path: /api/v1/notifications

- GET /
- GET /{notification_id}
- GET /incidents/{incident_id}

Notification delivery rules:

- Notifications must be generated for relevant incident lifecycle events.
- Notification delivery must execute asynchronously through background workers.
- Each delivery attempt must be recorded as a separate record in the notification_attempts table.
- The notification_deliveries table must maintain the overall delivery status and attempt_count.
- Attempt creation and the corresponding delivery attempt_count update must occur atomically.
- Failed deliveries must support configurable retry limits.
- Retries must use an appropriate delay between attempts.
- Permanent failures must be recorded without silently discarding the notification.
- Notification delivery status must be queryable through the API.
- Duplicate notifications for the same event and recipient must be prevented.
- Notification failures must not interrupt incident creation or lifecycle updates.

### 5.8 Analytics and Reporting

Base path: /api/v1/analytics

- GET /overview
- GET /services/health
- GET /incidents/summary
- GET /incidents/resolution-metrics

Analytics and reporting rules:

- Analytics endpoints must provide aggregated operational metrics.
- Service health summaries must reflect current operational health.
- Incident summaries must support filtering by severity, status, service, and date range.
- Resolution metrics must include average and median resolution time.
- Reports must support time-range filtering.
- Analytics endpoints must enforce role-based access control.
- Large result sets must use pagination where applicable.
- Analytics queries must not expose sensitive user information or secrets.

### 5.9 Audit Logs

Base path: /api/v1/audit-logs

- GET /
- GET /{audit_id}

Audit logging rules:

- Audit records must be generated for important security-sensitive operations.
- Each audit record must include the actor, action, resource type, resource ID, and timestamp.
- Audit records must capture relevant changes without storing passwords, tokens, or secrets.
- Audit records must be immutable through ordinary API operations.
- Only ADMIN users can access audit-log endpoints.
- Authentication and authorization failures must be recorded where appropriate.
- Audit-log queries must support filtering by actor, action, resource type, and date range.
- Audit-log access must itself be auditable.
- Audit records must be retained according to the platform's retention policy.

## 6. Pagination and Filtering

Collection endpoints should support pagination.

Initial query parameters:

- page
- page_size
- sort_by
- sort_order

Relevant endpoints should support filtering by:

- status
- severity
- service_id
- created_at
- date range

## 7. HTTP Status Codes

- 200: Successful request.
- 201: Resource created.
- 202: Request accepted for asynchronous processing.
- 204: Successful request with no response body.
- 400: Invalid request.
- 401: Authentication required.
- 403: Insufficient permissions.
- 404: Resource not found.
- 409: Resource conflict.
- 422: Request validation failed.
- 429: Rate limit exceeded.
- 500: Internal server error.
- 503: Service temporarily unavailable.

## 8. Error Response Format

Errors should use a consistent JSON structure.

Example:

{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "The requested resource was not found.",
    "details": [],
    "request_id": "example-request-id"
  }
}

## 9. Asynchronous Processing

- Alert ingestion must support asynchronous processing.
- Notification delivery must execute in background workers.
- Long-running operations should return HTTP 202 where appropriate.
- Processing outcomes must be queryable.
- Failed jobs must support controlled retries.

## 10. Security Requirements

- Validate all incoming request data.
- Enforce authentication and role-based authorization.
- Apply rate limiting to sensitive endpoints.
- Never expose passwords, tokens, or secrets in API responses.
- Validate incoming alert integrations.
- Restrict access to audit records.
- Use HTTPS in production.

## 11. API Documentation

FastAPI will provide interactive API documentation.

- Swagger UI: /docs
- ReDoc: /redoc
- OpenAPI schema: /openapi.json

## 12. Design Status

This is the initial API design.

Detailed request schemas, response schemas, permissions,
and endpoint implementations will be finalized during development.
