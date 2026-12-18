from django.db import transaction
from django.db.models import F
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Event, Reservation
from .serializers import EventSerializer, ReservationSerializer


class EventViewSet(viewsets.ModelViewSet):
    serializer_class = EventSerializer

    def get_queryset(self):
        queryset = Event.objects.all()
        status_param = self.request.query_params.get("status")
        venue_param = self.request.query_params.get("venue")
        if status_param:
            queryset = queryset.filter(status=status_param)
        if venue_param:
            queryset = queryset.filter(venue__icontains=venue_param)
        return queryset


class ReservationViewSet(viewsets.ModelViewSet):
    serializer_class = ReservationSerializer

    def get_queryset(self):
        queryset = Reservation.objects.select_related("event").all()
        event_id = self.request.query_params.get("event_id")
        if event_id:
            queryset = queryset.filter(event_id=event_id)
        return queryset

    def destroy(self, request, *args, **kwargs):
        reservation = self.get_object()
        if reservation.status == "confirmed":
            return Response(
                {"error": "Cancel the reservation before deleting it."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        with transaction.atomic():
            reservation = self.get_object()
            updated = Reservation.objects.filter(
                pk=reservation.pk, status="confirmed"
            ).update(status="cancelled")
            if not updated:
                return Response(
                    {"error": "Already cancelled."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            Event.objects.filter(pk=reservation.event_id).update(
                available_seats=F("available_seats") + reservation.seats_reserved
            )
            reservation.refresh_from_db()
        return Response(self.get_serializer(reservation).data)
