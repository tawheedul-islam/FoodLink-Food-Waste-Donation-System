from django.contrib import admin
from .models import DonationRequest, Notification, Rating


@admin.register(DonationRequest)
class DonationRequestAdmin(admin.ModelAdmin):
    list_display = ('donation', 'receiver', 'status', 'request_date')
    list_filter = ('status', 'request_date')
    search_fields = ('donation__food_name', 'receiver__username')
    ordering = ('-request_date',)
    date_hierarchy = 'request_date'
    list_select_related = ('donation', 'receiver')
    list_per_page = 50

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'message', 'is_read', 'created_at')
    list_filter = ('is_read', 'created_at')
    search_fields = ('user__username', 'message')
    list_select_related = ('user', 'donation')
    list_per_page = 50
    
@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    list_display = ('rated_by', 'rated_user', 'score', 'created_at')
    list_filter = ('score', 'created_at')
    search_fields = ('rated_by__username', 'rated_user__username', 'comment')
    list_select_related = ('rated_by', 'rated_user', 'donation_request')
    list_per_page = 50