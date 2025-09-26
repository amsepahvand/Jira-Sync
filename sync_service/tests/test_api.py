"""
Unit tests for the sync service API endpoints.
"""
import json
from unittest.mock import patch, Mock
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework import status

from ..models import (
    JiraInstance, Project, ProjectMapping, IssuePair, SyncLog
)


class APITestCase(APITestCase):
    """Test case for API endpoints."""
    
    def setUp(self):
        """Set up test data."""
        # Create test Jira instances
        self.source_instance = JiraInstance.objects.create(
            name="Source Jira",
            base_url="https://source.atlassian.net",
            username="test@example.com",
            credentials="test-token",
            auth_method="api_token"
        )
        
        self.dest_instance = JiraInstance.objects.create(
            name="Destination Jira",
            base_url="https://dest.atlassian.net",
            username="test@example.com",
            credentials="test-token",
            auth_method="api_token"
        )
        
        # Create test projects
        self.source_project = Project.objects.create(
            jira_instance=self.source_instance,
            key="SRC",
            name="Source Project"
        )
        
        self.dest_project = Project.objects.create(
            jira_instance=self.dest_instance,
            key="DEST",
            name="Destination Project"
        )
        
        # Create project mapping
        self.project_mapping = ProjectMapping.objects.create(
            name="Test Mapping",
            destination_project=self.dest_project
        )
        self.project_mapping.source_projects.add(self.source_project)
        
        # Create issue pair
        self.issue_pair = IssuePair.objects.create(
            project_mapping=self.project_mapping,
            source_issue_key='SRC-1',
            destination_issue_key='DEST-1',
            source_issue_id='123',
            destination_issue_id='456'
        )
    
    def test_jira_instances_list(self):
        """Test listing Jira instances."""
        url = reverse('jirainstance-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 2)
        
        # Check that credentials are not exposed
        for instance in response.data['results']:
            self.assertNotIn('credentials', instance)
    
    def test_projects_list_with_filter(self):
        """Test listing projects with filter."""
        url = reverse('project-list')
        response = self.client.get(url, {'jira_instance': self.source_instance.id})
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)
        self.assertEqual(response.data['results'][0]['key'], 'SRC')
    
    def test_project_mappings_list(self):
        """Test listing project mappings."""
        url = reverse('projectmapping-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)
        
        mapping = response.data['results'][0]
        self.assertEqual(mapping['name'], 'Test Mapping')
        self.assertIn('destination_project_detail', mapping)
        self.assertIn('source_projects_detail', mapping)
    
    def test_issue_pairs_list(self):
        """Test listing issue pairs."""
        url = reverse('issuepair-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)
        
        issue_pair = response.data['results'][0]
        self.assertEqual(issue_pair['source_issue_key'], 'SRC-1')
        self.assertEqual(issue_pair['destination_issue_key'], 'DEST-1')
    
    @patch('sync_service.services.jira_client.JiraClient')
    def test_jira_preview_success(self, mock_client_class):
        """Test successful Jira issue preview."""
        # Mock Jira client
        mock_client = Mock()
        mock_client_class.return_value = mock_client
        
        # Mock issue data
        issue_data = {
            'key': 'SRC-1',
            'fields': {
                'summary': 'Test Issue',
                'description': 'Test description',
                'status': {'name': 'To Do'},
                'issuetype': {'name': 'Task'},
                'project': {'key': 'SRC'},
                'created': '2023-01-01T10:00:00.000+0000',
                'updated': '2023-01-01T12:00:00.000+0000'
            }
        }
        mock_client.get_issue.return_value = issue_data
        
        url = reverse('jira-preview')
        response = self.client.get(url, {
            'domain': 'https://source.atlassian.net',
            'issue_key': 'SRC-1'
        })
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['key'], 'SRC-1')
        self.assertEqual(response.data['summary'], 'Test Issue')
        self.assertEqual(response.data['status'], 'To Do')
        self.assertIn('https://source.atlassian.net/browse/SRC-1', response.data['url'])
    
    def test_jira_preview_missing_params(self):
        """Test Jira preview with missing parameters."""
        url = reverse('jira-preview')
        response = self.client.get(url, {'domain': 'https://source.atlassian.net'})
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('Both domain and issue_key parameters are required', response.data['error'])
    
    def test_jira_preview_instance_not_found(self):
        """Test Jira preview with unknown instance."""
        url = reverse('jira-preview')
        response = self.client.get(url, {
            'domain': 'https://unknown.atlassian.net',
            'issue_key': 'TEST-1'
        })
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn('No active Jira instance found', response.data['error'])
    
    @patch('sync_service.tasks.sync_project_mapping_task.delay')
    def test_manual_sync_mapping(self, mock_task):
        """Test manual sync for project mapping."""
        # Mock task
        mock_task.return_value = Mock(id='task-123')
        
        url = reverse('manual-sync')
        data = {
            'sync_type': 'mapping',
            'mapping_id': self.project_mapping.id
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertIn('Manual sync triggered for mapping', response.data['message'])
        self.assertEqual(response.data['task_id'], 'task-123')
        self.assertEqual(response.data['sync_type'], 'mapping')
        
        # Verify task was called
        mock_task.assert_called_once_with(self.project_mapping.id)
    
    @patch('sync_service.tasks.sync_issue_pair_task.delay')
    def test_manual_sync_issue_pair(self, mock_task):
        """Test manual sync for issue pair."""
        # Mock task
        mock_task.return_value = Mock(id='task-456')
        
        url = reverse('manual-sync')
        data = {
            'sync_type': 'issue_pair',
            'issue_pair_id': self.issue_pair.id
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_202_ACCEPTED)
        self.assertIn('Manual sync triggered for issue pair', response.data['message'])
        self.assertEqual(response.data['task_id'], 'task-456')
        
        # Verify task was called
        mock_task.assert_called_once_with(self.issue_pair.id)
    
    def test_manual_sync_invalid_data(self):
        """Test manual sync with invalid data."""
        url = reverse('manual-sync')
        data = {
            'sync_type': 'mapping'
            # Missing mapping_id
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('mapping_id is required', str(response.data))
    
    def test_manual_sync_nonexistent_mapping(self):
        """Test manual sync with nonexistent mapping."""
        url = reverse('manual-sync')
        data = {
            'sync_type': 'mapping',
            'mapping_id': 99999  # Nonexistent
        }
        response = self.client.post(url, data, format='json')
        
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertIn('Target not found', response.data['error'])
    
    def test_sync_logs_list(self):
        """Test listing sync logs."""
        # Create test sync log
        SyncLog.objects.create(
            operation_type='issue_create',
            project_mapping=self.project_mapping,
            source_issue_key='SRC-1',
            destination_issue_key='DEST-1',
            success=True
        )
        
        url = reverse('synclog-list')
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)
        
        log = response.data['results'][0]
        self.assertEqual(log['operation_type'], 'issue_create')
        self.assertEqual(log['source_issue_key'], 'SRC-1')
        self.assertTrue(log['success'])
    
    def test_sync_logs_filter(self):
        """Test filtering sync logs."""
        # Create test sync logs
        SyncLog.objects.create(
            operation_type='issue_create',
            success=True,
            source_issue_key='SRC-1'
        )
        SyncLog.objects.create(
            operation_type='comment_sync',
            success=False,
            source_issue_key='SRC-2'
        )
        
        url = reverse('synclog-list')
        
        # Filter by success
        response = self.client.get(url, {'success': 'true'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)
        self.assertTrue(response.data['results'][0]['success'])
        
        # Filter by operation type
        response = self.client.get(url, {'operation_type': 'comment_sync'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)
        self.assertEqual(response.data['results'][0]['operation_type'], 'comment_sync')
    
    def test_project_mapping_sync_status(self):
        """Test project mapping sync status endpoint."""
        # Create some sync logs
        SyncLog.objects.create(
            operation_type='comment_sync',
            project_mapping=self.project_mapping,
            success=True
        )
        SyncLog.objects.create(
            operation_type='status_sync',
            project_mapping=self.project_mapping,
            success=False
        )
        
        url = reverse('projectmapping-sync-status', kwargs={'pk': self.project_mapping.id})
        response = self.client.get(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['mapping_name'], 'Test Mapping')
        self.assertEqual(response.data['total_issue_pairs'], 1)
        self.assertEqual(response.data['recent_successful_syncs'], 1)
        self.assertEqual(response.data['recent_failed_syncs'], 1)
        self.assertTrue(response.data['sync_comments_enabled'])
        self.assertTrue(response.data['sync_status_enabled'])
    
    @patch('sync_service.services.jira_client.JiraClient')
    def test_jira_instance_test_connection(self, mock_client_class):
        """Test Jira instance connection test endpoint."""
        # Mock successful connection
        mock_client = Mock()
        mock_client.test_connection.return_value = True
        mock_client_class.return_value = mock_client
        
        url = reverse('jirainstance-test-connection', kwargs={'pk': self.source_instance.id})
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['connected'])
        self.assertEqual(response.data['instance'], 'Source Jira')
        self.assertIn('Connection successful', response.data['message'])
    
    @patch('sync_service.services.jira_client.JiraClient')
    def test_jira_instance_test_connection_failure(self, mock_client_class):
        """Test Jira instance connection test failure."""
        # Mock failed connection
        mock_client = Mock()
        mock_client.test_connection.return_value = False
        mock_client_class.return_value = mock_client
        
        url = reverse('jirainstance-test-connection', kwargs={'pk': self.source_instance.id})
        response = self.client.post(url)
        
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data['connected'])
        self.assertIn('Connection failed', response.data['message'])
