# CloudOps Authorization Matrix

## 1. Overview

CloudOps uses Role-Based Access Control (RBAC).

Every authenticated user must have at least one assigned role.
Newly registered users receive the VIEWER role by default.
Privileged roles must be assigned by an ADMIN.
Permissions determine which operations a user can perform.

Initial roles:

- ADMIN
- OPERATOR
- VIEWER

## 2. Role Responsibilities

### 2.1 ADMIN

- Manage platform users and roles.
- Register, update, deactivate, and reactivate services.
- View and manage incidents.
- View analytics and reports.
- Access audit logs.
- Manage platform configuration.

### 2.2 OPERATOR

- View registered services.
- Manage service configurations where authorized.
- View health-check results.
- Create, acknowledge, investigate, resolve, and close incidents.
- View operational analytics.
- View notifications.

### 2.3 VIEWER

- View registered services.
- View service health information.
- View incidents and incident history.
- View operational analytics.
- View notifications.
- View alerts and alert processing status.

## 3. Permission Matrix

| Operation | ADMIN | OPERATOR | VIEWER |
|---|---|---|---|
| Manage users | Yes | No | No |
| Manage roles | Yes | No | No |
| Register services | Yes | No | No |
| Reactivate services | Yes | No | No |
| Update services | Yes | Yes | No |
| View services | Yes | Yes | Yes |
| Configure health checks | Yes | Yes | No |
| View health results | Yes | Yes | Yes |
| Create incidents | Yes | Yes | No |
| Update incident lifecycle | Yes | Yes | No |
| Assign incidents | Yes | Yes | No |
| View incidents | Yes | Yes | Yes |
| View incident history | Yes | Yes | Yes |
| View alerts | Yes | Yes | Yes |
| View alert processing status | Yes | Yes | Yes |
| Retry or reprocess failed alerts | Yes | Yes | No |
| Delete alerts | No | No | No |
| Submit external alerts | Integration authentication | Integration authentication | No |
| View notifications | Yes | Yes | Yes |
| View analytics | Yes | Yes | Yes |
| View audit logs | Yes | No | No |
| Manage platform settings | Yes | No | No |

## 4. Authorization Rules

- Authentication is required for protected endpoints.
- Every protected operation must enforce authorization.
- Users must not access resources outside their permitted scope.
- VIEWER accounts must not modify platform resources.
- OPERATOR accounts must not manage users or roles.
- ADMIN accounts have platform administration privileges.
- Alert integrations must use separate integration authentication.
- Alert records must not be directly modified or deleted through ordinary user operations.
- Alert retries and reprocessing must be restricted to ADMIN and OPERATOR.
- Sensitive information in alert payloads must be redacted before display or logging.

## 5. Audit Requirements

The platform must record important security-sensitive operations.

Examples:

- User creation and role changes.
- Service registration and configuration changes.
- Incident assignment and lifecycle transitions.
- Authentication and authorization failures.
- Platform configuration changes.

Audit records must include the actor, action, resource, and timestamp.

## 6. Implementation Strategy

Authorization will be enforced centrally through FastAPI dependencies.

The implementation will include:

- JWT authentication.
- Role-based authorization dependencies.
- Resource-level access checks.
- Consistent 401 and 403 responses.
- Audit logging for important operations.

## 7. Design Status

This is the initial authorization design.

Detailed permissions and resource ownership rules will be validated during implementation and testing.
