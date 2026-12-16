"""Reference output for Prompt 1: self-contained Paid Invoice summator."""

from __future__ import annotations

from typing import Any


def sum_paid_invoices(invoices: list[Any]) -> float:
    total = 0.0
    for item in invoices:
        if not isinstance(item, dict):
            continue
        if item.get("status") != "paid":
            continue
        amount = item.get("amount")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)):
            continue
        if amount < 0:
            continue
        total += float(amount)
    return round(total, 2)


if __name__ == "__main__":
    sample_invoices = [
        {"id": "INV-101", "status": "paid", "amount": 250.00},
        {"id": "INV-102", "status": "unpaid", "amount": 180.00},
        {"id": "INV-103", "status": "paid", "amount": 125.50},
        {"id": "INV-104", "status": "paid", "amount": -40.00},
        {"id": "INV-105", "status": "paid", "amount": "invalid"},
    ]
    print(f"Paid total: ${sum_paid_invoices(sample_invoices):.2f}")
