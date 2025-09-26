"""
Management command to check and fix sync schedule status.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from sync_service.models import SyncSchedule
from django_celery_beat.models import PeriodicTask


class Command(BaseCommand):
    help = 'Check sync schedule status and fix issues'

    def add_arguments(self, parser):
        parser.add_argument(
            '--fix-overdue',
            action='store_true',
            help='Automatically fix overdue schedules',
        )
        parser.add_argument(
            '--check-celery',
            action='store_true',
            help='Check Celery periodic tasks status',
        )

    def handle(self, *args, **options):
        self.stdout.write("🔍 Checking Sync Schedules Status...")
        
        schedules = SyncSchedule.objects.all()
        if not schedules.exists():
            self.stdout.write(self.style.WARNING("⚠️ No sync schedules found"))
            return
        
        now = timezone.now()
        overdue_count = 0
        active_count = 0
        disabled_count = 0
        
        for schedule in schedules:
            status_color = self.style.SUCCESS
            status_text = "✅ ACTIVE"
            
            if not schedule.is_enabled:
                status_color = self.style.ERROR
                status_text = "🔴 DISABLED"
                disabled_count += 1
            elif not schedule.last_run_at:
                status_color = self.style.WARNING
                status_text = "🟡 WAITING"
                active_count += 1
            elif schedule.next_run_at and schedule.next_run_at < now:
                status_color = self.style.ERROR
                status_text = "⚠️ OVERDUE"
                overdue_count += 1
            else:
                active_count += 1
            
            self.stdout.write(f"\n📋 {schedule.project_mapping.name}")
            self.stdout.write(f"   Interval: {schedule.interval_minutes} minutes")
            self.stdout.write(f"   Status: {status_color(status_text)}")
            
            if schedule.last_run_at:
                last_run_diff = now - schedule.last_run_at
                self.stdout.write(f"   Last Run: {last_run_diff.total_seconds() / 60:.1f} minutes ago")
            else:
                self.stdout.write("   Last Run: Never")
            
            if schedule.next_run_at:
                next_run_diff = schedule.next_run_at - now
                if next_run_diff.total_seconds() < 0:
                    self.stdout.write(f"   Next Run: {abs(next_run_diff.total_seconds()) / 60:.1f} minutes overdue")
                else:
                    self.stdout.write(f"   Next Run: In {next_run_diff.total_seconds() / 60:.1f} minutes")
            
            # Fix overdue if requested
            if options['fix_overdue'] and schedule.is_enabled and schedule.next_run_at and schedule.next_run_at < now:
                old_next_run = schedule.next_run_at
                schedule.next_run_at = now + timedelta(minutes=schedule.interval_minutes)
                schedule.save()
                self.stdout.write(
                    self.style.SUCCESS(f"   🔧 Fixed: Reset next run time")
                )
        
        # Summary
        self.stdout.write(f"\n📊 Summary:")
        self.stdout.write(f"   🟢 Active: {active_count}")
        self.stdout.write(f"   ⚠️ Overdue: {overdue_count}")
        self.stdout.write(f"   🔴 Disabled: {disabled_count}")
        
        if overdue_count > 0 and not options['fix_overdue']:
            self.stdout.write(f"\n💡 To fix overdue schedules, run:")
            self.stdout.write(f"   python manage.py check_schedules --fix-overdue")
        
        # Check Celery tasks if requested
        if options['check_celery']:
            self.stdout.write(f"\n🔍 Checking Celery Periodic Tasks...")
            
            periodic_tasks = PeriodicTask.objects.filter(name__startswith='sync_mapping_')
            self.stdout.write(f"   Total periodic tasks: {periodic_tasks.count()}")
            
            for task in periodic_tasks:
                status = "🟢 Enabled" if task.enabled else "🔴 Disabled"
                self.stdout.write(f"   {task.name}: {status}")
                if task.last_run_at:
                    last_run_diff = now - task.last_run_at
                    self.stdout.write(f"     Last executed: {last_run_diff.total_seconds() / 60:.1f} minutes ago")
                else:
                    self.stdout.write("     Last executed: Never")
            
            # Check if Celery is running
            self.stdout.write(f"\n🔧 To start Celery for automatic sync:")
            self.stdout.write(f"   ./start_celery.sh")
            self.stdout.write(f"   OR manually:")
            self.stdout.write(f"   celery -A jira_sync worker --loglevel=info &")
            self.stdout.write(f"   celery -A jira_sync beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler &")
