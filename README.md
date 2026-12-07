# FactoryTrafficSystem

**Industrial IoT Factory Floor Traffic and Bay Interlock System**

A Django REST Framework backend project that simulates intelligent factory-floor traffic management, vehicle prioritization, junction scheduling, emergency preemption, manual control, and controller communication.

## 1. Project Overview

FactoryTrafficSystem is designed to manage vehicle movement through industrial junctions and loading bays while enforcing traffic safety rules.

The system supports:

- Vehicle arrival and clearance telemetry.
- Vehicle priority-based scheduling.
- Automatic traffic phase management.
- Emergency vehicle preemption.
- Manual operator control.
- Controller command acknowledgement and failure handling.
- Fail-safe operation and recovery.
- Junction event and audit history.

## 2. Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, Django |
| REST API | Django REST Framework |
| API Documentation | drf-spectacular / Swagger |
| Database | SQLite |
| Testing | pytest, pytest-django |
| Architecture | Domain-driven separation |

## 3. Project Architecture

The project separates API handling, domain logic, and infrastructure.

```text
FactoryTrafficSystem/
│
├── api/
│   ├── models.py
│   ├── serializers.py
│   ├── views.py
│   ├── urls.py
│   └── tests.py
│
├── config/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
│
├── domain/
│   ├── controllers/
│   │   └── controller_adapter.py
│   ├── entities/
│   │   └── junction.py
│   ├── enums/
│   │   └── traffic_enums.py
│   ├── safety/
│   │   └── conflict_matrix.py
│   ├── scheduling/
│   │   ├── emergency_queue.py
│   │   └── phase_scheduler.py
│   ├── services/
│   │   └── manual_control.py
│   └── state_machine/
│       └── traffic_state_machine.py
│
├── infrastructure/
├── tests/
├── manage.py
├── requirements.txt
└── README.md
```

### Architecture responsibilities

- **API layer:** Handles HTTP requests, validation, serialization, and responses.
- **Domain layer:** Implements traffic rules, scheduling, emergency handling, and state transitions.
- **Controller adapter:** Simulates communication with traffic controllers.
- **Persistence layer:** Stores junctions, telemetry events, controller commands, and audit logs.

## 4. Traffic Safety Rules

The system uses four signal states:

- RED
- GREEN
- YELLOW
- ALL_RED

### Allowed movement groups

Two opposite directions may receive GREEN simultaneously:

- NORTH + SOUTH
- EAST + WEST

Conflicting directions must never receive GREEN simultaneously.

### Signal transition sequence

```text
GREEN
  |
  v
YELLOW (5 seconds)
  |
  v
ALL_RED (2 seconds)
  |
  v
Next permitted phase
  |
  v
GREEN
```

The state machine validates transitions and prevents conflicting green signals.

## 5. Vehicle Priority and Scheduling

Vehicle categories are assigned priorities:

| Vehicle type | Priority |
|---|---:|
| EMERGENCY | 100 |
| TRUCK | 60 |
| FORKLIFT | 40 |
| NORMAL | 20 |

The scheduler uses a weighted scoring formula:

```text
Score =
    (10 × Queue Size)
    + Vehicle Priority
    + (0.5 × Waiting Time)
    + (2 × Protected Starvation Time)
```

Starvation protection begins after 60 seconds of waiting.

The scheduler selects the phase with the highest score, using deterministic tie-breaking.

## 6. Emergency Preemption

Emergency vehicles receive the highest priority.

When an emergency vehicle arrives during automatic operation, the scheduler requests a safe transition:

```text
Current GREEN
     |
     v
   YELLOW
     |
     v
   ALL_RED
     |
     v
Emergency GREEN
```

Emergency requests received during MANUAL mode remain queued until automatic operation resumes.

## 7. Manual Control

Operators can request a manual green signal when the junction is in MANUAL mode.

The manual control service enforces a clearance period before granting GREEN and applies an expiration duration to the override.

After the override expires, the system follows the safe transition sequence before returning to an idle state.

## 8. Controller Communication

The controller adapter simulates controller communication and tracks:

- Desired signal state.
- Actual signal state.
- Pending commands.
- ACK responses.
- NACK responses.
- Offline status.
- Command timeouts.

Controller failures can trigger FAIL_SAFE mode.

Recovery requires the controller states to be synchronized and all signals to be RED.

**Note:** This project currently uses a simulated controller adapter. It is not connected to physical PLC hardware.

## 9. API Documentation

Start the development server:

```bash
python manage.py runserver
```

Swagger documentation:

```text
http://127.0.0.1:8000/api/docs/
```

### Main API resources

| Endpoint | Purpose |
|---|---|
| `/api/junctions/` | Junction management |
| `/api/telemetry/` | Vehicle arrival and clearance |
| `/api/controller-commands/` | Controller command management |
| `/api/audit-logs/` | Audit history |
| `/api/docs/` | Swagger documentation |

Junction operations also include actions for mode changes, controller state, fail-safe recovery, manual control, and automatic scheduler operations. Refer to Swagger for request methods and payload schemas.

### Telemetry example

`POST /api/telemetry/`

```json
{
  "junction": 1,
  "event_id": "EVT-ARRIVAL-001",
  "vehicle_id": "TRUCK-001",
  "sequence_no": 1,
  "event_type": "VEHICLE_ARRIVED",
  "vehicle_type": "TRUCK",
  "direction": "NORTH",
  "occurred_at": "2026-12-07T09:00:00Z"
}
```

A clearance event uses `VEHICLE_CLEARED` and the next sequence number for that vehicle.

The API supports event ID deduplication and vehicle sequence validation.

## 10. Installation and Setup

### Prerequisites

- Python 3.10 or later
- Git
- pip

### Clone the repository

```bash
git clone https://github.com/salmanbondhon/FactoryTrafficSystem.git
cd FactoryTrafficSystem
```

### Create a virtual environment

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
venv\Scripts\Activate.ps1
```

### Install dependencies

```bash
pip install -r requirements.txt
```

### Apply migrations

```bash
python manage.py migrate
```

### Start the server

```bash
python manage.py runserver
```

Open:

```text
http://127.0.0.1:8000/api/docs/
```

## 11. Running Tests

Run the automated test suite:

```bash
pytest -v
```

Run Django system checks:

```bash
python manage.py check
```

**Latest reported test result:** 27 tests passed.

## 12. Concurrency and Recovery Considerations

The API uses database transactions and row-level locking where supported to protect telemetry processing and database consistency.

The current scheduler, manual controller, and simulated controller adapter maintain runtime state in memory.

Consequently:

- Runtime state is not fully durable across application restarts.
- A production deployment should persist scheduler state and pending operations.
- A background worker or actor-based processing system should handle scheduling independently of HTTP requests.
- Database locking behavior should be verified with the production database engine.
- Physical controller communication requires a hardware-specific adapter.

## 13. Current Limitations

- No completed frontend operator dashboard.
- No physical PLC integration.
- Scheduler and controller runtime state are in-memory.
- No production background scheduling worker.
- Stress and multi-process concurrency testing remain future work.
- SQLite is used for development.

## 14. Future Improvements

- Build a real-time operator dashboard.
- Integrate WebSocket or server-sent events.
- Add persistent scheduler state and recovery.
- Introduce a background task-processing system.
- Integrate industrial PLC controllers.
- Perform concurrent telemetry and stress testing.
- Deploy using PostgreSQL and a production-ready server.

## 15. AI and Development Tools

AI assistance was used during development for coding guidance, debugging, test interpretation, and documentation support.

Implementation, integration, API testing, and project verification were performed as part of the development workflow.

## 16. Author

**Md. Salman Karim Bondhon**

GitHub: [salmanbondhon](https://github.com/salmanbondhon)

**Project:** FactoryTrafficSystem  
**Purpose:** Industrial IoT Factory Floor Traffic and Bay Interlock System
