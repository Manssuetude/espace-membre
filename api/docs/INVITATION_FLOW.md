# Invitation Flow - Frontend Integration Guide

> **v1. À lire avec [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md).** Ce guide décrit l'API actuelle (v1). En v2, les routes d'administration (`admin`, `super_admin`) partent dans l'Espace Bureau et sont retirées de l'EM au fil d'EM-026 : ne pas les étendre ni en ajouter. Écart v2 : les invitations et la décision sur les invités se font dans l'EB ; l'EM garde l'accès invité et le passage en membre.

Complete guide to the invitation system flow with all API endpoints, request/response payloads, and error handling.

---

## Table of Contents

1. [Overview](#overview)
2. [Admin Flow: Creating Invitations](#admin-flow-creating-invitations)
3. [Guest Flow: Using Invitations](#guest-flow-using-invitations)
4. [API Endpoints Reference](#api-endpoints-reference)
5. [Error Scenarios](#error-scenarios)

---

## Overview

The Bureau invites guests to specific sessions from the Espace Bureau (EB-037). The flow consists of:

1. **The Bureau creates the invite (EB)** → Email sent to guest
2. **Guest clicks link** → Validates invite code
3. **Guest requests OTP** → Receives OTP via email
4. **Guest registers** → Creates account, auto-registers for session, receives JWT token

---

## Admin Flow: Creating Invitations

Retiré de l'EM avec EM-026 : l'Espace Bureau crée, liste et annule les invitations et ajoute une
séance à un invité (EB-037). Les routes `POST /invites`, `GET /invites`, `GET /invites/{id}`,
`POST /invites/{id}/cancel` et `POST /invites/guests/{guest_id}/sessions` n'existent plus. L'EM
garde la validation du lien et l'inscription de l'invité ci-dessous.

---

## Guest Flow: Using Invitations

### Step 1: Validate Invite Code

When guest clicks the invite link, validate the code to show session information.

**Endpoint:** `GET /api/v1/invites/validate/{code}`

**Headers:** None (Public endpoint)

**Example:** `GET /api/v1/invites/validate/abc123xyz789`

**Success Response (200) - Valid Invite:**
```json
{
  "valid": true,
  "email": "guest@example.com",
  "sessionId": "550e8400-e29b-41d4-a716-446655440000",
  "sessionTitle": "Workshop on Leadership",
  "expiresAt": "2024-12-01T10:00:00",
  "message": null
}
```

**Success Response (200) - Invalid Invite:**
```json
{
  "valid": false,
  "email": null,
  "sessionId": null,
  "sessionTitle": null,
  "expiresAt": null,
  "message": "Code d'invitation invalide"
}
```

**Possible Messages:**
- `"Code d'invitation invalide"` - Code doesn't exist
- `"Cette invitation a déjà été utilisée"` - Already used
- `"Cette invitation a été annulée"` - Cancelled by admin
- `"Cette invitation a expiré"` - Past expiration date

---

### Step 2: Request OTP

Guest requests OTP to be sent to the email associated with the invite code.

**Endpoint:** `POST /api/v1/auth/send-otp-invite`

**Headers:**
```
Content-Type: application/json
```

**Request Body:**
```json
{
  "code": "abc123xyz789"
}
```

**Success Response (200):**
```json
{
  "success": true,
  "message": "OTP envoyé avec succès",
  "data": {
    "message": "OTP envoyé avec succès",
    "expiresIn": 600
  }
}
```

**Note:** `expiresIn` is in seconds (default: 600 seconds = 10 minutes)

**Error Responses:**
- **400 Bad Request**: Invalid or expired invite code
  ```json
  {
    "detail": "Code d'invitation invalide"
  }
  ```

---

### Step 3: Register Guest

Guest completes registration with their name and OTP code.

**Endpoint:** `POST /api/v1/auth/register-guest`

**Headers:**
```
Content-Type: application/json
```

**Request Body:**
```json
{
  "code": "abc123xyz789",
  "firstName": "Jane",
  "lastName": "Doe",
  "otp": "123456"
}
```

**Success Response (200):**
```json
{
  "success": true,
  "message": "Inscription réussie",
  "data": {
    "accessToken": "<JWT>",
    "refreshToken": null,
    "user": {
      "id": "880e8400-e29b-41d4-a716-446655440000",
      "email": "guest@example.com",
      "firstName": "Jane",
      "lastName": "Doe",
      "role": "guest",
      "avatar": null
    }
  }
}
```

**What Happens:**
- Guest account is created (or updated if already exists as guest)
- Guest is automatically registered for the session
- Invite is marked as used
- JWT token is returned for authentication

**Error Responses:**
- **400 Bad Request**: Invalid invite code or OTP
  ```json
  {
    "detail": "Code d'invitation ou OTP invalide"
  }
  ```

---

## API Endpoints Reference

### Public Endpoints (No Authentication)

#### Validate Invite Code
- **GET** `/api/v1/invites/validate/{code}`
- **Auth:** None
- **Returns:** `ValidateInviteResponse`

#### Send OTP for Invite
- **POST** `/api/v1/auth/send-otp-invite`
- **Auth:** None
- **Body:** `SendOTPForInviteRequest`
- **Returns:** `SendOTPResponse`

#### Register Guest
- **POST** `/api/v1/auth/register-guest`
- **Auth:** None
- **Body:** `GuestRegisterRequest`
- **Returns:** `VerifyOTPResponse`

---

## Error Scenarios

### Invalid Invite Code
**When:** Code doesn't exist or is invalid
**Response:**
```json
{
  "valid": false,
  "message": "Code d'invitation invalide"
}
```

### Expired Invite
**When:** Invite has passed its expiration date (7 days)
**Response:**
```json
{
  "valid": false,
  "message": "Cette invitation a expiré"
}
```

### Already Used Invite
**When:** Guest tries to use an invite that was already used
**Response:**
```json
{
  "valid": false,
  "message": "Cette invitation a déjà été utilisée"
}
```

### Cancelled Invite
**When:** Admin cancelled the invite
**Response:**
```json
{
  "valid": false,
  "message": "Cette invitation a été annulée"
}
```

### Limit of Invitations Reached

A guest receives at most 3 invitations, plus the exceptions the Espace Bureau grants
(`guest_limit_exceptions`). The count is read in the view `public.guest_invitation_counts`
(`remaining`), the only definition of it (`app/services/guest_limit.py`). When `remaining` is 0,
the EM refuses with **400** `limite de 3 séances atteinte, voir l'Intégration`:

- `POST /api/v1/invites` (and the approval of a request, checked before it is saved, so the
  request stays pending);
- `POST /api/v1/invites/guests/{guest_id}/sessions` (`add_session_to_guest`);
- `POST /api/v1/invites/requests` (the request of a member).

An address that is not a guest yet (a first invitation) is never blocked.

### Duplicate Pending Invite
**When:** Admin tries to create invite for email that already has pending invite
**Response:**
```json
{
  "detail": "Une invitation en attente existe déjà pour cet email"
}
```

### User Already Exists
**When:** Admin tries to invite email that belongs to existing member/admin
**Response:**
```json
{
  "detail": "Un utilisateur avec cet email existe déjà en tant que membre ou administrateur"
}
```

### Invalid OTP
**When:** Guest provides wrong OTP or OTP expired
**Response:**
```json
{
  "detail": "Code d'invitation ou OTP invalide"
}
```

### Session Not Found
**When:** Admin tries to create invite for non-existent session
**Response:**
```json
{
  "detail": "Session introuvable"
}
```

---

## Data Models

### ValidateInviteResponse
```typescript
{
  valid: boolean;
  email: string | null;
  sessionId: string | null;
  sessionTitle: string | null;
  expiresAt: string | null;
  message: string | null;
}
```

### SendOTPForInviteRequest
```typescript
{
  code: string;  // Invite code
}
```

### GuestRegisterRequest
```typescript
{
  code: string;      // Invite code
  firstName: string;
  lastName: string;
  otp: string;       // 6-digit OTP
}
```

### VerifyOTPResponse
```typescript
{
  accessToken: string;
  refreshToken: string | null;
  user: {
    id: string;
    email: string;
    firstName: string;
    lastName: string;
    role: "guest";
    avatar: string | null;
  };
}
```

---

## Flow Summary

### Complete Guest Journey

1. **Guest receives email** with invite link: `{FRONTEND_BASE_URL}/invitation/{code}`
2. **Frontend extracts code** from URL
3. **Validate code**: `GET /api/v1/invites/validate/{code}`
   - If invalid: Show error message
   - If valid: Display session info and registration form
4. **User enters name** and clicks "Request OTP"
5. **Request OTP**: `POST /api/v1/auth/send-otp-invite` with code
6. **User receives OTP** via email
7. **User enters OTP** and submits form
8. **Register**: `POST /api/v1/auth/register-guest` with code, firstName, lastName, otp
9. **Receive JWT token** and user info
10. **Store token** and redirect to session or dashboard

### Complete Admin Journey

1. **Admin selects session** to invite guests to
2. **Admin enters email** and clicks "Send Invitation"
3. **Create invite**: `POST /api/v1/invites` with email and sessionId
4. **Email sent automatically** to guest
5. **Admin can view invites**: `GET /api/v1/invites` with filters
6. **Admin can cancel**: `POST /api/v1/invites/{id}/cancel` if needed

---

## Notes

- **Invite expiration**: 7 days from creation
- **OTP expiration**: 10 minutes from generation
- **Auto-registration**: Guest is automatically registered for session upon registration
- **Guest restrictions**: Guests can only see sessions they're registered for
- **Email sending**: Automatic when invite is created (no separate endpoint needed)
- **JWT token**: Valid for 7 days (10080 minutes) as configured
- **Invite status**: Automatically set to "expired" when past expiration date

