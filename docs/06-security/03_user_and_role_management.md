# 03 · User and role management

Users and role assignments live **only in Keycloak**. The Core API stores no passwords and no user table.
It records the Keycloak `sub`, the username and the roles held at the time of each decision or audit event.

## Who can manage users

* The **bootstrap admin** of the `master` realm (`KSHETRAPAL_KC_ADMIN_USERNAME` / `KSHETRAPAL_KC_ADMIN_PASSWORD`).
  This is a local break-glass account. It is not a Kshetrapal user and its tokens are rejected by the Core API
  (different issuer).
* **`dev-admin`** in realm `kshetrapal`: the Kshetrapal `ADMIN` role, plus the `realm-management` client roles
  `view-users`, `query-users`, `manage-users` and `view-realm`. It can create and edit users and assign roles
  through the admin console at `http://localhost:8180/admin/kshetrapal/console/`. It cannot change realm settings
  or clients.

The business API deliberately has **no** user-administration endpoints and does not proxy Keycloak's admin
REST API, because exposing those through the business API would widen its attack surface.

## Development users (imported)

| Username | Realm role | Password from |
|---|---|---|
| `dev-admin` | `ADMIN` (+ realm-management user admin) | `KSHETRAPAL_DEV_ADMIN_PASSWORD` |
| `dev-officer` | `LOAN_OFFICER` | `KSHETRAPAL_DEV_OFFICER_PASSWORD` |
| `dev-manager` | `CREDIT_MANAGER` | `KSHETRAPAL_DEV_MANAGER_PASSWORD` |
| `dev-analyst` | `RISK_ANALYST` | `KSHETRAPAL_DEV_ANALYST_PASSWORD` |

Emails use the reserved `.invalid` domain (`dev-officer@kshetrapal.invalid`). They are placeholders and receive no
mail. They exist because Keycloak's default required-action check refuses logins for users without an email.
No real people or credentials are involved.

## Add a user (admin console)

1. Sign in at `http://localhost:8180/admin/kshetrapal/console/` as `dev-admin`, or as the bootstrap admin in
   `master` and then switch to realm `kshetrapal`.
2. **Users → Add user**: set the username (and an email if required). Save.
3. **Credentials → Set password**: at least 12 characters, not the username. Mark it *Temporary* so the user
   must change it at first login.
4. **Role mapping → Assign role → Filter by realm roles**: pick exactly one of `ADMIN`, `LOAN_OFFICER`,
   `CREDIT_MANAGER`, `RISK_ANALYST` unless a person really holds several duties.

## Add a user (CLI, inside the container)

```powershell
docker exec -it kshetrapal-keycloak /opt/keycloak/bin/kcadm.sh config credentials --server http://localhost:8080 --realm kshetrapal --user dev-admin
docker exec -it kshetrapal-keycloak /opt/keycloak/bin/kcadm.sh create users -r kshetrapal -s username=new-officer -s enabled=true -s email=new-officer@kshetrapal.invalid
docker exec -it kshetrapal-keycloak /opt/keycloak/bin/kcadm.sh set-password -r kshetrapal --username new-officer --temporary
docker exec -it kshetrapal-keycloak /opt/keycloak/bin/kcadm.sh add-roles -r kshetrapal --uusername new-officer --rolename LOAN_OFFICER
```

`kcadm.sh` prompts for passwords, so none end up in shell history.

## Effects of role changes

Roles are read from the access token. A change therefore takes effect when the user's current token expires
(at most 5 minutes) or at the next login. To cut access immediately, disable the user or use **Sessions → Sign
out** in Keycloak; existing access tokens remain valid until they expire. The decision and audit records keep
the roles the user held when acting.
