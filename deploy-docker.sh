#!/bin/bash
# Docker Deployment Script for Jira Sync Service
# For Ubuntu/Linux systems

set -e  # Exit on any error

echo "🐳 Jira Sync Service - Docker Deployment Script"
echo "================================================"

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

# Step 1: Check system requirements
print_header "Checking system requirements..."

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    print_error "Docker is not installed. Installing Docker..."
    
    # Update package index
    sudo apt-get update
    
    # Install required packages
    sudo apt-get install -y \
        apt-transport-https \
        ca-certificates \
        curl \
        gnupg \
        lsb-release
    
    # Add Docker's official GPG key
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg
    
    # Set up stable repository
    echo \
      "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://download.docker.com/linux/ubuntu \
      $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
    
    # Install Docker Engine
    sudo apt-get update
    sudo apt-get install -y docker-ce docker-ce-cli containerd.io
    
    # Add current user to docker group
    sudo usermod -aG docker $USER
    
    print_status "Docker installed successfully"
    print_warning "Please log out and log back in for Docker group changes to take effect"
    print_warning "Then run this script again"
    exit 0
else
    print_status "Docker is already installed"
fi

# Check if Docker Compose is installed
if ! command -v docker-compose &> /dev/null; then
    print_error "Docker Compose is not installed. Installing..."
    
    # Download Docker Compose
    sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
    
    # Make it executable
    sudo chmod +x /usr/local/bin/docker-compose
    
    print_status "Docker Compose installed successfully"
else
    print_status "Docker Compose is already installed"
fi

# Check if user is in docker group
if ! groups $USER | grep &>/dev/null '\bdocker\b'; then
    print_error "User $USER is not in docker group"
    print_warning "Adding user to docker group..."
    sudo usermod -aG docker $USER
    print_warning "Please log out and log back in, then run this script again"
    exit 0
fi

# Step 2: Check if Dockerfile exists
print_header "Checking project files..."

if [ ! -f "Dockerfile" ]; then
    print_warning "Dockerfile not found. Creating Dockerfile..."
    cat > Dockerfile << 'EOF'
FROM python:3.12-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV DEBIAN_FRONTEND=noninteractive

# Set work directory
WORKDIR /app

# Install system dependencies
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-client \
        build-essential \
        libpq-dev \
        curl \
        git \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# Copy project
COPY . /app/

# Create staticfiles directory
RUN mkdir -p /app/staticfiles

# Collect static files
RUN python manage.py collectstatic --noinput || true

# Create entrypoint script
RUN echo '#!/bin/bash\n\
set -e\n\
\n\
echo "Waiting for database..."\n\
while ! pg_isready -h $DATABASE_HOST -p $DATABASE_PORT -U $DATABASE_USER; do\n\
  echo "Database is unavailable - sleeping"\n\
  sleep 1\n\
done\n\
echo "Database is up - executing command"\n\
\n\
# Run migrations\n\
python manage.py migrate\n\
\n\
# Create superuser if it does not exist\n\
python manage.py shell -c "\n\
from django.contrib.auth import get_user_model;\n\
User = get_user_model();\n\
if not User.objects.filter(username='\''admin'\'').exists():\n\
    User.objects.create_superuser('\''admin'\'', '\''admin@example.com'\'', '\''admin123'\'');\n\
    print('\''Superuser created: admin/admin123'\'');\n\
else:\n\
    print('\''Superuser already exists'\'');\n\
"\n\
\n\
# Execute the main command\n\
exec "$@"' > /app/entrypoint.sh

RUN chmod +x /app/entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
EOF
    print_status "Dockerfile created"
fi

if [ ! -f "requirements.txt" ]; then
    print_error "requirements.txt not found. Please ensure it exists in the project directory"
    exit 1
fi

if [ ! -f "docker-compose.yml" ]; then
    print_error "docker-compose.yml not found. Please ensure it exists in the project directory"
    exit 1
fi

# Step 3: Create environment file
print_header "Setting up environment..."

if [ ! -f ".env" ]; then
    print_status "Creating .env file..."
    cat > .env << EOF
# Django Configuration
DEBUG=True
SECRET_KEY=django-insecure-docker-dev-key-change-in-production
ALLOWED_HOSTS=localhost,127.0.0.1,0.0.0.0

# Database Configuration
DATABASE_URL=postgresql://postgres:postgres@db:5432/jira_sync
DATABASE_HOST=db
DATABASE_PORT=5432
DATABASE_NAME=jira_sync
DATABASE_USER=postgres
DATABASE_PASSWORD=postgres

# Redis Configuration
REDIS_URL=redis://redis:6379/0

# Email Configuration (Optional)
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend

# Superuser Configuration
DJANGO_SUPERUSER_USERNAME=admin
DJANGO_SUPERUSER_EMAIL=admin@example.com
DJANGO_SUPERUSER_PASSWORD=admin123
EOF
    print_status ".env file created with default values"
else
    print_status ".env file already exists"
fi

# Step 4: Stop any existing containers
print_header "Stopping existing containers..."
docker-compose down --remove-orphans || true

# Step 5: Build and start services
print_header "Building and starting services..."

# Pull latest images
print_status "Pulling latest images..."
docker-compose pull

# Build the application
print_status "Building application..."
docker-compose build --no-cache

# Start services
print_status "Starting services..."
docker-compose up -d

# Step 6: Wait for services to be ready
print_header "Waiting for services to be ready..."

# Wait for database
print_status "Waiting for database..."
timeout 60 bash -c 'until docker-compose exec -T db pg_isready -U postgres; do sleep 2; done' || {
    print_error "Database failed to start within 60 seconds"
    docker-compose logs db
    exit 1
}

# Wait for Redis
print_status "Waiting for Redis..."
timeout 30 bash -c 'until docker-compose exec -T redis redis-cli ping; do sleep 2; done' || {
    print_error "Redis failed to start within 30 seconds"
    docker-compose logs redis
    exit 1
}

# Wait for web service
print_status "Waiting for web service..."
sleep 10

# Step 7: Run initial setup
print_header "Running initial setup..."

# Run migrations
print_status "Running database migrations..."
docker-compose exec -T web python manage.py migrate

# Create superuser
print_status "Creating superuser..."
docker-compose exec -T web python manage.py shell -c "
from django.contrib.auth import get_user_model;
User = get_user_model();
if not User.objects.filter(username='admin').exists():
    User.objects.create_superuser('admin', 'admin@example.com', 'admin123');
    print('Superuser created: admin/admin123');
else:
    print('Superuser already exists');
"

# Collect static files
print_status "Collecting static files..."
docker-compose exec -T web python manage.py collectstatic --noinput

# Setup periodic tasks
print_status "Setting up periodic tasks..."
docker-compose exec -T web python manage.py shell -c "
from sync_service.tasks import setup_periodic_sync_tasks;
try:
    result = setup_periodic_sync_tasks();
    print(f'Periodic tasks setup: {result}');
except Exception as e:
    print(f'Error setting up periodic tasks: {e}');
"

# Step 8: Verify deployment
print_header "Verifying deployment..."

# Check if services are running
if docker-compose ps | grep -q "Up"; then
    print_status "Services are running successfully!"
else
    print_error "Some services failed to start"
    docker-compose ps
    exit 1
fi

# Test web service
if curl -s -o /dev/null -w "%{http_code}" http://localhost:8000 | grep -q "200\|302"; then
    print_status "Web service is responding"
else
    print_warning "Web service may not be fully ready yet"
fi

# Step 9: Display information
print_header "Deployment completed successfully!"

echo ""
echo "🎉 Jira Sync Service is now running in Docker!"
echo ""
echo "📊 Service URLs:"
echo "   • Web Application: http://localhost:8000"
echo "   • Admin Panel: http://localhost:8000/admin"
echo "   • API Documentation: http://localhost:8000/api/schema/swagger-ui/"
echo ""
echo "🔐 Default Credentials:"
echo "   • Username: admin"
echo "   • Password: admin123"
echo ""
echo "🐳 Docker Commands:"
echo "   • View logs: docker-compose logs -f"
echo "   • Stop services: docker-compose down"
echo "   • Restart services: docker-compose restart"
echo "   • View status: docker-compose ps"
echo ""
echo "🔧 Service Management:"
echo "   • Database: PostgreSQL on port 5432"
echo "   • Redis: Redis on port 6379"
echo "   • Web: Django on port 8000"
echo "   • Celery Worker: Background task processing"
echo "   • Celery Beat: Scheduled task management"
echo ""
echo "📝 Next Steps:"
echo "   1. Visit http://localhost:8000/admin and login with admin/admin123"
echo "   2. Configure your Jira instances"
echo "   3. Set up project mappings"
echo "   4. Create sync schedules"
echo ""
echo "🔍 Troubleshooting:"
echo "   • Check logs: docker-compose logs [service_name]"
echo "   • Restart service: docker-compose restart [service_name]"
echo "   • Rebuild: docker-compose build --no-cache [service_name]"
echo ""

# Final health check
print_status "Running final health check..."
sleep 5

echo "Service Status:"
docker-compose ps

echo ""
print_status "Deployment script completed successfully! 🚀"
