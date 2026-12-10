"""
Django settings for config project.
"""

import os
from pathlib import Path
from django.templatetags.static import static
from django.urls import reverse_lazy
import dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env (override=True so autoreloader picks up .env updates like TIME_ZONE immediately)
dotenv.load_dotenv(BASE_DIR / '.env', override=True)

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.getenv('SECRET_KEY', 'django-insecure-%tzgh^tgjnhgrpd1i%wu-#m!b86a#)p@^q&_geysq7ph%_jl-#')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.getenv('DEBUG', 'True') == 'True'

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
    if h.strip()
]

# Application definition

INSTALLED_APPS = [
    'unfold',
    'unfold.contrib.filters',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    
    # Third-party apps
    'rest_framework',
    'rest_framework_simplejwt',
    'corsheaders',
    
    # Local apps
    'defaults.apps.DefaultsConfig',
    'users.apps.UsersConfig',
    'finance.apps.FinanceConfig',
    'parties.apps.PartiesConfig',
    'staff.apps.StaffConfig',
    'notes.apps.NotesConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',  # CORS middleware at the top
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Database configuration
# If DB_ENGINE is postgres, use postgres configurations, otherwise SQLite
DB_ENGINE = os.getenv('DB_ENGINE', 'django.db.backends.sqlite3')

if DB_ENGINE == 'django.db.backends.postgresql':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('DB_NAME', 'sfms_db'),
            'USER': os.getenv('DB_USER', 'sfms_user'),
            'PASSWORD': os.getenv('DB_PASSWORD', 'sfms_password'),
            'HOST': os.getenv('DB_HOST', 'localhost'),
            'PORT': os.getenv('DB_PORT', '5432'),
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# Custom user model
AUTH_USER_MODEL = 'users.CustomUser'

# Password validation
ENABLE_PASSWORD_VALIDATORS = os.getenv('ENABLE_PASSWORD_VALIDATORS', 'False') == 'True'
if ENABLE_PASSWORD_VALIDATORS:
    AUTH_PASSWORD_VALIDATORS = [
        {
            'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
        },
        {
            'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        },
        {
            'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
        },
        {
            'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
        },
    ]
else:
    AUTH_PASSWORD_VALIDATORS = []

# Internationalization
LANGUAGE_CODE = os.getenv('LANGUAGE_CODE', 'en-us')
TIME_ZONE = os.getenv('TIME_ZONE', 'Asia/Kolkata')
USE_I18N = True
USE_TZ = True

# Static & Media files (CSS, JavaScript, Images, Uploaded Receipts)
STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = os.getenv('STATIC_ROOT', os.path.join(BASE_DIR, 'staticfiles'))
MEDIA_URL = os.getenv('MEDIA_URL', '/media/')
MEDIA_ROOT = os.getenv('MEDIA_ROOT', os.path.join(BASE_DIR, 'media'))
MAX_RECEIPT_UPLOAD_MB = int(os.getenv('MAX_RECEIPT_UPLOAD_MB', '5'))

# Django Admin Branding (Unfold Theme)
ADMIN_SITE_HEADER = os.getenv('ADMIN_SITE_HEADER', 'AK Super Admin')
ADMIN_SITE_TITLE = os.getenv('ADMIN_SITE_TITLE', 'AK Admin')
ADMIN_INDEX_TITLE = os.getenv('ADMIN_INDEX_TITLE', 'AK Administration')
FRONTEND_APP_URL = os.getenv('FRONTEND_APP_URL', 'http://localhost:5173')

UNFOLD = {
    'SITE_TITLE': ADMIN_SITE_TITLE,
    'SITE_HEADER': ADMIN_SITE_HEADER,
    'SITE_SUBHEADER': 'Expense Management',
    'SITE_URL': FRONTEND_APP_URL,
    'SITE_ICON': lambda request: static('admin/img/ak-logo.png'),
    'SITE_FAVICONS': [
        {
            'rel': 'icon',
            'sizes': '192x192',
            'type': 'image/png',
            'href': lambda request: static('admin/img/ak-logo.png'),
        },
    ],
    'SHOW_HISTORY': True,
    'SHOW_VIEW_ON_SITE': True,
    'SHOW_BACK_BUTTON': True,
    'COLORS': {
        'base': {
            '50': '#f8fafc',
            '100': '#f1f5f9',
            '200': '#e2e8f0',
            '300': '#cbd5e1',
            '400': '#94a3b8',
            '500': '#64748b',
            '600': '#475569',
            '700': '#334155',
            '800': '#1e293b',
            '900': '#111827',
            '950': '#0b0f19',
        },
        'primary': {
            '50': '#f0fdf4',
            '100': '#dcfce7',
            '200': '#bbf7d0',
            '300': '#86efac',
            '400': '#4ade80',
            '500': '#22c55e',
            '600': '#16a34a',
            '700': '#15803d',
            '800': '#166534',
            '900': '#14532d',
            '950': '#052e16',
        },
        'font': {
            'subtle-light': 'var(--color-base-500)',
            'subtle-dark': 'var(--color-base-400)',
            'default-light': 'var(--color-base-600)',
            'default-dark': 'var(--color-base-300)',
            'important-light': 'var(--color-base-900)',
            'important-dark': 'var(--color-base-100)',
        },
    },
    'SIDEBAR': {
        'show_search': True,
        'show_all_applications': False,
        'navigation': [
            {
                'title': 'Overview',
                'separator': False,
                'items': [
                    {
                        'title': 'Dashboard',
                        'icon': 'dashboard',
                        'link': reverse_lazy('admin:index'),
                    },
                ],
            },
            {
                'title': 'Shop Accounts',
                'separator': True,
                'items': [
                    {
                        'title': 'Shop Owners',
                        'icon': 'admin_panel_settings',
                        'link': reverse_lazy('admin:users_owneruser_changelist'),
                    },
                    {
                        'title': 'Staff Accounts',
                        'icon': 'badge',
                        'link': reverse_lazy('admin:users_staffuser_changelist'),
                    },
                    {
                        'title': 'All Users',
                        'icon': 'group',
                        'link': reverse_lazy('admin:users_customuser_changelist'),
                    },
                ],
            },
            {
                'title': 'System Defaults & Config',
                'separator': True,
                'items': [
                    {
                        'title': 'Staff Designations',
                        'icon': 'work',
                        'link': reverse_lazy('admin:defaults_designation_changelist'),
                    },
                    {
                        'title': 'Expense Categories',
                        'icon': 'category',
                        'link': reverse_lazy('admin:defaults_defaultexpensecategory_changelist'),
                    },
                    {
                        'title': 'Vendor Types',
                        'icon': 'local_shipping',
                        'link': reverse_lazy('admin:defaults_vendortype_changelist'),
                    },
                ],
            },
            {
                'title': 'Finance & Billing',
                'separator': True,
                'collapsible': True,
                'items': [
                    {
                        'title': 'Daily Billing',
                        'icon': 'receipt_long',
                        'link': reverse_lazy('admin:finance_dailybilling_changelist'),
                    },
                    {
                        'title': 'Billing Audit Logs',
                        'icon': 'history',
                        'link': reverse_lazy('admin:finance_dailybillingauditlog_changelist'),
                    },
                    {
                        'title': 'Purchases',
                        'icon': 'shopping_bag',
                        'link': reverse_lazy('admin:finance_purchase_changelist'),
                    },
                    {
                        'title': 'Expenses',
                        'icon': 'account_balance_wallet',
                        'link': reverse_lazy('admin:finance_expense_changelist'),
                    },
                    {
                        'title': 'Cash Flow Ledger',
                        'icon': 'trending_up',
                        'link': reverse_lazy('admin:finance_cashledger_changelist'),
                    },
                    {
                        'title': 'Balance Adjustments',
                        'icon': 'tune',
                        'link': reverse_lazy('admin:finance_balanceadjustment_changelist'),
                    },
                    {
                        'title': 'Activity Audit Logs',
                        'icon': 'fact_check',
                        'link': reverse_lazy('admin:finance_auditlog_changelist'),
                    },
                    {
                        'title': 'Owner Notifications',
                        'icon': 'notifications',
                        'link': reverse_lazy('admin:finance_notification_changelist'),
                    },
                ],
            },
            {
                'title': 'Customers & Vendors',
                'separator': True,
                'collapsible': True,
                'items': [
                    {
                        'title': 'Customers',
                        'icon': 'person',
                        'link': reverse_lazy('admin:parties_customer_changelist'),
                    },
                    {
                        'title': 'Customer Sales',
                        'icon': 'point_of_sale',
                        'link': reverse_lazy('admin:parties_customersale_changelist'),
                    },
                    {
                        'title': 'Customer Payments',
                        'icon': 'payments',
                        'link': reverse_lazy('admin:parties_customerpayment_changelist'),
                    },
                    {
                        'title': 'Vendors',
                        'icon': 'storefront',
                        'link': reverse_lazy('admin:parties_vendor_changelist'),
                    },
                    {
                        'title': 'Vendor Payments',
                        'icon': 'currency_rupee',
                        'link': reverse_lazy('admin:parties_vendorpayment_changelist'),
                    },
                ],
            },
            {
                'title': 'Staff & Payroll',
                'separator': True,
                'collapsible': True,
                'items': [
                    {
                        'title': 'Staff Profiles',
                        'icon': 'groups',
                        'link': reverse_lazy('admin:staff_staffprofile_changelist'),
                    },
                    {
                        'title': 'Attendance Records',
                        'icon': 'event_available',
                        'link': reverse_lazy('admin:staff_attendancerecord_changelist'),
                    },
                    {
                        'title': 'Advance Loans',
                        'icon': 'request_quote',
                        'link': reverse_lazy('admin:staff_advanceloan_changelist'),
                    },
                    {
                        'title': 'Salary Slips',
                        'icon': 'description',
                        'link': reverse_lazy('admin:staff_salaryslip_changelist'),
                    },
                    {
                        'title': 'Salary Payments',
                        'icon': 'paid',
                        'link': reverse_lazy('admin:staff_salarypayment_changelist'),
                    },
                ],
            },
            {
                'title': 'Notes & Alerts',
                'separator': True,
                'items': [
                    {
                        'title': 'Notice Notes',
                        'icon': 'sticky_note_2',
                        'link': reverse_lazy('admin:notes_noticenote_changelist'),
                    },
                ],
            },
        ],
    },
}

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# REST Framework configurations
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
}

# SimpleJWT configurations
from datetime import timedelta
JWT_ACCESS_LIFETIME_MINUTES = int(os.getenv('JWT_ACCESS_LIFETIME_MINUTES', '1440')) # 1440 mins = 1 day
JWT_REFRESH_LIFETIME_DAYS = int(os.getenv('JWT_REFRESH_LIFETIME_DAYS', '7'))

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=JWT_ACCESS_LIFETIME_MINUTES),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=JWT_REFRESH_LIFETIME_DAYS),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': False,
    'UPDATE_LAST_LOGIN': True,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': SECRET_KEY,
    'VERIFYING_KEY': None,
    'AUDIENCE': None,
    'ISSUER': None,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'AUTH_HEADER_NAME': 'HTTP_AUTHORIZATION',
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
    'USER_AUTHENTICATION_RULE': 'rest_framework_simplejwt.authentication.default_user_authentication_rule',
    'AUTH_TOKEN_CLASSES': ('rest_framework_simplejwt.tokens.AccessToken',),
    'TOKEN_TYPE_CLAIM': 'token_type',
}

# CORS & CSRF Configurations
CORS_ALLOW_ALL_ORIGINS = os.getenv('CORS_ALLOW_ALL_ORIGINS', 'True') == 'True'
CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv('CORS_ALLOWED_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(',')
    if o.strip()
]
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in os.getenv('CSRF_TRUSTED_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(',')
    if o.strip()
]
