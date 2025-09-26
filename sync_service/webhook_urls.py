"""
URL configuration for webhook endpoints.
"""
from django.urls import path
from .webhook_views import IssueCreatedWebhookView, CommentCreatedWebhookView, webhook_info

urlpatterns = [
    path('jira/issue-created/', IssueCreatedWebhookView.as_view(), name='webhook-issue-created'),
    path('jira/comment-created/', CommentCreatedWebhookView.as_view(), name='webhook-comment-created'),
    path('info/', webhook_info, name='webhook-info'),
]
