"""
Management command to test sync functionality manually.
"""
from django.core.management.base import BaseCommand
from django.utils import timezone
from sync_service.models import SyncSchedule, ProjectMapping
from sync_service.services.sync_service import SyncService


class Command(BaseCommand):
    help = 'Test sync functionality manually'

    def add_arguments(self, parser):
        parser.add_argument(
            '--mapping-id',
            type=int,
            help='ID of ProjectMapping to sync',
        )
        parser.add_argument(
            '--all-schedules',
            action='store_true',
            help='Run all enabled sync schedules',
        )

    def handle(self, *args, **options):
        sync_service = SyncService()
        
        if options['mapping_id']:
            # Test specific mapping
            try:
                mapping = ProjectMapping.objects.get(id=options['mapping_id'])
                self.stdout.write(f"Testing sync for: {mapping.name}")
                
                results = sync_service.sync_project_mapping(mapping)
                self.stdout.write(
                    self.style.SUCCESS(f"✅ Sync completed: {results}")
                )
                
            except ProjectMapping.DoesNotExist:
                self.stdout.write(
                    self.style.ERROR(f"❌ ProjectMapping {options['mapping_id']} not found")
                )
                
        elif options['all_schedules']:
            # Test all enabled schedules
            schedules = SyncSchedule.objects.filter(is_enabled=True)
            self.stdout.write(f"Testing {schedules.count()} enabled schedules...")
            
            for schedule in schedules:
                self.stdout.write(f"\n🔄 Syncing: {schedule.project_mapping.name}")
                
                try:
                    results = sync_service.sync_project_mapping(schedule.project_mapping)
                    
                    # Update schedule timestamps
                    schedule.update_after_run()
                    
                    self.stdout.write(
                        self.style.SUCCESS(f"✅ {schedule.project_mapping.name}: {results}")
                    )
                    
                except Exception as e:
                    self.stdout.write(
                        self.style.ERROR(f"❌ {schedule.project_mapping.name}: {e}")
                    )
        else:
            # Show available options
            self.stdout.write("Available ProjectMappings:")
            for mapping in ProjectMapping.objects.all():
                self.stdout.write(f"  ID {mapping.id}: {mapping.name}")
            
            self.stdout.write("\nAvailable SyncSchedules:")
            for schedule in SyncSchedule.objects.all():
                status = "🟢 Enabled" if schedule.is_enabled else "🔴 Disabled"
                self.stdout.write(f"  {schedule.project_mapping.name} - {schedule.interval_minutes}min ({status})")
            
            self.stdout.write("\nUsage:")
            self.stdout.write("  python manage.py test_sync --mapping-id 1")
            self.stdout.write("  python manage.py test_sync --all-schedules")
