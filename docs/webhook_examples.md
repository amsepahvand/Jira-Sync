# Jira Webhook Examples and Testing

This document provides examples of Jira webhook payloads and instructions for testing webhook functionality.

## 🔗 Webhook Endpoints

| Endpoint | Purpose | Jira Event |
|----------|---------|------------|
| `/webhooks/jira/issue-created/` | Handle new issue creation | `jira:issue_created` |
| `/webhooks/jira/comment-created/` | Handle new comments | `comment_created` |
| `/webhooks/info/` | Get webhook configuration info | N/A |

## 🛠️ Jira Webhook Configuration

### 1. Access Jira Webhook Settings

**For Jira Cloud:**
1. Go to Jira Settings (⚙️) → System → Webhooks
2. Click "Create a webhook"

**For Jira Server:**
1. Go to Administration → System → Webhooks
2. Click "Create a webhook"

### 2. Issue Creation Webhook

**Configuration:**
- **Name**: `Jira Sync - Issue Created`
- **Status**: `Enabled`
- **URL**: `https://your-domain.com/webhooks/jira/issue-created/`
- **Description**: `Sync new issues to destination Jira instances`

**Events to select:**
- ✅ Issue → created

**JQL Filter (optional):**
```jql
project in (PROJ, SUPPORT, DEV)
```

**Advanced Settings:**
- **Exclude body**: Unchecked
- **Custom headers**: 
  - `X-Hub-Signature-256`: `your-webhook-secret` (if configured)

### 3. Comment Creation Webhook

**Configuration:**
- **Name**: `Jira Sync - Comment Created`
- **Status**: `Enabled`
- **URL**: `https://your-domain.com/webhooks/jira/comment-created/`
- **Description**: `Sync new comments between Jira instances`

**Events to select:**
- ✅ Comment → created

## 📋 Webhook Payload Examples

### Issue Created Webhook Payload

```json
{
  "timestamp": 1642345678000,
  "webhookEvent": "jira:issue_created",
  "issue_event_type_name": "issue_created",
  "user": {
    "self": "https://company.atlassian.net/rest/api/2/user?username=admin",
    "name": "admin",
    "key": "admin",
    "emailAddress": "admin@company.com",
    "displayName": "Administrator"
  },
  "issue": {
    "id": "10001",
    "self": "https://company.atlassian.net/rest/api/2/issue/10001",
    "key": "PROJ-123",
    "fields": {
      "summary": "Fix critical authentication bug",
      "description": "Users are unable to authenticate due to session timeout issues. This is affecting production users.",
      "project": {
        "self": "https://company.atlassian.net/rest/api/2/project/10000",
        "id": "10000",
        "key": "PROJ",
        "name": "Main Project",
        "projectTypeKey": "software"
      },
      "issuetype": {
        "self": "https://company.atlassian.net/rest/api/2/issuetype/1",
        "id": "1",
        "name": "Bug",
        "subtask": false,
        "iconUrl": "https://company.atlassian.net/images/icons/issuetypes/bug.png"
      },
      "status": {
        "self": "https://company.atlassian.net/rest/api/2/status/1",
        "id": "1",
        "name": "To Do",
        "statusCategory": {
          "id": 2,
          "name": "To Do",
          "colorName": "blue-gray"
        }
      },
      "priority": {
        "self": "https://company.atlassian.net/rest/api/2/priority/1",
        "id": "1",
        "name": "High",
        "iconUrl": "https://company.atlassian.net/images/icons/priorities/high.svg"
      },
      "assignee": {
        "self": "https://company.atlassian.net/rest/api/2/user?username=developer",
        "name": "developer",
        "emailAddress": "dev@company.com",
        "displayName": "John Developer"
      },
      "reporter": {
        "self": "https://company.atlassian.net/rest/api/2/user?username=admin",
        "name": "admin",
        "emailAddress": "admin@company.com",
        "displayName": "Administrator"
      },
      "created": "2023-01-15T10:30:00.000+0000",
      "updated": "2023-01-15T10:30:00.000+0000"
    }
  }
}
```

### Comment Created Webhook Payload

```json
{
  "timestamp": 1642345678000,
  "webhookEvent": "comment_created",
  "comment": {
    "self": "https://company.atlassian.net/rest/api/2/issue/10001/comment/10050",
    "id": "10050",
    "body": "I've investigated this issue and found that the session timeout is set too low. We need to increase it to 30 minutes.",
    "author": {
      "self": "https://company.atlassian.net/rest/api/2/user?username=developer",
      "name": "developer",
      "emailAddress": "dev@company.com",
      "displayName": "John Developer"
    },
    "created": "2023-01-15T14:20:00.000+0000",
    "updated": "2023-01-15T14:20:00.000+0000"
  },
  "issue": {
    "id": "10001",
    "self": "https://company.atlassian.net/rest/api/2/issue/10001",
    "key": "PROJ-123",
    "fields": {
      "summary": "Fix critical authentication bug",
      "project": {
        "id": "10000",
        "key": "PROJ",
        "name": "Main Project"
      },
      "status": {
        "id": "3",
        "name": "In Progress"
      }
    }
  }
}
```

## 🧪 Testing Webhooks

### 1. Using curl to Simulate Jira Webhooks

#### Test Issue Creation Webhook

```bash
curl -X POST "http://localhost:8000/webhooks/jira/issue-created/" \
  -H "Content-Type: application/json" \
  -H "User-Agent: Atlassian-Webhook/1.0" \
  -d '{
    "timestamp": 1642345678000,
    "webhookEvent": "jira:issue_created",
    "issue": {
      "id": "10001",
      "key": "TEST-1",
      "fields": {
        "summary": "Test issue from webhook",
        "description": "This is a test issue created via webhook simulation",
        "project": {
          "key": "TEST",
          "name": "Test Project"
        },
        "issuetype": {
          "name": "Task"
        },
        "status": {
          "name": "To Do"
        },
        "created": "2023-01-15T10:30:00.000+0000",
        "updated": "2023-01-15T10:30:00.000+0000"
      }
    }
  }'
```

#### Test Comment Creation Webhook

```bash
curl -X POST "http://localhost:8000/webhooks/jira/comment-created/" \
  -H "Content-Type: application/json" \
  -H "User-Agent: Atlassian-Webhook/1.0" \
  -d '{
    "timestamp": 1642345678000,
    "webhookEvent": "comment_created",
    "comment": {
      "id": "10050",
      "body": "This is a test comment from webhook simulation"
    },
    "issue": {
      "id": "10001",
      "key": "TEST-1",
      "fields": {
        "project": {
          "key": "TEST"
        }
      }
    }
  }'
```

### 2. Testing with Webhook Secret

If you have configured a webhook secret, include the HMAC signature:

```bash
# Generate HMAC signature (using openssl)
PAYLOAD='{"webhookEvent":"jira:issue_created","issue":{"key":"TEST-1"}}'
SECRET="your-webhook-secret"
SIGNATURE=$(echo -n "$PAYLOAD" | openssl dgst -sha256 -hmac "$SECRET" | sed 's/^.* //')

curl -X POST "http://localhost:8000/webhooks/jira/issue-created/" \
  -H "Content-Type: application/json" \
  -H "X-Hub-Signature-256: sha256=$SIGNATURE" \
  -d "$PAYLOAD"
```

### 3. Python Script for Testing

```python
#!/usr/bin/env python3
"""
Script to test Jira Sync Service webhooks.
"""
import requests
import json
import hmac
import hashlib
from datetime import datetime

class WebhookTester:
    def __init__(self, base_url, webhook_secret=None):
        self.base_url = base_url.rstrip('/')
        self.webhook_secret = webhook_secret
    
    def _generate_signature(self, payload):
        """Generate HMAC signature for webhook payload."""
        if not self.webhook_secret:
            return None
        
        payload_bytes = json.dumps(payload, separators=(',', ':')).encode('utf-8')
        signature = hmac.new(
            self.webhook_secret.encode('utf-8'),
            payload_bytes,
            hashlib.sha256
        ).hexdigest()
        return f"sha256={signature}"
    
    def test_issue_created(self, project_key="TEST", issue_key="TEST-1"):
        """Test issue creation webhook."""
        payload = {
            "timestamp": int(datetime.now().timestamp() * 1000),
            "webhookEvent": "jira:issue_created",
            "issue": {
                "id": "10001",
                "key": issue_key,
                "fields": {
                    "summary": f"Test issue {issue_key} from webhook",
                    "description": "This is a test issue created via webhook simulation",
                    "project": {
                        "key": project_key,
                        "name": f"{project_key} Project"
                    },
                    "issuetype": {
                        "name": "Task"
                    },
                    "status": {
                        "name": "To Do"
                    },
                    "created": datetime.now().isoformat() + "Z",
                    "updated": datetime.now().isoformat() + "Z"
                }
            }
        }
        
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "Atlassian-Webhook/1.0"
        }
        
        signature = self._generate_signature(payload)
        if signature:
            headers["X-Hub-Signature-256"] = signature
        
        url = f"{self.base_url}/webhooks/jira/issue-created/"
        response = requests.post(url, json=payload, headers=headers)
        
        print(f"Issue Creation Webhook Test:")
        print(f"  URL: {url}")
        print(f"  Status: {response.status_code}")
        print(f"  Response: {response.text}")
        print()
        
        return response
    
    def test_comment_created(self, issue_key="TEST-1", project_key="TEST"):
        """Test comment creation webhook."""
        payload = {
            "timestamp": int(datetime.now().timestamp() * 1000),
            "webhookEvent": "comment_created",
            "comment": {
                "id": "10050",
                "body": f"Test comment on {issue_key} from webhook simulation"
            },
            "issue": {
                "id": "10001",
                "key": issue_key,
                "fields": {
                    "project": {
                        "key": project_key
                    }
                }
            }
        }
        
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "Atlassian-Webhook/1.0"
        }
        
        signature = self._generate_signature(payload)
        if signature:
            headers["X-Hub-Signature-256"] = signature
        
        url = f"{self.base_url}/webhooks/jira/comment-created/"
        response = requests.post(url, json=payload, headers=headers)
        
        print(f"Comment Creation Webhook Test:")
        print(f"  URL: {url}")
        print(f"  Status: {response.status_code}")
        print(f"  Response: {response.text}")
        print()
        
        return response

if __name__ == "__main__":
    # Configuration
    BASE_URL = "http://localhost:8000"
    WEBHOOK_SECRET = None  # Set to your webhook secret if configured
    
    # Create tester
    tester = WebhookTester(BASE_URL, WEBHOOK_SECRET)
    
    # Run tests
    print("Testing Jira Sync Service Webhooks")
    print("=" * 40)
    
    tester.test_issue_created("PROJ", "PROJ-999")
    tester.test_comment_created("PROJ-999", "PROJ")
```

### 4. Using Postman

**Import this collection for Postman testing:**

```json
{
  "info": {
    "name": "Jira Sync Service Webhooks",
    "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
  },
  "item": [
    {
      "name": "Test Issue Created Webhook",
      "request": {
        "method": "POST",
        "header": [
          {
            "key": "Content-Type",
            "value": "application/json"
          },
          {
            "key": "User-Agent",
            "value": "Atlassian-Webhook/1.0"
          }
        ],
        "body": {
          "mode": "raw",
          "raw": "{\n  \"timestamp\": 1642345678000,\n  \"webhookEvent\": \"jira:issue_created\",\n  \"issue\": {\n    \"id\": \"10001\",\n    \"key\": \"TEST-1\",\n    \"fields\": {\n      \"summary\": \"Test issue from Postman\",\n      \"description\": \"This is a test issue\",\n      \"project\": {\n        \"key\": \"TEST\",\n        \"name\": \"Test Project\"\n      },\n      \"issuetype\": {\n        \"name\": \"Task\"\n      }\n    }\n  }\n}"
        },
        "url": {
          "raw": "{{base_url}}/webhooks/jira/issue-created/",
          "host": ["{{base_url}}"],
          "path": ["webhooks", "jira", "issue-created", ""]
        }
      }
    },
    {
      "name": "Test Comment Created Webhook",
      "request": {
        "method": "POST",
        "header": [
          {
            "key": "Content-Type",
            "value": "application/json"
          }
        ],
        "body": {
          "mode": "raw",
          "raw": "{\n  \"timestamp\": 1642345678000,\n  \"webhookEvent\": \"comment_created\",\n  \"comment\": {\n    \"id\": \"10050\",\n    \"body\": \"Test comment from Postman\"\n  },\n  \"issue\": {\n    \"key\": \"TEST-1\",\n    \"fields\": {\n      \"project\": {\n        \"key\": \"TEST\"\n      }\n    }\n  }\n}"
        },
        "url": {
          "raw": "{{base_url}}/webhooks/jira/comment-created/",
          "host": ["{{base_url}}"],
          "path": ["webhooks", "jira", "comment-created", ""]
        }
      }
    }
  ],
  "variable": [
    {
      "key": "base_url",
      "value": "http://localhost:8000"
    }
  ]
}
```

## 🔒 Webhook Security

### HMAC Signature Verification

The service supports HMAC-SHA256 signature verification:

1. **Configure Secret**: Set `webhook_secret` in your Jira Instance configuration
2. **Header**: Jira sends signature in `X-Hub-Signature-256` header
3. **Format**: `sha256=<hex_digest>`

### Testing Signature Verification

```bash
# Test with correct signature
PAYLOAD='{"test": "data"}'
SECRET="my-secret"
SIGNATURE=$(echo -n "$PAYLOAD" | openssl dgst -sha256 -hmac "$SECRET" | awk '{print $2}')

curl -X POST "http://localhost:8000/webhooks/jira/issue-created/" \
  -H "Content-Type: application/json" \
  -H "X-Hub-Signature-256: sha256=$SIGNATURE" \
  -d "$PAYLOAD"

# Test with incorrect signature (should fail)
curl -X POST "http://localhost:8000/webhooks/jira/issue-created/" \
  -H "Content-Type: application/json" \
  -H "X-Hub-Signature-256: sha256=invalid-signature" \
  -d "$PAYLOAD"
```

## 📊 Monitoring Webhook Activity

### View Webhook Logs

Check sync logs in Django Admin or via API:

```bash
# Get recent webhook-related logs
curl "http://localhost:8000/api/sync-logs/?operation_type=issue_create"
curl "http://localhost:8000/api/sync-logs/?operation_type=comment_sync"
```

### Django Logs

Check Django application logs for webhook processing:

```bash
# Docker logs
docker-compose logs -f web

# Direct logs (if running locally)
tail -f /var/log/jira-sync/django.log
```

## 🐛 Troubleshooting Webhooks

### Common Issues

1. **Webhook Not Triggering**:
   - Verify webhook URL is accessible from Jira
   - Check firewall/network settings
   - Ensure HTTPS for production

2. **Authentication Failures**:
   - Verify webhook secret configuration
   - Check HMAC signature generation
   - Ensure header name is correct

3. **Project Not Found**:
   - Verify project key exists in sync service
   - Check project mapping configuration
   - Ensure project is active

4. **Issue Creation Fails**:
   - Check destination Jira credentials
   - Verify project permissions
   - Check issue type configuration

### Debug Mode

Enable debug logging for webhooks:

```python
# In Django settings
LOGGING['loggers']['sync_service.webhook_views'] = {
    'handlers': ['console'],
    'level': 'DEBUG',
    'propagate': False,
}
```

### Test Connectivity

Test if your webhook endpoint is accessible:

```bash
# Test from external service
curl -X GET "https://your-domain.com/webhooks/info/"

# Test webhook endpoint health
curl -X POST "https://your-domain.com/webhooks/jira/issue-created/" \
  -H "Content-Type: application/json" \
  -d '{"test": true}'
```

This comprehensive webhook documentation provides everything needed to configure, test, and troubleshoot Jira webhooks with the sync service.
