# Secure Campus Communication System

A full-stack cybersecurity web application enabling secure communication between **Campus A** and **Campus B** with authentication, role-based access, encrypted messaging, image steganography, and an admin dashboard.

---

## Features

| Feature | Details |
|---|---|
| **Authentication** | Registration & login with bcrypt password hashing |
| **Password Policy** | Min 8 chars, uppercase, lowercase, number, special char + live strength indicator |
| **Campus Authorization** | Campus A / Campus B users with Admin & User roles |
| **Secure Messaging** | Send messages between users/campuses, stored in DB |
| **Image Steganography** | LSB encoding to hide/extract secret messages in images |
| **Activity Logging** | All logins, messages, steg operations, and unauthorized access logged |
| **Admin Dashboard** | View all users, toggle active status, browse full activity logs |
| **Animated UI** | Dark gradient theme, floating particles, fade-in animations |

---

## Tech Stack

- **Backend:** Python Flask
- **Database:** SQLite (via SQLAlchemy)
- **Auth:** Flask-Login + bcrypt
- **Steganography:** Pillow (LSB pixel manipulation)
- **Frontend:** HTML5, CSS3, Vanilla JavaScript
- **Icons:** Font Awesome 6

---

## Project Structure

```
secure-campus/
├── app.py                  # Main Flask application
├── requirements.txt        # Python dependencies
├── .env                    # Environment variables (not committed)
├── .env.example            # Template for env vars
├── .gitignore
├── README.md
├── static/
│   ├── css/
│   │   └── style.css       # All styles
│   └── js/
│       └── main.js         # Particle animation + UI helpers
└── templates/
    ├── base.html           # Base layout with navbar
    ├── login.html          # Login page
    ├── register.html       # Registration with password strength
    ├── dashboard.html      # User dashboard with stats
    ├── messaging.html      # Compose & inbox/sent tabs
    ├── steganography.html  # Hide & extract messages in images
    └── admin.html          # Admin panel (users + logs)
```

---

## Setup Instructions

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/secure-campus.git
cd secure-campus
```

### 2. Create a virtual environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
cp .env.example .env
# Edit .env and set a strong SECRET_KEY
```

### 5. Run the application

```bash
python app.py
```

The app will be available at **http://localhost:5000**

> The database and a default admin account are created automatically on first run.

---

## Default Admin Credentials

| Field | Value |
|---|---|
| Username | `admin` |
| Password | `Admin@1234` |
| Campus | A |
| Role | admin |

> **Change the admin password after first login.**

---

## API Endpoints

| Method | Endpoint | Description | Auth |
|---|---|---|---|
| POST | `/register` | Register new user | Public |
| POST | `/login` | Login | Public |
| GET | `/logout` | Logout | Required |
| GET | `/dashboard` | User dashboard | Required |
| GET | `/messaging` | Messaging page | Required |
| POST | `/send-message` | Send a message (JSON) | Required |
| GET | `/get-messages` | Get user messages | Required |
| GET | `/steganography` | Steganography page | Required |
| POST | `/steg-hide` | Hide message in image | Required |
| POST | `/steg-extract` | Extract message from image | Required |
| GET | `/admin` | Admin dashboard | Admin only |
| GET | `/admin/users` | List all users (JSON) | Admin only |
| GET | `/admin/logs` | Activity logs (JSON) | Admin only |
| POST | `/admin/toggle-user/<id>` | Activate/deactivate user | Admin only |

---

## Database Tables

### `users`
| Column | Type | Description |
|---|---|---|
| id | Integer PK | Auto-increment |
| username | String | Unique username |
| email | String | Unique email |
| password_hash | String | bcrypt hash |
| campus | String | 'A' or 'B' |
| role | String | 'admin' or 'user' |
| created_at | DateTime | Registration time |
| is_active | Boolean | Account status |

### `messages`
| Column | Type | Description |
|---|---|---|
| id | Integer PK | Auto-increment |
| sender_id | FK → users | Sender |
| receiver_id | FK → users | Receiver (null = broadcast) |
| content | Text | Message body |
| campus_from | String | Sender's campus |
| campus_to | String | Receiver's campus |
| timestamp | DateTime | Send time |
| is_read | Boolean | Read status |

### `logs`
| Column | Type | Description |
|---|---|---|
| id | Integer PK | Auto-increment |
| user_id | FK → users | Actor (nullable) |
| action | String | Action name |
| details | Text | Extra info |
| ip_address | String | Client IP |
| status | String | success / failed / warning |
| timestamp | DateTime | Event time |

---

## Deployment on Railway

1. Push code to a public GitHub repository
2. Go to [railway.app](https://railway.app) → **New Project** → **Deploy from GitHub**
3. Select your repository
4. Go to **Variables** and add:
   ```
   SECRET_KEY=your_random_secure_key
   FLASK_ENV=production
   ```
5. Click **Redeploy**

---

## Security Notes

- Passwords are hashed with **bcrypt** (never stored in plain text)
- `SECRET_KEY` is loaded from environment variables
- All activity is logged with IP addresses
- Admin routes are protected by role-based decorators
- File uploads are limited to 16 MB

---

## How to Explain This Project

> "This project is a secure communication system between campuses using authentication, encryption, and advanced features like steganography, with deployment on cloud."
