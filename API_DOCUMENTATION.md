# API Documentation

## JWT Authentication Setup

### How JWT Works
1. Login → Get `access_token` + `refresh_token`
2. Use `access_token` for API calls (expires in 30 minutes)
3. Refresh using `refresh_token` when access expires
4. Logout → Blacklist refresh token

### Frontend Implementation Example

```javascript
// Store tokens after login
const login = async (email, password) => {
  const response = await fetch('/api/user/login/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password })
  });
  
  const data = await response.json();
  localStorage.setItem('access_token', data.access);
  localStorage.setItem('refresh_token', data.refresh);
};

// Add to every API call
const apiCall = async (url, options = {}) => {
  const token = localStorage.getItem('access_token');
  return fetch(url, {
    ...options,
    headers: {
      'Authorization': `Bearer ${token}`,
      'Content-Type': 'application/json',
      ...options.headers
    }
  });
};

// Auto-refresh when token expires
const refreshToken = async () => {
  const refresh = localStorage.getItem('refresh_token');
  const response = await fetch('/api/user/token/refresh/', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh })
  });
  
  if (response.ok) {
    const data = await response.json();
    localStorage.setItem('access_token', data.access);
    return data.access;
  }
  // Redirect to login if refresh fails
};
```

## API Endpoints

### 1. User Login
```
POST /api/user/login/
```

Request Body:
```json
{
  "email": "user@example.com",
  "password": "yourpassword123"
}
```

Response (200):
```json
{
  "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

### 2. Refresh Token
```
POST /api/user/token/refresh/
```

Request Body:
```json
{
  "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

Response (200):
```json
{
  "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

### 3. Get User Profile 🔒
```
GET /api/user/profile/
Authorization: Bearer <access_token>
```

Response (200):
```json
{
  "id": 1,
  "email": "user@example.com",
  "first_name": "John",
  "last_name": "Doe",
  "role": "team_member",
  "dots_given": 5,
  "dots_received": 3
}
```

### 4. Update Profile 🔒
```
PATCH /api/user/profile/
Authorization: Bearer <access_token>
```

Request Body:
```json
{
  "first_name": "John",
  "last_name": "Smith"
}
```

Response (200):
```json
{
  "id": 1,
  "email": "user@example.com",
  "first_name": "John",
  "last_name": "Smith",
  "role": "team_member",
  "dots_given": 5,
  "dots_received": 3
}
```

### 5. Change Password 🔒
```
POST /api/user/change-password/
Authorization: Bearer <access_token>
```

Request Body:
```json
{
  "old_password": "currentpass123",
  "new_password": "newpass123",
  "confirm_password": "newpass123"
}
```

Response (200):
```json
{
  "message": "Password changed successfully"
}
```

Error (400):
```json
{
  "error": "Invalid old password"
}
```

### 6. List All Users 🔒
```
GET /api/user/all-users/
Authorization: Bearer <access_token>
```

Response (200):
```json
[
  {
    "id": 2,
    "email": "jane@example.com",
    "first_name": "Jane",
    "last_name": "Doe",
    "role": "manager",
    "dots_given": 10,
    "dots_received": 8
  },
  {
    "id": 3,
    "email": "mike@example.com",
    "first_name": "Mike",
    "last_name": "Wilson",
    "role": "team_member",
    "dots_given": 2,
    "dots_received": 5
  }
]
```

### 7. Logout 🔒
```
POST /api/user/logout/
Authorization: Bearer <access_token>
```

Request Body:
```json
{
  "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

Response (200):
```json
{
  "message": "Logout successful"
}
```

### 8. Forgot Password
```
POST /api/user/auth/forget-password/
```

Request Body:
```json
{
  "email": "user@example.com"
}
```

Response (200):
```json
{
  "message": "Password reset email sent"
}
```

Error (400):
```json
{
  "error": "Email is required"
}
```

Error (500):
```json
{
  "error": "Failed to send email"
}
```

**Important Notes:**
- Returns success message regardless of whether email exists (security feature)
- Check your email for reset token (may take a few minutes)
- Token expires after a certain time period

### 9. Reset Password with Token
```
POST /api/user/auth/reset-password/
```

Request Body:
```json
{
  "token": "abcd1234567890efgh",
  "email": "user@example.com",
  "new_password": "NewSecure123!",
  "confirm_password": "NewSecure123!"
}
```

Response (200):
```json
{
  "message": "Password reset successfully"
}
```

Error (400):
```json
{
  "error": "Token is expired or invalid"
}
```

Error (400):
```json
{
  "error": "Passwords do not match"
}
```

Error (400):
```json
{
  "error": "Invalid token or email"
}
```

**Important Notes:**
- Token is received via email from forgot password endpoint
- Password must meet complexity requirements
- Token becomes invalid after use or expiration
- Email must match the one used for requesting reset

## Admin-Only Endpoints

### 10. Create User (Admin) 🔒👑
```
POST /api/user/admin/users/create/
Authorization: Bearer <admin_access_token>
```

Request Body:
```json
{
  "email": "newuser@example.com",
  "first_name": "New",
  "last_name": "User",
  "role": "team_member",
  "password": "securepass123",
  "confirm_password": "securepass123"
}
```

Response (201):
```json
{
  "id": 4,
  "email": "newuser@example.com",
  "first_name": "New",
  "last_name": "User",
  "role": "team_member",
  "is_active": true,
  "dots_given": 0,
  "dots_received": 0,
  "date_joined": "2025-09-04T10:30:00Z",
  "last_login": null
}
```

### 11. List All Users (Admin) 🔒👑
```
GET /api/user/admin/users/
Authorization: Bearer <admin_access_token>
```

Response (200):
```json
[
  {
    "id": 1,
    "email": "admin@example.com",
    "first_name": "Admin",
    "last_name": "User",
    "role": "admin",
    "is_active": true,
    "dots_given": 0,
    "dots_received": 0,
    "date_joined": "2025-09-01T10:00:00Z",
    "last_login": "2025-09-04T09:00:00Z"
  }
]
```

### 12. Get User Details (Admin) 🔒👑
```
GET /api/user/admin/users/{user_id}/
Authorization: Bearer <admin_access_token>
```

Response (200):
```json
{
  "id": 2,
  "email": "user@example.com",
  "first_name": "John",
  "last_name": "Doe",
  "role": "team_member",
  "is_active": true,
  "dots_given": 5,
  "dots_received": 3,
  "date_joined": "2025-09-02T14:00:00Z",
  "last_login": "2025-09-04T08:30:00Z"
}
```

### 13. Update User (Admin) 🔒👑
```
PATCH /api/user/admin/users/{user_id}/
Authorization: Bearer <admin_access_token>
```

Request Body:
```json
{
  "first_name": "Updated",
  "role": "manager",
  "is_active": false
}
```

Response (200):
```json
{
  "id": 2,
  "email": "user@example.com",
  "first_name": "Updated",
  "last_name": "Doe",
  "role": "manager",
  "is_active": false,
  "dots_given": 5,
  "dots_received": 3,
  "date_joined": "2025-09-02T14:00:00Z",
  "last_login": "2025-09-04T08:30:00Z"
}
```

### 14. Delete User (Admin) 🔒👑
```
DELETE /api/user/admin/users/{user_id}/
Authorization: Bearer <admin_access_token>
```

Response (200):
```json
{
  "message": "User user@example.com deleted successfully"
}
```

Error (404):
```json
{
  "error": "User not found"
}
```

### 15. Reset User Password (Admin) 🔒👑
```
POST /api/user/admin/users/{user_id}/reset-password/
Authorization: Bearer <admin_access_token>
```

Request Body:
```json
{
  "new_password": "newpassword123",
  "confirm_password": "newpassword123"
}
```

Response (200):
```json
{
  "message": "Password reset successfully"
}
```

## User Roles
- `team_member` - Regular user
- `manager` - Manager level
- `admin` - Full admin access

## Dots Management API

### Available Dot Types
The system supports three types of dots:
- `thumbs_up` - Positive recognition
- `okay` - Neutral acknowledgment  
- `loop` - Constructive feedback

### 16. Get Categories with Labels 🔒
```
GET /api/dots/categories-with-labels/
Authorization: Bearer <access_token>
```

Response (200):
```json
[
  {
    "id": 1,
    "name": "Creating Value",
    "labels": [
      {"id": 1, "label": "Envisioned a plan all the way through"},
      {"id": 2, "label": "Delivered on promises made"},
      {"id": 3, "label": "Came up with a better way"}
    ]
  },
  {
    "id": 2,
    "name": "Communicating Well", 
    "labels": [
      {"id": 4, "label": "Listened well"},
      {"id": 5, "label": "Conveyed the full situation"}
    ]
  }
]
```

### 17. Give Dots to Colleague(s) 🔒
```
POST /api/dots/give-dots/
Authorization: Bearer <access_token>
```

**Single Receiver Request Body:**
```json
{
  "receiver_ids": [2],
  "comment": "Great teamwork and communication on the project!",
  "details": [
    {
      "label_id": 1,
      "dot_type_name": "thumbs_up"
    },
    {
      "label_id": 4,
      "dot_type_name": "ok"
    },
    {
      "label_id": 5,
      "dot_type_name": "loop"
    }
  ]
}
```

**Multiple Receivers Request Body:**
```json
{
  "receiver_ids": [2, 3, 5],
  "comment": "Excellent collaboration on the sprint retrospective!",
  "details": [
    {
      "label_id": 1,
      "dot_type_name": "thumbs_up"
    },
    {
      "label_id": 7,
      "dot_type_name": "ok"
    }
  ]
}
```

**Response (201) - Multiple Recipients:**
```json
{
  "dots_given": [
    {
      "id": 15,
      "giver_name": "John Doe",
      "giver_email": "john@example.com",
      "giver_id": 1,
      "receiver_name": "Jane Smith",
      "receiver_email": "jane@example.com",
      "receiver_id": 2,
      "comment": "Excellent collaboration on the sprint retrospective!",
      "details": [
        {
          "id": 1,
          "label_id": 1,
          "dot_type_name": "thumbs_up"
        },
        {
          "id": 2,
          "label_id": 7,
          "dot_type_name": "ok"
        }
      ],
      "created_at": "2025-09-05T14:30:00Z"
    },
    {
      "id": 16,
      "giver_name": "John Doe",
      "giver_email": "john@example.com",
      "giver_id": 1,
      "receiver_name": "Mike Wilson",
      "receiver_email": "mike@example.com",
      "receiver_id": 3,
      "comment": "Excellent collaboration on the sprint retrospective!",
      "details": [
        {
          "id": 3,
          "label_id": 1,
          "dot_type_name": "thumbs_up"
        },
        {
          "id": 4,
          "label_id": 7,
          "dot_type_name": "ok"
        }
      ],
      "created_at": "2025-09-05T14:30:00Z"
    }
  ]
}
```

Error (400):
```json
{
  "receiver_ids": ["This field is required"],
  "details": ["At least one dot detail is required"]
}
```

**Important Notes:**
- Use `receiver_ids` (array of integers) instead of single `receiver_id`
- Use `label_id` (integer) from the categories API
- Maximum 5 dot details allowed per transaction
- Cannot give dots to yourself
- No duplicate `label_id` values allowed in a single transaction
- Same comment and details are applied to all recipients

### 18. Get Dots Record for Editing 🔒
```
GET /api/dots/dots/{dots_id}/edit/
Authorization: Bearer <access_token>
```

Response (200):
```json
{
  "id": 13,
  "giver_name": "John Doe",
  "giver_email": "john@example.com",
  "giver_id": 1,
  "receiver_name": "Jane Smith",
  "receiver_email": "jane@example.com",
  "receiver_id": 2,
  "comment": "Great teamwork and communication on the project!",
  "details": [
    {
      "id": 1,
      "label_id": 1,
      "dot_type_name": "thumbs_up"
    },
    {
      "id": 2,
      "label_id": 4,
      "dot_type_name": "ok"
    }
  ],
  "created_at": "2025-09-05T14:30:00Z"
}
```

Error (403):
```json
{
  "error": "You can only edit dots you gave"
}
```

Error (404):
```json
{
  "error": "Dots record not found"
}
```

### 19. Update Dots Record 🔒
```
PUT /api/dots/dots/{dots_id}/edit/
Authorization: Bearer <access_token>
```

Request Body:
```json
{
  "comment": "Updated: Excellent teamwork and clear communication!",
  "details": [
    {
      "label_id": 1,
      "dot_type_name": "thumbs_up"
    },
    {
      "label_id": 5,
      "dot_type_name": "ok"
    },
    {
      "label_id": 8,
      "dot_type_name": "loop"
    }
  ]
}
```

Response (200):
```json
{
  "id": 13,
  "giver_name": "John Doe",
  "giver_email": "john@example.com",
  "giver_id": 1,
  "receiver_name": "Jane Smith",
  "receiver_email": "jane@example.com",
  "receiver_id": 2,
  "comment": "Updated: Excellent teamwork and clear communication!",
  "details": [
    {
      "id": 25,
      "label_id": 1,
      "dot_type_name": "thumbs_up"
    },
    {
      "id": 26,
      "label_id": 5,
      "dot_type_name": "ok"
    },
    {
      "id": 27,
      "label_id": 8,
      "dot_type_name": "loop"
    }
  ],
  "created_at": "2025-09-05T14:30:00Z"
}
```

Error (403):
```json
{
  "error": "You can only edit dots you gave"
}
```

**Important Notes for Edit APIs:**
- Only the giver can edit their own dots
- All details are replaced (not merged) when updating
- Maximum 5 dot details allowed per transaction
- No duplicate `label_id` values allowed
- Receiver cannot be changed when editing

### 20. Get User Dots Summary 🔒
```
GET /api/dots/users/{user_id}/summary/
Authorization: Bearer <access_token>
```

Response (200):
```json
{
  "total_dots_given": 25,
  "total_dots_received": 18,
  "dots_given_by_type": {
    "thumbs_up": 15,
    "ok": 8,
    "loop": 2
  },
  "dots_received_by_type": {
    "thumbs_up": 12,
    "ok": 4,
    "loop": 2
  },
  "last_dot_given": "2025-09-05T10:30:00Z",
  "last_dot_received": "2025-09-05T09:15:00Z",
  "most_dots_received_from": [
    {
      "id": 3,
      "email": "manager@example.com",
      "first_name": "Jane",
      "last_name": "Smith",
      "full_name": "Jane Smith",
      "total_dots": 8,
      "thumbs_up_count": 6,
      "ok_count": 1,
      "loop_count": 1
    }
  ],
  "most_dots_given_to": [
    {
      "id": 4,
      "email": "teammate@example.com",
      "first_name": "Mike",
      "last_name": "Wilson",
      "full_name": "Mike Wilson", 
      "total_dots": 5,
      "thumbs_up_count": 4,
      "ok_count": 1,
      "loop_count": 0
    }
  ],
  "top_attributes_received": [
    {
      "label_text": "Delivered on promises made",
      "category_name": "Creating Value",
      "total_count": 6,
      "thumbs_up_count": 5,
      "ok_count": 1,
      "loop_count": 0
    }
  ],
  "top_attributes_given": [
    {
      "label_text": "Listened well",
      "category_name": "Communicating Well",
      "total_count": 4,
      "thumbs_up_count": 3,
      "ok_count": 1,
      "loop_count": 0
    }
  ]
}
```

### 21. Get User Dots Received Details 🔒
```
GET /api/dots/users/{user_id}/received/
Authorization: Bearer <access_token>
```

Response (200):
```json
[
  {
    "id": 10,
    "giver_name": "Jane Smith",
    "receiver_name": "John Doe",
    "giver_id": 3,
    "receiver_id": 2,
    "comment": "Excellent work on the project!",
    "details": [
      {
        "id": 25,
        "label_id": 1,
        "dot_type_name": "thumbs_up"
      },
      {
        "id": 26,
        "label_id": 4,
        "dot_type_name": "ok"
      }
    ],
    "created_at": "2025-09-05T14:30:00Z"
  },
  {
    "id": 8,
    "giver_name": "Mike Wilson",
    "receiver_name": "John Doe",
    "giver_id": 4,
    "receiver_id": 2,
    "comment": "Great collaboration!",
    "details": [
      {
        "id": 20,
        "label_id": 2,
        "dot_type_name": "thumbs_up"
      }
    ],
    "created_at": "2025-09-05T10:15:00Z"
  }
]
```

### 22. Get User Dots Given Details 🔒
```
GET /api/dots/users/{user_id}/given/
Authorization: Bearer <access_token>
```

Response (200):
```json
[
  {
    "id": 12,
    "giver_name": "John Doe",
    "receiver_name": "Mike Wilson",
    "giver_id": 2,
    "receiver_id": 4,
    "comment": "Great teamwork on the sprint!",
    "details": [
      {
        "id": 30,
        "label_id": 2,
        "dot_type_name": "thumbs_up"
      },
      {
        "id": 31,
        "label_id": 5,
        "dot_type_name": "ok"
      }
    ],
    "created_at": "2025-09-05T10:15:00Z"
  },
  {
    "id": 9,
    "giver_name": "John Doe", 
    "receiver_name": "Jane Smith",
    "giver_id": 2,
    "receiver_id": 3,
    "comment": "Thanks for the mentorship!",
    "details": [
      {
        "id": 22,
        "label_id": 6,
        "dot_type_name": "thumbs_up"
      }
    ],
    "created_at": "2025-09-04T16:45:00Z"
  }
]
```

**Important Notes for Dots APIs:**
- All dots APIs return arrays of transaction objects, not wrapped in user objects
- Use `label_id` to cross-reference with the categories API response
- Dots are ordered by `created_at` (newest first)
- Each detail has an `id`, `label_id`, and `dot_type_name`
- Giver and receiver information includes both `id` and `name` fields

## Notifications API

### 23. Get User Notifications 🔒
```
GET /api/user/notifications/
Authorization: Bearer <access_token>
```

Response (200):
```json
{
  "unread_count": 3,
  "notifications": [
    {
      "id": 15,
      "message": "You received 2 dots from John Doe",
      "dots_given": {
        "id": 42,
        "giver_name": "John Doe",
        "giver_id": 5,
        "comment": "Great teamwork on the project!",
        "dot_details_count": 2,
        "thumbs_up_count": 1,
        "ok_count": 1,
        "loop_count": 0,
        "created_at": "2025-09-15T14:30:00Z"
      },
      "is_read": false,
      "created_at": "2025-09-15T14:30:00Z"
    },
    {
      "id": 14,
      "message": "You received 1 dot from Jane Smith",
      "dots_given": {
        "id": 41,
        "giver_name": "Jane Smith",
        "giver_id": 3,
        "comment": "Excellent communication skills!",
        "dot_details_count": 1,
        "thumbs_up_count": 1,
        "ok_count": 0,
        "loop_count": 0,
        "created_at": "2025-09-15T10:15:00Z"
      },
      "is_read": false,
      "created_at": "2025-09-15T10:15:00Z"
    }
  ]
}
```

**Important Notes:**
- Returns only unread notifications
- Notifications are ordered by creation date (newest first)
- Each notification includes dot counts by type (thumbs_up, ok, loop)
- Use `unread_count` to show notification badges in UI

### 24. Mark All Notifications as Read 🔒
```
POST /api/user/notifications/mark-all-read/
Authorization: Bearer <access_token>
```

Response (200):
```json
{
  "message": "Successfully marked 3 notifications as read",
  "marked_count": 3
}
```

**Important Notes:**
- Marks all unread notifications as read for the authenticated user
- Returns count of notifications that were marked as read
- Use this when user visits notifications page or clicks "mark all read"

## Admin Dots Management APIs

### 25. Create Dots Category (Admin) 🔒👑
```
POST /api/dots/admin/categories/
Authorization: Bearer <admin_access_token>
```

Request Body:
```json
{
  "name": "Leadership"
}
```

Response (201):
```json
{
  "id": 5,
  "name": "Leadership"
}
```

Error (400):
```json
{
  "name": ["This field is required"]
}
```

Error (400) - Duplicate Name:
```json
{
  "error": "A category with this name already exists."
}
```

### 26. Update Dots Category (Admin) 🔒👑
```
PATCH /api/dots/admin/categories/{category_id}/
Authorization: Bearer <admin_access_token>
```

Request Body:
```json
{
  "name": "Leadership & Management"
}
```

Response (200):
```json
{
  "id": 5,
  "name": "Leadership & Management"
}
```

Error (404):
```json
{
  "error": "Category not found"
}
```

### 27. Delete Dots Category (Admin) 🔒👑
```
DELETE /api/dots/admin/categories/{category_id}/
Authorization: Bearer <admin_access_token>
```

Response (204): No content

Error (404):
```json
{
  "error": "Category not found"
}
```

### 28. Create Dots Label (Admin) 🔒👑
```
POST /api/dots/admin/labels/
Authorization: Bearer <admin_access_token>
```

Request Body:
```json
{
  "category": 1,
  "label": "Showed great initiative"
}
```

Response (201):
```json
{
  "id": 15,
  "category": 1,
  "label": "Showed great initiative"
}
```

Error (400):
```json
{
  "category": ["This field is required"],
  "label": ["This field is required"]
}
```

Error (400) - Duplicate Label:
```json
{
  "error": "This label already exists in the 'Performance' category. Labels must be unique across all categories."
}
```

### 25. Update Dots Label (Admin) 🔒👑
```
PATCH /api/dots/admin/labels/{label_id}/
Authorization: Bearer <admin_access_token>
```

Request Body:
```json
{
  "category": 2,
  "label": "Demonstrated exceptional initiative"
}
```

Response (200):
```json
{
  "id": 15,
  "category": 2,
  "label": "Demonstrated exceptional initiative"
}
```

Error (404):
```json
{
  "error": "Label not found"
}
```

### 26. Delete Dots Label (Admin) 🔒👑
```
DELETE /api/dots/admin/labels/{label_id}/
Authorization: Bearer <admin_access_token>
```

Response (204): No content

Error (404):
```json
{
  "error": "Label not found"
}
```

**Note:** Deleting a label may affect existing dots that reference this label.

### 27. Upload Dots Labels CSV (Admin) 🔒👑
```
POST /api/dots/csv/dots-label-upload/upload-csv/
Authorization: Bearer <admin_access_token>
Content-Type: multipart/form-data
```

Request Body (Form Data):
```
file: [CSV file with columns: category_name, label]
```

**CSV Format Example:**
```csv
category_name,label
Creating Value,Envisioned a plan all the way through
Creating Value,Delivered on promises made
Communicating Well,Listened well
Communicating Well,Conveyed the full situation
```

Response (200):
```json
{
  "message": "Upload successful",
  "results": {
    "created": 15,
    "updated": 3,
    "errors": [],
    "skipped": 0
  }
}
```

Response with Errors (207):
```json
{
  "message": "Upload completed with errors",
  "results": {
    "created": 10,
    "updated": 2,
    "errors": [
      "Row 5: Category name and label cannot be empty",
      "Row 8: Database error occurred"
    ],
    "skipped": 2
  }
}
```

Error (400):
```json
{
  "error": "Missing required columns: ['category_name', 'label']"
}
```

### 28. Download Dots Labels CSV (Admin) 🔒👑
```
GET /api/dots/csv/dots-label-upload/download-csv/
Authorization: Bearer <admin_access_token>
```

Response (200): 
```
Content-Type: text/csv
Content-Disposition: attachment; filename="dots_labels.csv"

category_name,label
Creating Value,Envisioned a plan all the way through
Creating Value,Delivered on promises made
Communicating Well,Listened well
```

**Important Notes for Admin APIs:**
- All admin APIs require `admin` role
- Categories are automatically created if they don't exist during CSV upload
- Labels are unique per category (category + label combination)
- CSV upload supports bulk operations with detailed error reporting
- Deleting categories will also delete all associated labels

## Common Error Codes
- 401 - Authentication required / Invalid token
- 403 - Permission denied / Admin access required
- 404 - User not found / Resource not found
- 400 - Validation errors / Bad request

## Frontend Tips
1. Always check token expiry and refresh automatically
2. Store tokens securely (consider httpOnly cookies for production)
3. Handle 401 errors by redirecting to login
4. Admin features only show for users with role: "admin"
5. Use the user list endpoint to populate dropdowns for giving dots
6. Use the new split dots APIs for better performance:
   - `/users/{id}/summary/` for dashboard overview with sentiment breakdown
   - `/users/{id}/received/` for detailed received dots transactions
   - `/users/{id}/given/` for detailed given dots transactions
7. The delete user API permanently removes users - consider adding confirmation dialogs
8. **Important for Dots Integration:**
   - First call `/categories-with-labels/` to get available `label_id` values
   - Use `receiver_ids` (array of integers, not single receiver_id) when giving dots
   - Use `label_id` (not label text) in dots creation
   - Dot types are: `thumbs_up`, `ok`, `loop` (not `okay`)
   - Maximum 5 dots per transaction, no duplicates allowed
   - All dots APIs return raw arrays, not wrapped objects
   - Support multiple recipients in a single transaction for efficiency
9. **For Dots Editing:**
   - Only givers can edit their own dots using `/dots/{id}/edit/`
   - GET the dots record first to populate the edit form
   - PUT request replaces all details (not a merge operation)
   - Include confirmation dialogs since editing affects recipient's view
10. **For Admin Dots Management:**
    - Admin users can create/edit/delete categories and labels
    - CSV upload/download for bulk label management
    - Categories are auto-created during CSV upload if they don't exist
    - Deleting categories removes all associated labels
    - Use confirmation dialogs for delete operations