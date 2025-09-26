"""
Core synchronization service for handling Jira issue and comment sync.
"""
import logging
import re
from typing import Dict, List, Optional, Tuple, Any
from django.utils import timezone
from django.db import transaction

from ..models import (
    JiraInstance, Project, ProjectMapping, IssuePair, 
    SyncedCommentRecord, StatusMapping, SyncLog
)
from .jira_client import JiraClient, JiraAPIError

logger = logging.getLogger(__name__)


class SyncService:
    """
    Service class for handling synchronization between Jira instances.
    """
    
    SYNC_COMMENT_PREFIX = "sync from"
    
    def __init__(self):
        self._clients = {}  # Cache for Jira clients
    
    def get_jira_client(self, jira_instance: JiraInstance) -> JiraClient:
        """
        Get or create a Jira client for the given instance.
        """
        if jira_instance.id not in self._clients:
            self._clients[jira_instance.id] = JiraClient(
                base_url=jira_instance.base_url,
                username=jira_instance.username,
                credentials=jira_instance.credentials,
                auth_method=jira_instance.auth_method
            )
        return self._clients[jira_instance.id]
    
    def create_destination_issue(self, source_issue_data: Dict[str, Any], 
                               project_mapping: ProjectMapping) -> Optional[IssuePair]:
        """
        Create a destination issue based on source issue data.
        
        Args:
            source_issue_data: Source issue data from webhook or API
            project_mapping: Project mapping configuration
        
        Returns:
            Created IssuePair or None if creation failed
        """
        source_key = source_issue_data['key']
        source_summary = source_issue_data['fields']['summary']
        source_description = source_issue_data['fields'].get('description', '')
        source_project_key = source_issue_data['fields']['project']['key']
        
        # Find source project
        source_project = None
        for proj in project_mapping.source_projects.all():
            if proj.key == source_project_key:
                source_project = proj
                break
        
        if not source_project:
            logger.error(f"Source project {source_project_key} not found in mapping {project_mapping.name}")
            return None
        
        try:
            # Create destination issue
            dest_client = self.get_jira_client(project_mapping.destination_project.jira_instance)
            source_client = self.get_jira_client(source_project.jira_instance)
            
            # Build destination summary and description
            dest_summary = f"{source_key} {source_summary}"
            source_url = f"{source_project.jira_instance.base_url}/browse/{source_key}"
            dest_description = f"{source_description}\n\n---\nSource Issue: {source_url}"
            
            # Create the issue
            created_issue = dest_client.create_issue(
                project_key=project_mapping.destination_project.key,
                summary=dest_summary,
                description=dest_description
            )
            
            # Create IssuePair record
            issue_pair = IssuePair.objects.create(
                project_mapping=project_mapping,
                source_issue_key=source_key,
                destination_issue_key=created_issue['key'],
                source_issue_id=source_issue_data['id'],
                destination_issue_id=created_issue['id'],
                last_synced_at=timezone.now()
            )
            
            # Log success
            self._log_sync_operation(
                operation_type='issue_create',
                project_mapping=project_mapping,
                issue_pair=issue_pair,
                success=True,
                payload={
                    'source_issue': source_issue_data,
                    'destination_issue': created_issue
                }
            )
            
            logger.info(f"Created destination issue {created_issue['key']} for source {source_key}")
            return issue_pair
            
        except JiraAPIError as e:
            self._log_sync_operation(
                operation_type='issue_create',
                project_mapping=project_mapping,
                source_issue_key=source_key,
                success=False,
                http_status=e.status_code,
                error_message=str(e),
                payload={'source_issue': source_issue_data}
            )
            logger.error(f"Failed to create destination issue for {source_key}: {e}")
            return None
    
    def create_destination_issue_from_rule(self, source_issue_data: Dict[str, Any], 
                                         creation_rule) -> Optional['IssuePair']:
        """
        Create a destination issue based on an AutoIssueCreationRule.
        
        Args:
            source_issue_data: Source issue data from webhook
            creation_rule: AutoIssueCreationRule defining where and how to create the issue
        
        Returns:
            Created IssuePair or None if creation failed
        """
        from ..models import IssuePair
        
        source_key = source_issue_data['key']
        source_project_key = source_issue_data['fields']['project']['key']
        
        logger.info(f"Creating destination issue using rule '{creation_rule.name}' for {source_key}")
        
        try:
            # Get destination Jira client
            dest_client = self.get_jira_client(creation_rule.destination_jira_instance)
            
            # Build source URL (construct from source data)
            source_url = f"https://source-jira.com/browse/{source_key}"  # TODO: Make this configurable
            
            # Format summary and description using templates
            dest_summary = creation_rule.format_summary(source_issue_data)
            dest_description = creation_rule.format_description(source_issue_data, source_url)
            
            # Get issue type mapping
            source_issue_type = source_issue_data['fields'].get('issuetype', {}).get('name', 'Task')
            dest_issue_type = creation_rule.get_mapped_issue_type(source_issue_type)
            
            # Create the destination issue
            created_issue = dest_client.create_issue(
                project_key=creation_rule.destination_project_key,
                summary=dest_summary,
                description=dest_description,
                issue_type=dest_issue_type
            )
            
            # Validate that the rule has a compatible ProjectMapping
            try:
                creation_rule.validate_project_mapping_compatibility()
            except ValueError as e:
                logger.error(f"❌ ProjectMapping validation failed for rule '{creation_rule.name}': {e}")
                raise Exception(f"Rule configuration error: {e}")
            
            # Use the selected ProjectMapping from the rule
            project_mapping = creation_rule.project_mapping
            
            # Create IssuePair record with both rule and mapping references
            issue_pair = IssuePair.objects.create(
                source_issue_key=source_key,
                destination_issue_key=created_issue['key'],
                source_issue_id=source_issue_data['id'],
                destination_issue_id=created_issue['id'],
                last_synced_at=timezone.now(),
                project_mapping=project_mapping,  # Uses selected ProjectMapping
                auto_creation_rule=creation_rule
            )
            
            # Log success
            self._log_sync_operation(
                operation_type='issue_create',
                source_issue_key=source_key,
                destination_issue_key=created_issue['key'],
                success=True,
                payload={
                    'source_issue': source_issue_data,
                    'destination_issue': created_issue,
                    'creation_rule': creation_rule.name
                }
            )
            
            logger.info(f"✅ Created destination issue {created_issue['key']} for source {source_key} using rule '{creation_rule.name}'")
            return issue_pair
            
        except Exception as e:
            logger.error(f"❌ Failed to create destination issue using rule '{creation_rule.name}': {e}")
            self._log_sync_operation(
                operation_type='issue_create',
                source_issue_key=source_key,
                success=False,
                error_message=str(e),
                payload={
                    'source_issue': source_issue_data,
                    'creation_rule': creation_rule.name
                }
            )
            return None
    
    def sync_comments(self, issue_pair: IssuePair) -> bool:
        """
        Synchronize comments between source and destination issues.
        
        Args:
            issue_pair: The issue pair to sync comments for
        
        Returns:
            True if sync was successful
        """
        try:
            source_client = self.get_jira_client(
                issue_pair.project_mapping.destination_project.jira_instance
            )
            dest_client = self.get_jira_client(
                issue_pair.project_mapping.destination_project.jira_instance
            )
            
            # Get source project from mapping
            source_project = None
            for proj in issue_pair.project_mapping.source_projects.all():
                if proj.key == issue_pair.source_issue_key.split('-')[0]:
                    source_project = proj
                    break
            
            if not source_project:
                logger.error(f"Source project not found for issue pair {issue_pair}")
                return False
            
            source_client = self.get_jira_client(source_project.jira_instance)
            
            success = True
            
            # Sync comments from source to destination
            success &= self._sync_comments_direction(
                source_client, dest_client,
                issue_pair.source_issue_key, issue_pair.destination_issue_key,
                issue_pair, 'source_to_dest'
            )
            
            # Sync comments from destination to source
            success &= self._sync_comments_direction(
                dest_client, source_client,
                issue_pair.destination_issue_key, issue_pair.source_issue_key,
                issue_pair, 'dest_to_source'
            )
            
            if success:
                issue_pair.last_synced_at = timezone.now()
                issue_pair.save()
            
            return success
            
        except Exception as e:
            logger.error(f"Error syncing comments for {issue_pair}: {e}")
            self._log_sync_operation(
                operation_type='comment_sync',
                issue_pair=issue_pair,
                success=False,
                error_message=str(e)
            )
            return False
    
    def _sync_comments_direction(self, source_client: JiraClient, dest_client: JiraClient,
                               source_issue_key: str, dest_issue_key: str,
                               issue_pair: IssuePair, direction: str) -> bool:
        """
        Sync comments in one direction.
        """
        try:
            # Get comments from source issue
            comments_response = source_client.get_comments(source_issue_key)
            comments = comments_response.get('comments', [])
            
            for comment in comments:
                comment_id = comment['id']
                comment_body = comment['body']
                
                # Skip if comment is already a sync comment (prevent loops)
                if self._is_sync_comment(comment_body):
                    continue
                
                # Skip if comment already synced
                if SyncedCommentRecord.objects.filter(
                    issue_pair=issue_pair,
                    original_comment_id=comment_id,
                    direction=direction
                ).exists():
                    continue
                
                # Create sync comment
                sync_comment_body = f"{self.SYNC_COMMENT_PREFIX} {source_issue_key}: {comment_body}"
                
                try:
                    created_comment = dest_client.add_comment(dest_issue_key, sync_comment_body)
                    
                    # Record the sync
                    SyncedCommentRecord.objects.create(
                        issue_pair=issue_pair,
                        original_comment_id=comment_id,
                        synced_comment_id=created_comment['id'],
                        direction=direction
                    )
                    
                    logger.info(f"Synced comment {comment_id} from {source_issue_key} to {dest_issue_key}")
                    
                except JiraAPIError as e:
                    logger.error(f"Failed to sync comment {comment_id}: {e}")
                    self._log_sync_operation(
                        operation_type='comment_sync',
                        issue_pair=issue_pair,
                        success=False,
                        http_status=e.status_code,
                        error_message=str(e)
                    )
                    return False
            
            return True
            
        except JiraAPIError as e:
            logger.error(f"Failed to get comments from {source_issue_key}: {e}")
            return False
    
    def _is_sync_comment(self, comment_body: str) -> bool:
        """
        Check if a comment is a sync comment to prevent loops.
        """
        return comment_body.lower().startswith(self.SYNC_COMMENT_PREFIX.lower())
    
    def sync_status(self, issue_pair: IssuePair, force_direction: str = None) -> bool:
        """
        Synchronize status between issues based on priority-ordered direction mappings.
        
        Args:
            issue_pair: The issue pair to sync status for
            force_direction: Optional direction to force ('source_to_dest' or 'dest_to_source')
        
        Returns:
            True if sync was successful
        """
        try:
            # Get source project
            source_project = None
            for proj in issue_pair.project_mapping.source_projects.all():
                if proj.key == issue_pair.source_issue_key.split('-')[0]:
                    source_project = proj
                    break
            
            if not source_project:
                logger.warning(f"Source project not found for issue {issue_pair.source_issue_key}")
                return False
            
            source_client = self.get_jira_client(source_project.jira_instance)
            dest_client = self.get_jira_client(
                issue_pair.project_mapping.destination_project.jira_instance
            )
            
            # Get current status of both issues
            source_issue = source_client.get_issue(issue_pair.source_issue_key)
            dest_issue = dest_client.get_issue(issue_pair.destination_issue_key)
            
            source_status = source_issue['fields']['status']['name']
            dest_status = dest_issue['fields']['status']['name']
            
            logger.info(f"Priority-based status sync check: {issue_pair.source_issue_key} ({source_status}) ↔ {issue_pair.destination_issue_key} ({dest_status})")
            
            # Get all applicable mappings and resolve conflicts by priority
            applicable_mappings = self._get_applicable_mappings_by_priority(
                issue_pair, source_status, dest_status, force_direction
            )
            
            if not applicable_mappings:
                logger.info(f"ℹ️ No applicable status mappings found for {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key}")
                return True
            
            # Apply the highest priority mapping
            highest_priority_mapping = applicable_mappings[0]
            sync_performed = self._apply_status_mapping(
                issue_pair, highest_priority_mapping, source_client, dest_client, 
                source_status, dest_status
            )
            
            if len(applicable_mappings) > 1:
                logger.info(f"🎯 Priority resolution: Applied mapping with priority {highest_priority_mapping.priority} over {len(applicable_mappings)-1} other mappings")
            
            if sync_performed:
                # Log successful sync
                self._log_sync_operation(
                    operation_type='status_sync',
                    issue_pair=issue_pair,
                    success=True,
                    direction=highest_priority_mapping.direction
                )
            
            return True
            
        except Exception as e:
            logger.error(f"Error syncing status for {issue_pair}: {e}")
            self._log_sync_operation(
                operation_type='status_sync',
                issue_pair=issue_pair,
                success=False,
                error_message=str(e)
            )
            return False
    
    def _get_applicable_mappings_by_priority(self, issue_pair: IssuePair, source_status: str, 
                                           dest_status: str, force_direction: str = None) -> List[StatusMapping]:
        """
        Get all applicable status mappings ordered by priority (highest first).
        
        Args:
            issue_pair: The issue pair being synced
            source_status: Current source issue status
            dest_status: Current destination issue status
            force_direction: Optional direction filter
        
        Returns:
            List of StatusMapping objects ordered by priority
        """
        applicable_mappings = []
        
        # Get source → destination mappings
        if not force_direction or force_direction == 'source_to_dest':
            source_to_dest_mappings = StatusMapping.objects.filter(
                project_mapping=issue_pair.project_mapping,
                source_status=source_status,
                direction='source_to_dest',
                is_active=True
            ).order_by('priority')  # Lower number = higher priority
            
            for mapping in source_to_dest_mappings:
                if dest_status != mapping.destination_status:
                    applicable_mappings.append(mapping)
        
        # Get destination → source mappings
        if not force_direction or force_direction == 'dest_to_source':
            dest_to_source_mappings = StatusMapping.objects.filter(
                project_mapping=issue_pair.project_mapping,
                destination_status=dest_status,
                direction='dest_to_source',
                is_active=True
            ).order_by('priority')  # Lower number = higher priority
            
            for mapping in dest_to_source_mappings:
                if source_status != mapping.source_status:
                    applicable_mappings.append(mapping)
        
        # Sort all mappings by priority (lower number = higher priority)
        applicable_mappings.sort(key=lambda x: x.priority)
        
        return applicable_mappings
    
    def _apply_status_mapping(self, issue_pair: IssuePair, mapping: StatusMapping, 
                            source_client: JiraClient, dest_client: JiraClient,
                            source_status: str, dest_status: str) -> bool:
        """
        Apply a specific status mapping.
        
        Args:
            issue_pair: The issue pair being synced
            mapping: The status mapping to apply
            source_client: Jira client for source project
            dest_client: Jira client for destination project
            source_status: Current source status
            dest_status: Current destination status
        
        Returns:
            True if sync was performed successfully
        """
        try:
            if mapping.direction == 'source_to_dest':
                # Apply source → destination mapping
                success = self._transition_issue(
                    dest_client, issue_pair.destination_issue_key, 
                    mapping.destination_status
                )
                if success:
                    logger.info(f"✅ Priority {mapping.priority}: Source→Dest: {issue_pair.destination_issue_key} '{dest_status}' → '{mapping.destination_status}' (triggered by source: {source_status})")
                    return True
                else:
                    logger.error(f"❌ Failed to apply priority {mapping.priority} mapping: {issue_pair.destination_issue_key} → '{mapping.destination_status}'")
                    return False
            
            elif mapping.direction == 'dest_to_source':
                # Apply destination → source mapping
                success = self._transition_issue(
                    source_client, issue_pair.source_issue_key,
                    mapping.source_status
                )
                if success:
                    logger.info(f"✅ Priority {mapping.priority}: Dest→Source: {issue_pair.source_issue_key} '{source_status}' → '{mapping.source_status}' (triggered by dest: {dest_status})")
                    return True
                else:
                    logger.error(f"❌ Failed to apply priority {mapping.priority} mapping: {issue_pair.source_issue_key} → '{mapping.source_status}'")
                    return False
            
            return False
            
        except Exception as e:
            logger.error(f"Error applying status mapping {mapping}: {e}")
            return False
    
    def _check_status_sync_conflict(self, issue_pair: IssuePair, source_status: str, 
                                  dest_status: str, direction: str) -> Dict[str, Any]:
        """
        Check for potential conflicts in bidirectional status sync.
        
        Args:
            issue_pair: The issue pair being synced
            source_status: Current source issue status
            dest_status: Current destination issue status  
            direction: Direction of the sync ('source_to_dest' or 'dest_to_source')
        
        Returns:
            Dict with conflict information
        """
        conflict_info = {
            'has_conflict': False,
            'can_proceed': True,
            'message': '',
            'conflict_type': None
        }
        
        try:
            # Check for circular mappings (A→B and B→A at the same time)
            if direction == 'source_to_dest':
                # Check if there's a reverse mapping that would create a loop
                reverse_mapping = StatusMapping.objects.filter(
                    project_mapping=issue_pair.project_mapping,
                    destination_status=source_status,
                    direction='dest_to_source',
                    is_active=True
                ).first()
                
                if reverse_mapping and reverse_mapping.source_status == dest_status:
                    conflict_info.update({
                        'has_conflict': True,
                        'can_proceed': False,
                        'message': f"Circular mapping detected: {source_status}↔{dest_status}. This would create an infinite sync loop.",
                        'conflict_type': 'circular_mapping'
                    })
                    return conflict_info
            
            elif direction == 'dest_to_source':
                # Check if there's a forward mapping that would create a loop
                forward_mapping = StatusMapping.objects.filter(
                    project_mapping=issue_pair.project_mapping,
                    source_status=dest_status,
                    direction='source_to_dest',
                    is_active=True
                ).first()
                
                if forward_mapping and forward_mapping.destination_status == source_status:
                    conflict_info.update({
                        'has_conflict': True,
                        'can_proceed': False,
                        'message': f"Circular mapping detected: {dest_status}↔{source_status}. This would create an infinite sync loop.",
                        'conflict_type': 'circular_mapping'
                    })
                    return conflict_info
            
            # Check for competing mappings (multiple mappings for the same status)
            if direction == 'source_to_dest':
                competing_mappings = StatusMapping.objects.filter(
                    project_mapping=issue_pair.project_mapping,
                    source_status=source_status,
                    direction='source_to_dest',
                    is_active=True
                ).count()
                
                if competing_mappings > 1:
                    conflict_info.update({
                        'has_conflict': True,
                        'can_proceed': True,  # Can proceed but warn user
                        'message': f"Multiple mappings found for source status '{source_status}'. Using first active mapping.",
                        'conflict_type': 'multiple_mappings'
                    })
            
            # Check for timestamp-based conflicts (rapid changes)
            if hasattr(issue_pair, 'last_synced_at') and issue_pair.last_synced_at:
                from django.utils import timezone
                time_since_last_sync = timezone.now() - issue_pair.last_synced_at
                
                if time_since_last_sync.total_seconds() < 30:  # Less than 30 seconds
                    conflict_info.update({
                        'has_conflict': True,
                        'can_proceed': True,
                        'message': f"Rapid sync detected (last sync {time_since_last_sync.total_seconds():.1f}s ago). Proceeding with caution.",
                        'conflict_type': 'rapid_sync'
                    })
            
        except Exception as e:
            logger.error(f"Error checking sync conflicts: {e}")
            conflict_info.update({
                'has_conflict': True,
                'can_proceed': False,
                'message': f"Error checking conflicts: {str(e)}",
                'conflict_type': 'error'
            })
        
        return conflict_info
    
    def _transition_issue(self, client: JiraClient, issue_key: str, target_status: str) -> bool:
        """
        Transition an issue to the target status.
        """
        try:
            # Get available transitions
            transitions = client.get_transitions(issue_key)
            
            # Find transition that leads to target status
            target_transition = None
            for transition in transitions:
                if transition['to']['name'] == target_status:
                    target_transition = transition
                    break
            
            if not target_transition:
                logger.warning(f"No transition found to status '{target_status}' for issue {issue_key}")
                return False
            
            # Execute transition
            client.transition_issue(issue_key, target_transition['id'])
            return True
            
        except JiraAPIError as e:
            logger.error(f"Failed to transition {issue_key} to {target_status}: {e}")
            return False
    
    def sync_project_mapping(self, project_mapping: ProjectMapping) -> Dict[str, Any]:
        """
        Perform full sync for a project mapping.
        
        Args:
            project_mapping: The project mapping to sync
        
        Returns:
            Sync results summary
        """
        results = {
            'comments_synced': 0,
            'statuses_synced': 0,
            'errors': 0,
            'issue_pairs_processed': 0
        }
        
        # Get all active, non-archived issue pairs for this mapping
        issue_pairs = IssuePair.objects.filter(
            project_mapping=project_mapping,
            is_active=True,
            is_archived=False
        )
        
        for issue_pair in issue_pairs:
            results['issue_pairs_processed'] += 1
            
            try:
                # Sync comments if enabled
                if project_mapping.sync_comments:
                    if self.sync_comments(issue_pair):
                        results['comments_synced'] += 1
                    else:
                        results['errors'] += 1
                
                # Sync status if enabled
                if project_mapping.sync_status:
                    if self.sync_status(issue_pair):
                        results['statuses_synced'] += 1
                    else:
                        results['errors'] += 1
                        
            except Exception as e:
                logger.error(f"Error processing issue pair {issue_pair}: {e}")
                results['errors'] += 1
        
        # Log the sync operation
        self._log_sync_operation(
            operation_type='scheduled_sync',
            project_mapping=project_mapping,
            success=results['errors'] == 0,
            payload=results
        )
        
        return results
    
    def _log_sync_operation(self, operation_type: str, project_mapping: ProjectMapping = None,
                          issue_pair: IssuePair = None, source_issue_key: str = '',
                          destination_issue_key: str = '', success: bool = False,
                          http_status: Optional[int] = None, error_message: str = '',
                          payload: Dict[str, Any] = None, direction: str = 'source_to_dest'):
        """
        Log a sync operation to the database.
        """
        try:
            SyncLog.objects.create(
                operation_type=operation_type,
                direction=direction,
                project_mapping=project_mapping,
                issue_pair=issue_pair,
                source_issue_key=source_issue_key or (issue_pair.source_issue_key if issue_pair else ''),
                destination_issue_key=destination_issue_key or (issue_pair.destination_issue_key if issue_pair else ''),
                success=success,
                http_status=http_status,
                error_message=error_message,
                payload=payload or {}
            )
        except Exception as e:
            logger.error(f"Failed to log sync operation: {e}")
    
    def handle_comment_webhook(self, comment_data: Dict[str, Any], 
                             project_mapping: ProjectMapping) -> bool:
        """
        Handle comment creation webhook from Jira.
        
        Args:
            comment_data: Comment data from webhook
            project_mapping: Project mapping configuration
        
        Returns:
            True if comment was processed successfully
        """
        try:
            issue_key = comment_data['issue']['key']
            comment_body = comment_data['comment']['body']
            comment_id = comment_data['comment']['id']
            
            # Skip if it's already a sync comment
            if self._is_sync_comment(comment_body):
                return True
            
            # Find the issue pair
            issue_pair = IssuePair.objects.filter(
                project_mapping=project_mapping,
                source_issue_key=issue_key
            ).first()
            
            if not issue_pair:
                issue_pair = IssuePair.objects.filter(
                    project_mapping=project_mapping,
                    destination_issue_key=issue_key
                ).first()
            
            if not issue_pair:
                logger.warning(f"No issue pair found for comment on {issue_key}")
                return False
            
            # Determine direction and sync
            if issue_pair.source_issue_key == issue_key:
                # Comment on source, sync to destination
                direction = 'source_to_dest'
                target_key = issue_pair.destination_issue_key
                target_client = self.get_jira_client(
                    issue_pair.project_mapping.destination_project.jira_instance
                )
            else:
                # Comment on destination, sync to source
                direction = 'dest_to_source'
                target_key = issue_pair.source_issue_key
                # Find source project
                source_project = None
                for proj in issue_pair.project_mapping.source_projects.all():
                    if proj.key == issue_pair.source_issue_key.split('-')[0]:
                        source_project = proj
                        break
                
                if not source_project:
                    return False
                
                target_client = self.get_jira_client(source_project.jira_instance)
            
            # Check if already synced
            if SyncedCommentRecord.objects.filter(
                issue_pair=issue_pair,
                original_comment_id=comment_id,
                direction=direction
            ).exists():
                return True
            
            # Create sync comment
            sync_comment_body = f"{self.SYNC_COMMENT_PREFIX} {issue_key}: {comment_body}"
            created_comment = target_client.add_comment(target_key, sync_comment_body)
            
            # Record the sync
            SyncedCommentRecord.objects.create(
                issue_pair=issue_pair,
                original_comment_id=comment_id,
                synced_comment_id=created_comment['id'],
                direction=direction
            )
            
            self._log_sync_operation(
                operation_type='comment_sync',
                issue_pair=issue_pair,
                success=True,
                direction=direction
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Error handling comment webhook: {e}")
            self._log_sync_operation(
                operation_type='comment_sync',
                project_mapping=project_mapping,
                success=False,
                error_message=str(e)
            )
            return False
    
    def check_and_archive_done_issues(self, auto_archive_config) -> Dict[str, Any]:
        """
        Check for issue pairs that should be archived based on auto-archive configuration.
        
        Args:
            auto_archive_config: AutoArchiveConfig instance
        
        Returns:
            Dict with archive results summary
        """
        from ..models import IssuePair, AutoArchiveConfig
        from datetime import timedelta
        
        results = {
            'checked_pairs': 0,
            'archived_pairs': 0,
            'updated_done_timestamps': 0,
            'errors': 0,
            'archived_issue_keys': []
        }
        
        if not auto_archive_config.is_enabled:
            logger.info(f"Auto-archive config '{auto_archive_config.name}' is disabled")
            return results
        
        if not auto_archive_config.done_statuses:
            logger.warning(f"No done statuses configured for '{auto_archive_config.name}'")
            return results
        
        # Get all active, non-archived issue pairs for this project mapping
        issue_pairs = IssuePair.objects.filter(
            project_mapping=auto_archive_config.project_mapping,
            is_active=True,
            is_archived=False
        )
        
        logger.info(f"Checking {issue_pairs.count()} issue pairs for auto-archiving in '{auto_archive_config.name}'")
        
        for issue_pair in issue_pairs:
            results['checked_pairs'] += 1
            
            try:
                # Check if both issues are in "done" status
                both_done, done_since = self._check_both_issues_done(issue_pair, auto_archive_config.done_statuses)
                
                if both_done:
                    # Update both_done_since timestamp if not set
                    if not issue_pair.both_done_since:
                        issue_pair.both_done_since = done_since
                        issue_pair.save()
                        results['updated_done_timestamps'] += 1
                        logger.info(f"Set both_done_since for {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key}")
                    
                    # Check if enough time has passed for archiving
                    days_done = (timezone.now() - issue_pair.both_done_since).days
                    
                    if days_done >= auto_archive_config.archive_after_days:
                        # Archive the issue pair
                        success = self._archive_issue_pair(
                            issue_pair, 
                            f"Auto-archived after {days_done} days in done status"
                        )
                        
                        if success:
                            results['archived_pairs'] += 1
                            results['archived_issue_keys'].append(f"{issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key}")
                            logger.info(f"Archived issue pair: {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key}")
                        else:
                            results['errors'] += 1
                    else:
                        logger.debug(f"Issue pair {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key} done for {days_done} days (need {auto_archive_config.archive_after_days})")
                else:
                    # Reset both_done_since if issues are no longer both done
                    if issue_pair.both_done_since:
                        issue_pair.both_done_since = None
                        issue_pair.save()
                        logger.info(f"Reset both_done_since for {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key} (no longer both done)")
                        
            except Exception as e:
                logger.error(f"Error checking issue pair {issue_pair}: {e}")
                results['errors'] += 1
        
        # Update last run timestamp
        auto_archive_config.last_run_at = timezone.now()
        auto_archive_config.save()
        
        # Log the archive operation
        self._log_sync_operation(
            operation_type='auto_archive',
            project_mapping=auto_archive_config.project_mapping,
            success=results['errors'] == 0,
            payload=results
        )
        
        logger.info(f"Auto-archive completed for '{auto_archive_config.name}': {results}")
        return results
    
    def _check_both_issues_done(self, issue_pair: 'IssuePair', done_statuses: list) -> Tuple[bool, Optional[timezone.datetime]]:
        """
        Check if both issues in a pair are in "done" status.
        
        Args:
            issue_pair: The issue pair to check
            done_statuses: List of status names considered "done"
        
        Returns:
            Tuple of (both_done: bool, done_since: datetime or None)
        """
        try:
            # Get source project
            source_project = None
            for proj in issue_pair.project_mapping.source_projects.all():
                if proj.key == issue_pair.source_issue_key.split('-')[0]:
                    source_project = proj
                    break
            
            if not source_project:
                logger.warning(f"Source project not found for issue {issue_pair.source_issue_key}")
                return False, None
            
            source_client = self.get_jira_client(source_project.jira_instance)
            dest_client = self.get_jira_client(
                issue_pair.project_mapping.destination_project.jira_instance
            )
            
            # Get current status of both issues
            source_issue = source_client.get_issue(issue_pair.source_issue_key)
            dest_issue = dest_client.get_issue(issue_pair.destination_issue_key)
            
            source_status = source_issue['fields']['status']['name']
            dest_status = dest_issue['fields']['status']['name']
            
            source_done = source_status in done_statuses
            dest_done = dest_status in done_statuses
            
            logger.debug(f"Status check: {issue_pair.source_issue_key} ({source_status}, done: {source_done}) ↔ {issue_pair.destination_issue_key} ({dest_status}, done: {dest_done})")
            
            if source_done and dest_done:
                # Both are done - use current time as done_since
                return True, timezone.now()
            else:
                return False, None
                
        except Exception as e:
            logger.error(f"Error checking issue statuses for {issue_pair}: {e}")
            return False, None
    
    def _archive_issue_pair(self, issue_pair: 'IssuePair', reason: str) -> bool:
        """
        Archive an issue pair by setting archive flags and timestamps.
        
        Args:
            issue_pair: The issue pair to archive
            reason: Reason for archiving
        
        Returns:
            True if archiving was successful
        """
        try:
            issue_pair.is_archived = True
            issue_pair.archived_at = timezone.now()
            issue_pair.archive_reason = reason
            issue_pair.is_active = False  # Also deactivate to stop sync
            issue_pair.save()
            
            logger.info(f"Successfully archived issue pair: {issue_pair.source_issue_key} ↔ {issue_pair.destination_issue_key} - {reason}")
            return True
            
        except Exception as e:
            logger.error(f"Error archiving issue pair {issue_pair}: {e}")
            return False
    
    def run_auto_archive_for_all_configs(self) -> Dict[str, Any]:
        """
        Run auto-archive process for all enabled configurations.
        
        Returns:
            Summary of all archive operations
        """
        from ..models import AutoArchiveConfig
        
        overall_results = {
            'configs_processed': 0,
            'total_checked_pairs': 0,
            'total_archived_pairs': 0,
            'total_errors': 0,
            'config_results': {}
        }
        
        configs = AutoArchiveConfig.objects.filter(is_enabled=True)
        
        logger.info(f"Running auto-archive for {configs.count()} enabled configurations")
        
        for config in configs:
            overall_results['configs_processed'] += 1
            
            try:
                results = self.check_and_archive_done_issues(config)
                overall_results['config_results'][config.name] = results
                overall_results['total_checked_pairs'] += results['checked_pairs']
                overall_results['total_archived_pairs'] += results['archived_pairs']
                overall_results['total_errors'] += results['errors']
                
            except Exception as e:
                logger.error(f"Error running auto-archive for config '{config.name}': {e}")
                overall_results['total_errors'] += 1
                overall_results['config_results'][config.name] = {'error': str(e)}
        
        logger.info(f"Auto-archive completed for all configs: {overall_results}")
        return overall_results
