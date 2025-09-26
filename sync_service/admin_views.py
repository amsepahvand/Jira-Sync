"""
Custom admin views for the sync service.
"""
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from django.db.models import Count, Q
from django.utils import timezone
from datetime import timedelta
from .models import (
    JiraInstance, Project, ProjectMapping, IssuePair, 
    SyncLog, StatusMapping, SyncSchedule
)


@staff_member_required
def admin_dashboard(request):
    """Custom admin dashboard with sync statistics."""
    
    # Get current time for date calculations
    now = timezone.now()
    last_24h = now - timedelta(hours=24)
    last_7d = now - timedelta(days=7)
    
    # Basic counts
    stats = {
        'jira_instances': {
            'total': JiraInstance.objects.count(),
            'active': JiraInstance.objects.filter(is_active=True).count(),
        },
        'projects': {
            'total': Project.objects.count(),
            'active': Project.objects.filter(is_active=True).count(),
        },
        'project_mappings': {
            'total': ProjectMapping.objects.count(),
            'active': ProjectMapping.objects.filter(is_active=True).count(),
            'with_comment_sync': ProjectMapping.objects.filter(sync_comments=True).count(),
            'with_status_sync': ProjectMapping.objects.filter(sync_status=True).count(),
        },
        'issue_pairs': {
            'total': IssuePair.objects.count(),
            'active': IssuePair.objects.filter(is_active=True).count(),
            'synced_24h': IssuePair.objects.filter(last_synced_at__gte=last_24h).count(),
            'never_synced': IssuePair.objects.filter(last_synced_at__isnull=True).count(),
        },
        'status_mappings': {
            'total': StatusMapping.objects.count(),
            'active': StatusMapping.objects.filter(is_active=True).count(),
        },
        'sync_logs': {
            'total': SyncLog.objects.count(),
            'last_24h': SyncLog.objects.filter(created_at__gte=last_24h).count(),
            'last_7d': SyncLog.objects.filter(created_at__gte=last_7d).count(),
            'successful_24h': SyncLog.objects.filter(
                created_at__gte=last_24h, success=True
            ).count(),
            'failed_24h': SyncLog.objects.filter(
                created_at__gte=last_24h, success=False
            ).count(),
        }
    }
    
    # Recent sync logs
    recent_logs = SyncLog.objects.select_related(
        'project_mapping', 'issue_pair'
    ).order_by('-created_at')[:10]
    
    # Sync schedules
    schedules = SyncSchedule.objects.select_related('project_mapping').filter(
        is_enabled=True
    ).order_by('next_run_at')[:5]
    
    # Issue pairs that need attention
    issue_pairs_needing_attention = IssuePair.objects.filter(
        Q(last_synced_at__isnull=True) | 
        Q(last_synced_at__lt=last_7d),
        is_active=True
    ).select_related('project_mapping')[:5]
    
    # Jira instances connection status
    jira_instances = JiraInstance.objects.filter(is_active=True)
    
    context = {
        'title': 'Jira Sync Dashboard',
        'stats': stats,
        'recent_logs': recent_logs,
        'schedules': schedules,
        'issue_pairs_needing_attention': issue_pairs_needing_attention,
        'jira_instances': jira_instances,
        'last_24h': last_24h,
        'last_7d': last_7d,
    }
    
    return render(request, 'admin/sync_service/dashboard.html', context)
