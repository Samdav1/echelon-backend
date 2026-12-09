import time
from fastapi import APIRouter, HTTPException, status, BackgroundTasks
from app.schema import (
    UserCreate, LoginRequest, TokenResponse,
    VerificationCodeRequest, ResendVerificationCodeRequest, VerifyCodeRequest, ResetPasswordRequest
)
from app.service.services import user_service
from app.service.email_service import email_service, cache_service, EmailService
from app.core.config import settings
from app.core.security import jwt_service
from app.repo.repositories import UserRepository

router = APIRouter(tags=["auth"])

# Keep pending signup payload in cache longer than the code expiry so users can
# resend a fresh verification code even after the previous code has expired.
SIGNUP_PENDING_TTL = 24 * 60 * 60  # 24 hours

@router.post("/signup", response_model=dict, status_code=status.HTTP_200_OK)
async def signup(data: UserCreate, background_tasks: BackgroundTasks):
    """Register a new user - Step 1: Request verification code"""
    email = data.email
    username = data.username
    password = data.password

    if not all([email, username, password]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email, username, and password are required"
        )

    # Check if user already exists
    existing_user = user_service.get_user_by_email(email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User already exists with email {email}"
        )

    # Generate verification code
    code = jwt_service.generate_verification_code()

    # Hash password for storage
    password_hash = jwt_service.hash_password(password)

    # Store pending signup in cache with separate code expiration timestamp
    cache_service.set(
        email,
        {
            'username': username,
            'email': email,
            'password': password_hash,
            'code': code,
            'code_expires_at': time.time() + settings.VERIFICATION_CODE_EXPIRY,
            'type': 'signup'
        },
        ttl=SIGNUP_PENDING_TTL,
    )

    # Send verification code via email using branded template
    html_body = EmailService.render_template(
        "verification_signup.html",
        {"username": username, "code": code},
    )

    # Send email in background so the request returns quickly
    background_tasks.add_task(
        email_service._send_sync,
        email,
        "Verification Code",
        html_body,
        True,
    )

    return {"message": "A verification code has been sent to your email"}

@router.post("/verify-code", response_model=dict, status_code=status.HTTP_200_OK)
async def verify_code(data: VerifyCodeRequest, background_tasks: BackgroundTasks):
    """Verify code and complete signup"""
    email = data.email
    code = data.code

    # Get cached user data
    cached_data = cache_service.get(email)

    if not cached_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid email or code expired"
        )

    # Check explicit code expiry (keeps pending signup cached so user can resend)
    code_expires_at = cached_data.get('code_expires_at')
    if code_expires_at is not None and time.time() > code_expires_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code expired. Please request a new code."
        )

    # Verify code
    if code != cached_data.get('code'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification code"
        )

    if cached_data.get('type') == 'signup':
        # Check if user already exists
        existing_user = UserRepository.get_by_username(cached_data.get('username'))
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Username already exists"
            )

        # Create user in database
        user = user_service.register_user(
            username=cached_data.get('username'),
            email=cached_data.get('email'),
            password_hash=cached_data.get('password')  # Already hashed
        )

        if not user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to register user"
            )

        # Generate JWT token
        access_token = jwt_service.create_token(
            data={"user_id": user["id"], "email": user["email"]}
        )

        # Send welcome email
        try:
            welcome_html = EmailService.render_template(
                "welcome_user.html",
                {"username": user.get("username", "there")},
            )
            background_tasks.add_task(
                email_service._send_sync,
                user["email"],
                "Welcome to Ticket Lounge",
                welcome_html,
                True,
            )
        except Exception:
            pass

        # Clear cache
        cache_service.delete(email)

        return {
            "message": "User registered successfully",
            "profile": {
                "user_id": user["id"],
                "username": user["username"],
                "email": user["email"]
            },
            "access_token": access_token,
            "token_type": "bearer"
        }

    elif cached_data.get('type') == 'resetpassword':
        # Update password in database
        success = user_service.reset_password(email, cached_data.get('password'))

        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        # Clear cache
        cache_service.delete(email)

        return {"message": "Password successfully updated"}

    else:
        # Default verification success (for send-verification-code)
        # Clear cache
        cache_service.delete(email)

        try:
            success_html = EmailService.render_template(
                "verification_success.html",
                {}
            )
            background_tasks.add_task(
                email_service._send_sync,
                email,
                "Email Verified Successfully",
                success_html,
                True,
            )
        except Exception:
            pass

        return {"message": "Verification successful"}

@router.post("/login", response_model=TokenResponse)
async def login(credentials: LoginRequest):
    """Login user and return JWT token"""
    user = user_service.authenticate_user(
        email=credentials.email,
        password=credentials.password
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    # Create JWT token
    access_token = jwt_service.create_token(
        data={"user_id": user["id"], "email": user["email"]}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "profile": user,
        "user_id": user["id"]
    }

@router.post("/resend-verification-code", response_model=dict, status_code=status.HTTP_200_OK)
async def resend_verification_code(data: ResendVerificationCodeRequest, background_tasks: BackgroundTasks):
    """Resend signup verification code whether the previous code has expired or not"""
    email = data.email

    # Do not resend signup verification for already-registered users
    existing_user = user_service.get_user_by_email(email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User already exists with email {email}"
        )

    cached_data = cache_service.get(email)
    code = jwt_service.generate_verification_code()
    code_expires_at = time.time() + settings.VERIFICATION_CODE_EXPIRY

    if cached_data and cached_data.get('type') == 'signup':
        username = cached_data.get('username')
        updated_payload = {
            **cached_data,
            'code': code,
            'code_expires_at': code_expires_at,
        }
        cache_service.set(email, updated_payload, ttl=SIGNUP_PENDING_TTL)
    elif data.username and data.password:
        username = data.username
        password_hash = jwt_service.hash_password(data.password)
        cache_service.set(
            email,
            {
                'username': username,
                'email': email,
                'password': password_hash,
                'code': code,
                'code_expires_at': code_expires_at,
                'type': 'signup',
            },
            ttl=SIGNUP_PENDING_TTL,
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No pending signup found for this email. Please sign up again."
        )

    html_body = EmailService.render_template(
        "verification_signup.html",
        {"username": username, "code": code},
    )

    background_tasks.add_task(
        email_service._send_sync,
        email,
        "Verification Code",
        html_body,
        True,
    )

    return {"message": "A new verification code has been sent to your email"}

@router.post("/send-verification-code", response_model=dict)
async def send_verification_code(data: VerificationCodeRequest, background_tasks: BackgroundTasks):
    """Send verification code to email (preserves pending signup state if present)"""
    email = data.email
    code = jwt_service.generate_verification_code()
    cached_data = cache_service.get(email)

    if cached_data and cached_data.get('type') == 'signup':
        # Preserve pending signup data so resending via this endpoint works for signup too
        updated_payload = {
            **cached_data,
            'code': code,
            'code_expires_at': time.time() + settings.VERIFICATION_CODE_EXPIRY,
        }
        cache_service.set(email, updated_payload, ttl=SIGNUP_PENDING_TTL)

        html_body = EmailService.render_template(
            "verification_signup.html",
            {"username": cached_data.get('username', ''), "code": code},
        )
    else:
        # Generic verification code flow
        cache_service.set(email, {
            'code': code,
            'code_expires_at': time.time() + settings.VERIFICATION_CODE_EXPIRY,
        })

        html_body = EmailService.render_template(
            "verification_generic.html",
            {"code": code},
        )

    background_tasks.add_task(
        email_service._send_sync,
        email,
        "Verification Code",
        html_body,
        True,
    )

    return {"message": "Verification code sent successfully"}

@router.post("/reset-password", response_model=dict)
async def reset_password(data: ResetPasswordRequest, background_tasks: BackgroundTasks):
    """Request password reset - Step 1"""
    email = data.email
    new_password = data.new_password

    # Check if user exists
    user = user_service.get_user_by_email(email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    # Generate verification code
    code = jwt_service.generate_verification_code()

    # Hash new password
    password_hash = jwt_service.hash_password(new_password)

    # Store in cache temporarily
    cache_service.set(email, {
        'password': password_hash,
        'code': code,
        'type': 'resetpassword'
    })

    # Send verification code using reset-password template
    html_body = EmailService.render_template(
        "reset_password_code.html",
        {"code": code},
    )

    background_tasks.add_task(
        email_service._send_sync,
        email,
        "Password Reset Code",
        html_body,
        True,
    )

    return {"message": "A verification code has been sent to your email"}
