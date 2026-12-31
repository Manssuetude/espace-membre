# Themes API Guide

Côté membre seulement depuis EM-026. L'Espace Bureau ouvre, prolonge et ferme les fenêtres de
propositions (`theme_proposal_windows`), décide des thèmes (validé ou refusé) et organise les votes
de thèmes (`bureau.theme_votes`). L'EM garde le statut de la fenêtre, la liste des thèmes, le
détail d'un thème et la proposition d'un thème par un membre (`themes`, écrit par l'EM pour la
proposition, par l'EB pour la décision : `docs/schema-workspace/qui_ecrit_quoi.csv`).

Routes retirées avec l'admin v1 (EM-026) : `POST /window/open`, `PATCH /window/{id}/extend`,
`POST /window/{id}/close`, `GET /pending`, `GET /linked`, `GET /unlinked`, `POST /admin/create`,
`PATCH /{id}`, `DELETE /{id}`, `POST /window/create-poll`. Leurs mails (fenêtre ouverte, fenêtre
fermée, vote de thèmes créé) ne partent plus de l'EM : voir « Mails suspendus » dans le README.

| Méthode | Route | Accès |
| --- | --- | --- |
| GET | `/api/v1/themes/window/status` | Membre connecté |
| GET | `/api/v1/themes` | Membre connecté |
| GET | `/api/v1/themes/{theme_id}` | Membre connecté |
| POST | `/api/v1/themes` | Membre connecté, fenêtre ouverte |

---

### 1. Get Window Status

**GET** `/api/v1/themes/window/status`

Get the current status of the theme proposal window.

**Access**: Authenticated users only

**Headers**:
```
Authorization: Bearer <access_token>
```

**Success Response** (200) - Window Open:
```json
{
  "success": true,
  "data": {
    "isOpen": true,
    "startDate": "2024-12-10T00:00:00Z",
    "endDate": "2024-12-24T23:59:59Z",
    "daysRemaining": 5,
    "nextOpeningDate": null,
    "userProposals": [
      {
        "id": "550e8400-e29b-41d4-a716-446655440000",
        "title": "Gestion du stress",
        "description": "Techniques pour gérer le stress quotidien",
        "category": "Bien-être mental",
        "status": "pending",
        "submittedBy": {
          "id": "user-uuid",
          "name": "Marie Dubois",
          "avatar": "avatar-url"
        },
        "submittedAt": "2024-12-10T10:00:00Z",
        "sessionCount": 0,
        "likes": 0,
        "createdAt": "2024-12-10T10:00:00Z",
        "updatedAt": "2024-12-10T10:00:00Z"
      },
      {
        "id": "660e8400-e29b-41d4-a716-446655440001",
        "title": "Méditation et pleine conscience",
        "description": "Pratiques de méditation",
        "category": "Bien-être mental",
        "status": "approved",
        "submittedAt": "2024-12-11T14:00:00Z",
        "reviewedAt": "2024-12-12T09:00:00Z",
        "sessionCount": 0,
        "likes": 0,
        "createdAt": "2024-12-11T14:00:00Z",
        "updatedAt": "2024-12-12T09:00:00Z"
      }
    ]
  }
}
```

**Response when window is closed**:
```json
{
  "success": true,
  "data": {
    "isOpen": false,
    "startDate": null,
    "endDate": null,
    "daysRemaining": null,
    "nextOpeningDate": "2025-01-15T00:00:00Z",
    "userProposals": null
  }
}
```

**Response when user has no proposals**:
```json
{
  "success": true,
  "data": {
    "isOpen": true,
    "startDate": "2024-12-10T00:00:00Z",
    "endDate": "2024-12-24T23:59:59Z",
    "daysRemaining": 5,
    "nextOpeningDate": null,
    "userProposals": []
  }
}
```

**Field Descriptions**:
- `isOpen`: Whether the proposal window is currently open
- `startDate`: Window start date (ISO 8601 timestamp)
- `endDate`: Window end date (ISO 8601 timestamp)
- `daysRemaining`: Number of days remaining (only when window is open)
- `nextOpeningDate`: Date of next scheduled window (only when current window is closed)
- `userProposals`: Array of theme proposals submitted by the current user for the active window. Returns `null` if window is closed, empty array `[]` if user has no proposals, or array of `ThemeResponse` objects if user has proposals. Ordered by submission date (newest first).

**Business Logic**:
- Checks for active window (is_active = true AND current time between start_date and end_date)
- If no active window, checks for future scheduled windows
- Returns days remaining for active windows
- **Includes user's theme proposals**: If an active window exists, returns all themes submitted by the current user for that window
- Proposals are ordered by submission date (newest first)
- If window is closed, `userProposals` is `null`
- If user has no proposals, `userProposals` is an empty array `[]`

---

### 2. Get All Themes

**GET** `/api/v1/themes?status=all&page=1&limit=10`

Get a paginated list of all themes with filtering options.

**Access**: Authenticated users only

**Headers**:
```
Authorization: Bearer <access_token>
```

**Query Parameters**:
- `status` (optional): Filter by status - `all`, `pending`, `approved`, `rejected`, `current` (default: `all`)
- `page` (optional): Page number (default: 1, minimum: 1)
- `limit` (optional): Items per page (default: 10, minimum: 1, maximum: 100)

**Example Request**:
```
GET /api/v1/themes?status=approved&page=1&limit=20
```

**Success Response** (200):
```json
{
  "success": true,
  "data": {
    "data": [
      {
        "id": "550e8400-e29b-41d4-a716-446655440000",
        "title": "Gestion du stress",
        "description": "Techniques pour gérer le stress quotidien",
        "category": "Bien-être mental",
        "status": "approved",
        "submittedBy": {
          "id": "user-uuid",
          "name": "Marie Dubois",
          "avatar": "avatar-url"
        },
        "submittedAt": "2024-12-10T10:00:00Z",
        "reviewedAt": "2024-12-11T14:30:00Z",
        "reviewedBy": "admin-uuid",
        "reviewNotes": "Excellent thème, très pertinent",
        "sessionCount": 3,
        "nextSessionDate": "2024-12-20",
        "lastSessionDate": "2024-12-15",
        "likes": 12,
        "createdAt": "2024-12-10T10:00:00Z",
        "updatedAt": "2024-12-11T14:30:00Z"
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

### 3. Get Theme by ID

**GET** `/api/v1/themes/{theme_id}`

Get detailed information about a specific theme.

**Access**: Authenticated users only

**Headers**:
```
Authorization: Bearer <access_token>
```

**Path Parameters**:
- `theme_id` (UUID): The ID of the theme to retrieve

**Success Response** (200):
```json
{
  "success": true,
  "data": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "title": "Gestion du stress",
    "description": "Techniques pour gérer le stress quotidien",
    "category": "Bien-être mental",
    "status": "approved",
    "submittedBy": {
      "id": "user-uuid",
      "name": "Marie Dubois",
      "avatar": "avatar-url"
    },
    "submittedAt": "2024-12-10T10:00:00Z",
    "reviewedAt": "2024-12-11T14:30:00Z",
    "reviewedBy": "admin-uuid",
    "reviewNotes": "Excellent thème, très pertinent",
    "sessionCount": 3,
    "nextSessionDate": "2024-12-20",
    "lastSessionDate": "2024-12-15",
    "likes": 12,
    "createdAt": "2024-12-10T10:00:00Z",
    "updatedAt": "2024-12-11T14:30:00Z"
  }
}
```

**Error Responses**:

- **404 Not Found**:
```json
{
  "success": false,
  "message": "Theme not found"
}
```

---

### 4. Create Theme Proposal

**POST** `/api/v1/themes`

Submit a new theme proposal. Only works when the proposal window is open.

**Access**: Authenticated users only (Members)

**Headers**:
```
Authorization: Bearer <access_token>
```

**Request Body**:
```json
{
  "title": "Gestion du stress",
  "description": "Techniques pour gérer le stress quotidien dans la vie professionnelle et personnelle",
  "category": "Bien-être mental"
}
```

**Field Descriptions**:
- `title` (required): Theme title
- `description` (required): Detailed description of the theme
- `category` (optional): Theme category (e.g., "Bien-être mental", "Développement personnel")

**Success Response** (200):
```json
{
  "success": true,
  "data": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "title": "Gestion du stress",
    "description": "Techniques pour gérer le stress quotidien",
    "category": "Bien-être mental",
    "status": "pending",
    "submittedBy": {
      "id": "user-uuid",
      "name": "Marie Dubois",
      "avatar": "avatar-url"
    },
    "submittedAt": "2024-12-10T10:00:00Z",
    "sessionCount": 0,
    "likes": 0,
    "createdAt": "2024-12-10T10:00:00Z",
    "updatedAt": "2024-12-10T10:00:00Z"
  },
  "message": "Thème proposé avec succès"
}
```

**Error Responses**:

- **400 Bad Request** - Window is closed:
```json
{
  "success": false,
  "message": "La fenêtre de propositions est actuellement fermée"
}
```

- **400 Bad Request** - Proposal limit reached:
```json
{
  "success": false,
  "message": "Limite de propositions atteinte pour cette fenêtre"
}
```

**Business Logic**:
1. Checks if proposal window is currently open
2. Verifies user hasn't exceeded proposal limit (max 2 per window)
3. Creates theme with status = "pending"
4. Links theme to current active window
5. Records submitter information

**Proposal Limits**:
- Maximum 2 proposals per user per window
- Limit is enforced per active window

---

## Request/Response Schemas

### Theme Schemas

#### CreateThemeRequest
```typescript
{
  title: string;          // Required
  description: string;    // Required
  category?: string;      // Optional
}
```

#### ThemeResponse
```typescript
{
  id: string;
  title: string;
  description: string;
  category: string | null;
  status: "pending" | "approved" | "rejected" | "current";
  submittedBy: {
    id: string;
    name: string;
    avatar: string | null;
  } | null;
  submittedAt: string | null;        // ISO 8601 timestamp
  reviewedAt: string | null;         // ISO 8601 timestamp
  reviewedBy: string | null;          // Admin user ID
  reviewNotes: string | null;
  sessionCount: number;
  nextSessionDate: string | null;    // ISO date
  lastSessionDate: string | null;     // ISO date
  likes: number;
  createdAt: string | null;          // ISO 8601 timestamp
  updatedAt: string | null;          // ISO 8601 timestamp
}
```

#### ThemeWindowStatusResponse
```typescript
{
  isOpen: boolean;
  startDate: string | null;          // ISO 8601 timestamp
  endDate: string | null;            // ISO 8601 timestamp
  daysRemaining: number | null;
  nextOpeningDate: string | null;    // ISO 8601 timestamp
}
```

## Error Handling

### Standard Error Response Format

```json
{
  "success": false,
  "message": "Error message description",
  "errors": {
    "field_name": ["Specific error detail"]
  }
}
```

### Common Error Scenarios

#### 1. Window Closed
```json
{
  "success": false,
  "message": "La fenêtre de propositions est actuellement fermée"
}
```

**Cause**: Trying to submit a theme when no window is open

**Solution**: Wait for the Bureau to open a window (Espace Bureau) or check window status first

#### 2. Proposal Limit Reached
```json
{
  "success": false,
  "message": "Limite de propositions atteinte pour cette fenêtre"
}
```

**Cause**: User has already submitted 2 proposals in the current window

**Solution**: Wait for the next window

#### 3. Theme Not Found
```json
{
  "success": false,
  "message": "Theme not found"
}
```

**Cause**: Invalid theme ID or theme was deleted

**Solution**: Verify theme ID exists
