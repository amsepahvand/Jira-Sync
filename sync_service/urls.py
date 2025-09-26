"""
URL configuration for sync service API.
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    JiraInstanceViewSet, ProjectViewSet, ProjectMappingViewSet,
    IssuePairViewSet, SyncLogViewSet, SyncScheduleViewSet,
    JiraPreviewAPIView, ManualSyncAPIView
)
from .admin_views import admin_dashboard
from .celery_admin import celery_admin_urls

router = DefaultRouter()
router.register(r'instances', JiraInstanceViewSet)
router.register(r'projects', ProjectViewSet)
router.register(r'mappings', ProjectMappingViewSet)
router.register(r'issue-pairs', IssuePairViewSet)
router.register(r'sync-logs', SyncLogViewSet)
router.register(r'sync-schedules', SyncScheduleViewSet)

urlpatterns = [
    path('', include(router.urls)),
    path('jira/preview/', JiraPreviewAPIView.as_view(), name='jira-preview'),
    path('sync/manual/', ManualSyncAPIView.as_view(), name='manual-sync'),
    path('admin/dashboard/', admin_dashboard, name='admin-dashboard'),
] + celery_admin_urls
