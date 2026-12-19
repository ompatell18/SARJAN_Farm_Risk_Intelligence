# 07 · API authentication examples

PowerShell, with `.env` loaded into the session (see 06). Base URLs: Keycloak `http://localhost:8180`,
Core API `http://127.0.0.1:8080`.

## Get a token (development CLI client)

```powershell
$tok = (Invoke-RestMethod -Method Post -Uri "http://localhost:8180/realms/kshetrapal/protocol/openid-connect/token" -Body @{ grant_type="password"; client_id="kshetrapal-dev-cli"; username="dev-officer"; password=$env:KSHETRAPAL_DEV_OFFICER_PASSWORD }).access_token
```

```powershell
$h = @{ Authorization = "Bearer $tok" }
```

Tokens live for 5 minutes; request a new one when calls start returning 401 `INVALID_TOKEN`. Browsers (the
future frontend) use `kshetrapal-web` with Authorization Code + PKCE instead; the password grant is for local
tooling only.

## Who am I

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8080/api/v1/me" -Headers $h
```

```json
{ "subject": "5b0c…-uuid", "username": "dev-officer", "roles": ["LOAN_OFFICER"], "tokenExpiresAt": "2026-…Z" }
```

## Officer: register, assess, decide

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8080/api/v1/parcels" -Headers $h -ContentType "application/json" -Body '{"parcelId":"SYN-PB-LDH-000001","boundaryWkt":"POLYGON((75.8 30.9, 75.801 30.9, 75.801 30.901, 75.8 30.901, 75.8 30.9))","stateName":"Punjab","districtName":"Ludhiana","soilType":"ALLUVIAL"}'
```

```powershell
$a = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8080/api/v1/assessments" -Headers $h -ContentType "application/json" -Body '{"parcelId":"SYN-PB-LDH-000001","loanTerms":{"loanAmountInr":55000,"loanToSofRatio":1.1,"financedCrop":"WHEAT"}}'
```

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8080/api/v1/assessments/$($a.assessmentId)/decision" -Headers $h -ContentType "application/json" -Body '{"decision":"REFER_FOR_REVIEW","comments":"Needs field visit"}'
```

The response's `officerId` is your Keycloak `sub`, with `officerVerified: true`. **Do not send `officerId`.**
If you do and it is not your own `sub` or username, the API answers:

```json
{ "status": 403, "code": "OFFICER_IDENTITY_MISMATCH", "detail": "officerId does not match the authenticated user; …" }
```

## Manager, analyst, admin

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8080/api/v1/decisions?override=true" -Headers $managerHeaders
```

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8080/api/v1/model-info" -Headers $analystHeaders
```

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8080/api/v1/audit-events?eventType=ACCESS_DENIED&size=20" -Headers $adminHeaders
```

## Error responses

| Situation | Status | `code` |
|---|---|---|
| No `Authorization` header | 401 | `UNAUTHENTICATED` |
| Expired, malformed, wrong issuer/audience/signature | 401 | `INVALID_TOKEN` |
| Valid token, role not allowed | 403 | `ACCESS_DENIED` |
| `officerId` names someone else | 403 | `OFFICER_IDENTITY_MISMATCH` |

## curl (Git Bash)

```bash
TOKEN=$(curl -s -d grant_type=password -d client_id=kshetrapal-dev-cli -d username=dev-analyst --data-urlencode "password=$KSHETRAPAL_DEV_ANALYST_PASSWORD" http://localhost:8180/realms/kshetrapal/protocol/openid-connect/token | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8080/api/v1/model-info
```
