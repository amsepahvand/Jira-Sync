"""
URL configuration for jira_sync project.
"""
from django.contrib import admin
from django.urls import path, include
from django.views.generic import TemplateView
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from sync_service.celery_admin import celery_management_view
from sync_service.url_directory import url_directory_view

urlpatterns = [
    # Custom admin views must come BEFORE admin.site.urls to avoid conflicts
    path('admin/celery-management/', celery_management_view, name='celery_management'),
    path('admin/url-directory/', url_directory_view, name='url_directory'),
    
    # Main admin interface
    path('admin/', admin.site.urls),
    
    # Other URLs
    path('', TemplateView.as_view(template_name='index.html'), name='index'),
    path('api/', include('sync_service.urls')),
    path('webhooks/', include('sync_service.webhook_urls')),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('swagger/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
]

# Serve static files in development
if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
