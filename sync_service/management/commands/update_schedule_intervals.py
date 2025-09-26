"""
Management command to update sync schedule intervals and restart Celery Beat.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from sync_service.models import SyncSchedule
from django_celery_beat.models import PeriodicTask, IntervalSchedule
import subprocess
import os
import signal


class Command(BaseCommand):
    help = 'Update sync schedule intervals and restart Celery Beat'

    def add_arguments(self, parser):
        parser.add_argument(
            '--schedule-id',
            type=int,
            help='ID of specific SyncSchedule to update',
        )
        parser.add_argument(
            '--restart-beat',
            action='store_true',
            help='Restart Celery Beat after updating schedules',
        )

    def handle(self, *args, **options):
        self.stdout.write("🔄 Updating Sync Schedule Intervals...")
        
        # Get schedules to update
        if options['schedule_id']:
            try:
                schedules = [SyncSchedule.objects.get(id=options['schedule_id'])]
                self.stdout.write(f"Updating specific schedule ID: {options['schedule_id']}")
            except SyncSchedule.DoesNotExist:
                self.stdout.write(
                    self.style.ERROR(f"SyncSchedule {options['schedule_id']} not found")
                )
                return
        else:
            schedules = SyncSchedule.objects.filter(is_enabled=True)
            self.stdout.write(f"Updating all {schedules.count()} enabled schedules")
        
        updated_count = 0
        
        for schedule in schedules:
            task_name = f"sync_mapping_{schedule.project_mapping.id}"
            
            try:
                # Get the periodic task
                periodic_task = PeriodicTask.objects.get(name=task_name)
                old_interval = periodic_task.interval.every
                
                if old_interval != schedule.interval_minutes:
                    self.stdout.write(f"\n📋 {schedule.project_mapping.name}")
                    self.stdout.write(f"   Current Celery interval: {old_interval} minutes")
                    self.stdout.write(f"   New schedule interval: {schedule.interval_minutes} minutes")
                    
                    # Create or get new interval schedule
                    new_interval, created = IntervalSchedule.objects.get_or_create(
                        every=schedule.interval_minutes,
                        period=IntervalSchedule.MINUTES,
                    )
                    
                    # Update the periodic task
                    periodic_task.interval = new_interval
                    periodic_task.save()
                    
                    # Reset the schedule's next_run_at to align with new interval
                    schedule.next_run_at = timezone.now() + timedelta(minutes=schedule.interval_minutes)
                    schedule.save()
                    
                    self.stdout.write(
                        self.style.SUCCESS(f"   ✅ Updated to {schedule.interval_minutes} minutes")
                    )
                    updated_count += 1
                else:
                    self.stdout.write(f"✅ {schedule.project_mapping.name}: Already synchronized ({schedule.interval_minutes}min)")
                    
            except PeriodicTask.DoesNotExist:
                self.stdout.write(
                    self.style.WARNING(f"⚠️ {schedule.project_mapping.name}: Periodic task not found, creating...")
                )
                
                # Create the missing periodic task
                from sync_service.tasks import setup_periodic_sync_tasks
                setup_periodic_sync_tasks()
                updated_count += 1
        
        if updated_count > 0:
            self.stdout.write(f"\n📊 Summary: Updated {updated_count} schedule intervals")
            
            # Restart Celery Beat if requested or if there were updates
            if options['restart_beat'] or updated_count > 0:
                self.stdout.write("\n🔄 Restarting Celery Beat to apply changes...")
                self.restart_celery_beat()
        else:
            self.stdout.write("\n✅ All schedules are already synchronized")
    
    def restart_celery_beat(self):
        """Restart Celery Beat to pick up new schedule intervals."""
        try:
            # Find Celery Beat processes
            result = subprocess.run(
                ["pgrep", "-f", "celery.*jira_sync.*beat"],
                capture_output=True,
                text=True
            )
            
            if result.returncode == 0:
                pids = result.stdout.strip().split('\n')
                self.stdout.write(f"Found Celery Beat processes: {pids}")
                
                # Kill existing Celery Beat processes
                for pid in pids:
                    if pid:
                        try:
                            os.kill(int(pid), signal.SIGTERM)
                            self.stdout.write(f"Stopped Celery Beat process {pid}")
                        except ProcessLookupError:
                            pass
                
                # Wait a moment for processes to stop
                import time
                time.sleep(2)
                
                # Start new Celery Beat process
                self.stdout.write("Starting new Celery Beat process...")
                
                # Get the project directory
                project_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
                
                # Start Celery Beat in background
                subprocess.Popen([
                    "bash", "-c", 
                    f"cd {project_dir} && source venv/bin/activate && "
                    "celery -A jira_sync beat --loglevel=info "
                    "--scheduler django_celery_beat.schedulers:DatabaseScheduler "
                    "--logfile=logs/celery_beat.log --detach"
                ])
                
                self.stdout.write(
                    self.style.SUCCESS("✅ Celery Beat restarted successfully")
                )
                
                # Verify it's running
                time.sleep(3)
                result = subprocess.run(
                    ["pgrep", "-f", "celery.*jira_sync.*beat"],
                    capture_output=True,
                    text=True
                )
                
                if result.returncode == 0:
                    new_pid = result.stdout.strip()
                    self.stdout.write(f"✅ New Celery Beat process running: PID {new_pid}")
                else:
                    self.stdout.write(
                        self.style.WARNING("⚠️ Could not verify new Celery Beat process")
                    )
                    
            else:
                self.stdout.write(
                    self.style.WARNING("⚠️ No Celery Beat processes found to restart")
                )
                self.stdout.write("You may need to start Celery Beat manually:")
                self.stdout.write("./start_celery.sh")
                
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"❌ Error restarting Celery Beat: {e}")
            )
            self.stdout.write("Please restart Celery Beat manually:")
            self.stdout.write("pkill -f 'celery.*jira_sync.*beat'")
            self.stdout.write("./start_celery.sh")
