"""
Custom forms for the sync service admin interface.
"""
from django import forms
from django.core.exceptions import ValidationError
from .models import JiraInstance, ProjectMapping, StatusMapping, IssuePair
from .services.jira_client import JiraClient, JiraAPIError


class JiraInstanceForm(forms.ModelForm):
    """Custom form for Jira Instance with validation."""
    
    class Meta:
        model = JiraInstance
        fields = '__all__'
        widgets = {
            'credentials': forms.PasswordInput(attrs={
                'placeholder': 'Enter your API token or password'
            }),
            'webhook_secret': forms.PasswordInput(attrs={
                'placeholder': 'Optional webhook secret'
            }),
            'base_url': forms.URLInput(attrs={
                'placeholder': 'https://your-domain.atlassian.net'
            }),
        }
    
    def clean_base_url(self):
        """Validate and normalize base URL."""
        base_url = self.cleaned_data.get('base_url')
        if base_url:
            # Remove trailing slash
            base_url = base_url.rstrip('/')
            
            # Ensure it's a valid URL
            if not base_url.startswith(('http://', 'https://')):
                raise ValidationError(
                    "Base URL must start with http:// or https://. "
                    "Example: https://your-domain.atlassian.net"
                )
        return base_url
    
    def clean(self):
        """Validate the complete form."""
        cleaned_data = super().clean()
        auth_method = cleaned_data.get('auth_method')
        username = cleaned_data.get('username')
        credentials = cleaned_data.get('credentials')
        
        if auth_method == 'api_token' and username and '@' not in username:
            raise ValidationError({
                'username': 'For API Token authentication, username should be your email address.'
            })
        
        # Test connection if we have all required fields
        if all([cleaned_data.get('base_url'), username, credentials]):
            try:
                client = JiraClient(
                    base_url=cleaned_data['base_url'],
                    username=username,
                    credentials=credentials,
                    auth_method=auth_method
                )
                
                if not client.test_connection():
                    raise ValidationError(
                        "Connection test failed. Please check your credentials and try again."
                    )
            except JiraAPIError as e:
                raise ValidationError(
                    f"Connection test failed: {str(e)}. Please verify your credentials."
                )
            except Exception as e:
                # Don't fail the form for connection issues during save
                pass
        
        return cleaned_data


class ProjectMappingForm(forms.ModelForm):
    """Custom form for Project Mapping with validation."""
    
    class Meta:
        model = ProjectMapping
        fields = '__all__'
    
    def clean(self):
        """Validate project mapping configuration."""
        cleaned_data = super().clean()
        source_projects = cleaned_data.get('source_projects')
        destination_project = cleaned_data.get('destination_project')
        
        if source_projects and destination_project:
            # Check if destination project is also in source projects
            if destination_project in source_projects.all():
                raise ValidationError(
                    "Destination project cannot be the same as one of the source projects. "
                    "This would create a circular sync loop."
                )
            
            # Check if source and destination are from different Jira instances
            source_instances = set(p.jira_instance for p in source_projects.all())
            if destination_project.jira_instance in source_instances:
                if len(source_instances) == 1:
                    raise ValidationError(
                        "Source and destination projects are from the same Jira instance. "
                        "Cross-instance sync requires projects from different Jira instances."
                    )
        
        return cleaned_data


class StatusMappingForm(forms.ModelForm):
    """Custom form for Status Mapping with validation."""
    
    class Meta:
        model = StatusMapping
        fields = '__all__'
        widgets = {
            'direction': forms.Select(attrs={
                'class': 'form-control'
            }),
            'priority': forms.Select(attrs={
                'class': 'form-control'
            }),
            'source_status': forms.TextInput(attrs={
                'placeholder': 'e.g., In Progress, To Do, Done'
            }),
            'destination_status': forms.TextInput(attrs={
                'placeholder': 'e.g., Development, Backlog, Completed'
            }),
        }
    
    def clean(self):
        """Validate status mapping with conflict detection."""
        cleaned_data = super().clean()
        project_mapping = cleaned_data.get('project_mapping')
        source_status = cleaned_data.get('source_status')
        destination_status = cleaned_data.get('destination_status')
        direction = cleaned_data.get('direction')
        
        if source_status and destination_status and direction and project_mapping:
            # Check for duplicate mappings (same mapping with same direction)
            existing_mapping = StatusMapping.objects.filter(
                project_mapping=project_mapping,
                source_status=source_status,
                destination_status=destination_status,
                direction=direction
            ).exclude(pk=self.instance.pk if self.instance else None)
            
            if existing_mapping.exists():
                raise ValidationError(
                    f'This exact mapping already exists: {source_status} → {destination_status} ({direction})'
                )
            
            # Check for circular mappings that would create infinite loops
            if direction == 'source_to_dest':
                # Check if there's a reverse mapping that would create a loop
                reverse_mapping = StatusMapping.objects.filter(
                    project_mapping=project_mapping,
                    source_status=destination_status,
                    destination_status=source_status,
                    direction='dest_to_source',
                    is_active=True
                ).exclude(pk=self.instance.pk if self.instance else None)
                
                if reverse_mapping.exists():
                    raise ValidationError({
                        'destination_status': f'Circular mapping detected! There\'s already a reverse mapping: {destination_status} → {source_status}. This would create an infinite sync loop.'
                    })
            
            elif direction == 'dest_to_source':
                # Check if there's a forward mapping that would create a loop
                forward_mapping = StatusMapping.objects.filter(
                    project_mapping=project_mapping,
                    source_status=destination_status,
                    destination_status=source_status,
                    direction='source_to_dest',
                    is_active=True
                ).exclude(pk=self.instance.pk if self.instance else None)
                
                if forward_mapping.exists():
                    raise ValidationError({
                        'source_status': f'Circular mapping detected! There\'s already a forward mapping: {destination_status} → {source_status}. This would create an infinite sync loop.'
                    })
            
            # Warn if source and destination status are the same
            if source_status.lower() == destination_status.lower():
                raise ValidationError(
                    'Source and destination status cannot be the same. This would not provide any meaningful sync behavior.'
                )
        
        return cleaned_data


class IssuePairForm(forms.ModelForm):
    """Custom form for Issue Pair with validation."""
    
    class Meta:
        model = IssuePair
        fields = '__all__'
        widgets = {
            'source_issue_key': forms.TextInput(attrs={
                'placeholder': 'e.g., SRC-123',
                'style': 'text-transform: uppercase;'
            }),
            'destination_issue_key': forms.TextInput(attrs={
                'placeholder': 'e.g., DST-456',
                'style': 'text-transform: uppercase;'
            }),
        }
    
    def clean_source_issue_key(self):
        """Validate source issue key format."""
        issue_key = self.cleaned_data.get('source_issue_key')
        if issue_key:
            issue_key = issue_key.upper().strip()
            if not self._is_valid_issue_key(issue_key):
                raise ValidationError(
                    'Invalid issue key format. Should be like "PROJ-123" (project key + dash + number).'
                )
        return issue_key
    
    def clean_destination_issue_key(self):
        """Validate destination issue key format."""
        issue_key = self.cleaned_data.get('destination_issue_key')
        if issue_key:
            issue_key = issue_key.upper().strip()
            if not self._is_valid_issue_key(issue_key):
                raise ValidationError(
                    'Invalid issue key format. Should be like "PROJ-123" (project key + dash + number).'
                )
        return issue_key
    
    def _is_valid_issue_key(self, issue_key):
        """Check if issue key has valid format."""
        import re
        pattern = r'^[A-Z][A-Z0-9]*-\d+$'
        return bool(re.match(pattern, issue_key))
    
    def clean(self):
        """Validate the complete issue pair."""
        cleaned_data = super().clean()
        project_mapping = cleaned_data.get('project_mapping')
        source_key = cleaned_data.get('source_issue_key')
        destination_key = cleaned_data.get('destination_issue_key')
        
        if source_key and destination_key:
            # Check for duplicate pairs
            if IssuePair.objects.filter(
                source_issue_key=source_key,
                destination_issue_key=destination_key
            ).exclude(pk=self.instance.pk if self.instance else None).exists():
                raise ValidationError(
                    f'An issue pair with {source_key} → {destination_key} already exists.'
                )
            
            # Check if the same issue is used in reverse
            if IssuePair.objects.filter(
                source_issue_key=destination_key,
                destination_issue_key=source_key
            ).exclude(pk=self.instance.pk if self.instance else None).exists():
                raise ValidationError(
                    f'A reverse issue pair ({destination_key} → {source_key}) already exists. '
                    'This would create a sync loop.'
                )
        
        return cleaned_data
