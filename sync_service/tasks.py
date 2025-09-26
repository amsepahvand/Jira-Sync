"""
Celery tasks for scheduled and manual synchronization.
"""
import logging
from datetime import timedelta
from celery import shared_task
from django.utils import timezone
from django_celery_beat.models import PeriodicTask, IntervalSchedule

from .models import ProjectMapping, SyncSchedule, IssuePair
from .services.sync_service import SyncService

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def sync_project_mapping_task(self, project_mapping_id: int):
    """
    Celery task to sync a specific project mapping.
    
    Args:
        project_mapping_id: ID of the ProjectMapping to sync
    """
    try:
        project_mapping = ProjectMapping.objects.get(
            id=project_mapping_id,
            is_active=True
        )
        
        logger.info(f"Starting sync for project mapping: {project_mapping.name}")
        
        sync_service = SyncService()
        results = sync_service.sync_project_mapping(project_mapping)
        
        # Update sync schedule timestamps
        if hasattr(project_mapping, 'sync_schedule'):
            schedule = project_mapping.sync_schedule
            schedule.update_after_run()
        
        logger.info(f"Completed sync for {project_mapping.name}: {results}")
        return results
        
    except ProjectMapping.DoesNotExist:
        logger.error(f"ProjectMapping {project_mapping_id} not found")
        raise
    
    except Exception as e:
        logger.error(f"Error in sync task for mapping {project_mapping_id}: {e}")
        # Retry with exponential backoff
        raise self.retry(exc=e, countdown=60 * (2 ** self.request.retries))


@shared_task
def sync_issue_pair_task(issue_pair_id: int):
    """
    Celery task to sync a specific issue pair.
    
    Args:
        issue_pair_id: ID of the IssuePair to sync
    """
    try:
        issue_pair = IssuePair.objects.get(
            id=issue_pair_id,
            is_active=True
        )
        
        logger.info(f"Starting sync for issue pair: {issue_pair}")
        
        sync_service = SyncService()
        
        results = {
            'comments_synced': False,
            'status_synced': False,
            'errors': []
        }
        
        # Sync comments if enabled
        if issue_pair.project_mapping.sync_comments:
            try:
                results['comments_synced'] = sync_service.sync_comments(issue_pair)
            except Exception as e:
                results['errors'].append(f"Comment sync error: {e}")
                logger.error(f"Comment sync error for {issue_pair}: {e}")
        
        # Sync status if enabled
        if issue_pair.project_mapping.sync_status:
            try:
                results['status_synced'] = sync_service.sync_status(issue_pair)
            except Exception as e:
                results['errors'].append(f"Status sync error: {e}")
                logger.error(f"Status sync error for {issue_pair}: {e}")
        
        logger.info(f"Completed sync for {issue_pair}: {results}")
        return results
        
    except IssuePair.DoesNotExist:
        logger.error(f"IssuePair {issue_pair_id} not found")
        raise
    
    except Exception as e:
        logger.error(f"Error in issue pair sync task {issue_pair_id}: {e}")
        raise


@shared_task
def setup_periodic_sync_tasks():
    """
    Set up periodic tasks for all active sync schedules.
    This task should be run when schedules are created or updated.
    """
    try:
        # Get all active sync schedules
        schedules = SyncSchedule.objects.filter(is_enabled=True)
        
        for schedule in schedules:
            task_name = f"sync_mapping_{schedule.project_mapping.id}"
            
            # Create or get interval schedule
            interval, interval_created = IntervalSchedule.objects.get_or_create(
                every=schedule.interval_minutes,
                period=IntervalSchedule.MINUTES,
            )
            
            # Create or update periodic task
            periodic_task, task_created = PeriodicTask.objects.get_or_create(
                name=task_name,
                defaults={
                    'task': 'sync_service.tasks.sync_project_mapping_task',
                    'interval': interval,
                    'args': [schedule.project_mapping.id],
                    'enabled': True,
                }
            )
            
            if not task_created:
                # Check if interval has changed
                if periodic_task.interval.every != schedule.interval_minutes:
                    logger.info(f"Interval changed for {schedule.project_mapping.name}: {periodic_task.interval.every}min → {schedule.interval_minutes}min")
                    
                    # Update the task with new interval
                    periodic_task.interval = interval
                    periodic_task.enabled = True
                    periodic_task.save()
                    
                    # Force Celery Beat to reload the schedule
                    # This is important to make the change take effect immediately
                    logger.info(f"Updated periodic task interval for {schedule.project_mapping.name}")
                else:
                    # Just ensure it's enabled
                    if not periodic_task.enabled:
                        periodic_task.enabled = True
                        periodic_task.save()
            
            logger.info(f"{'Created' if task_created else 'Updated'} periodic task for {schedule.project_mapping.name} (interval: {schedule.interval_minutes}min)")
        
        # Disable tasks for inactive schedules
        inactive_schedules = SyncSchedule.objects.filter(is_enabled=False)
        for schedule in inactive_schedules:
            task_name = f"sync_mapping_{schedule.project_mapping.id}"
            try:
                periodic_task = PeriodicTask.objects.get(name=task_name)
                periodic_task.enabled = False
                periodic_task.save()
                logger.info(f"Disabled periodic task for {schedule.project_mapping.name}")
            except PeriodicTask.DoesNotExist:
                pass
        
        # Also set up daily auto-archive task
        setup_auto_archive_task()
        
        return f"Set up {schedules.count()} periodic sync tasks and auto-archive task"
        
    except Exception as e:
        logger.error(f"Error setting up periodic tasks: {e}")
        raise


@shared_task
def cleanup_old_sync_logs():
    """
    Clean up old sync logs to prevent database bloat.
    Keeps logs for the last 30 days.
    """
    try:
        from .models import SyncLog
        
        cutoff_date = timezone.now() - timedelta(days=30)
        deleted_count, _ = SyncLog.objects.filter(created_at__lt=cutoff_date).delete()
        
        logger.info(f"Cleaned up {deleted_count} old sync logs")
        return f"Deleted {deleted_count} old sync logs"
        
    except Exception as e:
        logger.error(f"Error cleaning up sync logs: {e}")
        raise


@shared_task
def test_jira_connections():
    """
    Test connections to all Jira instances and log results.
    """
    try:
        from .models import JiraInstance
        from .services.jira_client import JiraClient
        
        results = []
        instances = JiraInstance.objects.filter(is_active=True)
        
        for instance in instances:
            try:
                client = JiraClient(
                    base_url=instance.base_url,
                    username=instance.username,
                    credentials=instance.credentials,
                    auth_method=instance.auth_method
                )
                
                is_connected = client.test_connection()
                results.append({
                    'instance': instance.name,
                    'connected': is_connected,
                    'url': instance.base_url
                })
                
                if is_connected:
                    logger.info(f"Connection test passed for {instance.name}")
                else:
                    logger.warning(f"Connection test failed for {instance.name}")
                    
            except Exception as e:
                logger.error(f"Connection test error for {instance.name}: {e}")
                results.append({
                    'instance': instance.name,
                    'connected': False,
                    'error': str(e),
                    'url': instance.base_url
                })
        
        return results
        
    except Exception as e:
        logger.error(f"Error testing Jira connections: {e}")
        raise


@shared_task
def auto_archive_done_issues():
    """
    Run auto-archive process for all enabled configurations.
    This task should be run periodically (e.g., daily) to check for issues that need archiving.
    """
    try:
        from .services.sync_service import SyncService
        
        sync_service = SyncService()
        results = sync_service.run_auto_archive_for_all_configs()
        
        logger.info(f"Auto-archive task completed: {results}")
        return results
        
    except Exception as e:
        logger.error(f"Error in auto-archive task: {e}")
        raise


@shared_task
def auto_archive_specific_config(config_id: int):
    """
    Run auto-archive process for a specific configuration.
    
    Args:
        config_id: ID of the AutoArchiveConfig to process
    """
    try:
        from .models import AutoArchiveConfig
        from .services.sync_service import SyncService
        
        config = AutoArchiveConfig.objects.get(id=config_id, is_enabled=True)
        
        logger.info(f"Starting auto-archive for config: {config.name}")
        
        sync_service = SyncService()
        results = sync_service.check_and_archive_done_issues(config)
        
        logger.info(f"Auto-archive completed for {config.name}: {results}")
        return results
        
    except AutoArchiveConfig.DoesNotExist:
        logger.error(f"AutoArchiveConfig {config_id} not found or disabled")
        raise
    
    except Exception as e:
        logger.error(f"Error in auto-archive task for config {config_id}: {e}")
        raise


def setup_auto_archive_task():
    """
    Set up daily auto-archive periodic task.
    """
    try:
        from django_celery_beat.models import PeriodicTask, IntervalSchedule
        
        # Create or get daily interval (24 hours)
        daily_interval, created = IntervalSchedule.objects.get_or_create(
            every=24,
            period=IntervalSchedule.HOURS,
        )
        
        # Create or update auto-archive periodic task
        task_name = "auto_archive_done_issues"
        periodic_task, task_created = PeriodicTask.objects.get_or_create(
            name=task_name,
            defaults={
                'task': 'sync_service.tasks.auto_archive_done_issues',
                'interval': daily_interval,
                'enabled': True,
                'description': 'Daily auto-archive of issue pairs that have been in done status'
            }
        )
        
        if not task_created:
            # Update existing task to ensure it's enabled and has correct interval
            periodic_task.interval = daily_interval
            periodic_task.enabled = True
            periodic_task.save()
        
        logger.info(f"{'Created' if task_created else 'Updated'} daily auto-archive periodic task")
        
    except Exception as e:
        logger.error(f"Error setting up auto-archive periodic task: {e}")
        raise
