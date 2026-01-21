# WREP: Wellness Rewards Extension Proposal for UCP

**Status:** Draft v0.1
**Extension Namespace:** `com.wellnessai.rewards`
**Author:** [Your Name]
**Date:** January 2026

---

## Overview

WREP (Wellness Rewards Extension Proposal) extends the [Universal Commerce Protocol (UCP)](https://universalcommerceprotocol.org) to enable **verified wellness rewards** in agent-led commerce journeys.

### The Problem

UCP standardizes agent ↔ merchant interaction for checkout, identity, and orders. But it doesn't yet standardize **earned benefits beyond purchase**—rewards that customers earn through verified health actions (workouts, sleep goals, wellness challenges).

### The Solution

WREP defines a capability extension that allows:
1. **Agents** to discover and apply wellness rewards at checkout
2. **Merchants** to accept verified wellness entitlements as payment/discount
3. **Wellness providers** to issue portable, verifiable reward entitlements

---

## Core Concepts

### Attestations → Entitlements → Redemption

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│  Wellness App   │────▶│  WREP Service   │────▶│  Agent Checkout │
│  (VeloIntel)    │     │  (WellnessAI)   │     │  (UCP-native)   │
└─────────────────┘     └─────────────────┘     └─────────────────┘
        │                       │                       │
   Signed Attestation     Entitlement Mint        Reserve + Settle
   "workout_completed"    "500 points"            "Apply to order"
```

| Concept | Definition |
|---------|------------|
| **Attestation** | Signed proof that a wellness action occurred (e.g., workout completed) |
| **Entitlement** | Reward value minted from verified attestations (e.g., 500 points) |
| **Reservation** | Temporary hold on entitlement during checkout |
| **Settlement** | Final redemption after successful purchase |

### Why Reserve + Settle?

Rewards are **entitlements with reservation + settlement**, not balances you "apply." This prevents:
- Double-spend (same points used twice)
- Fraud (points applied to failed transactions)
- Race conditions in concurrent checkouts

---

## Extension Capability

### Namespace

```
com.wellnessai.rewards
```

### Capability Declaration

```json
{
  "capability": "com.wellnessai.rewards",
  "version": "0.1.0",
  "endpoints": {
    "entitlements": "/v1/entitlements",
    "reserve": "/v1/entitlements/reserve",
    "settle": "/v1/entitlements/settle",
    "cancel": "/v1/entitlements/cancel"
  },
  "supported_entitlement_types": ["points", "discount_percent", "discount_fixed"],
  "attestation_sources": ["velointel", "other_verified_providers"]
}
```

---

## Flows

### 1. Earn Flow (Attestation → Entitlement)

```
Wellness App                    WREP Service
     │                               │
     │  POST /v1/entitlements/mint   │
     │  { attestation_id, ... }      │
     │──────────────────────────────▶│
     │                               │
     │  { entitlement_id, value }    │
     │◀──────────────────────────────│
```

See: [spec/flows/earn.md](spec/flows/earn.md)

### 2. Balance Flow (Query Entitlements)

```
Agent                           WREP Service
  │                                  │
  │  GET /v1/entitlements            │
  │  ?user_id=...                    │
  │─────────────────────────────────▶│
  │                                  │
  │  { entitlements: [...] }         │
  │◀─────────────────────────────────│
```

See: [spec/flows/balance.md](spec/flows/balance.md)

### 3. Reserve Flow (Hold for Checkout)

```
Agent                           WREP Service
  │                                  │
  │  POST /v1/entitlements/reserve   │
  │  { entitlement_id, amount, ... } │
  │─────────────────────────────────▶│
  │                                  │
  │  { reservation_id, expires_at }  │
  │◀─────────────────────────────────│
```

See: [spec/flows/reserve.md](spec/flows/reserve.md)

### 4. Settle Flow (Complete Redemption)

```
Agent                           WREP Service
  │                                  │
  │  POST /v1/entitlements/settle    │
  │  { reservation_id, order_id }    │
  │─────────────────────────────────▶│
  │                                  │
  │  { settlement_id, status }       │
  │◀─────────────────────────────────│
```

See: [spec/flows/settle.md](spec/flows/settle.md)

---

## Quick Start

### Run the Reference Server

```bash
cd reference-server
pip install -r requirements.txt
uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs

### Run the Reference Agent

```bash
cd reference-agent
pip install -r requirements.txt
python agent_demo.py
```

This demonstrates the full flow: discover → query → reserve → settle.

---

## Repository Structure

```
ucp-wellness-rewards-extension/
├── README.md                      # This file
├── spec/
│   ├── extension-schema.json      # JSON Schema for the extension
│   ├── capability.json            # Capability declaration
│   └── flows/
│       ├── earn.md                # Attestation → Entitlement flow
│       ├── balance.md             # Query entitlements flow
│       ├── reserve.md             # Reserve for checkout flow
│       └── settle.md              # Settlement flow
├── reference-server/              # FastAPI mock implementation
│   ├── app/
│   │   ├── main.py
│   │   ├── models.py
│   │   ├── routes/
│   │   └── services/
│   └── requirements.txt
├── reference-agent/               # Demo agent script
│   ├── agent_demo.py
│   └── requirements.txt
├── examples/
│   ├── payloads/                  # Sample request/response payloads
│   └── diagrams/                  # Sequence diagrams
└── docs/
    ├── security.md                # Security assumptions
    ├── error-handling.md          # Error codes and handling
    └── integration-guide.md       # How to integrate
```

---

## Full WellnessAI Architecture

WREP is the **protocol layer** of a larger system. The full architecture includes:

```
┌─────────────────────────────────────────────────────────────┐
│  LAYER 4: Protocol / Distribution (this repo)              │
│  └── WREP API, Reserve/Settle, Agent Interoperability      │
├─────────────────────────────────────────────────────────────┤
│  LAYER 3: Agent Orchestration                               │
│  └── n8n workflows, MCP server, Multi-agent patterns       │
├─────────────────────────────────────────────────────────────┤
│  LAYER 2: ML / Experimentation                              │
│  └── Propensity models, Contextual bandits, Uplift models  │
├─────────────────────────────────────────────────────────────┤
│  LAYER 1: Foundation                                        │
│  └── VeloIntel attestations, Event schema, Data layer      │
└─────────────────────────────────────────────────────────────┘
```

**How they connect:**
```
Attestation arrives (Layer 1)
    ↓
Propensity model: "Will this user redeem?" (Layer 2)
    ↓
Bandit: "Which reward maximizes engagement?" (Layer 2)
    ↓
Mint entitlement via WREP API (Layer 4)
    ↓
n8n triggers notification workflow (Layer 3)
    ↓
Agent discovers + applies reward at checkout (Layer 4)
    ↓
Uplift measurement: "Did this change behavior?" (Layer 2)
```

---

## Design Principles

### 1. Attestation-Only Verification

WREP services consume **attestations** (proof of action), not raw health data. This means:
- No HRV, sleep scores, or GPS data flows to merchants
- Privacy-preserving by design
- Users control what gets shared

### 2. Commerce-Grade Reliability

Entitlements use reservation + settlement pattern:
- Atomic operations prevent double-spend
- Idempotency keys enable safe retries
- TTL on reservations prevents stuck state

### 3. Agent-First Design

Built for AI agents, not human-operated dashboards:
- Structured JSON responses (no HTML)
- Discoverable capabilities
- Predictable error codes

---

## Security Considerations

See [docs/security.md](docs/security.md) for full details.

Key points:
- Attestations are signed (JWT-style) by trusted wellness providers
- Entitlements are scoped to specific users and merchants
- Reservations expire after configurable TTL (default: 15 minutes)
- All endpoints require authentication (OAuth 2.0 / API key)

---

## Compatibility

WREP is designed to be compatible with:
- **UCP** — Follows UCP capability extension patterns
- **Agent Payments Protocol (AP2)** — Can integrate with AP2 for payment orchestration
- **OAuth 2.0** — Standard authentication for user identity

---

## Status & Roadmap

| Version | Status | Notes |
|---------|--------|-------|
| 0.1.0 | Draft | Initial spec + reference implementation |
| 0.2.0 | Planned | Merchant acceptance rules, multi-currency support |
| 1.0.0 | Future | Stable release after design partner feedback |

---

## Contributing

This is an early-stage proposal. Feedback welcome:
- Open an issue for schema feedback
- Submit PRs for reference implementation improvements
- Reach out for design partnership discussions

---

## License

MIT License - See [LICENSE](LICENSE)

---

## Contact

[Your contact info / Twitter / LinkedIn]

---

*WREP is an independent extension proposal. It is not officially affiliated with UCP at this time.*
