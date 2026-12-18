from django.db import transaction
from django.db.models import F
from rest_framework import serializers

from .models import Event, Reservation


class EventSerializer(serializers.ModelSerializer):
    reservations_count = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = [
            "id",
            "title",
            "venue",
            "date",
            "total_seats",
            "available_seats",
            "status",
            "created_at",
            "reservations_count",
        ]
        read_only_fields = ["created_at", "reservations_count"]

    def get_reservations_count(self, obj):
        return obj.reservations.filter(status="confirmed").count()

    def validate(self, data):
        total_seats = data.get(
            "total_seats",
            self.instance.total_seats if self.instance is not None else 0,
        )
        available_seats = data.get(
            "available_seats",
            self.instance.available_seats if self.instance is not None else 0,
        )
        if available_seats > total_seats:
            raise serializers.ValidationError(
                "available_seats cannot exceed total_seats."
            )
        return data


class ReservationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reservation
        fields = [
            "id",
            "event",
            "attendee_name",
            "attendee_email",
            "seats_reserved",
            "status",
            "created_at",
        ]
        read_only_fields = ["status", "created_at"]

    def validate_seats_reserved(self, value):
        if value < 1:
            raise serializers.ValidationError("Must reserve at least 1 seat.")
        return value

    def validate(self, data):
        event = data.get("event")
        if event is None and self.instance is not None:
            event = self.instance.event

        if event is not None and event.status not in ("upcoming", "ongoing"):
            raise serializers.ValidationError(
                f"Cannot reserve seats for a {event.status} event."
            )

        # Existing reservations do not consume additional seats on update.
        if self.instance is not None:
            if "event" in data and data["event"] != self.instance.event:
                raise serializers.ValidationError(
                    {"event": "A reservation cannot be moved to another event."}
                )
            if "seats_reserved" in data and (
                data["seats_reserved"] != self.instance.seats_reserved
            ):
                raise serializers.ValidationError(
                    {
                        "seats_reserved": (
                            "Seat counts cannot be changed after reservation."
                        )
                    }
                )
            return data

        if event is not None and data.get("seats_reserved", 0) > event.available_seats:
            raise serializers.ValidationError(
                f"Only {event.available_seats} seat(s) available."
            )
        return data

    def create(self, validated_data):
        event = validated_data["event"]
        seats = validated_data["seats_reserved"]

        with transaction.atomic():
            updated = Event.objects.filter(
                pk=event.pk,
                status__in=("upcoming", "ongoing"),
                available_seats__gte=seats,
            ).update(available_seats=F("available_seats") - seats)
            if not updated:
                event.refresh_from_db()
                if event.status not in ("upcoming", "ongoing"):
                    raise serializers.ValidationError(
                        f"Cannot reserve seats for a {event.status} event."
                    )
                raise serializers.ValidationError(
                    f"Only {event.available_seats} seat(s) available."
                )
            return Reservation.objects.create(**validated_data)

    def update(self, instance, validated_data):
        if instance.status == "cancelled":
            raise serializers.ValidationError(
                "Cancelled reservations cannot be updated."
            )
        if "event" in validated_data and validated_data["event"] != instance.event:
            raise serializers.ValidationError(
                {"event": "A reservation cannot be moved to another event."}
            )
        if (
            "seats_reserved" in validated_data
            and validated_data["seats_reserved"] != instance.seats_reserved
        ):
            raise serializers.ValidationError(
                {"seats_reserved": "Seat counts cannot be changed after reservation."}
            )
        return super().update(instance, validated_data)
