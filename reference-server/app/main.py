"""
WREP Reference Server

A mock implementation of the Wellness Rewards Extension Proposal for UCP.
This is a reference implementation for testing and demonstration purposes.
"""

from datetime import datetime, timedelta
from typing import Optional
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .models import (
    Attestation,
    CancelRequest,
    CancelResponse,
    Capability,
    CapabilityEndpoint,
    ClaimType,
    Entitlement,
    EntitlementStatus,
    EntitlementsResponse,
    EntitlementSummary,
    EntitlementType,
    MintRequest,
    MintResponse,
    Pagination,
    Reservation,
    ReservationStatus,
    ReserveRequest,
    ReserveResponse,
    RuleApplied,
    Settlement,
    SettleRequest,
    SettleResponse,
)

# =============================================================================
# App Setup
# =============================================================================

app = FastAPI(
    title="WREP Reference Server",
    description="Wellness Rewards Extension Proposal - Reference Implementation",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =============================================================================
# In-Memory Storage (Mock Database)
# =============================================================================

# Mock storage - replace with real database in production
_entitlements: dict[str, Entitlement] = {}
_reservations: dict[str, Reservation] = {}
_settlements: dict[str, Settlement] = {}
_idempotency_keys: dict[str, str] = {}  # key -> result_id

# =============================================================================
# Issuance Rules
# =============================================================================

ISSUANCE_RULES = {
    ClaimType.WORKOUT_COMPLETED: {
        "rule_id": "rule_workout_500pts",
        "description": "500 points for completed workout",
        "type": EntitlementType.POINTS,
        "value": 500,
    },
    ClaimType.INTENSITY_THRESHOLD_MET: {
        "rule_id": "rule_intensity_1000pts",
        "description": "1000 points for high-intensity workout",
        "type": EntitlementType.POINTS,
        "value": 1000,
    },
    ClaimType.STREAK_ACHIEVED: {
        "rule_id": "rule_streak_5pct",
        "description": "5% discount for 7-day streak",
        "type": EntitlementType.DISCOUNT_PERCENT,
        "value": 5,
    },
}

# =============================================================================
# Helper Functions
# =============================================================================

def verify_attestation(attestation: Attestation) -> bool:
    """
    Verify attestation signature.
    In production, this would validate the JWT signature against known providers.
    """
    # Mock verification - always passes for demo
    if not attestation.signature:
        return False
    if attestation.expires_at and attestation.expires_at < datetime.utcnow():
        return False
    return True


def cleanup_expired_reservations():
    """Remove expired reservations and restore entitlement availability."""
    now = datetime.utcnow()
    expired = [
        res_id for res_id, res in _reservations.items()
        if res.status == ReservationStatus.ACTIVE and res.expires_at < now
    ]
    for res_id in expired:
        res = _reservations[res_id]
        res.status = ReservationStatus.EXPIRED
        # Restore entitlement
        if res.entitlement_id in _entitlements:
            ent = _entitlements[res.entitlement_id]
            if ent.status == EntitlementStatus.RESERVED:
                ent.status = EntitlementStatus.AVAILABLE


# =============================================================================
# Capability Endpoint
# =============================================================================

@app.get("/.well-known/wrep-capability", response_model=Capability)
async def get_capability():
    """
    Return WREP capability declaration.
    Agents use this to discover available endpoints.
    """
    return Capability(
        endpoints={
            "entitlements": CapabilityEndpoint(
                path="/v1/entitlements",
                methods=["GET"],
                description="Query user's available entitlements"
            ),
            "mint": CapabilityEndpoint(
                path="/v1/entitlements/mint",
                methods=["POST"],
                description="Mint entitlement from verified attestation"
            ),
            "reserve": CapabilityEndpoint(
                path="/v1/entitlements/reserve",
                methods=["POST"],
                description="Reserve entitlement for checkout"
            ),
            "settle": CapabilityEndpoint(
                path="/v1/entitlements/settle",
                methods=["POST"],
                description="Settle reservation after successful purchase"
            ),
            "cancel": CapabilityEndpoint(
                path="/v1/entitlements/cancel",
                methods=["POST"],
                description="Cancel an active reservation"
            ),
        }
    )


# =============================================================================
# Entitlements Endpoints
# =============================================================================

@app.get("/v1/entitlements", response_model=EntitlementsResponse)
async def get_entitlements(
    user_id: str = Query(..., description="User to query entitlements for"),
    status: Optional[EntitlementStatus] = Query(None, description="Filter by status"),
    type: Optional[EntitlementType] = Query(None, description="Filter by type"),
    merchant_id: Optional[str] = Query(None, description="Filter to merchant"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """Query user's available entitlements."""
    cleanup_expired_reservations()

    # Filter entitlements
    results = []
    for ent in _entitlements.values():
        if ent.user_id != user_id:
            continue
        if status and ent.status != status:
            continue
        if type and ent.type != type:
            continue
        if merchant_id and ent.merchant_restrictions and merchant_id not in ent.merchant_restrictions:
            continue
        results.append(ent)

    # Pagination
    total = len(results)
    results = results[offset:offset + limit]

    # Summary
    total_points = sum(e.value for e in results if e.type == EntitlementType.POINTS)
    types_available = list(set(e.type.value for e in results))

    return EntitlementsResponse(
        entitlements=results,
        summary=EntitlementSummary(
            total_points=total_points,
            total_entitlements=len(results),
            types_available=types_available,
        ),
        pagination=Pagination(
            total=total,
            limit=limit,
            offset=offset,
            has_more=offset + limit < total,
        ),
    )


@app.post("/v1/entitlements/mint", response_model=MintResponse, status_code=201)
async def mint_entitlement(request: MintRequest):
    """Mint entitlement from verified attestation."""

    # Check idempotency
    if request.idempotency_key and request.idempotency_key in _idempotency_keys:
        existing_id = _idempotency_keys[request.idempotency_key]
        if existing_id in _entitlements:
            ent = _entitlements[existing_id]
            rule = ISSUANCE_RULES.get(request.attestation.claim_type)
            return MintResponse(
                entitlement=ent,
                rule_applied=RuleApplied(
                    rule_id=rule["rule_id"],
                    description=rule["description"],
                ),
            )

    # Verify attestation
    if not verify_attestation(request.attestation):
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "invalid_attestation",
                "message": "Attestation verification failed",
            },
        )

    # Find matching rule
    rule = ISSUANCE_RULES.get(request.attestation.claim_type)
    if not rule:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "no_matching_rule",
                "message": f"No issuance rule for claim type: {request.attestation.claim_type}",
            },
        )

    # Create entitlement
    entitlement = Entitlement(
        user_id=request.attestation.user_id,
        type=rule["type"],
        value=rule["value"],
        source_attestation_id=request.attestation.attestation_id,
        expires_at=datetime.utcnow() + timedelta(days=180),
    )

    _entitlements[entitlement.entitlement_id] = entitlement

    # Store idempotency key
    if request.idempotency_key:
        _idempotency_keys[request.idempotency_key] = entitlement.entitlement_id

    return MintResponse(
        entitlement=entitlement,
        rule_applied=RuleApplied(
            rule_id=rule["rule_id"],
            description=rule["description"],
        ),
    )


@app.post("/v1/entitlements/reserve", response_model=ReserveResponse, status_code=201)
async def reserve_entitlement(request: ReserveRequest):
    """Reserve entitlement for checkout."""
    cleanup_expired_reservations()

    # Check idempotency
    if request.idempotency_key in _idempotency_keys:
        existing_id = _idempotency_keys[request.idempotency_key]
        if existing_id in _reservations:
            res = _reservations[existing_id]
            ent = _entitlements.get(res.entitlement_id)
            remaining = ent.value - res.amount if ent else 0
            return ReserveResponse(reservation=res, entitlement_remaining=remaining)

    # Find entitlement
    entitlement = _entitlements.get(request.entitlement_id)
    if not entitlement:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "entitlement_not_found",
                "message": f"Entitlement not found: {request.entitlement_id}",
            },
        )

    # Check status
    if entitlement.status != EntitlementStatus.AVAILABLE:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "already_reserved",
                "message": f"Entitlement is not available: {entitlement.status}",
            },
        )

    # Check amount
    if request.amount > entitlement.value:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "insufficient_balance",
                "message": "Requested amount exceeds available balance",
                "details": {
                    "requested": request.amount,
                    "available": entitlement.value,
                },
            },
        )

    # Check merchant restrictions
    if entitlement.merchant_restrictions and request.merchant_id not in entitlement.merchant_restrictions:
        raise HTTPException(
            status_code=403,
            detail={
                "error_code": "merchant_not_allowed",
                "message": "Entitlement cannot be redeemed at this merchant",
                "details": {
                    "merchant_id": request.merchant_id,
                    "allowed_merchants": entitlement.merchant_restrictions,
                },
            },
        )

    # Create reservation
    reservation = Reservation(
        entitlement_id=request.entitlement_id,
        amount=request.amount,
        merchant_id=request.merchant_id,
        agent_id=request.agent_id,
        expires_at=datetime.utcnow() + timedelta(seconds=request.ttl_seconds),
    )

    # Update entitlement status
    entitlement.status = EntitlementStatus.RESERVED

    _reservations[reservation.reservation_id] = reservation
    _idempotency_keys[request.idempotency_key] = reservation.reservation_id

    return ReserveResponse(
        reservation=reservation,
        entitlement_remaining=entitlement.value - request.amount,
    )


@app.post("/v1/entitlements/settle", response_model=SettleResponse)
async def settle_reservation(request: SettleRequest):
    """Settle reservation after successful purchase."""

    # Check idempotency
    if request.idempotency_key in _idempotency_keys:
        existing_id = _idempotency_keys[request.idempotency_key]
        if existing_id in _settlements:
            settlement = _settlements[existing_id]
            ent = _entitlements.get(_reservations[settlement.reservation_id].entitlement_id)
            return SettleResponse(settlement=settlement, entitlement=ent)

    # Find reservation
    reservation = _reservations.get(request.reservation_id)
    if not reservation:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "reservation_not_found",
                "message": f"Reservation not found: {request.reservation_id}",
            },
        )

    # Check reservation status
    if reservation.status == ReservationStatus.EXPIRED:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "reservation_expired",
                "message": "Reservation has expired",
                "details": {"expired_at": reservation.expires_at.isoformat()},
            },
        )

    if reservation.status == ReservationStatus.SETTLED:
        raise HTTPException(
            status_code=409,
            detail={
                "error_code": "already_settled",
                "message": "Reservation has already been settled",
            },
        )

    if reservation.status == ReservationStatus.CANCELLED:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "reservation_cancelled",
                "message": "Reservation was cancelled",
            },
        )

    # Check expiry
    if reservation.expires_at < datetime.utcnow():
        reservation.status = ReservationStatus.EXPIRED
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "reservation_expired",
                "message": "Reservation has expired",
            },
        )

    # Determine amount to apply
    amount_applied = request.amount_applied if request.amount_applied else reservation.amount
    if amount_applied > reservation.amount:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "amount_exceeds_reserved",
                "message": "Amount applied exceeds reserved amount",
            },
        )

    # Create settlement
    settlement = Settlement(
        reservation_id=request.reservation_id,
        entitlement_id=reservation.entitlement_id,
        order_id=request.order_id,
        amount_applied=amount_applied,
    )

    # Update reservation
    reservation.status = ReservationStatus.SETTLED

    # Update entitlement
    entitlement = _entitlements[reservation.entitlement_id]
    if amount_applied >= entitlement.value:
        entitlement.status = EntitlementStatus.SETTLED
        entitlement.value = 0
    else:
        # Partial settlement - return remainder
        entitlement.status = EntitlementStatus.AVAILABLE
        entitlement.value -= amount_applied

    _settlements[settlement.settlement_id] = settlement
    _idempotency_keys[request.idempotency_key] = settlement.settlement_id

    return SettleResponse(
        settlement=settlement,
        entitlement=entitlement,
    )


@app.post("/v1/entitlements/cancel", response_model=CancelResponse)
async def cancel_reservation(request: CancelRequest):
    """Cancel an active reservation."""

    reservation = _reservations.get(request.reservation_id)
    if not reservation:
        raise HTTPException(
            status_code=404,
            detail={
                "error_code": "reservation_not_found",
                "message": f"Reservation not found: {request.reservation_id}",
            },
        )

    if reservation.status != ReservationStatus.ACTIVE:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "invalid_status",
                "message": f"Cannot cancel reservation with status: {reservation.status}",
            },
        )

    # Cancel reservation
    reservation.status = ReservationStatus.CANCELLED

    # Restore entitlement
    entitlement = _entitlements.get(reservation.entitlement_id)
    if entitlement and entitlement.status == EntitlementStatus.RESERVED:
        entitlement.status = EntitlementStatus.AVAILABLE

    return CancelResponse(reservation=reservation)


# =============================================================================
# Health Check
# =============================================================================

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "wrep-reference-server",
        "version": "0.1.0",
    }


# =============================================================================
# Demo Data Seeding
# =============================================================================

@app.post("/v1/demo/seed")
async def seed_demo_data(user_id: str = Query(...)):
    """Seed demo data for testing."""
    # Create some demo entitlements
    demo_entitlements = [
        Entitlement(
            user_id=user_id,
            type=EntitlementType.POINTS,
            value=500,
            source_attestation_id=f"att_demo_{uuid4().hex[:8]}",
            expires_at=datetime.utcnow() + timedelta(days=90),
        ),
        Entitlement(
            user_id=user_id,
            type=EntitlementType.DISCOUNT_PERCENT,
            value=5,
            source_attestation_id=f"att_demo_{uuid4().hex[:8]}",
            expires_at=datetime.utcnow() + timedelta(days=30),
            merchant_restrictions=["merchant_grocery_co"],
        ),
    ]

    for ent in demo_entitlements:
        _entitlements[ent.entitlement_id] = ent

    return {
        "message": "Demo data seeded",
        "entitlements_created": len(demo_entitlements),
        "user_id": user_id,
    }
