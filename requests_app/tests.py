from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.models import Organization, OrganizationMembership
from donations.models import FoodDonation
from .models import DonationReceipt, DonationRequest, Notification, RequestMessage


class PickupSchedulingTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.donor = User.objects.create_user(
            username='donor',
            password='test-password',
            role='donor',
        )
        self.receiver = User.objects.create_user(
            username='receiver',
            password='test-password',
            role='receiver',
        )
        self.pickup_start = now + timedelta(days=1)
        self.pickup_end = now + timedelta(days=2)
        self.donation = FoodDonation.objects.create(
            donor=self.donor,
            food_name='Fresh produce',
            category='raw',
            quantity='5 kg',
            expiry_time=now + timedelta(days=3),
            pickup_location='Community center',
            pickup_window_start=self.pickup_start,
            pickup_window_end=self.pickup_end,
        )
        self.client.force_login(self.receiver)

    def pickup_time_input(self, value):
        return timezone.localtime(value).strftime('%Y-%m-%dT%H:%M')

    def test_request_participants_can_exchange_messages_and_notify_each_other(self):
        donation_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
        )
        conversation_url = reverse('request_conversation', args=[donation_request.pk])

        receiver_page = self.client.get(conversation_url)
        self.assertEqual(receiver_page.status_code, 200)
        self.assertContains(receiver_page, 'No messages yet')
        self.assertContains(
            self.client.get(reverse('my_requests')),
            reverse('request_conversation', args=[donation_request.pk]),
        )

        response = self.client.post(conversation_url, {'body': '  What time should I arrive?  '})
        self.assertRedirects(response, conversation_url)
        message = RequestMessage.objects.get(donation_request=donation_request)
        self.assertEqual(message.sender, self.receiver)
        self.assertEqual(message.body, 'What time should I arrive?')
        donor_notification = Notification.objects.get(
            user=self.donor,
            donation_request=donation_request,
        )
        self.assertIn('New message from receiver', donor_notification.message)
        self.client.force_login(self.donor)
        self.assertContains(
            self.client.get(reverse('notifications')),
            conversation_url,
        )

        self.client.force_login(self.donor)
        self.assertContains(
            self.client.get(reverse('incoming_requests')),
            conversation_url,
        )
        donor_page = self.client.get(conversation_url)
        self.assertContains(donor_page, 'What time should I arrive?')
        self.assertContains(donor_page, 'receiver')

        response = self.client.post(conversation_url, {'body': 'I will be there at 3 PM.'})
        self.assertRedirects(response, conversation_url)
        message.refresh_from_db()
        self.assertEqual(RequestMessage.objects.filter(donation_request=donation_request).count(), 2)
        receiver_notification = Notification.objects.get(
            user=self.receiver,
            donation_request=donation_request,
        )
        self.assertIn('New message from donor', receiver_notification.message)

    def test_request_messages_reject_blank_or_overlong_text_and_escape_html(self):
        donation_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
        )
        conversation_url = reverse('request_conversation', args=[donation_request.pk])

        for body in ('   ', 'x' * 2001):
            with self.subTest(body_length=len(body)):
                response = self.client.post(conversation_url, {'body': body})
                self.assertEqual(response.status_code, 200)
                self.assertFalse(RequestMessage.objects.exists())

        response = self.client.post(conversation_url, {'body': '<script>alert(1)</script>'})
        self.assertRedirects(response, conversation_url)
        page = self.client.get(conversation_url)
        self.assertContains(page, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(page, '<script>alert(1)</script>')

    def test_conversation_access_is_limited_to_request_parties_and_workspaces(self):
        donation_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
        )
        conversation_url = reverse('request_conversation', args=[donation_request.pk])

        outsider = User.objects.create_user(
            username='conversation-outsider',
            password='test-password',
            role='receiver',
        )
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(conversation_url).status_code, 404)
        self.assertEqual(
            self.client.post(conversation_url, {'body': 'Unauthorized message'}).status_code,
            404,
        )
        self.assertFalse(RequestMessage.objects.exists())

        donor_teammate = User.objects.create_user(
            username='conversation-donor-teammate',
            password='test-password',
            role='donor',
        )
        donor_organization = Organization.objects.create(
            name='Conversation donor team',
            role='donor',
            created_by=self.donor,
        )
        OrganizationMembership.objects.create(
            organization=donor_organization,
            user=self.donor,
            role=OrganizationMembership.ROLE_OWNER,
        )
        OrganizationMembership.objects.create(
            organization=donor_organization,
            user=donor_teammate,
            role=OrganizationMembership.ROLE_MEMBER,
        )
        self.donation.organization = donor_organization
        self.donation.save(update_fields=['organization'])

        self.client.force_login(donor_teammate)
        self.assertEqual(self.client.get(conversation_url).status_code, 200)
        self.client.post(conversation_url, {'body': 'Workspace donor message'})
        self.assertTrue(Notification.objects.filter(
            user=self.receiver,
            donation_request=donation_request,
        ).exists())
        self.assertFalse(Notification.objects.filter(
            user=self.donor,
            donation_request=donation_request,
        ).exists())

        self.client.force_login(self.receiver)
        receiver_teammate = User.objects.create_user(
            username='conversation-receiver-teammate',
            password='test-password',
            role='receiver',
        )
        receiver_organization = Organization.objects.create(
            name='Conversation receiver team',
            role='receiver',
            created_by=self.receiver,
        )
        OrganizationMembership.objects.create(
            organization=receiver_organization,
            user=self.receiver,
            role=OrganizationMembership.ROLE_OWNER,
        )
        OrganizationMembership.objects.create(
            organization=receiver_organization,
            user=receiver_teammate,
            role=OrganizationMembership.ROLE_MEMBER,
        )
        donation_request.receiver_organization = receiver_organization
        donation_request.save(update_fields=['receiver_organization'])

        self.client.force_login(receiver_teammate)
        self.assertEqual(self.client.get(conversation_url).status_code, 200)
        self.client.post(conversation_url, {'body': 'Workspace receiver message'})
        self.assertTrue(Notification.objects.filter(
            user=self.donor,
            donation_request=donation_request,
        ).exists())
        self.assertTrue(Notification.objects.filter(
            user=donor_teammate,
            donation_request=donation_request,
        ).exists())

    def test_other_roles_cannot_start_conversations(self):
        donation_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
        )
        admin_user = User.objects.create_user(
            username='conversation-admin',
            password='test-password',
            role='admin',
        )
        self.client.force_login(admin_user)

        response = self.client.get(
            reverse('request_conversation', args=[donation_request.pk]),
        )

        self.assertRedirects(response, reverse('dashboard'))
        self.assertFalse(RequestMessage.objects.exists())

    def test_receiver_proposes_pickup_time_and_donor_confirms(self):
        pickup_time = self.pickup_start + timedelta(hours=2)
        response = self.client.post(
            reverse('create_request', args=[self.donation.pk]),
            {'pickup_time': self.pickup_time_input(pickup_time)},
        )

        self.assertRedirects(response, reverse('my_requests'))
        request = DonationRequest.objects.get(donation=self.donation)
        self.assertEqual(request.pickup_time, pickup_time.replace(second=0, microsecond=0))
        self.donation.refresh_from_db()
        self.assertEqual(self.donation.status, 'requested')
        self.assertTrue(Notification.objects.filter(user=self.donor, message__contains='requested').exists())

        self.client.force_login(self.donor)
        response = self.client.post(
            reverse('update_request_status', args=[request.pk, 'accepted']),
        )

        self.assertRedirects(response, reverse('incoming_requests'))
        request.refresh_from_db()
        self.assertEqual(request.status, 'accepted')
        self.assertIsNotNone(request.accepted_at)
        self.assertTrue(Notification.objects.filter(
            user=self.receiver,
            message__contains='Pickup is confirmed',
        ).exists())

        response = self.client.post(
            reverse('update_request_status', args=[request.pk, 'completed']),
        )
        self.assertRedirects(response, reverse('incoming_requests'))
        request.refresh_from_db()
        self.assertEqual(request.status, 'completed')
        self.assertIsNotNone(request.completed_at)

    def test_rejection_is_recorded_and_shown_in_both_request_views(self):
        request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
            pickup_time=self.pickup_start + timedelta(hours=2),
        )
        self.client.force_login(self.donor)
        response = self.client.post(
            reverse('update_request_status', args=[request.pk, 'rejected']),
        )

        self.assertRedirects(response, reverse('incoming_requests'))
        request.refresh_from_db()
        self.assertEqual(request.status, 'rejected')
        self.assertIsNotNone(request.rejected_at)
        self.assertContains(
            self.client.get(reverse('incoming_requests')),
            'Request declined',
        )

        self.client.force_login(self.receiver)
        self.assertContains(
            self.client.get(reverse('my_requests')),
            'Request declined',
        )

    def test_legacy_accepted_request_renders_without_timestamp(self):
        request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
            status='accepted',
            pickup_time=self.pickup_start + timedelta(hours=2),
        )

        response = self.client.get(reverse('my_requests'))

        self.assertContains(response, 'Accepted (date unavailable)')
        self.assertContains(response, 'Awaiting pickup')
        self.assertEqual(request.accepted_at, None)

    def test_receiver_cannot_choose_time_outside_donor_window(self):
        outside_window = self.pickup_end + timedelta(hours=1)
        response = self.client.post(
            reverse('create_request', args=[self.donation.pk]),
            {'pickup_time': self.pickup_time_input(outside_window)},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Choose a time within the donor&#x27;s pickup availability.")
        self.assertFalse(DonationRequest.objects.exists())

    def test_get_request_page_does_not_create_request(self):
        response = self.client.get(reverse('create_request', args=[self.donation.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Preferred pickup time')
        self.assertFalse(DonationRequest.objects.exists())

    def test_get_status_action_does_not_accept_request(self):
        request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
            pickup_time=self.pickup_start + timedelta(hours=2),
        )
        self.client.force_login(self.donor)

        response = self.client.get(
            reverse('update_request_status', args=[request.pk, 'accepted']),
        )

        self.assertRedirects(response, reverse('incoming_requests'))
        request.refresh_from_db()
        self.assertEqual(request.status, 'pending')

    def test_receiver_can_request_on_behalf_of_workspace_and_team_can_see_it(self):
        teammate = User.objects.create_user(
            username='receiver-teammate',
            password='test-password',
            role='receiver',
        )
        organization = Organization.objects.create(
            name='Community Shelter',
            role='receiver',
            created_by=self.receiver,
        )
        OrganizationMembership.objects.create(
            organization=organization,
            user=self.receiver,
            role=OrganizationMembership.ROLE_OWNER,
        )
        OrganizationMembership.objects.create(
            organization=organization,
            user=teammate,
            role=OrganizationMembership.ROLE_MEMBER,
        )
        pickup_time = self.pickup_start + timedelta(hours=2)

        response = self.client.post(
            reverse('create_request', args=[self.donation.pk]),
            {
                'receiver_organization': organization.pk,
                'pickup_time': self.pickup_time_input(pickup_time),
            },
        )

        self.assertRedirects(response, reverse('my_requests'))
        request = DonationRequest.objects.get(donation=self.donation)
        self.assertEqual(request.receiver_organization, organization)

        self.client.force_login(teammate)
        response = self.client.get(reverse('my_requests'))
        self.assertContains(response, 'Fresh produce')
        self.assertContains(response, 'Community Shelter')
        self.assertContains(
            response,
            reverse('receiver_request_detail', args=[request.pk]),
        )

        response = self.client.get(
            reverse('receiver_request_detail', args=[request.pk]),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Food safety &amp; handling')
        self.assertContains(response, 'Proposed pickup time')

    def test_receiver_can_view_pending_and_completed_request_details(self):
        self.donation.description = 'Fresh vegetables from the community garden.'
        self.donation.allergen_info = 'Contains no declared allergens.'
        self.donation.storage_instructions = 'Keep refrigerated.'
        self.donation.packaging_info = 'Packed in reusable boxes.'
        self.donation.save(update_fields=[
            'description',
            'allergen_info',
            'storage_instructions',
            'packaging_info',
        ])
        pending_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
            pickup_time=self.pickup_start + timedelta(hours=2),
        )

        listing = self.client.get(reverse('my_requests'))
        self.assertContains(
            listing,
            reverse('receiver_request_detail', args=[pending_request.pk]),
        )
        detail = self.client.get(
            reverse('receiver_request_detail', args=[pending_request.pk]),
        )
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, 'Fresh vegetables from the community garden.')
        self.assertContains(detail, 'Contains no declared allergens.')
        self.assertContains(detail, 'Keep refrigerated.')
        self.assertContains(detail, 'Packed in reusable boxes.')
        self.assertContains(detail, 'Awaiting donor response')

        completed_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
            status='completed',
            completed_at=timezone.now(),
        )
        self.client.post(reverse('confirm_receipt', args=[completed_request.pk]))
        detail = self.client.get(
            reverse('receiver_request_detail', args=[completed_request.pk]),
        )
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, 'Donor marked complete')
        self.assertContains(detail, 'Download donation receipt')

    def test_request_details_are_limited_to_receivers_and_their_workspaces(self):
        donation_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
        )
        detail_url = reverse('receiver_request_detail', args=[donation_request.pk])
        outsider = User.objects.create_user(
            username='request-detail-outsider',
            password='test-password',
            role='receiver',
        )
        self.client.force_login(outsider)
        self.assertEqual(self.client.get(detail_url).status_code, 404)

        self.client.force_login(self.donor)
        response = self.client.get(detail_url)
        self.assertRedirects(response, reverse('my_requests'))

        receiver_teammate = User.objects.create_user(
            username='request-detail-teammate',
            password='test-password',
            role='receiver',
        )
        organization = Organization.objects.create(
            name='Request detail workspace',
            role='receiver',
            created_by=self.receiver,
        )
        OrganizationMembership.objects.create(
            organization=organization,
            user=self.receiver,
            role=OrganizationMembership.ROLE_OWNER,
        )
        OrganizationMembership.objects.create(
            organization=organization,
            user=receiver_teammate,
            role=OrganizationMembership.ROLE_MEMBER,
        )
        donation_request.receiver_organization = organization
        donation_request.save(update_fields=['receiver_organization'])

        self.client.force_login(receiver_teammate)
        self.assertEqual(self.client.get(detail_url).status_code, 200)

    def test_receiver_cannot_submit_request_for_donor_workspace(self):
        organization = Organization.objects.create(
            name='Donor-only kitchen',
            role='donor',
            created_by=self.donor,
        )
        OrganizationMembership.objects.create(
            organization=organization,
            user=self.donor,
            role=OrganizationMembership.ROLE_OWNER,
        )
        pickup_time = self.pickup_start + timedelta(hours=2)

        response = self.client.post(
            reverse('create_request', args=[self.donation.pk]),
            {
                'receiver_organization': organization.pk,
                'pickup_time': self.pickup_time_input(pickup_time),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(DonationRequest.objects.exists())

    def test_receiver_confirmation_creates_a_downloadable_pdf_receipt(self):
        donation_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
            pickup_time=self.pickup_start + timedelta(hours=2),
            status='completed',
            completed_at=timezone.now(),
        )

        response = self.client.post(
            reverse('confirm_receipt', args=[donation_request.pk]),
        )

        self.assertRedirects(response, reverse('my_requests'))
        receipt = DonationReceipt.objects.get(donation_request=donation_request)
        self.assertEqual(receipt.donation_name, 'Fresh produce')
        self.assertEqual(receipt.quantity, '5 kg')
        self.assertEqual(receipt.donor_name, self.donor.username)
        self.assertEqual(receipt.receiver_name, self.receiver.username)
        self.assertEqual(receipt.pickup_location, 'Community center')
        self.assertEqual(receipt.pickup_time, donation_request.pickup_time)
        self.assertTrue(Notification.objects.filter(
            user=self.donor,
            message__contains='Receipt confirmed',
        ).exists())

        download = self.client.get(
            reverse('donation_receipt', args=[donation_request.pk]),
        )
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download['Content-Type'], 'application/pdf')
        self.assertIn(b'%PDF-', download.content[:10])
        self.assertIn('attachment;', download['Content-Disposition'])
        self.assertIn('private, no-store', download['Cache-Control'])

    def test_receipt_requires_completed_status_and_receiver_post(self):
        donation_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
            pickup_time=self.pickup_start + timedelta(hours=2),
            status='accepted',
        )

        response = self.client.post(
            reverse('confirm_receipt', args=[donation_request.pk]),
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(DonationReceipt.objects.exists())

        donation_request.status = 'completed'
        donation_request.save(update_fields=['status'])
        response = self.client.get(
            reverse('confirm_receipt', args=[donation_request.pk]),
        )
        self.assertRedirects(response, reverse('my_requests'))
        self.assertFalse(DonationReceipt.objects.exists())

        self.client.force_login(self.donor)
        response = self.client.post(
            reverse('confirm_receipt', args=[donation_request.pk]),
        )
        self.assertRedirects(response, reverse('my_requests'))
        self.assertFalse(DonationReceipt.objects.exists())

    def test_receipt_confirmation_is_idempotent_and_pdf_uses_snapshot(self):
        donation_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
            status='completed',
            completed_at=timezone.now(),
        )
        url = reverse('confirm_receipt', args=[donation_request.pk])
        self.client.post(url)
        original_receipt = DonationReceipt.objects.get(donation_request=donation_request)
        original_number = original_receipt.receipt_number

        self.donation.food_name = 'Changed after handover'
        self.donation.save(update_fields=['food_name'])
        response = self.client.post(url)

        self.assertRedirects(response, reverse('my_requests'))
        self.assertEqual(DonationReceipt.objects.filter(donation_request=donation_request).count(), 1)
        original_receipt.refresh_from_db()
        self.assertEqual(original_receipt.receipt_number, original_number)
        self.assertEqual(original_receipt.donation_name, 'Fresh produce')
        self.assertEqual(
            Notification.objects.filter(user=self.donor, message__contains='Receipt confirmed').count(),
            1,
        )

    def test_only_donation_participants_can_download_receipt(self):
        donation_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
            status='completed',
            completed_at=timezone.now(),
        )
        self.client.post(reverse('confirm_receipt', args=[donation_request.pk]))
        outsider = User.objects.create_user(
            username='receipt-outsider',
            password='test-password',
            role='receiver',
        )
        self.client.force_login(outsider)

        response = self.client.get(
            reverse('donation_receipt', args=[donation_request.pk]),
        )

        self.assertEqual(response.status_code, 404)

    def test_participating_workspace_members_can_download_receipt(self):
        donor_teammate = User.objects.create_user(
            username='donor-receipt-member',
            password='test-password',
            role='donor',
        )
        receiver_teammate = User.objects.create_user(
            username='receiver-receipt-member',
            password='test-password',
            role='receiver',
        )
        donor_organization = Organization.objects.create(
            name='Donor receipt team',
            role='donor',
            created_by=self.donor,
        )
        receiver_organization = Organization.objects.create(
            name='Receiver receipt team',
            role='receiver',
            created_by=self.receiver,
        )
        for organization, owner, member in (
            (donor_organization, self.donor, donor_teammate),
            (receiver_organization, self.receiver, receiver_teammate),
        ):
            OrganizationMembership.objects.create(
                organization=organization,
                user=owner,
                role=OrganizationMembership.ROLE_OWNER,
            )
            OrganizationMembership.objects.create(
                organization=organization,
                user=member,
                role=OrganizationMembership.ROLE_MEMBER,
            )

        self.donation.organization = donor_organization
        self.donation.save(update_fields=['organization'])
        donation_request = DonationRequest.objects.create(
            donation=self.donation,
            receiver=self.receiver,
            receiver_organization=receiver_organization,
            status='completed',
            completed_at=timezone.now(),
        )
        self.client.post(reverse('confirm_receipt', args=[donation_request.pk]))
        receipt_url = reverse('donation_receipt', args=[donation_request.pk])

        self.client.force_login(donor_teammate)
        self.assertEqual(self.client.get(receipt_url).status_code, 200)

        self.client.force_login(receiver_teammate)
        self.assertEqual(self.client.get(receipt_url).status_code, 200)
