from django.contrib import admin

from .models import Batch


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = [
        "batch_code",
        "name",
        "organism",
        "status",
        "current_temperature",
        "current_ph",
        "product_yield",
        "created_at",
    ]
    list_filter = ["status", "organism"]
    search_fields = ["batch_code", "name", "organism"]
