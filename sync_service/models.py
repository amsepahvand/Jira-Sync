"""
Django models for the Jira sync service.
"""
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
# from django_cryptography.fields import encrypt  # Disabled for minimal setup
import json


class JiraInstance(models.Model):
    """
    Represents a Jira instance (Cloud or Server).
    """
    AUTH_CHOICES = [
        ('api_token', 'API Token'),
        ('basic', 'Basic Auth'),
    ]
    
    name = models.CharField(max_length=100, unique=True, help_text="Friendly name for this Jira instance")
    base_url = models.URLField(help_text="Base URL of the Jira instance (e.g., https://company.atlassian.net)")
    auth_method = models.CharField(max_length=20, choices=AUTH_CHOICES, default='api_token')
    username = models.CharField(max_length=100, help_text="Username or email for authentication")
    # Credentials field (use encrypted field in production)
    credentials = models.TextField(help_text="API token or password")
    webhook_secret = models.CharField(
        max_length=255, 
        blank=True, 
        help_text="Shared secret for webhook validation"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['name']
    
    def __str__(self):
        return f"{self.name} ({self.base_url})"


class Project(models.Model):
    """
    Represents a project within a Jira instance.
    """
    jira_instance = models.ForeignKey(JiraInstance, on_delete=models.CASCADE, related_name='projects')
    key = models.CharField(max_length=50, help_text="Project key (e.g., PROJ)")
    name = models.CharField(max_length=200, help_text="Project name")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = ['jira_instance', 'key']
        ordering = ['jira_instance__name', 'key']
    
    def __str__(self):
        return f"{self.jira_instance.name} - {self.key} ({self.name})"


class ProjectMapping(models.Model):
    """
    Maps source projects to a destination project for synchronization.
    """
    name = models.CharField(max_length=100, help_text="Friendly name for this mapping")
    destination_project = models.ForeignKey(
        Project, 
        on_delete=models.CASCADE, 
        related_name='destination_mappings'
    )
    source_projects = models.ManyToManyField(
        Project, 
        related_name='source_mappings',
        help_text="Source projects that will sync to the destination"
    )
    is_active = models.BooleanField(default=True)
    sync_comments = models.BooleanField(default=True, help_text="Enable comment synchronization")
    sync_status = models.BooleanField(default=True, help_text="Enable status synchronization")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['name']
    
    def __str__(self):
        return f"{self.name} -> {self.destination_project}"


class StatusMapping(models.Model):
    """
    Maps status values between source and destination projects with explicit direction control and priority.
    """
    DIRECTION_CHOICES = [
        ('source_to_dest', 'Source → Destination'),
        ('dest_to_source', 'Destination → Source'),
    ]
    
    PRIORITY_CHOICES = [
        (1, 'Highest Priority'),
        (2, 'High Priority'),
        (3, 'Medium Priority'),
        (4, 'Low Priority'),
        (5, 'Lowest Priority'),
    ]
    
    project_mapping = models.ForeignKey(
        ProjectMapping, 
        on_delete=models.CASCADE, 
        related_name='status_mappings'
    )
    source_status = models.CharField(max_length=100, help_text="Status name in the source project")
    destination_status = models.CharField(max_length=100, help_text="Status name in the destination project")
    direction = models.CharField(
        max_length=20, 
        choices=DIRECTION_CHOICES, 
        default='source_to_dest',
        help_text="Direction of status synchronization"
    )
    priority = models.IntegerField(
        choices=PRIORITY_CHOICES,
        default=3,
        help_text="Priority level - lower numbers = higher priority (1 = highest, 5 = lowest)"
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['project_mapping', 'source_status', 'destination_status', 'direction']
        ordering = ['project_mapping', 'priority', 'direction', 'source_status']
    
    def __str__(self):
        direction_symbol = "→" if self.direction == 'source_to_dest' else "←"
        priority_display = f"P{self.priority}"
        if self.direction == 'source_to_dest':
            return f"{self.project_mapping.name}: {self.source_status} {direction_symbol} {self.destination_status} ({priority_display})"
        else:
            return f"{self.project_mapping.name}: {self.destination_status} {direction_symbol} {self.source_status} ({priority_display})"
    
    def get_from_status(self):
        """Get the 'from' status based on direction."""
        return self.source_status if self.direction == 'source_to_dest' else self.destination_status
    
    def get_to_status(self):
        """Get the 'to' status based on direction."""
        return self.destination_status if self.direction == 'source_to_dest' else self.source_status
    
    def get_from_project_type(self):
        """Get which project type this mapping applies from."""
        return 'source' if self.direction == 'source_to_dest' else 'destination'
    
    def get_to_project_type(self):
        """Get which project type this mapping applies to."""
        return 'destination' if self.direction == 'source_to_dest' else 'source'


class AutoIssueCreationRule(models.Model):
    """
    Defines rules for automatic issue creation when webhooks are received.
    Maps source project keys to destination projects for automatic issue creation.
    """
    name = models.CharField(max_length=200, help_text="Descriptive name for this creation rule")
    source_project_key = models.CharField(
        max_length=50, 
        help_text="Source project key that triggers automatic creation (e.g., 'SRC', 'DEV')"
    )
    destination_jira_instance = models.ForeignKey(
        JiraInstance,
        on_delete=models.CASCADE,
        related_name='auto_creation_rules',
        help_text="Destination Jira instance where issues will be created"
    )
    destination_project_key = models.CharField(
        max_length=50,
        help_text="Destination project key where issues will be created (e.g., 'DST', 'PROD')"
    )
    issue_type_mapping = models.JSONField(
        default=dict,
        blank=True,
        help_text="Map source issue types to destination issue types (JSON format)"
    )
    field_mappings = models.JSONField(
        default=dict,
        blank=True,
        help_text="Custom field mappings for issue creation (JSON format)"
    )
    summary_template = models.CharField(
        max_length=500,
        default="{source_key} {source_summary}",
        help_text="Template for destination issue summary. Use {source_key}, {source_summary}, etc."
    )
    description_template = models.TextField(
        default="{source_description}\n\n---\nSource Issue: {source_url}",
        help_text="Template for destination issue description. Use {source_description}, {source_url}, etc."
    )
    
    # Sync Configuration
    enable_comment_sync = models.BooleanField(
        default=True,
        help_text="Enable automatic comment synchronization between source and destination issues"
    )
    enable_status_sync = models.BooleanField(
        default=True,
        help_text="Enable automatic status synchronization between source and destination issues"
    )
    sync_direction = models.CharField(
        max_length=20,
        choices=[
            ('source_to_dest', 'Source → Destination Only'),
            ('bidirectional', 'Bidirectional Sync'),
        ],
        default='source_to_dest',
        help_text="Direction of synchronization"
    )
    
    # ProjectMapping Selection (will be required)
    project_mapping = models.ForeignKey(
        'ProjectMapping',
        on_delete=models.CASCADE,
        related_name='auto_creation_rules',
        null=True,
        blank=True,
        help_text="Select an existing ProjectMapping that defines sync behavior for created issue pairs"
    )
    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = ['source_project_key', 'destination_jira_instance', 'destination_project_key']
        ordering = ['source_project_key', 'destination_project_key']
    
    def __str__(self):
        return f"{self.name}: {self.source_project_key} → {self.destination_jira_instance.name}/{self.destination_project_key}"
    
    def get_mapped_issue_type(self, source_issue_type: str) -> str:
        """Get the mapped destination issue type for a source issue type."""
        if self.issue_type_mapping and source_issue_type in self.issue_type_mapping:
            return self.issue_type_mapping[source_issue_type]
        return source_issue_type  # Default to same type
    
    def format_summary(self, source_data: dict) -> str:
        """Format the destination issue summary using the template."""
        return self.summary_template.format(
            source_key=source_data.get('key', ''),
            source_summary=source_data.get('fields', {}).get('summary', ''),
            source_project=source_data.get('fields', {}).get('project', {}).get('key', ''),
        )
    
    def format_description(self, source_data: dict, source_url: str) -> str:
        """Format the destination issue description using the template."""
        return self.description_template.format(
            source_description=source_data.get('fields', {}).get('description', ''),
            source_url=source_url,
            source_key=source_data.get('key', ''),
            source_project=source_data.get('fields', {}).get('project', {}).get('key', ''),
        )
    
    def validate_project_mapping_compatibility(self):
        """Validate that the selected ProjectMapping is compatible with this rule."""
        if not self.project_mapping:
            raise ValueError("ProjectMapping is required for AutoIssueCreationRule")
        
        # Check if destination project matches
        if self.project_mapping.destination_project.key != self.destination_project_key:
            raise ValueError(
                f"ProjectMapping destination project '{self.project_mapping.destination_project.key}' "
                f"does not match rule destination project '{self.destination_project_key}'"
            )
        
        # Check if destination Jira instance matches
        if self.project_mapping.destination_project.jira_instance != self.destination_jira_instance:
            raise ValueError(
                f"ProjectMapping destination Jira instance does not match rule destination Jira instance"
            )
        
        # Check if source project exists in the mapping
        source_project_keys = [p.key for p in self.project_mapping.source_projects.all()]
        if self.source_project_key not in source_project_keys:
            raise ValueError(
                f"Source project '{self.source_project_key}' is not included in the selected ProjectMapping. "
                f"Available source projects: {', '.join(source_project_keys)}"
            )
        
        return True


class IssuePair(models.Model):
    """
    Represents a pair of synchronized issues between source and destination.
    """
    project_mapping = models.ForeignKey(
        ProjectMapping, 
        on_delete=models.CASCADE, 
        related_name='issue_pairs',
        null=True,
        blank=True,
        help_text="Project mapping (optional for rule-based creation)"
    )
    auto_creation_rule = models.ForeignKey(
        AutoIssueCreationRule,
        on_delete=models.SET_NULL,
        related_name='issue_pairs',
        null=True,
        blank=True,
        help_text="Auto creation rule used to create this pair (if applicable)"
    )
    source_issue_key = models.CharField(max_length=50, help_text="Source issue key (e.g., SRC-123)")
    destination_issue_key = models.CharField(max_length=50, help_text="Destination issue key (e.g., DEST-456)")
    source_issue_id = models.CharField(max_length=50, help_text="Source issue ID")
    destination_issue_id = models.CharField(max_length=50, help_text="Destination issue ID")
    is_active = models.BooleanField(default=True)
    is_archived = models.BooleanField(
        default=False,
        help_text="Whether this issue pair has been archived (no longer synced)"
    )
    archived_at = models.DateTimeField(
        null=True, 
        blank=True,
        help_text="When this issue pair was archived"
    )
    both_done_since = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When both issues first reached 'done' status (used for archive calculation)"
    )
    archive_reason = models.CharField(
        max_length=200,
        blank=True,
        help_text="Reason why this issue pair was archived"
    )
    last_synced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        unique_together = [
            ['project_mapping', 'source_issue_key'],
            ['project_mapping', 'destination_issue_key']
        ]
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.source_issue_key} <-> {self.destination_issue_key}"


class SyncedCommentRecord(models.Model):
    """
    Tracks synced comments to prevent duplication and loops.
    """
    issue_pair = models.ForeignKey(IssuePair, on_delete=models.CASCADE, related_name='synced_comments')
    original_comment_id = models.CharField(max_length=50, help_text="ID of the original comment")
    synced_comment_id = models.CharField(max_length=50, help_text="ID of the synced comment")
    direction = models.CharField(
        max_length=20, 
        choices=[
            ('source_to_dest', 'Source to Destination'),
            ('dest_to_source', 'Destination to Source')
        ]
    )
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['issue_pair', 'original_comment_id', 'direction']
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.issue_pair} - Comment {self.original_comment_id} ({self.direction})"


class SyncSchedule(models.Model):
    """
    Defines sync schedules for project mappings.
    """
    project_mapping = models.OneToOneField(
        ProjectMapping, 
        on_delete=models.CASCADE, 
        related_name='sync_schedule'
    )
    interval_minutes = models.IntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(1440)],
        default=60,
        help_text="Sync interval in minutes (1-1440)"
    )
    is_enabled = models.BooleanField(default=True)
    last_run_at = models.DateTimeField(null=True, blank=True)
    next_run_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def save(self, *args, **kwargs):
        from datetime import timedelta
        
        # Calculate next_run_at based on interval
        if not self.next_run_at or not self.pk:
            # For new schedules, start from now + interval
            self.next_run_at = timezone.now() + timedelta(minutes=self.interval_minutes)
        
        super().save(*args, **kwargs)
    
    def calculate_next_run(self):
        """Calculate the next run time based on current time and interval."""
        from datetime import timedelta
        return timezone.now() + timedelta(minutes=self.interval_minutes)
    
    def update_after_run(self):
        """Update timestamps after a successful sync run."""
        from datetime import timedelta
        self.last_run_at = timezone.now()
        self.next_run_at = self.last_run_at + timedelta(minutes=self.interval_minutes)
        self.save()
    
    def __str__(self):
        return f"{self.project_mapping.name} - Every {self.interval_minutes}min"


class AutoArchiveConfig(models.Model):
    """
    Configuration for auto-archiving issue pairs that have been in "done" status.
    """
    name = models.CharField(max_length=100, help_text="Friendly name for this archive configuration")
    project_mapping = models.OneToOneField(
        ProjectMapping,
        on_delete=models.CASCADE,
        related_name='auto_archive_config',
        help_text="Project mapping this archive configuration applies to"
    )
    done_statuses = models.JSONField(
        default=list,
        help_text="List of status names that are considered 'done' (e.g., ['Done', 'Closed', 'Resolved'])"
    )
    archive_after_days = models.IntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(365)],
        default=10,
        help_text="Number of days after both issues are in 'done' status before archiving (1-365 days)"
    )
    is_enabled = models.BooleanField(
        default=True,
        help_text="Whether auto-archiving is enabled for this configuration"
    )
    last_run_at = models.DateTimeField(
        null=True, 
        blank=True,
        help_text="When the archive process was last run for this configuration"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['project_mapping__name']
        verbose_name = "Auto Archive Configuration"
        verbose_name_plural = "Auto Archive Configurations"
    
    def __str__(self):
        return f"{self.name} - Archive after {self.archive_after_days} days"
    
    def get_done_statuses_display(self):
        """Get a formatted display of done statuses."""
        if not self.done_statuses:
            return "No done statuses configured"
        return ", ".join(self.done_statuses)


class SyncLog(models.Model):
    """
    Logs all sync operations for audit and debugging.
    """
    OPERATION_CHOICES = [
        ('issue_create', 'Issue Creation'),
        ('comment_sync', 'Comment Sync'),
        ('status_sync', 'Status Sync'),
        ('manual_sync', 'Manual Sync'),
        ('scheduled_sync', 'Scheduled Sync'),
        ('auto_archive', 'Auto Archive'),
    ]
    
    DIRECTION_CHOICES = [
        ('source_to_dest', 'Source to Destination'),
        ('dest_to_source', 'Destination to Source'),
        ('bidirectional', 'Bidirectional'),
    ]
    
    operation_type = models.CharField(max_length=20, choices=OPERATION_CHOICES)
    direction = models.CharField(max_length=20, choices=DIRECTION_CHOICES, default='source_to_dest')
    project_mapping = models.ForeignKey(
        ProjectMapping, 
        on_delete=models.CASCADE, 
        related_name='sync_logs',
        null=True, blank=True
    )
    issue_pair = models.ForeignKey(
        IssuePair, 
        on_delete=models.CASCADE, 
        related_name='sync_logs',
        null=True, blank=True
    )
    source_issue_key = models.CharField(max_length=50, blank=True)
    destination_issue_key = models.CharField(max_length=50, blank=True)
    success = models.BooleanField(default=False)
    http_status = models.IntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['operation_type', 'success']),
            models.Index(fields=['created_at']),
            models.Index(fields=['source_issue_key']),
            models.Index(fields=['destination_issue_key']),
        ]
    
    def __str__(self):
        status = "✓" if self.success else "✗"
        return f"{status} {self.get_operation_type_display()} - {self.created_at.strftime('%Y-%m-%d %H:%M')}"
