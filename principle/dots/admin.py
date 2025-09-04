from django.contrib import admin

from .models import DotsCategory, DotsDetails, DotsGiven, DotsLabel, DotType

# Register your models here.

class DotsAdmin(admin.ModelAdmin):
    list_display = ('category', 'label')
    search_fields = ('category__name', 'label')
    list_filter = ('category',)

admin.site.register(DotsCategory)
admin.site.register(DotsLabel, DotsAdmin)
admin.site.register(DotType)
admin.site.register(DotsGiven)
admin.site.register(DotsDetails)