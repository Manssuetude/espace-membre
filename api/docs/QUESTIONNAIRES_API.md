## Questionnaires API Documentation

Côté membre seulement depuis EM-026. L'Espace Bureau crée les questionnaires (publiés aussitôt),
les clôture et en lit les résultats (`questionnaires`, `questionnaire_questions`,
`questionnaire_options` : écrits par l'EB). L'EM garde les réponses des membres
(`questionnaire_responses`, `questionnaire_answers`).

Routes retirées avec l'admin v1 (EM-026) : `GET /questionnaires`, `POST /questionnaires`,
`GET`, `PATCH` et `DELETE /questionnaires/{id}`, `GET /{id}/responses` et
`GET /{id}/responses/{user_id}`. Le mail « Nouveau questionnaire » est parti avec la publication :
voir « Mails suspendus » dans le README.

Base URL: `/api/v1/questionnaires`

All endpoints require authentication via Bearer token in the `Authorization` header. Guests are refused.

Every questionnaire returned carries **`isAnonymous`** (boolean, `public.questionnaires.is_anonymous`,
default `true`): answers anonymous or with the names, chosen by the creator in the Espace Bureau.
The member page shows it before the questions.

---

## 1. Member endpoints

All member endpoints require a logged-in user (member or guest).

### 1.1 GET `/api/v1/questionnaires/me/unanswered`

Get **active** questionnaires which the current user has **not yet submitted**.

- **Access**: Member or guest (any authenticated user)

**Headers**:

```text
Authorization: Bearer <access_token>
```

**Query parameters**:

- `page`, `limit`: standard pagination.

**Example request**:

```text
GET /api/v1/questionnaires/me/unanswered?page=1&limit=10
```

**Success response** (200):

```json
{
  "success": true,
  "data": {
    "data": [
      {
        "id": "c1f1b0a2-1234-4b8d-9e0d-111111111111",
        "title": "Onboarding questionnaire",
        "description": "Collect some basic information about new members",
        "status": "published",
        "startDate": "2026-01-28",
        "endDate": "2026-02-15",
        "editWindowMinutes": 1440,
        "hasResponse": false,
        "isSubmitted": false,
        "createdAt": "2026-01-28T10:00:00Z",
        "updatedAt": "2026-01-28T10:00:00Z"
      }
    ],
    "total": 1,
    "page": 1,
    "limit": 10,
    "totalPages": 1
  }
}
```

Notes:

- Active = `status = "published"` and within `[startDate, endDate]` if those are set.
- If user has a **draft** (`in_progress`) response, `hasResponse = true`, `isSubmitted = false`, but it still appears in this list (so they can finish it).

---

### 1.2 GET `/api/v1/questionnaires/{id}/me`

Get questionnaire details plus **current user's response** (if any).

- **Access**: Member or guest

**Headers**:

```text
Authorization: Bearer <access_token>
```

**Path parameters**:

- `id` (string, UUID): Questionnaire ID.

**Example request**:

```text
GET /api/v1/questionnaires/c1f1b0a2-1234-4b8d-9e0d-111111111111/me
```

**Success response** (200):

```json
{
  "success": true,
  "data": {
    "id": "c1f1b0a2-1234-4b8d-9e0d-111111111111",
    "title": "Onboarding questionnaire",
    "description": "Collect some basic information about new members",
    "status": "published",
    "startDate": "2026-01-28",
    "endDate": "2026-02-15",
    "editWindowMinutes": 1440,
    "hasResponse": true,
    "isSubmitted": true,
    "createdAt": "2026-01-28T10:00:00Z",
    "updatedAt": "2026-01-28T10:00:00Z",
    "questions": [
      {
        "id": "11111111-1111-1111-1111-111111111111",
        "question": "How did you hear about us?",
        "description": "Choose the main source",
        "type": "single_choice",
        "required": true,
        "orderIndex": 0,
        "options": [
          {
            "id": "aaaaaaa1-1111-1111-1111-111111111111",
            "label": "Friend or family",
            "value": null,
            "orderIndex": 0
          }
        ]
      }
      // ...
    ],
    "response": {
      "id": "r1-1111-1111-1111-111111111111",
      "questionnaireId": "c1f1b0a2-1234-4b8d-9e0d-111111111111",
      "userId": "u1-1111-1111-1111-111111111111",
      "status": "submitted",
      "createdAt": "2026-01-28T10:15:00Z",
      "submittedAt": "2026-01-28T10:17:00Z",
      "editUntil": "2026-01-29T10:17:00Z",
      "answers": [
        {
          "questionId": "11111111-1111-1111-1111-111111111111",
          "type": "single_choice",
          "answer": {
            "option_id": "aaaaaaa1-1111-1111-1111-111111111111"
          }
        },
        {
          "questionId": "22222222-2222-2222-2222-222222222222",
          "type": "text",
          "answer": {
            "text": "I'm interested in debates and philosophy."
          }
        }
      ]
    }
  }
}
```

If the user has **no response yet**, `response` will be `null`.

---

### 1.3 POST `/api/v1/questionnaires/{id}/me/answers`

Create or update the current user’s answers for a questionnaire.

- **Access**: Member or guest

Rules:

- The questionnaire must be **active** (`status = "published"` and within date window).
- If the user has never answered:
  - A `QuestionnaireResponse` is created with status `in_progress` or `submitted` depending on `submit`.
- If they have already answered:
  - They can edit if:
    - Questionnaire is still active, and
    - Either response is still `in_progress`, or
    - Response is `submitted` but `now <= editUntil`.

**Headers**:

```text
Authorization: Bearer <access_token>
Content-Type: application/json
```

**Path parameters**:

- `id` (string, UUID): Questionnaire ID.

**Request body**:

```json
{
  "answers": [
    {
      "questionId": "11111111-1111-1111-1111-111111111111",
      "type": "single_choice",
      "answer": {
        "optionId": "aaaaaaa1-1111-1111-1111-111111111111"
      }
    },
    {
      "questionId": "22222222-2222-2222-2222-222222222222",
      "type": "multiple_choice",
      "answer": {
        "optionIds": [
          "bbbbbbb1-2222-2222-2222-222222222222",
          "bbbbbbb2-2222-2222-2222-222222222222"
        ]
      }
    },
    {
      "questionId": "33333333-3333-3333-3333-333333333333",
      "type": "text",
      "answer": {
        "text": "I'm mainly available in the evenings."
      }
    },
    {
      "questionId": "44444444-4444-4444-4444-444444444444",
      "type": "rating",
      "answer": {
        "rating": 4
      }
    },
    {
      "questionId": "55555555-5555-5555-5555-555555555555",
      "type": "number",
      "answer": {
        "number": 3
      }
    },
    {
      "questionId": "66666666-6666-6666-6666-666666666666",
      "type": "date",
      "answer": {
        "date": "2026-02-01"
      }
    }
  ],
  "submit": true
}
```

Notes:

- `type` in each answer **must match** the question’s type.
- For choice questions, all `optionId(s)` must exist on that question or the whole request is rejected.
- `submit`:
  - `true`: mark response as `submitted`, set `submittedAt` and `editUntil` (if not already set).
  - `false`: keep as `in_progress` draft.

**Success response** (200):

```json
{
  "success": true,
  "message": "Réponses enregistrées avec succès",
  "data": {
    "id": "r1-1111-1111-1111-111111111111",
    "questionnaireId": "c1f1b0a2-1234-4b8d-9e0d-111111111111",
    "userId": "u1-1111-1111-1111-111111111111",
    "status": "submitted",
    "createdAt": "2026-01-28T10:15:00Z",
    "submittedAt": "2026-01-28T10:17:00Z",
    "editUntil": "2026-01-29T10:17:00Z",
    "answers": [
      {
        "questionId": "11111111-1111-1111-1111-111111111111",
        "type": "single_choice",
        "answer": {
          "option_id": "aaaaaaa1-1111-1111-1111-111111111111"
        }
      }
      // ...
    ]
  }
}
```

**Error responses**:

- **400 Bad Request**:
  - Questionnaire not active.
  - Question not found.
  - Type mismatch.
  - Option IDs invalid.
  - Edit window expired.
- **404 Not Found** – questionnaire not found.

---

### 1.4 GET `/api/v1/questionnaires/me/history`

Get a **history** of questionnaires where the current user has **any response** (draft or submitted), including their answers.

- **Access**: Member or guest

**Headers**:

```text
Authorization: Bearer <access_token>
```

**Query parameters**:

- `page`, `limit`: standard pagination.

**Example request**:

```text
GET /api/v1/questionnaires/me/history?page=1&limit=10
```

**Success response** (200):

```json
{
  "success": true,
  "data": {
    "data": [
      {
        "id": "r1-1111-1111-1111-111111111111",
        "questionnaireId": "c1f1b0a2-1234-4b8d-9e0d-111111111111",
        "userId": "u1-1111-1111-1111-111111111111",
        "status": "submitted",
        "createdAt": "2026-01-28T10:15:00Z",
        "submittedAt": "2026-01-28T10:17:00Z",
        "editUntil": "2026-01-29T10:17:00Z",
        "answers": [
          {
            "questionId": "11111111-1111-1111-1111-111111111111",
            "type": "single_choice",
            "answer": {
              "option_id": "aaaaaaa1-1111-1111-1111-111111111111"
            }
          }
        ]
      }
    ],
    "total": 1,
    "page": 1,
    "limit": 10,
    "totalPages": 1
  }
}
```

Notes:

- Responses are ordered by `createdAt` (most recent first).
- You can combine this with separate calls to `GET /api/v1/questionnaires/{id}/me` if you need question metadata.

---

## 2. Data model summary

### 2.1 Questionnaire fields

| Field              | Type              | Required | Description                                                    |
|--------------------|-------------------|----------|----------------------------------------------------------------|
| `id`               | string (UUID)     | auto     | Unique questionnaire ID                                        |
| `title`            | string            | yes      | Questionnaire title                                            |
| `description`      | string \| null    | no       | Description shown to members                                   |
| `status`           | string            | auto     | `"draft"`, `"published"`, `"closed"`                           |
| `startDate`        | string (date)     | no       | When it becomes active when published                          |
| `endDate`          | string (date)     | no       | When it stops accepting answers                                |
| `editWindowMinutes`| integer \| null   | no       | Edit window length after submission (per user)                 |
| `createdAt`        | string (datetime) | auto     | Creation timestamp                                             |
| `updatedAt`        | string (datetime) | auto     | Last update timestamp                                          |
| `hasResponse`      | boolean           | auto     | Whether current user has a response (in some responses)        |
| `isSubmitted`      | boolean           | auto     | Whether current user’s response is submitted                   |

### 2.2 Question fields

| Field         | Type              | Required | Description                                  |
|---------------|-------------------|----------|----------------------------------------------|
| `id`         | string (UUID)     | auto     | Question ID                                  |
| `question`   | string            | yes      | Text of the question                         |
| `description`| string \| null    | no       | Helper text                                  |
| `type`       | string            | yes      | `"single_choice"`, `"multiple_choice"`, `"text"`, `"rating"`, `"number"`, `"date"` |
| `required`   | boolean           | no       | Whether the question is required (UX level)  |
| `orderIndex` | integer           | no       | Display order                                |
| `options`    | array \| null     | depends  | For choice types, list of possible options   |

### 2.3 Option fields

| Field        | Type              | Required | Description                     |
|--------------|-------------------|----------|---------------------------------|
| `id`        | string (UUID)     | auto     | Option ID                       |
| `label`     | string            | yes      | Text shown to user              |
| `value`     | string \| null    | no       | Internal code                   |
| `orderIndex`| integer           | no       | Option display order            |

### 2.4 Response fields

| Field           | Type              | Description                                              |
|-----------------|-------------------|----------------------------------------------------------|
| `id`           | string (UUID)     | Response ID                                             |
| `questionnaireId`| string (UUID)   | Questionnaire ID                                        |
| `userId`       | string (UUID)     | User ID                                                 |
| `status`       | string            | `"in_progress"` or `"submitted"`                        |
| `createdAt`    | string (datetime) | When the response object was first created              |
| `submittedAt`  | string (datetime) | When user submitted (first submit)                      |
| `editUntil`    | string (datetime) | Last time user can edit answers after submission        |
| `answers`      | array             | One item per question answered                          |

### 2.5 Answer payload format

For each `answers[]` entry, payload shape depends on `type`:

- **single_choice**:

  ```json
  {
    "questionId": "...",
    "type": "single_choice",
    "answer": {
      "optionId": "<option-uuid>"
    }
  }
  ```

- **multiple_choice**:

  ```json
  {
    "questionId": "...",
    "type": "multiple_choice",
    "answer": {
      "optionIds": ["<uuid1>", "<uuid2>"]
    }
  }
  ```

- **text**:

  ```json
  {
    "questionId": "...",
    "type": "text",
    "answer": {
      "text": "Free text answer"
    }
  }
  ```

- **rating**:

  ```json
  {
    "questionId": "...",
    "type": "rating",
    "answer": {
      "rating": 4
    }
  }
  ```

- **number**:

  ```json
  {
    "questionId": "...",
    "type": "number",
    "answer": {
      "number": 3
    }
  }
  ```

- **date**:

  ```json
  {
    "questionId": "...",
    "type": "date",
    "answer": {
      "date": "2026-02-01"
    }
  }
  ```

---

This document should give you everything needed to integrate questionnaires on the member side: listing unanswered questionnaires, answering/editing within the allowed window, and browsing per-member history. 


