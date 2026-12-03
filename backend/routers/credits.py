"""API routes for credit management."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session
from typing import List
from pydantic import BaseModel
import os
import stripe
import time

from database import get_session
from models import User, CreditTransaction
from auth import get_current_user
from services.credit_service import CreditService


router = APIRouter(prefix="/api/credits", tags=["credits"])


class CreditBalanceResponse(BaseModel):
    balance: int
    user_id: str


class CreditTransactionResponse(BaseModel):
    id: str
    amount: int
    transaction_type: str
    description: str
    created_at: int


class CreditPackage(BaseModel):
    id: str
    name: str
    credits: int
    price: float  # USD
    bonus_credits: int = 0


class PurchaseRequest(BaseModel):
    package_id: str


# Credit packages
CREDIT_PACKAGES = [
    CreditPackage(id="starter", name="Starter Pack", credits=100, price=5.00),
    CreditPackage(id="basic", name="Basic Pack", credits=500, price=20.00, bonus_credits=50),
    CreditPackage(id="pro", name="Pro Pack", credits=1000, price=35.00, bonus_credits=150),
    CreditPackage(id="enterprise", name="Enterprise Pack", credits=5000, price=150.00, bonus_credits=1000),
]


@router.get("/balance", response_model=CreditBalanceResponse)
def get_balance(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user)
):
    """Get current credit balance."""
    credit_service = CreditService()
    balance = credit_service.get_balance(session, current_user.id)
    
    return CreditBalanceResponse(
        balance=balance,
        user_id=str(current_user.id)
    )


@router.get("/transactions", response_model=List[CreditTransactionResponse])
def get_transactions(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
    limit: int = 50,
    offset: int = 0
):
    """Get credit transaction history."""
    credit_service = CreditService()
    transactions = credit_service.get_transaction_history(
        session, current_user.id, limit, offset
    )
    
    return [
        CreditTransactionResponse(
            id=str(t.id),
            amount=t.amount,
            transaction_type=t.transaction_type,
            description=t.description,
            created_at=t.created_at
        )
        for t in transactions
    ]


@router.get("/pricing", response_model=List[CreditPackage])
def get_pricing():
    """Get available credit packages."""
    return CREDIT_PACKAGES


def find_package(package_id: str):
    return next((p for p in CREDIT_PACKAGES if p.id == package_id), None)


@router.post("/purchase")
def purchase_credits(
    purchase: PurchaseRequest,
    current_user: User = Depends(get_current_user)
):
    """Start a one-off Stripe Checkout for a credit package.

    No credits are granted here. They are added by the signature-verified
    Stripe webhook (/billing/webhook) once the payment succeeds.
    """
    package = find_package(purchase.package_id)

    if not package:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Package not found"
        )

    api_key = os.getenv("STRIPE_SECRET_KEY")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Payments are not configured"
        )

    client_url = os.getenv("CLIENT_URL", "http://localhost:5173")
    total_credits = package.credits + package.bonus_credits
    metadata = {
        "kind": "credits",
        "user_id": str(current_user.id),
        "package_id": package.id,
    }

    try:
        checkout = stripe.checkout.Session.create(
            api_key=api_key,
            mode="payment",
            customer_email=current_user.email,
            client_reference_id=str(current_user.id),
            line_items=[{
                "price_data": {
                    "currency": "usd",
                    "unit_amount": round(package.price * 100),
                    "product_data": {"name": f"{package.name} ({total_credits} credits)"},
                },
                "quantity": 1,
            }],
            metadata=metadata,
            payment_intent_data={"metadata": metadata},
            success_url=f"{client_url}/settings?credits=success",
            cancel_url=f"{client_url}/settings?credits=canceled",
        )
    except Exception as e:
        print(f"Error creating credit checkout session: {e}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not start checkout"
        )

    return {"checkout_url": checkout.url, "session_id": checkout.id}
