from django import forms
from django.utils import timezone
from accounts.models import Organization, OrganizationMembership
from .models import Rating, RequestMessage
from donations.models import FoodDonation


class PickupRequestForm(forms.Form):
    receiver_organization = forms.ModelChoiceField(
        queryset=Organization.objects.none(),
        required=False,
        label='Request on behalf of',
        empty_label='Myself',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    pickup_time = forms.DateTimeField(
        label='Preferred pickup time',
        input_formats=['%Y-%m-%dT%H:%M'],
        widget=forms.DateTimeInput(
            attrs={'class': 'form-control', 'type': 'datetime-local'},
            format='%Y-%m-%dT%H:%M',
        ),
    )

    def __init__(self, *args, donation, user, **kwargs):
        self.donation = donation
        self.user = user
        super().__init__(*args, **kwargs)
        self.fields['receiver_organization'].queryset = Organization.objects.filter(
            role='receiver',
            memberships__user=user,
        ).distinct()
        if donation.pickup_window_start:
            self.fields['pickup_time'].widget.attrs['min'] = timezone.localtime(
                donation.pickup_window_start
            ).strftime('%Y-%m-%dT%H:%M')
        if donation.pickup_window_end:
            self.fields['pickup_time'].widget.attrs['max'] = timezone.localtime(
                donation.pickup_window_end
            ).strftime('%Y-%m-%dT%H:%M')

    def clean_pickup_time(self):
        pickup_time = self.cleaned_data['pickup_time']
        donation = self.donation
        if pickup_time <= timezone.now():
            raise forms.ValidationError("Choose a pickup time in the future.")
        if pickup_time >= donation.expiry_time:
            raise forms.ValidationError("Pickup must be scheduled before the food expires.")
        if donation.pickup_window_start and pickup_time < donation.pickup_window_start:
            raise forms.ValidationError("Choose a time within the donor's pickup availability.")
        if donation.pickup_window_end and pickup_time > donation.pickup_window_end:
            raise forms.ValidationError("Choose a time within the donor's pickup availability.")
        return pickup_time

class RatingForm(forms.ModelForm):
    class Meta:
        model = Rating
        fields = ['score', 'comment']
        widgets = {
            'score': forms.Select(
                choices=[(5,'★★★★★ Excellent'),(4,'★★★★☆ Good'),(3,'★★★☆☆ Average'),(2,'★★☆☆☆ Poor'),(1,'★☆☆☆☆ Very Poor')],
                attrs={'class': 'form-select'}
            ),
            'comment': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Optional feedback about this donation...'}),
        }


class RequestMessageForm(forms.ModelForm):
    class Meta:
        model = RequestMessage
        fields = ['body']
        widgets = {
            'body': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'maxlength': 2000,
                'placeholder': 'Write a message about pickup or this donation...',
            }),
        }