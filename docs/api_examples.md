# API Examples and Documentation

This document provides comprehensive examples for using the Jira Sync Service REST API.

## 🔗 Base URL

```
http://localhost:8000/api/
```

For production, replace with your actual domain.

## 📚 Interactive Documentation

- **Swagger UI**: http://localhost:8000/swagger/
- **OpenAPI Schema**: http://localhost:8000/api/schema/

## 🔐 Authentication

Currently uses Django session authentication. For API access, you can:

1. **Login via Django Admin** and use session cookies
2. **For programmatic access**, consider implementing token authentication

## 📋 API Endpoints Overview

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/instances/` | GET | List Jira instances |
| `/api/projects/` | GET | List projects |
| `/api/mappings/` | GET | List project mappings |
| `/api/issue-pairs/` | GET | List issue pairs |
| `/api/sync-logs/` | GET | List sync logs |
| `/api/sync-schedules/` | GET | List sync schedules |
| `/api/jira/preview/` | GET | Preview Jira issue |
| `/api/sync/manual/` | POST | Trigger manual sync |

## 📖 Detailed API Examples

### 1. List Jira Instances

**Request:**
```bash
curl -X GET "http://localhost:8000/api/instances/" \
  -H "Accept: application/json"
```

**Response:**
```json
{
  "count": 2,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "name": "Production Jira",
      "base_url": "https://company.atlassian.net",
      "auth_method": "api_token",
      "username": "admin@company.com",
      "is_active": true,
      "created_at": "2023-01-01T10:00:00Z"
    },
    {
      "id": 2,
      "name": "Development Jira",
      "base_url": "https://dev.atlassian.net",
      "auth_method": "api_token",
      "username": "dev@company.com",
      "is_active": true,
      "created_at": "2023-01-01T11:00:00Z"
    }
  ]
}
```

### 2. Test Jira Instance Connection

**Request:**
```bash
curl -X POST "http://localhost:8000/api/instances/1/test_connection/" \
  -H "Accept: application/json" \
  -H "Content-Type: application/json"
```

**Response (Success):**
```json
{
  "connected": true,
  "instance": "Production Jira",
  "message": "Connection successful"
}
```

**Response (Failure):**
```json
{
  "connected": false,
  "instance": "Production Jira",
  "message": "Connection error: Authentication failed"
}
```

### 3. List Projects with Filtering

**Request:**
```bash
curl -X GET "http://localhost:8000/api/projects/?jira_instance=1" \
  -H "Accept: application/json"
```

**Response:**
```json
{
  "count": 3,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "key": "PROJ",
      "name": "Main Project",
      "jira_instance": 1,
      "jira_instance_name": "Production Jira",
      "is_active": true,
      "created_at": "2023-01-01T10:00:00Z"
    },
    {
      "id": 2,
      "key": "SUP",
      "name": "Support Project",
      "jira_instance": 1,
      "jira_instance_name": "Production Jira",
      "is_active": true,
      "created_at": "2023-01-01T10:30:00Z"
    }
  ]
}
```

### 4. List Project Mappings

**Request:**
```bash
curl -X GET "http://localhost:8000/api/mappings/" \
  -H "Accept: application/json"
```

**Response:**
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "name": "Prod to Dev Sync",
      "destination_project": 3,
      "destination_project_detail": {
        "id": 3,
        "key": "DEV",
        "name": "Development Project",
        "jira_instance": 2,
        "jira_instance_name": "Development Jira",
        "is_active": true,
        "created_at": "2023-01-01T12:00:00Z"
      },
      "source_projects": [1, 2],
      "source_projects_detail": [
        {
          "id": 1,
          "key": "PROJ",
          "name": "Main Project",
          "jira_instance": 1,
          "jira_instance_name": "Production Jira",
          "is_active": true,
          "created_at": "2023-01-01T10:00:00Z"
        }
      ],
      "status_mappings": [
        {
          "id": 1,
          "source_status": "To Do",
          "destination_status": "Open",
          "is_active": true,
          "created_at": "2023-01-01T13:00:00Z"
        }
      ],
      "is_active": true,
      "sync_comments": true,
      "sync_status": true,
      "created_at": "2023-01-01T12:30:00Z"
    }
  ]
}
```

### 5. Get Project Mapping Sync Status

**Request:**
```bash
curl -X GET "http://localhost:8000/api/mappings/1/sync_status/" \
  -H "Accept: application/json"
```

**Response:**
```json
{
  "mapping_name": "Prod to Dev Sync",
  "total_issue_pairs": 15,
  "recent_successful_syncs": 8,
  "recent_failed_syncs": 2,
  "sync_comments_enabled": true,
  "sync_status_enabled": true,
  "is_active": true
}
```

### 6. Preview Jira Issue

**Request:**
```bash
curl -X GET "http://localhost:8000/api/jira/preview/?domain=https://company.atlassian.net&issue_key=PROJ-123" \
  -H "Accept: application/json"
```

**Response:**
```json
{
  "key": "PROJ-123",
  "summary": "Fix login authentication bug",
  "description": "Users are unable to login with their credentials. Investigation shows session timeout issues.",
  "status": "In Progress",
  "issue_type": "Bug",
  "project_key": "PROJ",
  "created": "2023-01-15T09:30:00.000Z",
  "updated": "2023-01-16T14:20:00.000Z",
  "url": "https://company.atlassian.net/browse/PROJ-123"
}
```

### 7. Manual Sync - Project Mapping

**Request:**
```bash
curl -X POST "http://localhost:8000/api/sync/manual/" \
  -H "Accept: application/json" \
  -H "Content-Type: application/json" \
  -d '{
    "sync_type": "mapping",
    "mapping_id": 1
  }'
```

**Response:**
```json
{
  "message": "Manual sync triggered for mapping: Prod to Dev Sync",
  "task_id": "abc123-def456-ghi789",
  "sync_type": "mapping",
  "target_id": 1
}
```

### 8. Manual Sync - Issue Pair

**Request:**
```bash
curl -X POST "http://localhost:8000/api/sync/manual/" \
  -H "Accept: application/json" \
  -H "Content-Type: application/json" \
  -d '{
    "sync_type": "issue_pair",
    "issue_pair_id": 5
  }'
```

**Response:**
```json
{
  "message": "Manual sync triggered for issue pair: PROJ-123 <-> DEV-456",
  "task_id": "xyz789-abc123-def456",
  "sync_type": "issue_pair",
  "target_id": 5
}
```

### 9. List Issue Pairs with Filtering

**Request:**
```bash
curl -X GET "http://localhost:8000/api/issue-pairs/?project_mapping=1&source_issue_key=PROJ-123" \
  -H "Accept: application/json"
```

**Response:**
```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 5,
      "project_mapping": 1,
      "project_mapping_name": "Prod to Dev Sync",
      "source_issue_key": "PROJ-123",
      "destination_issue_key": "DEV-456",
      "source_issue_id": "10001",
      "destination_issue_id": "20001",
      "is_active": true,
      "last_synced_at": "2023-01-16T15:30:00Z",
      "created_at": "2023-01-15T10:00:00Z"
    }
  ]
}
```

### 10. List Sync Logs with Filtering

**Request:**
```bash
curl -X GET "http://localhost:8000/api/sync-logs/?operation_type=comment_sync&success=false" \
  -H "Accept: application/json"
```

**Response:**
```json
{
  "count": 3,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 15,
      "operation_type": "comment_sync",
      "operation_type_display": "Comment Sync",
      "direction": "source_to_dest",
      "direction_display": "Source to Destination",
      "project_mapping": 1,
      "project_mapping_name": "Prod to Dev Sync",
      "issue_pair": 5,
      "source_issue_key": "PROJ-123",
      "destination_issue_key": "DEV-456",
      "success": false,
      "http_status": 400,
      "error_message": "Invalid comment format",
      "created_at": "2023-01-16T16:45:00Z"
    }
  ]
}
```

### 11. List Sync Schedules

**Request:**
```bash
curl -X GET "http://localhost:8000/api/sync-schedules/" \
  -H "Accept: application/json"
```

**Response:**
```json
{
  "count": 2,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "project_mapping": 1,
      "project_mapping_name": "Prod to Dev Sync",
      "interval_minutes": 60,
      "is_enabled": true,
      "last_run_at": "2023-01-16T15:00:00Z",
      "next_run_at": "2023-01-16T16:00:00Z",
      "created_at": "2023-01-01T12:30:00Z"
    }
  ]
}
```

## 🔗 Webhook Endpoints

### Issue Created Webhook

**Endpoint:** `POST /webhooks/jira/issue-created/`

**Jira Webhook Configuration:**
- **URL**: `https://your-domain.com/webhooks/jira/issue-created/`
- **Events**: `jira:issue_created`
- **JQL Filter**: Optional (e.g., `project = PROJ`)

**Example Payload from Jira:**
```json
{
  "timestamp": 1642345678000,
  "webhookEvent": "jira:issue_created",
  "issue": {
    "id": "10001",
    "key": "PROJ-123",
    "fields": {
      "summary": "New bug report",
      "description": "Description of the bug",
      "project": {
        "key": "PROJ",
        "name": "Main Project"
      },
      "issuetype": {
        "name": "Bug"
      },
      "status": {
        "name": "To Do"
      }
    }
  }
}
```

**Response:**
```json
{
  "message": "Issues created successfully",
  "created_pairs": [
    {
      "source_key": "PROJ-123",
      "destination_key": "DEV-456",
      "mapping": "Prod to Dev Sync"
    }
  ]
}
```

### Comment Created Webhook

**Endpoint:** `POST /webhooks/jira/comment-created/`

**Jira Webhook Configuration:**
- **URL**: `https://your-domain.com/webhooks/jira/comment-created/`
- **Events**: `comment_created`

**Example Payload from Jira:**
```json
{
  "timestamp": 1642345678000,
  "webhookEvent": "comment_created",
  "issue": {
    "id": "10001",
    "key": "PROJ-123",
    "fields": {
      "project": {
        "key": "PROJ"
      }
    }
  },
  "comment": {
    "id": "10050",
    "body": "This is a new comment on the issue",
    "author": {
      "displayName": "John Doe"
    }
  }
}
```

**Response:**
```json
{
  "message": "Comment webhook processed",
  "synced_comments": [
    {
      "issue_key": "PROJ-123",
      "mapping": "Prod to Dev Sync",
      "direction": "source_to_dest"
    }
  ]
}
```

### Webhook Information

**Endpoint:** `GET /webhooks/info/`

**Response:**
```json
{
  "webhook_endpoints": {
    "issue_created": "http://localhost:8000/webhooks/jira/issue-created/",
    "comment_created": "http://localhost:8000/webhooks/jira/comment-created/"
  },
  "security": {
    "method": "HMAC-SHA256",
    "header": "X-Hub-Signature-256",
    "note": "Configure webhook secret in Jira Instance settings"
  },
  "jira_webhook_events": {
    "issue_created": "jira:issue_created",
    "comment_created": "comment_created"
  }
}
```

## 🧪 Testing with curl

### Test Issue Preview
```bash
# Test with a real Jira instance
curl -X GET "http://localhost:8000/api/jira/preview/?domain=https://atlassian.net&issue_key=DEMO-1" \
  -H "Accept: application/json"
```

### Test Manual Sync
```bash
# First, get a mapping ID
MAPPING_ID=$(curl -s "http://localhost:8000/api/mappings/" | jq -r '.results[0].id')

# Trigger manual sync
curl -X POST "http://localhost:8000/api/sync/manual/" \
  -H "Accept: application/json" \
  -H "Content-Type: application/json" \
  -d "{\"sync_type\": \"mapping\", \"mapping_id\": $MAPPING_ID}"
```

### Test Webhook (Simulate Jira)
```bash
# Simulate issue creation webhook
curl -X POST "http://localhost:8000/webhooks/jira/issue-created/" \
  -H "Content-Type: application/json" \
  -d '{
    "webhookEvent": "jira:issue_created",
    "issue": {
      "id": "10001",
      "key": "TEST-1",
      "fields": {
        "summary": "Test issue from webhook",
        "description": "This is a test issue created via webhook",
        "project": {
          "key": "TEST",
          "name": "Test Project"
        },
        "issuetype": {
          "name": "Task"
        }
      }
    }
  }'
```

## 📊 Pagination

All list endpoints support pagination:

```bash
# Get second page with 10 items per page
curl -X GET "http://localhost:8000/api/sync-logs/?page=2&page_size=10" \
  -H "Accept: application/json"
```

**Response includes pagination info:**
```json
{
  "count": 150,
  "next": "http://localhost:8000/api/sync-logs/?page=3&page_size=10",
  "previous": "http://localhost:8000/api/sync-logs/?page=1&page_size=10",
  "results": [...]
}
```

## 🔍 Filtering and Searching

### Available Filters

| Endpoint | Available Filters |
|----------|-------------------|
| `/api/projects/` | `jira_instance`, `key` |
| `/api/issue-pairs/` | `project_mapping`, `source_issue_key`, `destination_issue_key` |
| `/api/sync-logs/` | `operation_type`, `success`, `project_mapping`, `issue_pair` |
| `/api/sync-schedules/` | `is_enabled`, `project_mapping` |

### Filter Examples

```bash
# Filter projects by Jira instance
curl "http://localhost:8000/api/projects/?jira_instance=1"

# Filter sync logs by success status
curl "http://localhost:8000/api/sync-logs/?success=true"

# Filter by multiple parameters
curl "http://localhost:8000/api/sync-logs/?operation_type=comment_sync&success=false"
```

## ❌ Error Responses

### 400 Bad Request
```json
{
  "error": "Both domain and issue_key parameters are required"
}
```

### 404 Not Found
```json
{
  "error": "No active Jira instance found for domain: https://unknown.com"
}
```

### 500 Internal Server Error
```json
{
  "error": "Internal server error"
}
```

### Validation Errors
```json
{
  "sync_type": ["This field is required."],
  "mapping_id": ["mapping_id is required when sync_type is 'mapping'"]
}
```

## 🔧 Python SDK Example

Here's a simple Python client for the API:

```python
import requests
import json

class JiraSyncClient:
    def __init__(self, base_url, session=None):
        self.base_url = base_url.rstrip('/')
        self.session = session or requests.Session()
    
    def get_mappings(self):
        """Get all project mappings."""
        response = self.session.get(f"{self.base_url}/api/mappings/")
        response.raise_for_status()
        return response.json()
    
    def preview_issue(self, domain, issue_key):
        """Preview a Jira issue."""
        params = {'domain': domain, 'issue_key': issue_key}
        response = self.session.get(f"{self.base_url}/api/jira/preview/", params=params)
        response.raise_for_status()
        return response.json()
    
    def trigger_manual_sync(self, sync_type, target_id):
        """Trigger manual synchronization."""
        data = {'sync_type': sync_type}
        if sync_type == 'mapping':
            data['mapping_id'] = target_id
        else:
            data['issue_pair_id'] = target_id
        
        response = self.session.post(
            f"{self.base_url}/api/sync/manual/",
            json=data,
            headers={'Content-Type': 'application/json'}
        )
        response.raise_for_status()
        return response.json()

# Usage example
client = JiraSyncClient('http://localhost:8000')
mappings = client.get_mappings()
print(f"Found {mappings['count']} mappings")

# Trigger sync for first mapping
if mappings['results']:
    result = client.trigger_manual_sync('mapping', mappings['results'][0]['id'])
    print(f"Sync triggered: {result['task_id']}")
```

This comprehensive API documentation provides all the examples and information needed to integrate with the Jira Sync Service API.
