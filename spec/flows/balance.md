# Balance Flow: Query Entitlements

## Overview

Agents query a user's available entitlements before checkout to discover applicable rewards.

## Sequence Diagram

```
┌─────────────┐          ┌─────────────┐
│    Agent    │          │    WREP     │
│             │          │   Service   │
└──────┬──────┘          └──────┬──────┘
       │                        │
       │  GET /entitlements     │
       │  ?user_id=...          │
       │───────────────────────▶│
       │                        │
       │                        │  Query available
       │                        │─────────┐
       │                        │         │
       │                        │◀────────┘
       │                        │
       │  { entitlements: [...] }
       │◀───────────────────────│
       │                        │
```

## Request

```http
GET /v1/entitlements?user_id=u_456&status=available&type=points
Authorization: Bearer <token>
```

### Query Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `user_id` | string | Yes | User to query entitlements for |
| `status` | string | No | Filter by status (available, reserved, etc.) |
| `type` | string | No | Filter by type (points, discount_percent, etc.) |
| `merchant_id` | string | No | Filter to entitlements valid at this merchant |
| `min_value` | number | No | Minimum entitlement value |
| `limit` | integer | No | Max results (default 50) |
| `offset` | integer | No | Pagination offset |

## Response (Success)

```http
HTTP/1.1 200 OK
Content-Type: application/json
```

```json
{
  "entitlements": [
    {
      "entitlement_id": "ent_def456",
      "user_id": "u_456",
      "type": "points",
      "value": 500,
      "status": "available",
      "source_attestation_id": "att_abc123",
      "created_at": "2026-01-20T07:46:00Z",
      "expires_at": "2026-07-20T07:46:00Z",
      "merchant_restrictions": []
    },
    {
      "entitlement_id": "ent_ghi789",
      "user_id": "u_456",
      "type": "discount_percent",
      "value": 5,
      "status": "available",
      "source_attestation_id": "att_xyz999",
      "created_at": "2026-01-18T10:00:00Z",
      "expires_at": "2026-02-18T10:00:00Z",
      "merchant_restrictions": ["merchant_grocery_co"]
    }
  ],
  "summary": {
    "total_points": 500,
    "total_entitlements": 2,
    "types_available": ["points", "discount_percent"]
  },
  "pagination": {
    "total": 2,
    "limit": 50,
    "offset": 0,
    "has_more": false
  }
}
```

## Response (No Entitlements)

```http
HTTP/1.1 200 OK
Content-Type: application/json
```

```json
{
  "entitlements": [],
  "summary": {
    "total_points": 0,
    "total_entitlements": 0,
    "types_available": []
  },
  "pagination": {
    "total": 0,
    "limit": 50,
    "offset": 0,
    "has_more": false
  }
}
```

## Agent Discovery Flow

Agents use this endpoint during checkout to discover applicable rewards:

```python
# Agent pseudo-code for checkout
def discover_wellness_rewards(user_id, merchant_id, cart_total):
    # Query available entitlements
    response = wrep_client.get_entitlements(
        user_id=user_id,
        status="available",
        merchant_id=merchant_id
    )

    if not response.entitlements:
        return None

    # Calculate best reward to apply
    best_reward = select_best_entitlement(
        entitlements=response.entitlements,
        cart_total=cart_total
    )

    return best_reward
```

## Caching Considerations

- Agents MAY cache entitlement queries for short periods (< 60 seconds)
- Cache MUST be invalidated after reserve/settle operations
- `Cache-Control` headers indicate cacheability
