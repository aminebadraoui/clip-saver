from fastapi import APIRouter, Depends, HTTPException, Request, Header
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse
from sqlmodel import Session, select
import stripe
import json
import os
import time
import uuid
from typing import Optional

from services import analytics
from pydantic import BaseModel

from database import get_session
from models import User
from auth import get_current_user
from routers.credits import find_package
from services.credit_service import CreditService

router = APIRouter(prefix="/billing", tags=["billing"])

# Strip API Key Configuration
stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
CLIENT_URL = os.getenv("CLIENT_URL", "http://localhost:5173") # Make sure to set this in .env or default
STRIPE_PRICE_ID = os.getenv("STRIPE_PRICE_ID")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET")

class CheckoutSessionRequest(BaseModel):
    priceId: Optional[str] = None # Optional override if we have multiple plans later

@router.post("/create-checkout-session")
async def create_checkout_session(
    request: Optional[CheckoutSessionRequest] = None, 
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    try:
        # Create or retrieve Stripe Customer
        if not current_user.stripe_customer_id:
            customer = stripe.Customer.create(
                email=current_user.email,
                metadata={"user_id": str(current_user.id)}
            )
            current_user.stripe_customer_id = customer.id
            session.add(current_user)
            session.commit()
            session.refresh(current_user)
        
        # Create Checkout Session
        try:
            checkout_session = stripe.checkout.Session.create(
                customer=current_user.stripe_customer_id,
                line_items=[
                    {
                        'price': STRIPE_PRICE_ID,
                        'quantity': 1,
                    },
                ],
                mode='subscription',
                allow_promotion_codes=True,
                success_url=f'{CLIENT_URL}/subscription?session_id={{CHECKOUT_SESSION_ID}}',
                cancel_url=f'{CLIENT_URL}/subscription?canceled=true',
                metadata={"kind": "subscription", "user_id": str(current_user.id)},
                subscription_data={
                    "metadata": {"user_id": str(current_user.id)}
                }
            )
        except stripe.error.InvalidRequestError as e:
            if "No such customer" in str(e):
                print(f"Customer {current_user.stripe_customer_id} missing in Stripe. Creating new one.")
                # Create new customer
                customer = stripe.Customer.create(
                    email=current_user.email,
                    metadata={"user_id": str(current_user.id)}
                )
                current_user.stripe_customer_id = customer.id
                session.add(current_user)
                session.commit()
                session.refresh(current_user)
                
                # Retry Checkout Session creation
                checkout_session = stripe.checkout.Session.create(
                    customer=current_user.stripe_customer_id,
                    line_items=[
                        {
                            'price': STRIPE_PRICE_ID,
                            'quantity': 1,
                        },
                    ],
                    mode='subscription',
                    allow_promotion_codes=True,
                    success_url=f'{CLIENT_URL}/subscription?session_id={{CHECKOUT_SESSION_ID}}',
                    cancel_url=f'{CLIENT_URL}/subscription?canceled=true',
                    metadata={"kind": "subscription", "user_id": str(current_user.id)},
                    subscription_data={
                        "metadata": {"user_id": str(current_user.id)}
                    }
                )
            else:
                raise e
        
        return JSONResponse({"url": checkout_session.url})
        
    except Exception as e:
        import traceback
        error_msg = f"Error creating checkout session: {str(e)}\n{traceback.format_exc()}"
        print(error_msg)
        with open("error.log", "w") as f:
            f.write(error_msg)
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/create-portal-session")
async def create_portal_session(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    # Helper to resolve customer ID (Search by email first, then create)
    def resolve_stripe_customer(user, db_session):
        print(f"Resolving Stripe customer for {user.email}...")
        existing_customers = stripe.Customer.list(email=user.email, limit=1)
        
        if existing_customers.data:
            customer = existing_customers.data[0]
            print(f"Found existing Stripe customer {customer.id} for {user.email}")
        else:
            print(f"No existing Stripe customer found. Creating new one for {user.email}")
            customer = stripe.Customer.create(
                email=user.email,
                metadata={"user_id": str(user.id)}
            )
            
        user.stripe_customer_id = customer.id
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        return customer.id

    # 1. Ensure user has a potentially valid stripe_customer_id
    if not current_user.stripe_customer_id:
        try:
            resolve_stripe_customer(current_user, session)
        except Exception as e:
            print(f"Failed to resolve Stripe customer: {e}")
            raise HTTPException(status_code=500, detail=f"Failed to resolve Stripe customer: {str(e)}")

    try:
        debug_info = f"CLIENT_URL Env: {os.getenv('CLIENT_URL')}\n"
        return_url = f"{CLIENT_URL}/settings"
        debug_info += f"Constructed return_url: {return_url}\n"
        
        try:
            portal_session = stripe.billing_portal.Session.create(
                customer=current_user.stripe_customer_id,
                return_url=return_url,
            )
        except stripe.error.InvalidRequestError as e:
            # Handle "No such customer" error (ID exists in DB but not in Stripe)
            if "No such customer" in str(e):
                print(f"Customer {current_user.stripe_customer_id} invalid/not found in Stripe. Re-resolving...")
                try:
                    resolve_stripe_customer(current_user, session)
                    # Retry portal session creation with new ID
                    portal_session = stripe.billing_portal.Session.create(
                        customer=current_user.stripe_customer_id,
                        return_url=return_url,
                    )
                except Exception as inner_e:
                     raise HTTPException(status_code=500, detail=f"Failed to recover customer: {str(inner_e)}")
            else:
                raise e

        debug_info += f"Generated Session URL: {portal_session.url}\n"
        
        with open("portal_debug.log", "w") as f:
            f.write(debug_info)
            
        print(f"DEBUG: {debug_info}")
        return JSONResponse({"url": portal_session.url})
    except Exception as e:
        print(f"Error creating portal session: {e}")
        raise HTTPException(status_code=500, detail=str(e))
@router.post("/sync")
async def sync_subscription(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    """Force sync subscription status from Stripe to DB"""
    if not current_user.stripe_customer_id:
         # No stripe ID, nothing to sync
         return {"status": "no_customer_id"}

    try:
        # Fetch latest subscription from Stripe
        subscriptions = stripe.Subscription.list(
            customer=current_user.stripe_customer_id,
            limit=1,
            status='all', # Include canceled/past due
            expand=['data.default_payment_method']
        )
        
        if subscriptions.data:
            sub = subscriptions.data[0]
            # Update user
            stripe_cancel_at = sub.get("cancel_at")
            stripe_cancel_at_period_end = sub.get("cancel_at_period_end", False)
            stripe_period_end = sub.get("current_period_end")

            if stripe_cancel_at:
                current_user.cancel_at_period_end = True
                current_user.current_period_end = stripe_cancel_at
            else:
                current_user.cancel_at_period_end = stripe_cancel_at_period_end
                current_user.current_period_end = stripe_period_end
            
            session.add(current_user)
            session.commit()
            session.refresh(current_user)
            print(f"Synced subscription for {current_user.email}: {sub.status}")
            return {"status": "synced", "user": current_user}
        else:
             print(f"No subscriptions found for {current_user.email}")
             return {"status": "no_subscription_found"}

    except Exception as e:
        print(f"Error syncing subscription: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/webhook")
async def webhook(request: Request, stripe_signature: str = Header(None)):
    payload = await request.body()
    if not STRIPE_WEBHOOK_SECRET:
        print("Webhook Error: STRIPE_WEBHOOK_SECRET is not configured")
        raise HTTPException(status_code=503, detail="Webhook not configured")
    if not stripe_signature:
        raise HTTPException(status_code=400, detail="Missing signature")

    try:
        stripe.Webhook.construct_event(
            payload, stripe_signature, STRIPE_WEBHOOK_SECRET
        )
        # Work on plain dicts: newer StripeObject has no dict-style .get()
        event = json.loads(payload)
        print(f"Webhook event verified: {event['type']}")
    except ValueError as e:
        print(f"Webhook Error: Invalid payload - {e}")
        raise HTTPException(status_code=400, detail="Invalid payload")
    except stripe.error.SignatureVerificationError as e:
        print(f"Webhook Error: Invalid signature - {e}")
        raise HTTPException(status_code=400, detail="Invalid signature")

    if event['type'] in [
        'checkout.session.completed',
        'checkout.session.async_payment_succeeded',
    ]:
        # Blocking DB work and a row lock: keep it off the event loop.
        await run_in_threadpool(handle_credit_checkout, event['data']['object'])

    # Handle the event
    if event['type'] in [
        'customer.subscription.created', 
        'customer.subscription.updated', 
        'customer.subscription.deleted'
    ]:
        subscription = event['data']['object']
        print(f"Processing subscription event for customer: {subscription.get('customer')}")
        await handle_subscription_change(subscription, event['type'])
    
    return JSONResponse({"status": "success"})

def handle_credit_checkout(checkout):
    """Grant credits for a paid one-off credit checkout. Subscriptions are ignored."""
    metadata = checkout.get("metadata") or {}
    if checkout.get("mode") == "subscription" and metadata.get("kind") == "subscription":
        if checkout.get("payment_status") == "paid":
            from database import engine
            try:
                sub_user_id = uuid.UUID(metadata.get("user_id", ""))
            except ValueError:
                return
            with Session(engine) as session:
                known = session.get(User, sub_user_id) is not None
            if known:
                analytics.capture(
                    "purchase", sub_user_id,
                    {"plan": "pro", "price_id": STRIPE_PRICE_ID, "source": "subscription"},
                    dedupe_key=checkout.get("id"), created=checkout.get("created"),
                )
        return
    if checkout.get("mode") != "payment" or metadata.get("kind") != "credits":
        return
    if checkout.get("payment_status") != "paid":
        # Delayed payment methods: wait for async_payment_succeeded.
        return

    session_id = checkout.get("id")
    package = find_package(metadata.get("package_id"))
    try:
        user_id = uuid.UUID(metadata.get("user_id", ""))
    except ValueError:
        user_id = None
    reference = checkout.get("payment_intent") or session_id
    if not package or not user_id or not reference:
        print(f"Credit checkout {session_id}: invalid metadata, nothing granted")
        return
    if checkout.get("currency") != "usd" or checkout.get("amount_total") != round(package.price * 100):
        print(f"Credit checkout {session_id}: amount does not match package {package.id}, nothing granted")
        return

    from database import engine

    with Session(engine) as session:
        if not session.get(User, user_id):
            print(f"Credit checkout {session_id}: unknown user, nothing granted")
            return
        granted = CreditService.grant_purchase(
            session,
            user_id=user_id,
            amount=package.credits + package.bonus_credits,
            description=f"Purchased {package.name}",
            payment_reference=reference,
        )
    if granted:
        analytics.capture("purchase", user_id, {"pack": package.id, "source": "credits"},
                          dedupe_key=session_id, created=checkout.get("created"))

async def handle_subscription_change(subscription, event_type=None):
    from database import engine
    
    customer_id = subscription['customer']
    status = subscription['status']
    subscription_id = subscription['id']
    stripe_cancel_at = subscription.get("cancel_at")
    stripe_cancel_at_period_end = subscription.get("cancel_at_period_end", False)
    stripe_period_end = subscription.get("current_period_end")

    if stripe_cancel_at:
        cancel_at_period_end = True
        current_period_end = stripe_cancel_at
    else:
        cancel_at_period_end = stripe_cancel_at_period_end
        current_period_end = stripe_period_end
    
    print(f"Handling change: Customer {customer_id}, Status {status}, CancelAtEnd {cancel_at_period_end}")

    # We need a fresh session here since this is called from webhook (no dep injection)
    with Session(engine) as session:
        user = session.exec(select(User).where(User.stripe_customer_id == customer_id)).first()
        
        if user:
            # A late event for an older subscription must not cancel a newer one.
            if (event_type == 'customer.subscription.deleted' and user.subscription_id
                    and user.subscription_id != subscription_id
                    and user.subscription_status in ('active', 'trialing')):
                print(f"Ignoring deletion of stale subscription {subscription_id}")
                return
            user.subscription_status = status
            user.subscription_id = subscription_id
            user.cancel_at_period_end = cancel_at_period_end
            user.current_period_end = current_period_end
            session.add(user)
            session.commit()
            print(f"Updated subscription for user {user.email} to {status}")
        else:
            print(f"User not found for customer_id {customer_id} in webhook handler")
