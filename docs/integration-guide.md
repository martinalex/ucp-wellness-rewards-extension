# Integration Guide

## Overview

This guide covers integrating with WREP from three perspectives:

1. **Agents** — Discovering and applying wellness rewards at checkout
2. **Wellness Providers** — Issuing attestations
3. **Merchants** — Accepting wellness rewards

---

## Agent Integration

### Discovery

Agents discover WREP capability via the well-known endpoint:

```http
GET /.well-known/wrep-capability
```

Response:
```json
{
  "namespace": "com.wellnessai.rewards",
  "version": "0.1.0",
  "endpoints": {
    "entitlements": {
      "path": "/v1/entitlements",
      "methods": ["GET"]
    },
    "reserve": {
      "path": "/v1/entitlements/reserve",
      "methods": ["POST"]
    },
    "settle": {
      "path": "/v1/entitlements/settle",
      "methods": ["POST"]
    }
  }
}
```

### Checkout Flow

```python
async def checkout_with_wellness_rewards(user_id, cart, merchant_id):
    wrep = WREPClient(base_url="https://api.wellnessai.com")

    # 1. Discover rewards
    entitlements = await wrep.get_entitlements(
        user_id=user_id,
        status="available",
        merchant_id=merchant_id
    )

    if not entitlements:
        return await standard_checkout(cart)

    # 2. Select best reward
    best = select_best_entitlement(entitlements, cart.total)

    # 3. Reserve
    reservation = await wrep.reserve(
        entitlement_id=best.id,
        amount=min(best.value, cart.total),
        merchant_id=merchant_id,
        idempotency_key=f"reserve_{cart.id}_{best.id}"
    )

    # 4. Apply to cart
    cart.apply_discount(reservation.amount)

    # 5. Complete checkout
    order = await merchant.checkout(cart)

    # 6. Settle
    await wrep.settle(
        reservation_id=reservation.id,
        order_id=order.id,
        idempotency_key=f"settle_{order.id}"
    )

    return order
```

### Error Handling

```python
from wrep import WREPError, InsufficientBalance, ReservationExpired

try:
    reservation = await wrep.reserve(...)
except InsufficientBalance as e:
    # Offer partial redemption
    if e.available > 0:
        reservation = await wrep.reserve(amount=e.available, ...)
except WREPError as e:
    # Proceed without rewards
    logger.warning(f"WREP unavailable: {e}")
    return await standard_checkout(cart)
```

---

## Wellness Provider Integration

### Issuing Attestations

Wellness providers (e.g., VeloIntel) issue attestations after verified activity.

```python
from datetime import datetime, timedelta
import jwt

def issue_attestation(user_id, claim_type, activity_ref):
    attestation = {
        "attestation_id": generate_uuid(),
        "user_id": user_id,
        "claim_type": claim_type,
        "claim_payload": {
            "source": "strava",
            "activity_id": activity_ref
        },
        "issued_at": datetime.utcnow().isoformat(),
        "expires_at": (datetime.utcnow() + timedelta(days=90)).isoformat()
    }

    # Sign with provider's private key
    attestation["signature"] = jwt.encode(
        attestation,
        PRIVATE_KEY,
        algorithm="RS256"
    )

    return attestation
```

### Minting Entitlements

After issuing attestation, mint to WREP:

```python
async def mint_entitlement(attestation):
    response = await wrep_client.post(
        "/v1/entitlements/mint",
        json={
            "attestation": attestation,
            "idempotency_key": f"mint_{attestation['attestation_id']}"
        }
    )

    return response.json()["entitlement"]
```

### Key Management

1. Generate RSA key pair (2048-bit minimum)
2. Publish public key at `/.well-known/jwks.json`
3. Register with WREP as trusted provider
4. Rotate keys annually

---

## Merchant Integration

### Accepting Wellness Rewards

Merchants accept WREP rewards through their existing checkout integration.

```python
# In merchant checkout handler
def process_wrep_discount(reservation_id, order_total):
    # Agent has already reserved entitlement
    # Merchant applies discount and reports to agent

    discount = get_reservation_amount(reservation_id)
    final_total = order_total - discount

    return {
        "order_total": order_total,
        "discount_applied": discount,
        "final_total": final_total,
        "reservation_id": reservation_id
    }
```

### Settlement Notification

Merchants receive settlement confirmation:

```json
{
  "event": "settlement.completed",
  "settlement_id": "settle_abc123",
  "order_id": "order_xyz789",
  "amount_applied": 500,
  "merchant_id": "merchant_grocery_co"
}
```

### Reconciliation

WREP provides daily reconciliation reports:

```csv
settlement_id,order_id,amount_applied,settled_at
settle_abc123,order_xyz789,500,2026-01-20T12:10:00Z
settle_def456,order_uvw123,1000,2026-01-20T14:30:00Z
```

---

## SDKs

### Python

```bash
pip install wrep-client
```

```python
from wrep import WREPClient

client = WREPClient(
    base_url="https://api.wellnessai.com",
    api_key="your_api_key"
)
```

### JavaScript/TypeScript

```bash
npm install @wellnessai/wrep-client
```

```typescript
import { WREPClient } from '@wellnessai/wrep-client';

const client = new WREPClient({
  baseUrl: 'https://api.wellnessai.com',
  apiKey: 'your_api_key'
});
```

---

## Testing

### Sandbox Environment

```
Base URL: https://sandbox.api.wellnessai.com
```

Sandbox features:
- No real entitlements created
- All attestations accepted (no signature verification)
- Test user IDs: `test_user_*`
- Test merchant IDs: `test_merchant_*`

### Test Attestations

```bash
# Generate test attestation
curl -X POST https://sandbox.api.wellnessai.com/v1/demo/seed \
  -d '{"user_id": "test_user_123"}'
```

---

## Webhooks

### Available Events

| Event | Trigger |
|-------|---------|
| `entitlement.minted` | New entitlement created |
| `entitlement.reserved` | Entitlement reserved for checkout |
| `entitlement.settled` | Reservation settled |
| `entitlement.expired` | Entitlement TTL reached |

### Webhook Payload

```json
{
  "event": "entitlement.settled",
  "timestamp": "2026-01-20T12:10:00Z",
  "data": {
    "settlement_id": "settle_abc123",
    "entitlement_id": "ent_def456",
    "order_id": "order_xyz789",
    "amount_applied": 500
  }
}
```

### Webhook Security

- Signed with HMAC-SHA256
- Signature in `X-WREP-Signature` header
- Verify signature before processing

---

## Support

- Documentation: https://docs.wellnessai.com/wrep
- API Status: https://status.wellnessai.com
- Support: support@wellnessai.com
