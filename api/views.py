
from uuid import uuid4

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from rest_framework import viewsets, generics, status, serializers
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from drf_spectacular.utils import extend_schema, inline_serializer

from .models import (
    JunctionRecord,
    TelemetryEvent,
    ControllerCommand,
    AuditLog,
)
from .serializers import (
    JunctionSerializer,
    TelemetryEventSerializer,
    ControllerCommandSerializer,
    AuditLogSerializer,
)

from domain.entities.junction import Junction
from domain.enums.traffic_enums import (
    JunctionMode,
    Direction,
    SignalState,
    VehicleType,
)
from domain.services.manual_control import ManualControl
from domain.controllers.controller_adapter import ControllerAdapter
from domain.scheduling.phase_scheduler import PhaseScheduler


# These registries are in-memory simulations.
# Their state is lost when the Django process restarts.
CONTROLLER_ADAPTERS = {}
MANUAL_CONTROLLERS = {}
PHASE_SCHEDULERS = {}


def get_controller_adapter(junction):
    adapter = CONTROLLER_ADAPTERS.get(junction.pk)

    if adapter is None:
        adapter = ControllerAdapter(online=junction.controller_online)
        CONTROLLER_ADAPTERS[junction.pk] = adapter

    adapter.set_online(junction.controller_online)
    return adapter


def get_manual_controller(junction):
    controller = MANUAL_CONTROLLERS.get(junction.pk)

    if controller is None:
        domain_junction = Junction(
            junction_id=junction.junction_id,
            mode=JunctionMode(junction.mode),
        )
        controller = ManualControl(domain_junction)
        MANUAL_CONTROLLERS[junction.pk] = controller

    controller.junction.mode = JunctionMode(junction.mode)
    return controller


def get_phase_scheduler(junction):
    """Return one in-memory phase scheduler for each junction."""
    scheduler = PHASE_SCHEDULERS.get(junction.pk)

    if scheduler is None:
        domain_junction = Junction(
            junction_id=junction.junction_id,
            mode=JunctionMode(junction.mode),
        )
        scheduler = PhaseScheduler(domain_junction)
        PHASE_SCHEDULERS[junction.pk] = scheduler

    scheduler.junction.mode = JunctionMode(junction.mode)
    return scheduler


def activate_fail_safe(junction, reason):
    if junction.mode != JunctionRecord.Mode.FAIL_SAFE:
        junction.mode = JunctionRecord.Mode.FAIL_SAFE
        junction.save(update_fields=["mode", "updated_at"])

    # Prevent the in-memory scheduler from advancing.
    scheduler = PHASE_SCHEDULERS.get(junction.pk)
    if scheduler is not None:
        scheduler.junction.mode = JunctionMode.FAIL_SAFE

    AuditLog.objects.create(
        junction=junction,
        action="JUNCTION_FAIL_SAFE_ACTIVATED",
        actor="SYSTEM",
        details={"reason": reason},
    )


def actor_name(request, default="API"):
    if request.user.is_authenticated:
        return request.user.username
    return default


def scheduler_signal_snapshot(scheduler):
    return {
        direction.value: scheduler.junction.get_signal(direction).value
        for direction in Direction
    }


def process_telemetry_for_scheduler(event_id):
    """
    Apply accepted telemetry to the in-memory scheduler.
    """
    event = TelemetryEvent.objects.select_related("junction").filter(
        event_id=event_id
    ).first()

    if event is None:
        return

    junction = event.junction
    scheduler = get_phase_scheduler(junction)

    if junction.mode == JunctionRecord.Mode.FAIL_SAFE:
        return

    scheduler.junction.mode = JunctionMode(junction.mode)
    direction = Direction(event.direction)

    if event.event_type == TelemetryEvent.EventType.VEHICLE_ARRIVED:

        if event.vehicle_type == TelemetryEvent.VehicleType.EMERGENCY:
            scheduler.request_emergency(
                vehicle_id=event.vehicle_id,
                direction=direction,
                now=event.occurred_at.timestamp(),
            )

            action_name = (
                "EMERGENCY_DEFERRED_DURING_MANUAL"
                if junction.mode == JunctionRecord.Mode.MANUAL
                else "EMERGENCY_QUEUED_FOR_PREEMPTION"
            )

            AuditLog.objects.create(
                junction=junction,
                action=action_name,
                actor="TELEMETRY_API",
                details={
                    "event_id": event.event_id,
                    "vehicle_id": event.vehicle_id,
                    "direction": direction.value,
                },
            )

        else:
            scheduler.add_vehicle(
                vehicle_id=event.vehicle_id,
                vehicle_type=VehicleType(event.vehicle_type),
                direction=direction,
                now=event.occurred_at.timestamp(),
                sequence_no=event.sequence_no,
            )

    elif event.event_type == TelemetryEvent.EventType.VEHICLE_CLEARED:

        removed_vehicle = scheduler.vehicle_queue.remove_vehicle(
            direction=direction,
            vehicle_id=event.vehicle_id,
        )

        AuditLog.objects.create(
            junction=junction,
            action=(
                "VEHICLE_REMOVED_FROM_QUEUE"
                if removed_vehicle
                else "VEHICLE_CLEAR_NOT_FOUND"
            ),
            actor="TELEMETRY_API",
            details={
                "event_id": event.event_id,
                "vehicle_id": event.vehicle_id,
                "direction": direction.value,
                "removed": removed_vehicle is not None,
            },
        )

class JunctionViewSet(viewsets.ModelViewSet):
    queryset = JunctionRecord.objects.all().order_by("id")
    serializer_class = JunctionSerializer

    @extend_schema(
        request=inline_serializer(
            name="ChangeJunctionModeRequest",
            fields={
                "mode": serializers.ChoiceField(
                    choices=[
                        ("AUTOMATIC", "AUTOMATIC"),
                        ("MANUAL", "MANUAL"),
                        ("FAIL_SAFE", "FAIL_SAFE"),
                    ]
                )
            },
        ),
    )
    @action(detail=True, methods=["post"], url_path="change-mode")
    def change_mode(self, request, pk=None):
        requested_mode = request.data.get("mode")

        if not requested_mode:
            raise ValidationError({"mode": "This field is required."})

        try:
            target_mode = JunctionMode(requested_mode)
        except ValueError:
            raise ValidationError({
                "mode": "Choose AUTOMATIC, MANUAL or FAIL_SAFE."
            })

        with transaction.atomic():
            record = get_object_or_404(
                JunctionRecord.objects.select_for_update(),
                pk=pk,
            )

            current_mode = JunctionMode(record.mode)

            if current_mode == target_mode:
                return Response({
                    "message": "Junction is already in the requested mode.",
                    "mode": record.mode,
                    "changed": False,
                })

            domain_junction = Junction(
                junction_id=record.junction_id,
                mode=current_mode,
            )

            try:
                if target_mode == JunctionMode.MANUAL:
                    ManualControl.enable_manual_mode(domain_junction)
                elif target_mode == JunctionMode.AUTOMATIC:
                    ManualControl.enable_automatic_mode(domain_junction)
                elif target_mode == JunctionMode.FAIL_SAFE:
                    ManualControl.enable_fail_safe_mode(domain_junction)
            except RuntimeError as exc:
                raise ValidationError({"detail": str(exc)})

            old_mode = record.mode
            record.mode = domain_junction.mode.value
            record.save(update_fields=["mode", "updated_at"])

            # Keep existing in-memory components aligned with DB mode.
            if record.pk in PHASE_SCHEDULERS:
                PHASE_SCHEDULERS[record.pk].junction.mode = target_mode

            if record.pk in MANUAL_CONTROLLERS:
                MANUAL_CONTROLLERS[record.pk].junction.mode = target_mode

            AuditLog.objects.create(
                junction=record,
                action="JUNCTION_MODE_CHANGED",
                actor=actor_name(request),
                details={
                    "previous_mode": old_mode,
                    "new_mode": record.mode,
                },
            )

        return Response({
            "message": "Junction mode changed successfully.",
            "junction_id": record.junction_id,
            "previous_mode": old_mode,
            "current_mode": record.mode,
            "changed": True,
        })

    @action(detail=True, methods=["get"], url_path="controller-state")
    def controller_state(self, request, pk=None):
        junction = get_object_or_404(JunctionRecord, pk=pk)
        adapter = get_controller_adapter(junction)
        controller_states = adapter.get_all_states()

        synchronized = all(
            state["synchronized"]
            for state in controller_states.values()
        )

        return Response({
            "junction_id": junction.junction_id,
            "mode": junction.mode,
            "controller_online": junction.controller_online,
            "synchronized": synchronized,
            "directions": controller_states,
        })

    @action(detail=True, methods=["post"], url_path="recover")
    def recover(self, request, pk=None):
        with transaction.atomic():
            record = get_object_or_404(
                JunctionRecord.objects.select_for_update(),
                pk=pk,
            )

            if record.mode != JunctionRecord.Mode.FAIL_SAFE:
                raise ValidationError({
                    "detail": "Junction must be in FAIL_SAFE mode."
                })

            if not record.controller_online:
                raise ValidationError({
                    "detail": "Cannot recover while controller is offline."
                })

            adapter = get_controller_adapter(record)
            controller_states = adapter.get_all_states()

            unsafe_directions = [
                direction
                for direction, state in controller_states.items()
                if (
                    state["desired_state"] != SignalState.RED.value
                    or state["actual_state"] != SignalState.RED.value
                    or not state["synchronized"]
                )
            ]

            if unsafe_directions:
                raise ValidationError({
                    "detail": (
                        "Recovery rejected. All controller signals "
                        "must be synchronized and RED."
                    ),
                    "unsafe_directions": unsafe_directions,
                })

            domain_junction = Junction(
                junction_id=record.junction_id,
                mode=JunctionMode.FAIL_SAFE,
            )

            try:
                ManualControl.recover_from_fail_safe(domain_junction)
            except RuntimeError as exc:
                raise ValidationError({"detail": str(exc)})

            previous_mode = record.mode
            record.mode = domain_junction.mode.value
            record.save(update_fields=["mode", "updated_at"])

            AuditLog.objects.create(
                junction=record,
                action="JUNCTION_FAIL_SAFE_RECOVERED",
                actor=actor_name(request),
                details={
                    "previous_mode": previous_mode,
                    "new_mode": record.mode,
                    "controller_states": controller_states,
                },
            )

        return Response({
            "message": "Junction recovered successfully.",
            "junction_id": record.junction_id,
            "previous_mode": previous_mode,
            "current_mode": record.mode,
        })

    @extend_schema(
        request=inline_serializer(
            name="ManualGreenRequest",
            fields={
                "direction": serializers.ChoiceField(
                    choices=[(item.value, item.value) for item in Direction]
                ),
                "duration": serializers.FloatField(
                    required=False,
                    min_value=0.1,
                    default=60.0,
                ),
            },
        ),
    )
    @action(detail=True, methods=["post"], url_path="manual-green")
    def manual_green(self, request, pk=None):
        direction_value = request.data.get("direction")
        duration_value = request.data.get("duration", 60.0)

        try:
            direction = Direction(direction_value)
        except (TypeError, ValueError):
            raise ValidationError({
                "direction": "Choose NORTH, SOUTH, EAST or WEST."
            })

        try:
            duration = float(duration_value)
        except (TypeError, ValueError):
            raise ValidationError({"duration": "Duration must be a number."})

        with transaction.atomic():
            record = get_object_or_404(
                JunctionRecord.objects.select_for_update(),
                pk=pk,
            )

            if record.mode != JunctionRecord.Mode.MANUAL:
                raise ValidationError({
                    "detail": "Junction must be in MANUAL mode."
                })

            if not record.controller_online:
                raise ValidationError({"detail": "Controller is offline."})

            adapter = get_controller_adapter(record)
            controller_states = adapter.get_all_states()

            unsafe_directions = [
                item
                for item, state in controller_states.items()
                if (
                    state["desired_state"] != SignalState.RED.value
                    or state["actual_state"] != SignalState.RED.value
                    or not state["synchronized"]
                )
            ]

            if unsafe_directions:
                raise ValidationError({
                    "detail": (
                        "All controller signals must be synchronized "
                        "and RED before manual control."
                    ),
                    "unsafe_directions": unsafe_directions,
                })

            manual_controller = get_manual_controller(record)

            try:
                manual_controller.request_manual_green(
                    direction=direction,
                    now=timezone.now().timestamp(),
                    duration=duration,
                )
            except (RuntimeError, ValueError) as exc:
                raise ValidationError({"detail": str(exc)})

            AuditLog.objects.create(
                junction=record,
                action="MANUAL_GREEN_REQUESTED",
                actor=actor_name(request),
                details={
                    "direction": direction.value,
                    "duration": duration,
                    "stage": manual_controller.current_stage,
                },
            )

        return Response({
            "message": (
                "Manual green request accepted. "
                "All-red clearance has started."
            ),
            "junction_id": record.junction_id,
            "direction": direction.value,
            "stage": manual_controller.current_stage,
            "clearance_seconds": 2,
            "note": (
                "This endpoint starts the domain simulation; "
                "it does not send a physical PLC command."
            ),
        }, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=["post"], url_path="manual-tick")
    def manual_tick(self, request, pk=None):
        with transaction.atomic():
            record = get_object_or_404(
                JunctionRecord.objects.select_for_update(),
                pk=pk,
            )

            if record.mode != JunctionRecord.Mode.MANUAL:
                raise ValidationError({
                    "detail": "Junction must be in MANUAL mode."
                })

            manual_controller = get_manual_controller(record)
            previous_stage = manual_controller.current_stage
            manual_controller.tick(timezone.now().timestamp())

            signals = {
                direction.value:
                    manual_controller.junction.get_signal(direction).value
                for direction in Direction
            }

            AuditLog.objects.create(
                junction=record,
                action="MANUAL_CONTROL_TICK",
                actor=actor_name(request),
                details={
                    "previous_stage": previous_stage,
                    "current_stage": manual_controller.current_stage,
                    "signals": signals,
                },
            )

        return Response({
            "junction_id": record.junction_id,
            "stage": manual_controller.current_stage,
            "signals": signals,
            "message": "Manual state machine advanced.",
            "note": (
                "This endpoint advances the domain simulation; "
                "it does not send a physical PLC command."
            ),
        })

    # --------------------------------------------------
    # Automatic scheduler API
    # --------------------------------------------------

    @action(detail=True, methods=["post"], url_path="scheduler-start")
    def scheduler_start(self, request, pk=None):
        with transaction.atomic():
            record = get_object_or_404(
                JunctionRecord.objects.select_for_update(),
                pk=pk,
            )

            if record.mode != JunctionRecord.Mode.AUTOMATIC:
                raise ValidationError({
                    "detail": "Scheduler can only start in AUTOMATIC mode."
                })

            if not record.controller_online:
                raise ValidationError({
                    "detail": "Cannot start scheduler while controller is offline."
                })

            adapter = get_controller_adapter(record)
            states = adapter.get_all_states()

            unsafe_directions = [
                direction
                for direction, state in states.items()
                if (
                    state["desired_state"] != SignalState.RED.value
                    or state["actual_state"] != SignalState.RED.value
                    or not state["synchronized"]
                )
            ]

            if unsafe_directions:
                raise ValidationError({
                    "detail": (
                        "All controller signals must be synchronized "
                        "and RED before scheduler startup."
                    ),
                    "unsafe_directions": unsafe_directions,
                })

            scheduler = get_phase_scheduler(record)

            try:
                scheduler.start(timezone.now().timestamp())
            except (RuntimeError, ValueError) as exc:
                raise ValidationError({"detail": str(exc)})

            signals = scheduler_signal_snapshot(scheduler)

            AuditLog.objects.create(
                junction=record,
                action="AUTOMATIC_SCHEDULER_STARTED",
                actor=actor_name(request),
                details={
                    "stage": scheduler.current_stage,
                    "signals": signals,
                },
            )

        return Response({
            "message": "Automatic scheduler started.",
            "junction_id": record.junction_id,
            "stage": scheduler.current_stage,
            "signals": signals,
            "note": (
                "Domain simulation only. A production deployment "
                "needs a background worker and PLC integration."
            ),
        }, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=["post"], url_path="scheduler-tick")
    def scheduler_tick(self, request, pk=None):
        with transaction.atomic():
            record = get_object_or_404(
                JunctionRecord.objects.select_for_update(),
                pk=pk,
            )

            if record.mode != JunctionRecord.Mode.AUTOMATIC:
                raise ValidationError({
                    "detail": "Scheduler can only advance in AUTOMATIC mode."
                })

            scheduler = get_phase_scheduler(record)

            if scheduler.current_stage == "STOPPED":
                raise ValidationError({
                    "detail": "Start the scheduler before calling scheduler-tick."
                })

            previous_stage = scheduler.current_stage
            previous_signals = scheduler_signal_snapshot(scheduler)

            scheduler.tick(timezone.now().timestamp())

            signals = scheduler_signal_snapshot(scheduler)

            AuditLog.objects.create(
                junction=record,
                action="AUTOMATIC_SCHEDULER_TICK",
                actor=actor_name(request),
                details={
                    "previous_stage": previous_stage,
                    "current_stage": scheduler.current_stage,
                    "previous_signals": previous_signals,
                    "signals": signals,
                    "pending_emergencies": len(scheduler.emergency_queue),
                },
            )

        return Response({
            "junction_id": record.junction_id,
            "stage": scheduler.current_stage,
            "signals": signals,
            "pending_emergencies": len(scheduler.emergency_queue),
            "active_emergency": (
                scheduler.active_emergency.vehicle_id
                if scheduler.active_emergency is not None
                else None
            ),
            "message": "Automatic scheduler advanced.",
            "note": (
                "This endpoint advances the domain simulation; "
                "it does not send a physical PLC command."
            ),
        })


class TelemetryEventCreateView(generics.ListCreateAPIView):
    queryset = TelemetryEvent.objects.all().order_by("-received_at")
    serializer_class = TelemetryEventSerializer

    def create(self, request, *args, **kwargs):
        event_id = request.data.get("event_id")

        if event_id:
            existing_event = TelemetryEvent.objects.filter(
                event_id=event_id
            ).first()

            if existing_event:
                return Response({
                    "message": "Duplicate event ignored.",
                    "duplicate": True,
                    "event": self.get_serializer(existing_event).data,
                }, status=status.HTTP_200_OK)

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        junction_id = serializer.validated_data["junction"].pk
        vehicle_id = serializer.validated_data["vehicle_id"]
        sequence_no = serializer.validated_data["sequence_no"]

        try:
            with transaction.atomic():
                junction = get_object_or_404(
                    JunctionRecord.objects.select_for_update(),
                    pk=junction_id,
                )

                latest_event = (
                    TelemetryEvent.objects.filter(
                        junction=junction,
                        vehicle_id=vehicle_id,
                    )
                    .order_by("-sequence_no")
                    .first()
                )

                if (
                    latest_event
                    and sequence_no <= latest_event.sequence_no
                ):
                    return Response({
                        "detail": (
                            "Out-of-order telemetry event. sequence_no "
                            "must be greater than the last accepted value."
                        ),
                        "last_sequence_no": latest_event.sequence_no,
                        "received_sequence_no": sequence_no,
                    }, status=status.HTTP_409_CONFLICT)

                event = serializer.save()

                AuditLog.objects.create(
                    junction=junction,
                    action="TELEMETRY_EVENT_RECEIVED",
                    actor=actor_name(request, "TELEMETRY_API"),
                    details={
                        "event_id": event.event_id,
                        "vehicle_id": event.vehicle_id,
                        "sequence_no": event.sequence_no,
                        "event_type": event.event_type,
                        "vehicle_type": event.vehicle_type,
                        "direction": event.direction,
                    },
                )

                # Only process the event after its DB transaction commits.
                transaction.on_commit(
                    lambda accepted_event_id=event.event_id:
                        process_telemetry_for_scheduler(accepted_event_id)
                )

        except IntegrityError:
            existing_event = TelemetryEvent.objects.filter(
                event_id=event_id
            ).first()

            if existing_event:
                return Response({
                    "message": "Duplicate event ignored.",
                    "duplicate": True,
                    "event": self.get_serializer(existing_event).data,
                }, status=status.HTTP_200_OK)

            return Response({
                "detail": "Telemetry event conflicts with an existing record."
            }, status=status.HTTP_409_CONFLICT)

        return Response({
            "message": "Telemetry event accepted.",
            "duplicate": False,
            "event": self.get_serializer(event).data,
        }, status=status.HTTP_201_CREATED)


class ControllerCommandViewSet(viewsets.ModelViewSet):
    queryset = ControllerCommand.objects.all().order_by("-issued_at")
    serializer_class = ControllerCommandSerializer
    http_method_names = ["get", "post", "head", "options"]

    def create(self, request, *args, **kwargs):
        junction_id = request.data.get("junction")
        direction_value = request.data.get("direction")
        state_value = request.data.get("desired_state")

        if not all([junction_id, direction_value, state_value]):
            raise ValidationError({
                "detail": "junction, direction and desired_state are required."
            })

        try:
            direction = Direction(direction_value)
        except ValueError:
            raise ValidationError({"direction": "Invalid direction."})

        try:
            desired_state = SignalState(state_value)
        except ValueError:
            raise ValidationError({"desired_state": "Invalid signal state."})

        with transaction.atomic():
            junction = get_object_or_404(
                JunctionRecord.objects.select_for_update(),
                pk=junction_id,
            )

            command_id = str(uuid4())
            adapter = get_controller_adapter(junction)

            try:
                controller_response = adapter.send_command(
                    direction=direction,
                    desired_state=desired_state,
                    command_id=command_id,
                )
            except ValueError as exc:
                raise ValidationError({"detail": str(exc)})

            status_mapping = {
                "ACK": ControllerCommand.Status.ACK,
                "NACK": ControllerCommand.Status.NACK,
                "PENDING": ControllerCommand.Status.PENDING,
                "OFFLINE": ControllerCommand.Status.FAILED,
                "TIMEOUT": ControllerCommand.Status.FAILED,
            }

            db_status = status_mapping[controller_response.status]

            command = ControllerCommand.objects.create(
                junction=junction,
                command_id=command_id,
                direction=direction.value,
                desired_state=desired_state.value,
                status=db_status,
                acknowledged_at=controller_response.acknowledged_at,
                error_message=(
                    controller_response.message
                    if db_status in [
                        ControllerCommand.Status.NACK,
                        ControllerCommand.Status.FAILED,
                    ]
                    else ""
                ),
            )

            if controller_response.status in ["OFFLINE", "NACK", "TIMEOUT"]:
                activate_fail_safe(junction, controller_response.message)

            AuditLog.objects.create(
                junction=junction,
                action="CONTROLLER_COMMAND_CREATED",
                actor=actor_name(request),
                details={
                    "command_id": command.command_id,
                    "direction": direction.value,
                    "desired_state": desired_state.value,
                    "controller_status": controller_response.status,
                },
            )

        response_status = (
            status.HTTP_201_CREATED
            if db_status in [
                ControllerCommand.Status.ACK,
                ControllerCommand.Status.PENDING,
            ]
            else status.HTTP_503_SERVICE_UNAVAILABLE
        )

        return Response({
            "message": controller_response.message,
            "controller_status": controller_response.status,
            "command": self.get_serializer(command).data,
        }, status=response_status)

    @action(detail=True, methods=["post"], url_path="acknowledge")
    def acknowledge(self, request, pk=None):
        accepted = request.data.get("accepted")

        if not isinstance(accepted, bool):
            raise ValidationError({
                "accepted": "This field must be true or false."
            })

        with transaction.atomic():
            command = get_object_or_404(
                ControllerCommand.objects.select_for_update(),
                pk=pk,
            )

            if command.status != ControllerCommand.Status.PENDING:
                raise ValidationError({
                    "detail": "Only pending commands can be acknowledged."
                })

            junction = get_object_or_404(
                JunctionRecord.objects.select_for_update(),
                pk=command.junction_id,
            )

            adapter = get_controller_adapter(junction)

            try:
                controller_response = adapter.acknowledge(
                    command.command_id,
                    accepted=accepted,
                    message=request.data.get("message", ""),
                )
            except ValueError as exc:
                raise ValidationError({"detail": str(exc)})

            if controller_response.status == "OFFLINE":
                command.status = ControllerCommand.Status.FAILED
                command.error_message = controller_response.message
                activate_fail_safe(junction, controller_response.message)

            elif controller_response.status == "ACK":
                command.status = ControllerCommand.Status.ACK
                command.acknowledged_at = controller_response.acknowledged_at
                command.error_message = ""

            elif controller_response.status == "NACK":
                command.status = ControllerCommand.Status.NACK
                command.acknowledged_at = controller_response.acknowledged_at
                command.error_message = controller_response.message
                activate_fail_safe(junction, controller_response.message)

            command.save(update_fields=[
                "status",
                "acknowledged_at",
                "error_message",
            ])

            AuditLog.objects.create(
                junction=junction,
                action="CONTROLLER_COMMAND_ACKNOWLEDGED",
                actor=actor_name(request, "CONTROLLER"),
                details={
                    "command_id": command.command_id,
                    "controller_status": controller_response.status,
                    "message": controller_response.message,
                },
            )

        return Response({
            "message": controller_response.message,
            "controller_status": controller_response.status,
            "command": self.get_serializer(command).data,
        })

    @action(detail=True, methods=["post"], url_path="timeout")
    def timeout(self, request, pk=None):
        with transaction.atomic():
            command = get_object_or_404(
                ControllerCommand.objects.select_for_update(),
                pk=pk,
            )

            if command.status != ControllerCommand.Status.PENDING:
                raise ValidationError({
                    "detail": "Only pending commands can time out."
                })

            junction = get_object_or_404(
                JunctionRecord.objects.select_for_update(),
                pk=command.junction_id,
            )

            adapter = get_controller_adapter(junction)

            try:
                controller_response = adapter.check_timeout(
                    command.command_id
                )
            except ValueError as exc:
                raise ValidationError({"detail": str(exc)})

            command.status = ControllerCommand.Status.FAILED
            command.error_message = controller_response.message
            command.save(update_fields=["status", "error_message"])

            activate_fail_safe(junction, controller_response.message)

            AuditLog.objects.create(
                junction=junction,
                action="CONTROLLER_COMMAND_TIMEOUT",
                actor="SYSTEM",
                details={
                    "command_id": command.command_id,
                    "status": command.status,
                },
            )

        return Response({
            "message": controller_response.message,
            "controller_status": controller_response.status,
            "command": self.get_serializer(command).data,
        })


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AuditLog.objects.all().order_by("-created_at")
    serializer_class = AuditLogSerializer
