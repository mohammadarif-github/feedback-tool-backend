# API Documentation

## JWT Authentication Setup

### How JWT Works
1. Login → Get `access_token` + `refresh_token`
2. Use `access_token` for API calls (expires in 15 minutes)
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
POST /api/user/admin/users/{user_id}/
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

### 12. Reset User Password (Admin) 🔒👑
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

### 13. Get Categories with Labels 🔒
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

### 14. Give Dots to Colleague 🔒
```
POST /api/dots/give-dots/
Authorization: Bearer <access_token>
```

Request Body:
```json
{
  "receiver_email": "colleague@example.com",
  "comment": "Great teamwork and communication on the project!",
  "details": [
    {
      "category_name": "Creating Value",
      "label_text": "Envisioned a plan all the way through",
      "dot_type_name": "thumbs_up"
    },
    {
      "category_name": "Communicating Well",
      "label_text": "Listened well", 
      "dot_type_name": "okay"
    },
    {
      "category_name": "Safeguarding Value",
      "label_text": "Held oneself accountable",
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
  "receiver_name": "Jane Smith", 
  "receiver_email": "colleague@example.com",
  "comment": "Great teamwork and communication on the project!",
  "details": [
    {
      "id": 1,
      "label_text": "Envisioned a plan all the way through",
      "category_name": "Creating Value",
      "dot_type_name": "thumbs_up"
    },
    {
      "id": 2,
      "label_text": "Listened well",
      "category_name": "Communicating Well", 
      "dot_type_name": "okay"
    },
    {
      "id": 3,
      "label_text": "Held oneself accountable",
      "category_name": "Safeguarding Value",
      "dot_type_name": "loop"
    }
  ],
  "created_at": "2025-09-04T14:30:00Z"
}
```

Error (400):
```json
{
  "receiver_email": ["User with this email not found or inactive"],
  "details": ["At least one dot detail is required"]
}
```

## Common Error Codes
- 401 - Authentication required / Invalid token
- 403 - Permission denied / Admin access required
- 404 - User not found
- 400 - Validation errors / Bad request

## Frontend Tips
1. Always check token expiry and refresh automatically
2. Store tokens securely (consider httpOnly cookies for production)
3. Handle 401 errors by redirecting to login
4. Admin features only show for users with role: "admin"
5. Use the user list endpoint to populate dropdowns for giving dots