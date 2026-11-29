"""Billing tools: a client's balance and credit status (read-only). The rules (limits, blocking) live in the ERP."""

import asyncio

from pydantic import Field

from .erp import enc, pick
from .registry import ToolContext, tool

MAX_OVERDUE_LISTED = 5


@tool
async def get_client_balance(ctx: ToolContext, client_id: str = Field(description="ex. cli_0012")) -> dict:
    """
    Situation financière d'un client : encours, plafond de crédit, montant échu, factures échues (les plus anciennes d'abord),
    et « blocked » vrai si le compte est bloqué. À regarder AVANT de confirmer une commande.
    Outstanding, credit limit, overdue invoices and blocked status of a client.
    """
    client, overdue = await asyncio.gather(
        ctx.erp.get(f"/api/clients/{enc(client_id)}"),
        ctx.erp.get("/api/invoices", {"clientId": client_id, "status": "overdue", "sort": "due", "order": "asc", "limit": MAX_OVERDUE_LISTED, "envelope": 1}),
    )
    return {
        **pick(client, "id", "name", "status", "paymentTermsDays", "creditLimit", "outstanding", "overdue", "openIssues"),
        "blocked": client["status"] == "blocked",
        "overdueInvoiceCount": overdue["total"],
        "overdueInvoices": [pick(i, "number", "dueDate", "balance", "daysOverdue") for i in overdue["items"]],
    }
