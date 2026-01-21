# Earn Flow: Attestation → Entitlement

## Overview

The earn flow converts a verified wellness attestation into a redeemable entitlement.

## Sequence Diagram

```
┌─────────────┐          ┌─────────────┐          ┌─────────────┐
│  Wellness   │          │    WREP     │          │    Rules    │
│    App      │          │   Service   │          │   Engine    │
└──────┬──────┘          └──────┬──────┘          └──────┬──────┘
       │                        │                        │
       │  POST /entitlements/mint                        │
       │  { attestation }       │                        │
       │───────────────────────▶│                        │
       │                        │                        │
       │                        │  Verify signature      │
       │                        │─────────┐              │
       │                        │         │              │
       │                        │◀────────┘              │
       │                        │                        │
       │                        │  Match rules           │
       │                        │───────────────────────▶│
       │                        │                        │
       │                        │  { rule_id, value }    │
       │                        │◀───────────────────────│
       │                        │                        │
       │                        │  Create entitlement    │
       │                        │─────────┐              │
       │                        │         │              │
       │                        │◀────────┘              │
       │                        │                        │
       │  { entitlement }       │                        │
       │◀───────────────────────│                        │
       │                        │                        │
```

## Request

```http
POST /v1/entitlements/mint
Content-Type: application/json
Authorization: Bearer <token>
Idempotency-Key: <unique-key>
```

```json
{
  "attestation": {
    "attestation_id": "att_abc123",
    "user_id": "u_456",
    "claim_type": "workout_completed",
    "claim_payload": {
      "source": "strava",
      "activity_id": "act_789"
    },
    "issued_at": "2026-01-20T07:45:00Z",
    "expires_at": "2026-04-20T07:45:00Z",
    "signature": "eyJhbGciOiJSUzI1NiIs..."
  },
  "idempotency_key": "mint_20260120_att_abc123"
}
```

## Response (Success)

```http
HTTP/1.1 201 Created
Content-Type: application/json
```

```json
{
  "entitlement": {
    "entitlement_id": "ent_def456",
    "user_id": "u_456",
    "type": "points",
    "value": 500,
    "status": "available",
    "source_attestation_id": "att_abc123",
    "created_at": "2026-01-20T07:46:00Z",
    "expires_at": "2026-07-20T07:46:00Z"
  },
  "rule_applied": {
    "rule_id": "rule_workout_500pts",
    "description": "500 points for completed workout"
  }
}
```

## Response (Error)

```http
HTTP/1.1 400 Bad Request
Content-Type: application/json
```

```json
{
  "error_code": "invalid_attestation",
  "message": "Attestation signature verification failed",
  "details": {
    "attestation_id": "att_abc123",
    "reason": "signature_invalid"
  }
}
```

## Error Codes

| Code | Description |
|------|-------------|
| `invalid_attestation` | Signature verification failed |
| `attestation_expired` | Attestation has expired |
| `duplicate_mint` | Attestation already minted (idempotency) |
| `no_matching_rule` | No issuance rule matches this attestation |
| `provider_not_trusted` | Attestation provider not in allowlist |

## Rules Engine

The rules engine matches attestations to entitlement values:

```json
{
  "rules": [
    {
      "rule_id": "rule_workout_500pts",
      "claim_type": "workout_completed",
      "conditions": {},
      "entitlement": {
        "type": "points",
        "value": 500
      }
    },
    {
      "rule_id": "rule_intensity_1000pts",
      "claim_type": "intensity_threshold_met",
      "conditions": {
        "threshold": "20min_z3_plus"
      },
      "entitlement": {
        "type": "points",
        "value": 1000
      }
    },
    {
      "rule_id": "rule_streak_5pct",
      "claim_type": "streak_achieved",
      "conditions": {
        "min_streak_length": 7
      },
      "entitlement": {
        "type": "discount_percent",
        "value": 5
      }
    }
  ]
}
```

## Idempotency

- The `idempotency_key` prevents duplicate minting
- Same key + same attestation → returns existing entitlement
- Same key + different attestation → returns error
- Keys expire after 24 hours
