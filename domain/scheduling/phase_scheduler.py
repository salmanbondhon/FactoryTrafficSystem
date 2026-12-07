
from domain.entities.junction import Junction
from domain.enums.traffic_enums import (
    Direction,
    SignalState,
    JunctionMode,
    VehicleType,
)
from domain.state_machine.traffic_state_machine import (
    TrafficStateMachine,
)
from domain.scheduling.emergency_queue import (
    EmergencyQueue,
    VehicleQueue,
    VEHICLE_PRIORITY,
)


class PhaseScheduler:
    """
    Non-blocking traffic scheduler.

    Scheduling score:
        score = (10 * queue_size)
                + vehicle_priority
                + (0.5 * waiting_time)
                + (2 * starvation_time)

    Higher scores receive priority.
    Ties are resolved using the original phase order.
    """

    STARVATION_THRESHOLD = 60
    EMERGENCY_GREEN_DURATION = 15

    def __init__(
        self,
        junction: Junction,
        green_duration: int = 20,
    ):
        if green_duration <= 0:
            raise ValueError("Green duration must be positive.")

        self.junction = junction
        self.green_duration = green_duration

        self.phases = TrafficStateMachine.MOVEMENT_GROUPS

        self.current_phase_index = 0
        self.active_phase = None

        self.vehicle_queue = VehicleQueue()
        self.emergency_queue = EmergencyQueue()

        self.active_emergency = None

        self.current_stage = "STOPPED"
        self.deadline = None

        self.last_served_at = {
            index: 0.0
            for index in range(len(self.phases))
        }

        self.pending_emergency_preemption = False

    # --------------------------------------------------
    # Vehicle arrival
    # --------------------------------------------------

    def add_vehicle(
        self,
        vehicle_id: str,
        vehicle_type: VehicleType,
        direction: Direction,
        now: float,
        sequence_no: int = 0,
    ):
        request = self.vehicle_queue.add_request(
            vehicle_id=vehicle_id,
            vehicle_type=vehicle_type,
            direction=direction,
            requested_at=now,
            sequence_no=sequence_no,
        )

        return request

    # --------------------------------------------------
    # Vehicle departure
    # --------------------------------------------------

    def clear_vehicle(self, direction: Direction):
        """
        Removes one vehicle from the selected direction.

        Returns the removed request or None.
        """
        return self.vehicle_queue.get_next(direction)

    # --------------------------------------------------
    # Emergency request
    # --------------------------------------------------

    def request_emergency(
        self,
        vehicle_id: str,
        direction: Direction,
        now: float,
    ) -> None:

        self.emergency_queue.add_request(
            vehicle_id,
            direction,
            now,
        )

        # Emergency requests trigger preemption at the
        # next scheduler tick, not after the normal
        # green duration has completely elapsed.
        if (
            self.current_stage == "GREEN"
            and self.active_emergency is None
            and self.junction.mode == JunctionMode.AUTOMATIC
        ):
            self.pending_emergency_preemption = True

    # --------------------------------------------------
    # Deterministic phase scoring
    # --------------------------------------------------

    def calculate_phase_score(
        self,
        phase_index: int,
        now: float,
    ) -> float:

        phase = self.phases[phase_index]

        queue_size = sum(
            self.vehicle_queue.queue_size(direction)
            for direction in phase
        )

        highest_priority = max(
            (
                VEHICLE_PRIORITY[request.vehicle_type]
                for direction in phase
                for request in self.vehicle_queue.get_queue(direction)
            ),
            default=0,
        )

        waiting_time = max(
            (
                self.vehicle_queue.oldest_wait(direction, now)
                for direction in phase
            ),
            default=0.0,
        )

        starvation_time = max(
            0.0,
            now - self.last_served_at[phase_index],
        )

        # Starvation protection starts after the threshold.
        protected_starvation = max(
            0.0,
            starvation_time - self.STARVATION_THRESHOLD,
        )

        return (
            (10 * queue_size)
            + highest_priority
            + (0.5 * waiting_time)
            + (2 * protected_starvation)
        )

    
    def select_next_phase(self, now: float) -> int:
        """
        Select the phase with the highest score.

        At startup, ties use the original phase order.
        After startup, ties use round-robin order.
        """
        scores = [
            self.calculate_phase_score(index, now)
            for index in range(len(self.phases))
        ]

        highest_score = max(scores)

        if self.current_stage == "STOPPED":
            for index, score in enumerate(scores):
                if score == highest_score:
                    return index

        phase_count = len(self.phases)

        for offset in range(1, phase_count + 1):
            index = (
                self.current_phase_index + offset
            ) % phase_count

            if scores[index] == highest_score:
                return index

        return self.current_phase_index


    # --------------------------------------------------
    # Start scheduler
    # --------------------------------------------------

    def start(self, now: float) -> None:

        if self.junction.mode != JunctionMode.AUTOMATIC:
            raise RuntimeError(
                "Cannot start scheduler outside AUTOMATIC mode."
            )

        if self.current_stage != "STOPPED":
            raise RuntimeError("Scheduler has already started.")

        self._activate_best_normal_phase(now)

    # --------------------------------------------------
    # Main scheduler loop
    # --------------------------------------------------

    def tick(self, now: float) -> None:

        if self.junction.mode != JunctionMode.AUTOMATIC:
            return

        if self.current_stage == "STOPPED":
            return

        # Emergency preemption: interrupt a normal green phase.
        if (
            self.current_stage == "GREEN"
            and self.active_emergency is None
            and self.emergency_queue.has_requests()
        ):
            self.pending_emergency_preemption = True

        if self.current_stage == "GREEN":

            if (
                now < self.deadline
                and not self.pending_emergency_preemption
            ):
                return

            self._change_active_group(SignalState.YELLOW)

            self.current_stage = "YELLOW"
            self.deadline = (
                now + TrafficStateMachine.YELLOW_DURATION
            )

            self.pending_emergency_preemption = False
            return

        if now < self.deadline:
            return

        # YELLOW -> ALL_RED
        if self.current_stage == "YELLOW":

            transitions = {
                direction: SignalState.ALL_RED
                for direction in Direction
                if self.junction.get_signal(direction)
                != SignalState.ALL_RED
            }

            TrafficStateMachine.transition_many(
                self.junction,
                transitions,
            )

            self.current_stage = "ALL_RED"
            self.deadline = (
                now + TrafficStateMachine.ALL_RED_DURATION
            )
            return

        # ALL_RED -> EMERGENCY OR NORMAL PHASE
        if self.current_stage == "ALL_RED":

            if self.active_emergency is None and self.active_phase is not None:
                self._mark_phase_served(now)

            # Emergency has priority over normal traffic.
            if self.emergency_queue.has_requests():

                emergency = self.emergency_queue.get_next()

                self._activate_emergency(
                    emergency,
                    now,
                )
                return

            self.active_emergency = None
            self._activate_best_normal_phase(now)

    # --------------------------------------------------
    # Record completed normal phase
    # --------------------------------------------------

    def _mark_phase_served(self, now: float) -> None:

        if self.active_phase is None:
            return

        phase_index = self.phases.index(self.active_phase)

        self.last_served_at[phase_index] = now

        # One vehicle per direction is served per phase.
        for direction in self.active_phase:
            self.vehicle_queue.get_next(direction)

    # --------------------------------------------------
    # Activate best normal phase
    # --------------------------------------------------

    def _activate_best_normal_phase(self, now: float) -> None:

        self.current_phase_index = self.select_next_phase(now)

        active_group = self.phases[self.current_phase_index]

        transitions = {}

        for direction in Direction:

            if direction in active_group:
                transitions[direction] = SignalState.GREEN
            elif (
                self.junction.get_signal(direction)
                == SignalState.ALL_RED
            ):
                transitions[direction] = SignalState.RED

        TrafficStateMachine.transition_many(
            self.junction,
            transitions,
        )

        self.active_phase = active_group
        self.active_emergency = None

        self.current_stage = "GREEN"
        self.deadline = now + self.green_duration

    # --------------------------------------------------
    # Activate emergency vehicle
    # --------------------------------------------------

    def _activate_emergency(
        self,
        emergency,
        now: float,
    ) -> None:

        transitions = {}

        for direction in Direction:

            if direction == emergency.direction:
                transitions[direction] = SignalState.GREEN

            elif (
                self.junction.get_signal(direction)
                == SignalState.ALL_RED
            ):
                transitions[direction] = SignalState.RED

        TrafficStateMachine.transition_many(
            self.junction,
            transitions,
        )

        self.active_emergency = emergency
        self.active_phase = None

        self.current_stage = "GREEN"
        self.deadline = now + self.EMERGENCY_GREEN_DURATION

    # --------------------------------------------------
    # Change active signals
    # --------------------------------------------------

    def _change_active_group(
        self,
        next_state: SignalState,
    ) -> None:

        if self.active_emergency is not None:
            directions = [self.active_emergency.direction]

        elif self.active_phase is not None:
            directions = self.active_phase

        else:
            raise RuntimeError("No active traffic phase.")

        transitions = {
            direction: next_state
            for direction in directions
        }

        TrafficStateMachine.transition_many(
            self.junction,
            transitions,
        )
