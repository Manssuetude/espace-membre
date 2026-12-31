# Sessions API Guide

> **v1. À lire avec [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md).** Ce guide décrit l'API actuelle (v1). En v2, les routes d'administration (`admin`, `super_admin`) partent dans l'Espace Bureau et sont retirées de l'EM au fil d'EM-026 : ne pas les étendre ni en ajouter.

Complete documentation for session management endpoints in the MANSSU backend API.

> **Statut calculé à la lecture (EM-016).** L'Espace Bureau crée et annule les séances. L'EM
> calcule le statut à chaque lecture, à l'heure de Paris (`app/services/session_status.py`) :
> `cancelled` si `status = 'cancelled'` est stocké, sinon `upcoming`, `ongoing` ou `completed`
> selon la date, le début et la fin. Le filtre `?status=` utilise ce même calcul. L'EM n'écrit
> jamais le statut calculé, ni `registered`, ni `attendance_rate` : les inscrits et le taux de
> présence sont comptés sur `session_registrations`. Seules écritures restantes : l'annulation
> par l'admin v1 (`status = 'cancelled'`, jusqu'à l'étape séances d'EM-026) et le drapeau
> `rating_reminder_sent`. La raison d'une annulation (`cancellationReason`) est lue dans la vue
> `bureau.v_annulations_seances` de l'EB (EB-025) ; elle vaut `null` pour une séance annulée par
> l'admin v1 (aucune ligne dans la vue), ou si la vue est absente. Pas de cache : une séance créée
> ou annulée dans l'EB apparaît à la lecture suivante.

---

## Table of Contents

1. [Overview](#overview)
2. [Session CRUD Operations](#session-crud-operations)
3. [Session Registration](#session-registration)
4. [Work Groups Management](#work-groups-management)
5. [Request/Response Schemas](#requestresponse-schemas)
6. [Business Logic & Workflow](#business-logic--workflow)
7. [Examples](#examples)
8. [Error Handling](#error-handling)

---

## Overview

The Sessions API manages educational sessions, including workshops, conferences, group sessions, and individual sessions. Sessions can be linked to themes, locations, and include work groups for collaborative activities.

### Key Concepts

- **Session Types**: `workshop`, `conference`, `group`, `individual`
- **Session Status**: `upcoming`, `ongoing`, `completed`, `cancelled`
- **Location**: Sessions reference Location model via `location_id` (not inline location data)
- **Work Groups**: Collaborative groups created for sessions with automatic or manual member assignment
- **Registration**: Users can register for sessions (with capacity limits)

### Access Levels

- **Public**: View sessions, get session details, view work groups
- **Authenticated Users**: Register for sessions
- **Admin/Super Admin**: (v1 history) the EB manages the sessions; work groups: commission of the plan (EM-071)

---

## Session CRUD Operations

> **EM-026 (étape séances) :** la création, la modification, l'annulation et la suppression des séances, la saisie des présences et le rappel des avis ne sont plus dans l'EM : l'Espace Bureau les fait (EB-025 à EB-033). Les présences viennent de `session_attendances` (QR de l'EM, saisie de l'EB). Les sections d'admin qui suivent dans ce guide sont l'historique v1. Les groupes de travail sont revenus dans l'EM, côté membre, pour la commission Activités (EM-071, section « Work Groups Management »).

Base URL: `/api/v1/sessions`

### 1. Get All Sessions

**GET** `/api/v1/sessions?status=all&theme=&search=&dateFrom=&dateTo=&page=1&limit=10`

Get a paginated list of all sessions with filtering options.

**Access**: Public (no authentication required, but authenticated users get `isRegistered` field)

**Query Parameters**:
- `status` (optional): Filter by status - `all`, `upcoming`, `ongoing`, `completed`, `cancelled` (default: `all`)
- `theme` (optional): Filter by theme name (exact match)
- `search` (optional): Search in title/theme
- `dateFrom` (optional): Filter sessions from this date onwards (format: `YYYY-MM-DD`, e.g., `2024-12-01`)
- `dateTo` (optional): Filter sessions up to this date (format: `YYYY-MM-DD`, e.g., `2024-12-31`)
- `page` (optional): Page number (default: 1, minimum: 1)
- `limit` (optional): Items per page (default: 10, minimum: 1, maximum: 100)

**Date Filtering Examples**:
- Get sessions from a specific date onwards: `?dateFrom=2024-12-01`
- Get sessions up to a specific date: `?dateTo=2024-12-31`
- Get sessions within a date range: `?dateFrom=2024-12-01&dateTo=2024-12-31`
- Combine with other filters: `?status=upcoming&dateFrom=2024-12-01&dateTo=2024-12-31`

**Example Request**:
```
GET /api/v1/sessions?status=upcoming&page=1&limit=20
GET /api/v1/sessions?dateFrom=2024-12-01&dateTo=2024-12-31
GET /api/v1/sessions?status=upcoming&dateFrom=2024-12-01&search=stress
```

**Success Response** (200):
```json
{
  "success": true,
  "data": {
    "data": [
      {
        "id": "550e8400-e29b-41d4-a716-446655440000",
        "title": "Workshop: Gestion du stress",
        "description": "Un atelier complet sur la gestion du stress au quotidien",
        "theme": "Gestion du stress",
        "type": "workshop",
        "date": "2024-12-20",
        "startTime": "09:00",
        "endTime": "12:00",
        "locationId": "location-uuid",
        "location": {
          "id": "location-uuid",
          "name": "Main Conference Room",
          "address": "123 Main Street, Paris, France",
          "instructions": "Enter through the main door",
          "latitude": 48.8566,
          "longitude": 2.3522,
          "googlePlaceId": "ChIJ..."
        },
        "isOnline": false,
        "maxParticipants": 30,
        "objectives": [
          "Comprendre les mécanismes du stress",
          "Apprendre des techniques de gestion"
        ],
        "registered": 15,
        "status": "upcoming",
        "isRegistered": false,
        "attendanceRate": null,
        "averageGrade": null,
        "duration": null,
        "createdAt": "2024-12-10T10:00:00Z",
        "updatedAt": "2024-12-10T10:00:00Z"
      }
    ],
    "total": 45,
    "page": 1,
    "limit": 20,
    "totalPages": 3
  }
}
```

---

### 2. Get Session by ID

**GET** `/api/v1/sessions/{session_id}`

Get detailed information about a specific session, including work groups, polls, resources, and the full list of attendants (registered users).

**Access**: Public (no authentication required, but authenticated users get `isRegistered` field)

**Path Parameters**:
- `session_id` (UUID): The ID of the session to retrieve

**Success Response** (200):
```json
{
  "success": true,
  "data": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "title": "Workshop: Gestion du stress",
    "description": "Un atelier complet sur la gestion du stress au quotidien",
    "theme": "Gestion du stress",
    "type": "workshop",
    "date": "2024-12-20",
    "startTime": "09:00",
    "endTime": "12:00",
    "locationId": "location-uuid",
    "location": {
      "id": "location-uuid",
      "name": "Main Conference Room",
      "address": "123 Main Street, Paris, France",
      "instructions": "Enter through the main door",
      "latitude": 48.8566,
      "longitude": 2.3522,
      "googlePlaceId": "ChIJ..."
    },
    "isOnline": false,
    "maxParticipants": 30,
    "objectives": [
      "Comprendre les mécanismes du stress",
      "Apprendre des techniques de gestion"
    ],
    "registered": 15,
    "status": "upcoming",
    "isRegistered": false,
    "workGroups": [
      {
        "id": "group-uuid",
        "name": "Groupe A",
        "letter": "A",
        "color": "primary",
        "members": [
          {
            "id": "user-uuid",
            "name": "Marie Dubois",
            "avatar": "avatar-url",
            "isLeader": true
          }
        ]
      }
    ],
    "polls": [],
    "resources": [],
    "attendants": [
      {
        "id": "user-uuid-1",
        "firstName": "Marie",
        "lastName": "Dubois",
        "name": "Marie Dubois",
        "avatar": "avatar-url",
        "attended": false
      },
      {
        "id": "user-uuid-2",
        "firstName": "Pierre",
        "lastName": "Martin",
        "name": "Pierre Martin",
        "avatar": "avatar-url",
        "attended": false
      }
    ],
    "attendanceRate": null,
    "averageGrade": null,
    "duration": null,
    "createdAt": "2024-12-10T10:00:00Z",
    "updatedAt": "2024-12-10T10:00:00Z"
  }
}
```

**Error Responses**:

- **404 Not Found**:
```json
{
  "success": false,
  "message": "Session not found"
}
```

---

## Session Registration

### 7. Register for Session

**POST** `/api/v1/sessions/{session_id}/register`

Register the current user for a session.

**Access**: Authenticated users only

**Headers**:
```
Authorization: Bearer <access_token>
```

**Path Parameters**:
- `session_id` (UUID): The ID of the session to register for

**Success Response** (200):
```json
{
  "success": true,
  "message": "Inscription réussie"
}
```

**Error Responses**:

- **400 Bad Request** - Already registered or session full:
```json
{
  "success": false,
  "message": "Cannot register: session full or already registered"
}
```

**Business Logic**:
- Checks if user is already registered
- Checks if session has reached `maxParticipants`
- Increments `registered` count on session
- Creates `SessionRegistration` record

---

### 8. Unregister from Session

**DELETE** `/api/v1/sessions/{session_id}/register`

Unregister the current user from a session.

**Access**: Authenticated users only

**Headers**:
```
Authorization: Bearer <access_token>
```

**Path Parameters**:
- `session_id` (UUID): The ID of the session to unregister from

**Success Response** (200):
```json
{
  "success": true,
  "message": "Désinscription réussie"
}
```

**Error Responses**:

- **400 Bad Request** - Not registered:
```json
{
  "success": false,
  "message": "Cannot unregister: not registered for this session"
}
```

**Business Logic**:
- Checks if user is registered for the session
- Deletes the `SessionRegistration` record
- Decrements `registered` count on session
- If user is not registered, returns error

---

## Work Groups Management

> **EM-071.** The members of a commission that holds the capability `manage_session_plan`
> (Activités) draw and rework the groups of a session, in the EM. Groups are made among the
> **registrants** of the session (guests included). They are seen by the registrants (a guest
> only while their access is open, EM-023) and by those commission members; any other member gets
> 403, and `workGroups` is empty in their session detail. No admin bypass. A new draw deletes the
> previous groups (em_api has DELETE on `work_groups` and `work_group_members` again, migration
> `c5e7a9b1d3f4`).

### 10. Get Work Groups

**GET** `/api/v1/sessions/{session_id}/groups`

**Access**: registrants of the session and the commission of the plan (403 otherwise).

**Success Response** (200):
```json
{
  "success": true,
  "data": [
    {
      "id": "group-uuid-1",
      "name": "Groupe A",
      "letter": "A",
      "color": "primary",
      "members": [
        { "id": "user-uuid-1", "name": "Toto Durand", "avatar": null, "isLeader": true },
        { "id": "user-uuid-2", "name": "Titi Martin", "avatar": null, "isLeader": false }
      ]
    }
  ]
}
```
Leaders come first in each group, then by name.

### 11. Rights for the screen

**GET** `/api/v1/sessions/{session_id}/groups/permissions` → `{"canManageGroups": true|false}`.

### 12. Screen of the commission

**GET** `/api/v1/sessions/{session_id}/groups/manage` (commission of the plan only, 403 otherwise)
→ `{groups, registrants: [{id, name, avatar, isLeader, groupId|null}], isCancelled}`.

### 13. Draw the groups

**POST** `/api/v1/sessions/{session_id}/groups`, body `{"numberOfGroups": 1..26, "withLeaders": false}`.
Random draw among the registrants, round robin; with `withLeaders`, the first person drawn in each
group leads it. Replaces the groups already made. 400 if there are fewer registrants than groups,
409 for a cancelled session, 404 for an unknown session.

### 14. Rework by hand

**PATCH** `/api/v1/sessions/{session_id}/groups/members/{user_id}`, body:
- `{"groupId": "<group>"}`: puts the registrant in this group (moved: no longer leader unless `isLeader`);
- `{"groupId": null}`: takes them out of the groups (a person who did not come);
- `{"isLeader": true|false}` without `groupId`: names or removes a leader (any number per group).

Only a registrant of the session can be placed (400). Returns the groups.

### 15. Delete the groups

**DELETE** `/api/v1/sessions/{session_id}/groups`.

---

## Request/Response Schemas

### Session Schemas

#### CreateSessionRequest
```typescript
{
  title: string;                    // Required
  description?: string;            // Optional
  theme?: string;                   // Optional
  type: "workshop" | "conference" | "group" | "individual";  // Required
  date?: string;                    // Optional (ISO date: YYYY-MM-DD)
  startTime?: string;               // Optional (HH:MM)
  endTime?: string;                 // Optional (HH:MM)
  locationId?: string;              // Optional (UUID)
  isOnline: boolean;                // Required (default: false)
  maxParticipants: number;          // Required
  objectives?: string[];           // Optional (array of strings)
}
```

#### UpdateSessionRequest
```typescript
{
  title?: string;
  description?: string;
  theme?: string;
  type?: "workshop" | "conference" | "group" | "individual";
  date?: string;
  startTime?: string;
  endTime?: string;
  locationId?: string;
  isOnline?: boolean;
  maxParticipants?: number;
  status?: "upcoming" | "ongoing" | "completed" | "cancelled";
  objectives?: string[];            // If provided, replaces all existing objectives
}
```

#### SessionResponse
```typescript
{
  id: string;
  title: string;
  description: string | null;
  theme: string | null;
  type: string;
  date: string | null;              // ISO date
  startTime: string | null;        // HH:MM
  endTime: string | null;          // HH:MM
  locationId: string | null;       // UUID
  location: {
    id: string;
    name: string | null;
    address: string;
    instructions: string | null;
    latitude: number | null;
    longitude: number | null;
    googlePlaceId: string | null;
  } | null;
  isOnline: boolean;
  maxParticipants: number;
  objectives: string[];             // Always an array (empty if none)
  registered: number;
  status: string;
  isRegistered: boolean;            // true if authenticated user is registered
  attendanceRate: number | null;
  averageGrade: number | null;
  duration: string | null;
  createdAt: string | null;         // ISO 8601 timestamp
  updatedAt: string | null;        // ISO 8601 timestamp
}
```

#### SessionDetailResponse
Extends `SessionResponse` with:
```typescript
{
  workGroups: Array<{
    id: string;
    name: string;
    letter: string;
    color: string;
    members: Array<{
      id: string;
      name: string;
      avatar: string | null;
      isLeader: boolean;
    }>;
  }> | null;
  polls: any[] | null;
  resources: any[] | null;
  attendants: Array<{
    id: string;
    firstName: string;
    lastName: string;
    name: string;
    avatar: string | null;
    attended: boolean;
  }> | null;
}
```

**Attendants Field**:
- Contains the full list of registered users for the session
- Ordered by registration date (earliest first)
- Includes user basic information and attendance status
- `attended` field is updated after session completion

#### WorkGroupCreateRequest
```typescript
{
  numberOfGroups: number;           // Required
  isRandom: boolean;                // Optional (default: false)
  assignments?: {                   // Optional
    [user_id: string]: number;      // user_id -> group_index (0-based)
  };
}
```

#### WorkGroupResponse
```typescript
{
  id: string;
  name: string;
  letter: string;
  color: string;
  members: Array<{
    id: string;
    name: string;
    avatar: string | null;
    isLeader: boolean;
  }> | null;
}
```

---

## Business Logic & Workflow

### Session Lifecycle

1. **Creation** (Admin)
   - Admin creates session with basic info
   - Session starts with status `upcoming`
   - `registered` count starts at 0

2. **Registration** (Users)
   - Users register for session
   - `registered` count increments
   - Registration fails if session is full

3. **Group Assignment** (Admin)
   - Admin creates work groups
   - Registered users are assigned to groups
   - Groups can be random or manually assigned

4. **Session Execution**
   - Admin updates status to `ongoing`
   - Work groups collaborate
   - Polls and resources can be added

5. **Completion**
   - Admin updates status to `completed`
   - Attendance and grades can be recorded
   - `attendanceRate` and `averageGrade` are calculated

### Location Integration

- Sessions reference Location model via `location_id` foreign key
- Location details are included in session responses via relationship
- If `locationId` is null, session is online or location TBD
- Location includes: `id`, `name`, `address`, `instructions`, `latitude`, `longitude`, `googlePlaceId`

### Registration Status

- The `isRegistered` field indicates if the authenticated user is registered for the session
- For unauthenticated requests, `isRegistered` is always `false`
- For authenticated requests, `isRegistered` reflects the user's actual registration status
- This field is included in all session list and detail responses

### Work Group Assignment Logic

1. **Sequential Assignment** (default):
   - Users assigned round-robin: User 1 → Group A, User 2 → Group B, etc.

2. **Random Assignment** (`isRandom: true`):
   - Users shuffled randomly before assignment
   - Then assigned round-robin

3. **Manual Assignment** (`assignments` provided):
   - Specific users assigned to specific groups
   - Other users assigned sequentially

4. **Leader Assignment**:
   - First user in each group becomes leader
   - Leader flag: `isLeader: true`

### Session Status Flow

```
upcoming → ongoing → completed
         ↘ cancelled
```

- `upcoming`: Scheduled, not started
- `ongoing`: Currently in progress
- `completed`: Finished
- `cancelled`: Cancelled before completion

---

## Examples

### Complete Session Workflow

#### Step 1: Create Session (Admin)
```bash
curl -X POST http://localhost:8000/api/v1/sessions \
  -H "Authorization: Bearer <admin_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Workshop: Gestion du stress",
    "description": "Un atelier complet sur la gestion du stress au quotidien",
    "theme": "Gestion du stress",
    "type": "workshop",
    "date": "2024-12-20",
    "startTime": "09:00",
    "endTime": "12:00",
    "locationId": "location-uuid",
    "isOnline": false,
    "maxParticipants": 30,
    "objectives": [
      "Comprendre les mécanismes du stress",
      "Apprendre des techniques de gestion"
    ]
  }'
```

#### Step 2: Users Register
```bash
curl -X POST http://localhost:8000/api/v1/sessions/{session_id}/register \
  -H "Authorization: Bearer <user_token>"
```

#### Step 2b: User Unregisters (Optional)
```bash
curl -X DELETE http://localhost:8000/api/v1/sessions/{session_id}/register \
  -H "Authorization: Bearer <user_token>"
```

#### Step 3: Admin Creates Work Groups
```bash
curl -X POST http://localhost:8000/api/v1/sessions/{session_id}/groups \
  -H "Authorization: Bearer <admin_token>" \
  -H "Content-Type: application/json" \
  -d '{
    "numberOfGroups": 4,
    "isRandom": true
  }'
```

#### Step 4: Get Session Details
```bash
curl -X GET http://localhost:8000/api/v1/sessions/{session_id} \
  -H "Authorization: Bearer <token>"
```

### Querying Sessions

#### Get Upcoming Sessions
```bash
curl -X GET "http://localhost:8000/api/v1/sessions?status=upcoming&page=1&limit=10"
```

#### Search Sessions
```bash
curl -X GET "http://localhost:8000/api/v1/sessions?search=stress&page=1&limit=10"
```

#### Filter by Theme
```bash
curl -X GET "http://localhost:8000/api/v1/sessions?theme=Gestion%20du%20stress"
```

#### Filter by Date Range
```bash
# Get sessions from December 1st onwards
curl -X GET "http://localhost:8000/api/v1/sessions?dateFrom=2024-12-01"

# Get sessions up to December 31st
curl -X GET "http://localhost:8000/api/v1/sessions?dateTo=2024-12-31"

# Get sessions within a date range
curl -X GET "http://localhost:8000/api/v1/sessions?dateFrom=2024-12-01&dateTo=2024-12-31"

# Combine date filtering with other filters
curl -X GET "http://localhost:8000/api/v1/sessions?status=upcoming&dateFrom=2024-12-01&dateTo=2024-12-31"
```

---

## Error Handling

### Standard Error Response Format

```json
{
  "success": false,
  "message": "Error message description"
}
```

### Common Error Scenarios

#### 1. Session Not Found
```json
{
  "success": false,
  "message": "Session not found"
}
```

**Cause**: Invalid session ID or session was deleted

**Solution**: Verify session ID exists

#### 2. Registration Failed
```json
{
  "success": false,
  "message": "Cannot register: session full or already registered"
}
```

**Cause**: 
- User already registered
- Session reached `maxParticipants`

**Solution**: Check registration status or wait for available spots

#### 2b. Unregistration Failed
```json
{
  "success": false,
  "message": "Cannot unregister: not registered for this session"
}
```

**Cause**: 
- User is not registered for the session

**Solution**: Verify registration status before attempting to unregister

#### 3. Unauthorized Access
```json
{
  "success": false,
  "message": "Not authorized"
}
```

**Cause**: User doesn't have admin role for admin-only endpoints

**Solution**: Use admin or super_admin account

---

## Security Considerations

### 1. Authentication
- Registration endpoint requires authentication
- Admin endpoints require admin/super_admin role
- Public endpoints (GET) don't require authentication

### 2. Authorization
- Session creation/update/deletion: Admin/Super Admin only
- Work group creation: Admin/Super Admin only
- Registration/Unregistration: Any authenticated user

### 3. Capacity Management
- Registration checks `maxParticipants` limit
- Prevents overbooking
- Registration count is automatically maintained

### 4. Data Integrity
- Location references are validated (foreign key)
- Work groups are tied to sessions
- Deletion cascades to related data

---

## Best Practices

### For Admins

1. **Session Planning**
   - Set realistic `maxParticipants` limits
   - Link sessions to existing locations via `locationId`
   - Provide clear objectives

2. **Work Group Management**
   - Create groups after most registrations are complete
   - Use random assignment for balanced groups
   - Use manual assignment for specific requirements

3. **Status Management**
   - Update status to `ongoing` when session starts
   - Update to `completed` when finished
   - Mark as `cancelled` if needed

### For Users

1. **Registration**
   - Register early for popular sessions
   - Check session capacity before registering
   - Verify registration was successful
   - Use unregister endpoint if you need to cancel your registration
   - Unregistering frees up a spot for other users

2. **Group Participation**
   - Check work group assignments
   - Coordinate with group members
   - Follow group leader guidance

---

## API Summary

| Endpoint | Method | Access | Description |
|----------|--------|--------|-------------|
| `/sessions` | GET | Public | List sessions (paginated, filtered) |
| `/sessions/{id}` | GET | Public | Get session details |
| `/sessions/{id}/register` | POST | Authenticated | Register for session |
| `/sessions/{id}/register` | DELETE | Authenticated | Unregister from session |
| `/sessions/{id}/groups` | GET | Public | Get work groups |

---

## Troubleshooting

### Common Issues

#### 1. "Cannot register: session full or already registered"
**Solution**: Check if you're already registered or if session has reached capacity

#### 2. Location Not Showing in Response
**Possible Causes**:
- `locationId` is null
- Location was deleted
- Location relationship not loaded

**Solution**: Verify location exists and `locationId` is correct

#### 3. Work Groups Not Created
**Possible Causes**:
- No users registered for session
- Invalid session ID

**Solution**: Ensure users have registered before creating groups

---

## Support

For issues or questions:
- Check the main [Backend Guide](./BACKEND_GUIDE.md)
- Review error messages for specific guidance
- Check FastAPI auto-generated docs at `/docs`

---

## Changelog

### Version 1.1.0
- Added `description` field to sessions (optional)
- Added `isRegistered` field to session responses (for authenticated users)
- Added `latitude` and `longitude` to location objects in responses
- Objectives always returned as array (never null)
- Added unregister endpoint (`DELETE /sessions/{id}/register`)
- Added `attendants` field to session detail response (full list of registered users)

### Version 1.0.0
- Initial implementation
- Session CRUD operations
- Registration system
- Work groups management
- Location integration via foreign key


## Présence par QR (EM-017)

L'EB ouvre une fenêtre de présence (`public.attendance_windows`, EB-028) et projette un QR qui
mène à `/presence?f=<id de la fenêtre>&c=<code>`. Le code est vérifié par l'API de l'EM à chaque
scan, jamais sur le téléphone, et `secret` n'est jamais renvoyé (`app/services/attendance_scan.py`).

- **Code :** `numéro = heure Unix // rotation_seconds`, puis les 32 premiers caractères
  hexadécimaux de `HMAC-SHA256(secret, "<id de la fenêtre>:<numéro>")`. Le numéro en cours et le
  précédent sont acceptés.
- **Fenêtre valide :** `closed_at` vide, `closes_at` pas passée, séance non annulée. Sinon, 410.
- **`POST /api/v1/attendance/check`** `{windowId, code}`, sans connexion : vérifie le code et
  renvoie `scanToken`, valable 10 minutes, qui remplace le code après la connexion. Ce n'est pas
  un jeton d'accès.
- **`POST /api/v1/attendance/scan`** `{windowId, code}` ou `{scanToken}`, connecté (membre ou
  invité) : enregistre la présence dans `public.session_attendances` (`method = 'qr'`,
  `window_id`, sans `recorded_by`). Un deuxième scan n'ajoute rien (`alreadyRecorded: true`).
  Un non-inscrit reçoit 403 avec le message `seances.message_scan_non_inscrit` de
  `bureau.v_parametres_em`.
### Qui était présent (EM-017)

Les présences se lisent dans `public.session_attendances`, source de vérité (scan du QR par l'EM,
saisie `manual` ou `on_site` par l'EB) : droit à l'avis, taux de présence, champ `attended` du
détail d'une séance et de l'historique, nombre de séances suivies, taux de participation du
tableau de bord (`app/services/presence.py`). `session_registrations.attended` (v1) n'est plus
lu ; il est recopié dans `session_attendances` à la mise en production.

La saisie des présences de l'admin v1 (`POST /sessions/{id}/attendance/{user_id}`) écrit encore
`attended` : elle n'a donc plus d'effet. Les présences se saisissent dans l'EB.
