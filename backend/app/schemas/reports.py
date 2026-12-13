from decimal import Decimal
import uuid

from pydantic import BaseModel


class MonthlyRevenueItem(BaseModel):
    month: str
    billed: Decimal
    collected: Decimal
    outstanding: Decimal


class RevenueReportOut(BaseModel):
    total_billed: Decimal
    total_collected: Decimal
    total_outstanding: Decimal
    monthly: list[MonthlyRevenueItem]


class ExpenseBreakdownItem(BaseModel):
    month: str
    category: str
    total: Decimal


class PropertyProfitabilityItem(BaseModel):
    property_id: uuid.UUID
    property_name: str
    collected_revenue: Decimal
    total_expenses: Decimal
    net_operating_income: Decimal


class ExpenseReportOut(BaseModel):
    total_expenses: Decimal
    breakdown: list[ExpenseBreakdownItem]
    profitability: list[PropertyProfitabilityItem]
