# Lexaeon Dots - Internal Feedback Tool Backend

An internal team feedback system for giving structured feedback to team members using "dots" - positive feedback (👍), neutral feedback (👌), and improvement feedback (🔄).

## 🌐 Live URLs

- **Backend API**: https://dot-app.patoexpectsspeed.com/api/docs/
- **Frontend App**: https://feedback.lexaeon.net/
- **Hosted on**: VPS

## 🚀 Quick Start

### Prerequisites
- Python 3.9+
- PostgreSQL
- Redis
- Docker & Docker Compose

### Development Setup

1. **Clone the repository**
```bash
git clone <repository-url>
cd principle-backend
```

2. **Environment Variables**
Create a `.env` file with:
```bash
DEBUG=1
SECRET_KEY=your-secret-key
DB_HOST=localhost
DB_NAME=principle_db
DB_USER=your-db-user
DB_PASS=your-db-password
FRONTEND_URL=http://localhost:3000
POSTMARK_API_KEY=your-postmark-key
DEFAULT_FROM_EMAIL=no-reply@lexaeon.com
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0
```

3. **Run with Docker**
```bash
docker-compose up --build
```

4. **Access the application**
- API Documentation: http://localhost:8000/api/docs/
- Admin Panel: http://localhost:8000/admin/

## 📊 Core Features

### Feedback System
- **Give Dots**: Team members can give feedback using three types:
  - 👍 **Thumbs Up**: Positive feedback
  - 👌 **OK**: Neutral feedback  
  - 🔄 **Loop**: Improvement feedback
- **Categories & Labels**: Organized feedback with predefined categories and labels
- **Comments**: Detailed written feedback with each dot

### User Management
- Role-based access (Admin, Team Member)
- JWT authentication with blacklisting
- Password reset functionality
- User activity tracking

### Admin Features
- Manage feedback categories and labels
- CSV import/export for bulk operations
- User management and analytics
- System monitoring and logs

## 🏗️ Architecture

### Tech Stack
- **Backend**: Django 4.2 + Django REST Framework
- **Database**: PostgreSQL
- **Cache/Queue**: Redis + Celery
- **API Docs**: drf-spectacular (OpenAPI)
- **Authentication**: JWT with blacklisting

### Key Apps
- **`user/`**: User management, authentication, notifications
- **`dots/`**: Core feedback system (categories, labels, dots)
- **`core/`**: Shared utilities and base configurations

### Database Models
- **User**: Custom user model with roles
- **DotsCategory**: Feedback categories (e.g., "Performance", "Teamwork")
- **DotsLabel**: Specific feedback labels within categories
- **DotsGiven**: Feedback transactions between users
- **DotsDetails**: Individual dots with types and labels

## 🔧 Development

### Running Tests
```bash
python manage.py test
```

### Code Quality
```bash
# Install dev dependencies
pip install -r requirements.dev.txt

# Run linting
isort .
bandit -r .
```

### Database Migrations
```bash
python manage.py makemigrations
python manage.py migrate
```

## 📱 API Overview

### Authentication
- `POST /api/auth/login/` - User login
- `POST /api/auth/logout/` - User logout
- `POST /api/auth/refresh/` - Refresh token

### Feedback Operations
- `GET /api/dots/categories-with-labels/` - Get all categories with labels
- `POST /api/dots/give-dots/` - Give feedback to team members
- `GET /api/dots/users/{id}/received/` - Get received feedback
- `GET /api/dots/users/{id}/given/` - Get given feedback

### Admin Operations
- `POST /api/dots/admin/categories/` - Create/manage categories
- `POST /api/dots/admin/labels/` - Create/manage labels
- `POST /api/dots/csv/dots-label-upload/upload-csv/` - Bulk CSV operations

## 🔒 Security Features

- JWT token authentication with blacklisting
- Rate limiting on sensitive endpoints
- SQL injection protection
- CORS configuration for frontend integration
- Environment-based configuration

## 📝 Notes

This is an internal tool for team feedback management. The system tracks positive feedback, neutral observations, and improvement suggestions to help team members grow and collaborate better.

For detailed API documentation, visit the live API docs at: https://dot-app.patoexpectsspeed.com/api/docs/