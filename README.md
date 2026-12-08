# SFMS Backend - Django REST API

This directory contains the Python Django API backend service for the **Shop Financial Management Suite (SFMS)**. It handles database persistence, user authentication (JWT), automatic financial ledger accounting, and payroll calculations.

---

## 📂 Backend Folder Structure

The Django application is split into structured apps:

```text
shop-backend/
├── config/                            # Project configuration folder
│   ├── settings.py                    # Django configuration (Database, CORS, Apps, SimpleJWT)
│   ├── urls.py                        # Project root routing configurations
│   └── wsgi.py / asgi.py              # Web server gateway interfaces
│
├── users/                             # Custom user accounts & authorization
│   ├── models.py                      # CustomUser model (username-based, roles: OWNER, MANAGER, STAFF, DEFAULT)
│   ├── serializers.py                 # JWT Token serializers & password update objects
│   ├── permissions.py                 # API Permission checkers (IsOwner, IsManager, IsStaff)
│   ├── admin.py                       # User forms hook for Django Admin Panel
│   └── views.py                       # Login, password updates, and user registration endpoints
│
├── finance/                           # Core business transactions & ledger tracking
│   ├── models.py                      # DailyBilling, Purchase, ExpenseCategory, Expense, CashLedger, BalanceAdjustment
│   ├── ledger_services.py             # Automatic cash flow ledger recalculation algorithms
│   ├── admin.py                       # DatePrimaryKeyAdminMixin to clean localized dates
│   └── views.py                       # Ledger API viewsets
│
├── staff/                             # Employee payroll, shift profiles, & attendance logs
│   ├── models.py                      # StaffProfile, AttendanceRecord, AdvanceLoan, SalarySlip
│   ├── serializers.py                 # Serializers parsing active deductions and calculations
│   └── views.py                       # Shift tracking, salary generation, and payout views
│
├── notes/                             # Office board announcements
│   ├── models.py                      # NoticeNote model
│   └── views.py                       # CRUD endpoints restricted to Managers/Owners
│
├── requirements.txt                   # Backend packages list
└── manage.py                          # Django management shell helper script
```

---

## 🛠️ Technology Stack
- **Web Framework**: Django 5.x
- **API Framework**: Django REST Framework (DRF)
- **Token Security**: SimpleJWT (JSON Web Tokens)
- **CORS Headers**: django-cors-headers
- **Databases**: SQLite (local development fallback) / PostgreSQL (production ready)

---

## ⚙️ Core System Workings

### 1. Automatic Cash Ledger Processing (`finance/ledger_services.py`)
The system does not store cash ledger balances statically. Instead:
- Every insert, update, or deletion of a transaction (**DailyBilling**, **Purchase**, or **Expense**) triggers an asynchronous signal or service call that recalculates daily inflows/outflows.
- The closing balance of the previous day is forwarded as the starting balance of the next day, maintaining a continuous closing hand-cash ledger balance starting from `₹0.00`.
- Admins can use `BalanceAdjustment` to reconcile any physical cash mismatches.

### 2. Payroll Generation & Attendance Proration (`staff/views.py`)
- **Calendar Days Payout**: The total number of working days in a month is calculated automatically according to the calendar (e.g. 30 days in June).
- **Strict Proration**: Employees are paid strictly for days marked as `PRESENT` (1.0 day share) or `HALF-DAY` (0.5 day share). Leaves are unpaid (0.0 day share) unless explicitly marked with `leave_type = 'PAID'` (1.0 day share). Unmarked shift slots do not qualify for payouts.
- **Advance Deductions**: The payroll engine automatically checks for outstanding loans (`AdvanceLoan`) and subtracts the monthly repayment from the gross salary, updating the loan balance on salary payout.
- **Auto-Expense Logging**: Paying a salary slip or dispersing a loan automatically creates an operational `Expense` under the `"Salaries"` category to record the outflow in the cash ledger.

### 3. Automated User Creation
- Creating a `StaffProfile` automatically creates a login user account (`CustomUser`) with the role `STAFF` (or `MANAGER` if the designation contains the word "Manager"). 
- The username is derived from the staff's name, and the default password is set to `firstname + '1234'`.
- Deactivating or deleting the profile automatically synchronizes the status and deletes/deactivates the user account.

### 4. Password Policies & Auto-Generation
- **Automated Default Passwords**: When a new employee profile is registered, the system auto-generates a user login using a simple algorithm: the lowercase first name of the employee concatenated with `'1234'`.
  - *Example*: For a new staff member named "Amit Sharma", the auto-generated password will be `amit1234`.
- **First Login Password Change**:
  - Automatically created user profiles are marked with a flag `is_first_login = True`.
  - When the employee logs in, they are prompted to change their default password.
  - Making a `POST` request to `/api/v1/auth/change-password/` with `current_password` and `new_password` will update the password and set `is_first_login = False`.
- **Development Password Rules**:
  - To facilitate easier local development and mock database seeding, password validation rules have been disabled in `settings.py` by setting `AUTH_PASSWORD_VALIDATORS = []`. This allows passwords of any length or simplicity (e.g. `password123`).
  - In a production environment, you should restore standard validators in `settings.py` to enforce strong password guidelines (minimum length, complexity, similarity checks).

---

## 🔒 API Endpoints & Role Permissions Reference

All endpoints are prefixed with `/api/v1/` and require authorization unless specified.

| Endpoint Path | HTTP Verb | Purpose | Allowed Roles |
| :--- | :---: | :--- | :---: |
| `/auth/login/` | `POST` | Authenticate username/password & return tokens | **Public** |
| `/auth/token/refresh/` | `POST` | Exchange refresh token for fresh access token | **Public** |
| `/auth/change-password/` | `POST` | Change logged-in user password | All Roles |
| `/auth/users/` | `GET / POST` | List users or create a new user profile | `OWNER` |
| `/billing/` | `GET / POST` | View sales logs or record today's total bills | `OWNER`, `MANAGER`, `STAFF` |
| `/purchases/` | `GET / POST` | Log supplier stock invoice transactions | `OWNER`, `MANAGER` |
| `/expenses/` | `GET / POST` | Log petty cash office utilities | `OWNER`, `MANAGER` |
| `/notes/` | `GET / POST` | CRUD for pinned notices on the board | `OWNER`, `MANAGER` |
| `/ledger/` | `GET` | Retrieve daily closing balance accounts | `OWNER` |
| `/adjustments/` | `POST` | Create a ledger cash adjustment | `OWNER` |
| `/staff/` | `GET / POST` | List all profiles or add a new employee | `OWNER` (Staff see own profile only) |
| `/attendance/` | `GET` | Retrieve attendance registers | `OWNER`, `MANAGER` (Staff see own only) |
| `/attendance/bulk-save/` | `POST` | Bulk save list of checked employees | `OWNER`, `MANAGER` |
| `/salary/generate/` | `POST` | Calculate and compile monthly slip items | `OWNER` |
| `/salary/<id>/disburse/` | `POST` | Record payout date and modes (Cash/Bank) | `OWNER` |

---

## 💻 Local Development Setup Guide

### Step 1: Clone Repository
```powershell
git clone <repository_url>
cd AK_expense_mgt/shop-backend
```

### Step 2: Set Up Python Virtual Environment
Ensure you have Python 3.11+ installed.
```powershell
python -m venv .venv
```
Activate the environment:
- **Windows (PowerShell)**: `.venv\Scripts\Activate.ps1`
- **Windows (CMD)**: `.venv\Scripts\activate.bat`
- **macOS/Linux**: `source .venv/bin/activate`

### Step 3: Install Required Packages
```powershell
pip install -r requirements.txt
```

### Step 4: Configure Local Environments (`.env`)
Create a `.env` file in the backend root:
```ini
SECRET_KEY=django-insecure-development-secret-key-string
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1,5173

# Database configuration (Defaults to local SQLite if left blank/sqlite3)
DB_ENGINE=django.db.backends.sqlite3

# CORS configuration
CORS_ALLOW_ALL_ORIGINS=True
CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

### Step 5: Database Creation & Migrations
Run migrations to build database tables:
```powershell
python manage.py makemigrations
python manage.py migrate
```

### Step 6: Seed Database with Mock Data
Populate the database with 30 days of consistent billing records, ledger logs, and staff shifts:
```powershell
python manage.py seed_shop_data
```

### Step 7: Create Django Admin Superuser (Optional)
If you want to create an admin user manually to inspect database tables:
```powershell
python manage.py createsuperuser
```
*Follow the terminal prompts to configure a username, email, and password.*

### Step 8: Start Backend Server
```powershell
python manage.py runserver
```
The server will start listening at: **`http://127.0.0.1:8000/`**
You can access the Django Admin Panel GUI at: **`http://127.0.0.1:8000/admin/`**

---

## 🧪 Running Unit Tests
We have built backend unit tests to verify access permissions, salary proration, and custom primary keys:
```powershell
python manage.py test
```

---

## 🚀 Production Configurations

For production deployments:
1. **Database**: Change `DB_ENGINE` to `django.db.backends.postgresql` and provide PostgreSQL credential variables in `.env` (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`).
2. **CORS Security**: Set `CORS_ALLOW_ALL_ORIGINS=False` and whitelist your frontend domains in `CORS_ALLOWED_ORIGINS` (e.g. `CORS_ALLOWED_ORIGINS=https://my-frontend-app.com`).
3. **Debug**: Set `DEBUG=False` in your production environments.
