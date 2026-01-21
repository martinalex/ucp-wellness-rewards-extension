"""
WREP Reference Server - Data Models

Pydantic models for the Wellness Rewards Extension Proposal.
"""

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


# =============================================================================
# Enums
# =============================================================================

class ClaimType(str, Enum):
    WORKOUT_COMPLETED = "workout_completed"
    INTENSITY_THRESHOLD_MET = "intensity_threshold_met"
    STREAK_ACHIEVED = "streak_achieved"


class EntitlementType(str, Enum):
    POINTS = "points"
    DISCOUNT_PERCENT = "discount_percent"
    DISCOUNT_FIXED = "discount_fixed"


class EntitlementStatus(str, Enum):
    AVAILABLE = "available"
    RESERVED = "reserved"
    SETTLED = "settled"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class ReservationStatus(str, Enum):
    ACTIVE = "active"
    SETTLED = "settled"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


# =============================================================================
# Attestation Models
# =============================================================================

class ClaimPayload(BaseModel):
    """Additional claim-specific data (no raw health metrics)."""
    source: Optional[str] = Field(None, description="Data source (e.g., 'strava', 'oura')")
    activity_id: Optional[str] = Field(None, description="Reference to source activity")
    threshold_met: Optional[str] = Field(None, description="Description of threshold")
    streak_length: Optional[int] = Field(None, description="Number of consecutive days")


class Attestation(BaseModel):
    """Signed proof that a wellness action occurred."""
    attestation_id: str = Field(..., description="Unique identifier")
    user_id: str = Field(..., description="User who performed the action")
    claim_type: ClaimType = Field(..., description="Type of wellness action")
    claim_payload: Optional[ClaimPayload] = None
    issued_at: datetime = Field(..., description="When attestation was issued")
    expires_at: Optional[datetime] = Field(None, description="When attestation expires")
    signature: str = Field(..., description="JWT signature from issuing provider")


# =============================================================================
# Entitlement Models
# =============================================================================

class Entitlement(BaseModel):
    """Reward value that can be redeemed."""
    entitlement_id: str = Field(default_factory=lambda: f"ent_{uuid4().hex[:12]}")
    user_id: str
    type: EntitlementType
    value: float
    currency: Optional[str] = Field(None, description="Currency for discount_fixed")
    status: EntitlementStatus = EntitlementStatus.AVAILABLE
    source_attestation_id: str
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None
    merchant_restrictions: list[str] = Field(default_factory=list)


class EntitlementSummary(BaseModel):
    """Summary of user's entitlements."""
    total_points: float = 0
    total_entitlements: int = 0
    types_available: list[str] = Field(default_factory=list)


class Pagination(BaseModel):
    """Pagination metadata."""
    total: int
    limit: int
    offset: int
    has_more: bool


# =============================================================================
# Reservation Models
# =============================================================================

class Reservation(BaseModel):
    """Temporary hold on entitlement during checkout."""
    reservation_id: str = Field(default_factory=lambda: f"res_{uuid4().hex[:12]}")
    entitlement_id: str
    amount: float
    status: ReservationStatus = ReservationStatus.ACTIVE
    merchant_id: str
    agent_id: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: datetime


# =============================================================================
# Settlement Models
# =============================================================================

class Settlement(BaseModel):
    """Completed redemption record."""
    settlement_id: str = Field(default_factory=lambda: f"settle_{uuid4().hex[:12]}")
    reservation_id: str
    entitlement_id: str
    order_id: str
    amount_applied: float
    settled_at: datetime = Field(default_factory=datetime.utcnow)


# =============================================================================
# Request Models
# =============================================================================

class MintRequest(BaseModel):
    """Request to mint entitlement from attestation."""
    attestation: Attestation
    rule_id: Optional[str] = None
    idempotency_key: Optional[str] = None


class ReserveRequest(BaseModel):
    """Request to reserve entitlement for checkout."""
    entitlement_id: str
    amount: float
    merchant_id: str
    agent_id: Optional[str] = None
    ttl_seconds: int = Field(default=900, ge=60, le=3600)
    idempotency_key: str


class SettleRequest(BaseModel):
    """Request to settle a reservation."""
    reservation_id: str
    order_id: str
    amount_applied: Optional[float] = None
    idempotency_key: str


class CancelRequest(BaseModel):
    """Request to cancel a reservation."""
    reservation_id: str
    reason: Optional[str] = None


# =============================================================================
# Response Models
# =============================================================================

class RuleApplied(BaseModel):
    """Info about the rule that was applied."""
    rule_id: str
    description: str


class MintResponse(BaseModel):
    """Response from mint endpoint."""
    entitlement: Entitlement
    rule_applied: RuleApplied


class EntitlementsResponse(BaseModel):
    """Response from get entitlements endpoint."""
    entitlements: list[Entitlement]
    summary: EntitlementSummary
    pagination: Pagination


class ReserveResponse(BaseModel):
    """Response from reserve endpoint."""
    reservation: Reservation
    entitlement_remaining: float


class SettleResponse(BaseModel):
    """Response from settle endpoint."""
    settlement: Settlement
    entitlement: Entitlement


class CancelResponse(BaseModel):
    """Response from cancel endpoint."""
    reservation: Reservation


class ErrorDetail(BaseModel):
    """Additional error details."""
    pass


class ErrorResponse(BaseModel):
    """Standard error response."""
    error_code: str
    message: str
    details: Optional[dict] = None


# =============================================================================
# Capability Models
# =============================================================================

class CapabilityEndpoint(BaseModel):
    """Endpoint info for capability declaration."""
    path: str
    methods: list[str]
    description: str


class Capability(BaseModel):
    """WREP capability declaration."""
    namespace: str = "com.wellnessai.rewards"
    version: str = "0.1.0"
    display_name: str = "Wellness Rewards"
    description: str = "Verified wellness rewards for agent-led commerce"
    endpoints: dict[str, CapabilityEndpoint]
