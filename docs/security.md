# Security Considerations

## Overview

WREP is designed with privacy and security as first-class concerns. This document outlines the security model and assumptions.

---

## Privacy Model

### Attestation-Only Verification

WREP services consume **attestations** (proof of action), not raw health data.

| Data Type | Flows to WREP | Flows to Merchants |
|-----------|---------------|-------------------|
| HRV metrics | No | No |
| Sleep scores | No | No |
| GPS data | No | No |
| Workout duration | No | No |
| **Attestation** (claim + signature) | Yes | No |
| **Entitlement** (points/discount) | Yes | Yes (amount only) |

### What Merchants See

Merchants only see:
- Entitlement type (points, discount)
- Entitlement value (e.g., 500 points)
- Settlement record

Merchants do NOT see:
- What workout was completed
- When the workout occurred
- Any health metrics
- Source attestation details

---

## Authentication

### Supported Methods

| Method | Use Case |
|--------|----------|
| OAuth 2.0 | User-authorized agent access |
| API Key | Server-to-server (wellness provider → WREP) |

### OAuth Scopes

| Scope | Permissions |
|-------|-------------|
| `rewards:read` | Query entitlements |
| `rewards:reserve` | Create reservations |
| `rewards:settle` | Settle reservations |

### Token Requirements

- Access tokens: Short-lived (1 hour)
- Refresh tokens: Available for long-running agents
- Token rotation: Required after settlement

---

## Attestation Verification

### Signature Validation

Attestations are signed by wellness providers using JWT (RS256).

```python
# Verification pseudocode
def verify_attestation(attestation):
    # 1. Check provider is in allowlist
    provider = extract_provider(attestation.signature)
    if provider not in TRUSTED_PROVIDERS:
        raise InvalidProvider()

    # 2. Verify JWT signature
    public_key = get_provider_public_key(provider)
    if not verify_jwt(attestation.signature, public_key):
        raise InvalidSignature()

    # 3. Check expiry
    if attestation.expires_at < now():
        raise AttestationExpired()

    # 4. Check for revocation
    if is_revoked(attestation.attestation_id):
        raise AttestationRevoked()

    return True
```

### Trusted Provider Registry

WREP maintains a registry of trusted attestation providers:

```json
{
  "providers": [
    {
      "id": "velointel",
      "name": "VeloIntel",
      "public_key_url": "https://velointel.com/.well-known/jwks.json",
      "claim_types": ["workout_completed", "intensity_threshold_met", "streak_achieved"]
    }
  ]
}
```

---

## Fraud Prevention

### Double-Spend Prevention

| Control | Implementation |
|---------|----------------|
| Single active reservation | Only one reservation per entitlement |
| Idempotency keys | Prevent duplicate operations |
| Atomic settle | Reservation + entitlement update in single transaction |

### Anomaly Detection

| Signal | Action |
|--------|--------|
| High reservation cancel rate | Flag account for review |
| Rapid sequential mints | Rate limit |
| Cross-device attestation velocity | Investigate |

### Rate Limits

| Endpoint | Limit |
|----------|-------|
| `/entitlements` | 1000/min |
| `/entitlements/mint` | 100/min per user |
| `/entitlements/reserve` | 100/min per user |
| `/entitlements/settle` | 100/min per user |

---

## Data Retention

| Data Type | Retention Period | Deletion |
|-----------|------------------|----------|
| Entitlements | Until settled/expired + 90 days | Soft delete, then hard delete |
| Reservations | 24 hours after settle/expire | Automatic cleanup |
| Settlements | 7 years (audit) | Retained for compliance |
| Idempotency keys | 24 hours | Automatic cleanup |

---

## Incident Response

### Attestation Key Compromise

If a wellness provider's signing key is compromised:

1. Provider notifies WREP of compromised key
2. WREP marks all attestations signed after compromise as invalid
3. Affected entitlements are frozen pending review
4. Provider rotates keys and re-attests valid claims

### Settlement Disputes

1. Merchant or user initiates dispute
2. WREP provides audit trail (attestation → entitlement → settlement)
3. Resolution based on evidence

---

## Compliance Considerations

### GDPR

- User can request data export
- User can request deletion (removes entitlements, anonymizes settlements)
- Consent required before attestation export to WREP

### PCI-DSS

- WREP does not handle payment card data
- Settlement amounts integrate with merchant's existing PCI-compliant systems

---

## Threat Model

### In Scope

| Threat | Mitigation |
|--------|------------|
| Forged attestations | JWT signature verification |
| Double-spend | Reservation locking + idempotency |
| Unauthorized access | OAuth + API key auth |
| Replay attacks | Attestation expiry + idempotency keys |

### Out of Scope (Handled by Wellness Providers)

- Workout data authenticity (e.g., GPS spoofing)
- Device tampering
- Account sharing

---

## Security Contact

Report security issues to: security@[your-domain]

PGP key available at: [your-domain]/.well-known/security.txt
