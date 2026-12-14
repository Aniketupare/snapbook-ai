"""Verify PostgreSQL connectivity, migrations, and Gemini model availability."""

from django.core.management.base import BaseCommand
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from ai_assistant.services.gemini_service import GeminiService


class Command(BaseCommand):
    help = "Verify database connectivity, applied migrations, and Gemini model availability."

    def handle(self, *args, **options):
        self.stdout.write("=== SnapBook Environment Verification ===")

        # 1. Database check
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1;")
            self.stdout.write(
                self.style.SUCCESS(f"[OK] Database connected ({connection.vendor})")
            )
            executor = MigrationExecutor(connection)
            targets = executor.loader.graph.leaf_nodes()
            plan = executor.migration_plan(targets)
            if plan:
                self.stdout.write(
                    self.style.WARNING(f"[WARN] {len(plan)} unapplied migration(s) detected. Run: python manage.py migrate")
                )
            else:
                self.stdout.write(self.style.SUCCESS("[OK] All migrations applied"))
        except Exception as exc:
            self.stdout.write(self.style.ERROR(f"[FAIL] Database connection failed: {exc}"))

        # 2. Gemini model checks
        gemini = GeminiService()
        self.stdout.write(f"Configured GEMINI_MODEL: {gemini.model}")
        ok, detail = gemini.verify_model_availability()
        if ok:
            self.stdout.write(self.style.SUCCESS(f"[OK] Primary {detail}"))
        else:
            self.stdout.write(self.style.WARNING(f"[WARN] Primary Gemini check: {detail}"))

        if gemini.fallback_model and gemini.fallback_model != gemini.model:
            fallback_gemini = GeminiService(model=gemini.fallback_model)
            self.stdout.write(f"Configured GEMINI_FALLBACK_MODEL: {gemini.fallback_model}")
            fb_ok, fb_detail = fallback_gemini.verify_model_availability()
            if fb_ok:
                self.stdout.write(self.style.SUCCESS(f"[OK] Fallback {fb_detail}"))
            else:
                self.stdout.write(self.style.WARNING(f"[WARN] Fallback Gemini check: {fb_detail}"))
