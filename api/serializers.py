
from rest_framework import serializers

from .models import (
    JunctionRecord,
    TelemetryEvent,
    ControllerCommand,
    AuditLog,
)


class JunctionSerializer(serializers.ModelSerializer):
    class Meta:
        model = JunctionRecord
        fields = "__all__"
        read_only_fields = ("created_at", "updated_at")


class TelemetryEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = TelemetryEvent
        fields = "__all__"
        read_only_fields = (
            "received_at",
            "processed",
        )

    def validate_event_id(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "event_id cannot be empty."
            )

        return value

    def validate_vehicle_id(self, value):
        value = value.strip()

        if not value:
            raise serializers.ValidationError(
                "vehicle_id cannot be empty."
            )

        return value

    def validate_sequence_no(self, value):
        if value <= 0:
            raise serializers.ValidationError(
                "sequence_no must be greater than zero."
            )

        return value

    def validate(self, attrs):
        junction = attrs.get("junction")
        vehicle_id = attrs.get("vehicle_id")
        sequence_no = attrs.get("sequence_no")

        if junction and vehicle_id and sequence_no is not None:
            duplicate_sequence = TelemetryEvent.objects.filter(
                junction=junction,
                vehicle_id=vehicle_id,
                sequence_no=sequence_no,
            )

            if self.instance:
                duplicate_sequence = duplicate_sequence.exclude(
                    pk=self.instance.pk
                )

            if duplicate_sequence.exists():
                raise serializers.ValidationError({
                    "sequence_no": (
                        "This sequence number has already been "
                        "used by this vehicle at this junction."
                    )
                })

        return attrs


class ControllerCommandSerializer(serializers.ModelSerializer):
    class Meta:
        model = ControllerCommand
        fields = "__all__"
        read_only_fields = (
            "command_id",
            "status",
            "issued_at",
            "acknowledged_at",
            "error_message",
        )


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = "__all__"
        read_only_fields = (
            "id",
            "junction",
            "action",
            "actor",
            "details",
            "created_at",
        )