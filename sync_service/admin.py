"""
Django admin configuration for sync service models.
"""
from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse, path
from django.contrib import messages
from django.http import HttpResponseRedirect
from unfold.admin import ModelAdmin, TabularInline

from .models import (
    JiraInstance, Project, ProjectMapping, StatusMapping, 
    IssuePair, SyncLog, SyncSchedule, AutoIssueCreationRule, AutoArchiveConfig
)
from .services.jira_client import JiraClient, JiraAPIError
from .services.sync_service import SyncService
from .forms import JiraInstanceForm, ProjectMappingForm, StatusMappingForm, IssuePairForm
# from .tasks import sync_project_mapping_task, sync_issue_pair_task, setup_periodic_sync_tasks  # Disabled for minimal setup


@admin.register(JiraInstance)
class JiraInstanceAdmin(ModelAdmin):
    form = JiraInstanceForm
    list_display = ['name', 'base_url', 'auth_method', 'is_active', 'created_at']
    list_filter = ['auth_method', 'is_active', 'created_at']
    search_fields = ['name', 'base_url', 'username']
    readonly_fields = ['created_at', 'updated_at', 'connection_status']
    actions = ['test_connection_action']
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'base_url', 'is_active'),
            'description': (
                '<strong>Name:</strong> A friendly name for this Jira instance (e.g., "Production Jira")<br>'
                '<strong>Base URL:</strong> The full URL to your Jira instance (e.g., "https://company.atlassian.net")<br>'
                '<strong>Is Active:</strong> Whether this instance should be used for sync operations'
            )
        }),
        ('Authentication', {
            'fields': ('auth_method', 'username', 'credentials'),
            'description': (
                '<div style="background: #e7f3ff; padding: 15px; border-left: 4px solid #007cba; margin: 10px 0;">'
                '<h4 style="margin-top: 0; color: #007cba;">🔐 Authentication Setup:</h4>'
                '<p><strong>Auth Method:</strong> Choose "API Token" for Jira Cloud or "Basic Auth" for Jira Server</p>'
                '<p><strong>Username:</strong> Your email address (for API Token) or username (for Basic Auth)</p>'
                '<p><strong>Credentials:</strong> Your API token or password</p>'
                '<hr style="margin: 15px 0;">'
                '<p><strong>How to get an API Token:</strong></p>'
                '<ol>'
                '<li>Go to your Jira instance → Account Settings → Security</li>'
                '<li>Create API Token → Copy the generated token</li>'
                '<li>Paste the token in the Credentials field above</li>'
                '</ol>'
                '<p><em>💡 Credentials are encrypted when saved for security.</em></p>'
                '</div>'
            )
        }),
        ('Webhook Security', {
            'fields': ('webhook_secret',),
            'description': (
                'Optional shared secret for webhook validation. '
                'Use this if you want to verify that webhook requests actually come from Jira.'
            )
        }),
        ('Connection Status', {
            'fields': ('connection_status',),
            'description': 'Test the connection to verify your credentials are working correctly.'
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def test_connection_action(self, request, queryset):
        """Test connection to selected Jira instances."""
        for jira_instance in queryset:
            try:
                client = JiraClient(
                    base_url=jira_instance.base_url,
                    username=jira_instance.username,
                    credentials=jira_instance.credentials,
                    auth_method=jira_instance.auth_method
                )
                
                # Test connection
                success = client.test_connection()
                
                if success:
                    messages.success(
                        request, 
                        f"✅ Connection successful for '{jira_instance.name}' ({jira_instance.base_url})"
                    )
                else:
                    messages.error(
                        request, 
                        f"❌ Connection failed for '{jira_instance.name}' ({jira_instance.base_url})"
                    )
                    
            except JiraAPIError as e:
                messages.error(
                    request, 
                    f"❌ API Error for '{jira_instance.name}': {str(e)}"
                )
            except Exception as e:
                messages.error(
                    request, 
                    f"❌ Connection error for '{jira_instance.name}': {str(e)}"
                )
    
    test_connection_action.short_description = "🔗 Test connection to selected Jira instances"
    
    def connection_status(self, obj):
        """Display connection status with a test button."""
        try:
            client = JiraClient(
                base_url=obj.base_url,
                username=obj.username,
                credentials=obj.credentials,
                auth_method=obj.auth_method
            )
            
            success = client.test_connection()
            
            if success:
                return format_html(
                    '<span style="color: green; font-weight: bold;">✅ Connected</span><br>'
                    '<small style="color: gray;">Last tested: just now</small>'
                )
            else:
                return format_html(
                    '<span style="color: red; font-weight: bold;">❌ Connection Failed</span><br>'
                    '<small style="color: gray;">Check credentials and try again</small>'
                )
                
        except Exception as e:
            return format_html(
                '<span style="color: red; font-weight: bold;">❌ Error</span><br>'
                '<small style="color: gray;">Error: {}</small>',
                str(e)[:50] + ('...' if len(str(e)) > 50 else '')
            )
    
    connection_status.short_description = "Connection Status"
    
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change:
            messages.info(request, f"Updated Jira instance: {obj.name}")


@admin.register(Project)
class ProjectAdmin(ModelAdmin):
    list_display = ['key', 'name', 'jira_instance', 'is_active', 'created_at']
    list_filter = ['jira_instance', 'is_active', 'created_at']
    search_fields = ['key', 'name', 'jira_instance__name']
    readonly_fields = ['created_at', 'updated_at']


class StatusMappingInline(TabularInline):
    model = StatusMapping
    extra = 1
    verbose_name = "Status Mapping Rule"
    verbose_name_plural = "Status Mapping Rules - Define how statuses sync between projects"
    
    def get_formset(self, request, obj=None, **kwargs):
        formset = super().get_formset(request, obj, **kwargs)
        # Add help text to fields
        if 'source_status' in formset.form.base_fields:
            formset.form.base_fields['source_status'].help_text = (
                "When an issue in SOURCE project changes to this status... (SOURCE → DESTINATION only)"
            )
        if 'destination_status' in formset.form.base_fields:
            formset.form.base_fields['destination_status'].help_text = (
                "...then the issue in DESTINATION project will change to this status (unidirectional sync)"
            )
        return formset


@admin.register(ProjectMapping)
class ProjectMappingAdmin(ModelAdmin):
    form = ProjectMappingForm
    list_display = ['name', 'destination_project', 'get_source_projects', 'is_active', 'sync_comments', 'sync_status']
    list_filter = ['is_active', 'sync_comments', 'sync_status', 'created_at']
    search_fields = ['name', 'destination_project__key', 'destination_project__name']
    filter_horizontal = ['source_projects']
    readonly_fields = ['created_at', 'updated_at']
    inlines = [StatusMappingInline]
    
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'is_active'),
            'description': 'Give your mapping a descriptive name and set whether it should be active.'
        }),
        ('Project Configuration', {
            'fields': ('source_projects', 'destination_project'),
            'description': (
                '<strong>Source Projects:</strong> Select one or more projects where issues will be synced FROM.<br>'
                '<strong>Destination Project:</strong> Select the project where issues will be synced TO.'
            )
        }),
        ('Sync Options', {
            'fields': ('sync_comments', 'sync_status'),
            'description': (
                '<strong>Sync Comments:</strong> When enabled, comments from source issues will be copied to destination issues.<br>'
                '<strong>Sync Status:</strong> When enabled, status changes will be synchronized between issues using status mappings below.'
            )
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    # actions = ['trigger_manual_sync', 'setup_sync_schedule']  # Disabled for minimal setup
    
    def get_source_projects(self, obj):
        return ", ".join([p.key for p in obj.source_projects.all()])
    get_source_projects.short_description = 'Source Projects'
    
    # def trigger_manual_sync(self, request, queryset):
    #     """Trigger manual sync for selected mappings."""
    #     for mapping in queryset:
    #         if mapping.is_active:
    #             sync_project_mapping_task.delay(mapping.id)
    #             messages.success(request, f"Manual sync triggered for {mapping.name}")
    #         else:
    #             messages.warning(request, f"Skipped inactive mapping: {mapping.name}")
    # trigger_manual_sync.short_description = "Trigger manual sync"
    
    # def setup_sync_schedule(self, request, queryset):
    #     """Set up periodic sync schedules."""
    #     setup_periodic_sync_tasks.delay()
    #     messages.success(request, "Sync schedules are being updated...")
    # setup_sync_schedule.short_description = "Update sync schedules"


@admin.register(StatusMapping)
class StatusMappingAdmin(ModelAdmin):
    form = StatusMappingForm
    list_display = ['project_mapping', 'get_mapping_display', 'direction', 'priority', 'is_active']
    list_filter = ['is_active', 'direction', 'priority', 'project_mapping', 'created_at']
    search_fields = ['source_status', 'destination_status', 'project_mapping__name']
    
    fieldsets = (
        ('Mapping Configuration', {
            'fields': ('project_mapping', 'is_active'),
            'description': 'Select the project mapping this status mapping belongs to.'
        }),
        ('Status Mapping Rules', {
            'fields': ('direction', 'priority', 'source_status', 'destination_status'),
            'description': (
                '<strong>📋 Priority-Based Bidirectional Status Mapping:</strong><br>'
                '<strong>🔄 Direction Control:</strong> Define mappings in both directions with priority ordering<br>'
                '<strong>🎯 Priority System:</strong> When multiple mappings could apply, the highest priority (lowest number) wins<br>'
                '<strong>Source → Destination:</strong> When source project status changes, update destination<br>'
                '<strong>Destination → Source:</strong> When destination project status changes, update source<br>'
                '<em>💡 Tip: Use Priority 1 for critical business rules, Priority 2-3 for normal flows, Priority 4-5 for fallback behaviors</em>'
            )
        }),
    )
    
    def get_mapping_display(self, obj):
        """Display the status mapping with direction arrows and priority."""
        priority_colors = {
            1: '#dc3545',  # Red for highest priority
            2: '#fd7e14',  # Orange for high priority  
            3: '#ffc107',  # Yellow for medium priority
            4: '#20c997',  # Teal for low priority
            5: '#6c757d',  # Gray for lowest priority
        }
        
        priority_color = priority_colors.get(obj.priority, '#6c757d')
        
        if obj.direction == 'source_to_dest':
            return format_html(
                '<span style="color: #007cba;">{} → {}</span> <span style="background: {}; color: white; padding: 2px 6px; border-radius: 3px; font-size: 11px;">P{}</span>',
                obj.source_status, obj.destination_status, priority_color, obj.priority
            )
        else:
            return format_html(
                '<span style="color: #dc3545;">{} ← {}</span> <span style="background: {}; color: white; padding: 2px 6px; border-radius: 3px; font-size: 11px;">P{}</span>',
                obj.source_status, obj.destination_status, priority_color, obj.priority
            )
    
    get_mapping_display.short_description = "Status Mapping"


@admin.register(AutoIssueCreationRule)
class AutoIssueCreationRuleAdmin(ModelAdmin):
    list_display = ['name', 'source_project_key', 'destination_project_key', 'project_mapping', 'get_sync_config', 'is_active']
    list_filter = ['is_active', 'enable_comment_sync', 'enable_status_sync', 'sync_direction', 'project_mapping', 'destination_jira_instance', 'created_at']
    search_fields = ['name', 'source_project_key', 'destination_project_key', 'project_mapping__name']
    readonly_fields = ['created_at', 'updated_at']
    
    def save_model(self, request, obj, form, change):
        """Validate ProjectMapping compatibility before saving."""
        try:
            # Only validate if project_mapping is set
            if obj.project_mapping:
                obj.validate_project_mapping_compatibility()
            super().save_model(request, obj, form, change)
            messages.success(request, f"✅ AutoIssueCreationRule '{obj.name}' saved successfully with compatible ProjectMapping.")
        except ValueError as e:
            messages.error(request, f"❌ ProjectMapping validation failed: {e}")
            raise
    
    fieldsets = (
        ('Rule Configuration', {
            'fields': ('name', 'is_active'),
            'description': 'Basic configuration for this auto creation rule.'
        }),
        ('Source and Destination', {
            'fields': ('source_project_key', 'destination_jira_instance', 'destination_project_key'),
            'description': (
                '<strong>🚀 Automatic Issue Creation:</strong><br>'
                '<strong>Source Project Key:</strong> When an issue is created in this project (e.g., "SRC", "DEV")<br>'
                '<strong>Destination Jira Instance:</strong> Create the new issue in this Jira instance<br>'
                '<strong>Destination Project Key:</strong> Create the new issue in this project (e.g., "DST", "PROD")<br>'
                '<em>Example: When SRC-123 is created → automatically creates PROD-456</em>'
            )
        }),
        ('Project Mapping Selection', {
            'fields': ('project_mapping',),
            'description': (
                '<strong>📋 Required: Select Existing ProjectMapping</strong><br>'
                '<strong>Important:</strong> You must select an existing ProjectMapping that:<br>'
                '• Contains your source project key in its source projects<br>'
                '• Has the same destination project and Jira instance<br>'
                '• Defines the sync behavior (comments, status) for created issue pairs<br>'
                '<em>⚠️ If no ProjectMapping is selected, issue creation will fail with an error</em>'
            )
        }),
        ('Sync Configuration', {
            'fields': ('enable_comment_sync', 'enable_status_sync', 'sync_direction'),
            'description': (
                '<strong>🔄 Sync Settings Override:</strong><br>'
                '<strong>Comment Sync:</strong> Override ProjectMapping comment sync setting<br>'
                '<strong>Status Sync:</strong> Override ProjectMapping status sync setting<br>'
                '<strong>Sync Direction:</strong> Control which direction changes flow<br>'
                '<em>Note: These settings are informational. Actual sync behavior comes from the selected ProjectMapping.</em>'
            )
        }),
        ('Issue Templates', {
            'fields': ('summary_template', 'description_template'),
            'description': (
                '<strong>Summary Template:</strong> Use {source_key}, {source_summary}, {source_project}<br>'
                '<strong>Description Template:</strong> Use {source_description}, {source_url}, {source_key}<br>'
                '<em>Example: "{source_key} {source_summary}" becomes "SRC-123 Fix login bug"</em>'
            )
        }),
        ('Advanced Mappings', {
            'fields': ('issue_type_mapping', 'field_mappings'),
            'classes': ('collapse',),
            'description': (
                '<strong>Issue Type Mapping:</strong> JSON format: {"Bug": "Defect", "Story": "Feature"}<br>'
                '<strong>Field Mappings:</strong> JSON format for custom field mappings'
            )
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    def get_sync_config(self, obj):
        """Display sync configuration status."""
        config_parts = []
        
        if obj.enable_comment_sync:
            config_parts.append("💬")
        if obj.enable_status_sync:
            config_parts.append("📊")
        
        direction_symbol = "→" if obj.sync_direction == 'source_to_dest' else "↔"
        
        if config_parts:
            return format_html(
                '<span style="color: green;">{} {}</span>',
                " ".join(config_parts),
                direction_symbol
            )
        else:
            return format_html(
                '<span style="color: gray;">No sync</span>'
            )
    
    get_sync_config.short_description = "Sync Config"


@admin.register(IssuePair)
class IssuePairAdmin(ModelAdmin):
    form = IssuePairForm
    list_display = ['source_issue_key', 'destination_issue_key', 'get_mapping_source', 'sync_status_display', 'archive_status_display', 'is_active', 'last_synced_at']
    list_filter = ['is_active', 'is_archived', 'project_mapping', 'auto_creation_rule', 'last_synced_at', 'archived_at', 'created_at']
    search_fields = ['source_issue_key', 'destination_issue_key', 'project_mapping__name', 'auto_creation_rule__name']
    readonly_fields = ['created_at', 'updated_at', 'last_synced_at', 'archived_at', 'both_done_since']
    actions = ['sync_now_action', 'view_sync_logs', 'unarchive_pairs']
    
    fieldsets = (
        ('Issue Pair Configuration', {
            'fields': ('project_mapping', 'auto_creation_rule', 'is_active'),
            'description': 'Select either a project mapping (for traditional sync) or an auto creation rule (for rule-based creation).'
        }),
        ('Issue Keys', {
            'fields': ('source_issue_key', 'destination_issue_key'),
            'description': (
                '<strong>🔗 Issue Pair Linking:</strong><br>'
                '<strong>Source Issue Key:</strong> The issue key in the source project (e.g., "SRC-123")<br>'
                '<strong>Destination Issue Key:</strong> The corresponding issue key in the destination project (e.g., "DST-456")<br>'
                '<em>When the source issue changes, those changes sync to the destination issue</em>'
            )
        }),
        ('Archive Status', {
            'fields': ('is_archived', 'archived_at', 'archive_reason', 'both_done_since'),
            'description': (
                '<strong>🗃️ Archive Information:</strong><br>'
                '<strong>Is Archived:</strong> Whether this issue pair has been archived (stops sync)<br>'
                '<strong>Archived At:</strong> When the issue pair was archived<br>'
                '<strong>Archive Reason:</strong> Why the issue pair was archived<br>'
                '<strong>Both Done Since:</strong> When both issues first reached "done" status'
            )
        }),
        ('Sync History', {
            'fields': ('last_synced_at', 'created_at', 'updated_at'),
            'classes': ('collapse',),
            'description': 'Track when this issue pair was last synchronized.'
        }),
    )
    
    def sync_now_action(self, request, queryset):
        """Sync selected issue pairs immediately."""
        sync_service = SyncService()
        
        for issue_pair in queryset:
            if not issue_pair.is_active:
                messages.warning(request, f"Skipped inactive issue pair: {issue_pair}")
                continue
            
            try:
                # Sync comments and status if project mapping exists
                comments_synced = False
                status_synced = False
                
                if issue_pair.project_mapping:
                    # Traditional project mapping based sync
                    if issue_pair.project_mapping.sync_comments:
                        comments_synced = sync_service.sync_comments(issue_pair)
                    
                    if issue_pair.project_mapping.sync_status:
                        status_synced = sync_service.sync_status(issue_pair)
                elif issue_pair.auto_creation_rule:
                    # Rule-based pairs - limited sync capabilities
                    messages.info(request, f"Rule-based pair {issue_pair} - manual sync not fully supported yet")
                    continue
                else:
                    messages.warning(request, f"Issue pair {issue_pair} has no mapping or rule - cannot sync")
                    continue
                
                # Update last synced timestamp
                issue_pair.last_synced_at = timezone.now()
                issue_pair.save()
                
                # Create success message
                sync_details = []
                if comments_synced:
                    sync_details.append("comments")
                if status_synced:
                    sync_details.append("status")
                
                if sync_details:
                    messages.success(
                        request, 
                        f"✅ Successfully synced {' and '.join(sync_details)} for {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key}"
                    )
                else:
                    messages.info(
                        request, 
                        f"ℹ️ No sync needed for {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key} (already up to date)"
                    )
                    
            except Exception as e:
                messages.error(
                    request, 
                    f"❌ Sync failed for {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key}: {str(e)}"
                )
                
                # Log the error
                SyncLog.objects.create(
                    operation_type='manual_sync',
                    direction='bidirectional',
                    project_mapping=issue_pair.project_mapping,
                    issue_pair=issue_pair,
                    source_issue_key=issue_pair.source_issue_key,
                    destination_issue_key=issue_pair.destination_issue_key,
                    success=False,
                    error_message=str(e)
                )
    
    sync_now_action.short_description = "🔄 Sync Now (Comments & Status)"
    
    def sync_status_display(self, obj):
        """Display sync configuration status."""
        if obj.project_mapping:
            # Traditional project mapping based sync
            statuses = []
            if obj.project_mapping.sync_comments:
                statuses.append("💬 Comments")
            if obj.project_mapping.sync_status:
                statuses.append("📊 Status")
            
            if statuses:
                return format_html(
                    '<span style="color: green;">{}</span>',
                    " + ".join(statuses)
                )
            else:
                return format_html(
                    '<span style="color: gray;">No sync enabled</span>'
                )
        elif obj.auto_creation_rule:
            # Rule-based creation
            return format_html(
                '<span style="color: blue;">🚀 Rule: {}</span>',
                obj.auto_creation_rule.name
            )
        else:
            return format_html(
                '<span style="color: orange;">⚠️ No mapping or rule</span>'
            )
    
    sync_status_display.short_description = "Sync Config"
    
    def get_mapping_source(self, obj):
        """Display the source of this issue pair (project mapping or creation rule)."""
        if obj.project_mapping:
            return format_html(
                '<span style="color: green;">📋 {}</span>',
                obj.project_mapping.name
            )
        elif obj.auto_creation_rule:
            return format_html(
                '<span style="color: blue;">🚀 {}</span>',
                obj.auto_creation_rule.name
            )
        else:
            return format_html(
                '<span style="color: orange;">⚠️ No source</span>'
            )
    
    get_mapping_source.short_description = "Source"
    
    def archive_status_display(self, obj):
        """Display archive status with visual indicators."""
        if obj.is_archived:
            return format_html(
                '<span style="color: red;">🗃️ Archived</span><br>'
                '<small style="color: gray;">{}</small>',
                obj.archived_at.strftime('%Y-%m-%d') if obj.archived_at else 'Unknown date'
            )
        elif obj.both_done_since:
            from django.utils import timezone
            days_done = (timezone.now() - obj.both_done_since).days
            return format_html(
                '<span style="color: orange;">⏳ Done for {} days</span>',
                days_done
            )
        else:
            return format_html(
                '<span style="color: green;">✅ Active</span>'
            )
    
    archive_status_display.short_description = "Archive Status"
    
    def unarchive_pairs(self, request, queryset):
        """Unarchive selected issue pairs to resume syncing."""
        archived_pairs = queryset.filter(is_archived=True)
        
        if not archived_pairs.exists():
            messages.warning(request, "No archived issue pairs selected")
            return
        
        updated = archived_pairs.update(
            is_archived=False,
            archived_at=None,
            archive_reason='',
            is_active=True
        )
        
        messages.success(
            request,
            f"✅ Unarchived {updated} issue pairs - they will resume syncing"
        )
    
    unarchive_pairs.short_description = "📤 Unarchive selected pairs"
    
    # def trigger_manual_sync(self, request, queryset):
    #     """Trigger manual sync for selected issue pairs."""
    #     for issue_pair in queryset:
    #         if issue_pair.is_active:
    #             sync_issue_pair_task.delay(issue_pair.id)
    #             messages.success(request, f"Manual sync triggered for {issue_pair}")
    #         else:
    #             messages.warning(request, f"Skipped inactive issue pair: {issue_pair}")
    # trigger_manual_sync.short_description = "Trigger manual sync"
    
    def view_sync_logs(self, request, queryset):
        """View sync logs for selected issue pairs."""
        if queryset.count() == 1:
            issue_pair = queryset.first()
            url = reverse('admin:sync_service_synclog_changelist')
            return HttpResponseRedirect(f"{url}?issue_pair__id__exact={issue_pair.id}")
        else:
            messages.warning(request, "Please select only one issue pair to view logs.")
    view_sync_logs.short_description = "View sync logs"


# SyncedCommentRecord admin removed - model not implemented yet


@admin.register(SyncSchedule)
class SyncScheduleAdmin(ModelAdmin):
    list_display = ['project_mapping', 'interval_display', 'is_enabled', 'last_run_display', 'next_run_display', 'status_display']
    list_filter = ['is_enabled', 'interval_minutes', 'last_run_at']
    search_fields = ['project_mapping__name']
    readonly_fields = ['last_run_at', 'next_run_at', 'created_at', 'updated_at']
    actions = ['enable_schedules', 'disable_schedules', 'update_periodic_tasks', 'reset_overdue_schedules', 'sync_intervals_and_restart', 'restart_celery_beat_action']
    
    def save_model(self, request, obj, form, change):
        """Automatically create/update periodic tasks when schedule is saved."""
        # Check if interval changed
        interval_changed = False
        if change and 'interval_minutes' in form.changed_data:
            interval_changed = True
            old_interval = form.initial.get('interval_minutes')
            new_interval = obj.interval_minutes
            messages.info(request, f"ℹ️ Interval changed from {old_interval} to {new_interval} minutes")
        
        super().save_model(request, obj, form, change)
        
        # Import here to avoid circular imports
        from .tasks import setup_periodic_sync_tasks
        from django_celery_beat.models import PeriodicTask
        
        try:
            # Update periodic tasks
            result = setup_periodic_sync_tasks()
            
            if interval_changed:
                # Verify the periodic task was updated
                task_name = f"sync_mapping_{obj.project_mapping.id}"
                try:
                    periodic_task = PeriodicTask.objects.get(name=task_name)
                    if periodic_task.interval.every == obj.interval_minutes:
                        messages.success(request, f"✅ Schedule saved and Celery task updated to {obj.interval_minutes} minutes")
                        messages.warning(request, f"⚠️ Celery Beat restart recommended for immediate effect. Run: python manage.py update_schedule_intervals --restart-beat")
                    else:
                        messages.warning(request, f"⚠️ Periodic task interval mismatch. Run: python manage.py update_schedule_intervals --restart-beat")
                except PeriodicTask.DoesNotExist:
                    messages.warning(request, f"⚠️ Periodic task not found. Run: python manage.py update_schedule_intervals")
            else:
                messages.success(request, f"✅ Schedule saved and periodic tasks updated: {result}")
                
        except Exception as e:
            messages.error(request, f"❌ Failed to update periodic tasks: {e}")
            messages.info(request, f"💡 Try running: python manage.py update_schedule_intervals --restart-beat")
    
    def enable_schedules(self, request, queryset):
        """Enable selected sync schedules and their periodic tasks."""
        updated = queryset.update(is_enabled=True)
        
        from .tasks import setup_periodic_sync_tasks
        try:
            result = setup_periodic_sync_tasks()
            messages.success(request, f"✅ Enabled {updated} schedules and updated periodic tasks: {result}")
        except Exception as e:
            messages.error(request, f"❌ Failed to update periodic tasks: {e}")
    
    enable_schedules.short_description = "🟢 Enable selected schedules"
    
    def disable_schedules(self, request, queryset):
        """Disable selected sync schedules and their periodic tasks."""
        updated = queryset.update(is_enabled=False)
        
        from .tasks import setup_periodic_sync_tasks
        try:
            result = setup_periodic_sync_tasks()
            messages.success(request, f"✅ Disabled {updated} schedules and updated periodic tasks: {result}")
        except Exception as e:
            messages.error(request, f"❌ Failed to update periodic tasks: {e}")
    
    disable_schedules.short_description = "🔴 Disable selected schedules"
    
    def update_periodic_tasks(self, request, queryset):
        """Manually update periodic tasks for all schedules."""
        from .tasks import setup_periodic_sync_tasks
        try:
            result = setup_periodic_sync_tasks()
            messages.success(request, f"✅ Periodic tasks updated: {result}")
        except Exception as e:
            messages.error(request, f"❌ Failed to update periodic tasks: {e}")
    
    update_periodic_tasks.short_description = "🔄 Update periodic tasks"
    
    def reset_overdue_schedules(self, request, queryset):
        """Reset overdue schedules to run at next interval."""
        from django.utils import timezone
        from datetime import timedelta
        
        reset_count = 0
        for schedule in queryset:
            if schedule.is_enabled and schedule.next_run_at:
                now = timezone.now()
                if schedule.next_run_at < now:  # Overdue
                    schedule.next_run_at = now + timedelta(minutes=schedule.interval_minutes)
                    schedule.save()
                    reset_count += 1
        
        if reset_count > 0:
            messages.success(request, f"✅ Reset {reset_count} overdue schedules")
            # Also update periodic tasks
            from .tasks import setup_periodic_sync_tasks
            try:
                setup_periodic_sync_tasks()
                messages.success(request, "🔄 Periodic tasks updated")
            except Exception as e:
                messages.error(request, f"❌ Failed to update periodic tasks: {e}")
        else:
            messages.info(request, "ℹ️ No overdue schedules found")
    
    reset_overdue_schedules.short_description = "⏰ Reset overdue schedules"
    
    def sync_intervals_and_restart(self, request, queryset):
        """Synchronize schedule intervals with Celery tasks and restart beat."""
        from django_celery_beat.models import PeriodicTask
        from django.utils import timezone
        from datetime import timedelta
        import subprocess
        import os
        import signal
        
        updated_count = 0
        
        for schedule in queryset.filter(is_enabled=True):
            task_name = f"sync_mapping_{schedule.project_mapping.id}"
            
            try:
                periodic_task = PeriodicTask.objects.get(name=task_name)
                
                if periodic_task.interval.every != schedule.interval_minutes:
                    # Create new interval
                    from django_celery_beat.models import IntervalSchedule
                    new_interval, created = IntervalSchedule.objects.get_or_create(
                        every=schedule.interval_minutes,
                        period=IntervalSchedule.MINUTES,
                    )
                    
                    # Update periodic task
                    periodic_task.interval = new_interval
                    periodic_task.save()
                    
                    # Reset schedule next run time
                    schedule.next_run_at = timezone.now() + timedelta(minutes=schedule.interval_minutes)
                    schedule.save()
                    
                    updated_count += 1
                    
            except PeriodicTask.DoesNotExist:
                # Create missing periodic task
                from .tasks import setup_periodic_sync_tasks
                setup_periodic_sync_tasks()
                updated_count += 1
        
        if updated_count > 0:
            messages.success(request, f"✅ Updated {updated_count} schedule intervals")
            
            # Try to restart Celery Beat automatically
            try:
                from django.core.management import call_command
                from io import StringIO
                import sys
                
                # Capture command output
                old_stdout = sys.stdout
                sys.stdout = captured_output = StringIO()
                
                # Call the restart command
                call_command('restart_celery_beat', '--detach')
                
                # Restore stdout and get output
                sys.stdout = old_stdout
                output = captured_output.getvalue()
                
                if "SUCCESS" in output:
                    messages.success(request, "✅ Celery Beat restarted automatically!")
                    messages.info(request, "🔄 All schedule intervals are now active")
                else:
                    messages.warning(request, "⚠️ Automatic restart failed")
                    messages.info(request, "💡 Use the '🚀 Restart Celery Beat' action or contact administrator")
                    
            except Exception as e:
                messages.warning(request, f"⚠️ Could not restart Celery Beat automatically: {e}")
                messages.info(request, "💡 Use the '🚀 Restart Celery Beat (Production Safe)' action")
        else:
            messages.info(request, "ℹ️ All selected schedules are already synchronized")
    
    sync_intervals_and_restart.short_description = "🔄 Sync intervals & restart Celery Beat"
    
    def restart_celery_beat_action(self, request, queryset):
        """Restart Celery Beat process from admin panel."""
        from django.core.management import call_command
        from io import StringIO
        import sys
        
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
                messages.info(request, "🔄 All schedule intervals are now active with new settings")
            else:
                messages.error(request, f"❌ Failed to restart Celery Beat: {output}")
                messages.info(request, "💡 You may need to restart manually on the server")
                
        except Exception as e:
            messages.error(request, f"❌ Error restarting Celery Beat: {e}")
            messages.info(request, "💡 Please contact system administrator to restart Celery Beat")
    
    restart_celery_beat_action.short_description = "🚀 Restart Celery Beat (Production Safe)"
    
    def interval_display(self, obj):
        """Display interval in a friendly format."""
        if obj.interval_minutes < 60:
            return f"{obj.interval_minutes} min"
        elif obj.interval_minutes == 60:
            return "1 hour"
        else:
            hours = obj.interval_minutes // 60
            minutes = obj.interval_minutes % 60
            if minutes == 0:
                return f"{hours} hours"
            else:
                return f"{hours}h {minutes}m"
    
    interval_display.short_description = "Interval"
    
    def last_run_display(self, obj):
        """Display last run time in a friendly format."""
        if not obj.last_run_at:
            return format_html('<span style="color: gray;">Never</span>')
        
        from django.utils import timezone
        now = timezone.now()
        diff = now - obj.last_run_at
        
        if diff.total_seconds() < 60:
            return format_html('<span style="color: green;">Just now</span>')
        elif diff.total_seconds() < 3600:
            minutes = int(diff.total_seconds() // 60)
            return format_html('<span style="color: green;">{} min ago</span>', minutes)
        elif diff.total_seconds() < 86400:
            hours = int(diff.total_seconds() // 3600)
            return format_html('<span style="color: orange;">{} hours ago</span>', hours)
        else:
            days = int(diff.total_seconds() // 86400)
            return format_html('<span style="color: red;">{} days ago</span>', days)
    
    last_run_display.short_description = "Last Run"
    
    def next_run_display(self, obj):
        """Display next run time with real-time countdown."""
        if not obj.next_run_at:
            return format_html('<span style="color: gray;">Not scheduled</span>')
        
        # Include data attributes for JavaScript countdown
        next_run_iso = obj.next_run_at.isoformat()
        enabled = 'true' if obj.is_enabled else 'false'
        
        return format_html(
            '<div data-next-run="{}" data-enabled="{}">Loading...</div>',
            next_run_iso,
            enabled
        )
    
    next_run_display.short_description = "Next Run"
    
    def status_display(self, obj):
        """Display overall status of the schedule."""
        if not obj.is_enabled:
            return format_html('<span style="color: red;">🔴 Disabled</span>')
        
        if not obj.last_run_at:
            return format_html('<span style="color: orange;">🟡 Waiting</span>')
        
        from django.utils import timezone
        now = timezone.now()
        
        # Check if next run is overdue
        if obj.next_run_at and obj.next_run_at < now:
            return format_html('<span style="color: red;">⚠️ Overdue</span>')
        
        return format_html('<span style="color: green;">🟢 Active</span>')
    
    status_display.short_description = "Status"
    
    # def enable_schedules(self, request, queryset):
    #     """Enable selected sync schedules."""
    #     updated = queryset.update(is_enabled=True)
    #     messages.success(request, f"Enabled {updated} sync schedules")
    #     setup_periodic_sync_tasks.delay()
    # enable_schedules.short_description = "Enable selected schedules"
    
    # def disable_schedules(self, request, queryset):
    #     """Disable selected sync schedules."""
    #     updated = queryset.update(is_enabled=False)
    #     messages.success(request, f"Disabled {updated} sync schedules")
    #     setup_periodic_sync_tasks.delay()
    # disable_schedules.short_description = "Disable selected schedules"
    
    # def update_periodic_tasks(self, request, queryset):
    #     """Update Celery periodic tasks."""
    #     setup_periodic_sync_tasks.delay()
    #     messages.success(request, "Periodic tasks are being updated...")
    # update_periodic_tasks.short_description = "Update periodic tasks"
    
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        # Update next run time
        if obj.is_enabled and not obj.next_run_at:
            obj.next_run_at = timezone.now()
            obj.save()
        # Update periodic tasks - disabled for minimal setup
        # setup_periodic_sync_tasks.delay()


@admin.register(SyncLog)
class SyncLogAdmin(ModelAdmin):
    list_display = ['operation_type', 'direction', 'source_issue_key', 'destination_issue_key', 'success', 'created_at']
    list_filter = ['operation_type', 'direction', 'success', 'created_at', 'http_status']
    search_fields = ['source_issue_key', 'destination_issue_key', 'error_message']
    readonly_fields = ['created_at']
    date_hierarchy = 'created_at'
    
    fieldsets = (
        (None, {
            'fields': ('operation_type', 'direction', 'success', 'created_at')
        }),
        ('Issue Information', {
            'fields': ('project_mapping', 'issue_pair', 'source_issue_key', 'destination_issue_key')
        }),
        ('Response Details', {
            'fields': ('http_status', 'error_message'),
            'classes': ('collapse',)
        }),
        ('Payload', {
            'fields': ('payload',),
            'classes': ('collapse',)
        }),
    )
    
    def has_add_permission(self, request):
        """Prevent manual creation of sync logs."""
        return False
    
    def has_change_permission(self, request, obj=None):
        """Make sync logs read-only."""
        return False


@admin.register(AutoArchiveConfig)
class AutoArchiveConfigAdmin(ModelAdmin):
    list_display = ['name', 'project_mapping', 'archive_after_days', 'get_done_statuses_display', 'is_enabled', 'last_run_display']
    list_filter = ['is_enabled', 'archive_after_days', 'last_run_at', 'created_at']
    search_fields = ['name', 'project_mapping__name']
    readonly_fields = ['last_run_at', 'created_at', 'updated_at']
    actions = ['run_archive_now', 'enable_configs', 'disable_configs']
    
    fieldsets = (
        ('Basic Configuration', {
            'fields': ('name', 'project_mapping', 'is_enabled'),
            'description': (
                '<strong>🗃️ Auto-Archive Configuration:</strong><br>'
                '<strong>Name:</strong> Descriptive name for this archive configuration<br>'
                '<strong>Project Mapping:</strong> The project mapping this configuration applies to<br>'
                '<strong>Enabled:</strong> Whether auto-archiving is active for this configuration'
            )
        }),
        ('Archive Rules', {
            'fields': ('done_statuses', 'archive_after_days'),
            'description': (
                '<strong>📋 Archive Rules:</strong><br>'
                '<strong>Done Statuses:</strong> JSON list of status names considered "done" (e.g., ["Done", "Closed", "Resolved"])<br>'
                '<strong>Archive After Days:</strong> Number of days after both issues reach done status before archiving<br>'
                '<em>💡 Example: If both issues are "Done" for 10 days, they will be archived and no longer synced</em>'
            )
        }),
        ('Status & History', {
            'fields': ('last_run_at', 'created_at', 'updated_at'),
            'classes': ('collapse',),
            'description': 'Track when this configuration was last run and created.'
        }),
    )
    
    def run_archive_now(self, request, queryset):
        """Run auto-archive process for selected configurations."""
        from .services.sync_service import SyncService
        
        sync_service = SyncService()
        total_archived = 0
        total_errors = 0
        
        for config in queryset:
            if not config.is_enabled:
                messages.warning(request, f"Skipped disabled configuration: {config.name}")
                continue
            
            try:
                results = sync_service.check_and_archive_done_issues(config)
                total_archived += results['archived_pairs']
                total_errors += results['errors']
                
                if results['archived_pairs'] > 0:
                    messages.success(
                        request,
                        f"✅ {config.name}: Archived {results['archived_pairs']} issue pairs"
                    )
                else:
                    messages.info(
                        request,
                        f"ℹ️ {config.name}: No issue pairs ready for archiving (checked {results['checked_pairs']})"
                    )
                
            except Exception as e:
                total_errors += 1
                messages.error(
                    request,
                    f"❌ Error running archive for {config.name}: {str(e)}"
                )
        
        if total_archived > 0:
            messages.success(request, f"🎉 Total archived: {total_archived} issue pairs")
        if total_errors > 0:
            messages.error(request, f"⚠️ Total errors: {total_errors}")
    
    run_archive_now.short_description = "🗃️ Run auto-archive now"
    
    def enable_configs(self, request, queryset):
        """Enable selected auto-archive configurations."""
        updated = queryset.update(is_enabled=True)
        messages.success(request, f"✅ Enabled {updated} auto-archive configurations")
    
    enable_configs.short_description = "🟢 Enable selected configurations"
    
    def disable_configs(self, request, queryset):
        """Disable selected auto-archive configurations."""
        updated = queryset.update(is_enabled=False)
        messages.success(request, f"🔴 Disabled {updated} auto-archive configurations")
    
    disable_configs.short_description = "🔴 Disable selected configurations"
    
    def last_run_display(self, obj):
        """Display last run timestamp in a friendly format."""
        if not obj.last_run_at:
            return format_html('<span style="color: gray;">Never</span>')
        
        from django.utils import timezone
        now = timezone.now()
        diff = now - obj.last_run_at
        
        if diff.days > 0:
            return format_html(
                '<span style="color: orange;">{} days ago</span>',
                diff.days
            )
        elif diff.seconds > 3600:
            hours = diff.seconds // 3600
            return format_html(
                '<span style="color: blue;">{} hours ago</span>',
                hours
            )
        elif diff.seconds > 60:
            minutes = diff.seconds // 60
            return format_html(
                '<span style="color: green;">{} min ago</span>',
                minutes
            )
        else:
            return format_html(
                '<span style="color: green;">Just now</span>'
            )
    
    last_run_display.short_description = "Last Run"
    
    def get_done_statuses_display(self, obj):
        """Display done statuses in a readable format."""
        if not obj.done_statuses:
            return format_html('<span style="color: red;">⚠️ Not configured</span>')
        
        statuses = ", ".join(obj.done_statuses)
        if len(statuses) > 50:
            statuses = statuses[:47] + "..."
        
        return format_html(
            '<span style="color: green;" title="{}">{}</span>',
            ", ".join(obj.done_statuses),
            statuses
        )
    
    get_done_statuses_display.short_description = "Done Statuses"


# Customize admin site
admin.site.site_header = "Jira Sync Service Administration"
admin.site.site_title = "Jira Sync Admin"
admin.site.index_title = "Welcome to Jira Sync Service Administration"
