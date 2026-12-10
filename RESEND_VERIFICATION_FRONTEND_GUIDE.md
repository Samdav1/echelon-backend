# Resend Signup Verification Code — Frontend Integration Guide

This guide documents how the frontend should integrate with the signup verification and resend verification code flow.

---

## Overview & Lifecycle

1. **Step 1 — Sign Up (`POST /auth/signup`)**: Sends a verification code to the user's email and stores the pending signup in server memory.
   - **Code validity:** `5 minutes` (`300s`).
   - **Pending signup retention:** `24 hours` (even after the 5-minute code expires, the user's pending signup stays cached so they can request a new code without re-entering their details).
2. **Step 2 — Resend Code (`POST /auth/resend-verification-code`)**: Can be called **whether the previous code is still active or has already expired**.
   - Generates a fresh verification code and resets the 5-minute expiry timer.
   - Immediately invalidates the previous code.
3. **Step 3 — Verify Code (`POST /auth/verify-code`)**: Validates the code, creates the user account, returns the JWT `access_token`, and clears the pending signup cache.
   - If the code is expired, the API returns `400` **without deleting the pending signup**, so the user can immediately click **Resend Code**.

---

## Endpoints

### 1. Resend Verification Code (Recommended)

**`POST /auth/resend-verification-code`**

Resends a new signup verification code to the user's email whether the previous code has expired or not.

#### Request Body (`application/json`)

| Field      | Type   | Required | Description |
| ---------- | ------ | -------- | ----------- |
| `email`    | string | **Yes**  | Valid email address used during signup. |
| `username` | string | No       | Optional (`min 3`, `max 255` chars). Fallback if the server restarted and the pending signup is no longer in memory. |
| `password` | string | No       | Optional (`min 8`, `max 255` chars). Fallback paired with `username` if the pending signup is no longer in memory. |

**Minimal payload (standard case):**
```json
{
  "email": "user@example.com"
}
```

**Fallback payload (optional, if you still hold signup form state in memory):**
```json
{
  "email": "user@example.com",
  "username": "johndoe",
  "password": "Password1"
}
```

#### Responses

- **`200 OK`** — New verification code generated and email queued.
  ```json
  {
    "message": "A new verification code has been sent to your email"
  }
  ```

- **`404 Not Found`** — No pending signup found for this email (e.g., server restarted or >24 hours elapsed) and `username`/`password` were not supplied. Prompt the user to sign up again.
  ```json
  {
    "detail": "No pending signup found for this email. Please sign up again."
  }
  ```

- **`409 Conflict`** — An account with this email is already registered and verified. Redirect the user to login.
  ```json
  {
    "detail": "User already exists with email user@example.com"
  }
  ```

- **`422 Unprocessable Entity`** — Validation error (e.g., invalid email format).

---

### 2. Verify Code

**`POST /auth/verify-code`**

#### Request Body (`application/json`)
```json
{
  "email": "user@example.com",
  "code": "123456"
}
```

#### Relevant Responses
- **`200 OK`** — Account created; returns `profile`, `access_token`, and `token_type`.
- **`400 Bad Request`** (Expired code):
  ```json
  {
    "detail": "Verification code expired. Please request a new code."
  }
  ```
  > When this happens, keep the user on the verification screen and highlight the **Resend Code** button.
- **`400 Bad Request`** (Wrong code):
  ```json
  {
    "detail": "Invalid verification code"
  }
  ```
- **`400 Bad Request`** (No cached entry at all):
  ```json
  {
    "detail": "Invalid email or code expired"
  }
  ```

---

### 3. Legacy Endpoint Compatibility (`POST /auth/send-verification-code`)

If any existing frontend screen calls `POST /auth/send-verification-code` with `{ "email": "user@example.com" }` while a signup is pending, the backend now **preserves the pending signup data** and sends the signup verification email instead of overwriting the cache.

New frontend code should still prefer **`POST /auth/resend-verification-code`** so it gets explicit `404`/`409` feedback for signup flows.

---

## Frontend Implementation Example (TypeScript / React)

```ts
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL;

export interface ResendCodePayload {
  email: string;
  username?: string;
  password?: string;
}

export async function resendVerificationCode(payload: ResendCodePayload) {
  const response = await fetch(`${API_BASE_URL}/auth/resend-verification-code`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  const data = await response.json();

  if (!response.ok) {
    const error = new Error(data.detail || "Failed to resend verification code") as Error & {
      status?: number;
    };
    error.status = response.status;
    throw error;
  }

  return data as { message: string };
}
```

### Recommended UI Behavior

- **Cooldown timer:** Disable the **Resend Code** button for `30–60 seconds` after signup and after each resend click to prevent spamming email delivery.
- **Clear old input:** When a resend succeeds, clear the OTP/code input field because the previous code is immediately invalidated.
- **Error handling:**
  - `409`: Show `"Account already verified"` and redirect to the login page.
  - `404`: Show `"Session expired, please sign up again"` and navigate back to the signup form.
  - `400` on `/auth/verify-code` with `"expired"`: Prompt the user to click **Resend Code** without leaving the verification screen.
