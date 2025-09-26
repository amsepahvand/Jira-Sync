"""
Management command to run auto-archive process for done issues.
"""
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from sync_service.models import AutoArchiveConfig
from sync_service.services.sync_service import SyncService


class Command(BaseCommand):
    help = 'Run auto-archive process for issue pairs that have been in done status for configured days'

    def add_arguments(self, parser):
        parser.add_argument(
            '--config-id',
            type=int,
            help='Run auto-archive for a specific configuration ID only'
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be archived without actually archiving'
        )
        parser.add_argument(
            '--list-configs',
            action='store_true',
            help='List all auto-archive configurations'
        )

    def handle(self, *args, **options):
        if options['list_configs']:
            self.list_configurations()
            return

        sync_service = SyncService()

        if options['config_id']:
            # Run for specific configuration
            try:
                config = AutoArchiveConfig.objects.get(id=options['config_id'])
                self.stdout.write(f"Running auto-archive for configuration: {config.name}")
                
                if options['dry_run']:
                    self.stdout.write(self.style.WARNING("DRY RUN MODE - No changes will be made"))
                    results = self.dry_run_archive(sync_service, config)
                else:
                    results = sync_service.check_and_archive_done_issues(config)
                
                self.display_results(config.name, results)
                
            except AutoArchiveConfig.DoesNotExist:
                raise CommandError(f'AutoArchiveConfig with id {options["config_id"]} does not exist')
        else:
            # Run for all enabled configurations
            self.stdout.write("Running auto-archive for all enabled configurations...")
            
            if options['dry_run']:
                self.stdout.write(self.style.WARNING("DRY RUN MODE - No changes will be made"))
                results = self.dry_run_archive_all(sync_service)
            else:
                results = sync_service.run_auto_archive_for_all_configs()
            
            self.display_overall_results(results)

    def list_configurations(self):
        """List all auto-archive configurations."""
        configs = AutoArchiveConfig.objects.all().order_by('name')
        
        if not configs:
            self.stdout.write(self.style.WARNING("No auto-archive configurations found"))
            return
        
        self.stdout.write(f"\n{'ID':<4} {'Name':<30} {'Project Mapping':<30} {'Days':<5} {'Enabled':<8} {'Last Run'}")
        self.stdout.write("-" * 100)
        
        for config in configs:
            last_run = config.last_run_at.strftime('%Y-%m-%d %H:%M') if config.last_run_at else 'Never'
            enabled = '✓' if config.is_enabled else '✗'
            
            self.stdout.write(
                f"{config.id:<4} {config.name[:29]:<30} {config.project_mapping.name[:29]:<30} "
                f"{config.archive_after_days:<5} {enabled:<8} {last_run}"
            )
        
        self.stdout.write("")

    def dry_run_archive(self, sync_service, config):
        """Simulate archive process without making changes."""
        from sync_service.models import IssuePair
        
        results = {
            'checked_pairs': 0,
            'would_archive': 0,
            'would_update_timestamps': 0,
            'errors': 0,
            'would_archive_keys': []
        }
        
        if not config.is_enabled:
            self.stdout.write(self.style.WARNING(f"Config '{config.name}' is disabled"))
            return results
        
        if not config.done_statuses:
            self.stdout.write(self.style.WARNING(f"No done statuses configured for '{config.name}'"))
            return results
        
        # Get all active, non-archived issue pairs
        issue_pairs = IssuePair.objects.filter(
            project_mapping=config.project_mapping,
            is_active=True,
            is_archived=False
        )
        
        for issue_pair in issue_pairs:
            results['checked_pairs'] += 1
            
            try:
                # Check if both issues are in "done" status
                both_done, done_since = sync_service._check_both_issues_done(issue_pair, config.done_statuses)
                
                if both_done:
                    if not issue_pair.both_done_since:
                        results['would_update_timestamps'] += 1
                        self.stdout.write(f"Would set both_done_since for {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key}")
                        # Use current time for simulation
                        both_done_since = timezone.now()
                    else:
                        both_done_since = issue_pair.both_done_since
                    
                    days_done = (timezone.now() - both_done_since).days
                    
                    if days_done >= config.archive_after_days:
                        results['would_archive'] += 1
                        results['would_archive_keys'].append(f"{issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key}")
                        self.stdout.write(f"Would archive: {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key} (done for {days_done} days)")
                    else:
                        self.stdout.write(f"Not ready: {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key} (done for {days_done}/{config.archive_after_days} days)")
                        
            except Exception as e:
                results['errors'] += 1
                self.stdout.write(self.style.ERROR(f"Error checking {issue_pair}: {e}"))
        
        return results

    def dry_run_archive_all(self, sync_service):
        """Simulate archive process for all configurations."""
        overall_results = {
            'configs_processed': 0,
            'total_checked_pairs': 0,
            'total_would_archive': 0,
            'total_errors': 0,
            'config_results': {}
        }
        
        configs = AutoArchiveConfig.objects.filter(is_enabled=True)
        
        for config in configs:
            overall_results['configs_processed'] += 1
            self.stdout.write(f"\n--- Checking configuration: {config.name} ---")
            
            try:
                results = self.dry_run_archive(sync_service, config)
                overall_results['config_results'][config.name] = results
                overall_results['total_checked_pairs'] += results['checked_pairs']
                overall_results['total_would_archive'] += results['would_archive']
                overall_results['total_errors'] += results['errors']
                
            except Exception as e:
                overall_results['total_errors'] += 1
                overall_results['config_results'][config.name] = {'error': str(e)}
                self.stdout.write(self.style.ERROR(f"Error in config '{config.name}': {e}"))
        
        return overall_results

    def display_results(self, config_name, results):
        """Display results for a single configuration."""
        self.stdout.write(f"\n--- Results for {config_name} ---")
        self.stdout.write(f"Issue pairs checked: {results['checked_pairs']}")
        
        if 'archived_pairs' in results:
            self.stdout.write(f"Issue pairs archived: {results['archived_pairs']}")
            self.stdout.write(f"Timestamps updated: {results.get('updated_done_timestamps', 0)}")
            
            if results['archived_issue_keys']:
                self.stdout.write("Archived pairs:")
                for key in results['archived_issue_keys']:
                    self.stdout.write(f"  - {key}")
        else:
            self.stdout.write(f"Would archive: {results['would_archive']}")
            self.stdout.write(f"Would update timestamps: {results.get('would_update_timestamps', 0)}")
            
            if results['would_archive_keys']:
                self.stdout.write("Would archive:")
                for key in results['would_archive_keys']:
                    self.stdout.write(f"  - {key}")
        
        if results['errors'] > 0:
            self.stdout.write(self.style.ERROR(f"Errors encountered: {results['errors']}"))
        else:
            self.stdout.write(self.style.SUCCESS("No errors"))

    def display_overall_results(self, results):
        """Display overall results for all configurations."""
        self.stdout.write(f"\n--- Overall Results ---")
        self.stdout.write(f"Configurations processed: {results['configs_processed']}")
        self.stdout.write(f"Total issue pairs checked: {results['total_checked_pairs']}")
        
        if 'total_archived_pairs' in results:
            self.stdout.write(f"Total issue pairs archived: {results['total_archived_pairs']}")
        else:
            self.stdout.write(f"Total would archive: {results['total_would_archive']}")
        
        if results['total_errors'] > 0:
            self.stdout.write(self.style.ERROR(f"Total errors: {results['total_errors']}"))
        else:
            self.stdout.write(self.style.SUCCESS("No errors"))
        
        # Show per-config summary
        if results.get('config_results'):
            self.stdout.write(f"\n--- Per-Configuration Summary ---")
            for config_name, config_results in results['config_results'].items():
                if 'error' in config_results:
                    self.stdout.write(f"{config_name}: ERROR - {config_results['error']}")
                else:
                    archived = config_results.get('archived_pairs', config_results.get('would_archive', 0))
                    checked = config_results.get('checked_pairs', 0)
                    self.stdout.write(f"{config_name}: {archived}/{checked} archived/checked")
