
from django.db import models


class JunctionRecord(models.Model):

    class Mode(models.TextChoices):
        AUTOMATIC = "AUTOMATIC", "Automatic"
        MANUAL = "MANUAL", "Manual"
        FAIL_SAFE = "FAIL_SAFE", "Fail Safe"

    junction_id = models.CharField(
        max_length=100,
        unique=True
    )

    name = models.CharField(max_length=150)

    mode = models.CharField(
        max_length=20,
        choices=Mode.choices,
        default=Mode.AUTOMATIC
    )

    controller_online = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.junction_id


class TelemetryEvent(models.Model):

    class EventType(models.TextChoices):
        VEHICLE_ARRIVED = "VEHICLE_ARRIVED", "Vehicle Arrived"
        VEHICLE_CLEARED = "VEHICLE_CLEARED", "Vehicle Cleared"

    class VehicleType(models.TextChoices):
        EMERGENCY = "EMERGENCY", "Emergency"
        TRUCK = "TRUCK", "Truck"
        FORKLIFT = "FORKLIFT", "Forklift"
        NORMAL = "NORMAL", "Normal"

    class Direction(models.TextChoices):
        NORTH = "NORTH", "North"
        SOUTH = "SOUTH", "South"
        EAST = "EAST", "East"
        WEST = "WEST", "West"

    junction = models.ForeignKey(
        JunctionRecord,
        on_delete=models.CASCADE,
        related_name="telemetry_events"
    )

    event_id = models.CharField(
        max_length=100,
        unique=True
    )

    vehicle_id = models.CharField(max_length=100)
    
    sequence_no = models.PositiveBigIntegerField(default=1)

    event_type = models.CharField(
        max_length=30,
        choices=EventType.choices
    )

    vehicle_type = models.CharField(
        max_length=20,
        choices=VehicleType.choices
    )

    direction = models.CharField(
        max_length=10,
        choices=Direction.choices
    )

    occurred_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)

    processed = models.BooleanField(default=False)

    payload = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["occurred_at"]

    def __str__(self):
        return f"{self.event_id} - {self.vehicle_id}"


class ControllerCommand(models.Model):

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACK = "ACK", "Acknowledged"
        NACK = "NACK", "Rejected"
        FAILED = "FAILED", "Failed"

    junction = models.ForeignKey(
        JunctionRecord,
        on_delete=models.CASCADE,
        related_name="commands"
    )

    command_id = models.CharField(
        max_length=100,
        unique=True
    )

    direction = models.CharField(max_length=10)

    desired_state = models.CharField(max_length=20)

    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING
    )

    issued_at = models.DateTimeField(auto_now_add=True)
    acknowledged_at = models.DateTimeField(
        null=True,
        blank=True
    )

    error_message = models.TextField(blank=True)

    def __str__(self):
        return self.command_id


class AuditLog(models.Model):

    junction = models.ForeignKey(
        JunctionRecord,
        on_delete=models.CASCADE,
        related_name="audit_logs"
    )

    action = models.CharField(max_length=100)

    actor = models.CharField(max_length=100, default="SYSTEM")

    details = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.action
