#!/usr/bin/env python3
"""
WREP Reference Agent Demo

Demonstrates the full agent flow:
1. Discover capability
2. Query entitlements
3. Reserve for checkout
4. Settle after purchase

Run with: python agent_demo.py
Requires: reference-server running on localhost:8000
"""

import asyncio
import uuid
from datetime import datetime
from typing import Optional

import httpx
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()

# =============================================================================
# Configuration
# =============================================================================

WREP_BASE_URL = "http://localhost:8000"
DEMO_USER_ID = "u_demo_user"
DEMO_MERCHANT_ID = "merchant_grocery_co"
DEMO_ORDER_ID = f"order_{uuid.uuid4().hex[:8]}"


# =============================================================================
# WREP Client
# =============================================================================

class WREPClient:
    """Client for interacting with WREP service."""

    def __init__(self, base_url: str):
        self.base_url = base_url
        self.client = httpx.AsyncClient(base_url=base_url, timeout=30.0)

    async def close(self):
        await self.client.aclose()

    async def discover_capability(self) -> dict:
        """Discover WREP capability."""
        response = await self.client.get("/.well-known/wrep-capability")
        response.raise_for_status()
        return response.json()

    async def get_entitlements(
        self,
        user_id: str,
        status: Optional[str] = None,
        merchant_id: Optional[str] = None,
    ) -> dict:
        """Query user's entitlements."""
        params = {"user_id": user_id}
        if status:
            params["status"] = status
        if merchant_id:
            params["merchant_id"] = merchant_id

        response = await self.client.get("/v1/entitlements", params=params)
        response.raise_for_status()
        return response.json()

    async def reserve(
        self,
        entitlement_id: str,
        amount: float,
        merchant_id: str,
        agent_id: str = "demo_agent",
    ) -> dict:
        """Reserve entitlement for checkout."""
        idempotency_key = f"reserve_{uuid.uuid4().hex}"
        response = await self.client.post(
            "/v1/entitlements/reserve",
            json={
                "entitlement_id": entitlement_id,
                "amount": amount,
                "merchant_id": merchant_id,
                "agent_id": agent_id,
                "ttl_seconds": 900,
                "idempotency_key": idempotency_key,
            },
        )
        response.raise_for_status()
        return response.json()

    async def settle(
        self,
        reservation_id: str,
        order_id: str,
        amount_applied: Optional[float] = None,
    ) -> dict:
        """Settle reservation after purchase."""
        idempotency_key = f"settle_{uuid.uuid4().hex}"
        payload = {
            "reservation_id": reservation_id,
            "order_id": order_id,
            "idempotency_key": idempotency_key,
        }
        if amount_applied is not None:
            payload["amount_applied"] = amount_applied

        response = await self.client.post("/v1/entitlements/settle", json=payload)
        response.raise_for_status()
        return response.json()

    async def cancel(self, reservation_id: str) -> dict:
        """Cancel a reservation."""
        response = await self.client.post(
            "/v1/entitlements/cancel",
            json={"reservation_id": reservation_id},
        )
        response.raise_for_status()
        return response.json()

    async def seed_demo_data(self, user_id: str) -> dict:
        """Seed demo data for testing."""
        response = await self.client.post(
            "/v1/demo/seed",
            params={"user_id": user_id},
        )
        response.raise_for_status()
        return response.json()


# =============================================================================
# Demo Functions
# =============================================================================

def print_step(step_num: int, title: str):
    """Print a step header."""
    console.print(f"\n[bold blue]Step {step_num}:[/bold blue] [bold]{title}[/bold]")
    console.print("─" * 50)


def print_json(data: dict, title: str = "Response"):
    """Print JSON data nicely."""
    import json
    console.print(Panel(json.dumps(data, indent=2, default=str), title=title))


async def run_demo():
    """Run the full WREP agent demo."""
    console.print(Panel.fit(
        "[bold green]WREP Reference Agent Demo[/bold green]\n\n"
        "This demo shows the full agent checkout flow:\n"
        "1. Discover capability\n"
        "2. Seed demo data\n"
        "3. Query entitlements\n"
        "4. Reserve for checkout\n"
        "5. Settle after purchase",
        title="Welcome"
    ))

    client = WREPClient(WREP_BASE_URL)

    try:
        # Step 1: Discover capability
        print_step(1, "Discover WREP Capability")
        try:
            capability = await client.discover_capability()
            console.print("[green]✓[/green] Capability discovered")
            console.print(f"  Namespace: [cyan]{capability['namespace']}[/cyan]")
            console.print(f"  Version: [cyan]{capability['version']}[/cyan]")
            console.print(f"  Endpoints: {len(capability['endpoints'])}")
        except httpx.ConnectError:
            console.print("[red]✗ Could not connect to WREP server[/red]")
            console.print("  Make sure the reference server is running:")
            console.print("  [dim]cd reference-server && uvicorn app.main:app --reload[/dim]")
            return

        # Step 2: Seed demo data
        print_step(2, "Seed Demo Data")
        seed_result = await client.seed_demo_data(DEMO_USER_ID)
        console.print(f"[green]✓[/green] Created {seed_result['entitlements_created']} demo entitlements")

        # Step 3: Query entitlements
        print_step(3, "Query Available Entitlements")
        entitlements_response = await client.get_entitlements(
            user_id=DEMO_USER_ID,
            status="available",
        )

        entitlements = entitlements_response["entitlements"]
        summary = entitlements_response["summary"]

        console.print(f"[green]✓[/green] Found {len(entitlements)} entitlements")
        console.print(f"  Total points: [cyan]{summary['total_points']}[/cyan]")

        # Display entitlements in a table
        if entitlements:
            table = Table(title="Available Entitlements")
            table.add_column("ID", style="cyan")
            table.add_column("Type", style="green")
            table.add_column("Value", style="yellow")
            table.add_column("Expires")

            for ent in entitlements:
                expires = ent.get("expires_at", "N/A")
                if expires != "N/A":
                    expires = expires[:10]  # Just the date
                table.add_row(
                    ent["entitlement_id"],
                    ent["type"],
                    str(ent["value"]),
                    expires,
                )

            console.print(table)

        if not entitlements:
            console.print("[yellow]No entitlements available. Demo complete.[/yellow]")
            return

        # Step 4: Reserve best entitlement
        print_step(4, "Reserve Entitlement for Checkout")

        # Pick the first points entitlement
        points_entitlements = [e for e in entitlements if e["type"] == "points"]
        if not points_entitlements:
            console.print("[yellow]No points entitlements to reserve.[/yellow]")
            return

        best = points_entitlements[0]
        console.print(f"  Reserving: [cyan]{best['entitlement_id']}[/cyan]")
        console.print(f"  Amount: [yellow]{best['value']} points[/yellow]")
        console.print(f"  Merchant: [green]{DEMO_MERCHANT_ID}[/green]")

        reserve_result = await client.reserve(
            entitlement_id=best["entitlement_id"],
            amount=best["value"],
            merchant_id=DEMO_MERCHANT_ID,
        )

        reservation = reserve_result["reservation"]
        console.print(f"[green]✓[/green] Reservation created: [cyan]{reservation['reservation_id']}[/cyan]")
        console.print(f"  Expires: {reservation['expires_at']}")
        console.print(f"  Remaining balance: {reserve_result['entitlement_remaining']}")

        # Step 5: Simulate checkout and settle
        print_step(5, "Settle After Purchase")

        console.print(f"  Order ID: [cyan]{DEMO_ORDER_ID}[/cyan]")
        console.print("  [dim]Simulating successful checkout...[/dim]")
        await asyncio.sleep(1)  # Simulate checkout delay

        settle_result = await client.settle(
            reservation_id=reservation["reservation_id"],
            order_id=DEMO_ORDER_ID,
        )

        settlement = settle_result["settlement"]
        console.print(f"[green]✓[/green] Settlement complete: [cyan]{settlement['settlement_id']}[/cyan]")
        console.print(f"  Amount applied: [yellow]{settlement['amount_applied']} points[/yellow]")
        console.print(f"  Entitlement status: [green]{settle_result['entitlement']['status']}[/green]")

        # Summary
        console.print("\n")
        console.print(Panel.fit(
            "[bold green]Demo Complete![/bold green]\n\n"
            f"✓ Discovered WREP capability\n"
            f"✓ Queried {len(entitlements)} entitlements\n"
            f"✓ Reserved {best['value']} points\n"
            f"✓ Settled reservation for order {DEMO_ORDER_ID}",
            title="Summary"
        ))

    finally:
        await client.close()


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    console.print("\n[bold]WREP Agent Demo[/bold]")
    console.print("[dim]Connecting to reference server...[/dim]\n")

    asyncio.run(run_demo())
