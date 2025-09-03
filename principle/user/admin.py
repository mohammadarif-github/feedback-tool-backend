from django.contrib import admin

# Register your models here.
from .models import User


class UserAdmin(admin.ModelAdmin):
    list_display = ('email', 'first_name', 'last_name', 'role', 'dots_given', 'dots_received' )
    search_fields = ('email', 'first_name', 'last_name')
    list_filter = ('role',)

admin.site.register(User, UserAdmin)