from django.contrib import admin

from .models import Alert


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ["id", "severity", "category", "title", "batch", "is_read", "created_at"]
    list_filter = ["severity", "category", "is_read"]
    search_fields = ["title", "message"]
