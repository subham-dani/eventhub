from datetime import date

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Event, Reservation


class EventHubApiTests(APITestCase):
    def setUp(self):
        self.event = Event.objects.create(
            title="PyCon",
            venue="Convention Centre",
            date=date(2027, 9, 20),
            total_seats=3,
            available_seats=3,
            status="upcoming",
        )

    def reservation_payload(self, seats=2):
        return {
            "event": self.event.pk,
            "attendee_name": "Priya Sharma",
            "attendee_email": "priya@example.com",
            "seats_reserved": seats,
        }

    def test_create_reservation_deducts_seats(self):
        response = self.client.post(
            reverse("reservation-list"),
            self.reservation_payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.event.refresh_from_db()
        self.assertEqual(self.event.available_seats, 1)
        self.assertEqual(response.data["status"], "confirmed")

        event_response = self.client.get(
            reverse("event-detail", kwargs={"pk": self.event.pk})
        )
        self.assertEqual(event_response.data["reservations_count"], 1)

    def test_overbooking_is_rejected_without_changing_inventory(self):
        self.client.post(
            reverse("reservation-list"),
            self.reservation_payload(seats=2),
            format="json",
        )
        response = self.client.post(
            reverse("reservation-list"),
            self.reservation_payload(seats=2),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.event.refresh_from_db()
        self.assertEqual(self.event.available_seats, 1)
        self.assertEqual(Reservation.objects.filter(status="confirmed").count(), 1)

    def test_cancel_restores_seats_and_is_not_repeatable(self):
        create_response = self.client.post(
            reverse("reservation-list"),
            self.reservation_payload(),
            format="json",
        )
        cancel_url = reverse(
            "reservation-cancel", kwargs={"pk": create_response.data["id"]}
        )

        response = self.client.post(cancel_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "cancelled")
        self.event.refresh_from_db()
        self.assertEqual(self.event.available_seats, 3)
        event_response = self.client.get(
            reverse("event-detail", kwargs={"pk": self.event.pk})
        )
        self.assertEqual(event_response.data["reservations_count"], 0)

        response = self.client.post(cancel_url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.event.refresh_from_db()
        self.assertEqual(self.event.available_seats, 3)

    def test_filters_events_by_status_and_venue(self):
        Event.objects.create(
            title="Other",
            venue="Town Hall",
            date=date(2027, 10, 1),
            total_seats=4,
            available_seats=4,
            status="completed",
        )

        response = self.client.get(
            reverse("event-list"),
            {"status": "upcoming", "venue": "convention"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([item["id"] for item in response.data], [self.event.pk])

    def test_filters_reservations_by_event_id(self):
        reservation = Reservation.objects.create(
            event=self.event,
            attendee_name="Priya",
            attendee_email="priya@example.com",
            seats_reserved=1,
        )

        response = self.client.get(
            reverse("reservation-list"), {"event_id": self.event.pk}
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([item["id"] for item in response.data], [reservation.pk])

    def test_event_rejects_available_seats_above_total(self):
        response = self.client.post(
            reverse("event-list"),
            {
                "title": "Overflow",
                "venue": "Hall",
                "date": "2027-10-01",
                "total_seats": 2,
                "available_seats": 3,
                "status": "upcoming",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("available_seats cannot exceed total_seats.", str(response.data))

    def test_reservation_rejects_zero_seats(self):
        response = self.client.post(
            reverse("reservation-list"),
            self.reservation_payload(seats=0),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Reservation.objects.count(), 0)
