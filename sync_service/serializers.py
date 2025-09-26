"""
DRF serializers for the sync service API.
"""
from rest_framework import serializers
from .models import (
    JiraInstance, Project, ProjectMapping, StatusMapping,
    IssuePair, SyncLog, SyncSchedule
)


class JiraInstanceSerializer(serializers.ModelSerializer):
    """Serializer for JiraInstance model."""
    
    class Meta:
        model = JiraInstance
        fields = ['id', 'name', 'base_url', 'auth_method', 'username', 'is_active', 'created_at']
        read_only_fields = ['id', 'created_at']


class ProjectSerializer(serializers.ModelSerializer):
    """Serializer for Project model."""
    jira_instance_name = serializers.CharField(source='jira_instance.name', read_only=True)
    
    class Meta:
        model = Project
        fields = ['id', 'key', 'name', 'jira_instance', 'jira_instance_name', 'is_active', 'created_at']
        read_only_fields = ['id', 'created_at']


class StatusMappingSerializer(serializers.ModelSerializer):
    """Serializer for StatusMapping model."""
    
    class Meta:
        model = StatusMapping
        fields = ['id', 'source_status', 'destination_status', 'is_active', 'created_at']
        read_only_fields = ['id', 'created_at']


class ProjectMappingSerializer(serializers.ModelSerializer):
    """Serializer for ProjectMapping model."""
    destination_project_detail = ProjectSerializer(source='destination_project', read_only=True)
    source_projects_detail = ProjectSerializer(source='source_projects', many=True, read_only=True)
    status_mappings = StatusMappingSerializer(many=True, read_only=True)
    
    class Meta:
        model = ProjectMapping
        fields = [
            'id', 'name', 'destination_project', 'destination_project_detail',
            'source_projects', 'source_projects_detail', 'status_mappings',
            'is_active', 'sync_comments', 'sync_status', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']


class IssuePairSerializer(serializers.ModelSerializer):
    """Serializer for IssuePair model."""
    project_mapping_name = serializers.CharField(source='project_mapping.name', read_only=True)
    
    class Meta:
        model = IssuePair
        fields = [
            'id', 'project_mapping', 'project_mapping_name',
            'source_issue_key', 'destination_issue_key',
            'source_issue_id', 'destination_issue_id',
            'is_active', 'last_synced_at', 'created_at'
        ]
        read_only_fields = ['id', 'created_at', 'last_synced_at']


class SyncLogSerializer(serializers.ModelSerializer):
    """Serializer for SyncLog model."""
    project_mapping_name = serializers.CharField(source='project_mapping.name', read_only=True)
    operation_type_display = serializers.CharField(source='get_operation_type_display', read_only=True)
    direction_display = serializers.CharField(source='get_direction_display', read_only=True)
    
    class Meta:
        model = SyncLog
        fields = [
            'id', 'operation_type', 'operation_type_display',
            'direction', 'direction_display',
            'project_mapping', 'project_mapping_name',
            'issue_pair', 'source_issue_key', 'destination_issue_key',
            'success', 'http_status', 'error_message', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']


class SyncScheduleSerializer(serializers.ModelSerializer):
    """Serializer for SyncSchedule model."""
    project_mapping_name = serializers.CharField(source='project_mapping.name', read_only=True)
    
    class Meta:
        model = SyncSchedule
        fields = [
            'id', 'project_mapping', 'project_mapping_name',
            'interval_minutes', 'is_enabled',
            'last_run_at', 'next_run_at', 'created_at'
        ]
        read_only_fields = ['id', 'last_run_at', 'next_run_at', 'created_at']


class JiraIssuePreviewSerializer(serializers.Serializer):
    """Serializer for Jira issue preview data."""
    id = serializers.CharField()
    key = serializers.CharField()
    summary = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    status = serializers.CharField()
    issue_type = serializers.CharField()
    project_key = serializers.CharField()
    created = serializers.DateTimeField()
    updated = serializers.DateTimeField()
    url = serializers.URLField()


class ManualSyncRequestSerializer(serializers.Serializer):
    """Serializer for manual sync requests."""
    SYNC_TYPE_CHOICES = [
        ('mapping', 'Project Mapping'),
        ('issue_pair', 'Issue Pair'),
    ]
    
    sync_type = serializers.ChoiceField(choices=SYNC_TYPE_CHOICES)
    mapping_id = serializers.IntegerField(required=False, help_text="Required when sync_type is 'mapping'")
    issue_pair_id = serializers.IntegerField(required=False, help_text="Required when sync_type is 'issue_pair'")
    
    def validate(self, data):
        sync_type = data.get('sync_type')
        
        if sync_type == 'mapping' and not data.get('mapping_id'):
            raise serializers.ValidationError("mapping_id is required when sync_type is 'mapping'")
        
        if sync_type == 'issue_pair' and not data.get('issue_pair_id'):
            raise serializers.ValidationError("issue_pair_id is required when sync_type is 'issue_pair'")
        
        return data


class ManualSyncResponseSerializer(serializers.Serializer):
    """Serializer for manual sync response."""
    message = serializers.CharField()
    task_id = serializers.CharField()
    sync_type = serializers.CharField()
    target_id = serializers.IntegerField()


class SyncResultsSerializer(serializers.Serializer):
    """Serializer for sync operation results."""
    comments_synced = serializers.IntegerField(default=0)
    statuses_synced = serializers.IntegerField(default=0)
    errors = serializers.IntegerField(default=0)
    issue_pairs_processed = serializers.IntegerField(default=0)
    success = serializers.BooleanField(default=True)
