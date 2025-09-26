"""
DRF views for the sync service API.
"""
import logging
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework import status, viewsets
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiResponse
from drf_spectacular.types import OpenApiTypes

from .models import (
    JiraInstance, Project, ProjectMapping, IssuePair,
    SyncLog, SyncSchedule
)
from .serializers import (
    JiraInstanceSerializer, ProjectSerializer, ProjectMappingSerializer,
    IssuePairSerializer, SyncLogSerializer, SyncScheduleSerializer,
    JiraIssuePreviewSerializer, ManualSyncRequestSerializer,
    ManualSyncResponseSerializer, SyncResultsSerializer
)
from .services.jira_client import JiraClient, JiraAPIError
# from .tasks import sync_project_mapping_task, sync_issue_pair_task  # Disabled for minimal setup

logger = logging.getLogger(__name__)


class JiraInstanceViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet for viewing Jira instances.
    """
    queryset = JiraInstance.objects.filter(is_active=True)
    serializer_class = JiraInstanceSerializer
    
    @extend_schema(
        summary="Test Jira instance connection",
        description="Test connection to a specific Jira instance",
        responses={200: OpenApiResponse(description="Connection test result")}
    )
    @action(detail=True, methods=['post'])
    def test_connection(self, request, pk=None):
        """Test connection to Jira instance."""
        jira_instance = self.get_object()
        
        try:
            client = JiraClient(
                base_url=jira_instance.base_url,
                username=jira_instance.username,
                credentials=jira_instance.credentials,
                auth_method=jira_instance.auth_method
            )
            
            # Test connection by getting server info
            success = client.test_connection()
            
            if success:
                return Response({
                    'connected': True,
                    'instance': jira_instance.name,
                    'message': 'Connection successful'
                })
            else:
                return Response({
                    'connected': False,
                    'instance': jira_instance.name,
                    'message': 'Connection failed'
                })
                
        except Exception as e:
            logger.error(f"Connection test failed for {jira_instance.name}: {e}")
            return Response({
                'connected': False,
                'instance': jira_instance.name,
                'message': f'Connection error: {str(e)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ProjectViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet for viewing projects.
    """
    queryset = Project.objects.filter(is_active=True)
    serializer_class = ProjectSerializer
    filterset_fields = ['jira_instance', 'key']


class ProjectMappingViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet for viewing project mappings.
    """
    queryset = ProjectMapping.objects.filter(is_active=True)
    serializer_class = ProjectMappingSerializer
    
    @extend_schema(
        summary="Get sync status for a project mapping",
        responses={200: SyncResultsSerializer}
    )
    @action(detail=True, methods=['get'])
    def sync_status(self, request, pk=None):
        """Get sync status and statistics for a project mapping."""
        mapping = self.get_object()
        
        # Get recent sync logs
        recent_logs = SyncLog.objects.filter(
            project_mapping=mapping
        ).order_by('-created_at')[:10]
        
        # Calculate statistics
        total_issue_pairs = IssuePair.objects.filter(
            project_mapping=mapping,
            is_active=True
        ).count()
        
        successful_syncs = recent_logs.filter(success=True).count()
        failed_syncs = recent_logs.filter(success=False).count()
        
        return Response({
            'mapping_name': mapping.name,
            'total_issue_pairs': total_issue_pairs,
            'recent_successful_syncs': successful_syncs,
            'recent_failed_syncs': failed_syncs,
            'sync_comments_enabled': mapping.sync_comments,
            'sync_status_enabled': mapping.sync_status,
            'is_active': mapping.is_active
        })


class IssuePairViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet for viewing issue pairs.
    """
    queryset = IssuePair.objects.filter(is_active=True)
    serializer_class = IssuePairSerializer
    filterset_fields = ['project_mapping', 'source_issue_key', 'destination_issue_key']


class SyncLogViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet for viewing sync logs.
    """
    queryset = SyncLog.objects.all()
    serializer_class = SyncLogSerializer
    filterset_fields = ['operation_type', 'success', 'project_mapping', 'issue_pair']
    ordering = ['-created_at']


class SyncScheduleViewSet(viewsets.ReadOnlyModelViewSet):
    """
    ViewSet for viewing sync schedules.
    """
    queryset = SyncSchedule.objects.all()
    serializer_class = SyncScheduleSerializer
    filterset_fields = ['is_enabled', 'project_mapping']


class JiraPreviewAPIView(APIView):
    """
    API view for previewing Jira issues.
    """
    
    @extend_schema(
        summary="Preview a Jira issue",
        description="Fetch and preview issue details from a Jira instance",
        parameters=[
            OpenApiParameter(
                name='domain',
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description='Jira instance base URL (e.g., https://company.atlassian.net)',
                required=True
            ),
            OpenApiParameter(
                name='issue_key',
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description='Issue key (e.g., PROJ-123)',
                required=True
            ),
        ],
        responses={200: JiraIssuePreviewSerializer}
    )
    def get(self, request):
        """Preview a Jira issue by domain and issue key."""
        domain = request.query_params.get('domain')
        issue_key = request.query_params.get('issue_key')
        
        if not domain or not issue_key:
            return Response({
                'error': 'Both domain and issue_key parameters are required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Find matching Jira instance
        # Normalize domain for comparison
        normalized_domain = domain.rstrip('/')
        
        jira_instance = JiraInstance.objects.filter(
            base_url=normalized_domain,
            is_active=True
        ).first()
        
        # If exact match not found, try partial match
        if not jira_instance:
            domain_without_protocol = domain.replace('https://', '').replace('http://', '').rstrip('/')
            jira_instance = JiraInstance.objects.filter(
                base_url__icontains=domain_without_protocol,
                is_active=True
            ).first()
        
        if not jira_instance:
            return Response({
                'error': f'No active Jira instance found for domain: {domain}. Available instances: {[ji.base_url for ji in JiraInstance.objects.filter(is_active=True)]}'
            }, status=status.HTTP_404_NOT_FOUND)
        
        try:
            logger.info(f"Using Jira instance: {jira_instance.name} ({jira_instance.base_url}) for issue {issue_key}")
            
            client = JiraClient(
                base_url=jira_instance.base_url,
                username=jira_instance.username,
                credentials=jira_instance.credentials,
                auth_method=jira_instance.auth_method
            )
            
            issue_data = client.get_issue(issue_key)
            
            # Format response
            preview_data = {
                'id': issue_data['id'],
                'key': issue_data['key'],
                'summary': issue_data['fields']['summary'],
                'description': issue_data['fields'].get('description', ''),
                'status': issue_data['fields']['status']['name'],
                'issue_type': issue_data['fields']['issuetype']['name'],
                'project_key': issue_data['fields']['project']['key'],
                'created': issue_data['fields']['created'],
                'updated': issue_data['fields']['updated'],
                'url': f"{jira_instance.base_url}/browse/{issue_key}"
            }
            
            serializer = JiraIssuePreviewSerializer(preview_data)
            return Response(serializer.data)
            
        except JiraAPIError as e:
            logger.error(f"Jira API error for {issue_key}: {e}")
            return Response({
                'error': f'Failed to fetch issue: {str(e)}'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        except Exception as e:
            logger.error(f"Unexpected error previewing {issue_key}: {e}")
            return Response({
                'error': 'Internal server error'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ManualSyncAPIView(APIView):
    """
    API view for triggering manual synchronization.
    """
    
    @extend_schema(
        summary="Trigger manual synchronization",
        description="Manually trigger sync for a project mapping or issue pair",
        request=ManualSyncRequestSerializer,
        responses={202: ManualSyncResponseSerializer}
    )
    def post(self, request):
        """Trigger manual synchronization."""
        serializer = ManualSyncRequestSerializer(data=request.data)
        
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        
        sync_type = serializer.validated_data['sync_type']
        
        try:
            # Manual sync disabled for minimal setup
            return Response({
                'message': 'Manual sync is disabled in minimal setup. Please use Docker with Celery for full functionality.',
                'sync_type': sync_type,
                'note': 'This is a minimal setup without Celery background tasks.'
            }, status=status.HTTP_501_NOT_IMPLEMENTED)
            
        except (ProjectMapping.DoesNotExist, IssuePair.DoesNotExist) as e:
            return Response({
                'error': f'Target not found: {str(e)}'
            }, status=status.HTTP_404_NOT_FOUND)
        
        except Exception as e:
            logger.error(f"Error triggering manual sync: {e}")
            return Response({
                'error': 'Failed to trigger sync'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
