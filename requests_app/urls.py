from django.urls import path
from . import views

urlpatterns = [
    path('create/<int:pk>/', views.create_request, name='create_request'),
    path('my-requests/', views.my_requests, name='my_requests'),
    path('my-requests/<int:pk>/', views.receiver_request_detail, name='receiver_request_detail'),
    path('conversation/<int:pk>/', views.request_conversation, name='request_conversation'),
    path('incoming/', views.incoming_requests, name='incoming_requests'),
    path('update/<int:pk>/<str:new_status>/', views.update_request_status, name='update_request_status'),
    path('confirm-receipt/<int:pk>/', views.confirm_receipt, name='confirm_receipt'),
    path('receipt/<int:pk>/download/', views.donation_receipt, name='donation_receipt'),
    path('cancel/<int:pk>/', views.cancel_request, name='cancel_request'),
    path('notifications/', views.notifications, name='notifications'),
    path('rate/<int:pk>/', views.rate_donation, name='rate_donation'),
]