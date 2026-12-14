"""Create a PostgreSQL GIN index on Bookmark.search_vector when running on PostgreSQL."""

from django.db import migrations


def create_gin_index(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute(
            "CREATE INDEX IF NOT EXISTS idx_bookmark_search_vector_gin "
            "ON bookmarks_bookmark USING gin(search_vector);"
        )


def drop_gin_index(apps, schema_editor):
    if schema_editor.connection.vendor == "postgresql":
        schema_editor.execute("DROP INDEX IF EXISTS idx_bookmark_search_vector_gin;")


class Migration(migrations.Migration):
    dependencies = [
        ("bookmarks", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_gin_index, reverse_code=drop_gin_index),
    ]
