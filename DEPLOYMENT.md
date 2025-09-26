# Jira Sync Service - Deployment Guide

This guide provides two deployment options for the Jira Sync Service on Ubuntu systems.

## 🐳 Option 1: Docker Deployment (Recommended)

### Prerequisites
- Ubuntu 18.04+ or compatible Linux distribution
- Internet connection for downloading packages

### Quick Start
```bash
# Clone the repository
git clone <your-repo-url>
cd last-jira-sync

# Run the Docker deployment script
./deploy-docker.sh
```

### What the Docker script does:
1. **Installs Docker & Docker Compose** (if not present)
2. **Creates Dockerfile** (if not present)
3. **Sets up environment** (.env file)
4. **Builds and starts services**:
   - PostgreSQL database
   - Redis cache
   - Django web application
   - Celery worker
   - Celery beat scheduler
5. **Runs initial setup**:
   - Database migrations
   - Creates superuser (admin/admin123)
   - Collects static files
   - Sets up periodic tasks

### Docker Services
- **Web**: Django app on http://localhost:8000
- **Database**: PostgreSQL on port 5432
- **Redis**: Redis on port 6379
- **Celery Worker**: Background task processing
- **Celery Beat**: Scheduled task management

### Docker Management Commands
```bash
# View all services status
docker-compose ps

# View logs
docker-compose logs -f
docker-compose logs -f web
docker-compose logs -f celery

# Stop all services
docker-compose down

# Restart services
docker-compose restart

# Rebuild and restart
docker-compose down
docker-compose build --no-cache
docker-compose up -d

# Execute commands in containers
docker-compose exec web python manage.py shell
docker-compose exec web python manage.py migrate
docker-compose exec db psql -U postgres -d jira_sync
```

---

## 🖥️ Option 2: Local Development Setup

### Prerequisites
- Ubuntu 18.04+ or compatible Linux distribution
- Internet connection for downloading packages
- Sudo access for installing system packages

### Quick Start
```bash
# Clone the repository
git clone <your-repo-url>
cd last-jira-sync

# Run the local setup script
./setup-local.sh
```

### What the Local script does:
1. **Updates system packages**
2. **Installs system dependencies**:
   - Python 3.12
   - PostgreSQL
   - Redis
   - Build tools
3. **Sets up PostgreSQL**:
   - Creates database: `jira_sync`
   - Creates user: `jira_sync_user`
   - Sets password: `jira_sync_password`
4. **Sets up Python environment**:
   - Creates virtual environment
   - Installs Python dependencies
5. **Configures Django**:
   - Runs migrations
   - Creates superuser (admin/admin123)
   - Collects static files
   - Sets up periodic tasks
6. **Creates management scripts**:
   - `start-services.sh`
   - `stop-services.sh`
   - `check-services.sh`

### Local Management Commands
```bash
# Start all services
./start-services.sh

# Stop all services
./stop-services.sh

# Check service status
./check-services.sh

# Manual commands (with venv activated)
source venv/bin/activate
python manage.py runserver
python manage.py shell
python manage.py migrate
celery -A jira_sync worker --loglevel=info
celery -A jira_sync beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler
```

---

## 🔐 Default Credentials

### Django Admin
- **URL**: http://localhost:8000/admin
- **Username**: `admin`
- **Password**: `admin123`

### Database (Local Setup)
- **Database**: `jira_sync`
- **Username**: `jira_sync_user`
- **Password**: `jira_sync_password`
- **Host**: `localhost`
- **Port**: `5432`

---

## 📊 Service URLs

- **Web Application**: http://localhost:8000
- **Admin Panel**: http://localhost:8000/admin
- **API Documentation**: http://localhost:8000/api/schema/swagger-ui/
- **API Schema**: http://localhost:8000/api/schema/

---

## 🔧 Configuration

### Environment Variables
Both deployment methods create a `.env` file with default values. You can modify:

```bash
# Django settings
DEBUG=True
SECRET_KEY=your-secret-key
ALLOWED_HOSTS=localhost,127.0.0.1

# Database
DATABASE_URL=postgresql://user:password@host:port/database

# Redis
REDIS_URL=redis://host:port/db

# Email (optional)
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
```

### Jira Configuration
1. **Login to Admin Panel**: http://localhost:8000/admin
2. **Add Jira Instances**: Configure your Jira servers
3. **Create Projects**: Define source and destination projects
4. **Set up Project Mappings**: Map projects between Jira instances
5. **Configure Status Mappings**: Map status transitions
6. **Create Sync Schedules**: Set up automatic synchronization

---

## 🔍 Troubleshooting

### Docker Issues
```bash
# Check container logs
docker-compose logs [service_name]

# Restart specific service
docker-compose restart [service_name]

# Rebuild containers
docker-compose down
docker-compose build --no-cache
docker-compose up -d

# Check container status
docker-compose ps

# Access container shell
docker-compose exec web bash
```

### Local Development Issues
```bash
# Check service status
./check-services.sh

# Check individual services
sudo systemctl status postgresql
sudo systemctl status redis-server
ps aux | grep celery
ps aux | grep python

# Restart services
sudo systemctl restart postgresql
sudo systemctl restart redis-server
./stop-services.sh && ./start-services.sh

# Check logs
tail -f logs/celery_worker.log
tail -f logs/celery_beat.log
```

### Common Issues

#### Database Connection Error
```bash
# Docker
docker-compose exec db pg_isready -U postgres

# Local
pg_isready -h localhost -p 5432 -U jira_sync_user
```

#### Redis Connection Error
```bash
# Docker
docker-compose exec redis redis-cli ping

# Local
redis-cli ping
```

#### Celery Not Working
```bash
# Check if Redis is accessible
redis-cli ping

# Check Celery processes
ps aux | grep celery

# Restart Celery
pkill -f celery
# Then restart using your preferred method
```

#### Permission Issues (Local)
```bash
# Ensure user is in docker group (if using Docker)
sudo usermod -aG docker $USER
# Log out and log back in

# Fix PostgreSQL permissions
sudo -u postgres psql -c "ALTER USER jira_sync_user CREATEDB;"
```

---

## 🚀 Production Considerations

### Security
1. **Change default passwords**
2. **Set strong SECRET_KEY**
3. **Configure ALLOWED_HOSTS**
4. **Use environment-specific .env files**
5. **Enable HTTPS**
6. **Configure firewall rules**

### Performance
1. **Use production database settings**
2. **Configure Redis persistence**
3. **Set up proper logging**
4. **Monitor resource usage**
5. **Scale Celery workers as needed**

### Monitoring
1. **Set up health checks**
2. **Monitor Celery queues**
3. **Track sync performance**
4. **Set up alerting**

---

## 📝 Next Steps

1. **Start the application** using your preferred method
2. **Access the admin panel** at http://localhost:8000/admin
3. **Configure Jira instances** with your server details
4. **Set up project mappings** between source and destination
5. **Create sync schedules** for automatic synchronization
6. **Test manual sync** to verify configuration
7. **Monitor scheduled sync** execution

---

## 🆘 Support

If you encounter issues:

1. **Check the logs** for error messages
2. **Verify service status** using provided commands
3. **Review configuration** in .env file
4. **Test individual components** (database, Redis, Celery)
5. **Restart services** if needed

For additional help, check the application logs and ensure all prerequisites are met.
