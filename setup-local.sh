#!/bin/bash
# Local Development Setup Script for Jira Sync Service
# For Ubuntu/Linux systems

set -e  # Exit on any error

echo "🖥️  Jira Sync Service - Local Development Setup"
echo "=============================================="

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

print_header() {
    echo -e "${BLUE}[STEP]${NC} $1"
}

# Check if running as root
if [[ $EUID -eq 0 ]]; then
   print_error "This script should not be run as root for security reasons"
   exit 1
fi

# Configuration variables
DB_NAME="jira_sync"
DB_USER="jira_sync_user"
DB_PASSWORD="jira_sync_password"
SUPERUSER_USERNAME="admin"
SUPERUSER_EMAIL="admin@example.com"
SUPERUSER_PASSWORD="admin123"
PYTHON_VERSION="3.12"

# Step 1: Update system packages
print_header "Updating system packages..."
sudo apt-get update
sudo apt-get upgrade -y

# Step 2: Install system dependencies
print_header "Installing system dependencies..."

sudo apt-get install -y \
    python3 \
    python3-pip \
    python3-venv \
    python3-dev \
    build-essential \
    libpq-dev \
    postgresql \
    postgresql-contrib \
    redis-server \
    git \
    curl \
    wget \
    software-properties-common \
    apt-transport-https \
    ca-certificates \
    gnupg \
    lsb-release

print_status "System dependencies installed"

# Step 3: Install Python 3.12 if not available
print_header "Checking Python version..."

if ! python3.12 --version &> /dev/null; then
    print_warning "Python 3.12 not found. Installing from deadsnakes PPA..."
    
    sudo add-apt-repository ppa:deadsnakes/ppa -y
    sudo apt-get update
    sudo apt-get install -y python3.12 python3.12-venv python3.12-dev
    
    print_status "Python 3.12 installed"
else
    print_status "Python 3.12 is already available"
fi

# Step 4: Setup PostgreSQL
print_header "Setting up PostgreSQL..."

# Start PostgreSQL service
sudo systemctl start postgresql
sudo systemctl enable postgresql

# Create database and user
print_status "Creating database and user..."

sudo -u postgres psql << EOF
-- Create user if not exists
DO \$\$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '$DB_USER') THEN
        CREATE USER $DB_USER WITH PASSWORD '$DB_PASSWORD';
    END IF;
END
\$\$;

-- Create database if not exists
SELECT 'CREATE DATABASE $DB_NAME OWNER $DB_USER'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = '$DB_NAME')\gexec

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE $DB_NAME TO $DB_USER;
ALTER USER $DB_USER CREATEDB;

\q
EOF

print_status "PostgreSQL database '$DB_NAME' and user '$DB_USER' created"

# Step 5: Setup Redis
print_header "Setting up Redis..."

# Start Redis service
sudo systemctl start redis-server
sudo systemctl enable redis-server

# Test Redis connection
if redis-cli ping | grep -q "PONG"; then
    print_status "Redis is running and accessible"
else
    print_error "Redis is not responding"
    exit 1
fi

# Step 6: Create Python virtual environment
print_header "Setting up Python virtual environment..."

if [ ! -d "venv" ]; then
    print_status "Creating virtual environment..."
    python3.12 -m venv venv
else
    print_status "Virtual environment already exists"
fi

# Activate virtual environment
source venv/bin/activate

# Upgrade pip
print_status "Upgrading pip..."
pip install --upgrade pip setuptools wheel

# Step 7: Install Python dependencies
print_header "Installing Python dependencies..."

if [ -f "requirements.txt" ]; then
    print_status "Installing from requirements.txt..."
    pip install -r requirements.txt
else
    print_warning "requirements.txt not found. Installing basic dependencies..."
    pip install \
        django \
        djangorestframework \
        psycopg2-binary \
        redis \
        celery \
        django-celery-beat \
        requests \
        python-dotenv \
        django-environ \
        drf-spectacular \
        gunicorn
fi

print_status "Python dependencies installed"

# Step 8: Create environment file
print_header "Setting up environment configuration..."

if [ ! -f ".env" ]; then
    print_status "Creating .env file..."
    cat > .env << EOF
# Django Configuration
DEBUG=True
SECRET_KEY=django-insecure-local-dev-key-change-in-production
ALLOWED_HOSTS=localhost,127.0.0.1

# Database Configuration
DATABASE_URL=postgresql://$DB_USER:$DB_PASSWORD@localhost:5432/$DB_NAME
DATABASE_HOST=localhost
DATABASE_PORT=5432
DATABASE_NAME=$DB_NAME
DATABASE_USER=$DB_USER
DATABASE_PASSWORD=$DB_PASSWORD

# Redis Configuration
REDIS_URL=redis://127.0.0.1:6379/0

# Email Configuration (Console backend for development)
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend

# Superuser Configuration
DJANGO_SUPERUSER_USERNAME=$SUPERUSER_USERNAME
DJANGO_SUPERUSER_EMAIL=$SUPERUSER_EMAIL
DJANGO_SUPERUSER_PASSWORD=$SUPERUSER_PASSWORD
EOF
    print_status ".env file created with local configuration"
else
    print_status ".env file already exists"
fi

# Step 9: Django setup
print_header "Setting up Django application..."

# Check if manage.py exists
if [ ! -f "manage.py" ]; then
    print_error "manage.py not found. Please ensure you're in the Django project directory"
    exit 1
fi

# Run migrations
print_status "Running database migrations..."
python manage.py migrate

# Create superuser
print_status "Creating Django superuser..."
python manage.py shell -c "
from django.contrib.auth import get_user_model;
User = get_user_model();
if not User.objects.filter(username='$SUPERUSER_USERNAME').exists():
    User.objects.create_superuser('$SUPERUSER_USERNAME', '$SUPERUSER_EMAIL', '$SUPERUSER_PASSWORD');
    print('Superuser created: $SUPERUSER_USERNAME/$SUPERUSER_PASSWORD');
else:
    print('Superuser already exists');
"

# Collect static files
print_status "Collecting static files..."
python manage.py collectstatic --noinput

# Setup periodic tasks
print_status "Setting up Celery periodic tasks..."
python manage.py shell -c "
from sync_service.tasks import setup_periodic_sync_tasks;
try:
    result = setup_periodic_sync_tasks();
    print(f'Periodic tasks setup: {result}');
except Exception as e:
    print(f'Error setting up periodic tasks: {e}');
"

# Step 10: Create service management scripts
print_header "Creating service management scripts..."

# Create start script
cat > start-services.sh << 'EOF'
#!/bin/bash
# Start all services for local development

echo "🚀 Starting Jira Sync Service (Local Development)"

# Activate virtual environment
source venv/bin/activate

# Create logs directory
mkdir -p logs

# Start Django development server
echo "Starting Django development server..."
python manage.py runserver 0.0.0.0:8000 &
DJANGO_PID=$!

# Start Celery worker
echo "Starting Celery worker..."
celery -A jira_sync worker --loglevel=info --logfile=logs/celery_worker.log &
CELERY_WORKER_PID=$!

# Start Celery beat
echo "Starting Celery beat..."
celery -A jira_sync beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler --logfile=logs/celery_beat.log &
CELERY_BEAT_PID=$!

echo "✅ All services started!"
echo ""
echo "📊 Service Information:"
echo "   • Django Server: http://localhost:8000"
echo "   • Admin Panel: http://localhost:8000/admin"
echo "   • API Docs: http://localhost:8000/api/schema/swagger-ui/"
echo ""
echo "🔐 Admin Credentials:"
echo "   • Username: admin"
echo "   • Password: admin123"
echo ""
echo "📝 Process IDs:"
echo "   • Django: $DJANGO_PID"
echo "   • Celery Worker: $CELERY_WORKER_PID"
echo "   • Celery Beat: $CELERY_BEAT_PID"
echo ""
echo "🛑 To stop all services:"
echo "   ./stop-services.sh"
echo ""
echo "📋 Monitor logs:"
echo "   • Django: Check terminal output"
echo "   • Celery Worker: tail -f logs/celery_worker.log"
echo "   • Celery Beat: tail -f logs/celery_beat.log"

# Save PIDs for stop script
echo "$DJANGO_PID" > .django.pid
echo "$CELERY_WORKER_PID" > .celery_worker.pid
echo "$CELERY_BEAT_PID" > .celery_beat.pid

# Keep script running
wait
EOF

# Create stop script
cat > stop-services.sh << 'EOF'
#!/bin/bash
# Stop all services

echo "🛑 Stopping Jira Sync Service..."

# Stop Django
if [ -f .django.pid ]; then
    DJANGO_PID=$(cat .django.pid)
    if kill -0 $DJANGO_PID 2>/dev/null; then
        kill $DJANGO_PID
        echo "Django server stopped"
    fi
    rm -f .django.pid
fi

# Stop Celery worker
if [ -f .celery_worker.pid ]; then
    CELERY_WORKER_PID=$(cat .celery_worker.pid)
    if kill -0 $CELERY_WORKER_PID 2>/dev/null; then
        kill $CELERY_WORKER_PID
        echo "Celery worker stopped"
    fi
    rm -f .celery_worker.pid
fi

# Stop Celery beat
if [ -f .celery_beat.pid ]; then
    CELERY_BEAT_PID=$(cat .celery_beat.pid)
    if kill -0 $CELERY_BEAT_PID 2>/dev/null; then
        kill $CELERY_BEAT_PID
        echo "Celery beat stopped"
    fi
    rm -f .celery_beat.pid
fi

# Kill any remaining processes
pkill -f "python.*manage.py.*runserver" || true
pkill -f "celery.*jira_sync" || true

echo "✅ All services stopped"
EOF

# Create status check script
cat > check-services.sh << 'EOF'
#!/bin/bash
# Check service status

echo "🔍 Checking Jira Sync Service Status..."

# Activate virtual environment
source venv/bin/activate

# Check Django
if curl -s -o /dev/null -w "%{http_code}" http://localhost:8000 | grep -q "200\|302"; then
    echo "✅ Django server: Running (http://localhost:8000)"
else
    echo "❌ Django server: Not responding"
fi

# Check PostgreSQL
if pg_isready -h localhost -p 5432 -U $USER &>/dev/null; then
    echo "✅ PostgreSQL: Running"
else
    echo "❌ PostgreSQL: Not running"
fi

# Check Redis
if redis-cli ping | grep -q "PONG"; then
    echo "✅ Redis: Running"
else
    echo "❌ Redis: Not running"
fi

# Check Celery processes
if pgrep -f "celery.*jira_sync.*worker" > /dev/null; then
    echo "✅ Celery Worker: Running"
else
    echo "❌ Celery Worker: Not running"
fi

if pgrep -f "celery.*jira_sync.*beat" > /dev/null; then
    echo "✅ Celery Beat: Running"
else
    echo "❌ Celery Beat: Not running"
fi

# Check sync schedules
echo ""
echo "📊 Sync Schedule Status:"
python manage.py check_schedules
EOF

# Make scripts executable
chmod +x start-services.sh stop-services.sh check-services.sh

print_status "Service management scripts created"

# Step 11: Test the setup
print_header "Testing the setup..."

# Test database connection
print_status "Testing database connection..."
python manage.py shell -c "
from django.db import connection;
cursor = connection.cursor();
cursor.execute('SELECT 1');
print('Database connection: OK');
"

# Test Redis connection
print_status "Testing Redis connection..."
python manage.py shell -c "
import redis;
r = redis.Redis(host='127.0.0.1', port=6379, db=0);
r.ping();
print('Redis connection: OK');
"

# Test Django
print_status "Testing Django setup..."
python manage.py check

print_status "All tests passed!"

# Step 12: Display completion information
print_header "Setup completed successfully!"

echo ""
echo "🎉 Jira Sync Service is ready for local development!"
echo ""
echo "📊 Service Information:"
echo "   • Database: PostgreSQL ($DB_NAME)"
echo "   • Cache: Redis"
echo "   • Python: $(python --version)"
echo "   • Django: $(python -c 'import django; print(django.get_version())')"
echo ""
echo "🔐 Database Credentials:"
echo "   • Database: $DB_NAME"
echo "   • Username: $DB_USER"
echo "   • Password: $DB_PASSWORD"
echo ""
echo "🔐 Django Admin Credentials:"
echo "   • Username: $SUPERUSER_USERNAME"
echo "   • Password: $SUPERUSER_PASSWORD"
echo ""
echo "🚀 Quick Start Commands:"
echo "   • Start all services: ./start-services.sh"
echo "   • Stop all services: ./stop-services.sh"
echo "   • Check status: ./check-services.sh"
echo "   • Django only: python manage.py runserver"
echo ""
echo "📝 Manual Commands:"
echo "   • Activate venv: source venv/bin/activate"
echo "   • Run migrations: python manage.py migrate"
echo "   • Create superuser: python manage.py createsuperuser"
echo "   • Collect static: python manage.py collectstatic"
echo "   • Start Celery worker: celery -A jira_sync worker --loglevel=info"
echo "   • Start Celery beat: celery -A jira_sync beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler"
echo ""
echo "🔧 Service URLs (when running):"
echo "   • Web Application: http://localhost:8000"
echo "   • Admin Panel: http://localhost:8000/admin"
echo "   • API Documentation: http://localhost:8000/api/schema/swagger-ui/"
echo ""
echo "📁 Important Files:"
echo "   • Environment: .env"
echo "   • Logs: logs/"
echo "   • Virtual Environment: venv/"
echo ""
echo "📝 Next Steps:"
echo "   1. Run './start-services.sh' to start all services"
echo "   2. Visit http://localhost:8000/admin"
echo "   3. Login with admin/$SUPERUSER_PASSWORD"
echo "   4. Configure your Jira instances"
echo "   5. Set up project mappings and sync schedules"
echo ""
echo "🔍 Troubleshooting:"
echo "   • Check service status: ./check-services.sh"
echo "   • View Django logs: Check terminal output"
echo "   • View Celery logs: tail -f logs/celery_*.log"
echo "   • Restart services: ./stop-services.sh && ./start-services.sh"
echo ""

print_status "Local development setup completed successfully! 🚀"
print_warning "Remember to activate the virtual environment: source venv/bin/activate"
