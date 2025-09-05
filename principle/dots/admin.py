from django.contrib import admin

from .models import DotsCategory, DotsDetails, DotsGiven, DotsLabel, DotType

# Register your models here.

class DotsAdmin(admin.ModelAdmin):
    list_display = ('label', 'category')
    search_fields = ('category__name', 'label')
    list_filter = ('category',)

class DotsDetailsAdmin(admin.ModelAdmin):
    list_display = ('dot', 'label', 'dot_type')
    search_fields = ('dot__giver__email', 'dot__receiver__email', 'label__label', 'dot_type__type')
    list_filter = ('dot_type', 'dot__giver', 'dot__receiver')

class DotsGivenAdmin(admin.ModelAdmin):
    list_display = ('giver', 'receiver', 'comment', 'created_at')
    search_fields = ('giver__email', 'receiver__email')
    list_filter = ('giver', 'receiver')

admin.site.register(DotsCategory)
admin.site.register(DotsLabel, DotsAdmin)
admin.site.register(DotType)
admin.site.register(DotsGiven, DotsGivenAdmin)
admin.site.register(DotsDetails, DotsDetailsAdmin)