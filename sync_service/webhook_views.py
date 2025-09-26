"""
Webhook views for handling Jira webhooks.
"""
import json
import logging
import hmac
import hashlib
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.utils.decorators import method_decorator
from django.views import View
from django.conf import settings

from .models import JiraInstance, ProjectMapping, Project, AutoIssueCreationRule
from .services.sync_service import SyncService

logger = logging.getLogger(__name__)


def verify_webhook_signature(request, jira_instance: JiraInstance) -> bool:
    """
    Verify webhook signature using shared secret.
    """
    if not jira_instance.webhook_secret:
        return True  # No secret configured, skip verification
    
    signature = request.META.get('HTTP_X_HUB_SIGNATURE_256')
    if not signature:
        return False
    
    expected_signature = hmac.new(
        jira_instance.webhook_secret.encode('utf-8'),
        request.body,
        hashlib.sha256
    ).hexdigest()
    
    return hmac.compare_digest(f"sha256={expected_signature}", signature)


@method_decorator(csrf_exempt, name='dispatch')
class IssueCreatedWebhookView(View):
    """
    Handle issue creation webhooks from Jira.
    """
    
    def post(self, request):
        try:
            # Parse webhook payload
            payload = json.loads(request.body.decode('utf-8'))
            
            # Extract issue data
            issue_data = payload.get('issue')
            if not issue_data:
                return JsonResponse({'error': 'No issue data in payload'}, status=400)
            
            source_project_key = issue_data['fields']['project']['key']
            source_issue_key = issue_data.get('key')
            
            logger.info(f"Received issue creation webhook for {source_issue_key} in project {source_project_key}")
            
            # Find auto creation rules for this source project
            creation_rules = AutoIssueCreationRule.objects.filter(
                source_project_key=source_project_key,
                is_active=True
            )
            
            if not creation_rules.exists():
                logger.warning(f"No auto creation rules found for source project {source_project_key}")
                return JsonResponse({
                    'message': f'No auto creation rules configured for project {source_project_key}'
                }, status=200)
            
            sync_service = SyncService()
            created_pairs = []
            
            for rule in creation_rules:
                try:
                    # Verify webhook signature (optional)
                    if rule.destination_jira_instance.webhook_secret:
                        if not verify_webhook_signature(request, rule.destination_jira_instance):
                            logger.warning(f"Invalid webhook signature for {rule.destination_jira_instance.name}")
                            continue
                    
                    # Validate rule configuration before creating issue
                    if not rule.project_mapping:
                        error_msg = f"Rule '{rule.name}' has no ProjectMapping selected. Please configure a ProjectMapping in the admin panel."
                        logger.error(f"❌ {error_msg}")
                        return JsonResponse({
                            'error': 'Rule configuration error',
                            'message': error_msg,
                            'rule': rule.name,
                            'fix': 'Go to admin panel and select a compatible ProjectMapping for this rule'
                        }, status=400)
                    
                    # Create destination issue using the rule
                    issue_pair = sync_service.create_destination_issue_from_rule(issue_data, rule)
                    if issue_pair:
                        created_pairs.append({
                            'source_key': issue_pair.source_issue_key,
                            'destination_key': issue_pair.destination_issue_key,
                            'rule': rule.name,
                            'destination_project': rule.destination_project_key,
                            'destination_jira': rule.destination_jira_instance.name,
                            'project_mapping': rule.project_mapping.name
                        })
                        logger.info(f"✅ Created {issue_pair.destination_issue_key} from rule '{rule.name}' using ProjectMapping '{rule.project_mapping.name}'")
                    
                except Exception as e:
                    error_msg = str(e)
                    if "Rule configuration error" in error_msg:
                        # This is a configuration error, return 400
                        logger.error(f"❌ Configuration error for rule '{rule.name}': {e}")
                        return JsonResponse({
                            'error': 'Rule configuration error',
                            'message': error_msg,
                            'rule': rule.name,
                            'fix': 'Please check the rule configuration in the admin panel'
                        }, status=400)
                    else:
                        # This is a runtime error, log and continue with other rules
                        logger.error(f"Failed to create issue using rule '{rule.name}': {e}")
                        continue
            
            if created_pairs:
                return JsonResponse({
                    'message': 'Issues created successfully',
                    'created_pairs': created_pairs
                }, status=201)
            else:
                return JsonResponse({
                    'message': 'No destination issues created'
                }, status=200)
                
        except json.JSONDecodeError:
            logger.error("Invalid JSON in webhook payload")
            return JsonResponse({'error': 'Invalid JSON payload'}, status=400)
        
        except Exception as e:
            logger.error(f"Error processing issue creation webhook: {e}")
            return JsonResponse({'error': 'Internal server error'}, status=500)


@method_decorator(csrf_exempt, name='dispatch')
class CommentCreatedWebhookView(View):
    """
    Handle comment creation webhooks from Jira.
    """
    
    def post(self, request):
        try:
            # Parse webhook payload
            payload = json.loads(request.body.decode('utf-8'))
            
            # Extract comment and issue data
            comment_data = payload.get('comment')
            issue_data = payload.get('issue')
            
            if not comment_data or not issue_data:
                return JsonResponse({'error': 'Missing comment or issue data'}, status=400)
            
            issue_key = issue_data['key']
            project_key = issue_data['fields']['project']['key']
            
            # Find project
            projects = Project.objects.filter(key=project_key, is_active=True)
            
            if not projects.exists():
                logger.warning(f"No active project found for key {project_key}")
                return JsonResponse({'message': 'Project not configured for sync'}, status=200)
            
            sync_service = SyncService()
            synced_comments = []
            
            for project in projects:
                # Verify webhook signature
                if not verify_webhook_signature(request, project.jira_instance):
                    logger.warning(f"Invalid webhook signature for {project.jira_instance.name}")
                    continue
                
                # Find project mappings
                source_mappings = ProjectMapping.objects.filter(
                    source_projects=project,
                    is_active=True,
                    sync_comments=True
                )
                
                dest_mappings = ProjectMapping.objects.filter(
                    destination_project=project,
                    is_active=True,
                    sync_comments=True
                )
                
                # Process as source project
                for mapping in source_mappings:
                    if sync_service.handle_comment_webhook(payload, mapping):
                        synced_comments.append({
                            'issue_key': issue_key,
                            'mapping': mapping.name,
                            'direction': 'source_to_dest'
                        })
                
                # Process as destination project
                for mapping in dest_mappings:
                    if sync_service.handle_comment_webhook(payload, mapping):
                        synced_comments.append({
                            'issue_key': issue_key,
                            'mapping': mapping.name,
                            'direction': 'dest_to_source'
                        })
            
            return JsonResponse({
                'message': 'Comment webhook processed',
                'synced_comments': synced_comments
            }, status=200)
            
        except json.JSONDecodeError:
            logger.error("Invalid JSON in webhook payload")
            return JsonResponse({'error': 'Invalid JSON payload'}, status=400)
        
        except Exception as e:
            logger.error(f"Error processing comment webhook: {e}")
            return JsonResponse({'error': 'Internal server error'}, status=500)


@require_http_methods(["GET"])
def webhook_info(request):
    """
    Provide information about webhook endpoints.
    """
    base_url = request.build_absolute_uri('/')[:-1]  # Remove trailing slash
    
    return JsonResponse({
        'webhook_endpoints': {
            'issue_created': f"{base_url}/webhooks/jira/issue-created/",
            'comment_created': f"{base_url}/webhooks/jira/comment-created/"
        },
        'security': {
            'method': 'HMAC-SHA256',
            'header': 'X-Hub-Signature-256',
            'note': 'Configure webhook secret in Jira Instance settings'
        },
        'jira_webhook_events': {
            'issue_created': 'jira:issue_created',
            'comment_created': 'comment_created'
        }
    })
