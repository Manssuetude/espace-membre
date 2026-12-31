# Invitation Requests API Documentation

Côté membre seulement depuis EM-026. Le membre demande une invitation depuis l'EM ; l'Espace
Bureau y répond (EB-112 : `status`, `reviewed_by`, `reviewed_at` de `invitation_requests`, raison
d'un refus dans `bureau.invitation_request_refusals`) et envoie lui-même la réponse par mail.
L'EM montre au membre ses demandes, la réponse et la raison d'un refus, lue dans la vue
`bureau.v_refus_invitations` (EM-074), jamais qui a répondu.

Routes retirées avec l'admin v1 (EM-026) : `GET /requests`, `GET /requests/{id}` et
`POST /requests/{id}/review`. Le mail aux admins à chaque nouvelle demande (lien vers
`/admin/membres`) ne part plus : le Bureau voit les demandes dans l'EB.

## Base URL
All endpoints are prefixed with `/api/v1/invites`

---

## 1. Create Invitation Request

**Endpoint:** `POST /api/v1/invites/requests`

**Description:** Allows members to create an invitation request. The Bureau answers it in the Espace Bureau (EB-112).

**Authentication:** Required (Member, Admin, or Super Admin)

**Request Payload:**
```json
{
  "email": "invitee@example.com",
  "fullName": "John Doe",
  "reason": "This person is interested in our community and would benefit from attending this session.",
  "sessionId": "550e8400-e29b-41d4-a716-446655440000"
}
```

**Field Descriptions:**
- `email` (string, required): Email address of the person to invite (must be valid email format)
- `fullName` (string, required): Full name of the person to invite (1-200 characters)
- `reason` (string, required): Reason why the member wants to invite this person (minimum 1 character)
- `sessionId` (string, required): UUID of the session to invite the person to

**Success Response (200 OK):**
```json
{
  "success": true,
  "message": "Demande d'invitation créée avec succès. Elle sera examinée par un administrateur.",
  "data": {
    "id": "660e8400-e29b-41d4-a716-446655440000",
    "email": "invitee@example.com",
    "fullName": "John Doe",
    "reason": "This person is interested in our community and would benefit from attending this session.",
    "sessionId": "550e8400-e29b-41d4-a716-446655440000",
    "sessionTitle": "Session Title",
    "requestedBy": "770e8400-e29b-41d4-a716-446655440000",
    "requestedByName": "Jane Smith",
    "status": "pending",
    "reviewedBy": null,
    "reviewedByName": null,
    "reviewedAt": null,
    "createdAt": "2025-12-12T18:30:00.000000",
    "updatedAt": "2025-12-12T18:30:00.000000"
  }
}
```

**Error Responses:**

**400 Bad Request:**
```json
{
  "detail": "Session introuvable"
}
```
or
```json
{
  "detail": "Un utilisateur avec cet email existe déjà en tant que membre ou administrateur"
}
```
or
```json
{
  "detail": "Une demande d'invitation en attente existe déjà pour cet email et cette session"
}
```

**403 Forbidden:**
```json
{
  "detail": "Seuls les membres peuvent créer des demandes d'invitation"
}
```

**401 Unauthorized:**
```json
{
  "detail": "Invalid authentication credentials"
}
```

---

---

## 2. My Invitation Requests (EM-074)

**GET** `/api/v1/invites/requests/me`

Members only (a guest gets 403). The requests of the connected member, newest first.

```json
{
  "success": true,
  "data": [
    {
      "id": "uuid",
      "email": "toto@example.com",
      "fullName": "Toto Exemple",
      "sessionId": "uuid",
      "sessionTitle": "Séance de janvier",
      "status": "rejected",
      "reviewedAt": "2026-12-31T09:00:00",
      "refusalReason": "La séance est déjà complète.",
      "createdAt": "2026-12-30T10:00:00"
    }
  ]
}
```

- `status`: `pending`, `approved` or `rejected`.
- `refusalReason`: only for `rejected`, from `bureau.v_refus_invitations`. Null for a refusal
  from before EB-112, or when the view is missing (database without the EB schemas).
- Never `reviewedBy` nor who refused.

---

## Response Data Structure (POST /requests)

- `id`, `email`, `fullName`, `reason`, `sessionId`, `sessionTitle`
- `requestedBy`, `requestedByName`: the member who made the request
- `status` (`pending`), `reviewedAt` (null), `createdAt`, `updatedAt`
- Never who answered (EB-112).

## Notes

- The member receives a confirmation mail when the request is created.
- The system refuses a duplicate pending request for the same email and session, an address that
  is already a member, and a guest who reached their limit of invitations (EM-023).
