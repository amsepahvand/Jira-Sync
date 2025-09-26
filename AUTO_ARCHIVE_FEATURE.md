# Auto-Archive Feature for Jira Sync Service

## Overview

The auto-archive feature automatically archives issue pairs that have been in "done" status for a configurable number of days. Once archived, issue pairs are no longer synchronized, helping to reduce system load and focus sync operations on active issues.

## Key Features

- **Configurable "Done" Statuses**: Define which status names are considered "done" (e.g., "Done", "Closed", "Resolved")
- **Configurable Archive Delay**: Set how many days both issues must be in done status before archiving (1-365 days)
- **Per-Project Mapping Configuration**: Each project mapping can have its own auto-archive settings
- **Automatic Tracking**: System tracks when both issues first reach done status
- **Admin Interface**: Full admin panel support for managing configurations
- **Manual Controls**: Run archive process manually or unarchive issues if needed

## How It Works

1. **Status Monitoring**: The system monitors the status of both issues in each pair
2. **Done Timestamp Tracking**: When both issues reach a "done" status, the system records the timestamp
3. **Archive Check**: Daily (or on-demand), the system checks if enough days have passed since both issues were done
4. **Automatic Archiving**: Issue pairs that meet the criteria are automatically archived and marked as inactive

## Setup Instructions

### 1. Create Auto-Archive Configuration

1. Go to Django Admin → Auto Archive Configurations
2. Click "Add Auto Archive Configuration"
3. Fill in the required fields:
   - **Name**: Descriptive name (e.g., "Archive completed issues after 10 days")
   - **Project Mapping**: Select the project mapping this applies to
   - **Done Statuses**: JSON list of status names, e.g., `["Done", "Closed", "Resolved"]`
   - **Archive After Days**: Number of days (e.g., `10`)
   - **Is Enabled**: Check to activate

### 2. Set Up Periodic Task (Automatic)

The system automatically creates a daily periodic task when you run:

```bash
python manage.py setup_periodic_sync_tasks
```

This creates a daily task that runs auto-archive for all enabled configurations.

### 3. Manual Operation

You can also run the archive process manually:

```bash
# List all configurations
python manage.py auto_archive_issues --list-configs

# Run for all enabled configurations
python manage.py auto_archive_issues

# Run for specific configuration
python manage.py auto_archive_issues --config-id 1

# Dry run (see what would be archived without making changes)
python manage.py auto_archive_issues --dry-run
```

## Admin Interface Features

### Auto Archive Configurations
- **List View**: Shows all configurations with status and last run information
- **Actions**: 
  - "🗃️ Run auto-archive now" - Manually trigger archive process
  - "🟢 Enable selected configurations" - Enable multiple configs
  - "🔴 Disable selected configurations" - Disable multiple configs

### Issue Pairs
- **Archive Status Column**: Shows current archive status with visual indicators
- **Archive Fields**: New fields for archive tracking (archived_at, archive_reason, both_done_since)
- **Actions**:
  - "📤 Unarchive selected pairs" - Restore archived pairs to active status

## Configuration Examples

### Example 1: Standard 10-day Archive
```json
{
  "name": "Standard Archive - 10 days",
  "project_mapping": "ProjectA to ProjectB",
  "done_statuses": ["Done", "Closed"],
  "archive_after_days": 10,
  "is_enabled": true
}
```

### Example 2: Quick Archive for Bug Fixes
```json
{
  "name": "Bug Fix Archive - 3 days",
  "project_mapping": "Bug Tracking",
  "done_statuses": ["Resolved", "Verified", "Closed"],
  "archive_after_days": 3,
  "is_enabled": true
}
```

### Example 3: Long-term Project Archive
```json
{
  "name": "Project Archive - 30 days",
  "project_mapping": "Long-term Projects",
  "done_statuses": ["Done", "Delivered", "Closed"],
  "archive_after_days": 30,
  "is_enabled": true
}
```

## Status Indicators

### Archive Status Display
- **✅ Active**: Issue pair is active and syncing
- **⏳ Done for X days**: Both issues are done, counting down to archive
- **🗃️ Archived**: Issue pair has been archived (with date)

### Configuration Status
- **🟢 Active**: Configuration is enabled and running
- **🔴 Disabled**: Configuration is disabled
- **⚠️ Not configured**: Missing done statuses configuration

## Important Notes

1. **Unidirectional Sync**: The auto-archive feature respects the existing unidirectional sync behavior
2. **Status Reset**: If either issue moves out of "done" status, the done timestamp is reset
3. **Manual Override**: Archived issues can be manually unarchived through the admin interface
4. **Logging**: All archive operations are logged in the SyncLog model
5. **Performance**: Archived issues are excluded from regular sync operations, improving performance

## Troubleshooting

### Issue: Archive not running automatically
- Check that the periodic task is enabled in Django Admin → Periodic Tasks
- Verify Celery Beat is running: `celery -A jira_sync beat`
- Check configuration is enabled and has valid done_statuses

### Issue: Issues not being archived
- Verify both issues are actually in the configured done statuses
- Check the both_done_since timestamp is set correctly
- Ensure enough days have passed since both_done_since

### Issue: Wrong issues being archived
- Review the done_statuses configuration
- Check if status names match exactly (case-sensitive)
- Use dry-run mode to test: `python manage.py auto_archive_issues --dry-run`

## API Integration

The auto-archive feature integrates seamlessly with the existing sync service:

- **Sync Operations**: Automatically skip archived issue pairs
- **Webhook Processing**: Archived pairs are excluded from webhook-triggered syncs  
- **Manual Sync**: Admin actions respect archive status
- **Logging**: Archive operations are logged alongside other sync operations

## Migration Notes

The auto-archive feature adds the following fields to existing models:

**IssuePair Model**:
- `is_archived` (Boolean): Whether the pair is archived
- `archived_at` (DateTime): When the pair was archived
- `both_done_since` (DateTime): When both issues first reached done status
- `archive_reason` (String): Reason for archiving

**New Model**:
- `AutoArchiveConfig`: Configuration for auto-archive behavior

All existing issue pairs will have `is_archived=False` by default, so no existing functionality is affected.
