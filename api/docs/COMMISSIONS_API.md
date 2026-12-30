## Commissions API Documentation

> **v1. À lire avec [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md).** Ce guide décrit l'API actuelle (v1). En v2, les routes d'administration (`admin`, `super_admin`) partent dans l'Espace Bureau et sont retirées de l'EM au fil d'EM-026 : ne pas les étendre ni en ajouter. Écarts v2 : le responsable n'est plus `commissions.leader_id` mais `commission_members.role = leader` ; les candidatures sont envoyées depuis l'EM et décidées dans l'EB.

> **Administration retirée (EM-026, étape 1).** La création, la modification, la suppression, l'archivage d'une commission, son responsable, son vice et l'ajout ou le retrait d'un membre se font dans l'Espace Bureau. Les routes `POST /commissions`, `PATCH` et `DELETE /commissions/{id}`, `PUT` et `DELETE /commissions/{id}/leader`, `POST /commissions/{id}/members` et `DELETE /commissions/{id}/members/{userId}` n'existent plus (404 ou 405). L'EM lit ce que l'EB écrit (`leader_id`, lignes de `commission_members`, `status`). Seule la décision sur les candidatures reste ici jusqu'à EB-023 (section 2).

> **Membres actuels (EB-010).** L'EB ferme une ligne de `commission_members` (`left_at`) au lieu de la supprimer. Dans l'EM, seules les lignes où `left_at` est vide sont des membres : listes, détail, nombre de membres, `isMember`, « mes commissions », contrôle « déjà membre » et `maxMembers`. Une personne partie peut recandidater, et son approbation ouvre une nouvelle ligne ; l'ancienne reste comme historique. Les colonnes ajoutées par EB-010 (`applications_open`, liens, archivage) ne sont pas encore renvoyées (EM-015).

Base URL: `/api/v1/commissions`

All endpoints require authentication via Bearer token in the `Authorization` header.

### Roles

- **Super Admin**: `super_admin` – Can decide applications (until EB-023)
- **Admin**: `admin` – Can view commissions
- **Commission Leader**: User set as `leader_id` of a commission by the Espace Bureau – Can decide the applications to their commission (until EB-023)
- **Member**: `member` – Can view and apply to commissions
- **Guest**: `guest` – Can view commissions but cannot apply

---

## Table of Contents

2. [Super Admin or Leader Endpoints (transitoire)](#2-super-admin-or-leader-endpoints-transitoire-jusquà-eb-023)
   - [List Applications](#22-get-apicommissionsidapplications)
   - [Approve Application](#23-post-apicommissionsidapplicationsappidapprove)
   - [Reject Application](#24-post-apicommissionsidapplicationsappidreject)
3. [All Authenticated Users](#3-all-authenticated-users-endpoints)
   - [List Commissions](#31-get-apicommissions)
   - [Get Commission Details](#32-get-apicommissionsid)
   - [Apply to Commission](#33-post-apicommissionsidapply)
   - [Withdraw Application](#34-delete-apicommissionsidapply)
   - [Get My Commissions](#35-get-apicommissionsme)
   - [Get My Applications](#36-get-apicommissionsmeapplications)
4. [Data Models](#4-data-models)

---

## 2. Super Admin or Leader Endpoints (transitoire, jusqu'à EB-023)

> Ces trois routes (liste, approbation, refus des candidatures) restent dans l'EM avec les mêmes gardes tant que l'EB ne décide pas les candidatures. Elles partent, avec l'onglet « Candidatures » de l'admin v1, avec EB-023 (candidatures aux commissions, lot 1 côté EB).

These endpoints can be accessed by super admins or the commission's designated leader.

### 2.2 GET `/api/v1/commissions/{id}/applications`

List applications for a commission.

- **Access**: Super Admin or Commission Leader

**Headers**:

```text
Authorization: Bearer <access_token>
```

**Path parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `id` | string (UUID) | Commission ID |

**Query parameters**:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `status` | string | all | Filter by status: `pending`, `approved`, `rejected` |
| `page` | integer | 1 | Page number (min: 1) |
| `limit` | integer | 10 | Items per page (1-100) |

**Example request**:

```text
GET /api/v1/commissions/a1b2c3d4-5678-90ab-cdef-111111111111/applications?status=pending&page=1&limit=20
```

**Success response** (200):

```json
{
  "success": true,
  "data": {
    "data": [
      {
        "id": "app-1111-1111-1111-111111111111",
        "user": {
          "id": "u2222222-2222-2222-2222-222222222222",
          "firstName": "Jane",
          "lastName": "Smith",
          "avatarUrl": null
        },
        "reason": "I have experience in digital marketing and would love to contribute to the communication efforts of the association.",
        "status": "pending",
        "createdAt": "2026-02-06T11:00:00Z",
        "reviewedAt": null,
        "reviewedBy": null,
        "rejectionReason": null
      }
    ],
    "total": 1,
    "page": 1,
    "limit": 20,
    "totalPages": 1
  }
}
```

**Error responses**:

- **404 Not Found** – Commission not found
- **403 Forbidden** – Not authorized to view applications

---

### 2.3 POST `/api/v1/commissions/{id}/applications/{appId}/approve`

Approve a pending application, making the user a member.

- **Access**: Super Admin or Commission Leader

**Headers**:

```text
Authorization: Bearer <access_token>
```

**Path parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `id` | string (UUID) | Commission ID |
| `appId` | string (UUID) | Application ID |

**Example request**:

```text
POST /api/v1/commissions/a1b2c3d4-5678-90ab-cdef-111111111111/applications/app-1111-1111-1111-111111111111/approve
```

**Success response** (200):

```json
{
  "success": true,
  "message": "Candidature approuvée avec succès",
  "data": {
    "id": "app-1111-1111-1111-111111111111",
    "user": {
      "id": "u2222222-2222-2222-2222-222222222222",
      "firstName": "Jane",
      "lastName": "Smith",
      "avatarUrl": null
    },
    "reason": "I have experience in digital marketing...",
    "status": "approved",
    "createdAt": "2026-02-06T11:00:00Z",
    "reviewedAt": "2026-02-06T12:00:00Z",
    "reviewedBy": {
      "id": "u1234567-89ab-cdef-0123-456789abcdef",
      "firstName": "John",
      "lastName": "Doe",
      "avatarUrl": null
    },
    "rejectionReason": null
  }
}
```

**Email notification**: An email is sent to the applicant congratulating them and informing them they are now a member of the commission.

**Error responses**:

- **404 Not Found** – Commission or application not found
- **400 Bad Request** – Application already processed or commission at max capacity
- **403 Forbidden** – Not authorized

---

### 2.4 POST `/api/v1/commissions/{id}/applications/{appId}/reject`

Reject a pending application.

- **Access**: Super Admin or Commission Leader

**Headers**:

```text
Authorization: Bearer <access_token>
Content-Type: application/json
```

**Path parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `id` | string (UUID) | Commission ID |
| `appId` | string (UUID) | Application ID |

**Request body** (optional):

```json
{
  "reason": "Unfortunately, we are looking for candidates with more experience in this area."
}
```

**Field descriptions**:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `reason` | string | no | Reason for rejection (max 1000 chars) |

**Success response** (200):

```json
{
  "success": true,
  "message": "Candidature rejetée",
  "data": {
    "id": "app-1111-1111-1111-111111111111",
    "user": {
      "id": "u3333333-3333-3333-3333-333333333333",
      "firstName": "Bob",
      "lastName": "Wilson",
      "avatarUrl": null
    },
    "reason": "I want to help with the website.",
    "status": "rejected",
    "createdAt": "2026-02-06T11:30:00Z",
    "reviewedAt": "2026-02-06T12:15:00Z",
    "reviewedBy": {
      "id": "u1234567-89ab-cdef-0123-456789abcdef",
      "firstName": "John",
      "lastName": "Doe",
      "avatarUrl": null
    },
    "rejectionReason": "Unfortunately, we are looking for candidates with more experience in this area."
  }
}
```

**Email notification**: An email is sent to the applicant informing them that their application was not approved, along with the rejection reason if provided.

**Error responses**:

- **404 Not Found** – Commission or application not found
- **400 Bad Request** – Application already processed
- **403 Forbidden** – Not authorized

---

## 3. All Authenticated Users Endpoints

### 3.1 GET `/api/v1/commissions`

List all commissions.

- **Access**: Any authenticated user

**Headers**:

```text
Authorization: Bearer <access_token>
```

**Query parameters**:

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `status` | string | all | Filter by status: `active`, `archived` |
| `page` | integer | 1 | Page number (min: 1) |
| `limit` | integer | 10 | Items per page (1-100) |

**Example request**:

```text
GET /api/v1/commissions?status=active&page=1&limit=10
```

**Success response** (200):

```json
{
  "success": true,
  "data": {
    "data": [
      {
        "id": "a1b2c3d4-5678-90ab-cdef-111111111111",
        "name": "Communication",
        "description": "Responsible for internal and external communication.",
        "status": "active",
        "maxMembers": 5,
        "memberCount": 3,
        "pendingApplicationsCount": 2,
        "leader": {
          "id": "u1234567-89ab-cdef-0123-456789abcdef",
          "firstName": "John",
          "lastName": "Doe",
          "avatarUrl": null
        },
        "createdAt": "2026-01-15T08:00:00Z",
        "updatedAt": "2026-02-06T10:00:00Z"
      },
      {
        "id": "b2c3d4e5-6789-0abc-def1-222222222222",
        "name": "IT & Development",
        "description": "Manages technical infrastructure and development.",
        "status": "active",
        "maxMembers": null,
        "memberCount": 5,
        "pendingApplicationsCount": 0,
        "leader": null,
        "createdAt": "2026-01-10T09:00:00Z",
        "updatedAt": "2026-01-20T14:00:00Z"
      }
    ],
    "total": 2,
    "page": 1,
    "limit": 10,
    "totalPages": 1
  }
}
```

---

### 3.2 GET `/api/v1/commissions/{id}`

Get detailed information about a commission.

- **Access**: Any authenticated user

**Headers**:

```text
Authorization: Bearer <access_token>
```

**Path parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `id` | string (UUID) | Commission ID |

**Example request**:

```text
GET /api/v1/commissions/a1b2c3d4-5678-90ab-cdef-111111111111
```

**Success response** (200):

```json
{
  "success": true,
  "data": {
    "id": "a1b2c3d4-5678-90ab-cdef-111111111111",
    "name": "Communication",
    "description": "Responsible for internal and external communication, social media, and newsletters.",
    "status": "active",
    "maxMembers": 5,
    "memberCount": 3,
    "pendingApplicationsCount": 2,
    "leader": {
      "id": "u1234567-89ab-cdef-0123-456789abcdef",
      "firstName": "John",
      "lastName": "Doe",
      "avatarUrl": null
    },
    "createdAt": "2026-01-15T08:00:00Z",
    "updatedAt": "2026-02-06T10:00:00Z",
    "members": [
      {
        "id": "m1-1111-1111-1111-111111111111",
        "user": {
          "id": "u1234567-89ab-cdef-0123-456789abcdef",
          "firstName": "John",
          "lastName": "Doe",
          "avatarUrl": null
        },
        "joinedAt": "2026-01-15T08:00:00Z"
      },
      {
        "id": "m2-2222-2222-2222-222222222222",
        "user": {
          "id": "u2222222-2222-2222-2222-222222222222",
          "firstName": "Jane",
          "lastName": "Smith",
          "avatarUrl": "https://example.com/avatar.jpg"
        },
        "joinedAt": "2026-01-20T10:00:00Z"
      }
    ],
    "applications": [
      {
        "id": "app-1111-1111-1111-111111111111",
        "user": { "..." },
        "reason": "...",
        "status": "pending",
        "createdAt": "2026-02-05T14:00:00Z",
        "reviewedAt": null,
        "reviewedBy": null,
        "rejectionReason": null
      }
    ],
    "isMember": false,
    "isLeader": false,
    "myPendingApplication": null
  }
}
```

**Notes**:
- `applications` array is only included if the current user is a super admin or the commission leader. Otherwise, it's `null`.
- `isMember` indicates if the current user is a member of this commission.
- `isLeader` indicates if the current user is the leader of this commission.
- `myPendingApplication` contains the current user's pending application (if any).

**Error responses**:

- **404 Not Found** – Commission not found

---

### 3.3 POST `/api/v1/commissions/{id}/apply`

Apply to join a commission.

- **Access**: Any authenticated user (except guests)

**Headers**:

```text
Authorization: Bearer <access_token>
Content-Type: application/json
```

**Path parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `id` | string (UUID) | Commission ID |

**Request body**:

```json
{
  "reason": "I have 5 years of experience in digital marketing and social media management. I would love to contribute to the association's communication efforts and help increase our visibility."
}
```

**Field descriptions**:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `reason` | string | yes | Detailed reason for wanting to join (10-2000 chars) |

**Success response** (200):

```json
{
  "success": true,
  "message": "Candidature soumise avec succès",
  "data": {
    "id": "app-3333-3333-3333-333333333333",
    "user": {
      "id": "u4444444-4444-4444-4444-444444444444",
      "firstName": "Alice",
      "lastName": "Johnson",
      "avatarUrl": null
    },
    "reason": "I have 5 years of experience in digital marketing...",
    "status": "pending",
    "createdAt": "2026-02-06T15:00:00Z",
    "reviewedAt": null,
    "reviewedBy": null,
    "rejectionReason": null
  }
}
```

**Email notification**: An email is sent to the commission leader (if assigned) and all super admins notifying them of the new application.

**Error responses**:

- **404 Not Found** – Commission not found
- **400 Bad Request**:
  - "This commission is not accepting applications" (archived status)
  - "You are already a member of this commission"
  - "You already have a pending application for this commission"
  - "Guests cannot apply to commissions"
- **422 Validation Error** – Reason too short or too long

---

### 3.4 DELETE `/api/v1/commissions/{id}/apply`

Withdraw a pending application.

- **Access**: Any authenticated user

**Headers**:

```text
Authorization: Bearer <access_token>
```

**Path parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `id` | string (UUID) | Commission ID |

**Example request**:

```text
DELETE /api/v1/commissions/a1b2c3d4-5678-90ab-cdef-111111111111/apply
```

**Success response** (200):

```json
{
  "success": true,
  "message": "Candidature retirée avec succès"
}
```

**Error responses**:

- **404 Not Found** – No pending application found for this commission

---

### 3.5 GET `/api/v1/commissions/me`

Get commissions the current user is a member of.

- **Access**: Any authenticated user

**Headers**:

```text
Authorization: Bearer <access_token>
```

**Example request**:

```text
GET /api/v1/commissions/me
```

**Success response** (200):

```json
{
  "success": true,
  "data": [
    {
      "id": "a1b2c3d4-5678-90ab-cdef-111111111111",
      "name": "Communication",
      "description": "Responsible for internal and external communication.",
      "status": "active",
      "isLeader": true,
      "memberCount": 3,
      "joinedAt": "2026-01-15T08:00:00Z"
    },
    {
      "id": "c3d4e5f6-7890-abcd-ef12-333333333333",
      "name": "Events",
      "description": "Organizes association events and activities.",
      "status": "active",
      "isLeader": false,
      "memberCount": 7,
      "joinedAt": "2026-02-01T10:00:00Z"
    }
  ]
}
```

---

### 3.6 GET `/api/v1/commissions/me/applications`

Get the current user's commission applications.

- **Access**: Any authenticated user

**Headers**:

```text
Authorization: Bearer <access_token>
```

**Example request**:

```text
GET /api/v1/commissions/me/applications
```

**Success response** (200):

```json
{
  "success": true,
  "data": [
    {
      "id": "app-1111-1111-1111-111111111111",
      "commissionId": "b2c3d4e5-6789-0abc-def1-222222222222",
      "commissionName": "IT & Development",
      "reason": "I'm a software developer with experience in Python and JavaScript...",
      "status": "pending",
      "createdAt": "2026-02-06T11:00:00Z",
      "reviewedAt": null,
      "rejectionReason": null
    },
    {
      "id": "app-2222-2222-2222-222222222222",
      "commissionId": "d4e5f6a7-8901-bcde-f234-444444444444",
      "commissionName": "Resources",
      "reason": "I would like to help manage association resources...",
      "status": "rejected",
      "createdAt": "2026-01-20T09:00:00Z",
      "reviewedAt": "2026-01-22T14:00:00Z",
      "rejectionReason": "The commission is currently at full capacity."
    }
  ]
}
```

---

## 4. Data Models

### 4.1 Commission

| Field | Type | Description |
|-------|------|-------------|
| `id` | string (UUID) | Unique commission ID |
| `name` | string | Commission name (unique) |
| `description` | string \| null | Description of responsibilities |
| `status` | string | `"active"` or `"archived"` |
| `maxMembers` | integer \| null | Maximum members allowed (null = unlimited) |
| `memberCount` | integer | Current number of members |
| `pendingApplicationsCount` | integer | Number of pending applications |
| `leader` | object \| null | Leader user summary (see below) |
| `createdAt` | string (datetime) | Creation timestamp |
| `updatedAt` | string (datetime) | Last update timestamp |

### 4.2 Commission Detail (extends Commission)

| Field | Type | Description |
|-------|------|-------------|
| `members` | array | List of commission members |
| `applications` | array \| null | Pending applications (only for super admin/leader) |
| `isMember` | boolean | Whether current user is a member |
| `isLeader` | boolean | Whether current user is the leader |
| `myPendingApplication` | object \| null | Current user's pending application |

### 4.3 User Summary

| Field | Type | Description |
|-------|------|-------------|
| `id` | string (UUID) | User ID |
| `firstName` | string | First name |
| `lastName` | string | Last name |
| `avatarUrl` | string \| null | Avatar URL |

No login e-mail (EM-009): members read these responses, and only the name and the photo
of another member are always visible.

### 4.4 Commission Member

| Field | Type | Description |
|-------|------|-------------|
| `id` | string (UUID) | Membership ID |
| `user` | object | User summary |
| `joinedAt` | string (datetime) | When user joined the commission |

### 4.5 Application

| Field | Type | Description |
|-------|------|-------------|
| `id` | string (UUID) | Application ID |
| `user` | object | Applicant user summary |
| `reason` | string | Reason for applying |
| `status` | string | `"pending"`, `"approved"`, or `"rejected"` |
| `createdAt` | string (datetime) | Application submission time |
| `reviewedAt` | string \| null | When application was reviewed |
| `reviewedBy` | object \| null | Reviewer user summary |
| `rejectionReason` | string \| null | Reason for rejection (if rejected) |

### 4.6 My Application (user's own applications)

| Field | Type | Description |
|-------|------|-------------|
| `id` | string (UUID) | Application ID |
| `commissionId` | string (UUID) | Commission ID |
| `commissionName` | string | Commission name |
| `reason` | string | Reason for applying |
| `status` | string | `"pending"`, `"approved"`, or `"rejected"` |
| `createdAt` | string (datetime) | Application submission time |
| `reviewedAt` | string \| null | When application was reviewed |
| `rejectionReason` | string \| null | Reason for rejection (if rejected) |

### 4.7 My Commission (user's memberships)

| Field | Type | Description |
|-------|------|-------------|
| `id` | string (UUID) | Commission ID |
| `name` | string | Commission name |
| `description` | string \| null | Description |
| `status` | string | `"active"` or `"archived"` |
| `isLeader` | boolean | Whether user is the leader |
| `memberCount` | integer | Current number of members |
| `joinedAt` | string (datetime) | « Membre depuis » : entrée dans la commission, la plus ancienne `joined_at` de la période d'appartenance en cours. Un changement de rôle dans l'EB (membre, vice, responsable) ferme une ligne et en ouvre une autre sans interruption : la date reste celle de l'entrée. Après un départ (écart de plus d'une minute entre `left_at` et le `joined_at` suivant), une nouvelle période commence. |

---

## 5. Permission Summary

| Action | Super Admin | Leader | Member | Guest |
|--------|-------------|--------|--------|-------|
| View applications | ✅ | ✅ (own) | ❌ | ❌ |
| Approve/reject (until EB-023) | ✅ | ✅ (own) | ❌ | ❌ |
| List commissions | ✅ | ✅ | ✅ | ✅ |
| View commission details | ✅ | ✅ | ✅ | ✅ |
| Apply to commission | ✅ | ✅ | ✅ | ❌ |
| View own applications | ✅ | ✅ | ✅ | ✅ |
| View own memberships | ✅ | ✅ | ✅ | ✅ |

---

## 6. Email Notifications

The following email notifications are automatically sent:

| Event | Recipients | Email Content |
|-------|------------|---------------|
| Application created | Commission leader + all super admins | Notification of new application with applicant name and commission; the link opens the member page `/association/commissions/{id}` |
| Application approved | Applicant | Congratulations message with link to the commission |
| Application rejected | Applicant | Notification with rejection reason (if provided) |

---

Les commissions se créent et se gèrent dans l'Espace Bureau. Ce guide couvre les routes de l'EM : lecture des commissions, candidatures des membres, « Mes commissions » et, jusqu'à EB-023, la décision sur les candidatures.

