"""
URL Directory view for showing all available URLs in the project.
"""
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from django.urls import reverse
from django.conf import settings
import re


def get_base_url(request):
    """Get the base URL dynamically based on the request."""
    scheme = 'https' if request.is_secure() else 'http'
    host = request.get_host()
    return f"{scheme}://{host}"


def get_all_project_urls():
    """Get all URLs defined in the project with descriptions."""
    urls = [
        # Admin URLs
        {
            'name': 'Django Admin',
            'path': '/admin/',
            'description': 'Main Django administration interface. Login with admin/admin123 to manage all aspects of the Jira sync service.',
            'category': 'Admin',
            'icon': '🔧',
            'features': [
                'User management',
                'Model administration',
                'System configuration',
                'Data management'
            ]
        },
        {
            'name': 'Jira Sync Dashboard',
            'path': '/api/admin/dashboard/',
            'description': 'Custom dashboard showing sync statistics, recent activities, and system health. Overview of all sync operations.',
            'category': 'Admin',
            'icon': '📊',
            'features': [
                'Sync statistics',
                'Recent sync logs',
                'Active schedules',
                'System health metrics'
            ]
        },
        {
            'name': 'Celery Management',
            'path': '/admin/celery-management/',
            'description': 'Production-safe Celery Beat management. Change sync intervals and restart services without command line access.',
            'category': 'Admin',
            'icon': '🔄',
            'features': [
                'View Celery process status',
                'Sync schedule intervals',
                'Restart Celery Beat',
                'Real-time status monitoring'
            ]
        },
        
        # Model Admin URLs
        {
            'name': 'Jira Instances',
            'path': '/admin/sync_service/jirainstance/',
            'description': 'Configure Jira server connections. Add multiple Jira instances with authentication details.',
            'category': 'Configuration',
            'icon': '🌐',
            'features': [
                'Add Jira servers',
                'Configure authentication',
                'Test connections',
                'Manage API credentials'
            ]
        },
        {
            'name': 'Projects',
            'path': '/admin/sync_service/project/',
            'description': 'Manage Jira projects from different instances. Define source and destination projects for synchronization.',
            'category': 'Configuration',
            'icon': '📁',
            'features': [
                'Add projects from Jira instances',
                'Set project keys',
                'Configure project settings',
                'Enable/disable projects'
            ]
        },
        {
            'name': 'Project Mappings',
            'path': '/admin/sync_service/projectmapping/',
            'description': 'Create mappings between source and destination projects. Configure sync settings and field mappings.',
            'category': 'Configuration',
            'icon': '🔗',
            'features': [
                'Map source to destination projects',
                'Configure sync settings',
                'Enable comment/status sync',
                'Set sync direction'
            ]
        },
        {
            'name': 'Status Mappings',
            'path': '/admin/sync_service/statusmapping/',
            'description': 'Map status transitions between Jira instances. Define how statuses should be synchronized.',
            'category': 'Configuration',
            'icon': '📊',
            'features': [
                'Map status transitions',
                'Set priority levels',
                'Configure bidirectional mapping',
                'Handle status conflicts'
            ]
        },
        {
            'name': 'Issue Pairs',
            'path': '/admin/sync_service/issuepair/',
            'description': 'View and manage synchronized issue pairs. Monitor sync status and troubleshoot issues.',
            'category': 'Monitoring',
            'icon': '🔄',
            'features': [
                'View all issue pairs',
                'Check sync status',
                'Manual sync triggers',
                'Sync history'
            ]
        },
        {
            'name': 'Sync Schedules',
            'path': '/admin/sync_service/syncschedule/',
            'description': 'Configure automatic sync schedules. Set intervals and manage periodic synchronization.',
            'category': 'Automation',
            'icon': '⏰',
            'features': [
                'Set sync intervals',
                'Enable/disable schedules',
                'Real-time countdown timers',
                'Schedule management actions'
            ]
        },
        {
            'name': 'Auto Issue Creation Rules',
            'path': '/admin/sync_service/autoissuecreationrule/',
            'description': 'Configure automatic issue creation rules. Set up webhook-triggered issue creation between Jira instances.',
            'category': 'Automation',
            'icon': '🚀',
            'features': [
                'Webhook-based creation',
                'Project mapping integration',
                'Automatic sync setup',
                'Rule management'
            ]
        },
        {
            'name': 'Sync Logs',
            'path': '/admin/sync_service/synclog/',
            'description': 'View detailed sync operation logs. Monitor sync activities and troubleshoot issues.',
            'category': 'Monitoring',
            'icon': '📝',
            'features': [
                'Detailed sync logs',
                'Error tracking',
                'Performance metrics',
                'Audit trail'
            ]
        },
        
        # API URLs
        {
            'name': 'API Root',
            'path': '/api/',
            'description': 'REST API root endpoint. Access all API resources programmatically.',
            'category': 'API',
            'icon': '🔌',
            'features': [
                'RESTful API access',
                'JSON responses',
                'CRUD operations',
                'Programmatic access'
            ]
        },
        {
            'name': 'API Documentation',
            'path': '/swagger/',
            'description': 'Interactive API documentation with Swagger UI. Test API endpoints and view schemas.',
            'category': 'API',
            'icon': '📚',
            'features': [
                'Interactive documentation',
                'API testing interface',
                'Schema definitions',
                'Example requests/responses'
            ]
        },
        {
            'name': 'API Schema',
            'path': '/api/schema/',
            'description': 'OpenAPI schema definition. Machine-readable API specification.',
            'category': 'API',
            'icon': '📋',
            'features': [
                'OpenAPI 3.0 schema',
                'Machine-readable format',
                'API specification',
                'Integration support'
            ]
        },
        {
            'name': 'Jira Preview API',
            'path': '/api/jira/preview/',
            'description': 'Preview Jira issues and projects before creating mappings. Test connections and browse data.',
            'category': 'API',
            'icon': '👁️',
            'features': [
                'Preview Jira data',
                'Test connections',
                'Browse projects/issues',
                'Validation support'
            ]
        },
        {
            'name': 'Manual Sync API',
            'path': '/api/sync/manual/',
            'description': 'Trigger manual synchronization operations. Sync specific projects or issue pairs on demand.',
            'category': 'API',
            'icon': '🔄',
            'features': [
                'Manual sync triggers',
                'Project-specific sync',
                'Issue pair sync',
                'Sync status responses'
            ]
        },
        
        # Webhook URLs
        {
            'name': 'Issue Creation Webhook',
            'path': '/webhooks/issue-created/',
            'description': 'Webhook endpoint for automatic issue creation. Configure in Jira to trigger when issues are created.',
            'category': 'Webhooks',
            'icon': '🎣',
            'features': [
                'Automatic issue creation',
                'Jira webhook integration',
                'Real-time triggers',
                'Event-driven sync'
            ]
        },
        {
            'name': 'Issue Update Webhook',
            'path': '/webhooks/issue-updated/',
            'description': 'Webhook endpoint for issue updates. Sync changes when issues are modified in Jira.',
            'category': 'Webhooks',
            'icon': '🔄',
            'features': [
                'Real-time issue updates',
                'Change synchronization',
                'Event processing',
                'Automatic sync triggers'
            ]
        },
        
        # Specialized API Endpoints
        {
            'name': 'Jira Instances API',
            'path': '/api/instances/',
            'description': 'Manage Jira instances via API. CRUD operations for Jira server configurations.',
            'category': 'API',
            'icon': '🌐',
            'features': [
                'Instance management',
                'Connection testing',
                'Configuration API',
                'Authentication handling'
            ]
        },
        {
            'name': 'Projects API',
            'path': '/api/projects/',
            'description': 'Manage projects via API. Access project data and configurations programmatically.',
            'category': 'API',
            'icon': '📁',
            'features': [
                'Project CRUD operations',
                'Project data access',
                'Configuration management',
                'Bulk operations'
            ]
        },
        {
            'name': 'Project Mappings API',
            'path': '/api/mappings/',
            'description': 'Manage project mappings via API. Configure sync relationships programmatically.',
            'category': 'API',
            'icon': '🔗',
            'features': [
                'Mapping management',
                'Sync configuration',
                'Relationship setup',
                'Bulk mapping operations'
            ]
        },
        {
            'name': 'Issue Pairs API',
            'path': '/api/issue-pairs/',
            'description': 'Access issue pair data via API. Monitor and manage synchronized issue relationships.',
            'category': 'API',
            'icon': '🔄',
            'features': [
                'Issue pair access',
                'Sync status monitoring',
                'Relationship management',
                'Sync history'
            ]
        },
        {
            'name': 'Sync Logs API',
            'path': '/api/sync-logs/',
            'description': 'Access sync logs via API. Programmatic access to sync operation history.',
            'category': 'API',
            'icon': '📝',
            'features': [
                'Log data access',
                'Filtering and search',
                'Performance analytics',
                'Error tracking'
            ]
        },
        {
            'name': 'Sync Schedules API',
            'path': '/api/sync-schedules/',
            'description': 'Manage sync schedules via API. Configure automatic synchronization programmatically.',
            'category': 'API',
            'icon': '⏰',
            'features': [
                'Schedule management',
                'Interval configuration',
                'Status monitoring',
                'Automation control'
            ]
        }
    ]
    
    return urls


@staff_member_required
def url_directory_view(request):
    """Display all available URLs in the project."""
    base_url = get_base_url(request)
    urls = get_all_project_urls()
    
    # Group URLs by category
    categories = {}
    for url_info in urls:
        category = url_info['category']
        if category not in categories:
            categories[category] = []
        categories[category].append(url_info)
    
    context = {
        'title': 'URL Directory',
        'base_url': base_url,
        'categories': categories,
        'total_urls': len(urls),
    }
    
    return render(request, 'admin/url_directory.html', context)
