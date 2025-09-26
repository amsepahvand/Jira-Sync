"""
Jira API client service for interacting with Jira instances.
"""
import requests
import logging
import time
from typing import Dict, List, Optional, Any
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from django.conf import settings

logger = logging.getLogger(__name__)


class JiraAPIError(Exception):
    """Custom exception for Jira API errors."""
    def __init__(self, message: str, status_code: Optional[int] = None, response_data: Optional[Dict] = None):
        self.status_code = status_code
        self.response_data = response_data
        super().__init__(message)


class JiraClient:
    """
    Client for interacting with Jira REST API with retry logic and rate limiting.
    """
    
    def __init__(self, base_url: str, username: str, credentials: str, auth_method: str = 'api_token'):
        """
        Initialize Jira client.
        
        Args:
            base_url: Base URL of the Jira instance
            username: Username or email
            credentials: API token or password
            auth_method: 'api_token' or 'basic'
        """
        self.base_url = base_url.rstrip('/')
        self.username = username
        self.credentials = credentials
        self.auth_method = auth_method
        
        # Set up session with retry strategy
        self.session = requests.Session()
        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        
        # Set authentication
        if auth_method == 'api_token':
            self.session.auth = (username, credentials)
        else:
            self.session.auth = (username, credentials)
        
        self.session.headers.update({
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        })
    
    def _make_request(self, method: str, endpoint: str, **kwargs) -> Dict[str, Any]:
        """
        Make HTTP request to Jira API with error handling and rate limiting.
        """
        url = f"{self.base_url}/rest/api/2/{endpoint.lstrip('/')}"
        
        try:
            response = self.session.request(method, url, **kwargs)
            
            # Handle rate limiting
            if response.status_code == 429:
                retry_after = int(response.headers.get('Retry-After', 60))
                logger.warning(f"Rate limited. Waiting {retry_after} seconds...")
                time.sleep(retry_after)
                response = self.session.request(method, url, **kwargs)
            
            response.raise_for_status()
            
            if response.content:
                return response.json()
            return {}
            
        except requests.exceptions.HTTPError as e:
            error_data = {}
            try:
                error_data = response.json() if response.content else {}
            except:
                pass
            
            error_msg = f"Jira API error: {e}"
            if error_data.get('errorMessages'):
                error_msg += f" - {', '.join(error_data['errorMessages'])}"
            
            logger.error(f"{error_msg} (Status: {response.status_code})")
            raise JiraAPIError(error_msg, response.status_code, error_data)
        
        except requests.exceptions.RequestException as e:
            status_code = getattr(e.response, 'status_code', None)
            response_text = getattr(e.response, 'text', '') if hasattr(e, 'response') and e.response else ''
            logger.error(f"Jira API error: {e} (Status: {status_code}) Response: {response_text[:200]}")
            raise JiraAPIError(f"Jira API error: {e}", status_code)
    
    def get_issue(self, issue_key: str, expand: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Get issue details by key.
        
        Args:
            issue_key: Issue key (e.g., 'PROJ-123')
            expand: List of fields to expand (e.g., ['comments', 'transitions'])
        
        Returns:
            Issue data dictionary
        """
        params = {}
        if expand:
            params['expand'] = ','.join(expand)
        
        return self._make_request('GET', f'issue/{issue_key}', params=params)
    
    def create_issue(self, project_key: str, summary: str, description: str, 
                    issue_type: str = 'Task') -> Dict[str, Any]:
        """
        Create a new issue.
        
        Args:
            project_key: Project key where to create the issue
            summary: Issue summary
            description: Issue description
            issue_type: Issue type (default: 'Task')
        
        Returns:
            Created issue data
        """
        payload = {
            "fields": {
                "project": {"key": project_key},
                "summary": summary,
                "description": description,
                "issuetype": {"name": issue_type}
            }
        }
        
        return self._make_request('POST', 'issue', json=payload)
    
    def add_comment(self, issue_key: str, comment_body: str) -> Dict[str, Any]:
        """
        Add a comment to an issue.
        
        Args:
            issue_key: Issue key
            comment_body: Comment text
        
        Returns:
            Created comment data
        """
        payload = {"body": comment_body}
        return self._make_request('POST', f'issue/{issue_key}/comment', json=payload)
    
    def get_comments(self, issue_key: str, start_at: int = 0, max_results: int = 50) -> Dict[str, Any]:
        """
        Get comments for an issue.
        
        Args:
            issue_key: Issue key
            start_at: Starting index
            max_results: Maximum number of results
        
        Returns:
            Comments data
        """
        params = {
            'startAt': start_at,
            'maxResults': max_results
        }
        return self._make_request('GET', f'issue/{issue_key}/comment', params=params)
    
    def get_transitions(self, issue_key: str) -> List[Dict[str, Any]]:
        """
        Get available transitions for an issue.
        
        Args:
            issue_key: Issue key
        
        Returns:
            List of available transitions
        """
        response = self._make_request('GET', f'issue/{issue_key}/transitions')
        return response.get('transitions', [])
    
    def transition_issue(self, issue_key: str, transition_id: str) -> None:
        """
        Transition an issue to a new status.
        
        Args:
            issue_key: Issue key
            transition_id: ID of the transition to execute
        """
        payload = {
            "transition": {"id": transition_id}
        }
        self._make_request('POST', f'issue/{issue_key}/transitions', json=payload)
    
    def search_issues(self, jql: str, start_at: int = 0, max_results: int = 50, 
                     fields: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Search for issues using JQL.
        
        Args:
            jql: JQL query string
            start_at: Starting index
            max_results: Maximum number of results
            fields: List of fields to return
        
        Returns:
            Search results
        """
        payload = {
            'jql': jql,
            'startAt': start_at,
            'maxResults': max_results
        }
        
        if fields:
            payload['fields'] = fields
        
        return self._make_request('POST', 'search', json=payload)
    
    def get_project(self, project_key: str) -> Dict[str, Any]:
        """
        Get project information.
        
        Args:
            project_key: Project key
        
        Returns:
            Project data
        """
        return self._make_request('GET', f'project/{project_key}')
    
    def test_connection(self) -> bool:
        """
        Test the connection to Jira instance.
        
        Returns:
            True if connection is successful
        """
        try:
            self._make_request('GET', 'myself')
            return True
        except JiraAPIError:
            return False
