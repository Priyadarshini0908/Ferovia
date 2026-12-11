from django.contrib import admin

from .models import Batch, BatchReading


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = [
        "batch_code",
        "name",
        "organism",
        "status",
        "is_golden",
        "current_temperature",
        "current_ph",
        "product_yield",
        "created_at",
    ]
    list_filter = ["status", "organism", "is_golden"]
    search_fields = ["batch_code", "name", "organism"]


@admin.register(BatchReading)
class BatchReadingAdmin(admin.ModelAdmin):
    list_display = ["batch", "timestamp", "temperature", "ph", "dissolved_oxygen", "product_g_l"]
    list_filter = ["batch"]
