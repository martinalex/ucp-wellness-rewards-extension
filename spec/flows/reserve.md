# Reserve Flow: Hold for Checkout

## Overview

Agents reserve entitlements during checkout to prevent double-spend. Reservations have a TTL and auto-cancel if not settled.

## Sequence Diagram

```
┌─────────────┐          ┌─────────────┐          ┌─────────────┐
│    Agent    │          │    WREP     │          │  Merchant   │
│             │          │   Service   │          │   Checkout  │
└──────┬──────┘          └──────┬──────┘          └──────┬──────┘
       │                        │                        │
       │  POST /entitlements/reserve                     │
       │  { entitlement_id, amount, merchant_id }        │
       │───────────────────────▶│                        │
       │                        │                        │
       │                        │  Check availability    │
       │                        │─────────┐              │
       │                        │         │              │
       │                        │◀────────┘              │
       │                        │                        │
       │                        │  Create reservation    │
       │                        │─────────┐              │
       │                        │         │              │
       │                        │◀────────┘              │
       │                        │                        │
       │  { reservation_id, expires_at }                 │
       │◀───────────────────────│                        │
       │                        │                        │
       │  Apply discount to cart                         │
       │────────────────────────────────────────────────▶│
       │                        │                        │
```

## Request

```http
POST /v1/entitlements/reserve
Content-Type: application/json
Authorization: Bearer <token>
Idempotency-Key: <unique-key>
```

```json
{
  "entitlement_id": "ent_def456",
  "amount": 500,
  "merchant_id": "merchant_grocery_co",
  "agent_id": "agent_checkout_001",
  "ttl_seconds": 900,
  "idempotency_key": "reserve_order123_ent_def456"
}
```

### Parameters

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `entitlement_id` | string | Yes | Entitlement to reserve |
| `amount` | number | Yes | Amount to reserve (can be partial) |
| `merchant_id` | string | Yes | Merchant where redemption will occur |
| `agent_id` | string | No | Agent making the reservation |
| `ttl_seconds` | integer | No | Reservation TTL (default 900 = 15 min) |
| `idempotency_key` | string | Yes | Client-provided key for safe retries |

## Response (Success)

```http
HTTP/1.1 201 Created
Content-Type: application/json
```

```json
{
  "reservation": {
    "reservation_id": "res_xyz789",
    "entitlement_id": "ent_def456",
    "amount": 500,
    "status": "active",
    "merchant_id": "merchant_grocery_co",
    "agent_id": "agent_checkout_001",
    "created_at": "2026-01-20T12:00:00Z",
    "expires_at": "2026-01-20T12:15:00Z"
  },
  "entitlement_remaining": 0
}
```

## Response (Partial Reserve)

If entitlement has 500 points but agent requests 300:

```json
{
  "reservation": {
    "reservation_id": "res_xyz789",
    "entitlement_id": "ent_def456",
    "amount": 300,
    "status": "active",
    "merchant_id": "merchant_grocery_co",
    "created_at": "2026-01-20T12:00:00Z",
    "expires_at": "2026-01-20T12:15:00Z"
  },
  "entitlement_remaining": 200
}
```

## Response (Error - Insufficient Balance)

```http
HTTP/1.1 400 Bad Request
Content-Type: application/json
```

```json
{
  "error_code": "insufficient_balance",
  "message": "Requested amount exceeds available balance",
  "details": {
    "requested": 500,
    "available": 200,
    "entitlement_id": "ent_def456"
  }
}
```

## Response (Error - Merchant Not Allowed)

```http
HTTP/1.1 403 Forbidden
Content-Type: application/json
```

```json
{
  "error_code": "merchant_not_allowed",
  "message": "Entitlement cannot be redeemed at this merchant",
  "details": {
    "merchant_id": "merchant_electronics",
    "allowed_merchants": ["merchant_grocery_co", "merchant_pharmacy"]
  }
}
```

## Error Codes

| Code | Description |
|------|-------------|
| `insufficient_balance` | Not enough value in entitlement |
| `entitlement_not_found` | Entitlement doesn't exist |
| `already_reserved` | Entitlement is currently reserved |
| `merchant_not_allowed` | Entitlement restricted to other merchants |
| `entitlement_expired` | Entitlement has expired |

## TTL and Expiration

- Default TTL: 15 minutes (900 seconds)
- Max TTL: 60 minutes (3600 seconds)
- Expired reservations auto-cancel and release the hold
- Background job cleans up expired reservations

## Concurrent Reservations

- Only ONE active reservation per entitlement at a time
- If existing reservation is active, new reserve request fails
- Agent should cancel existing reservation before creating new one

## Cancel Reservation

```http
POST /v1/entitlements/cancel
Content-Type: application/json
Authorization: Bearer <token>
```

```json
{
  "reservation_id": "res_xyz789"
}
```

Response:

```json
{
  "reservation": {
    "reservation_id": "res_xyz789",
    "status": "cancelled",
    "cancelled_at": "2026-01-20T12:05:00Z"
  }
}
```
