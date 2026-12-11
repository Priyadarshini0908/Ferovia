from django.contrib import admin

from .models import Batch, KineticFit, Organism, Reading, Sample


@admin.register(Organism)
class OrganismAdmin(admin.ModelAdmin):
    list_display = ["name", "type", "oxygen_requirement", "t_opt", "ph_opt", "mu_max", "theoretical_yps"]
    search_fields = ["name"]


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = ["batch_code", "name", "organism", "organism_ref", "status", "mode", "is_golden", "current_temperature", "current_ph", "product_yield", "created_at"]
    list_filter = ["status", "organism", "is_golden", "mode"]
    search_fields = ["batch_code", "name", "organism"]
    readonly_fields = ["product_yield"]


@admin.register(Reading)
class ReadingAdmin(admin.ModelAdmin):
    list_display = ["batch", "time_h", "temperature_c", "ph", "do_pct", "source"]
    list_filter = ["batch", "source"]


@admin.register(Sample)
class SampleAdmin(admin.ModelAdmin):
    list_display = ["batch", "time_h", "biomass_g_l", "od600", "substrate_g_l", "product_g_l"]
    list_filter = ["batch"]


@admin.register(KineticFit)
class KineticFitAdmin(admin.ModelAdmin):
    list_display = ["batch", "model", "status", "n_samples", "fitted_at"]
