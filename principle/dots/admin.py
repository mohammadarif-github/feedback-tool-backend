from django.contrib import admin

from .models import DotsCategory, DotsDetails, DotsGiven, DotsLabel, DotType

# Register your models here.

admin.site.register(DotsCategory)
admin.site.register(DotsLabel)
admin.site.register(DotType)
admin.site.register(DotsGiven)
admin.site.register(DotsDetails)