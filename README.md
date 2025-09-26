# Jira Sync Service

A comprehensive Django-based service for synchronizing issues and comments between multiple Jira instances. The service supports real-time webhook-based synchronization and scheduled polling with robust deduplication and error handling.

## 🚀 Features

- **Issue Synchronization**: Automatically create destination issues when source issues are created
- **Comment Sync**: Bidirectional comment synchronization with loop prevention
- **Status Mapping**: Configure and sync status transitions between instances
- **Webhook Support**: Real-time sync via Jira webhooks
- **Scheduled Sync**: Configurable polling intervals (1-1440 minutes)
- **Manual Sync**: On-demand synchronization via admin or API
- **Deduplication**: Robust prevention of sync loops and duplicates
- **REST API**: Full API with Swagger/OpenAPI documentation
- **Admin Interface**: Comprehensive Django admin for configuration
- **Monitoring**: Detailed sync logs and audit trails

## 📋 Requirements

- Python 3.11+
- PostgreSQL 12+
- Redis 6+
- Docker & Docker Compose (for local development)

## 🛠️ Quick Start with Docker

1. **Clone the repository**:
   ```bash
   git clone <repository-url>
   cd jira-sync-service
   ```

2. **Copy environment variables**:
   ```bash
   cp .env.example .env
   ```

3. **Start all services**:
   ```bash
   docker-compose up -d
   ```

4. **Create a superuser**:
   ```bash
   docker-compose exec web python manage.py createsuperuser
   ```

5. **Access the application**:
   - Web Interface: http://localhost:8000
   - Django Admin: http://localhost:8000/admin/
   - API Documentation: http://localhost:8000/swagger/

## 🔧 Manual Installation

### Prerequisites

1. **Install Python dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Set up PostgreSQL database**:
   ```bash
   createdb jira_sync
   ```

3. **Set up Redis**:
   ```bash
   # On macOS with Homebrew
   brew install redis
   brew services start redis
   
   # On Ubuntu
   sudo apt-get install redis-server
   sudo systemctl start redis
   ```

### Configuration

1. **Environment Variables**:
   ```bash
   cp .env.example .env
   # Edit .env with your database and Redis URLs
   ```

2. **Database Migration**:
   ```bash
   python manage.py migrate
   ```

3. **Create Superuser**:
   ```bash
   python manage.py createsuperuser
   ```

4. **Collect Static Files**:
   ```bash
   python manage.py collectstatic
   ```

### Running the Application

1. **Start Django Development Server**:
   ```bash
   python manage.py runserver
   ```

2. **Start Celery Worker** (in another terminal):
   ```bash
   celery -A jira_sync worker --loglevel=info
   ```

3. **Start Celery Beat Scheduler** (in another terminal):
   ```bash
   celery -A jira_sync beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler
   ```

## 📖 Configuration Guide

### 1. Add Jira Instances

1. Go to Django Admin → Jira Instances
2. Add your source and destination Jira instances:
   - **Name**: Friendly name (e.g., "Production Jira")
   - **Base URL**: Full URL (e.g., "https://company.atlassian.net")
   - **Auth Method**: Choose "API Token" (recommended) or "Basic Auth"
   - **Username**: Your email address
   - **Credentials**: API token or password (encrypted when saved)
   - **Webhook Secret**: Optional shared secret for webhook validation

### 2. Create Projects

1. Go to Django Admin → Projects
2. Add projects for each Jira instance you want to sync
3. Use the exact project key from Jira (e.g., "PROJ", "DEV", "SUPPORT")

### 3. Set Up Project Mappings

1. Go to Django Admin → Project Mappings
2. Create mappings between source and destination projects:
   - **Name**: Descriptive name for the mapping
   - **Destination Project**: Where issues will be created
   - **Source Projects**: Select one or more source projects
   - **Sync Comments**: Enable/disable comment synchronization
   - **Sync Status**: Enable/disable status synchronization

### 4. Configure Status Mappings

1. Go to Django Admin → Status Mappings
2. Map status values between source and destination:
   - Example: "To Do" → "Open", "In Progress" → "In Progress", "Done" → "Resolved"

### 5. Set Up Sync Schedules

1. Go to Django Admin → Sync Schedules
2. Configure automatic sync intervals:
   - **Interval Minutes**: 1-1440 minutes
   - **Is Enabled**: Enable/disable the schedule

### 6. Configure Jira Webhooks

#### For Issue Creation:
1. In Jira, go to Settings → System → Webhooks
2. Create a new webhook:
   - **URL**: `https://your-domain.com/webhooks/jira/issue-created/`
   - **Events**: Select "Issue Created" (`jira:issue_created`)
   - **JQL Filter**: Optional filter for specific projects

#### For Comments:
1. Create another webhook:
   - **URL**: `https://your-domain.com/webhooks/jira/comment-created/`
   - **Events**: Select "Comment Created" (`comment_created`)

#### Security Headers:
If you configured a webhook secret, add it as a header:
- **Header**: `X-Hub-Signature-256`
- **Value**: Will be automatically generated by Jira

## 🔄 Sync Behavior

### Issue Creation Flow

1. **Webhook Trigger**: Jira sends webhook when issue is created in source project
2. **Issue Creation**: Service creates corresponding issue in destination project(s)
3. **Summary Format**: `{source_key} {source_summary}` (e.g., "SRC-123 Fix login bug")
4. **Description**: Original description + link to source issue
5. **Issue Pair**: Service creates IssuePair record for tracking

### Comment Synchronization

1. **Bidirectional**: Comments sync from source to destination and vice versa
2. **Prefix Format**: `sync from {ISSUE-KEY}: {original comment}`
3. **Deduplication**: 
   - Comments starting with "sync from" are ignored
   - Remote comment IDs are tracked to prevent re-sync
4. **Real-time**: Via webhooks or scheduled polling

### Status Synchronization

1. **Mapping-Based**: Uses configured status mappings
2. **Transition API**: Uses Jira's transition endpoints
3. **Bidirectional**: Status changes sync both ways
4. **Validation**: Only valid transitions are executed

## 🔧 API Usage

### Authentication
The API currently uses Django's session authentication. For production, consider adding token-based authentication.

### Key Endpoints

#### Preview Jira Issue
```bash
curl "http://localhost:8000/api/jira/preview/?domain=https://company.atlassian.net&issue_key=PROJ-123"
```

#### Manual Sync - Project Mapping
```bash
curl -X POST http://localhost:8000/api/sync/manual/ \
  -H "Content-Type: application/json" \
  -d '{"sync_type": "mapping", "mapping_id": 1}'
```

#### Manual Sync - Issue Pair
```bash
curl -X POST http://localhost:8000/api/sync/manual/ \
  -H "Content-Type: application/json" \
  -d '{"sync_type": "issue_pair", "issue_pair_id": 1}'
```

#### List Project Mappings
```bash
curl http://localhost:8000/api/mappings/
```

#### View Sync Logs
```bash
curl "http://localhost:8000/api/sync-logs/?success=false"
```

### Swagger Documentation

Visit `http://localhost:8000/swagger/` for interactive API documentation with "Try it out" functionality.

## 🧪 Testing

### Run Unit Tests
```bash
python manage.py test
```

### Run Specific Test Module
```bash
python manage.py test sync_service.tests.test_sync_service
```

### Test Coverage
```bash
pip install coverage
coverage run --source='.' manage.py test
coverage report
coverage html  # Generates HTML report
```

### Test Jira Connections
```bash
# Via Django shell
python manage.py shell
>>> from sync_service.tasks import test_jira_connections
>>> test_jira_connections.delay()
```

## 📊 Monitoring and Troubleshooting

### Sync Logs

All sync operations are logged in the `SyncLog` model:
- View in Django Admin → Sync Logs
- Filter by operation type, success/failure, date
- Search by issue keys or error messages

### Celery Monitoring

Monitor Celery tasks:
```bash
# View active tasks
celery -A jira_sync inspect active

# View scheduled tasks
celery -A jira_sync inspect scheduled

# View worker stats
celery -A jira_sync inspect stats
```

### Common Issues

1. **Webhook Not Triggering**:
   - Check webhook URL is accessible from Jira
   - Verify webhook secret configuration
   - Check Django logs for webhook errors

2. **Sync Failures**:
   - Check Jira credentials and permissions
   - Verify project keys and status mappings
   - Review sync logs for detailed error messages

3. **Comment Loops**:
   - Ensure comment deduplication is working
   - Check for correct "sync from" prefix detection
   - Verify SyncedCommentRecord creation

4. **Status Transition Failures**:
   - Check available transitions in Jira
   - Verify status mapping configuration
   - Ensure user has permission to transition issues

### Debugging

Enable debug logging:
```python
# In settings.py
LOGGING['loggers']['sync_service']['level'] = 'DEBUG'
```

## 🚀 Production Deployment

### Environment Variables

Set these for production:
```bash
DEBUG=False
SECRET_KEY=your-secure-secret-key
ALLOWED_HOSTS=your-domain.com
DATABASE_URL=postgresql://user:pass@host:5432/dbname
REDIS_URL=redis://host:6379/0
```

### Security Considerations

1. **HTTPS**: Always use HTTPS in production
2. **Secrets**: Store credentials securely (encrypted fields)
3. **Webhooks**: Use webhook secrets for validation
4. **Database**: Use strong database passwords
5. **Redis**: Secure Redis instance with authentication

### Scaling

1. **Multiple Workers**: Run multiple Celery workers
2. **Load Balancer**: Use load balancer for web instances
3. **Database**: Use managed PostgreSQL service
4. **Redis**: Use managed Redis service
5. **Monitoring**: Set up application monitoring

### Docker Production

Use a production-ready Docker setup:
```bash
# Build production image
docker build -t jira-sync:prod .

# Run with production settings
docker run -d \
  -e DEBUG=False \
  -e SECRET_KEY=your-secret \
  -e DATABASE_URL=postgresql://... \
  jira-sync:prod
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests for new functionality
5. Run the test suite
6. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

For support and questions:
1. Check the troubleshooting section above
2. Review sync logs in Django admin
3. Check Celery worker logs
4. Create an issue in the repository

## 📚 Additional Resources

- [Django Documentation](https://docs.djangoproject.com/)
- [Celery Documentation](https://docs.celeryproject.org/)
- [Jira REST API Documentation](https://developer.atlassian.com/server/jira/platform/rest-apis/)
- [Django REST Framework](https://www.django-rest-framework.org/)
