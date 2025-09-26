"""
Custom admin views for Celery management.
"""
from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render, redirect
from django.contrib import messages
from django.urls import path
from django.http import JsonResponse
from django.core.management import call_command
from django_celery_beat.models import PeriodicTask, IntervalSchedule
from sync_service.models import SyncSchedule
from io import StringIO
import sys
import subprocess
import json


@staff_member_required
def celery_management_view(request):
    """Admin view for managing Celery processes."""
    
    if request.method == 'POST':
        action = request.POST.get('action')
        
        if action == 'restart_beat':
            try:
                # Capture command output
                old_stdout = sys.stdout
                sys.stdout = captured_output = StringIO()
                
                # Call the restart command
                call_command('restart_celery_beat', '--detach')
                
                # Restore stdout and get output
                sys.stdout = old_stdout
                output = captured_output.getvalue()
                
                if "SUCCESS" in output:
                    messages.success(request, "✅ Celery Beat restarted successfully!")
                else:
                    messages.error(request, f"❌ Failed to restart Celery Beat: {output}")
                    
            except Exception as e:
                messages.error(request, f"❌ Error restarting Celery Beat: {e}")
        
        elif action == 'sync_intervals':
            try:
                # Update all schedule intervals
                updated_count = 0
                schedules = SyncSchedule.objects.filter(is_enabled=True)
                
                for schedule in schedules:
                    task_name = f"sync_mapping_{schedule.project_mapping.id}"
                    
                    try:
                        periodic_task = PeriodicTask.objects.get(name=task_name)
                        
                        if periodic_task.interval.every != schedule.interval_minutes:
                            # Create new interval
                            new_interval, created = IntervalSchedule.objects.get_or_create(
                                every=schedule.interval_minutes,
                                period=IntervalSchedule.MINUTES,
                            )
                            
                            # Update periodic task
                            periodic_task.interval = new_interval
                            periodic_task.save()
                            updated_count += 1
                            
                    except PeriodicTask.DoesNotExist:
                        # Create missing periodic task
                        from sync_service.tasks import setup_periodic_sync_tasks
                        setup_periodic_sync_tasks()
                        updated_count += 1
                
                if updated_count > 0:
                    messages.success(request, f"✅ Updated {updated_count} schedule intervals")
                else:
                    messages.info(request, "ℹ️ All schedules are already synchronized")
                    
            except Exception as e:
                messages.error(request, f"❌ Error updating intervals: {e}")
        
        return redirect('admin:celery_management')
    
    # Get current status
    context = get_celery_status()
    return render(request, 'admin/celery_management.html', context)


def get_celery_status():
    """Get current Celery and schedule status."""
    context = {
        'title': 'Celery Management',
        'schedules': [],
        'periodic_tasks': [],
        'celery_processes': [],
    }
    
    # Get schedules
    schedules = SyncSchedule.objects.all()
    for schedule in schedules:
        task_name = f"sync_mapping_{schedule.project_mapping.id}"
        
        try:
            periodic_task = PeriodicTask.objects.get(name=task_name)
            sync_status = schedule.interval_minutes == periodic_task.interval.every
        except PeriodicTask.DoesNotExist:
            periodic_task = None
            sync_status = False
        
        context['schedules'].append({
            'schedule': schedule,
            'periodic_task': periodic_task,
            'sync_status': sync_status,
        })
    
    # Get periodic tasks
    periodic_tasks = PeriodicTask.objects.filter(name__startswith='sync_mapping_')
    context['periodic_tasks'] = periodic_tasks
    
    # Check Celery processes
    try:
        # Check Celery worker
        result = subprocess.run(
            ["pgrep", "-f", "celery.*jira_sync.*worker"],
            capture_output=True,
            text=True
        )
        worker_running = result.returncode == 0
        worker_pids = result.stdout.strip().split('\n') if worker_running else []
        
        # Check Celery beat
        result = subprocess.run(
            ["pgrep", "-f", "celery.*jira_sync.*beat"],
            capture_output=True,
            text=True
        )
        beat_running = result.returncode == 0
        beat_pids = result.stdout.strip().split('\n') if beat_running else []
        
        context['celery_processes'] = {
            'worker': {
                'running': worker_running,
                'pids': [pid for pid in worker_pids if pid],
            },
            'beat': {
                'running': beat_running,
                'pids': [pid for pid in beat_pids if pid],
            }
        }
        
    except Exception as e:
        context['celery_processes'] = {
            'error': str(e)
        }
    
    return context


@staff_member_required
def celery_status_api(request):
    """API endpoint for getting Celery status."""
    context = get_celery_status()
    
    # Convert to JSON-serializable format
    data = {
        'schedules': [
            {
                'name': item['schedule'].project_mapping.name,
                'interval': item['schedule'].interval_minutes,
                'enabled': item['schedule'].is_enabled,
                'periodic_task_interval': item['periodic_task'].interval.every if item['periodic_task'] else None,
                'sync_status': item['sync_status'],
            }
            for item in context['schedules']
        ],
        'celery_processes': context['celery_processes'],
    }
    
    return JsonResponse(data)


# URL patterns for the custom admin views
celery_admin_urls = [
    path('celery-management/', celery_management_view, name='celery_management'),
    path('celery-status-api/', celery_status_api, name='celery_status_api'),
]
