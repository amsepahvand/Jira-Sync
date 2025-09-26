#!/bin/bash
# Start Celery worker and beat for sync schedules

echo "🚀 Starting Jira Sync Service Celery Workers..."

# Check if already running
if pgrep -f "celery.*jira_sync.*worker" > /dev/null; then
    echo "⚠️ Celery worker already running"
    echo "To stop existing: pkill -f 'celery.*jira_sync'"
    exit 1
fi

# Activate virtual environment
source venv/bin/activate

# Create log directory
mkdir -p logs

# Start Celery worker in background with logging
echo "Starting Celery worker..."
celery -A jira_sync worker --loglevel=info --concurrency=2 \
    --logfile=logs/celery_worker.log --detach
WORKER_STARTED=$?

# Wait a moment for worker to start
sleep 3

# Start Celery beat in background with logging
echo "Starting Celery beat scheduler..."
celery -A jira_sync beat --loglevel=info \
    --scheduler django_celery_beat.schedulers:DatabaseScheduler \
    --logfile=logs/celery_beat.log --detach
BEAT_STARTED=$?

if [ $WORKER_STARTED -eq 0 ] && [ $BEAT_STARTED -eq 0 ]; then
    echo "✅ Celery services started successfully!"
    echo ""
    echo "📋 Monitor with:"
    echo "  - Check status: python manage.py check_schedules --check-celery"
    echo "  - Worker logs: tail -f logs/celery_worker.log"
    echo "  - Beat logs: tail -f logs/celery_beat.log"
    echo ""
    echo "🛑 To stop:"
    echo "  pkill -f 'celery.*jira_sync'"
    echo ""
    echo "🔄 Sync schedules will now run automatically"
    echo "📊 Admin panel: http://127.0.0.1:8000/admin/sync_service/syncschedule/"
    echo ""
    echo "🔍 Check real-time status:"
    python manage.py check_schedules --check-celery
else
    echo "❌ Failed to start Celery services"
    exit 1
fi
