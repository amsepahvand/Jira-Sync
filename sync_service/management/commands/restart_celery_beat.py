"""
Management command to restart Celery Beat - can be called from admin panel.
"""
import os
import signal
import subprocess
import time
from django.core.management.base import BaseCommand
from django.conf import settings


class Command(BaseCommand):
    help = 'Restart Celery Beat process'

    def add_arguments(self, parser):
        parser.add_argument(
            '--detach',
            action='store_true',
            help='Run Celery Beat in detached mode',
        )

    def handle(self, *args, **options):
        self.stdout.write("🔄 Restarting Celery Beat...")
        
        try:
            # Step 1: Stop existing Celery Beat processes
            self.stdout.write("Stopping existing Celery Beat processes...")
            result = subprocess.run(
                ["pgrep", "-f", "celery.*jira_sync.*beat"],
                capture_output=True,
                text=True
            )
            
            if result.returncode == 0:
                pids = result.stdout.strip().split('\n')
                for pid in pids:
                    if pid:
                        try:
                            os.kill(int(pid), signal.SIGTERM)
                            self.stdout.write(f"Stopped process {pid}")
                        except ProcessLookupError:
                            pass
                
                # Wait for processes to stop
                time.sleep(2)
            else:
                self.stdout.write("No existing Celery Beat processes found")
            
            # Step 2: Start new Celery Beat process
            self.stdout.write("Starting new Celery Beat process...")
            
            # Get project directory
            project_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
            
            # Create logs directory if it doesn't exist
            logs_dir = os.path.join(project_dir, 'logs')
            os.makedirs(logs_dir, exist_ok=True)
            
            # Prepare command
            if options['detach']:
                cmd = [
                    "bash", "-c",
                    f"cd {project_dir} && "
                    "source venv/bin/activate && "
                    "celery -A jira_sync beat --loglevel=info "
                    "--scheduler django_celery_beat.schedulers:DatabaseScheduler "
                    "--logfile=logs/celery_beat.log --detach"
                ]
            else:
                cmd = [
                    "bash", "-c",
                    f"cd {project_dir} && "
                    "source venv/bin/activate && "
                    "nohup celery -A jira_sync beat --loglevel=info "
                    "--scheduler django_celery_beat.schedulers:DatabaseScheduler "
                    "> logs/celery_beat.log 2>&1 &"
                ]
            
            # Start the process
            subprocess.run(cmd, check=True)
            
            # Wait and verify
            time.sleep(3)
            result = subprocess.run(
                ["pgrep", "-f", "celery.*jira_sync.*beat"],
                capture_output=True,
                text=True
            )
            
            if result.returncode == 0:
                new_pid = result.stdout.strip()
                self.stdout.write(f"✅ Celery Beat started successfully (PID: {new_pid})")
                return f"SUCCESS: Celery Beat restarted (PID: {new_pid})"
            else:
                self.stdout.write("❌ Failed to start Celery Beat")
                return "ERROR: Failed to start Celery Beat"
                
        except Exception as e:
            error_msg = f"Error restarting Celery Beat: {e}"
            self.stdout.write(f"❌ {error_msg}")
            return f"ERROR: {error_msg}"
