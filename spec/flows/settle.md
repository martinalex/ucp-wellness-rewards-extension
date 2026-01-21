# Settle Flow: Complete Redemption

## Overview

After successful checkout, agents settle reservations to finalize redemption. This marks the entitlement as used and creates an audit record.

## Sequence Diagram

```
┌─────────────┐          ┌─────────────┐          ┌─────────────┐
│  Merchant   │          │    Agent    │          │    WREP     │
│   Checkout  │          │             │          │   Service   │
└──────┬──────┘          └──────┬──────┘          └──────┬──────┘
       │                        │                        │
       │  Order confirmed       │                        │
       │  order_id: order_123   │                        │
       │───────────────────────▶│                        │
       │                        │                        │
       │                        │  POST /entitlements/settle
       │                        │  { reservation_id, order_id }
       │                        │───────────────────────▶│
       │                        │                        │
       │                        │                        │  Validate reservation
       │                        │                        │─────────┐
       │                        │                        │         │
       │                        │                        │◀────────┘
       │                        │                        │
       │                        │                        │  Create settlement
       │                        │                        │─────────┐
       │                        │                        │         │
       │                        │                        │◀────────┘
       │                        │                        │
       │                        │  { settlement_id }     │
       │                        │◀───────────────────────│
       │                        │                        │
```

## Request

```http
POST /v1/entitlements/settle
Content-Type: application/json
Authorization: Bearer <token>
Idempotency-Key: <unique-key>
```

```json
{
  "reservation_id": "res_xyz789",
  "order_id": "order_123",
  "amount_applied": 500,
  "idempotency_key": "settle_order123_res_xyz789"
}
```

### Parameters

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `reservation_id` | string | Yes | Reservation to settle |
| `order_id` | string | Yes | Merchant order ID for audit |
| `amount_applied` | number | No | Actual amount applied (must be <= reserved) |
| `idempotency_key` | string | Yes | Client-provided key for safe retries |

## Response (Success)

```http
HTTP/1.1 200 OK
Content-Type: application/json
```

```json
{
  "settlement": {
    "settlement_id": "settle_abc123",
    "reservation_id": "res_xyz789",
    "entitlement_id": "ent_def456",
    "order_id": "order_123",
    "amount_applied": 500,
    "settled_at": "2026-01-20T12:10:00Z"
  },
  "entitlement": {
    "entitlement_id": "ent_def456",
    "status": "settled",
    "value_remaining": 0
  }
}
```

## Response (Partial Settlement)

If reserved 500 but only applied 300:

```json
{
  "settlement": {
    "settlement_id": "settle_abc123",
    "reservation_id": "res_xyz789",
    "entitlement_id": "ent_def456",
    "order_id": "order_123",
    "amount_applied": 300,
    "settled_at": "2026-01-20T12:10:00Z"
  },
  "entitlement": {
    "entitlement_id": "ent_def456",
    "status": "available",
    "value_remaining": 200
  },
  "note": "Partial settlement - 200 points returned to available balance"
}
```

## Response (Error - Reservation Expired)

```http
HTTP/1.1 400 Bad Request
Content-Type: application/json
```

```json
{
  "error_code": "reservation_expired",
  "message": "Reservation has expired and was auto-cancelled",
  "details": {
    "reservation_id": "res_xyz789",
    "expired_at": "2026-01-20T12:15:00Z"
  }
}
```

## Response (Error - Already Settled)

```http
HTTP/1.1 409 Conflict
Content-Type: application/json
```

```json
{
  "error_code": "already_settled",
  "message": "Reservation has already been settled",
  "details": {
    "reservation_id": "res_xyz789",
    "settlement_id": "settle_abc123",
    "settled_at": "2026-01-20T12:10:00Z"
  }
}
```

## Error Codes

| Code | Description |
|------|-------------|
| `reservation_not_found` | Reservation doesn't exist |
| `reservation_expired` | Reservation TTL exceeded |
| `already_settled` | Reservation was already settled |
| `amount_exceeds_reserved` | amount_applied > reserved amount |
| `reservation_cancelled` | Reservation was cancelled |

## Idempotency

- Same `idempotency_key` + same `reservation_id` → returns existing settlement
- Safe to retry on network errors
- Keys expire after 24 hours

## Audit Trail

Settlements create permanent audit records:

```json
{
  "audit_record": {
    "event_type": "entitlement.settled",
    "timestamp": "2026-01-20T12:10:00Z",
    "user_id": "u_456",
    "entitlement_id": "ent_def456",
    "reservation_id": "res_xyz789",
    "settlement_id": "settle_abc123",
    "order_id": "order_123",
    "merchant_id": "merchant_grocery_co",
    "amount_applied": 500,
    "source_attestation_id": "att_abc123"
  }
}
```

## Failed Checkout Handling

If checkout fails after reservation but before settlement:

1. **Do nothing** - reservation will auto-expire after TTL
2. **Explicit cancel** - agent calls `/entitlements/cancel` to release immediately

```http
POST /v1/entitlements/cancel
```

```json
{
  "reservation_id": "res_xyz789",
  "reason": "checkout_failed"
}
```

## Complete Agent Flow Example

```python
# Full checkout flow with WREP
async def checkout_with_wellness_rewards(user_id, cart, merchant_id):
    # 1. Discover available rewards
    entitlements = await wrep.get_entitlements(
        user_id=user_id,
        status="available",
        merchant_id=merchant_id
    )

    if not entitlements:
        return await standard_checkout(cart)

    # 2. Select best entitlement
    best = select_best_entitlement(entitlements, cart.total)

    # 3. Reserve
    reservation = await wrep.reserve(
        entitlement_id=best.entitlement_id,
        amount=min(best.value, cart.total),
        merchant_id=merchant_id,
        idempotency_key=f"reserve_{cart.id}_{best.entitlement_id}"
    )

    # 4. Apply to cart
    cart.apply_discount(reservation.amount)

    try:
        # 5. Complete checkout
        order = await merchant.checkout(cart)

        # 6. Settle
        settlement = await wrep.settle(
            reservation_id=reservation.reservation_id,
            order_id=order.id,
            idempotency_key=f"settle_{order.id}_{reservation.reservation_id}"
        )

        return order

    except CheckoutError:
        # 7. Cancel on failure (optional - will auto-expire)
        await wrep.cancel(reservation.reservation_id)
        raise
```
