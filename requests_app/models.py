import uuid

from django.conf import settings
from django.db import models

from donations.models import FoodDonation

class DonationRequest(models.Model):
    STATUS_CHOICES = (
        ('pending', 'Pending'),
        ('accepted', 'Accepted'),
        ('rejected', 'Rejected'),
        ('completed', 'Completed'),
    )

    donation = models.ForeignKey(FoodDonation, on_delete=models.CASCADE, related_name='requests')
    receiver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='requests')
    receiver_organization = models.ForeignKey(
        'accounts.Organization',
        on_delete=models.SET_NULL,
        related_name='organization_requests',
        blank=True,
        null=True,
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    request_date = models.DateTimeField(auto_now_add=True)
    pickup_time = models.DateTimeField(blank=True, null=True)
    accepted_at = models.DateTimeField(blank=True, null=True)
    rejected_at = models.DateTimeField(blank=True, null=True)
    completed_at = models.DateTimeField(blank=True, null=True)

    def __str__(self):
        return f"{self.receiver.username} → {self.donation.food_name} ({self.status})"


class RequestMessage(models.Model):
    donation_request = models.ForeignKey(
        DonationRequest,
        on_delete=models.CASCADE,
        related_name='messages',
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='request_messages',
    )
    body = models.TextField(max_length=2000)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('sent_at', 'pk')

    def __str__(self):
        return f"Message from {self.sender.username} for request {self.donation_request_id}"


class DonationReceipt(models.Model):
    donation_request = models.OneToOneField(
        DonationRequest,
        on_delete=models.PROTECT,
        related_name='receipt',
    )
    receipt_number = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    donation_name = models.CharField(max_length=100)
    quantity = models.CharField(max_length=50)
    donor_name = models.CharField(max_length=300)
    receiver_name = models.CharField(max_length=300)
    donor_organization_name = models.CharField(max_length=150, blank=True)
    receiver_organization_name = models.CharField(max_length=150, blank=True)
    pickup_location = models.CharField(max_length=255)
    pickup_time = models.DateTimeField(blank=True, null=True)
    completed_at = models.DateTimeField(blank=True, null=True)
    issued_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-issued_at',)

    def __str__(self):
        return f"Donation receipt {self.receipt_number}"
    
class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications')
    message = models.CharField(max_length=255)
    donation = models.ForeignKey('donations.FoodDonation', on_delete=models.CASCADE, null=True, blank=True)
    donation_request = models.ForeignKey(
        DonationRequest,
        on_delete=models.SET_NULL,
        related_name='notifications',
        null=True,
        blank=True,
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username}: {self.message[:40]}"
    
class Rating(models.Model):
    donation_request = models.OneToOneField(DonationRequest, on_delete=models.CASCADE, related_name='rating')
    rated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ratings_given')
    rated_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ratings_received')
    score = models.IntegerField(choices=[(1,'1'),(2,'2'),(3,'3'),(4,'4'),(5,'5')])
    comment = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.rated_by.username} rated {self.rated_user.username}: {self.score}★"