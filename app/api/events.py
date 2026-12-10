from fastapi import APIRouter, HTTPException, status, Depends, UploadFile, File, Form, BackgroundTasks
from typing import List, Dict, Any, Optional
from app.schema import Event, EventCreate, TableCreationRequest, TableUpdateRequest
from app.service.services import event_service, ticket_service
from app.dependencies import get_current_user, optional_current_user
from app.service.email_service import file_service, email_service, cache_service, EmailService
from app.core.security import jwt_service
from datetime import datetime
import json

router = APIRouter(tags=["events"])

@router.post("/event", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def create_event(
    brand_name: str = Form(...),
    event_name: str = Form(...),
    event_address: str = Form(...),
    time_in: str = Form(...),
    time_out: str = Form(...),
    summary: str = Form(...),
    price: float = Form(...),
    category: str = Form(...),
    date: str = Form(...),
    account_name: str = Form(None),  # Optional for free events
    account_number: str = Form(None),  # Optional for free events
    bank: str = Form(None),  # Optional for free events
    vip_price: float = Form(None),
    vvip_price: float = Form(None),
    vvvip_price: float = Form(None),
    table_price: float = Form(None),
    file: UploadFile = File(None),
    current_user: Optional[Dict] = Depends(optional_current_user)
):
    """Create a new event"""
    try:
        # Validate payment details for paid events
        if price and price > 0:
            if not account_name or not account_number or not bank:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Payment details (account_name, account_number, bank) are required for paid events"
                )

        # Save file if provided
        picture_path = None
        if file:
            try:
                picture_path = file_service.save_upload_file(file)
            except Exception as file_error:
                import logging
                logging.error(f"File upload error: {str(file_error)}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Image upload failed: {str(file_error)}"
                )

        def parse_time(time_str):
            if not time_str:
                return None
            try:
                # We need to explicitly access datetime from the standard library since we did `from datetime import datetime` at the top of file
                return datetime.strptime(str(time_str), "%H:%M").time()
            except ValueError:
                # Fallback if time format is different
                try:
                    return datetime.strptime(str(time_str), "%H:%M:%S").time()
                except ValueError:
                    return None

        def parse_date(date_str):
            if not date_str:
                return None
            try:
                # Expected format from typical HTML5 date input: YYYY-MM-DD
                return datetime.strptime(str(date_str), "%Y-%m-%d").date()
            except ValueError:
                try:
                    return datetime.strptime(str(date_str), "%d/%m/%Y").date()
                except ValueError:
                    return None

        event_data = {
            "brand_name": brand_name,
            "event_name": event_name,
            "event_address": event_address,
            "time_in": parse_time(time_in),
            "time_out": parse_time(time_out),
            "summary": summary,
            "picture": picture_path,
            "price": price,
            "category": category,
            "date": parse_date(date),
            "account_name": account_name,
            "account_number": account_number,
            "bank": bank,
            "vip_price": vip_price,
            "vvip_price": vvip_price,
            "vvvip_price": vvvip_price,
            "table_price": table_price
        }

        event = event_service.create_event(event_data)
        if not event:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to create event"
            )

        return {
            "message": "Event created successfully",
            "userInfo": event
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.put("/updateEvent", response_model=Dict[str, Any])
async def update_event(
    event_id: int = Form(...),
    brand_name: str = Form(None),
    event_name: str = Form(None),
    event_address: str = Form(None),
    time_in: str = Form(None),
    time_out: str = Form(None),
    summary: str = Form(None),
    price: float = Form(None),
    category: str = Form(None),
    date: str = Form(None),
    account_name: str = Form(None),
    account_number: str = Form(None),
    bank: str = Form(None),
    vip_price: float = Form(None),
    vvip_price: float = Form(None),
    vvvip_price: float = Form(None),
    table_price: float = Form(None),
    file: UploadFile = File(None),
    current_user: Dict = Depends(get_current_user),
):
    """Update an existing event"""
    try:
        picture_path = None
        if file:
            picture_path = file_service.save_upload_file(file)

        def parse_time(time_str):
            if not time_str or isinstance(time_str, datetime):
                return time_str
            try:
                # the file imports datetime at the top `from datetime import datetime`
                return datetime.strptime(str(time_str), "%H:%M").time()
            except ValueError:
                # Fallback if time format is different
                try:
                    return datetime.strptime(str(time_str), "%H:%M:%S").time()
                except ValueError:
                    return None

        def parse_date(date_str):
            if not date_str or isinstance(date_str, datetime):
                return date_str
            try:
                # Expected format from typical HTML5 date input: YYYY-MM-DD
                return datetime.strptime(str(date_str), "%Y-%m-%d").date()
            except ValueError:
                try:
                    return datetime.strptime(str(date_str), "%d/%m/%Y").date()
                except ValueError:
                    return None

        event_data: Dict[str, Any] = {
            "brand_name": brand_name,
            "event_name": event_name,
            "event_address": event_address,
            "time_in": parse_time(time_in),
            "time_out": parse_time(time_out),
            "summary": summary,
            "picture": picture_path,
            "price": price,
            "category": category,
            "date": parse_date(date),
            "account_name": account_name,
            "account_number": account_number,
            "bank": bank,
            "vip_price": vip_price,
            "vvip_price": vvip_price,
            "vvvip_price": vvvip_price,
            "table_price": table_price,
        }

        updated = event_service.update_event(event_id, event_data)
        if not updated:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Event not found or update failed",
            )

        return {"message": "Event updated successfully", "updatedEvent": updated}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )

@router.get("/getEvent", response_model=Dict[str, Any])
@router.get("/getEvent/{eventId}", response_model=Dict[str, Any])
async def get_event(eventId: Optional[int] = None):
    """Get event by ID"""
    if not eventId:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Event ID is required"
        )

    event = event_service.get_event(eventId)

    if not event:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found"
        )

    # The frontend expects 'table' at the root level
    table_categories = event.pop("table_categories", [])

    return {
        "event": [event],
        "table": table_categories
    }

@router.get("/getAllEvent", response_model=Dict[str, Any])
async def get_all_events():
    """Get all events"""
    events = event_service.get_all_events()

    if not events:
        return {"event": []}

    return {"event": events}


@router.get("/getEventCreated", response_model=List[Dict[str, Any]])
async def get_event_created(brand: str):
    """Get events created by a specific brand/creator"""
    events = event_service.get_events_by_brand(brand)
    if not events:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User has not created any event",
        )
    return events

@router.get("/getEventByCategory/{category}", response_model=List[Dict[str, Any]])
async def get_events_by_category(category: str):
    """Get events by category"""
    return event_service.get_events_by_category(category)


@router.get("/eventCategory", response_model=Dict[str, Any])
async def get_events_by_category_query(category: str):
    """Get events by category (query param variant for legacy compatibility)"""
    events = event_service.get_events_by_category(category)
    return {"event": events}


@router.post("/tableCreation", response_model=Dict[str, Any])
async def table_creation(payload: TableCreationRequest):
    """Create table categories for an event.

    Expects JSON body with:
    - event_id: int
    - tables: list[{tableName, tablePrice, tableCapacity, available_tables?}]
    """
    # Convert Pydantic models to dicts for the service layer
    tables_data = [t.model_dump(by_alias=True) for t in payload.tables]

    created = event_service.create_table_categories(payload.event_id, tables_data)
    return {
        "message": f"{len(created)} table(s) created",
        "tableInfo": created,
    }


@router.put("/updateTableCreation", response_model=Dict[str, Any])
async def update_table_creation(payload: TableUpdateRequest):
    """Update existing table categories.

    Expects JSON body with:
    - tables: list[{id, tableName, tablePrice, tableCapacity, available_tables?}]
    """
    # Convert Pydantic models to dicts for the service layer
    # Note: Repository handles both 'id' and the data fields
    tables_data = [t.model_dump(by_alias=True, exclude_none=True) for t in payload.tables]

    updated = event_service.update_table_categories(tables_data)
    return {
        "message": f"{len(updated)} table(s) updated successfully",
        "updatedTables": updated,
    }

@router.post("/attendEvent", response_model=Dict[str, Any])
async def attend_event(
    background_tasks: BackgroundTasks,
    event_id: int = Form(...),
    email: Optional[str] = Form(None),
    ticket_type: Optional[str] = Form("Regular"),
    qrcode_url: Optional[str] = Form(None),
    token: Optional[str] = Form(None),
    id: Optional[str] = Form(None),
    current_user: Optional[Dict] = Depends(optional_current_user),
):
    """Attend an event (purchase ticket)"""
    event = event_service.get_event(event_id)
    if not event:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found"
        )

    # Prevent ticket purchases for past events
    from datetime import date, datetime
    event_date_val = event.get("date")
    parsed_date = None

    if isinstance(event_date_val, date) and not isinstance(event_date_val, datetime):
        parsed_date = event_date_val
    elif isinstance(event_date_val, datetime):
        parsed_date = event_date_val.date()
    elif isinstance(event_date_val, str):
        try:
            date_str = event_date_val.split("T")[0] if "T" in event_date_val else event_date_val
            parsed_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            pass

    if parsed_date and parsed_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot purchase tickets for a past event"
        )

    if not email or len(email.strip()) == 0:
        if current_user:
            email = current_user.get("email")
        if not email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email is required"
            )

    if not ticket_type or len(ticket_type.strip()) == 0:
        ticket_type = "Regular"

    # Get or create user_id
    if current_user:
        user_id = current_user["id"]
    else:
        from app.repo.repositories import UserRepository
        import uuid
        existing_user = UserRepository.get_by_email(email)
        if existing_user:
            user_id = existing_user["id"]
        else:
            guest_username = f"guest_{email.split('@')[0]}_{uuid.uuid4().hex[:6]}"
            new_user = UserRepository.create(username=guest_username, email=email, password_hash="guest_no_password")
            user_id = new_user["id"] if new_user else 1

    ticket_data = {
        "event_id": event_id,
        "user_id": user_id,
        "email": email,
        "qrcode_url": qrcode_url,
        "ticket_type": ticket_type
    }

    provided_token = token or id
    if provided_token and len(provided_token.strip()) > 0:
        ticket_data["token"] = provided_token.strip()

    ticket = ticket_service.create_ticket(ticket_data)
    if not ticket:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to create ticket"
        )

    # Send confirmation email with full ticket details, code, QR code & artwork
    from urllib.parse import quote_plus
    from datetime import time as time_type
    import html as html_lib

    username = (current_user.get('username') if current_user else None) or email.split('@')[0]
    event_name = event.get('event_name') or 'Event'
    event_pic = (event.get('picture') or '').strip()
    event_category = (event.get('category') or 'Exclusive Event').strip()
    brand_name = (event.get('brand_name') or 'EchelonTix').strip()
    venue = (event.get('event_address') or 'Venue TBA').strip()
    resolved_ticket_type = (ticket.get('ticket_type') or ticket_type or 'Regular').strip()
    ticket_token = ticket.get('token') or ''
    ticket_code = ticket.get('ticket_code') or ticket_token
    ticket_qrcode = (ticket.get('qrcode_url') or qrcode_url or '').strip()

    # Format event date nicely (e.g., "Dec 10, 2026")
    if parsed_date:
        formatted_date = parsed_date.strftime("%b %d, %Y")
    else:
        formatted_date = str(event.get('date') or 'TBA')

    # Format event time nicely (e.g., "08:00 PM - 11:30 PM")
    def _format_time_val(val) -> Optional[str]:
        if val is None or val == "":
            return None
        if isinstance(val, time_type):
            return val.strftime("%I:%M %p").lstrip("0")
        val_str = str(val).strip()
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                return datetime.strptime(val_str, fmt).strftime("%I:%M %p").lstrip("0")
            except ValueError:
                continue
        return val_str

    t_in = _format_time_val(event.get('time_in'))
    t_out = _format_time_val(event.get('time_out'))
    if t_in and t_out:
        formatted_time = f"{t_in} – {t_out}"
    elif t_in:
        formatted_time = t_in
    else:
        formatted_time = "TBA"

    # Build email-safe HTTPS QR code URL (email clients block data: URIs)
    if not ticket_qrcode or not ticket_qrcode.lower().startswith(("http://", "https://")):
        qr_payload = quote_plus(str(ticket_code or ticket_token or f"EVENT-{event_id}"))
        email_qrcode_url = f"https://api.qrserver.com/v1/create-qr-code/?size=240x240&margin=8&data={qr_payload}"
    else:
        email_qrcode_url = ticket_qrcode

    # Build event artwork block only when an image exists
    event_image_url = ""
    if event_pic:
        event_image_url = event_pic if event_pic.startswith(("http://", "https://")) else f"https://app.samdavweb.org.ng/{event_pic.lstrip('/')}"

    if event_image_url:
        safe_img_url = html_lib.escape(event_image_url, quote=True)
        safe_event_alt = html_lib.escape(str(event_name), quote=True)
        event_image_block = (
            '<tr>'
            '<td style="padding: 20px 24px 0 24px; background-color: #111115;">'
            '<table border="0" cellpadding="0" cellspacing="0" width="100%" style="border-radius: 12px; overflow: hidden; border: 1px solid #2A251B;">'
            '<tr>'
            '<td style="background-color: #08080A; text-align: center;">'
            f'<img src="{safe_img_url}" alt="{safe_event_alt}" width="512" style="width: 100%; max-width: 512px; height: auto; max-height: 280px; object-fit: cover; display: block; border-radius: 11px;" />'
            '</td>'
            '</tr>'
            '</table>'
            '</td>'
            '</tr>'
        )
    else:
        event_image_block = ""

    html_body = EmailService.render_template(
        "payment_success.html",
        {
            "username": html_lib.escape(str(username)),
            "attendee_email": html_lib.escape(str(email)),
            "event_name": html_lib.escape(str(event_name)),
            "brand_name": html_lib.escape(str(brand_name)),
            "event_date": html_lib.escape(str(formatted_date)),
            "event_time": html_lib.escape(str(formatted_time)),
            "venue": html_lib.escape(str(venue)),
            "category": html_lib.escape(str(event_category)),
            "ticket_type": html_lib.escape(str(resolved_ticket_type).upper()),
            "token": html_lib.escape(str(ticket_token)),
            "ticket_token": html_lib.escape(str(ticket_token)),
            "ticket_code": html_lib.escape(str(ticket_code)),
            "qrcode_url": html_lib.escape(str(email_qrcode_url), quote=True),
            "event_image_url": html_lib.escape(str(event_image_url), quote=True),
            "event_image_block": event_image_block,
        },
    )

    email_subject = f"Your EchelonTix Pass: {event_name} [{ticket_code}]"

    # Send confirmation email in background so the request returns quickly
    background_tasks.add_task(
        email_service._send_sync,
        email,
        email_subject,
        html_body,
        True,
    )

    # Return ticket details merged at root level and nested for maximum compatibility
    response_data = {
        "message": "Event attended successfully",
        "ticket": ticket,
        "token": ticket_token,
        "ticket_token": ticket_token,
        "ticket_code": ticket_code,
        "qrcode_url": ticket_qrcode
    }
    # Merge all ticket keys into the root response dictionary
    response_data.update(ticket)
    return response_data

@router.get("/getAttendedEvents", response_model=Dict[str, Any])
async def get_attended_events(current_user: Dict = Depends(get_current_user)):
    """Get all events attended by current user"""
    tickets = ticket_service.get_user_tickets(current_user["id"])

    return {"event": tickets}

@router.get("/getAttendee", response_model=List[Dict[str, Any]])
@router.get("/getAttendee/{eventId}", response_model=List[Dict[str, Any]])
async def get_attendees(eventId: Optional[int] = None):
    """Get all attendees for an event"""
    if not eventId:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Event ID is required"
        )

    return ticket_service.get_event_attendees(eventId)

@router.delete("/deleteEvent")
async def delete_event(
    event_id: int = Form(...),
    current_user: Dict = Depends(get_current_user)
):
    """Delete an event"""
    success = event_service.delete_event(event_id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found"
        )

    return {"message": "Event Deleted Successfully"}

@router.delete("/deleteTicket")
async def delete_ticket(
    token: str = Form(...),
    current_user: Dict = Depends(get_current_user)
):
    """Delete a ticket by token"""
    success = ticket_service.delete_ticket_by_token(token)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Token not found or invalid token"
        )

    return {"message": "Token deleted successfully"}

@router.post("/verifyToken", response_model=Dict[str, Any])
async def verify_token(token: str = Form(...)):
    """Verify event token"""
    import logging
    logging.info(f"Received token for verification: '{token}'")

    ticket = ticket_service.get_ticket_by_token(token)

    if not ticket:
        logging.error(f"Ticket not found for token: {token}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid token"
        )

    # Check if already verified
    if ticket.get('isVerified'):
        logging.warning(f"Token already verified: {token}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This ticket has already been verified and used"
        )

    # Mark ticket as verified
    ticket_id = ticket.get('id')
    updated_ticket = ticket_service.verify_ticket(ticket_id)
    logging.info(f"Ticket {ticket_id} marked as verified")

    user_id = ticket.get('user_id')
    event_id = ticket.get('event_id')

    logging.info(f"Ticket details - user_id: {user_id}, event_id: {event_id}")

    # Get user details
    from app.repo.repositories import UserProfileRepository, CreatorProfileRepository
    user_profile = UserProfileRepository.get_by_user_id(user_id)
    if not user_profile:
        logging.info(f"UserProfile not found for user_id {user_id}, trying CreatorProfile")
        user_profile = CreatorProfileRepository.get_by_user_id(user_id)

    logging.info(f"User profile: {user_profile}")

    # Get event details
    event = event_service.get_event(event_id)
    logging.info(f"Event: {event}")

    if not event:
        logging.error(f"Event not found for event_id: {event_id}")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found"
        )

    # User profile is optional - they may not have created one yet
    if not user_profile:
        logging.warning(f"User profile not found for user_id {user_id}, returning ticket without profile")

    return {
        "message": "Token verified successfully",
        "ticket": updated_ticket,
        "user": user_profile,  # Can be None if user hasn't created profile yet
        "event": event
    }


@router.get("/getDashboard", response_model=Dict[str, Any])
async def get_dashboard(brand: str):
    """Get dashboard statistics for a brand's events"""
    dashboard = event_service.get_dashboard(brand)
    if not dashboard:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No events found for this brand",
        )
    return dashboard
