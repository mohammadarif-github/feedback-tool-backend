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

## Admin-Only Endpoints

### 8. Create User (Admin) 🔒👑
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

### 9. List All Users (Admin) 🔒👑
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

### 10. Get User Details (Admin) 🔒👑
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

### 11. Update User (Admin) 🔒👑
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

### 12. Delete User (Admin) 🔒👑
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

### 13. Reset User Password (Admin) 🔒👑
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

### 14. Get Categories with Labels 🔒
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

### 15. Give Dots to Colleague 🔒
```
POST /api/dots/give-dots/
Authorization: Bearer <access_token>
```

Request Body:
```json
{
  "receiver_id": 2,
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

Response (201):
```json
{
  "id": 15,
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
    },
    {
      "id": 3,
      "label_id": 5,
      "dot_type_name": "loop"
    }
  ],
  "created_at": "2025-09-05T14:30:00Z"
}
```

Error (400):
```json
{
  "receiver_id": ["User with this ID not found or inactive"],
  "details": ["At least one dot detail is required"]
}
```

**Important Notes:**
- Use `receiver_id` (integer) instead of `receiver_email`
- Use `label_id` (integer) from the categories API
- Maximum 5 dot details allowed per transaction
- Cannot give dots to yourself
- No duplicate `label_id` values allowed in a single transaction

### 16. Get User Dots Summary 🔒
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

### 17. Get User Dots Received Details 🔒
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

### 18. Get User Dots Given Details 🔒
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
   - Use `receiver_id` (not email) when giving dots
   - Use `label_id` (not label text) in dots creation
   - Dot types are: `thumbs_up`, `ok`, `loop` (not `okay`)
   - Maximum 5 dots per transaction, no duplicates allowed
   - All dots APIs return raw arrays, not wrapped objects