"""
Unit tests for the sync service core logic.
"""
import json
from unittest.mock import Mock, patch, MagicMock
from django.test import TestCase
from django.utils import timezone

from ..models import (
    JiraInstance, Project, ProjectMapping, IssuePair,
    SyncedCommentRecord, StatusMapping, SyncLog
)
from ..services.sync_service import SyncService
from ..services.jira_client import JiraAPIError


class SyncServiceTestCase(TestCase):
    """Test case for SyncService functionality."""
    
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
            destination_project=self.dest_project,
            sync_comments=True,
            sync_status=True
        )
        self.project_mapping.source_projects.add(self.source_project)
        
        # Create status mapping
        self.status_mapping = StatusMapping.objects.create(
            project_mapping=self.project_mapping,
            source_status="To Do",
            destination_status="Open"
        )
        
        self.sync_service = SyncService()
    
    @patch('sync_service.services.sync_service.JiraClient')
    def test_create_destination_issue_success(self, mock_client_class):
        """Test successful destination issue creation."""
        # Mock Jira client
        mock_dest_client = Mock()
        mock_source_client = Mock()
        mock_client_class.side_effect = [mock_dest_client, mock_source_client]
        
        # Mock created issue response
        created_issue = {
            'id': '12345',
            'key': 'DEST-1',
            'fields': {'summary': 'Test issue'}
        }
        mock_dest_client.create_issue.return_value = created_issue
        
        # Source issue data
        source_issue_data = {
            'id': '67890',
            'key': 'SRC-1',
            'fields': {
                'summary': 'Test issue',
                'description': 'Test description',
                'project': {'key': 'SRC'}
            }
        }
        
        # Test issue creation
        issue_pair = self.sync_service.create_destination_issue(
            source_issue_data, self.project_mapping
        )
        
        # Assertions
        self.assertIsNotNone(issue_pair)
        self.assertEqual(issue_pair.source_issue_key, 'SRC-1')
        self.assertEqual(issue_pair.destination_issue_key, 'DEST-1')
        self.assertEqual(issue_pair.source_issue_id, '67890')
        self.assertEqual(issue_pair.destination_issue_id, '12345')
        
        # Verify Jira API calls
        mock_dest_client.create_issue.assert_called_once()
        call_args = mock_dest_client.create_issue.call_args[1]
        self.assertEqual(call_args['project_key'], 'DEST')
        self.assertEqual(call_args['summary'], 'SRC-1 Test issue')
        self.assertIn('Test description', call_args['description'])
        self.assertIn('https://source.atlassian.net/browse/SRC-1', call_args['description'])
    
    @patch('sync_service.services.sync_service.JiraClient')
    def test_create_destination_issue_api_error(self, mock_client_class):
        """Test destination issue creation with API error."""
        # Mock Jira client with error
        mock_dest_client = Mock()
        mock_client_class.return_value = mock_dest_client
        mock_dest_client.create_issue.side_effect = JiraAPIError("API Error", 400)
        
        source_issue_data = {
            'id': '67890',
            'key': 'SRC-1',
            'fields': {
                'summary': 'Test issue',
                'description': 'Test description',
                'project': {'key': 'SRC'}
            }
        }
        
        # Test issue creation failure
        issue_pair = self.sync_service.create_destination_issue(
            source_issue_data, self.project_mapping
        )
        
        # Should return None on failure
        self.assertIsNone(issue_pair)
        
        # Should log the error
        self.assertTrue(SyncLog.objects.filter(
            operation_type='issue_create',
            success=False,
            source_issue_key='SRC-1'
        ).exists())
    
    def test_is_sync_comment_detection(self):
        """Test sync comment detection logic."""
        # Test sync comments (should be detected)
        sync_comments = [
            "sync from SRC-1: This is a synced comment",
            "Sync from DEST-2: Another synced comment",
            "SYNC FROM PROJ-123: Uppercase version"
        ]
        
        for comment in sync_comments:
            self.assertTrue(
                self.sync_service._is_sync_comment(comment),
                f"Failed to detect sync comment: {comment}"
            )
        
        # Test regular comments (should not be detected)
        regular_comments = [
            "This is a regular comment",
            "Please sync this manually",
            "From user: some feedback"
        ]
        
        for comment in regular_comments:
            self.assertFalse(
                self.sync_service._is_sync_comment(comment),
                f"Incorrectly detected regular comment as sync: {comment}"
            )
    
    @patch('sync_service.services.sync_service.JiraClient')
    def test_sync_comments_deduplication(self, mock_client_class):
        """Test comment sync deduplication logic."""
        # Create issue pair
        issue_pair = IssuePair.objects.create(
            project_mapping=self.project_mapping,
            source_issue_key='SRC-1',
            destination_issue_key='DEST-1',
            source_issue_id='123',
            destination_issue_id='456'
        )
        
        # Mock Jira clients
        mock_source_client = Mock()
        mock_dest_client = Mock()
        
        def mock_get_client(instance):
            if instance.id == self.source_instance.id:
                return mock_source_client
            return mock_dest_client
        
        self.sync_service.get_jira_client = mock_get_client
        
        # Mock comments response
        comments_response = {
            'comments': [
                {
                    'id': 'comment-1',
                    'body': 'This is a regular comment'
                },
                {
                    'id': 'comment-2',
                    'body': 'sync from DEST-1: This should be ignored'
                },
                {
                    'id': 'comment-3',
                    'body': 'Another regular comment'
                }
            ]
        }
        mock_source_client.get_comments.return_value = comments_response
        mock_dest_client.get_comments.return_value = {'comments': []}
        
        # Mock successful comment creation
        mock_dest_client.add_comment.return_value = {'id': 'new-comment-1'}
        
        # Create a synced comment record to test deduplication
        SyncedCommentRecord.objects.create(
            issue_pair=issue_pair,
            original_comment_id='comment-3',
            synced_comment_id='existing-sync',
            direction='source_to_dest'
        )
        
        # Test comment sync
        success = self.sync_service.sync_comments(issue_pair)
        
        # Should succeed
        self.assertTrue(success)
        
        # Should only sync comment-1 (comment-2 is sync comment, comment-3 already synced)
        mock_dest_client.add_comment.assert_called_once()
        call_args = mock_dest_client.add_comment.call_args[0]
        self.assertEqual(call_args[0], 'DEST-1')  # destination issue key
        self.assertIn('sync from SRC-1: This is a regular comment', call_args[1])
        
        # Should create synced comment record
        self.assertTrue(SyncedCommentRecord.objects.filter(
            issue_pair=issue_pair,
            original_comment_id='comment-1',
            direction='source_to_dest'
        ).exists())
    
    @patch('sync_service.services.sync_service.JiraClient')
    def test_status_mapping_and_transition(self, mock_client_class):
        """Test status mapping and issue transition."""
        # Create issue pair
        issue_pair = IssuePair.objects.create(
            project_mapping=self.project_mapping,
            source_issue_key='SRC-1',
            destination_issue_key='DEST-1',
            source_issue_id='123',
            destination_issue_id='456'
        )
        
        # Mock Jira clients
        mock_source_client = Mock()
        mock_dest_client = Mock()
        
        def mock_get_client(instance):
            if instance.id == self.source_instance.id:
                return mock_source_client
            return mock_dest_client
        
        self.sync_service.get_jira_client = mock_get_client
        
        # Mock issue responses
        source_issue = {
            'fields': {
                'status': {'name': 'To Do'}
            }
        }
        dest_issue = {
            'fields': {
                'status': {'name': 'Backlog'}  # Different from mapped status
            }
        }
        
        mock_source_client.get_issue.return_value = source_issue
        mock_dest_client.get_issue.return_value = dest_issue
        
        # Mock transitions
        transitions = [
            {
                'id': '11',
                'name': 'Start Progress',
                'to': {'name': 'In Progress'}
            },
            {
                'id': '21',
                'name': 'Open Issue',
                'to': {'name': 'Open'}
            }
        ]
        mock_dest_client.get_transitions.return_value = transitions
        
        # Test status sync
        success = self.sync_service.sync_status(issue_pair)
        
        # Should succeed
        self.assertTrue(success)
        
        # Should transition destination issue to "Open"
        mock_dest_client.transition_issue.assert_called_once_with('DEST-1', '21')
    
    @patch('sync_service.services.sync_service.JiraClient')
    def test_handle_comment_webhook(self, mock_client_class):
        """Test comment webhook handling."""
        # Create issue pair
        issue_pair = IssuePair.objects.create(
            project_mapping=self.project_mapping,
            source_issue_key='SRC-1',
            destination_issue_key='DEST-1',
            source_issue_id='123',
            destination_issue_id='456'
        )
        
        # Mock destination client
        mock_dest_client = Mock()
        mock_dest_client.add_comment.return_value = {'id': 'synced-comment-1'}
        
        def mock_get_client(instance):
            return mock_dest_client
        
        self.sync_service.get_jira_client = mock_get_client
        
        # Comment webhook data
        comment_data = {
            'issue': {
                'key': 'SRC-1',
                'fields': {
                    'project': {'key': 'SRC'}
                }
            },
            'comment': {
                'id': 'comment-123',
                'body': 'This is a new comment'
            }
        }
        
        # Test webhook handling
        success = self.sync_service.handle_comment_webhook(
            comment_data, self.project_mapping
        )
        
        # Should succeed
        self.assertTrue(success)
        
        # Should sync comment to destination
        mock_dest_client.add_comment.assert_called_once()
        call_args = mock_dest_client.add_comment.call_args[0]
        self.assertEqual(call_args[0], 'DEST-1')
        self.assertIn('sync from SRC-1: This is a new comment', call_args[1])
        
        # Should create synced comment record
        self.assertTrue(SyncedCommentRecord.objects.filter(
            issue_pair=issue_pair,
            original_comment_id='comment-123',
            direction='source_to_dest'
        ).exists())
    
    def test_handle_sync_comment_webhook_ignored(self):
        """Test that sync comments in webhooks are ignored."""
        # Create issue pair
        issue_pair = IssuePair.objects.create(
            project_mapping=self.project_mapping,
            source_issue_key='SRC-1',
            destination_issue_key='DEST-1',
            source_issue_id='123',
            destination_issue_id='456'
        )
        
        # Sync comment webhook data (should be ignored)
        comment_data = {
            'issue': {
                'key': 'SRC-1',
                'fields': {
                    'project': {'key': 'SRC'}
                }
            },
            'comment': {
                'id': 'comment-123',
                'body': 'sync from DEST-1: This is already a sync comment'
            }
        }
        
        # Test webhook handling
        success = self.sync_service.handle_comment_webhook(
            comment_data, self.project_mapping
        )
        
        # Should succeed but not create any records
        self.assertTrue(success)
        
        # Should not create synced comment record
        self.assertFalse(SyncedCommentRecord.objects.filter(
            issue_pair=issue_pair,
            original_comment_id='comment-123'
        ).exists())
    
    @patch('sync_service.services.sync_service.JiraClient')
    def test_sync_project_mapping_full_flow(self, mock_client_class):
        """Test full project mapping sync flow."""
        # Create multiple issue pairs
        issue_pair1 = IssuePair.objects.create(
            project_mapping=self.project_mapping,
            source_issue_key='SRC-1',
            destination_issue_key='DEST-1',
            source_issue_id='123',
            destination_issue_id='456'
        )
        
        issue_pair2 = IssuePair.objects.create(
            project_mapping=self.project_mapping,
            source_issue_key='SRC-2',
            destination_issue_key='DEST-2',
            source_issue_id='789',
            destination_issue_id='012'
        )
        
        # Mock successful sync methods
        with patch.object(self.sync_service, 'sync_comments', return_value=True) as mock_sync_comments, \
             patch.object(self.sync_service, 'sync_status', return_value=True) as mock_sync_status:
            
            # Test project mapping sync
            results = self.sync_service.sync_project_mapping(self.project_mapping)
            
            # Should process both issue pairs
            self.assertEqual(results['issue_pairs_processed'], 2)
            self.assertEqual(results['comments_synced'], 2)
            self.assertEqual(results['statuses_synced'], 2)
            self.assertEqual(results['errors'], 0)
            
            # Should call sync methods for each issue pair
            self.assertEqual(mock_sync_comments.call_count, 2)
            self.assertEqual(mock_sync_status.call_count, 2)
        
        # Should create sync log
        self.assertTrue(SyncLog.objects.filter(
            operation_type='scheduled_sync',
            project_mapping=self.project_mapping,
            success=True
        ).exists())


class SyncServiceModelTestCase(TestCase):
    """Test case for sync service models."""
    
    def test_jira_instance_str(self):
        """Test JiraInstance string representation."""
        instance = JiraInstance(
            name="Test Jira",
            base_url="https://test.atlassian.net"
        )
        self.assertEqual(str(instance), "Test Jira (https://test.atlassian.net)")
    
    def test_project_mapping_str(self):
        """Test ProjectMapping string representation."""
        source_instance = JiraInstance.objects.create(
            name="Source",
            base_url="https://source.com",
            username="test",
            credentials="test"
        )
        
        dest_instance = JiraInstance.objects.create(
            name="Dest",
            base_url="https://dest.com",
            username="test",
            credentials="test"
        )
        
        dest_project = Project.objects.create(
            jira_instance=dest_instance,
            key="DEST",
            name="Destination"
        )
        
        mapping = ProjectMapping.objects.create(
            name="Test Mapping",
            destination_project=dest_project
        )
        
        self.assertEqual(str(mapping), "Test Mapping -> Dest - DEST (Destination)")
    
    def test_issue_pair_unique_constraints(self):
        """Test IssuePair unique constraints."""
        source_instance = JiraInstance.objects.create(
            name="Source",
            base_url="https://source.com",
            username="test",
            credentials="test"
        )
        
        dest_instance = JiraInstance.objects.create(
            name="Dest",
            base_url="https://dest.com",
            username="test",
            credentials="test"
        )
        
        source_project = Project.objects.create(
            jira_instance=source_instance,
            key="SRC",
            name="Source"
        )
        
        dest_project = Project.objects.create(
            jira_instance=dest_instance,
            key="DEST",
            name="Destination"
        )
        
        mapping = ProjectMapping.objects.create(
            name="Test Mapping",
            destination_project=dest_project
        )
        mapping.source_projects.add(source_project)
        
        # Create first issue pair
        IssuePair.objects.create(
            project_mapping=mapping,
            source_issue_key='SRC-1',
            destination_issue_key='DEST-1',
            source_issue_id='123',
            destination_issue_id='456'
        )
        
        # Try to create duplicate source issue key - should fail
        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            IssuePair.objects.create(
                project_mapping=mapping,
                source_issue_key='SRC-1',  # Duplicate
                destination_issue_key='DEST-2',
                source_issue_id='789',
                destination_issue_id='012'
            )
