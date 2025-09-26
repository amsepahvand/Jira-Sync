# Deployment Guide

This guide covers deploying the Jira Sync Service to production environments.

## 🏗️ Architecture Overview

The Jira Sync Service consists of several components:

- **Django Web Application**: Handles HTTP requests, admin interface, and API
- **Celery Workers**: Process background sync tasks
- **Celery Beat**: Schedules periodic sync tasks
- **PostgreSQL Database**: Stores configuration and sync logs
- **Redis**: Message broker for Celery tasks

## 🚀 Production Deployment Options

### Option 1: Docker Compose (Recommended for Small-Medium Scale)

#### Prerequisites
- Docker and Docker Compose installed
- Domain name with SSL certificate
- Reverse proxy (nginx) for HTTPS termination

#### 1. Prepare Environment

```bash
# Clone repository
git clone <repository-url>
cd jira-sync-service

# Create production environment file
cp .env.example .env.prod
```

#### 2. Configure Production Environment

Edit `.env.prod`:
```bash
# Security
DEBUG=False
SECRET_KEY=your-very-secure-secret-key-here
ALLOWED_HOSTS=your-domain.com,www.your-domain.com

# Database (use managed PostgreSQL in production)
DATABASE_URL=postgresql://user:password@db-host:5432/jira_sync

# Redis (use managed Redis in production)
REDIS_URL=redis://redis-host:6379/0

# HTTPS Settings
SECURE_SSL_REDIRECT=True
SECURE_HSTS_SECONDS=31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS=True
SECURE_HSTS_PRELOAD=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True

# Email for error notifications
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@company.com
EMAIL_HOST_PASSWORD=your-app-password
```

#### 3. Production Docker Compose

Create `docker-compose.prod.yml`:
```yaml
version: '3.8'

services:
  web:
    build: .
    ports:
      - "8000:8000"
    env_file:
      - .env.prod
    volumes:
      - static_volume:/app/staticfiles
      - media_volume:/app/media
    depends_on:
      - db
      - redis
    restart: unless-stopped
    command: gunicorn --bind 0.0.0.0:8000 --workers 3 jira_sync.wsgi:application

  celery:
    build: .
    env_file:
      - .env.prod
    depends_on:
      - db
      - redis
    restart: unless-stopped
    command: celery -A jira_sync worker --loglevel=info --concurrency=2

  celery-beat:
    build: .
    env_file:
      - .env.prod
    depends_on:
      - db
      - redis
    restart: unless-stopped
    command: celery -A jira_sync beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler

  db:
    image: postgres:15
    environment:
      POSTGRES_DB: jira_sync
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: your-secure-db-password
    volumes:
      - postgres_data:/var/lib/postgresql/data
    restart: unless-stopped

  redis:
    image: redis:7-alpine
    restart: unless-stopped

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf
      - static_volume:/app/staticfiles
      - ./ssl:/etc/nginx/ssl
    depends_on:
      - web
    restart: unless-stopped

volumes:
  postgres_data:
  static_volume:
  media_volume:
```

#### 4. Nginx Configuration

Create `nginx.conf`:
```nginx
events {
    worker_connections 1024;
}

http {
    upstream django {
        server web:8000;
    }

    server {
        listen 80;
        server_name your-domain.com www.your-domain.com;
        return 301 https://$server_name$request_uri;
    }

    server {
        listen 443 ssl http2;
        server_name your-domain.com www.your-domain.com;

        ssl_certificate /etc/nginx/ssl/cert.pem;
        ssl_certificate_key /etc/nginx/ssl/key.pem;

        client_max_body_size 50M;

        location / {
            proxy_pass http://django;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
        }

        location /static/ {
            alias /app/staticfiles/;
            expires 30d;
            add_header Cache-Control "public, immutable";
        }
    }
}
```

#### 5. Deploy

```bash
# Build and start services
docker-compose -f docker-compose.prod.yml up -d --build

# Run migrations
docker-compose -f docker-compose.prod.yml exec web python manage.py migrate

# Create superuser
docker-compose -f docker-compose.prod.yml exec web python manage.py createsuperuser

# Collect static files
docker-compose -f docker-compose.prod.yml exec web python manage.py collectstatic --noinput
```

### Option 2: Kubernetes Deployment

#### Prerequisites
- Kubernetes cluster
- kubectl configured
- Helm (optional)

#### 1. Create Namespace

```yaml
# namespace.yaml
apiVersion: v1
kind: Namespace
metadata:
  name: jira-sync
```

#### 2. ConfigMap and Secrets

```yaml
# configmap.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: jira-sync-config
  namespace: jira-sync
data:
  DEBUG: "False"
  ALLOWED_HOSTS: "your-domain.com,www.your-domain.com"
  DATABASE_HOST: "postgres-service"
  DATABASE_PORT: "5432"
  REDIS_URL: "redis://redis-service:6379/0"

---
apiVersion: v1
kind: Secret
metadata:
  name: jira-sync-secrets
  namespace: jira-sync
type: Opaque
stringData:
  SECRET_KEY: "your-very-secure-secret-key"
  DATABASE_URL: "postgresql://user:password@postgres-service:5432/jira_sync"
```

#### 3. PostgreSQL Deployment

```yaml
# postgres.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: postgres
  namespace: jira-sync
spec:
  replicas: 1
  selector:
    matchLabels:
      app: postgres
  template:
    metadata:
      labels:
        app: postgres
    spec:
      containers:
      - name: postgres
        image: postgres:15
        env:
        - name: POSTGRES_DB
          value: jira_sync
        - name: POSTGRES_USER
          value: postgres
        - name: POSTGRES_PASSWORD
          value: your-secure-password
        ports:
        - containerPort: 5432
        volumeMounts:
        - name: postgres-storage
          mountPath: /var/lib/postgresql/data
      volumes:
      - name: postgres-storage
        persistentVolumeClaim:
          claimName: postgres-pvc

---
apiVersion: v1
kind: Service
metadata:
  name: postgres-service
  namespace: jira-sync
spec:
  selector:
    app: postgres
  ports:
  - port: 5432
    targetPort: 5432
```

#### 4. Redis Deployment

```yaml
# redis.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: redis
  namespace: jira-sync
spec:
  replicas: 1
  selector:
    matchLabels:
      app: redis
  template:
    metadata:
      labels:
        app: redis
    spec:
      containers:
      - name: redis
        image: redis:7-alpine
        ports:
        - containerPort: 6379

---
apiVersion: v1
kind: Service
metadata:
  name: redis-service
  namespace: jira-sync
spec:
  selector:
    app: redis
  ports:
  - port: 6379
    targetPort: 6379
```

#### 5. Django Web Deployment

```yaml
# web.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: jira-sync-web
  namespace: jira-sync
spec:
  replicas: 3
  selector:
    matchLabels:
      app: jira-sync-web
  template:
    metadata:
      labels:
        app: jira-sync-web
    spec:
      containers:
      - name: web
        image: your-registry/jira-sync:latest
        ports:
        - containerPort: 8000
        envFrom:
        - configMapRef:
            name: jira-sync-config
        - secretRef:
            name: jira-sync-secrets
        command: ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "3", "jira_sync.wsgi:application"]

---
apiVersion: v1
kind: Service
metadata:
  name: jira-sync-web-service
  namespace: jira-sync
spec:
  selector:
    app: jira-sync-web
  ports:
  - port: 8000
    targetPort: 8000
```

#### 6. Celery Workers

```yaml
# celery.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: jira-sync-celery
  namespace: jira-sync
spec:
  replicas: 2
  selector:
    matchLabels:
      app: jira-sync-celery
  template:
    metadata:
      labels:
        app: jira-sync-celery
    spec:
      containers:
      - name: celery
        image: your-registry/jira-sync:latest
        envFrom:
        - configMapRef:
            name: jira-sync-config
        - secretRef:
            name: jira-sync-secrets
        command: ["celery", "-A", "jira_sync", "worker", "--loglevel=info", "--concurrency=2"]

---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: jira-sync-celery-beat
  namespace: jira-sync
spec:
  replicas: 1
  selector:
    matchLabels:
      app: jira-sync-celery-beat
  template:
    metadata:
      labels:
        app: jira-sync-celery-beat
    spec:
      containers:
      - name: celery-beat
        image: your-registry/jira-sync:latest
        envFrom:
        - configMapRef:
            name: jira-sync-config
        - secretRef:
            name: jira-sync-secrets
        command: ["celery", "-A", "jira_sync", "beat", "--loglevel=info", "--scheduler", "django_celery_beat.schedulers:DatabaseScheduler"]
```

#### 7. Ingress

```yaml
# ingress.yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: jira-sync-ingress
  namespace: jira-sync
  annotations:
    kubernetes.io/ingress.class: nginx
    cert-manager.io/cluster-issuer: letsencrypt-prod
spec:
  tls:
  - hosts:
    - your-domain.com
    secretName: jira-sync-tls
  rules:
  - host: your-domain.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: jira-sync-web-service
            port:
              number: 8000
```

### Option 3: Cloud Platform Deployment

#### AWS ECS with Fargate

1. **Create ECS Cluster**
2. **Set up RDS PostgreSQL**
3. **Set up ElastiCache Redis**
4. **Create Task Definitions** for web, celery, and celery-beat
5. **Set up Application Load Balancer**
6. **Configure Auto Scaling**

#### Google Cloud Run

1. **Build and push Docker image to GCR**
2. **Set up Cloud SQL PostgreSQL**
3. **Set up Memorystore Redis**
4. **Deploy to Cloud Run**
5. **Set up Cloud Scheduler** for Celery Beat functionality

#### Azure Container Instances

1. **Create Container Registry**
2. **Set up Azure Database for PostgreSQL**
3. **Set up Azure Cache for Redis**
4. **Deploy Container Groups**
5. **Set up Azure Logic Apps** for scheduling

## 🔧 Production Configuration

### Database Optimization

```python
# In settings.py for production
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': 'jira_sync',
        'USER': 'jira_sync_user',
        'PASSWORD': 'secure_password',
        'HOST': 'your-db-host',
        'PORT': '5432',
        'OPTIONS': {
            'MAX_CONNS': 20,
            'conn_max_age': 600,
        },
    }
}
```

### Celery Configuration

```python
# Production Celery settings
CELERY_WORKER_CONCURRENCY = 4
CELERY_WORKER_MAX_TASKS_PER_CHILD = 1000
CELERY_TASK_SOFT_TIME_LIMIT = 300
CELERY_TASK_TIME_LIMIT = 600
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
```

### Logging Configuration

```python
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'file': {
            'level': 'INFO',
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': '/var/log/jira-sync/django.log',
            'maxBytes': 1024*1024*10,  # 10MB
            'backupCount': 5,
            'formatter': 'verbose',
        },
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['file', 'console'],
        'level': 'INFO',
    },
}
```

## 📊 Monitoring and Alerting

### Health Checks

Create health check endpoints:

```python
# In views.py
from django.http import JsonResponse
from django.db import connections
from django.core.cache import cache

def health_check(request):
    """Health check endpoint for load balancers."""
    try:
        # Check database
        db_conn = connections['default']
        db_conn.cursor()
        
        # Check Redis
        cache.set('health_check', 'ok', 30)
        cache.get('health_check')
        
        return JsonResponse({'status': 'healthy'})
    except Exception as e:
        return JsonResponse({'status': 'unhealthy', 'error': str(e)}, status=503)
```

### Prometheus Metrics

Add Django Prometheus integration:

```bash
pip install django-prometheus
```

```python
# In settings.py
INSTALLED_APPS = [
    'django_prometheus',
    # ... other apps
]

MIDDLEWARE = [
    'django_prometheus.middleware.PrometheusBeforeMiddleware',
    # ... other middleware
    'django_prometheus.middleware.PrometheusAfterMiddleware',
]
```

### Log Aggregation

Use structured logging with tools like:
- **ELK Stack** (Elasticsearch, Logstash, Kibana)
- **Fluentd** with cloud logging services
- **Grafana Loki** for log aggregation

## 🔒 Security Hardening

### Environment Security

1. **Use secrets management** (AWS Secrets Manager, Azure Key Vault, etc.)
2. **Enable database SSL**
3. **Use Redis AUTH**
4. **Implement network security groups**
5. **Regular security updates**

### Application Security

```python
# Additional security settings
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'

# CSRF protection
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = 'Strict'

# Session security
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Strict'
SESSION_COOKIE_AGE = 3600  # 1 hour
```

## 🚨 Backup and Recovery

### Database Backups

```bash
# Automated PostgreSQL backup
#!/bin/bash
BACKUP_DIR="/backups"
DATE=$(date +%Y%m%d_%H%M%S)
pg_dump -h $DB_HOST -U $DB_USER $DB_NAME | gzip > $BACKUP_DIR/jira_sync_$DATE.sql.gz

# Keep only last 7 days
find $BACKUP_DIR -name "jira_sync_*.sql.gz" -mtime +7 -delete
```

### Application State

1. **Database migrations**: Always backup before migrations
2. **Static files**: Store in cloud storage (S3, GCS, etc.)
3. **Configuration**: Version control all configuration
4. **Secrets**: Backup secrets securely

## 📈 Performance Optimization

### Database Optimization

1. **Indexes**: Add indexes for frequently queried fields
2. **Connection pooling**: Use pgbouncer for PostgreSQL
3. **Query optimization**: Use Django Debug Toolbar in development
4. **Database monitoring**: Monitor slow queries

### Caching

```python
# Redis caching configuration
CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': 'redis://redis-host:6379/1',
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
        }
    }
}

# Cache frequently accessed data
CACHE_MIDDLEWARE_ALIAS = 'default'
CACHE_MIDDLEWARE_SECONDS = 600
CACHE_MIDDLEWARE_KEY_PREFIX = 'jira_sync'
```

### Celery Optimization

1. **Worker scaling**: Scale workers based on queue length
2. **Task routing**: Route different task types to different workers
3. **Result backend**: Use Redis for result storage
4. **Monitoring**: Use Flower for Celery monitoring

## 🔄 CI/CD Pipeline

### GitHub Actions Example

```yaml
# .github/workflows/deploy.yml
name: Deploy to Production

on:
  push:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v2
    - name: Set up Python
      uses: actions/setup-python@v2
      with:
        python-version: 3.11
    - name: Install dependencies
      run: |
        pip install -r requirements.txt
    - name: Run tests
      run: |
        python manage.py test

  deploy:
    needs: test
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v2
    - name: Build and push Docker image
      run: |
        docker build -t ${{ secrets.REGISTRY }}/jira-sync:${{ github.sha }} .
        docker push ${{ secrets.REGISTRY }}/jira-sync:${{ github.sha }}
    - name: Deploy to production
      run: |
        # Your deployment commands here
```

## 📞 Production Support

### Monitoring Checklist

- [ ] Application health checks
- [ ] Database connection monitoring
- [ ] Redis connection monitoring
- [ ] Celery worker monitoring
- [ ] Disk space monitoring
- [ ] Memory usage monitoring
- [ ] Error rate monitoring
- [ ] Response time monitoring

### Alerting Setup

Configure alerts for:
- Application errors (5xx responses)
- High response times
- Database connection failures
- Celery worker failures
- Disk space low
- Memory usage high
- Failed sync operations

### Troubleshooting

Common production issues:
1. **Database connection exhaustion**: Increase connection pool size
2. **Memory leaks**: Monitor and restart workers periodically
3. **Sync failures**: Check Jira API rate limits and credentials
4. **Webhook failures**: Verify network connectivity and secrets

This deployment guide provides a comprehensive approach to running the Jira Sync Service in production environments with proper security, monitoring, and scalability considerations.
