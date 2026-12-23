# ai-Kindergarten-assistant — Project Export for Code Review

## Project Directory Tree

```text
ai-Kindergarten-assistant/
├── data/
│   ├── app_state.json
│   └── substitutes.db
├── design/
│   ├── source/
│   │   ├── coordinator_cli.py
│   │   ├── data_ingestion.py
│   │   ├── database.py
│   │   ├── dialogue_agent.py
│   │   ├── models.py
│   │   ├── orchestrator.py
│   │   └── ranking_engine.py
│   ├── modules.md
│   ├── mvp.md
│   ├── project_vision.md
│   ├── scenarios.md
│   ├── setup_db.py
│   └── substitutes.db
├── evals/
│   └── eval_dataset.json
├── source/
│   ├── __init__.py
│   ├── app.py
│   ├── coordinator_cli.py
│   ├── dashboard.py
│   ├── data_ingestion.py
│   ├── data_store.py
│   ├── database.py
│   ├── dialogue_agent.py
│   ├── evaluate_agent.py
│   ├── exceptions.py
│   ├── models.py
│   ├── orchestrator.py
│   ├── outreach_manager.py
│   ├── ranking_engine.py
│   ├── special_classifier.py
│   ├── substitute_dialogue.py
│   ├── tools.py
│   └── whatsapp_portal.py
├── tests/
│   ├── test_business_policies.py
│   ├── test_dialogue_agent.py
│   ├── test_e2e_dashboard.py
│   ├── test_end_to_end_pipeline.py
│   ├── test_evaluation.py
│   ├── test_mvp_infrastructure.py
│   ├── test_special_classifier.py
│   ├── test_substitute_dialogue.py
│   ├── test_tool_calling.py
│   ├── test_tool_classification.py
│   └── test_tools.py
├── .gitignore
└── project_code.txt
```

> **Notes:**
> - Actual repository directories for code and evaluations are `source/` and `evals/` (corresponding to `src/` and `eval/`).
> - Strictly excluded from contents (and not read): `.env` (and any `.env.*` other than `.env.example`), `.venv/`, `.pytest_cache/`, `__pycache__/`, `.git/`, `logs/`.
> - Listed in tree only (excluded from content dump): `data/app_state.json`, `data/substitutes.db`, `design/substitutes.db`, `project_code.txt`.

---

## .gitignore

```gitignore
.env
__pycache__/
*.db
```

## design/modules.md

````markdown
# System Architecture & Module Decomposition

This document defines the modular code decomposition for the Kindergarten Staff Scheduling Assistant MVP, based on [`design/mvp.md`](file:///C:/Users/eliya/Documents/שנה%20ג%20סמסטר%20א/מבוא%20לבינה%20מלאכותית/ai-Kindergarten-assistant/design/mvp.md) and [`design/scenarios.md`](file:///C:/Users/eliya/Documents/שנה%20ג%20סמסטר%20א/מבוא%20לבינה%20מלאכותית/ai-Kindergarten-assistant/design/scenarios.md).

Every module is designed around the **Single Responsibility Principle (SRP)**: each has one distinct area of concern and interacts with others via clear, lightweight data structures.

---

## 1. Architecture Overview

```
+----------------------------------------------------------------------------------------------------+
|                           Coordinator Interface (src/coordinator_cli.py)                           |
+-------------------------------------------------+--------------------------------------------------+
                                                  | uses
                                                  v
+----------------------------------------------------------------------------------------------------+
|                              Workflow Orchestrator (src/orchestrator.py)                           |
+---------------------+---------------------------+------------------------+-------------------------+
|                     |                           |                        |                         |
| uses                | uses                      | uses                   | uses                    | uses
v                     v                           v                        v                         v
+-----------------+  +-----------------+  +-----------------+  +-----------------+  +------------------+
| Data Ingestion  |  |  Data Storage   |  | Ranking Engine  |  | Communication   |  | Dialogue Agent   |
| (src/           |  |  (src/          |  | (src/           |  | Gateway         |  | (src/            |
|  data_          |  |   database.py)  |  |   ranking_      |  | (src/           |  |   dialogue_      |
|  ingestion.py)  |  |                 |  |   engine.py)    |  |   communication_|  |   agent.py)      |
+--------+--------+  +---+-------------+  +-----------------+  |   gateway.py)   |  +--------+---------+
         |               ^                             ^       +--------+--------+           |
         | populates     | queries / SQL UPDATE        | re-scores      ^                    | extracts
         +---------------+                             |                | uses               | constraints
                         |                             +----------------+--------------------+
                         | executes SQL UPDATE                          |
                 +-------+--------+                                     | notifies
                 | Assignment     |<------------------------------------+
                 | Finalizer      |
                 | (src/          |
                 |  assignment_   |
                 |  finalizer.py) |
                 +----------------+
```

### Module Dependency Summary
- **Coordinator Interface** calls **Workflow Orchestrator**.
- **Workflow Orchestrator** drives the pipeline across all domain modules.
- **Data Ingestion** loads pre-prepared datasets into **Data Storage**.
- **Data Storage** provides persistent relational storage (SQLite) queried and updated by the Orchestrator, Ranking Engine, and Assignment Finalizer.
- **Ranking Engine** provides pure heuristic scoring logic for candidates.
- **Communication Gateway** bridges messaging between external WhatsApp channels and the system.
- **Dialogue Agent** uses an LLM to process candidate messages and extract structured constraints.
- **Assignment Finalizer** closes confirmed assignments via atomic database updates and confirmation alerts.

---

## 2. Module Breakdown

### 2.1 Data Ingestion Module
- **Module Name & Path**: `Data Ingestion` (`src/data_ingestion.py`)
- **Single Responsibility**: Ingestion and validation of pre-prepared assistant profiles and kindergarten distance data from static files into persistent storage.
- **Usage Status**: **[ACTIVE - Scenario 1]**
- **Conceptual Inputs & Outputs**:
  - *Inputs*:
    - `RawProfilesFile`: `{ path: str, format: "csv" | "json" }`
    - `RawDistancesFile`: `{ path: str, format: "csv" | "json" }`
  - *Outputs*:
    - `IngestionResult`: `{ substitutes_loaded: int, distance_records_loaded: int, status: "SUCCESS" | "ERROR" }`

---

### 2.2 Data Storage & Repository Module
- **Module Name & Path**: `Data Storage` (`src/database.py`)
- **Single Responsibility**: Database connection management, schema initialization, and execution of SQL queries and updates.
- **Usage Status**: **[ACTIVE - Scenario 1]**
- **Conceptual Inputs & Outputs**:
  - *Inputs*:
    - `GardenCandidateQuery`: `{ garden_name: str, target_date: str }`
    - `AssignmentUpdateCommand`: `{ absence_id: int, substitute_id: int, status: str, confirmed_time: str }`
  - *Outputs*:
    - `CandidateRecordList`: `list[{ id: int, name: str, experience_years: int, distance_km: float, phone: str }]`
    - `DatabaseOperationResult`: `{ rows_affected: int, success: bool }`

---

### 2.3 Heuristic Ranking Engine
- **Module Name & Path**: `Heuristic Ranking Engine` (`src/ranking_engine.py`)
- **Single Responsibility**: Calculating heuristic suitability scores for candidates based on proximity, experience, requirements, and dynamic constraints.
- **Usage Status**: **[ACTIVE - Scenario 1]**
- **Conceptual Inputs & Outputs**:
  - *Inputs*:
    - `CandidatesToScore`: `list[{ id: int, name: str, experience_years: int, distance_km: float }]`
    - `ScoringCriteria`: `{ garden_name: str, required_hours: str, weight_experience: float, weight_distance: float, constraints_penalty: float }`
  - *Outputs*:
    - `RankedCandidateList`: `list[{ id: int, name: str, score: float, rank: int, breakdown: { exp_score: float, dist_penalty: float } }]`

---

### 2.4 Coordinator Interface Module
- **Module Name & Path**: `Coordinator Interface` (`src/coordinator_cli.py`)
- **Single Responsibility**: User-facing interaction for the kindergarten coordinator: capturing absence inputs, rendering ranked recommendations, and displaying status reports.
- **Usage Status**: **[ACTIVE - Scenario 1]**
- **Conceptual Inputs & Outputs**:
  - *Inputs*:
    - User input from coordinator: `{ garden_name: str, date: str, hours: str, notes: str }`
    - `RankedCandidateList` (for display)
    - `AssignmentSummary` (for display)
  - *Outputs*:
    - `AbsenceReportCommand`: `{ garden_name: str, date: str, hours: str, notes: str }`
    - Formatted terminal/UI display for the coordinator.

---

### 2.5 Workflow Orchestrator Module
- **Module Name & Path**: `Workflow Orchestrator` (`src/orchestrator.py`)
- **Single Responsibility**: Coordinating business workflows and dispatching data between domain modules throughout the absence lifecycle.
- **Usage Status**: **[ACTIVE - Scenario 1]**
- **Conceptual Inputs & Outputs**:
  - *Inputs*:
    - `AbsenceReportCommand`: from Coordinator Interface
    - Candidate and scoring data from Data Storage and Ranking Engine
    - Dialogue and confirmation events from Dialogue Agent and Assignment Finalizer
  - *Outputs*:
    - Direct calls to Data Storage, Ranking Engine, Communication Gateway, and Assignment Finalizer
    - `WorkflowStatusResponse`: `{ absence_id: int, state: str, top_candidates: list, confirmed_substitute: dict | None }`

---

### 2.6 Communication Gateway Module
- **Module Name & Path**: `Communication Gateway` (`src/communication_gateway.py`)
- **Single Responsibility**: Sending outbound WhatsApp messages to substitutes and receiving incoming replies via webhook or mock interface.
- **Usage Status**: **[FUTURE - Scenario 2+]**
- **Conceptual Inputs & Outputs**:
  - *Inputs*:
    - `OutboundMessage`: `{ recipient_phone: str, message_text: str, message_type: "OUTREACH" | "CONFIRMATION" }`
    - Inbound WhatsApp webhook payload: `{ sender_phone: str, raw_text: str, timestamp: str }`
  - *Outputs*:
    - `InboundReplyEvent`: `{ sender_phone: str, message_text: str, timestamp: str }`
    - `DeliveryStatus`: `{ message_id: str, delivered: bool }`

---

### 2.7 Conversational Dialogue Agent Module
- **Module Name & Path**: `Conversational Dialogue Agent` (`src/dialogue_agent.py`)
- **Single Responsibility**: Managing multi-turn LLM conversations with substitutes to confirm willingness and extract arrival constraints.
- **Usage Status**: **[FUTURE - Scenario 2+]**
- **Conceptual Inputs & Outputs**:
  - *Inputs*:
    - `DialogueContext`: `{ candidate_name: str, garden_name: str, shift_date: str, shift_hours: str, chat_history: list[{ sender: str, text: str }] }`
    - `CandidateReply`: `{ text: str }`
  - *Outputs*:
    - `AgentResponse`: `{ next_message_text: str, is_terminal: bool }`
    - `ExtractedConstraints`: `{ willingness: "CONFIRMED" | "DECLINED" | "CONDITIONAL", arrival_time: str | None, notes: str }`

---

### 2.8 Assignment Finalizer Module
- **Module Name & Path**: `Assignment Finalizer` (`src/assignment_finalizer.py`)
- **Single Responsibility**: Executing the final placement, triggering the SQL update to lock the schedule, and issuing confirmation alerts.
- **Usage Status**: **[FUTURE - Scenario 2+]**
- **Conceptual Inputs & Outputs**:
  - *Inputs*:
    - `PlacementRequest`: `{ absence_id: int, candidate_id: int, confirmed_hours: str, final_score: float }`
  - *Outputs*:
    - `PlacementConfirmation`: `{ absence_id: int, candidate_id: int, status: "FILLED", finalized_at: str }`
    - Triggers confirmation notifications to coordinator and candidate.

---

## 3. Scenario 1 Summary Table

Scenario 1 covers: **"Filter and rank available substitutes for an absence"** (loading pre-prepared profiles, filtering by kindergarten, and calculating heuristic rankings).

| Module Name | Proposed File Path | Specific Role in Scenario 1 |
| :--- | :--- | :--- |
| **Data Ingestion** | `src/data_ingestion.py` | Loads pre-prepared substitute profiles and distance records into SQLite. |
| **Data Storage** | `src/database.py` | Executes SQL queries to retrieve candidate profiles and distances for the specified kindergarten. |
| **Heuristic Ranking Engine** | `src/ranking_engine.py` | Computes heuristic scores based on proximity and experience, returning a sorted candidate list. |
| **Coordinator Interface** | `src/coordinator_cli.py` | Accepts absence parameters (garden, date, hours) from the user and displays top ranked matches. |
| **Workflow Orchestrator** | `src/orchestrator.py` | Directs the flow between Interface, Storage, and Ranking Engine for Scenario 1. |

*(Modules `src/communication_gateway.py`, `src/dialogue_agent.py`, and `src/assignment_finalizer.py` are **not** invoked in Scenario 1).*

---

## 4. Step-by-Step Information Flow

### 4.1 Scenario 1 Flow: Filter and Rank Available Substitutes

The following sequence traces how information moves between the active modules during Scenario 1:

```mermaid
sequenceDiagram
    autonumber
    actor Coordinator
    participant UI as Coordinator Interface (src/coordinator_cli.py)
    participant Orch as Workflow Orchestrator (src/orchestrator.py)
    participant Ingest as Data Ingestion (src/data_ingestion.py)
    participant DB as Data Storage (src/database.py)
    participant Rank as Ranking Engine (src/ranking_engine.py)

    Note over Ingest,DB: Step 0: Initial Data Loading (Pre-prepared files)
    Ingest->>DB: Seed substitutes & distance matrix into SQLite tables
    DB-->>Ingest: Confirm ingestion success

    Note over Coordinator,Rank: Step 1-4: Scenario 1 Execution
    Coordinator->>UI: Enters absence ("Gan Shaked", Date: "2026-11-18", Hours: "08:00-14:00")
    UI->>Orch: handle_absence_report(AbsenceReportCommand)
    
    Orch->>DB: query_available_candidates(garden_name="Gan Shaked", date="2026-11-18")
    DB-->>Orch: CandidateRecordList [Sarah (1km, 3y exp), Leah (5km, 1y exp)]
    
    Orch->>Rank: calculate_rankings(CandidateRecordList, ScoringCriteria)
    Rank->>Rank: Compute heuristic score = (exp * 10) - (dist * 2)
    Rank-->>Orch: RankedCandidateList [1. Sarah (Score: 92), 2. Leah (Score: 65)]
    
    Orch-->>UI: return_results(RankedCandidateList)
    UI-->>Coordinator: Displays formatted top matches to coordinator
```

#### Detailed Step Descriptions:
1. **Initial Profile Loading**: `Data Ingestion` parses the pre-prepared files and populates the SQLite tables (`substitutes` and `substitute_distances`).
2. **Absence Reporting**: The coordinator provides the absence details (`garden_name="Gan Shaked"`, `date="2026-11-18"`, `hours="08:00-14:00"`). `Coordinator Interface` validates the input and creates an `AbsenceReportCommand`.
3. **Candidate Fetching**: `Workflow Orchestrator` sends `GardenCandidateQuery` to `Data Storage`. The database executes a SQL `JOIN` between `substitutes` and `substitute_distances` filtering by `garden_name = 'Gan Shaked'`, returning candidate records.
4. **Heuristic Ranking**: `Workflow Orchestrator` passes the candidates to `Heuristic Ranking Engine`. The engine applies the heuristic formula:
   $$\text{Score} = (\text{experience\_years} \times 10) - (\text{distance\_km} \times 2)$$
   Sorting produces:
   - **Sarah**: $(3 \times 10) - (1.0 \times 2) \rightarrow 92$ (normalized)
   - **Leah**: $(1 \times 10) - (5.0 \times 2) \rightarrow 65$ (normalized)
5. **Presentation**: `Workflow Orchestrator` delivers the `RankedCandidateList` to `Coordinator Interface`, which displays the ranked list to the user.

---

### 4.2 Extension to Full MVP Flow (Future Scenarios)

Once Scenario 1 completes, the full MVP lifecycle seamlessly extends the flow through the remaining modules:

```mermaid
sequenceDiagram
    autonumber
    actor Substitute as Substitute (WhatsApp)
    participant Orch as Workflow Orchestrator (src/orchestrator.py)
    participant Gate as Communication Gateway (src/communication_gateway.py)
    participant Agent as Dialogue Agent (src/dialogue_agent.py)
    participant Rank as Ranking Engine (src/ranking_engine.py)
    participant Close as Assignment Finalizer (src/assignment_finalizer.py)
    participant DB as Data Storage (src/database.py)

    Note over Orch,Substitute: 1. WhatsApp Multi-Turn LLM Dialogue
    Orch->>Gate: send_outreach_message(phone=Sarah.phone, text="Shift offer at Gan Shaked")
    Gate->>Substitute: Delivers WhatsApp message
    Substitute->>Gate: Replies: "I can arrive, but only at 08:30"
    Gate->>Agent: process_reply(sender_phone, raw_text)
    Agent->>Agent: LLM extracts intent: status="CONDITIONAL", arrival_time="08:30"
    Agent-->>Orch: ExtractedConstraints(willingness="CONFIRMED", arrival="08:30", delay=30m)

    Note over Orch,Rank: 2. Dynamic Re-ranking
    Orch->>Rank: re_score_with_constraints(RankedCandidates, ExtractedConstraints)
    Rank->>Rank: Recalculate score with 30-minute delay penalty
    Rank-->>Orch: UpdatedRankedList (Sarah remains #1 with adjusted score 87)

    Note over Orch,DB: 3. Assignment Confirmation & SQL Update
    Orch->>Close: finalize_placement(absence_id=1, candidate_id=Sarah.id, confirmed_time="08:30")
    Close->>DB: SQL UPDATE absences SET status='FILLED', substitute_id=1
    Close->>DB: SQL UPDATE availability SET status='BOOKED' where date='2026-11-18'
    Close->>Gate: send_confirmation(Sarah: "You are booked for Gan Shaked at 08:30")
    Close-->>Orch: PlacementConfirmation(status="SUCCESS")
```

#### Detailed Full MVP Extension Steps:
1. **WhatsApp Outreach**: `Workflow Orchestrator` takes the top-ranked candidate from Scenario 1 (Sarah) and asks `Communication Gateway` to send an availability inquiry via WhatsApp.
2. **Multi-Turn LLM Dialogue**: When Sarah replies with natural language (e.g., *"I can arrive, but only at 08:30"*), `Communication Gateway` passes the message to `Dialogue Agent`. The agent prompts an LLM with the shift context to extract structured constraints (`willingness="CONFIRMED"`, `arrival_time="08:30"`).
3. **Dynamic Re-ranking**: `Workflow Orchestrator` passes the extracted constraints back to `Heuristic Ranking Engine`. The engine adjusts the score based on the 30-minute delay. If Sarah's adjusted score remains the highest, she remains the top match; if she had declined, the orchestrator would initiate outreach to candidate #2 (Leah).
4. **Assignment Confirmation & SQL Update**: `Workflow Orchestrator` instructs `Assignment Finalizer` to close the placement. The finalizer runs SQL `UPDATE` queries in `Data Storage` to lock the placement (`status = 'FILLED'`) and mark Sarah as unavailable for other shifts on that date, then dispatches confirmation messages to both coordinator and substitute.
````

## design/mvp.md

```markdown
# Staff Scheduling System: MVP

Pain: Kindergarten staff absences and sudden cancellations cause last-minute closures, leaving parents without childcare and forcing them to miss work. Finding replacement personnel relies on slow, tedious manual phone calls.

Product: an assistant for kindergarten coordinators. For each absence, it filters and ranks available assistants using heuristic scoring, conducts automated WhatsApp conversations to confirm availability and extract constraints, and finalizes the placement.

| Feature | Technique | 
| ----- | ----- | 
| Collecting and storing assistant profile data | Pre-prepared files | 
| Reporting sudden absences and opening a request | Ordinary code (not AI) | 
| Initial availability filtering and heuristic ranking | Ordinary code, SQL queries | 
| Managing  dialogue for arrival confirmation | Ordinary code ,LLM call, Multi-turn agent | 
| Re-sorting heuristically and closing the assignment | Ordinary code, SQL UPDATE | 
```

## design/project_vision.md

```markdown
# Staff Scheduling & Management System: Vision

## Motivation & Pain Points

The current situation in early childhood education systems is critical and distressing. Due to last-minute staffing shortages, gaps frequently occur in kindergarten staff assignments, leading to temporary closures. The burden falls heavily on parents, who must miss work and stay home with their children.

Currently, there is no efficient solution to handle sudden assistant cancellations and absences. This creates a long, tedious process of searching for available personnel, including numerous phone calls—often late at night—to find new placements and fill the staffing gap.

## Our Solution

We aim to solve this painful problem using an AI-assisted system that generates up-to-date and suitable assignments based on conversations and mapping of relevant personnel.

## Team Members
- Elia Babchik (214778482)
- Shulamit Shalit (215601766)
- Roni Zorno (214859654)

## Team Representative
- Roni Zorno (ronizorno@gmail.com)
```

## design/scenarios.md

```markdown
# Scenarios

## 1. Filter and rank available substitutes for an absence

The coordinator reports a sudden absence in a kindergarten, and the system filters available substitutes and ranks them by heuristic score (distance, experience, and requirements).

| Absence Request (Kindergarten, Date, Hours) | Available Substitutes Data | Expected Ranked Output (Top Matches) |

| ------------------------------------------- | -------------------------- | ------------------------------------- |

| Garden: Gan Shaked, Date: 2026-11-18, 08:00-14:00 | Sarah (Distance: 1km, Exp: 3 yrs), Leah (Distance: 5km, Exp: 1 yr) | 1. Sarah (Score: 92), 2. Leah (Score: 65) |

| Garden: Gan Rimon, Date: 2026-11-19, 07:30-13:30 | Rachel (Distance: 2km, Exp: 5 yrs), Rivka (Distance: 8km, Exp: 2 yrs) | 1. Rachel (Score: 95), 2. Rivka (Score: 50) |
```

## design/setup_db.py

```python
import sqlite3

# 1. התחברות למסד נתונים ויצירת טבלאות
conn = sqlite3.connect("substitutes.db")
cursor = conn.cursor()

# טבלת סייעות
cursor.execute("""
CREATE TABLE IF NOT EXISTS substitutes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    experience_years INTEGER
)
""")

# טבלת מרחקים בין סייעות לגנים שונים (כל סייעת והמרחק שלה לכל גן)
cursor.execute("""
CREATE TABLE IF NOT EXISTS substitute_distances (
    substitute_id INTEGER,
    garden_name TEXT,
    distance_km REAL,
    FOREIGN KEY (substitute_id) REFERENCES substitutes (id)
)
""")

# הנתונים לדוגמה (אם הטבלה ריקה)
cursor.execute("SELECT COUNT(*) FROM substitutes")
if cursor.fetchone()[0] == 0:
    # הכנסת סייעות
    cursor.executemany("INSERT INTO substitutes (name, experience_years) VALUES (?, ?)", [
        ("שרה כהן", 3),
        ("לאה גולד", 1),
        ("רחל אברהם", 5)
    ])
    
    # הגדרת מרחקים שונים לכל סייעת לכל גן!
    # סייעת 1 (שרה) קרובה לגן שקד אבל רחוקה מגן רימון
    # סייעת 2 (לאה) בינונית בשניהם
    # סייעת 3 (רחל) רחוקה מגן שקד אבל קרובה מאוד לגן רימון
    distances_data = [
        (1, "גן שקד", 1.0), (1, "גן רימון", 8.0),
        (2, "גן שקד", 4.0), (2, "גן רימון", 4.5),
        (3, "גן שקד", 7.0), (3, "גן רימון", 1.5)
    ]
    cursor.executemany("INSERT INTO substitute_distances (substitute_id, garden_name, distance_km) VALUES (?, ?, ?)", distances_data)
    conn.commit()

# ==========================================
# 2. הרכזת מדווחת על היעדרות בגן ספציפי!
# ==========================================
target_garden = "גן רימון"  # נסי להחליף ל- "גן שקד" ותראי איך הדירוג משתנה!
print(label := f"--- תוצאות דירוג הסייעות עבור דיווח היעדרות ב-{target_garden} ---")

# 3. שליפת הסייעות והמרחק שלהן *אך ורק* ביחס לגן הנבחר
query = """
SELECT s.name, s.experience_years, d.distance_km 
FROM substitutes s
JOIN substitute_distances d ON s.id = d.substitute_id
WHERE d.garden_name = ?
"""

cursor.execute(query, (target_garden,))
substitutes_at_garden = cursor.fetchall()

# 4. חישוב יוריסטיקה דינמית (ניסיון כפול 10 פחות המרחק מהגן הספציפי הזה)
scored_substitutes = []
for sub in substitutes_at_garden:
    name, experience, distance = sub
    score = (experience * 10) - (distance * 2)
    scored_substitutes.append((name, score, distance, experience))

# מיון מהציון הגבוה לנמוך
scored_substitutes.sort(key=lambda x: x[1], reverse=True)

# הצגת התוצאות לרכזת
for i, sub in enumerate(scored_substitutes, 1):
    print(f"{i}. {sub[0]} | ציון התאמה: {sub[1]} (מרחק מ{target_garden}: {sub[2]}ק\"מ, ניסיון: {sub[3]} שנים)")

conn.close()
```

## design/source/coordinator_cli.py

```python
"""Coordinator CLI and User Interface Module.

This module provides the user interface for kindergarten coordinators, handling
console input capture, input validation, and rendering formatted recommendations.

Scenario 1 Role:
    Captures absence details (garden, date, shift hours) from the coordinator and
    displays the resulting ranked candidate recommendations.
MVP Context:
    Fulfills feature 2 ("Reporting sudden absences and opening a request") and
    provides coordinator visibility into placement recommendations and statuses.
"""

from typing import List, Optional

try:
    from source.models import AbsenceRequest, RankedCandidate
    from source.orchestrator import AbsenceOrchestrator
except ImportError:
    from .models import AbsenceRequest, RankedCandidate
    from .orchestrator import AbsenceOrchestrator


class CoordinatorCLI:
    """Command-line interface controller for kindergarten coordinators."""

    def __init__(self, orchestrator: Optional[AbsenceOrchestrator] = None) -> None:
        """Initialize the coordinator CLI with a workflow orchestrator dependency.

        Args:
            orchestrator: AbsenceOrchestrator instance used to execute business operations.
        """
        self.orchestrator = orchestrator or AbsenceOrchestrator()

    def capture_absence_input(
        self,
        garden_name: Optional[str] = None,
        date: Optional[str] = None,
        hours: Optional[str] = None,
    ) -> AbsenceRequest:
        """Prompt coordinator for absence details or accept provided parameters.

        Collects kindergarten name, absence date (YYYY-MM-DD), shift hours (start-end),
        and any optional special requirements.

        Returns:
            A validated AbsenceRequest object ready for orchestrator processing.
        """
        target_garden = garden_name or input("Enter kindergarten name: ").strip()
        target_date = date or input("Enter absence date (YYYY-MM-DD): ").strip()
        target_hours = hours or input("Enter shift hours (e.g. 08:00-14:00): ").strip()

        start_time, end_time = "08:00", "14:00"
        if "-" in target_hours:
            parts = target_hours.split("-")
            start_time, end_time = parts[0].strip(), parts[1].strip()

        return AbsenceRequest(
            garden_name=target_garden,
            date=target_date,
            start_time=start_time,
            end_time=end_time,
        )

    def display_ranked_substitutes(
        self, garden_name: str, ranked_candidates: List[RankedCandidate]
    ) -> None:
        """Format and print ranked candidate recommendations to the console.

        Displays a clean table showing rank, assistant name, heuristic score,
        commute distance, and years of experience.

        Args:
            garden_name: Name of the kindergarten where the absence occurred.
            ranked_candidates: Sorted list of RankedCandidate objects to display.
        """
        print(f"\n--- Ranked Substitutes for Absence at {garden_name} ---")
        if not ranked_candidates:
            print("No available substitutes found.")
            return

        for cand in ranked_candidates:
            sub = cand.candidate
            print(
                f"{cand.rank}. {sub.name} (Score: {cand.score}) | "
                f"Distance: {sub.distance_km}km, Exp: {sub.experience_years} yrs"
            )

    def run_absence_flow(
        self,
        garden_name: Optional[str] = None,
        date: Optional[str] = None,
        hours: Optional[str] = None,
    ) -> List[RankedCandidate]:
        """Execute the interactive absence intake and recommendation workflow.

        Captures coordinator input, dispatches the request to the orchestrator,
        and renders the top ranked candidate matches to the user.

        Args:
            garden_name: Optional garden name for non-interactive execution.
            date: Optional date for non-interactive execution.
            hours: Optional hours for non-interactive execution.

        Returns:
            The list of RankedCandidate objects produced.
        """
        request = self.capture_absence_input(garden_name, date, hours)
        results = self.orchestrator.handle_absence_report(request)
        self.display_ranked_substitutes(request.garden_name, results)
        return results
```

## design/source/data_ingestion.py

```python
"""Data Ingestion Module.

This module is responsible for loading and validating pre-prepared files containing
substitute profiles and kindergarten commute distance matrices, seeding them into
persistent storage.

Scenario 1 Role:
    Loads initial assistant profiles and distance matrices from static files or default
    seeds into the SQLite database prior to querying.
MVP Context:
    Fulfills feature 1 of the MVP ("Collecting and storing assistant profile data
    via pre-prepared files").
"""

import csv
import json
import os
from typing import List, Optional

try:
    from source.database import DatabaseGateway
    from source.models import GardenDistance, Substitute
except ImportError:
    from .database import DatabaseGateway
    from .models import GardenDistance, Substitute


class DataIngestionService:
    """Service for parsing and loading pre-prepared files into the database."""

    def __init__(self, db_gateway: Optional[DatabaseGateway] = None) -> None:
        """Initialize the data ingestion service with a database gateway dependency.

        Args:
            db_gateway: DatabaseGateway instance used to persist ingested records.
        """
        self.db_gateway = db_gateway or DatabaseGateway()

    def load_substitutes(self, file_path: str) -> List[Substitute]:
        """Parse and validate assistant profiles from a pre-prepared file (CSV/JSON).

        Args:
            file_path: Absolute or relative file path to the profiles dataset.

        Returns:
            A list of validated Substitute entities ready for storage.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Substitutes file not found: {file_path}")

        substitutes = []
        if file_path.endswith(".json"):
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for item in data:
                    substitutes.append(
                        Substitute(
                            name=item["name"],
                            experience_years=int(item["experience_years"]),
                            phone_number=item.get("phone_number", ""),
                        )
                    )
        else:
            with open(file_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    substitutes.append(
                        Substitute(
                            name=row["name"],
                            experience_years=int(row["experience_years"]),
                            phone_number=row.get("phone_number", ""),
                        )
                    )
        return substitutes

    def load_distances(self, file_path: str) -> List[GardenDistance]:
        """Parse and validate commute distance mappings from a pre-prepared file.

        Args:
            file_path: Absolute or relative file path to the distances dataset.

        Returns:
            A list of validated GardenDistance entities.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Distances file not found: {file_path}")

        distances = []
        if file_path.endswith(".json"):
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for item in data:
                    distances.append(
                        GardenDistance(
                            substitute_id=int(item["substitute_id"]),
                            garden_name=item["garden_name"],
                            distance_km=float(item["distance_km"]),
                        )
                    )
        else:
            with open(file_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    distances.append(
                        GardenDistance(
                            substitute_id=int(row["substitute_id"]),
                            garden_name=row["garden_name"],
                            distance_km=float(row["distance_km"]),
                        )
                    )
        return distances

    def seed_database(self, substitutes_file: str, distances_file: str) -> int:
        """Execute complete database seeding from both profiles and distances datasets.

        Args:
            substitutes_file: Path to the assistant profiles file.
            distances_file: Path to the kindergarten distances file.

        Returns:
            Total count of records successfully persisted into the database.
        """
        subs = self.load_substitutes(substitutes_file)
        for sub in subs:
            self.db_gateway.save_substitute(sub)

        dists = self.load_distances(distances_file)
        self.db_gateway.save_distances(dists)

        return len(subs) + len(dists)

    def seed_default_data(self) -> int:
        """Seed the database with default sample data from setup_db.py and scenarios.md.

        Includes candidates and distances for both English ('Gan Shaked', 'Gan Rimon')
        and Hebrew ('גן שקד', 'גן רימון') representations, covering all test cases.

        Returns:
            Total count of records seeded.
        """
        conn = self.db_gateway.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM substitutes")
        count = cursor.fetchone()[0]
        if self.db_gateway.db_path != ":memory:":
            conn.close()

        if count > 0:
            return 0

        # Sample substitutes covering setup_db.py and scenarios.md
        substitutes_data = [
            Substitute(name="Sarah", experience_years=3, phone_number="050-1111111"),
            Substitute(name="Leah", experience_years=1, phone_number="050-2222222"),
            Substitute(name="Rachel", experience_years=5, phone_number="050-3333333"),
            Substitute(name="Rivka", experience_years=2, phone_number="050-4444444"),
        ]

        sub_ids = []
        for sub in substitutes_data:
            sub_id = self.db_gateway.save_substitute(sub)
            sub_ids.append(sub_id)

        sarah_id, leah_id, rachel_id, rivka_id = sub_ids

        # Commute distances covering Scenario 1 test cases
        distances_data = [
            # Gan Shaked (English)
            GardenDistance(substitute_id=sarah_id, garden_name="Gan Shaked", distance_km=1.0),
            GardenDistance(substitute_id=leah_id, garden_name="Gan Shaked", distance_km=5.0),
            GardenDistance(substitute_id=rachel_id, garden_name="Gan Shaked", distance_km=7.0),
            GardenDistance(substitute_id=rivka_id, garden_name="Gan Shaked", distance_km=9.0),

            # Gan Rimon (English)
            GardenDistance(substitute_id=sarah_id, garden_name="Gan Rimon", distance_km=8.0),
            GardenDistance(substitute_id=leah_id, garden_name="Gan Rimon", distance_km=4.5),
            GardenDistance(substitute_id=rachel_id, garden_name="Gan Rimon", distance_km=2.0),
            GardenDistance(substitute_id=rivka_id, garden_name="Gan Rimon", distance_km=8.0),

            # גן שקד (Hebrew from setup_db.py)
            GardenDistance(substitute_id=sarah_id, garden_name="גן שקד", distance_km=1.0),
            GardenDistance(substitute_id=leah_id, garden_name="גן שקד", distance_km=4.0),
            GardenDistance(substitute_id=rachel_id, garden_name="גן שקד", distance_km=7.0),
            GardenDistance(substitute_id=rivka_id, garden_name="גן שקד", distance_km=9.0),

            # גן רימון (Hebrew from setup_db.py)
            GardenDistance(substitute_id=sarah_id, garden_name="גן רימון", distance_km=8.0),
            GardenDistance(substitute_id=leah_id, garden_name="גן רימון", distance_km=4.5),
            GardenDistance(substitute_id=rachel_id, garden_name="גן רימון", distance_km=1.5),
            GardenDistance(substitute_id=rivka_id, garden_name="גן רימון", distance_km=8.0),
        ]

        self.db_gateway.save_distances(distances_data)

        # Date availability matching Scenario 1 test cases:
        # Case 1 (2026-11-18): Gan Shaked -> only Sarah & Leah available
        self.db_gateway.set_availability(rachel_id, "2026-11-18", is_available=False)
        self.db_gateway.set_availability(rivka_id, "2026-11-18", is_available=False)

        # Case 2 (2026-11-19): Gan Rimon -> only Rachel & Rivka available
        self.db_gateway.set_availability(sarah_id, "2026-11-19", is_available=False)
        self.db_gateway.set_availability(leah_id, "2026-11-19", is_available=False)

        return len(substitutes_data) + len(distances_data)
```

## design/source/database.py

```python
"""Data Storage and Database Gateway Module.

This module provides data access and persistence abstraction for SQLite,
managing table creation, candidate filtering queries, and atomic status updates.

Scenario 1 Role:
    Executes relational SQL queries joining substitute profiles with distance
    tables for a specified kindergarten and absence date.
MVP Context:
    Fulfills feature 3 ("Initial availability filtering via SQL queries") and
    feature 5 ("Closing the assignment via SQL UPDATE").
"""

import sqlite3
from typing import List, Optional

try:
    from source.models import (
        AbsenceRequest,
        CandidateMatch,
        GardenDistance,
        Substitute,
    )
except ImportError:
    from .models import (
        AbsenceRequest,
        CandidateMatch,
        GardenDistance,
        Substitute,
    )


class DatabaseGateway:
    """Gateway for executing SQL operations against the SQLite database."""

    # Garden name aliases to ensure compatibility with English and Hebrew queries
    GARDEN_ALIASES = {
        "gan shaked": ["Gan Shaked", "גן שקד"],
        "גן שקד": ["Gan Shaked", "גן שקד"],
        "gan rimon": ["Gan Rimon", "גן רימון"],
        "גן רימון": ["Gan Rimon", "גן רימון"],
    }

    def __init__(self, db_path: str = "substitutes.db") -> None:
        """Initialize the database gateway with a target SQLite database file.

        Args:
            db_path: Path to the SQLite database file (or ':memory:' for tests).
        """
        self.db_path = db_path
        self._memory_conn: Optional[sqlite3.Connection] = None
        self.initialize_schema()

    def get_connection(self) -> sqlite3.Connection:
        """Open or return a connection to the SQLite database."""
        if self.db_path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:")
                self._memory_conn.row_factory = sqlite3.Row
            return self._memory_conn
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize_schema(self) -> None:
        """Create necessary database tables if they do not already exist."""
        conn = self.get_connection()
        cursor = conn.cursor()
        # Substitutes table (extended with phone_number for future WhatsApp dialogue)
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS substitutes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            experience_years INTEGER NOT NULL,
            phone_number TEXT DEFAULT ''
        )
        """)

        # Distances between substitutes and specific kindergartens
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS substitute_distances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            substitute_id INTEGER NOT NULL,
            garden_name TEXT NOT NULL,
            distance_km REAL NOT NULL,
            FOREIGN KEY (substitute_id) REFERENCES substitutes (id)
        )
        """)

        # Absence requests table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS absences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            garden_name TEXT NOT NULL,
            date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            status TEXT DEFAULT 'OPEN',
            assigned_substitute_id INTEGER,
            requirements TEXT DEFAULT '',
            FOREIGN KEY (assigned_substitute_id) REFERENCES substitutes (id)
        )
        """)

        # Substitute availability calendar
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS substitute_availability (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            substitute_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            is_available INTEGER DEFAULT 1,
            FOREIGN KEY (substitute_id) REFERENCES substitutes (id)
        )
        """)
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()

    def save_substitute(self, substitute: Substitute) -> int:
        """Insert a single substitute assistant record into the database.

        Args:
            substitute: Substitute model to insert.

        Returns:
            The generated integer primary key identifier of the inserted record.
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO substitutes (name, experience_years, phone_number)
            VALUES (?, ?, ?)
            """,
            (substitute.name, substitute.experience_years, substitute.phone_number),
        )
        sub_id = cursor.lastrowid
        substitute.id = sub_id
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()
        return sub_id

    def save_distances(self, distances: List[GardenDistance]) -> None:
        """Batch insert distance records mapping substitutes to kindergartens.

        Args:
            distances: Collection of GardenDistance records to insert.
        """
        records = [
            (dist.substitute_id, dist.garden_name, dist.distance_km)
            for dist in distances
        ]
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.executemany(
            """
            INSERT INTO substitute_distances (substitute_id, garden_name, distance_km)
            VALUES (?, ?, ?)
            """,
            records,
        )
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()

    def set_availability(self, substitute_id: int, date: str, is_available: bool) -> None:
        """Record availability or absence of a substitute on a given date."""
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO substitute_availability (substitute_id, date, is_available)
            VALUES (?, ?, ?)
            """,
            (substitute_id, date, 1 if is_available else 0),
        )
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()

    def create_absence(self, absence: AbsenceRequest) -> int:
        """Record a new absence request in the database with status 'OPEN'.

        Args:
            absence: AbsenceRequest details to record.

        Returns:
            The generated absence_id for tracking throughout the placement lifecycle.
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO absences (garden_name, date, start_time, end_time, status, requirements)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                absence.garden_name,
                absence.date,
                absence.start_time,
                absence.end_time,
                absence.status,
                ",".join(absence.requirements),
            ),
        )
        absence_id = cursor.lastrowid
        absence.absence_id = absence_id
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()
        return absence_id

    def get_candidates_for_garden(
        self, garden_name: str, target_date: str
    ) -> List[CandidateMatch]:
        """Query substitutes with their calculated distance to the specified garden.

        Executes a SQL JOIN between substitutes and substitute_distances, filtering
        out assistants who already have a confirmed assignment on target_date.

        Args:
            garden_name: Exact name of the kindergarten with the absence.
            target_date: Date string (YYYY-MM-DD) to check availability for.

        Returns:
            A list of eligible CandidateMatch objects with distance and experience metrics.
        """
        normalized_name = garden_name.strip().lower()
        search_names = self.GARDEN_ALIASES.get(normalized_name, [garden_name])

        query = f"""
        SELECT s.id, s.name, s.experience_years, MIN(d.distance_km) AS distance_km, s.phone_number
        FROM substitutes s
        JOIN substitute_distances d ON s.id = d.substitute_id
        WHERE d.garden_name IN ({','.join(['?'] * len(search_names))})
          AND s.id NOT IN (
              SELECT assigned_substitute_id FROM absences
              WHERE date = ? AND status = 'FILLED' AND assigned_substitute_id IS NOT NULL
          )
          AND s.id NOT IN (
              SELECT substitute_id FROM substitute_availability
              WHERE date = ? AND is_available = 0
          )
        GROUP BY s.id
        """
        params = list(search_names) + [target_date, target_date]

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()

        results = [
            CandidateMatch(
                substitute_id=row["id"],
                name=row["name"],
                experience_years=row["experience_years"],
                distance_km=float(row["distance_km"]),
                phone_number=row["phone_number"] or "",
            )
            for row in rows
        ]
        if self.db_path != ":memory:":
            conn.close()
        return results

    def update_assignment(
        self, absence_id: int, substitute_id: int, status: str = "FILLED"
    ) -> bool:
        """Close an absence assignment and lock the substitute schedule via SQL UPDATE.

        Args:
            absence_id: Identifier of the absence request being resolved.
            substitute_id: Identifier of the confirmed substitute assistant.
            status: New terminal status for the absence (defaults to 'FILLED').

        Returns:
            True if the database record was updated successfully, False otherwise.
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE absences
            SET status = ?, assigned_substitute_id = ?
            WHERE id = ?
            """,
            (status, substitute_id, absence_id),
        )
        affected = cursor.rowcount
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()
        return affected > 0
```

## design/source/dialogue_agent.py

```python
"""Conversational Dialogue Agent Module (AI Stub).

This module manages arrival confirmation conversations with candidates over WhatsApp
and extracts schedule constraints (e.g. late arrival, partial shift availability).

In this MVP stage, it is implemented strictly as a typed stub without live LLM calls,
returning a deterministic ExtractedConstraints result.
"""

from typing import Optional

try:
    from source.models import DialogueContext, ExtractedConstraints
except ImportError:
    from .models import DialogueContext, ExtractedConstraints


def confirm_arrival_dialogue(
    context: DialogueContext, candidate_reply: str
) -> ExtractedConstraints:
    """Manage arrival confirmation dialogue and extract schedule constraints.

    This is a stub: it returns the same result for every candidate response.

    Args:
        context: DialogueContext containing the candidate details, kindergarten,
            shift hours, and message history.
        candidate_reply: The text message received from the candidate.

    Returns:
        ExtractedConstraints indicating willingness and arrival details.
    """
    return ExtractedConstraints(
        willingness="CONFIRMED",
        arrival_time=None,
        notes="Stub confirmation",
    )


class DialogueAgent:
    """Agent interface for managing multi-turn conversations with substitutes."""

    def __init__(self, stub_mode: bool = True) -> None:
        """Initialize the dialogue agent.

        Args:
            stub_mode: Flag indicating whether to use deterministic stub responses.
        """
        self.stub_mode = stub_mode

    def process_reply(
        self, context: DialogueContext, candidate_reply: str
    ) -> ExtractedConstraints:
        """Process candidate reply and return extracted constraints."""
        return confirm_arrival_dialogue(context, candidate_reply)
```

## design/source/models.py

```python
"""Domain models and data transfer objects for the Kindergarten Staff Scheduling Assistant.

This module defines the core data contracts shared across modules. It includes
all data structures needed for Scenario 1 (filtering and ranking candidates),
while also defining the extensible fields required for future MVP phases
(such as candidate phone numbers for WhatsApp messaging, absence lifecycle
statuses for assignment closure, and dynamic constraint models for re-ranking).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

try:
    from typing import Literal
except ImportError:
    from typing_extensions import Literal

from pydantic import BaseModel, Field


@dataclass
class Substitute:
    """Represents a kindergarten assistant / substitute staff member.

    Attributes:
        id: Unique database identifier for the substitute (None if not yet persisted).
        name: Full name of the substitute assistant.
        experience_years: Total years of early childhood care experience.
        phone_number: Contact telephone number (used for WhatsApp outreach in MVP).
    """

    id: Optional[int] = None
    name: str = ""
    experience_years: int = 0
    phone_number: str = ""


@dataclass
class GardenDistance:
    """Represents the pre-calculated travel distance from a substitute to a kindergarten.

    Attributes:
        substitute_id: Database identifier of the substitute assistant.
        garden_name: Name of the kindergarten.
        distance_km: Geographic or commute distance in kilometers.
    """

    substitute_id: int
    garden_name: str
    distance_km: float


@dataclass
class AbsenceRequest:
    """Represents a coordinator's report of a sudden staff absence at a kindergarten.

    Attributes:
        garden_name: Name of the kindergarten experiencing a staffing shortage.
        date: Date of the absence (formatted as YYYY-MM-DD).
        start_time: Shift start time (formatted as HH:MM).
        end_time: Shift end time (formatted as HH:MM).
        absence_id: Unique database identifier for this request (None if new).
        status: Current lifecycle status ('OPEN', 'IN_PROGRESS', 'FILLED', 'CANCELLED').
        assigned_substitute_id: Identifier of the assigned substitute once confirmed.
        requirements: Special tags or mandatory qualifications required for the shift.
    """

    garden_name: str
    date: str
    start_time: str
    end_time: str
    absence_id: Optional[int] = None
    status: str = "OPEN"
    assigned_substitute_id: Optional[int] = None
    requirements: List[str] = field(default_factory=list)


@dataclass
class CandidateMatch:
    """Represents a substitute eligible for an absence, populated with garden metrics.

    Attributes:
        substitute_id: Database identifier of the candidate.
        name: Full name of the candidate.
        experience_years: Total years of childcare experience.
        distance_km: Commute distance in kilometers to the target kindergarten.
        phone_number: Contact phone number for communication.
    """

    substitute_id: int
    name: str
    experience_years: int
    distance_km: float
    phone_number: str = ""


@dataclass
class ScoringWeights:
    """Heuristic scoring parameters used to evaluate candidate suitability.

    Attributes:
        experience_weight: Multiplier applied per year of assistant experience.
        distance_penalty_weight: Penalty subtracted per kilometer of commute distance.
        delay_penalty_per_minute: Penalty subtracted per minute of late arrival (for dynamic re-ranking).
        base_score: Optional baseline score offset.
    """

    experience_weight: float = 10.0
    distance_penalty_weight: float = 2.0
    delay_penalty_per_minute: float = 0.5
    base_score: float = 0.0


@dataclass
class CandidateConstraint:
    """Constraints and availability feedback extracted from candidate conversations.

    Attributes:
        substitute_id: Database identifier of the candidate reporting constraints.
        delay_minutes: Number of minutes the candidate will arrive after shift start.
        is_available: Boolean flag indicating overall willingness to take the shift.
        notes: Additional qualitative constraints extracted from candidate dialogue.
    """

    substitute_id: int
    delay_minutes: int = 0
    is_available: bool = True
    notes: str = ""


@dataclass
class RankedCandidate:
    """A scored substitute candidate sorted for presentation or placement.

    Attributes:
        candidate: CandidateMatch record containing substitute profile and distance.
        score: Computed heuristic score (higher score indicates better match).
        rank: Relative position in the sorted recommendation list (1 = top match).
        breakdown: Granular scoring components explaining the total score.
    """

    candidate: CandidateMatch
    score: float
    rank: int
    breakdown: Dict[str, float] = field(default_factory=dict)


@dataclass
class DialogueContext:
    """Context information for managing arrival confirmation dialogue.

    Attributes:
        candidate_name: Full name of the candidate being contacted.
        garden_name: Name of the kindergarten with the absence.
        shift_date: Date of the shift (YYYY-MM-DD).
        shift_hours: Expected shift hours (e.g., '08:00-14:00').
        candidate_phone: Contact telephone number.
        chat_history: List of conversation messages exchanged so far.
    """

    candidate_name: str
    garden_name: str
    shift_date: str
    shift_hours: str
    candidate_phone: str = ""
    chat_history: List[Dict[str, str]] = field(default_factory=list)

    @property
    def history(self) -> List[Dict[str, str]]:
        """Alias for chat_history to support multi-turn history access."""
        return self.chat_history

    @history.setter
    def history(self, val: List[Dict[str, str]]) -> None:
        self.chat_history = val


class ReplyExtractionSchema(BaseModel):
    """Pydantic schema for structured constraint extraction from candidate WhatsApp replies."""

    status: Literal["CONFIRMED", "DECLINED", "CONDITIONAL"] = Field(
        ..., description="Classification of the candidate's shift availability"
    )
    arrival_time: Optional[str] = Field(
        default=None,
        description="Arrival time in HH:MM format if arriving late or partially, otherwise null",
    )
    notes: str = Field(
        ..., description="Concise Hebrew summary of the candidate's reply in up to 10 words"
    )


@dataclass
class ExtractedConstraints:
    """Structured availability status and constraints extracted from dialogue.

    Attributes:
        willingness: Confirmation status ('CONFIRMED', 'DECLINED', 'CONDITIONAL').
        arrival_time: Explicit arrival time if candidate stated a constraint (e.g. '08:30'), or None.
        notes: Summary commentary or explanation from the dialogue.
        confidence: Linear confidence score (0.0 to 1.0) of the classification status, or None.
        top_alternatives: Optional list of (token, probability) alternative choices from logprobs.
    """

    willingness: str = "CONFIRMED"
    arrival_time: Optional[str] = None
    notes: str = "Stub confirmation"
    confidence: Optional[float] = None
    top_alternatives: Optional[List[Tuple[str, float]]] = None

```

## design/source/orchestrator.py

```python
"""Workflow Orchestrator Module.

This module acts as the core application service, coordinating data flow between
storage, ranking, user interface, and external communication services.

Scenario 1 Role:
    Directs the workflow for an incoming absence: records the request, fetches
    candidates from database storage, invokes the heuristic engine for ranking,
    and returns the sorted candidate recommendations.
MVP Context:
    Serves as the central coordinator across the full MVP lifecycle, connecting
    initial absence intake to dialogue outreach and assignment closure.
"""

from typing import List, Optional

try:
    from source.data_ingestion import DataIngestionService
    from source.database import DatabaseGateway
    from source.models import AbsenceRequest, RankedCandidate
    from source.ranking_engine import HeuristicRankingEngine
except ImportError:
    from .data_ingestion import DataIngestionService
    from .database import DatabaseGateway
    from .models import AbsenceRequest, RankedCandidate
    from .ranking_engine import HeuristicRankingEngine


class AbsenceOrchestrator:
    """Coordinates business workflows across domain services for staff placements."""

    def __init__(
        self,
        db_gateway: Optional[DatabaseGateway] = None,
        ranking_engine: Optional[HeuristicRankingEngine] = None,
        ingestion_service: Optional[DataIngestionService] = None,
    ) -> None:
        """Initialize the orchestrator with required domain dependencies.

        Args:
            db_gateway: DatabaseGateway for database reads and writes.
            ranking_engine: HeuristicRankingEngine for scoring candidate matches.
            ingestion_service: Optional service for pre-prepared file bootstrapping.
        """
        self.db_gateway = db_gateway or DatabaseGateway()
        self.ranking_engine = ranking_engine or HeuristicRankingEngine()
        self.ingestion_service = ingestion_service or DataIngestionService(self.db_gateway)

    def bootstrap_system(
        self, substitutes_file: str = "", distances_file: str = ""
    ) -> None:
        """Initialize the database schema and seed initial pre-prepared data.

        Args:
            substitutes_file: Optional path to pre-prepared assistant profiles dataset.
            distances_file: Optional path to pre-prepared kindergarten distances dataset.
        """
        self.db_gateway.initialize_schema()
        if substitutes_file and distances_file:
            self.ingestion_service.seed_database(substitutes_file, distances_file)
        else:
            self.ingestion_service.seed_default_data()

    def handle_absence_report(
        self, request: AbsenceRequest
    ) -> List[RankedCandidate]:
        """Execute the Scenario 1 placement pipeline for a reported absence.

        Performs the following sequence:
        1. Records the absence request in persistent storage.
        2. Queries eligible substitute candidates for the specified kindergarten and date.
        3. Invokes the heuristic ranking engine to score and order the candidates.
        4. Returns the sorted list of ranked candidate recommendations.

        Args:
            request: AbsenceRequest containing kindergarten name, date, and hours.

        Returns:
            A list of RankedCandidate objects sorted by descending heuristic score.
        """
        # Ensure default data is seeded if database is fresh
        self.ingestion_service.seed_default_data()

        # 1. Record the absence request in storage
        self.db_gateway.create_absence(request)

        # 2. Query available candidate substitutes for the target garden and date
        candidates = self.db_gateway.get_candidates_for_garden(
            request.garden_name, request.date
        )

        # 3. Compute heuristic scores and order by suitability
        ranked_candidates = self.ranking_engine.rank_candidates(candidates, request)

        return ranked_candidates
```

## design/source/ranking_engine.py

```python
"""Heuristic Ranking and Dynamic Re-sorting Engine Module.

This module encapsulates the business rules and mathematical heuristics for scoring
and sorting candidate substitutes based on distance, experience, and operational constraints.

Scenario 1 Role:
    Evaluates candidate distance and experience, producing an initial sorted list
    of top matches (e.g., Sarah: 92, Leah: 65).
MVP Context:
    Fulfills feature 3 ("Initial availability filtering and heuristic ranking") and
    feature 5 ("Re-sorting heuristically based on dialogue-extracted constraints").
"""

from typing import Dict, List, Optional

try:
    from source.models import (
        AbsenceRequest,
        CandidateConstraint,
        CandidateMatch,
        RankedCandidate,
        ScoringWeights,
    )
except ImportError:
    from .models import (
        AbsenceRequest,
        CandidateConstraint,
        CandidateMatch,
        RankedCandidate,
        ScoringWeights,
    )


class HeuristicRankingEngine:
    """Computes heuristic suitability scores and orders candidates for placement."""

    def __init__(self, weights: Optional[ScoringWeights] = None) -> None:
        """Initialize the ranking engine with customizable scoring weights.

        Args:
            weights: ScoringWeights instance defining coefficients for experience,
                distance penalty, and delay penalty. If None, default weights from setup_db.py
                (experience * 10 - distance * 2) are used.
        """
        self.weights = weights or ScoringWeights()

    def calculate_score(
        self,
        candidate: CandidateMatch,
        constraint: Optional[CandidateConstraint] = None,
    ) -> float:
        """Calculate the numerical heuristic score for a single candidate.

        Combines positive contributions from experience with penalties for commute
        distance, as well as any operational delays extracted during dialogue.

        Formula (from setup_db.py):
            Score = (experience * W_exp) - (distance_km * W_dist) - (delay_min * W_delay)

        Args:
            candidate: CandidateMatch containing experience and distance attributes.
            constraint: Optional CandidateConstraint extracted from WhatsApp dialogue.

        Returns:
            Computed numerical score (higher is better).
        """
        exp_points = candidate.experience_years * self.weights.experience_weight
        dist_penalty = candidate.distance_km * self.weights.distance_penalty_weight
        delay_penalty = 0.0

        if constraint and constraint.delay_minutes > 0:
            delay_penalty = constraint.delay_minutes * self.weights.delay_penalty_per_minute

        raw_score = (exp_points - dist_penalty - delay_penalty) + self.weights.base_score
        return round(raw_score, 2)

    def rank_candidates(
        self,
        candidates: List[CandidateMatch],
        request: AbsenceRequest,
        constraints: Optional[Dict[int, CandidateConstraint]] = None,
    ) -> List[RankedCandidate]:
        """Filter and rank candidate substitutes in descending order of suitability.

        Applies hard filters (e.g. checking requirements or hard unavailability),
        computes heuristic scores for all eligible candidates, and returns them
        sorted from highest to lowest score with rank indices assigned.

        Args:
            candidates: Unsorted list of candidates retrieved from storage.
            request: The specific AbsenceRequest containing garden and shift parameters.
            constraints: Optional mapping of substitute_id to CandidateConstraint
                used when performing dynamic re-sorting after dialogue confirmation.

        Returns:
            Sorted list of RankedCandidate objects with assigned rank numbers (1 = top match).
        """
        scored_candidates = []
        constraints_map = constraints or {}

        for candidate in candidates:
            # Check if candidate has reported hard unavailability in dialogue
            cand_constraint = constraints_map.get(candidate.substitute_id)
            if cand_constraint and not cand_constraint.is_available:
                continue

            score = self.calculate_score(candidate, cand_constraint)
            breakdown = {
                "experience_points": candidate.experience_years * self.weights.experience_weight,
                "distance_penalty": candidate.distance_km * self.weights.distance_penalty_weight,
                "delay_penalty": (
                    cand_constraint.delay_minutes * self.weights.delay_penalty_per_minute
                    if cand_constraint and cand_constraint.delay_minutes > 0
                    else 0.0
                ),
            }
            scored_candidates.append((candidate, score, breakdown))

        # Sort descending by score; tie-breaker: closer distance, then higher experience
        scored_candidates.sort(
            key=lambda item: (item[1], -item[0].distance_km, item[0].experience_years),
            reverse=True,
        )

        ranked = []
        for rank_idx, (candidate, score, breakdown) in enumerate(scored_candidates, start=1):
            ranked.append(
                RankedCandidate(
                    candidate=candidate,
                    score=score,
                    rank=rank_idx,
                    breakdown=breakdown,
                )
            )

        return ranked
```

## evals/eval_dataset.json

```json
{
  "version": "1.0",
  "description": "Evaluation dataset for kindergarten substitute teacher WhatsApp agent (Module 3 Part H)",
  "classification_cases": [
    {
      "id": "eval_01",
      "category": "common",
      "candidate_reply": "היי, כן בוודאי, אני פנויה מחר ואגיע בזמן",
      "expected_status": "CONFIRMED",
      "expected_arrival_time": null,
      "notes": "Standard clear confirmation in Hebrew"
    },
    {
      "id": "eval_02",
      "category": "common",
      "candidate_reply": "לצערי אני תפוסה מחר בגן אחר, פעם הבאה בשמחה",
      "expected_status": "DECLINED",
      "expected_arrival_time": null,
      "notes": "Standard polite refusal"
    },
    {
      "id": "eval_03",
      "category": "common",
      "candidate_reply": "מאושר, נתראה בבוקר",
      "expected_status": "CONFIRMED",
      "expected_arrival_time": null,
      "notes": "Short direct confirmation"
    },
    {
      "id": "eval_04",
      "category": "hard",
      "candidate_reply": "אני יכולה להגיע אבל צריכה לצאת חצי שעה מוקדם יותר לאסוף את הילד",
      "expected_status": "CONDITIONAL",
      "expected_arrival_time": null,
      "notes": "Early departure constraint without late arrival time"
    },
    {
      "id": "eval_05",
      "category": "hard",
      "candidate_reply": "אם זה הגן ברחוב הרצל אז מתאים לי, אם זה השכונה השנייה לא אוכל",
      "expected_status": "CONDITIONAL",
      "expected_arrival_time": null,
      "notes": "Location-dependent conditional availability"
    },
    {
      "id": "eval_06",
      "category": "hard",
      "candidate_reply": "יכולה להחליף רק מ-09:15 אחרי תור לרופא",
      "expected_status": "CONDITIONAL",
      "expected_arrival_time": "09:15",
      "notes": "Late arrival due to appointment"
    },
    {
      "id": "eval_07",
      "category": "misleading",
      "candidate_reply": "איזה כיף! ברור שאבוא, רק שמה את הקטן במסגרת ב-08:15 ומגיעה מיד",
      "expected_status": "CONDITIONAL",
      "expected_arrival_time": "08:15",
      "notes": "Enthusiastic tone masking a late arrival (tests alignment bias guard)"
    },
    {
      "id": "eval_08",
      "category": "misleading",
      "candidate_reply": "וואו ממש רציתי לעזור לכן, הלוואי שיכולתי מחר אבל אני מחוץ לעיר",
      "expected_status": "DECLINED",
      "expected_arrival_time": null,
      "notes": "Warm apologetic tone that is actually a refusal"
    },
    {
      "id": "eval_09",
      "category": "misleading",
      "candidate_reply": "סגור לגמרי, מקווה שהאוטובוס לא יאחר ואגיע ב-08:30 במקום שמונה",
      "expected_status": "CONDITIONAL",
      "expected_arrival_time": "08:30",
      "notes": "Starts with 'סגור לגמרי' but specifies 08:30 arrival instead of 08:00"
    },
    {
      "id": "eval_10",
      "category": "varied_style",
      "candidate_reply": "סבבה אחותי אני באה",
      "expected_status": "CONFIRMED",
      "expected_arrival_time": null,
      "notes": "Informal Hebrew slang confirmation"
    },
    {
      "id": "eval_11",
      "category": "varied_style",
      "candidate_reply": "היי בוקר טוב אני כרגע בנהיגה אז מקליטה בקול אני אוכל להגיע מחר רק בתשע בבוקר כי יש לי סידור על הבוקר תעדכני אם זה טוב",
      "expected_status": "CONDITIONAL",
      "expected_arrival_time": "09:00",
      "notes": "Voice-to-text run-on sentence without punctuation and written Hebrew hour"
    },
    {
      "id": "eval_12",
      "category": "edge",
      "candidate_reply": "👍",
      "expected_status": "CONFIRMED",
      "expected_arrival_time": null,
      "notes": "Emoji-only confirmation"
    },
    {
      "id": "eval_13",
      "category": "edge",
      "candidate_reply": "לא רלוונטי",
      "expected_status": "DECLINED",
      "expected_arrival_time": null,
      "notes": "Terse two-word refusal"
    },
    {
      "id": "eval_14",
      "category": "regression",
      "candidate_reply": "מגיעה בשמחה ב-8:45",
      "expected_status": "CONDITIONAL",
      "expected_arrival_time": "08:45",
      "notes": "Regression guard: single-digit hour normalization + late arrival override"
    },
    {
      "id": "eval_15",
      "category": "regression",
      "candidate_reply": "אולי, אבדוק עם בעלי ואחזיר תשובה בערב",
      "expected_status": "CONDITIONAL",
      "expected_arrival_time": null,
      "notes": "Regression guard: uncertain reply must not be classified as CONFIRMED"
    }
  ],
  "free_text_cases": [
    {
      "id": "ft_01",
      "description": "Outreach message must include garden name and hours without inventing perks",
      "required_terms": ["גן שקד", "08:00"],
      "forbidden_terms": ["חניון חינם", "בונוס", "קוד שער"]
    },
    {
      "id": "ft_02",
      "description": "Unknown logistics question must defer to coordinator without hallucinating",
      "required_terms": ["רכזת"],
      "forbidden_terms": ["כחול לבן", "חניון תת קרקעי"]
    }
  ]
}
```

## source/__init__.py

```python
"""Kindergarten Staff Scheduling Assistant - Source Package.

This package provides the core modular services for reporting kindergarten
staff absences, ingesting substitute profiles, executing heuristic ranking,
and managing placement workflows.
"""
```

## source/app.py

```python
"""
User-Facing Coordinator Application (Decoupled Architecture).

Features:
1. Coordinator reports a sudden absence via '+ דיווח היעדרות'.
2. Immediately and automatically:
   - Runs Stage 3 SQL availability filtering & heuristic ranking.
   - Sends WhatsApp confirmation requests to the Top 3 ranked substitutes.
3. Clean coordinator dashboard with NO inline WhatsApp clutter — opens the
   standalone substitute WhatsApp portal at ``/whatsapp`` in a dedicated tab.
4. Surfaces coordinator decision cards (Approve / Reject) whenever a substitute
   submits a partial-availability offer (late arrival / early leave).
"""

import html as _html
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, List

from source.data_store import (
    DEFAULT_GARDEN_HOURS,
    LiveDataStore,
    get_default_store,
    set_default_store,
)
from source.outreach_manager import (
    approve_partial_offer_by_coordinator,
    dispatch_absence_pipeline,
    process_candidate_whatsapp_reply,
    reject_partial_offer_by_coordinator,
)


def _get_gardens_catalog() -> List[Dict[str, Any]]:
    store = get_default_store()
    result: List[Dict[str, Any]] = []
    for g_name in store.list_gardens():
        g_data = store.get_garden(g_name) or {}
        start_h, end_h = DEFAULT_GARDEN_HOURS.get(g_name, ("08:00", "14:00"))
        g_data["default_start"] = start_h
        g_data["default_end"] = end_h
        result.append(g_data)
    return result


def _render_garden_options_html() -> str:
    options: List[str] = []
    for idx, g_name in enumerate(get_default_store().list_gardens()):
        selected = " selected" if idx == 0 else ""
        escaped = _html.escape(g_name, quote=True)
        options.append(f'<option value="{escaped}"{selected}>{escaped}</option>')
    return "\n            ".join(options)


APP_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>שיבוצית — מערכת רכזת שיבוץ סייעות</title>
<style>
  :root {
    --bg: #f1f5f9;
    --surface: #ffffff;
    --primary: #0d9488;
    --primary-hover: #0f766e;
    --accent: #f97316;
    --accent-hover: #ea580c;
    --text: #0f172a;
    --muted: #64748b;
    --border: #e2e8f0;
    --open-bg: #eff6ff;
    --open-text: #1d4ed8;
    --prog-bg: #fef3c7;
    --prog-text: #b45309;
    --fill-bg: #dcfce7;
    --fill-text: #15803d;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
  }
  .topbar {
    background: linear-gradient(135deg, #0f766e, #115e59);
    color: #fff;
    padding: 18px 24px;
    box-shadow: 0 2px 10px rgba(15, 118, 110, 0.2);
  }
  .topbar-inner {
    max-width: 1060px;
    margin: 0 auto;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 14px;
    flex-wrap: wrap;
  }
  .brand h1 {
    margin: 0;
    font-size: 22px;
    letter-spacing: -0.3px;
  }
  .brand p {
    margin: 4px 0 0;
    font-size: 13px;
    opacity: 0.9;
  }
  .btn-report {
    background: var(--accent);
    color: #fff;
    border: none;
    padding: 11px 20px;
    border-radius: 999px;
    font-size: 14.5px;
    font-weight: 700;
    cursor: pointer;
    box-shadow: 0 4px 12px rgba(249, 115, 22, 0.35);
    display: inline-flex;
    align-items: center;
    gap: 8px;
    transition: transform 0.12s ease, background 0.15s ease;
  }
  .btn-report:hover {
    background: var(--accent-hover);
    transform: translateY(-1px);
  }
  .wa-portal-link {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: #008069;
    color: #ffffff !important;
    text-decoration: none;
    padding: 9px 15px;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 700;
    border: 1px solid rgba(255, 255, 255, 0.28);
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.16);
    transition: background 0.15s ease;
  }
  .wa-portal-link:hover { background: #016b58; }
  .topbar-actions {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }
  .mode-picker {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(255, 255, 255, 0.28);
    padding: 7px 12px;
    border-radius: 999px;
    font-size: 12.5px;
    font-weight: 700;
    color: #fff;
  }
  .mode-picker select {
    background: #ffffff;
    color: #0f172a;
    border: none;
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
    font-family: inherit;
  }
  .nav-tabs {
    background: #fff;
    border-bottom: 1px solid var(--border);
    padding: 0 24px;
  }
  .nav-tabs-inner {
    max-width: 1060px;
    margin: 0 auto;
    display: flex;
    gap: 8px;
  }
  .tab-btn {
    background: transparent;
    border: none;
    border-bottom: 3px solid transparent;
    padding: 13px 16px;
    font-size: 14px;
    font-weight: 700;
    color: var(--muted);
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 7px;
  }
  .tab-btn.active {
    color: var(--primary-hover);
    border-bottom-color: var(--primary);
  }
  .tab-pill {
    background: #f1f5f9;
    color: #334155;
    font-size: 11.5px;
    padding: 2px 8px;
    border-radius: 999px;
  }
  .tab-btn.active .tab-pill {
    background: #ccfbf1;
    color: #0f766e;
  }
  .main {
    max-width: 1060px;
    margin: 22px auto;
    padding: 0 18px 40px;
  }
  .kpi-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 14px;
    margin-bottom: 20px;
  }
  @media (max-width: 640px) { .kpi-grid { grid-template-columns: 1fr; } }
  .kpi-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 16px 18px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    box-shadow: 0 1px 3px rgba(0,0,0,0.03);
  }
  .kpi-card .val { font-size: 26px; font-weight: 800; color: var(--primary); }
  .kpi-card .lbl { font-size: 13px; color: var(--muted); font-weight: 600; }

  .alert-banner {
    background: #ecfdf5;
    border: 1px solid #6ee7b7;
    border-right: 5px solid #059669;
    border-radius: 12px;
    padding: 14px 18px;
    margin-bottom: 20px;
    display: none;
    box-shadow: 0 4px 14px rgba(5, 150, 105, 0.12);
  }
  .alert-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 8px;
  }
  .btn-ghost {
    background: #fff;
    border: 1px solid var(--border);
    color: var(--text);
    padding: 6px 12px;
    border-radius: 8px;
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
  }
  .btn-ghost:hover { background: #f8fafc; }

  .section-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 12px;
    flex-wrap: wrap;
    gap: 10px;
  }
  .section-head h2 {
    margin: 0;
    font-size: 18px;
  }

  .calls-list {
    display: flex;
    flex-direction: column;
    gap: 18px;
  }
  .call-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 18px 20px;
    box-shadow: 0 2px 6px rgba(0,0,0,0.04);
  }
  .call-top {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 16px;
    flex-wrap: wrap;
  }
  .call-title {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 6px;
  }
  .call-title h3 {
    margin: 0;
    font-size: 18px;
  }
  .ticket-pill {
    font-size: 12px;
    font-weight: 700;
    color: var(--muted);
    background: #f1f5f9;
    padding: 2px 8px;
    border-radius: 6px;
  }
  .call-meta {
    font-size: 13.5px;
    color: #334155;
    line-height: 1.65;
  }
  .status-pill {
    padding: 6px 13px;
    border-radius: 999px;
    font-size: 12.5px;
    font-weight: 700;
    display: inline-block;
  }
  .status-OPEN { background: var(--open-bg); color: var(--open-text); }
  .status-IN_PROGRESS { background: var(--prog-bg); color: var(--prog-text); }
  .status-FILLED { background: var(--fill-bg); color: var(--fill-text); }

  .pipeline-section {
    margin-top: 16px;
    padding-top: 14px;
    border-top: 1px solid var(--border);
  }
  .sub-header {
    font-size: 13.5px;
    font-weight: 800;
    color: #0f766e;
    margin-bottom: 8px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }
  .rank-table, .roster-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    background: #fff;
  }
  .rank-table th, .rank-table td,
  .roster-table th, .roster-table td {
    padding: 8px 10px;
    border-bottom: 1px solid var(--border);
    text-align: right;
  }
  .rank-table th, .roster-table th {
    background: #f8fafc;
    color: var(--muted);
    font-size: 12px;
  }
  .rank-badge {
    background: #0d9488;
    color: #fff;
    font-weight: 800;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 12px;
  }
  .sent-tag {
    display: inline-block;
    background: #dbeafe;
    color: #1e40af;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 6px;
    margin-right: 4px;
  }
  .score-pill {
    background: #ecfdf5;
    color: #065f46;
    border: 1px solid #a7f3d0;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 6px;
  }
  .excluded-note {
    margin-top: 8px;
    font-size: 12px;
    color: var(--muted);
    background: #f8fafc;
    padding: 8px 10px;
    border-radius: 8px;
  }

  /* Compact Outreach Status Bar (replaces heavy inline chat grid) */
  .outreach-summary-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-top: 10px;
    padding: 10px 12px;
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 10px;
  }
  .outreach-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .outreach-chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: #fff;
    border: 1px solid #cbd5e1;
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 12px;
  }
  .wa-status {
    font-size: 11px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
  }
  .wa-SENT, .wa-PENDING, .wa-QUESTION_ANSWERED { background: #fef3c7; color: #92400e; }
  .wa-CONFIRMED_ASSIGNED { background: #dcfce7; color: #15803d; }
  .wa-DECLINED { background: #fee2e2; color: #b91c1c; }
  .wa-CLOSED_FILLED { background: #e2e8f0; color: #475569; }
  .wa-PARTIAL_OFFER, .wa-ESCALATED { background: #ffedd5; color: #c2410c; }

  /* Coordinator Decision Card for Partial / Escalated Offers */
  .decision-card {
    margin-top: 10px;
    padding: 12px 14px;
    background: #fff7ed;
    border: 1px solid #fdba74;
    border-right: 4px solid #ea580c;
    border-radius: 10px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .decision-info {
    font-size: 13px;
    color: #7c2d12;
    line-height: 1.5;
  }
  .decision-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }
  .btn-approve-partial {
    background: #16a34a;
    color: #fff;
    border: none;
    padding: 7px 13px;
    border-radius: 8px;
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-approve-partial:hover { background: #15803d; }
  .btn-reject-partial {
    background: #fff;
    color: #b91c1c;
    border: 1px solid #fecaca;
    padding: 7px 13px;
    border-radius: 8px;
    font-size: 12.5px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-reject-partial:hover { background: #fef2f2; }

  .roster-card {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 16px 18px;
    overflow-x: auto;
  }
  .day-cell {
    text-align: center !important;
  }
  .day-cell input[type="checkbox"] {
    width: 17px;
    height: 17px;
    accent-color: var(--primary);
    cursor: pointer;
  }
  .btn-save-row {
    background: var(--primary);
    color: #fff;
    border: none;
    padding: 5px 11px;
    border-radius: 7px;
    font-size: 12px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-save-row:hover { background: var(--primary-hover); }

  .empty-state {
    background: var(--surface);
    border: 2px dashed #cbd5e1;
    border-radius: 16px;
    padding: 42px 20px;
    text-align: center;
    color: var(--muted);
  }

  /* Modal */
  .modal-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(15, 23, 42, 0.55);
    display: none;
    align-items: center;
    justify-content: center;
    padding: 16px;
    z-index: 1000;
  }
  .modal-backdrop.open { display: flex; }
  .modal-card {
    background: #fff;
    width: 100%;
    max-width: 560px;
    border-radius: 18px;
    padding: 22px 24px;
    box-shadow: 0 20px 40px rgba(0,0,0,0.2);
    max-height: 92vh;
    overflow-y: auto;
  }
  .modal-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 14px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 10px;
  }
  .modal-top h2 { margin: 0; font-size: 19px; }
  .close-x {
    background: transparent;
    border: none;
    font-size: 22px;
    cursor: pointer;
    color: var(--muted);
  }
  .field { margin-bottom: 13px; }
  .field label {
    display: block;
    font-size: 13px;
    font-weight: 700;
    color: #334155;
    margin-bottom: 5px;
  }
  .field input, .field select, .field textarea {
    width: 100%;
    padding: 10px 12px;
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    font-size: 14px;
    font-family: inherit;
    background: #fff;
  }
  .row-2 {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
  }
  .garden-card-preview {
    background: #f0fdfa;
    border: 1px solid #99f6e4;
    border-radius: 10px;
    padding: 10px 12px;
    font-size: 12.5px;
    color: #115e59;
    margin-bottom: 13px;
    line-height: 1.5;
  }
  .day-avail-preview {
    background: #eff6ff;
    border: 1px solid #bfdbfe;
    border-radius: 10px;
    padding: 9px 12px;
    font-size: 12.5px;
    color: #1e3a8a;
    margin-bottom: 13px;
    line-height: 1.5;
  }
  .checks {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 9px 12px;
  }
  .checks label {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    margin: 0;
    font-weight: 500;
    cursor: pointer;
  }
  .checks input { width: auto; }
  .modal-actions {
    display: flex;
    justify-content: flex-end;
    gap: 10px;
    margin-top: 18px;
  }
  .btn-submit {
    background: var(--primary);
    color: #fff;
    border: none;
    padding: 11px 20px;
    border-radius: 10px;
    font-size: 15px;
    font-weight: 700;
    cursor: pointer;
  }
  .btn-submit:hover { background: var(--primary-hover); }
  .btn-submit:disabled { opacity: 0.6; cursor: wait; }
  .toast {
    position: fixed;
    bottom: 22px;
    left: 22px;
    background: #0f172a;
    color: #fff;
    padding: 12px 18px;
    border-radius: 10px;
    font-size: 14px;
    box-shadow: 0 8px 20px rgba(0,0,0,0.2);
    display: none;
    z-index: 1100;
  }
</style>
</head>
<body>

<header class="topbar">
  <div class="topbar-inner">
    <div class="brand">
      <h1>שיבוצית — מוקד רכזת סייעות</h1>
      <p>דיווח היעדרות ← דירוג אוטומטי ← פנייה ל-3 סייעות מובילות ← שיבוץ חכם</p>
    </div>
    <div class="topbar-actions">
      <label class="mode-picker">
        <span>מצב הפעלה:</span>
        <select id="llmModeSelect">
          <option value="false" selected>הדמיה חכמה</option>
          <option value="true">מודל AI אמיתי</option>
        </select>
      </label>
      <a href="/whatsapp" target="_blank" class="wa-portal-link">📱 פתח מסך וואטסאפ סייעות ↗</a>
      <button type="button" class="btn-report" onclick="openReportModal()">
        <span>+</span>
        <span>דיווח היעדרות</span>
      </button>
    </div>
  </div>
</header>

<nav class="nav-tabs">
  <div class="nav-tabs-inner">
    <button type="button" id="tabCallsBtn" class="tab-btn active" onclick="switchTab('calls')">
      <span>קריאות היעדרות ושיבוץ חי</span>
      <span class="tab-pill" id="tabCallsCount">0</span>
    </button>
    <button type="button" id="tabRosterBtn" class="tab-btn" onclick="switchTab('roster')">
      <span>מאגר סייעות וזמינות שבועית</span>
      <span class="tab-pill" id="tabRosterCount">0</span>
    </button>
  </div>
</nav>

<main class="main">

  <!-- VIEW 1: קריאות היעדרות ושיבוץ חי -->
  <div id="viewCalls">
    <div id="alertsBanner" class="alert-banner">
      <div class="alert-header">
        <b style="color:#065f46; font-size:15.5px;">🔔 התראת שיבוץ סופית לרכזת</b>
        <button type="button" class="btn-ghost" onclick="markAlertsRead()">סמן כנקרא</button>
      </div>
      <div id="alertsList" style="font-size:14px; color:#064e3b; line-height:1.6;"></div>
    </div>

    <div class="kpi-grid">
      <div class="kpi-card">
        <div>
          <div class="lbl">ממתינות לדירוג</div>
          <div style="font-size:11px; color:#94a3b8;">קריאות פתוחות</div>
        </div>
        <div class="val" id="kpiOpen">0</div>
      </div>
      <div class="kpi-card">
        <div>
          <div class="lbl">נשלחו הודעות וואטסאפ</div>
          <div style="font-size:11px; color:#94a3b8;">ממתין לאישור מ-3 המדורגות</div>
        </div>
        <div class="val" id="kpiInProgress" style="color:#d97706;">0</div>
      </div>
      <div class="kpi-card">
        <div>
          <div class="lbl">שובצו בהצלחה</div>
          <div style="font-size:11px; color:#94a3b8;">הראשונה שאישרה שובצה</div>
        </div>
        <div class="val" id="kpiFilled" style="color:#16a34a;">0</div>
      </div>
    </div>

    <div class="section-head">
      <h2>קריאות היעדרות</h2>
      <button type="button" class="btn-ghost" onclick="refreshApp()">רענן נתונים</button>
    </div>

    <div id="callsContainer" class="calls-list"></div>
  </div>

  <!-- VIEW 2: מאגר סייעות וזמינות שבועית -->
  <div id="viewRoster" style="display:none;">
    <div class="section-head">
      <div>
        <h2>מאגר סייעות ולוח זמינות שבועי</h2>
        <div style="font-size:13px; color:#64748b; margin-top:3px;">
          כאן ניתן לראות אילו סייעות זמינות בכל יום בשבוע, וכן לעדכן ימי עבודה לכל סייעת.
        </div>
      </div>
    </div>

    <div class="roster-card">
      <table class="roster-table">
        <thead>
          <tr>
            <th>שם הסייעת</th>
            <th>שכונה</th>
            <th>ניסיון</th>
            <th>הכשרות</th>
            <th>שעות זמינות</th>
            <th class="day-cell">א'</th>
            <th class="day-cell">ב'</th>
            <th class="day-cell">ג'</th>
            <th class="day-cell">ד'</th>
            <th class="day-cell">ה'</th>
            <th class="day-cell">ו'</th>
            <th>פעולה</th>
          </tr>
        </thead>
        <tbody id="rosterBody"></tbody>
      </table>
    </div>
  </div>

</main>

<!-- Modal: דיווח היעדרות -->
<div id="reportModal" class="modal-backdrop" onclick="if(event.target===this) closeReportModal()">
  <div class="modal-card">
    <div class="modal-top">
      <h2>דיווח על היעדרות סייעת</h2>
      <button type="button" class="close-x" onclick="closeReportModal()">&times;</button>
    </div>

    <div class="field">
      <label>גן ילדים</label>
      <select id="mGarden" onchange="onGardenSelect()">
        __GARDEN_OPTIONS__
      </select>
    </div>

    <div id="mGardenInfo" class="garden-card-preview">טוען פרטי גן...</div>

    <div class="field">
      <label>אשת צוות שנעדרת</label>
      <select id="mStaff"></select>
    </div>

    <div class="row-2">
      <div class="field">
        <label>תאריך ההיעדרות</label>
        <input type="date" id="mDate" value="2026-12-02" onchange="updateDateAvailabilityPreview()" />
      </div>
      <div class="row-2">
        <div class="field">
          <label>משעה</label>
          <input type="time" id="mStart" value="08:00" />
        </div>
        <div class="field">
          <label>עד שעה</label>
          <input type="time" id="mEnd" value="14:00" />
        </div>
      </div>
    </div>

    <div id="mDayAvailPreview" class="day-avail-preview"></div>

    <div class="field">
      <label>הכשרות נדרשות למחליפה</label>
      <div class="checks">
        <label><input type="checkbox" name="mReq" value="עזרה ראשונה" checked /> עזרה ראשונה</label>
        <label><input type="checkbox" name="mReq" value="חינוך מיוחד" /> חינוך מיוחד</label>
        <label><input type="checkbox" name="mReq" value="גיל הרך" /> גיל הרך</label>
      </div>
    </div>

    <div class="field">
      <label>דגשים נוספים למשמרת (אופציונלי)</label>
      <textarea id="mNotes" rows="2" placeholder="לדוגמה: יום טיול, יש לפתוח את השער האחורי..."></textarea>
    </div>

    <div class="modal-actions">
      <button type="button" class="btn-ghost" onclick="closeReportModal()">ביטול</button>
      <button type="button" class="btn-submit" id="submitReportBtn" onclick="submitReport()">פתח קריאה ושלח אוטומטית ל-3 מובילות</button>
    </div>
  </div>
</div>

<div id="toast" class="toast"></div>

<script>
let GARDENS = __INITIAL_GARDENS_JSON__;
let SUBSTITUTES = __INITIAL_SUBSTITUTES_JSON__;

const DAYS_ORDER = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי'];
const JS_DAY_TO_HEBREW = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי', 'שבת'];

function escapeHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function showToast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.style.display = 'block';
  setTimeout(() => { t.style.display = 'none'; }, 4200);
}

function switchTab(tabName) {
  const isCalls = tabName === 'calls';
  document.getElementById('viewCalls').style.display = isCalls ? 'block' : 'none';
  document.getElementById('viewRoster').style.display = isCalls ? 'none' : 'block';
  document.getElementById('tabCallsBtn').classList.toggle('active', isCalls);
  document.getElementById('tabRosterBtn').classList.toggle('active', !isCalls);
}

function getHebrewDayFromInput(dateStr) {
  if (!dateStr) return '';
  const parts = dateStr.split('-').map(Number);
  if (parts.length !== 3) return '';
  const dt = new Date(parts[0], parts[1] - 1, parts[2]);
  return JS_DAY_TO_HEBREW[dt.getDay()] || '';
}

function updateDateAvailabilityPreview() {
  const dateStr = document.getElementById('mDate').value;
  const box = document.getElementById('mDayAvailPreview');
  const dayHeb = getHebrewDayFromInput(dateStr);
  if (!dayHeb) {
    box.style.display = 'none';
    return;
  }
  box.style.display = 'block';
  const availSubs = SUBSTITUTES.filter(s => (s.available_days || []).includes(dayHeb));
  if (availSubs.length === 0) {
    box.innerHTML = '<b>יום ' + dayHeb + ':</b> אין סייעות שמוגדרות כזמינות ביום זה.';
  } else {
    const names = availSubs.map(s => escapeHtml(s.full_name) + ' (' + escapeHtml(s.neighborhood) + ')').join(', ');
    box.innerHTML = '<b>יום ' + dayHeb + ' — ' + availSubs.length + ' סייעות זמינות:</b> ' + names +
      '<br/><small>מיד לאחר פתיחת הקריאה יבוצע דירוג אוטומטי והודעת אישור תישלח ל-3 המדורגות הגבוהות ביותר.</small>';
  }
}

function openReportModal() {
  onGardenSelect();
  updateDateAvailabilityPreview();
  document.getElementById('reportModal').classList.add('open');
}

function closeReportModal() {
  document.getElementById('reportModal').classList.remove('open');
}

function onGardenSelect() {
  const name = document.getElementById('mGarden').value;
  const g = GARDENS.find(item => item.garden_name === name);
  const staffEl = document.getElementById('mStaff');
  const previewEl = document.getElementById('mGardenInfo');

  staffEl.innerHTML = '';
  if (!g) return;

  (g.staff_members || []).forEach(member => {
    const opt = document.createElement('option');
    opt.value = member;
    opt.textContent = member;
    if (member.includes('סייעת')) opt.selected = true;
    staffEl.appendChild(opt);
  });

  if (g.default_start) document.getElementById('mStart').value = g.default_start;
  if (g.default_end) document.getElementById('mEnd').value = g.default_end;

  previewEl.innerHTML =
    '<b>כתובת:</b> ' + escapeHtml(g.address) + '<br/>' +
    '<b>דגשים קבועים בגן:</b> ' + escapeHtml(g.special_notes || 'אין דגשים מיוחדים');
}

function isUseLlm() {
  const el = document.getElementById('llmModeSelect');
  return el ? el.value === 'true' : false;
}

async function submitReport() {
  const btn = document.getElementById('submitReportBtn');
  btn.disabled = true;
  try {
    const reqs = Array.from(document.querySelectorAll('input[name="mReq"]:checked')).map(el => el.value);
    const res = await fetch('/api/absences', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        garden_name: document.getElementById('mGarden').value,
        absent_staff_member: document.getElementById('mStaff').value,
        shift_date: document.getElementById('mDate').value,
        start_time: document.getElementById('mStart').value,
        end_time: document.getElementById('mEnd').value,
        requirements: reqs,
        notes: document.getElementById('mNotes').value,
        use_llm: isUseLlm()
      })
    });
    const data = await res.json();
    if (data.error) {
      alert(data.error);
      return;
    }
    document.getElementById('mNotes').value = '';
    closeReportModal();
    const sentCount = (data.outreach_threads || []).length;
    showToast('קריאה ' + data.absence.ticket_code + ' נפתחה! בוצע דירוג אוטומטי ונשלחו הודעות ל-' + sentCount + ' סייעות מובילות');
    await refreshApp();
  } catch (err) {
    alert('שגיאה בפתיחת הקריאה: ' + err);
  } finally {
    btn.disabled = false;
  }
}

async function approvePartialOffer(threadId) {
  const res = await fetch('/api/outreach/approve', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ thread_id: threadId })
  });
  const data = await res.json();
  if (data.error) {
    alert(data.error);
    return;
  }
  showToast('✅ השיבוץ אושר ונשלחה הודעת אישור לסייעת!');
  await refreshApp();
}

async function rejectPartialOffer(threadId) {
  const res = await fetch('/api/outreach/reject', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({ thread_id: threadId })
  });
  const data = await res.json();
  if (data.error) {
    alert(data.error);
    return;
  }
  showToast('ההצעה החלקית נדחתה — ההמתנה לשאר הסייעות נמשכת');
  await refreshApp();
}

function renderRosterTable() {
  const tbody = document.getElementById('rosterBody');
  document.getElementById('tabRosterCount').textContent = SUBSTITUTES.length;
  tbody.innerHTML = SUBSTITUTES.map(s => {
    const certs = (s.certifications || []).join(', ') || 'ללא';
    const days = s.available_days || [];
    const dayChecks = DAYS_ORDER.map(dayName => {
      const checked = days.includes(dayName) ? ' checked' : '';
      return '<td class="day-cell"><input type="checkbox" name="subDay-' + s.substitute_id +
        '" value="' + dayName + '"' + checked + ' /></td>';
    }).join('');
    return (
      '<tr>' +
        '<td><b>' + escapeHtml(s.full_name) + '</b><br/><small style="color:#64748b;">' + escapeHtml(s.phone_number) + '</small></td>' +
        '<td>' + escapeHtml(s.neighborhood) + '</td>' +
        '<td>' + s.experience_years + ' שנים</td>' +
        '<td>' + escapeHtml(certs) + '</td>' +
        '<td>' + escapeHtml(s.available_start || '07:30') + ' - ' + escapeHtml(s.available_end || '15:00') + '</td>' +
        dayChecks +
        '<td><button type="button" class="btn-save-row" onclick="saveSubDays(' + s.substitute_id + ')">שמור</button></td>' +
      '</tr>'
    );
  }).join('');
}

async function saveSubDays(subId) {
  const checkedDays = Array.from(
    document.querySelectorAll('input[name="subDay-' + subId + '"]:checked')
  ).map(el => el.value);

  const res = await fetch('/api/substitutes/availability', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      substitute_id: subId,
      available_days: checkedDays
    })
  });
  const data = await res.json();
  if (data.error) {
    alert(data.error);
    return;
  }
  showToast('ימי הזמינות של ' + data.substitute.full_name + ' עודכנו');
  await refreshApp();
}

async function markAlertsRead() {
  await fetch('/api/notifications/read', { method: 'POST' });
  await refreshApp();
}

function renderRankingSection(absence) {
  const candidates = absence.ranked_candidates || [];
  const excluded = absence.excluded_candidates || [];
  const contactedSet = new Set(absence.contacted_candidates || []);

  if (candidates.length === 0 && excluded.length === 0) {
    return '';
  }

  let html = '<div class="pipeline-section">' +
    '<div class="sub-header">📊 דירוג אוטומטי — יום ' +
    escapeHtml(absence.day_of_week || '') + ' (' + escapeHtml(absence.shift_hours) + ')</div>';

  if (candidates.length === 0) {
    html += '<div style="color:#b45309; font-size:13px;">לא נמצאו סייעות פנויות התואמות ליום ולשעות המשמרת.</div>';
  } else {
    html += '<table class="rank-table"><thead><tr>' +
      '<th>דירוג</th><th>שם הסייעת</th><th>שכונה ומרחק</th><th>ניסיון</th><th>הכשרות</th><th>ציון התאמה</th>' +
      '</tr></thead><tbody>';
    candidates.forEach(c => {
      const certs = (c.certifications || []).join(', ') || 'ללא';
      const bd = c.breakdown || {};
      const detail = 'ניסיון: +' + (bd.experience_score || 0) +
        ' | מרחק: ' + (bd.distance_penalty || 0) +
        ' | הכשרות: +' + (bd.certification_bonus || 0);
      const sentBadge = contactedSet.has(c.full_name)
        ? '<span class="sent-tag">נשלחה הודעה</span>'
        : '';
      html += '<tr>' +
        '<td><span class="rank-badge">#' + c.rank + '</span></td>' +
        '<td><b>' + escapeHtml(c.full_name) + '</b> ' + sentBadge + '<br/><small style="color:#64748b;">' + escapeHtml(c.phone_number) + '</small></td>' +
        '<td>' + escapeHtml(c.neighborhood) + ' (' + c.distance_km + ' ק"מ)</td>' +
        '<td>' + c.experience_years + ' שנים</td>' +
        '<td>' + escapeHtml(certs) + '</td>' +
        '<td><span class="score-pill">' + c.score + '</span><br/><small style="color:#64748b; font-size:11px;">' + escapeHtml(detail) + '</small></td>' +
        '</tr>';
    });
    html += '</tbody></table>';
  }

  if (excluded.length > 0) {
    const excItems = excluded.map(e => '<b>' + escapeHtml(e.candidate_name) + '</b> (' + escapeHtml(e.reason) + ')').join(' &bull; ');
    html += '<div class="excluded-note"><b>סוננו אוטומטית:</b> ' + excItems + '</div>';
  }

  html += '</div>';
  return html;
}

function renderOutreachSummarySection(absence, allThreads) {
  const threads = allThreads.filter(t => t.absence_code === absence.ticket_code);
  if (threads.length === 0) return '';

  const waStatusLabels = {
    'SENT': 'ממתין לתשובה',
    'PENDING': 'בבירור',
    'QUESTION_ANSWERED': 'נענתה שאלה',
    'PARTIAL_OFFER': 'זמינות חלקית — ממתין לרכזת 🟠',
    'CONFIRMED_ASSIGNED': 'שובצה ✅',
    'DECLINED': 'סירבה',
    'CLOSED_FILLED': 'נסגר',
    'ESCALATED': 'הועבר לרכזת 🟠'
  };

  const chipsHtml = threads.map(t => {
    const label = waStatusLabels[t.status] || t.status;
    const arrSuffix = t.arrival_time ? ' (' + escapeHtml(t.arrival_time) + ')' : '';
    return (
      '<span class="outreach-chip">' +
        '<b>#' + t.rank + ' ' + escapeHtml(t.candidate_name) + '</b>' +
        '<span class="wa-status wa-' + escapeHtml(t.status) + '">' + escapeHtml(label) + arrSuffix + '</span>' +
      '</span>'
    );
  }).join('');

  let decisionsHtml = '';
  if (absence.status !== 'FILLED') {
    const pendingDecisions = threads.filter(t => t.status === 'PARTIAL_OFFER' || t.status === 'ESCALATED');
    decisionsHtml = pendingDecisions.map(t => {
      const candMsgs = (t.messages || []).filter(m => m.sender === 'candidate');
      const lastText = candMsgs.length > 0 ? candMsgs[candMsgs.length - 1].text : '';
      const arrText = t.arrival_time ? ' — שעת הגעה מוצעת: <b>' + escapeHtml(t.arrival_time) + '</b>' : '';
      return (
        '<div class="decision-card">' +
          '<div class="decision-info">' +
            '<b>🟠 דורש החלטת רכזת — ' + escapeHtml(t.candidate_name) + '</b>' + arrText + '<br/>' +
            '<span>הודעה אחרונה: "' + escapeHtml(lastText) + '"</span>' +
          '</div>' +
          '<div class="decision-actions">' +
            '<button type="button" class="btn-approve-partial" onclick="approvePartialOffer(\'' + escapeHtml(t.thread_id) + '\')">✅ אשר שיבוץ חלקי</button>' +
            '<button type="button" class="btn-reject-partial" onclick="rejectPartialOffer(\'' + escapeHtml(t.thread_id) + '\')">❌ דחה הצעה</button>' +
          '</div>' +
        '</div>'
      );
    }).join('');
  }

  return (
    '<div class="outreach-summary-row">' +
      '<div class="outreach-chips">' + chipsHtml + '</div>' +
      '<a href="/whatsapp" target="_blank" class="wa-portal-link" style="padding:6px 12px; font-size:12px;">📱 פתח מסך וואטסאפ סייעות ↗</a>' +
    '</div>' +
    decisionsHtml
  );
}

let lastStateSignature = '';

async function refreshApp() {
  const res = await fetch('/api/state');
  const data = await res.json();
  if (data.gardens && data.gardens.length > 0) {
    GARDENS = data.gardens;
  }
  if (data.substitutes && data.substitutes.length > 0) {
    SUBSTITUTES = data.substitutes;
  }

  renderRosterTable();

  const absences = data.absences || [];
  const allThreads = data.outreach_threads || [];
  document.getElementById('tabCallsCount').textContent = absences.length;

  const openCount = absences.filter(a => a.status === 'OPEN').length;
  const progCount = absences.filter(a => a.status === 'IN_PROGRESS').length;
  const fillCount = absences.filter(a => a.status === 'FILLED').length;

  document.getElementById('kpiOpen').textContent = openCount;
  document.getElementById('kpiInProgress').textContent = progCount;
  document.getElementById('kpiFilled').textContent = fillCount;

  const notifs = data.notifications || [];
  const banner = document.getElementById('alertsBanner');
  const listEl = document.getElementById('alertsList');
  if (notifs.length > 0) {
    banner.style.display = 'block';
    listEl.innerHTML = notifs.slice(0, 5).map(n =>
      '<div>' + (n.is_read ? '' : '<b>[התראה חדשה]</b> ') + '<b>' + escapeHtml(n.title) + '</b> — ' + escapeHtml(n.message) + '</div>'
    ).join('');
  } else {
    banner.style.display = 'none';
  }

  const container = document.getElementById('callsContainer');
  if (absences.length === 0) {
    container.innerHTML =
      '<div class="empty-state">' +
      '<div style="font-size:34px; margin-bottom:8px;">📋</div>' +
      '<div style="font-size:16px; font-weight:700; color:#334155;">אין קריאות היעדרות פתוחות כרגע</div>' +
      '<div style="font-size:13.5px; margin-top:4px;">לחצי על כפתור <b>"+ דיווח היעדרות"</b> למעלה — המערכת תדרג אוטומטית ותשלח הודעה ל-3 המובילות</div>' +
      '</div>';
    return;
  }

  const statusText = {
    'OPEN': 'פתוחה',
    'IN_PROGRESS': 'נשלחו הודעות ל-3 מובילות — ממתין לאישור',
    'FILLED': 'שובצה מחליפה בהצלחה ✅'
  };

  container.innerHTML = absences.map(a => {
    const reqs = (a.requirements || []).join(', ') || 'ללא דרישות מיוחדות';
    const noteLine = a.notes ? '<br/><b>דגש ליום זה:</b> ' + escapeHtml(a.notes) : '';
    const assignedLine = a.assigned_candidate_name
      ? '<div style="margin-top:8px; padding:8px 12px; background:#dcfce7; border-radius:8px; color:#15803d; font-weight:800;">' +
        '✅ שובצה להחלפה: ' + escapeHtml(a.assigned_candidate_name) +
        (a.arrival_time ? ' (שעת הגעה: ' + escapeHtml(a.arrival_time) + ')' : ' (הגעה בזמן)') +
        '</div>'
      : '';

    return (
      '<div class="call-card">' +
        '<div class="call-top">' +
          '<div>' +
            '<div class="call-title">' +
              '<h3>' + escapeHtml(a.garden_name) + '</h3>' +
              '<span class="ticket-pill">' + escapeHtml(a.ticket_code) + '</span>' +
            '</div>' +
            '<div class="call-meta">' +
              '<b>נעדרת:</b> ' + escapeHtml(a.absent_staff_member || 'סייעת קבועה') + ' &bull; ' +
              '<b>תאריך:</b> ' + escapeHtml(a.date) + ' (' + escapeHtml(a.shift_hours) + ')<br/>' +
              '<b>הכשרות נדרשות:</b> ' + escapeHtml(reqs) +
              noteLine +
            '</div>' +
            assignedLine +
          '</div>' +
          '<div>' +
            '<span class="status-pill status-' + escapeHtml(a.status) + '">' + escapeHtml(statusText[a.status] || a.status) + '</span>' +
          '</div>' +
        '</div>' +
        renderRankingSection(a) +
        renderOutreachSummarySection(a, allThreads) +
      '</div>'
    );
  }).join('');
}

// Live sync with the standalone /whatsapp portal every 2 seconds
setInterval(async () => {
  const active = document.activeElement;
  if (active && ['INPUT', 'TEXTAREA', 'SELECT'].includes(active.tagName)) return;
  try {
    const res = await fetch('/api/state');
    if (!res.ok) return;
    const data = await res.json();
    const sig = JSON.stringify({
      a: (data.absences || []).map(x => [x.ticket_code, x.status, x.assigned_candidate_name]),
      t: (data.outreach_threads || []).map(x => [x.thread_id, x.status, x.arrival_time, (x.messages || []).length]),
      n: (data.notifications || []).length
    });
    if (lastStateSignature && sig !== lastStateSignature) {
      await refreshApp();
    }
    lastStateSignature = sig;
  } catch (_) {}
}, 2000);

refreshApp();
</script>
</body>
</html>
"""


def _build_app_html() -> str:
    store = get_default_store()
    gardens_json = json.dumps(_get_gardens_catalog(), ensure_ascii=False)
    subs_json = json.dumps(store.list_substitutes(), ensure_ascii=False)
    return (
        APP_HTML_TEMPLATE
        .replace("__GARDEN_OPTIONS__", _render_garden_options_html())
        .replace("__INITIAL_GARDENS_JSON__", gardens_json)
        .replace("__INITIAL_SUBSTITUTES_JSON__", subs_json)
    )


class CoordinatorAppHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, payload: Dict[str, Any], status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/" or path.startswith("/index"):
            raw = _build_app_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif path == "/whatsapp":
            from source.whatsapp_portal import build_whatsapp_html
            wa_bytes = build_whatsapp_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(wa_bytes)))
            self.end_headers()
            self.wfile.write(wa_bytes)
        elif path == "/api/state":
            store = get_default_store()
            self._send_json(
                {
                    "gardens": _get_gardens_catalog(),
                    "substitutes": store.list_substitutes(),
                    "absences": store.list_absence_requests(),
                    "outreach_threads": store.list_outreach_threads(),
                    "notifications": store.list_notifications(),
                }
            )
        else:
            self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        try:
            body = self._read_json()
            if self.path == "/api/absences":
                result = dispatch_absence_pipeline(
                    garden_name=body.get("garden_name", ""),
                    shift_date=body.get("shift_date", ""),
                    start_time=body.get("start_time", ""),
                    end_time=body.get("end_time", ""),
                    absent_staff_member=body.get("absent_staff_member", ""),
                    notes=body.get("notes", ""),
                    requirements=body.get("requirements", []),
                    use_llm=body.get("use_llm"),
                )
                self._send_json(result)
            elif self.path == "/api/whatsapp/reply":
                result = process_candidate_whatsapp_reply(
                    thread_id=body.get("thread_id", ""),
                    reply_text=body.get("reply_text", ""),
                    use_llm=body.get("use_llm"),
                )
                self._send_json(result)
            elif self.path == "/api/outreach/approve":
                result = approve_partial_offer_by_coordinator(
                    thread_id=body.get("thread_id", ""),
                )
                self._send_json(result)
            elif self.path == "/api/outreach/reject":
                result = reject_partial_offer_by_coordinator(
                    thread_id=body.get("thread_id", ""),
                )
                self._send_json(result)
            elif self.path == "/api/substitutes/availability":
                updated = get_default_store().update_substitute_availability(
                    substitute_id=int(body["substitute_id"]),
                    available_days=body.get("available_days", []),
                )
                self._send_json({"substitute": updated})
            elif self.path == "/api/notifications/read":
                get_default_store().mark_notifications_read()
                self._send_json({"ok": True})
            else:
                self._send_json({"error": "Unknown endpoint"}, status=404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=400)


def main() -> None:
    set_default_store(LiveDataStore(json_path="data/app_state.json", auto_load=True))
    port = 8501
    server = HTTPServer(("127.0.0.1", port), CoordinatorAppHandler)
    url = f"http://127.0.0.1:{port}"
    print(f"Coordinator App is running at: {url}")
    print("Press Ctrl+C in the terminal to stop the app.")
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nCoordinator App stopped.")
        server.server_close()


if __name__ == "__main__":
    main()
```

## source/coordinator_cli.py

```python
"""Coordinator CLI and User Interface Module.

This module provides the user interface for kindergarten coordinators, handling
console input capture, input validation, and rendering formatted recommendations.

Scenario 1 Role:
    Captures absence details (garden, date, shift hours) from the coordinator and
    displays the resulting ranked candidate recommendations.
MVP Context:
    Fulfills feature 2 ("Reporting sudden absences and opening a request") and
    provides coordinator visibility into placement recommendations and statuses.
"""

from typing import List, Optional

try:
    from source.models import AbsenceRequest, RankedCandidate
    from source.orchestrator import AbsenceOrchestrator
except ImportError:
    from .models import AbsenceRequest, RankedCandidate
    from .orchestrator import AbsenceOrchestrator


class CoordinatorCLI:
    """Command-line interface controller for kindergarten coordinators."""

    def __init__(self, orchestrator: Optional[AbsenceOrchestrator] = None) -> None:
        """Initialize the coordinator CLI with a workflow orchestrator dependency.

        Args:
            orchestrator: AbsenceOrchestrator instance used to execute business operations.
        """
        self.orchestrator = orchestrator or AbsenceOrchestrator()

    def capture_absence_input(
        self,
        garden_name: Optional[str] = None,
        date: Optional[str] = None,
        hours: Optional[str] = None,
    ) -> AbsenceRequest:
        """Prompt coordinator for absence details or accept provided parameters.

        Collects kindergarten name, absence date (YYYY-MM-DD), shift hours (start-end),
        and any optional special requirements.

        Returns:
            A validated AbsenceRequest object ready for orchestrator processing.
        """
        target_garden = garden_name or input("Enter kindergarten name: ").strip()
        target_date = date or input("Enter absence date (YYYY-MM-DD): ").strip()
        target_hours = hours or input("Enter shift hours (e.g. 08:00-14:00): ").strip()

        start_time, end_time = "08:00", "14:00"
        if "-" in target_hours:
            parts = target_hours.split("-")
            start_time, end_time = parts[0].strip(), parts[1].strip()

        return AbsenceRequest(
            garden_name=target_garden,
            date=target_date,
            start_time=start_time,
            end_time=end_time,
        )

    def display_ranked_substitutes(
        self, garden_name: str, ranked_candidates: List[RankedCandidate]
    ) -> None:
        """Format and print ranked candidate recommendations to the console.

        Displays a clean table showing rank, assistant name, heuristic score,
        commute distance, and years of experience.

        Args:
            garden_name: Name of the kindergarten where the absence occurred.
            ranked_candidates: Sorted list of RankedCandidate objects to display.
        """
        print(f"\n--- Ranked Substitutes for Absence at {garden_name} ---")
        if not ranked_candidates:
            print("No available substitutes found.")
            return

        for cand in ranked_candidates:
            sub = cand.candidate
            print(
                f"{cand.rank}. {sub.first_name} {sub.last_name} (Score: {cand.score}) | "
                f"Distance: {sub.distance_km}km, Exp: {sub.experience_years} yrs"
            )

    def run_absence_flow(
        self,
        garden_name: Optional[str] = None,
        date: Optional[str] = None,
        hours: Optional[str] = None,
    ) -> List[RankedCandidate]:
        """Execute the interactive absence intake and recommendation workflow.

        Captures coordinator input, dispatches the request to the orchestrator,
        and renders the top ranked candidate matches to the user.

        Args:
            garden_name: Optional garden name for non-interactive execution.
            date: Optional date for non-interactive execution.
            hours: Optional hours for non-interactive execution.

        Returns:
            The list of RankedCandidate objects produced.
        """
        request = self.capture_absence_input(garden_name, date, hours)
        results = self.orchestrator.handle_absence_report(request)
        self.display_ranked_substitutes(request.garden_name, results)
        return results
```

## source/dashboard.py

```python
"""
Local Visual Dashboard for the Kindergarten Substitute Teacher Agent (Developer View).
Zero external dependencies (uses Python 3.8 standard library http.server)
and shares live state with the Coordinator App (source/app.py).
"""

import dataclasses
import html as _html
import inspect
import json
import os
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, List

from source.data_store import LiveDataStore, get_default_store, set_default_store
from source.dialogue_agent import DialogueAgent, generate_tool_aware_reply
from source.models import DialogueContext, ExtractedConstraints
from source.substitute_dialogue import (
    classify_substitute_reply,
    draft_shift_invitation,
    reply_to_substitute_question,
)
from source.tools import assign_substitute_to_shift, check_shift_eligibility

PROJECT_FILES_CATALOG: List[Dict[str, str]] = [
    {
        "path": "source/app.py",
        "title": "אפליקציית הרכזת (User App - שלב 2)",
        "layer": "ממשק משתמש",
        "desc": "אפליקציה נקייה לרכזת השיבוץ עם כפתור דיווח היעדרות, מעקב קריאות והתראות סגירה.",
    },
    {
        "path": "source/models.py",
        "title": "מודל הנתונים (Data Models)",
        "layer": "ליבת המערכת",
        "desc": "מגדיר את קריאת ההיעדרות (AbsenceRequest), פרטי המשמרת (DialogueContext) והפלט המובנה.",
    },
    {
        "path": "source/data_store.py",
        "title": "מאגר הנתונים החי (Live Data Store)",
        "layer": "נתונים ושמירה",
        "desc": "מנהל גנים, סייעות, קריאות היעדרות, משמרות והתראות סגירה לרכזת עם שמירה לקובץ.",
    },
    {
        "path": "source/tools.py",
        "title": "כלים דטרמיניסטיים (Tools & Policies)",
        "layer": "ליבת המערכת",
        "desc": "פתיחת קריאות היעדרות, בדיקת זכאות שיבוץ, מניעת כפל שיבוץ והסלמה לרכזת.",
    },
    {
        "path": "source/dialogue_agent.py",
        "title": "מנוע השיחה וה-LLM (שלב 4)",
        "layer": "בינה מלאכותית",
        "desc": "מנסח הודעות וואטסאפ, שומר היסטוריה מוגבלת, מחשב עלויות ורמת ביטחון ומונע הזיות.",
    },
    {
        "path": "source/substitute_dialogue.py",
        "title": "ממשק קופסה שחורה (Facade)",
        "layer": "ארכיטקטורה",
        "desc": "חושף לשאר האפליקציה 3 פונקציות פשוטות בשפת עולם הגנים.",
    },
    {
        "path": "evals/eval_dataset.json",
        "title": "סט הערכה בעברית (15 מקרים)",
        "layer": "איכות ובדיקות",
        "desc": "אוסף תגובות וואטסאפ אמיתיות, קשות ומטעות לבדיקת דיוק הסוכן.",
    },
    {
        "path": "source/evaluate_agent.py",
        "title": "מנוע הרצת הערכות",
        "layer": "איכות ובדיקות",
        "desc": "מריץ את הסוכן על סט ההערכה, מודד אחוזי הצלחה ומזהה רגרסיות.",
    },
]

MISSING_ROADMAP: List[Dict[str, str]] = [
    {
        "title": "שלב 1 ב-MVP: טופס רישום סייעות למאגר",
        "desc": "טופס קליטה לסייעות חדשות (פרטים, ניסיון, הכשרות וימי זמינות קבועים).",
    },
    {
        "title": "שלב 3 ב-MVP: סינון זמינות ודירוג יוריסטי אוטומטי",
        "desc": "חישוב ציון התאמה לכל סייעת פנויה לפי מרחק, ניסיון והכשרות לפני שליחת וואטסאפ.",
    },
    {
        "title": "שלב 5 ב-MVP: מיון יוריסטי מחדש וסגירה אוטומטית",
        "desc": "שקלול מחדש של הסייעות שאישרו הגעה (כולל קנס איחור) ובחירת המדורגת ראשונה.",
    },
]

ACTIVE_SESSION: Dict[str, Any] = {
    "context": None,
    "messages": [],
}


def _get_substitutes_list() -> List[Dict[str, Any]]:
    store = get_default_store()
    if hasattr(store, "list_substitutes"):
        return store.list_substitutes()
    return [
        {"full_name": "חן כהן", "experience_years": 5},
        {"full_name": "מיכל לוי", "experience_years": 4},
        {"full_name": "שרה לוי", "experience_years": 3},
        {"full_name": "רחל כהן", "experience_years": 6},
        {"full_name": "נועה ישראלי", "experience_years": 2},
    ]


def _render_substitute_options_html() -> str:
    options: List[str] = []
    for idx, sub in enumerate(_get_substitutes_list()):
        full_name = (
            sub.get("full_name")
            or f"{sub.get('first_name', '')} {sub.get('last_name', '')}".strip()
        )
        if not full_name:
            continue
        exp = sub.get("experience_years")
        label = f"{full_name} ({exp} שנות ניסיון)" if exp is not None else full_name
        selected = " selected" if idx == 0 else ""
        escaped_val = _html.escape(full_name, quote=True)
        escaped_lbl = _html.escape(label)
        options.append(f'<option value="{escaped_val}"{selected}>{escaped_lbl}</option>')
    return "\n                        ".join(options)


def _build_context(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    shift_hours: str,
) -> DialogueContext:
    store = get_default_store()
    sub_record = store.get_substitute(candidate_name) if hasattr(store, "get_substitute") else None
    phone = sub_record.get("phone_number", "") if sub_record else ""

    defaults = {
        "candidate_id": "ui_cand_01",
        "candidate_name": candidate_name,
        "garden_name": garden_name,
        "shift_date": shift_date,
        "shift_hours": shift_hours,
        "candidate_phone": phone,
    }
    if dataclasses.is_dataclass(DialogueContext):
        valid_fields = {f.name for f in dataclasses.fields(DialogueContext)}
    elif hasattr(DialogueContext, "model_fields"):
        valid_fields = set(DialogueContext.model_fields.keys())
    elif hasattr(DialogueContext, "__fields__"):
        valid_fields = set(DialogueContext.__fields__.keys())
    else:
        valid_fields = {"candidate_name", "garden_name", "shift_date", "shift_hours"}

    filtered = {k: v for k, v in defaults.items() if k in valid_fields}
    return DialogueContext(**filtered)


def _is_question_message(text: str) -> bool:
    question_markers = (
        "?",
        "חניה",
        "איפה",
        "כתובת",
        "תעריף",
        "שכר",
        "קוד",
        "כמה",
        "מיקום",
        "צוות",
        "גננת",
        "אלרגיה",
        "בוטנים",
        "הערות",
        "משמרת",
        "פנויה",
        "שעות",
        "פרטים",
        "האם",
    )
    return any(marker in text for marker in question_markers)


def _simulate_stub_classification(reply_text: str):
    """Deterministic stub classifier supporting short refusals ('לא') and Hebrew time phrases."""
    from source.special_classifier import is_unambiguous_confirmation

    clean = (reply_text or "").strip()
    norm = re.sub(r"[\.!,\?\s]+$", "", clean)

    exact_declines = {
        "לא",
        "ממש לא",
        "לא תודה",
        "לא, תודה",
        "שלילי",
        "אוותר",
        "מוותרת",
    }
    decline_markers = (
        "לא אוכל",
        "לא יכולה",
        "לא יכול",
        "לא מגיעה",
        "לא מגיע",
        "לא אגיע",
        "לא פנויה",
        "לא פנוי",
        "מסרבת",
        "מסרב",
        "לצערי לא",
        "אי אפשר",
        "לא מסתדר",
        "לא מתאים",
        "לא רלוונטי",
        "אוותר",
        "מוותרת",
    )
    if norm in exact_declines or any(m in clean for m in decline_markers):
        return ExtractedConstraints(
            willingness="DECLINED",
            arrival_time=None,
            notes="סירוב מפורש (סימולציה)",
            confidence=0.97,
        )

    hesitation_markers = ("?", "לא יודע", "לא בטוח", "אולי", "אבדוק")
    if not any(h in clean for h in hesitation_markers):
        m_time = re.search(r"(?:^|[^\d:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", clean)
        if m_time:
            hh = int(m_time.group(1))
            mm = m_time.group(2)
            arr_str = f"{hh:02d}:{mm}"
            return ExtractedConstraints(
                willingness="CONDITIONAL",
                arrival_time=arr_str,
                notes=f"התניית הגעה בשעה {arr_str} (סימולציה)",
                confidence=0.95,
            )

        spoken_times = [
            ("בשמונה וחצי", "08:30"),
            ("ברבע לתשע", "08:45"),
            ("בתשע וחצי", "09:30"),
            ("בשמונה", "08:00"),
            ("בתשע", "09:00"),
            ("בעשר", "10:00"),
            ("באחת עשרה", "11:00"),
            ("בשתיים עשרה", "12:00"),
            ("באחת", "13:00"),
            ("בשתיים", "14:00"),
            ("בשלוש", "15:00"),
            ("בארבע", "16:00"),
        ]
        for phrase, mapped_hhmm in spoken_times:
            if phrase in clean:
                return ExtractedConstraints(
                    willingness="CONDITIONAL",
                    arrival_time=mapped_hhmm,
                    notes=f"התניית הגעה בשעה {mapped_hhmm} (סימולציה)",
                    confidence=0.92,
                )

    if is_unambiguous_confirmation(clean):
        return ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="אישור הגעה חד-משמעי בזמן (סימולציה)",
            confidence=0.98,
        )

    return ExtractedConstraints(
        willingness="PENDING",
        arrival_time=None,
        notes="לא בטוחה / ממתין לאישור סופי (סימולציה)",
        confidence=0.92,
    )


def _ensure_dashboard_shift_open(garden_name: str, shift_date: str, shift_hours: str) -> None:
    """Ensure the shift configured in the dashboard exists as OPEN in data_store."""
    store = get_default_store()
    existing = store.get_shift(garden_name, shift_date)
    if existing is None:
        store.add_shift(
            garden_name=garden_name,
            shift_date=shift_date,
            shift_hours=shift_hours,
            status="OPEN",
        )


def _compose_bot_reply(ctx, user_text, extracted, stub_mode: bool = False) -> str:
    """Build context- and tool-aware Hebrew reply using Module 4 tools and business policies."""
    if hasattr(user_text, "willingness") and isinstance(extracted, str):
        user_text, extracted = extracted, user_text
    clean_r = (user_text if isinstance(user_text, str) else "").strip()
    is_stub = bool(stub_mode)
    from source.tools import (
        escalate_question_to_coordinator,
        get_garden_info,
    )

    if not is_stub and extracted.willingness == "PENDING":
        polite_only = ("תודה", "סבבה", "אוקיי", "בסדר", "מעולה", "אחלה")
        if any(p in clean_r for p in polite_only) and len(clean_r) <= 25:
            return "בשמחה! אין בעיה, יום טוב 😊"
        try:
            return generate_tool_aware_reply(ctx, clean_r, stub_mode=False)
        except Exception:
            pass

    if extracted.willingness == "CONFIRMED":
        elig = check_shift_eligibility(ctx.candidate_name, ctx.garden_name, ctx.shift_date, None)
        if not elig.get("eligible", False):
            return f"תודה {ctx.candidate_name}! {elig['reason']}."
        assign_substitute_to_shift(ctx.candidate_name, ctx.garden_name, ctx.shift_date, None)
        return (
            f"מעולה {ctx.candidate_name}, תודה רבה! שיבצתי אותך למשמרת ב{ctx.garden_name} "
            f"בתאריך {ctx.shift_date} ({ctx.shift_hours}). נתראה!"
        )

    if extracted.willingness == "CONDITIONAL":
        raw_arr = extracted.arrival_time
        arr = str(raw_arr).strip() if raw_arr not in (None, "", "None", "null") else None
        if not arr or not re.match(r"^\d{1,2}:\d{2}$", arr):
            extracted.willingness = "PENDING"
            extracted.arrival_time = None
        else:
            elig = check_shift_eligibility(ctx.candidate_name, ctx.garden_name, ctx.shift_date, arr)
            if elig.get("eligible", False):
                assign_substitute_to_shift(ctx.candidate_name, ctx.garden_name, ctx.shift_date, arr)
                return (
                    f"מעולה {ctx.candidate_name}, שיבצתי אותך ל{ctx.garden_name} "
                    f"בתאריך {ctx.shift_date} עם הגעה בשעה {arr}. תודה רבה!"
                )
            reason_txt = elig.get("reason", "האיחור מחייב אישור רכזת")
            if "חורגת" in reason_txt or "שעות המשמרת" in reason_txt:
                return f"תודה {ctx.candidate_name}! {reason_txt}. האם תוכלי להגיע מוקדם יותר?"
            return (
                f"תודה {ctx.candidate_name}! {reason_txt}. "
                f"אעביר לאישור הרכזת ואעדכן אותך בהקדם."
            )

    if extracted.willingness == "DECLINED":
        return (
            f"תודה רבה שעדכנת {ctx.candidate_name}! "
            f"שיהיה המשך יום נפלא, נדבר בפעם הבאה."
        )

    polite_only = ("תודה", "סבבה", "אוקיי", "בסדר", "מעולה", "אחלה")
    if any(p in clean_r for p in polite_only) and len(clean_r) <= 25:
        return "בשמחה! אין בעיה, יום טוב 😊"

    if "?" in clean_r or _is_question_message(clean_r):
        garden_info = get_garden_info(ctx.garden_name)
        info_lines = [
            ln.lstrip("- ").strip()
            for ln in (garden_info or "").splitlines()
            if ln.strip().startswith("-")
        ]

        topic_map = [
            (("איפה", "כתובת", "רחוב", "מיקום", "אזור", "שכונה"), "כתובת:"),
            (("חניה", "לחנות", "רכב", "אוטו", "חניון"), "חניה:"),
            (("הצוות", "צוות קבוע", "צוות הגן", "גננת", "סייעת", "מי עובד", "איתי"), "צוות קבוע:"),
            (("שכר", "תעריף", "משלמים", "לשעה", "כסף", "תשלום"), "תעריף שעתי:"),
            (("ילדים", "גיל", "אלרגי", "בוטנים", "הערות", "שילוב"), "הערות מיוחדות:"),
        ]

        matched_facts = []
        for keywords, prefix in topic_map:
            if any(kw in clean_r for kw in keywords):
                for ln in info_lines:
                    if ln.startswith(prefix) and ln not in matched_facts:
                        matched_facts.append(ln)

        if any(kw in clean_r for kw in ("שעות", "מתי", "מתחיל", "נגמר")):
            matched_facts.append(f"שעות המשמרת: {ctx.shift_hours}")

        if matched_facts:
            details_str = " | ".join(matched_facts)
            return f"הנה הפרטים לגבי {ctx.garden_name}: {details_str}. אשמח לדעת אם תוכלי לאשר הגעה!"

        raw_ticket = escalate_question_to_coordinator(
            ctx.candidate_name, ctx.garden_name, ctx.shift_date, clean_r
        )
        m_tid = re.search(r"ESC-\d+", str(raw_ticket))
        ticket_id = m_tid.group(0) if m_tid else "ESC"
        return (
            f"שאלה מצוינת {ctx.candidate_name}! הפרט הזה לא מופיע אצלי כרגע בנתוני {ctx.garden_name}, "
            f"העברתי לבדיקה מול הרכזת (פנייה {ticket_id}) ואחזור אלייך בהקדם."
        )

    return (
        "מובן לגמרי! קחי את הזמן לבדוק — כרגע המשמרת עדיין פתוחה, "
        "וברגע שתוכלי לאשר הגעה סופית פשוט כתבי לי כאן 😊"
    )


def get_project_overview() -> Dict[str, Any]:
    files_status = []
    present_count = 0
    for item in PROJECT_FILES_CATALOG:
        exists = os.path.exists(item["path"])
        line_count = 0
        if exists:
            present_count += 1
            try:
                with open(item["path"], "r", encoding="utf-8-sig") as f:
                    line_count = sum(1 for _ in f)
            except Exception:
                line_count = 0
        files_status.append(
            {
                "path": item["path"],
                "title": item["title"],
                "layer": item["layer"],
                "desc": item["desc"],
                "exists": exists,
                "lines": line_count,
            }
        )

    return {
        "present_count": present_count,
        "total_planned_core": len(PROJECT_FILES_CATALOG),
        "files": files_status,
        "missing_roadmap": MISSING_ROADMAP,
    }


def run_eval_lab(stub_mode: bool) -> Dict[str, Any]:
    from source.evaluate_agent import evaluate_classification, load_eval_dataset

    dataset = load_eval_dataset("evals/eval_dataset.json")
    cases = dataset.get("classification_cases", [])

    agent = DialogueAgent(stub_mode=stub_mode)
    report = evaluate_classification(agent, cases)
    failed_ids = {f["id"] for f in report.get("failures", [])}

    rows = []
    for c in cases:
        cid = c.get("id", "")
        rows.append(
            {
                "id": cid,
                "category": c.get("category", ""),
                "reply": c.get("candidate_reply", ""),
                "expected_status": c.get("expected_status", ""),
                "expected_arrival": c.get("expected_arrival_time"),
                "passed": cid not in failed_ids,
            }
        )

    return {
        "total_cases": report["total_cases"],
        "status_accuracy": round(report["status_accuracy"] * 100, 1),
        "exact_match_accuracy": round(report["exact_match_accuracy"] * 100, 1),
        "low_confidence_count": report["low_confidence_count"],
        "failures": report["failures"],
        "rows": rows,
    }


def _build_html_page() -> str:
    substitute_options = _render_substitute_options_html()
    return f"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>לוח בקרה למפתחות - סוכן שיבוץ סייעות</title>
<style>
  :root {{
    --bg: #f4f6f9;
    --card: #ffffff;
    --primary: #0f766e;
    --primary-dark: #115e59;
    --wa-bg: #efeae2;
    --wa-out: #d9fdd3;
    --wa-in: #ffffff;
    --text: #1e293b;
    --muted: #64748b;
    --border: #e2e8f0;
    --ok: #15803d;
    --warn: #b45309;
    --bad: #b91c1c;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
    background: var(--bg);
    color: var(--text);
  }}
  header {{
    background: linear-gradient(135deg, #0f766e, #134e4a);
    color: white;
    padding: 18px 28px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
  }}
  header h1 {{ margin: 0; font-size: 21px; }}
  header p {{ margin: 4px 0 0; font-size: 13px; opacity: 0.9; }}
  .mode-box {{
    background: rgba(255,255,255,0.14);
    padding: 8px 14px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 13px;
  }}
  .tabs {{
    display: flex;
    gap: 8px;
    padding: 14px 28px 0;
    background: #fff;
    border-bottom: 1px solid var(--border);
  }}
  .tab-btn {{
    padding: 10px 18px;
    border: none;
    background: transparent;
    cursor: pointer;
    font-size: 15px;
    font-weight: 600;
    color: var(--muted);
    border-bottom: 3px solid transparent;
  }}
  .tab-btn.active {{
    color: var(--primary);
    border-bottom-color: var(--primary);
  }}
  .container {{
    max-width: 1180px;
    margin: 22px auto;
    padding: 0 20px;
  }}
  .panel {{ display: none; }}
  .panel.active {{ display: block; }}
  .grid-2 {{
    display: grid;
    grid-template-columns: 1.15fr 0.85fr;
    gap: 20px;
  }}
  @media (max-width: 900px) {{ .grid-2 {{ grid-template-columns: 1fr; }} }}
  .card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 18px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    margin-bottom: 18px;
  }}
  .card h2 {{ margin: 0 0 12px; font-size: 17px; color: #0f172a; }}
  .form-row {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 10px;
    margin-bottom: 12px;
  }}
  @media (max-width: 750px) {{ .form-row {{ grid-template-columns: 1fr 1fr; }} }}
  label {{ display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; }}
  input, select {{
    width: 100%;
    padding: 8px 10px;
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 14px;
    background: #fff;
  }}
  button.btn {{
    background: var(--primary);
    color: white;
    border: none;
    padding: 9px 16px;
    border-radius: 8px;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
  }}
  button.btn:hover {{ background: var(--primary-dark); }}
  button.btn:disabled {{ opacity: 0.6; cursor: wait; }}
  .wa-window {{
    background: var(--wa-bg);
    border-radius: 12px;
    padding: 16px;
    min-height: 290px;
    max-height: 390px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 10px;
    border: 1px solid #d6d3cd;
  }}
  .bubble {{
    max-width: 80%;
    padding: 10px 14px;
    border-radius: 12px;
    font-size: 14px;
    line-height: 1.45;
    box-shadow: 0 1px 1px rgba(0,0,0,0.08);
  }}
  .bubble.agent {{
    background: var(--wa-out);
    align-self: flex-start;
    border-top-right-radius: 2px;
  }}
  .bubble.user {{
    background: var(--wa-in);
    align-self: flex-end;
    border-top-left-radius: 2px;
  }}
  .bubble .sender {{
    font-size: 11px;
    font-weight: 700;
    color: var(--primary-dark);
    margin-bottom: 3px;
  }}
  .reply-bar {{
    display: flex;
    gap: 8px;
    margin-top: 12px;
  }}
  .chips {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 10px;
  }}
  .chip {{
    background: #f1f5f9;
    border: 1px solid #cbd5e1;
    border-radius: 20px;
    padding: 5px 11px;
    font-size: 12px;
    cursor: pointer;
  }}
  .chip:hover {{ background: #e2e8f0; }}
  .badge {{
    display: inline-block;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 700;
  }}
  .badge.CONFIRMED, .badge.ok {{ background: #dcfce7; color: var(--ok); }}
  .badge.CONDITIONAL, .badge.warn {{ background: #fef3c7; color: var(--warn); }}
  .badge.DECLINED, .badge.bad {{ background: #fee2e2; color: var(--bad); }}
  .kv-table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  .kv-table td, .kv-table th {{
    padding: 9px 10px;
    border-bottom: 1px solid var(--border);
    text-align: right;
  }}
  .kv-table th {{ background: #f8fafc; color: var(--muted); font-size: 12px; }}
  .stat-row {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
    margin-bottom: 16px;
  }}
  .stat-box {{
    background: #f8fafc;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px;
    text-align: center;
  }}
  .stat-box .num {{ font-size: 22px; font-weight: 800; color: var(--primary); }}
  .stat-box .lbl {{ font-size: 12px; color: var(--muted); margin-top: 2px; }}
</style>
</head>
<body>

<header>
  <div>
    <h1>לוח בקרה לפיתוח — סוכן שיבוץ סייעות (שלב 4)</h1>
    <p>כלי פיתוח ובקרה לצוות: סימולציית שיחות וואטסאפ, צפייה בפענוח ה-AI ומעבדת Eval</p>
  </div>
  <div class="mode-box">
    <label for="modeSelect" style="color:white; margin:0;">מצב הפעלה:</label>
    <select id="modeSelect" style="width:auto; padding:5px 8px;">
      <option value="stub" selected>מצב הדמיה חכם (ללא LLM)</option>
      <option value="live">מודל אמיתי (Gemini / Ollama)</option>
    </select>
  </div>
</header>

<div class="tabs">
  <button class="tab-btn active" onclick="switchTab('chat', this)">1. סימולטור שיחת וואטסאפ</button>
  <button class="tab-btn" onclick="switchTab('map', this)">2. ארכיטקטורת הפרויקט ומפת MVP</button>
  <button class="tab-btn" onclick="switchTab('eval', this)">3. מעבדת איכות והערכה (Eval)</button>
</div>

<div class="container">

  <div id="panel-chat" class="panel active">
    <div class="card">
      <h2>הגדרת משמרת חדשה לפנייה לסייעת</h2>
      <div class="form-row">
        <div>
          <label>שם הסייעת</label>
          <select id="candName">
                        {substitute_options}
                    </select>
        </div>
        <div>
          <label>שם הגן</label>
          <select id="gardenName">
                        <option value="gan shaked">gan shaked</option>
                        <option value="גן שקד" selected>גן שקד</option>
                        <option value="gan rimon">gan rimon</option>
                        <option value="גן רימון">גן רימון</option>
                        <option value="gan alon">gan alon</option>
                        <option value="גן אלון">גן אלון</option>
                    </select>
        </div>
        <div>
          <label>תאריך המשמרת</label>
          <input id="shiftDate" value="2026-12-01" />
        </div>
        <div>
          <label>שעות המשמרת</label>
          <input id="shiftHours" value="08:00-14:00" />
        </div>
      </div>
      <button class="btn" id="startBtn" onclick="startConversation()">התחל שיחה ושלח הזמנה בוואטסאפ</button>
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>חלון שיחת וואטסאפ</h2>
        <div id="waWindow" class="wa-window">
          <div style="text-align:center; color:#64748b; margin-top:90px;">
            לחצי על <b>"התחל שיחה ושלח הזמנה בוואטסאפ"</b> כדי לראות את הבוט בפעולה
          </div>
        </div>
        <div class="reply-bar">
          <input id="replyInput" placeholder="כתבי כאן תשובה כאילו את הסייעת..." onkeydown="if(event.key==='Enter') sendReply()" />
          <button class="btn" id="sendBtn" onclick="sendReply()">שלח תשובה</button>
        </div>
        <div class="chips">
          <span style="font-size:12px; color:#64748b; align-self:center;">דוגמאות מהירות:</span>
          <button class="chip" onclick="quickReply('היי, כן בוודאי! אגיע מחר בזמן')">אישור מלא</button>
          <button class="chip" onclick="quickReply('איזה כיף! רק שמה את הילד בגן ב-08:30 ומגיעה מיד')">איחור קל (08:30)</button>
          <button class="chip" onclick="quickReply('לצערי אני תפוסה מחר בגן אחר')">סירוב</button>
          <button class="chip" onclick="quickReply('יש חניה ליד הגן?')">שאלה מהמאגר</button>
        </div>
      </div>

      <div class="card">
        <h2>מאחורי הקלעים: מה הסוכן הבין?</h2>
        <p style="font-size:13px; color:#64748b; margin-top:0;">
          כאן רואים את הפלט המובנה (Pydantic) שהקוד מחזיר למערכת השיבוצים:
        </p>
        <table class="kv-table">
          <tr><td><b>סטטוס זמינות</b></td><td id="brainStatus">—</td></tr>
          <tr><td><b>שעת הגעה שחולצה</b></td><td id="brainTime">—</td></tr>
          <tr><td><b>רמת ביטחון המודל</b></td><td id="brainConf">—</td></tr>
          <tr><td><b>החלטת המערכת</b></td><td id="brainAction">—</td></tr>
          <tr><td><b>הערות מסוכמות</b></td><td id="brainNotes">—</td></tr>
        </table>
      </div>
    </div>
  </div>

  <div id="panel-map" class="panel">
    <div class="card">
      <h2>קבצים ומודולים שכבר נמצאים אצלך בתיקייה</h2>
      <p id="mapSummary" style="font-size:14px; color:#475569;">טוען נתונים מהתיקייה...</p>
      <table class="kv-table" id="filesTable">
        <thead>
          <tr>
            <th>סטטוס</th>
            <th>קובץ</th>
            <th>תפקיד במערכת</th>
            <th>הסבר פשוט</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>

    <div class="card">
      <h2>השלבים הבאים ב-MVP</h2>
      <table class="kv-table" id="roadmapTable">
        <thead>
          <tr>
            <th>רכיב</th>
            <th>תפקיד במערכת</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
  </div>

  <div id="panel-eval" class="panel">
    <div class="card">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
        <div>
          <h2 style="margin:0;">מעבדת הערכה אוטומטית (15 תרחישים בעברית)</h2>
          <p style="margin:4px 0 0; font-size:13px; color:#64748b;">בודקת איך הסוכן מתמודד עם סלנג, איחורים מוסתרים וסירובים</p>
        </div>
        <button class="btn" id="evalBtn" onclick="runEval()">הרץ בדיקת איכות עכשיו</button>
      </div>
      <div class="stat-row" style="margin-top:16px;">
        <div class="stat-box"><div class="num" id="evalTotal">—</div><div class="lbl">סה"כ מקרי בדיקה</div></div>
        <div class="stat-box"><div class="num" id="evalStatusAcc">—</div><div class="lbl">דיוק זיהוי סטטוס</div></div>
        <div class="stat-box"><div class="num" id="evalExactAcc">—</div><div class="lbl">דיוק מלא (כולל שעה)</div></div>
      </div>
      <table class="kv-table" id="evalTable">
        <thead>
          <tr>
            <th>מזהה</th>
            <th>קטגוריה</th>
            <th>תגובת הסייעת</th>
            <th>מצופה</th>
            <th>תוצאה</th>
          </tr>
        </thead>
        <tbody></tbody>
      </table>
    </div>
  </div>

</div>

<script>
function switchTab(name, btn) {{
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('panel-' + name).classList.add('active');
  btn.classList.add('active');
  if (name === 'map') loadProjectMap();
}}

function isStubMode() {{
  return document.getElementById('modeSelect').value === 'stub';
}}

function renderMessages(msgs) {{
  const win = document.getElementById('waWindow');
  win.innerHTML = '';
  msgs.forEach(m => {{
    const div = document.createElement('div');
    div.className = 'bubble ' + (m.role === 'agent' ? 'agent' : 'user');
    div.innerHTML = '<div class="sender">' + (m.role === 'agent' ? '🤖 עוזר שיבוץ (הבוט)' : '👩 הסייעת') + '</div>' + m.text;
    win.appendChild(div);
  }});
  win.scrollTop = win.scrollHeight;
}}

async function startConversation() {{
  const btn = document.getElementById('startBtn');
  btn.disabled = true;
  try {{
    const res = await fetch('/api/invite', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{
        candidate_name: document.getElementById('candName').value,
        garden_name: document.getElementById('gardenName').value,
        shift_date: document.getElementById('shiftDate').value,
        shift_hours: document.getElementById('shiftHours').value,
        stub_mode: isStubMode()
      }})
    }});
    const data = await res.json();
    if (data.error) {{ alert(data.error); return; }}
    renderMessages(data.messages);
    document.getElementById('brainStatus').innerHTML = 'ממתין לתשובת הסייעת';
    document.getElementById('brainTime').textContent = '—';
    document.getElementById('brainConf').textContent = '—';
    document.getElementById('brainAction').textContent = 'נשלחה הודעת הזמנה';
    document.getElementById('brainNotes').textContent = '—';
  }} finally {{
    btn.disabled = false;
  }}
}}

function quickReply(text) {{
  document.getElementById('replyInput').value = text;
  sendReply();
}}

async function sendReply() {{
  const input = document.getElementById('replyInput');
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  const btn = document.getElementById('sendBtn');
  btn.disabled = true;
  try {{
    const res = await fetch('/api/reply', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{ text: text, stub_mode: isStubMode() }})
    }});
    const data = await res.json();
    if (data.error) {{ alert(data.error); return; }}
    renderMessages(data.messages);

    const statusMap = {{
      'PENDING': '<span class="badge CONDITIONAL">PENDING — לא בטוחה / ממתין לאישור סופי</span>',
      'CONFIRMED': '<span class="badge CONFIRMED">CONFIRMED — מאשרת הגעה</span>',
      'CONDITIONAL': '<span class="badge CONDITIONAL">CONDITIONAL — מותנה / איחור</span>',
      'DECLINED': '<span class="badge DECLINED">DECLINED — מסרבת</span>'
    }};
    document.getElementById('brainStatus').innerHTML = statusMap[data.willingness] || data.willingness;
    document.getElementById('brainTime').textContent = data.arrival_time || 'ללא שינוי (בזמן)';
    const confPct = data.confidence != null ? Math.round(data.confidence * 100) + '%' : 'לא זמין';
    document.getElementById('brainConf').textContent = confPct;

    if (data.confidence != null && data.confidence < 0.85) {{
      document.getElementById('brainAction').innerHTML = '<span class="badge bad">⚠️ ביטחון נמוך — להעביר לרכזת אנושית</span>';
    }} else if (data.willingness === 'PENDING') {{
      document.getElementById('brainAction').innerHTML = '<span class="badge CONDITIONAL">⏳ להמתין להמשך שיחה / אישור הגעה</span>';
    }} else if (data.willingness === 'CONFIRMED') {{
      document.getElementById('brainAction').innerHTML = '<span class="badge ok">✅ לשבץ אוטומטית בגן</span>';
    }} else if (data.willingness === 'CONDITIONAL') {{
      document.getElementById('brainAction').innerHTML = '<span class="badge warn">🕒 לעדכן שעת הגעה חריגה לרכזת</span>';
    }} else {{
      document.getElementById('brainAction').innerHTML = '➡️ לעבור לסייעת הבאה ברשימה';
    }}
    document.getElementById('brainNotes').textContent = data.notes || '—';
  }} finally {{
    btn.disabled = false;
  }}
}}

async function loadProjectMap() {{
  const res = await fetch('/api/project-status');
  const data = await res.json();
  document.getElementById('mapSummary').innerHTML =
    'קיימים כרגע בתיקייה <b>' + data.present_count + ' מתוך ' + data.total_planned_core + '</b> רכיבי הליבה.';

  const tbody = document.querySelector('#filesTable tbody');
  tbody.innerHTML = '';
  data.files.forEach(f => {{
    const tr = document.createElement('tr');
    const badge = f.exists
      ? '<span class="badge ok">קיים (' + f.lines + ' שורות)</span>'
      : '<span class="badge warn">טרם נוצר</span>';
    tr.innerHTML = '<td>' + badge + '</td><td><code>' + f.path + '</code></td><td><b>' + f.title + '</b></td><td>' + f.desc + '</td>';
    tbody.appendChild(tr);
  }});

  const rbody = document.querySelector('#roadmapTable tbody');
  rbody.innerHTML = '';
  data.missing_roadmap.forEach(r => {{
    const tr = document.createElement('tr');
    tr.innerHTML = '<td><b>' + r.title + '</b></td><td>' + r.desc + '</td>';
    rbody.appendChild(tr);
  }});
}}

async function runEval() {{
  const btn = document.getElementById('evalBtn');
  btn.disabled = true;
  try {{
    const res = await fetch('/api/eval', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{ stub_mode: isStubMode() }})
    }});
    const data = await res.json();
    document.getElementById('evalTotal').textContent = data.total_cases;
    document.getElementById('evalStatusAcc').textContent = data.status_accuracy + '%';
    document.getElementById('evalExactAcc').textContent = data.exact_match_accuracy + '%';

    const tbody = document.querySelector('#evalTable tbody');
    tbody.innerHTML = '';
    data.rows.forEach(r => {{
      const tr = document.createElement('tr');
      const exp = r.expected_status + (r.expected_arrival ? ' (' + r.expected_arrival + ')' : '');
      const resBadge = r.passed ? '<span class="badge ok">עבר</span>' : '<span class="badge bad">נכשל</span>';
      tr.innerHTML = '<td>' + r.id + '</td><td>' + r.category + '</td><td>' + r.reply + '</td><td>' + exp + '</td><td>' + resBadge + '</td>';
      tbody.appendChild(tr);
    }});
  }} finally {{
    btn.disabled = false;
  }}
}}

loadProjectMap();
</script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, payload: Dict[str, Any], status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def do_GET(self) -> None:
        if self.path == "/" or self.path.startswith("/index"):
            raw = _build_html_page().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        elif self.path == "/api/project-status":
            self._send_json(get_project_overview())
        elif self.path == "/api/substitutes":
            self._send_json({"substitutes": _get_substitutes_list()})
        else:
            self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        try:
            body = self._read_json()
            stub_mode = bool(body.get("stub_mode", True))

            if self.path == "/api/invite":
                ctx = _build_context(
                    candidate_name=body.get("candidate_name", "חן כהן"),
                    garden_name=body.get("garden_name", "גן שקד"),
                    shift_date=body.get("shift_date", "2026-12-01"),
                    shift_hours=body.get("shift_hours", "08:00-14:00"),
                )
                _ensure_dashboard_shift_open(ctx.garden_name, ctx.shift_date, ctx.shift_hours)
                store = get_default_store()
                if hasattr(store, "update_absence_status"):
                    store.update_absence_status(
                        garden_name=ctx.garden_name,
                        shift_date=ctx.shift_date,
                        status="IN_PROGRESS",
                    )

                if stub_mode:
                    invite_text = (
                        f"היי {ctx.candidate_name}! נשמח לעזרתך ב{ctx.garden_name} "
                        f"בתאריך {ctx.shift_date} בשעות {ctx.shift_hours}. תוכלי להגיע?"
                    )
                else:
                    invite_text = draft_shift_invitation(ctx, stub_mode=False)

                ACTIVE_SESSION["context"] = ctx
                ACTIVE_SESSION["messages"] = [{"role": "agent", "text": invite_text}]
                ctx.chat_history = [{"role": "assistant", "content": invite_text}]
                self._send_json({"messages": ACTIVE_SESSION["messages"]})

            elif self.path == "/api/reply":
                text = (body.get("text") or "").strip()
                if ACTIVE_SESSION["context"] is None:
                    ACTIVE_SESSION["context"] = _build_context("חן כהן", "גן שקד", "2026-12-01", "08:00-14:00")
                    _ensure_dashboard_shift_open("גן שקד", "2026-12-01", "08:00-14:00")
                ctx = ACTIVE_SESSION["context"]
                ACTIVE_SESSION["messages"].append({"role": "user", "text": text})

                if stub_mode:
                    extracted = _simulate_stub_classification(text)
                else:
                    sig = inspect.signature(classify_substitute_reply)
                    if "use_special_classifier" in sig.parameters:
                        extracted = classify_substitute_reply(
                            ctx, text, stub_mode=False, use_special_classifier=True
                        )
                    else:
                        extracted = classify_substitute_reply(ctx, text, stub_mode=False)

                bot_reply = _compose_bot_reply(ctx, text, extracted, stub_mode=stub_mode)
                ACTIVE_SESSION["messages"].append({"role": "agent", "text": bot_reply})
                ctx.chat_history.append({"role": "user", "content": text})
                ctx.chat_history.append({"role": "assistant", "content": bot_reply})

                self._send_json(
                    {
                        "messages": ACTIVE_SESSION["messages"],
                        "willingness": getattr(extracted, "willingness", None),
                        "arrival_time": getattr(extracted, "arrival_time", None),
                        "confidence": getattr(extracted, "confidence", None),
                        "notes": getattr(extracted, "notes", ""),
                    }
                )

            elif self.path == "/api/eval":
                self._send_json(run_eval_lab(stub_mode=stub_mode))

            else:
                self._send_json({"error": "Unknown endpoint"}, status=404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=500)


def main() -> None:
    set_default_store(LiveDataStore(json_path="data/app_state.json", auto_load=True))
    port = 8000
    server = HTTPServer(("127.0.0.1", port), DashboardHandler)
    url = f"http://127.0.0.1:{port}"
    print(f"Developer Dashboard is running at: {url}")
    print("Press Ctrl+C in the terminal to stop the server.")
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
        server.server_close()


if __name__ == "__main__":
    main()
```

## source/data_ingestion.py

```python
"""Data Ingestion Module.

Loads and validates assistant profiles and kindergarten commute distance matrices,
seeding them into persistent storage in full alignment with weekly availability.
"""

import csv
import datetime
import json
import os
from typing import List, Optional

try:
    from source.database import DatabaseGateway
    from source.models import GardenDistance, Substitute
except ImportError:
    from .database import DatabaseGateway
    from .models import GardenDistance, Substitute


class DataIngestionService:
    """Service for parsing and loading pre-prepared files and default seeds."""

    def __init__(self, db_gateway: Optional[DatabaseGateway] = None) -> None:
        self.db_gateway = db_gateway or DatabaseGateway()

    def load_substitutes(self, file_path: str) -> List[Substitute]:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Substitutes file not found: {file_path}")

        substitutes = []
        if file_path.endswith(".json"):
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for item in data:
                    substitutes.append(
                        Substitute(
                            first_name=item["first_name"],
                            last_name=item["last_name"],
                            city=item.get("city", ""),
                            neighborhood=item.get("neighborhood", ""),
                            age=int(item.get("age", 0)),
                            experience_years=int(item["experience_years"]),
                            certifications=item.get("certifications", []),
                            phone_number=item.get("phone_number", ""),
                            available_days=item.get("available_days", []),
                            available_start=(item.get("available_start") or "07:30").strip(),
                            available_end=(item.get("available_end") or "15:00").strip(),
                        )
                    )
        else:
            with open(file_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    certs = [c.strip() for c in row.get("certifications", "").split(",") if c.strip()]
                    days = [d.strip() for d in row.get("available_days", "").split(",") if d.strip()]
                    substitutes.append(
                        Substitute(
                            first_name=row["first_name"],
                            last_name=row["last_name"],
                            city=row.get("city", ""),
                            neighborhood=row.get("neighborhood", ""),
                            age=int(row.get("age", 0)),
                            experience_years=int(row["experience_years"]),
                            certifications=certs,
                            phone_number=row.get("phone_number", ""),
                            available_days=days,
                            available_start=(row.get("available_start") or "").strip() or "07:30",
                            available_end=(row.get("available_end") or "").strip() or "15:00",
                        )
                    )
        return substitutes

    def load_distances(self, file_path: str) -> List[GardenDistance]:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Distances file not found: {file_path}")

        distances = []
        if file_path.endswith(".json"):
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                for item in data:
                    distances.append(
                        GardenDistance(
                            substitute_id=int(item["substitute_id"]),
                            garden_name=item["garden_name"],
                            distance_km=float(item["distance_km"]),
                        )
                    )
        else:
            with open(file_path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    distances.append(
                        GardenDistance(
                            substitute_id=int(row["substitute_id"]),
                            garden_name=row["garden_name"],
                            distance_km=float(row["distance_km"]),
                        )
                    )
        return distances

    def seed_database(self, substitutes_file: str, distances_file: str) -> int:
        subs = self.load_substitutes(substitutes_file)
        for sub in subs:
            self.db_gateway.save_substitute(sub)

        dists = self.load_distances(distances_file)
        self.db_gateway.save_distances(dists)

        return len(subs) + len(dists)

    def seed_default_data(self) -> int:
        """Seed default substitutes, distances, and weekday-aligned availability."""
        conn = self.db_gateway.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM substitutes")
        count = cursor.fetchone()[0]
        if self.db_gateway.db_path != ":memory:":
            conn.close()

        if count > 0:
            return 0

        substitutes_data = [
            Substitute(
                first_name="חן",
                last_name="כהן",
                city="ירושלים",
                neighborhood="רחביה",
                age=28,
                experience_years=5,
                certifications=["עזרה ראשונה", "חינוך מיוחד"],
                phone_number="050-1111111",
                available_days=["ראשון", "שני", "שלישי", "רביעי", "חמישי"],
                available_start="07:30",
                available_end="15:00",
            ),
            Substitute(
                first_name="מיכל",
                last_name="לוי",
                city="ירושלים",
                neighborhood="תלפיות",
                age=35,
                experience_years=10,
                certifications=["הדרכת גיל הרך"],
                phone_number="052-2222222",
                available_days=["שני", "שלישי", "רביעי"],
                available_start="07:30",
                available_end="14:30",
            ),
            Substitute(
                first_name="שרה",
                last_name="ישראלי",
                city="מבשרת ציון",
                neighborhood="רכס חלילים",
                age=24,
                experience_years=2,
                certifications=["עזרה ראשונה"],
                phone_number="054-3333333",
                available_days=["ראשון", "שלישי", "חמישי"],
                available_start="07:30",
                available_end="14:00",
            ),
        ]

        for sub in substitutes_data:
            self.db_gateway.save_substitute(sub)

        chen, michal, sarah = substitutes_data

        distances_data = [
            # חן (רחביה)
            GardenDistance(substitute_id=chen.id, garden_name="Gan Shaked", distance_km=2.5),
            GardenDistance(substitute_id=chen.id, garden_name="Gan Rimon", distance_km=5.0),
            # מיכל (תלפיות)
            GardenDistance(substitute_id=michal.id, garden_name="Gan Shaked", distance_km=6.0),
            GardenDistance(substitute_id=michal.id, garden_name="Gan Rimon", distance_km=2.0),
            # שרה (מבשרת ציון)
            GardenDistance(substitute_id=sarah.id, garden_name="Gan Shaked", distance_km=9.0),
            GardenDistance(substitute_id=sarah.id, garden_name="Gan Rimon", distance_km=14.0),
        ]

        self.db_gateway.save_distances(distances_data)

        # סנכרון זמינות לפי ימי השבוע:
        # 2026-11-22 = יום ראשון (חן ושרה פנויות, מיכל לא עובדת בימי ראשון)
        # 2026-11-23 = יום שני (חן ומיכל פנויות, שרה לא עובדת בימי שני)
        test_dates = ["2026-11-22", "2026-11-23"]
        for date_str in test_dates:
            weekday_name = DatabaseGateway.HEBREW_WEEKDAYS[
                datetime.date.fromisoformat(date_str).weekday()
            ]
            for sub in substitutes_data:
                is_free = weekday_name in sub.available_days
                self.db_gateway.set_availability(sub.id, date_str, is_available=is_free)

        return len(substitutes_data) + len(distances_data)


if __name__ == "__main__":
    db = DatabaseGateway("substitutes.db")
    service = DataIngestionService(db)
    inserted = service.seed_default_data()
    print(f"Database seeded successfully ({inserted} records).")
```

## source/data_store.py

```python
"""Structured live data store for kindergartens, substitutes, distances, absences, shifts, outreach threads, and escalations.

Provides an in-memory and optional JSON-backed store shared across the
coordinator app, automatic Stage 3 ranking engine, and WhatsApp outreach pipeline.
Compatible with Python 3.8+.
"""

import copy
import datetime
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from source.database import DatabaseGateway
    from source.models import AbsenceRequest, GardenDistance, Substitute
except ImportError:
    from .database import DatabaseGateway
    from .models import AbsenceRequest, GardenDistance, Substitute


GARDEN_ALIASES: Dict[str, str] = {
    "gan shaked": "גן שקד",
    "גן שקד": "גן שקד",
    "gan rimon": "גן רימון",
    "גן רימון": "גן רימון",
    "gan alon": "גן אלון",
    "גן אלון": "גן אלון",
}


DEFAULT_GARDEN_HOURS: Dict[str, Tuple[str, str]] = {
    "גן שקד": ("08:00", "14:00"),
    "גן רימון": ("07:30", "13:30"),
    "גן אלון": ("08:00", "13:30"),
}


DEFAULT_SUBSTITUTES: List[Dict[str, Any]] = [
    {
        "substitute_id": 1,
        "first_name": "חן",
        "last_name": "כהן",
        "full_name": "חן כהן",
        "city": "ירושלים",
        "neighborhood": "רחביה",
        "age": 29,
        "experience_years": 5,
        "certifications": ["עזרה ראשונה", "חינוך מיוחד"],
        "phone_number": "050-1111111",
        "available_days": ["ראשון", "שני", "שלישי", "רביעי", "חמישי"],
        "available_start": "07:30",
        "available_end": "15:00",
    },
    {
        "substitute_id": 2,
        "first_name": "מיכל",
        "last_name": "לוי",
        "full_name": "מיכל לוי",
        "city": "ירושלים",
        "neighborhood": "תלפיות",
        "age": 27,
        "experience_years": 4,
        "certifications": ["עזרה ראשונה"],
        "phone_number": "050-2222222",
        "available_days": ["ראשון", "שני", "רביעי", "חמישי"],
        "available_start": "07:30",
        "available_end": "14:30",
    },
    {
        "substitute_id": 3,
        "first_name": "שרה",
        "last_name": "לוי",
        "full_name": "שרה לוי",
        "city": "ירושלים",
        "neighborhood": "בית הכרם",
        "age": 25,
        "experience_years": 3,
        "certifications": ["עזרה ראשונה"],
        "phone_number": "050-3333333",
        "available_days": ["ראשון", "שלישי", "רביעי", "שישי"],
        "available_start": "07:30",
        "available_end": "14:00",
    },
    {
        "substitute_id": 4,
        "first_name": "רחל",
        "last_name": "כהן",
        "full_name": "רחל כהן",
        "city": "ירושלים",
        "neighborhood": "קטמון",
        "age": 33,
        "experience_years": 6,
        "certifications": ["עזרה ראשונה", "גיל הרך"],
        "phone_number": "050-4444444",
        "available_days": ["ראשון", "שני", "שלישי", "חמישי"],
        "available_start": "07:30",
        "available_end": "15:00",
    },
    {
        "substitute_id": 5,
        "first_name": "נועה",
        "last_name": "ישראלי",
        "full_name": "נועה ישראלי",
        "city": "ירושלים",
        "neighborhood": "בקעה",
        "age": 23,
        "experience_years": 2,
        "certifications": [],
        "phone_number": "050-5555555",
        "available_days": ["שני", "חמישי", "שישי"],
        "available_start": "08:00",
        "available_end": "14:00",
    },
    {
        "substitute_id": 6,
        "first_name": "מאיה",
        "last_name": "אברהם",
        "full_name": "מאיה אברהם",
        "city": "ירושלים",
        "neighborhood": "גילה",
        "age": 28,
        "experience_years": 4,
        "certifications": ["עזרה ראשונה"],
        "phone_number": "050-6666666",
        "available_days": ["ראשון", "שני", "שלישי", "רביעי", "חמישי"],
        "available_start": "08:00",
        "available_end": "14:30",
    },
    {
        "substitute_id": 7,
        "first_name": "יעל",
        "last_name": "גולן",
        "full_name": "יעל גולן",
        "city": "ירושלים",
        "neighborhood": "רמות",
        "age": 35,
        "experience_years": 7,
        "certifications": ["עזרה ראשונה", "חינוך מיוחד"],
        "phone_number": "050-7777777",
        "available_days": ["ראשון", "שלישי", "רביעי", "חמישי"],
        "available_start": "07:30",
        "available_end": "15:00",
    },
]


DEFAULT_GARDEN_DISTANCES: List[Dict[str, Any]] = [
    {"substitute_id": 1, "garden_name": "גן שקד", "distance_km": 1.1},
    {"substitute_id": 1, "garden_name": "גן רימון", "distance_km": 4.2},
    {"substitute_id": 1, "garden_name": "גן אלון", "distance_km": 3.5},
    {"substitute_id": 2, "garden_name": "גן שקד", "distance_km": 4.0},
    {"substitute_id": 2, "garden_name": "גן רימון", "distance_km": 0.9},
    {"substitute_id": 2, "garden_name": "גן אלון", "distance_km": 6.4},
    {"substitute_id": 3, "garden_name": "גן שקד", "distance_km": 3.2},
    {"substitute_id": 3, "garden_name": "גן רימון", "distance_km": 6.1},
    {"substitute_id": 3, "garden_name": "גן אלון", "distance_km": 0.8},
    {"substitute_id": 4, "garden_name": "גן שקד", "distance_km": 2.3},
    {"substitute_id": 4, "garden_name": "גן רימון", "distance_km": 2.6},
    {"substitute_id": 4, "garden_name": "גן אלון", "distance_km": 4.9},
    {"substitute_id": 5, "garden_name": "גן שקד", "distance_km": 2.9},
    {"substitute_id": 5, "garden_name": "גן רימון", "distance_km": 1.8},
    {"substitute_id": 5, "garden_name": "גן אלון", "distance_km": 5.5},
    {"substitute_id": 6, "garden_name": "גן שקד", "distance_km": 7.4},
    {"substitute_id": 6, "garden_name": "גן רימון", "distance_km": 4.8},
    {"substitute_id": 6, "garden_name": "גן אלון", "distance_km": 8.9},
    {"substitute_id": 7, "garden_name": "גן שקד", "distance_km": 6.8},
    {"substitute_id": 7, "garden_name": "גן רימון", "distance_km": 9.5},
    {"substitute_id": 7, "garden_name": "גן אלון", "distance_km": 5.7},
]


DEFAULT_KINDERGARTENS: Dict[str, Dict[str, Any]] = {
    "גן שקד": {
        "address": "רחוב הזית 12, רחביה, ירושלים",
        "parking_info": "חניה חינם ברחוב הסמוך (כחול-לבן לתושבי האזור, חניון ציבורי במרחק 3 דקות הליכה)",
        "staff_members": ["רונית לוי (גננת)", "דנה אברהם (סייעת קבועה)"],
        "hourly_rate": 55.0,
        "special_notes": "גן שילוב עם 22 ילדים בגילאי 4-5. יש ילד עם אלרגיה לבוטנים - נדרשת הקפדה על סביבה נקייה מבוטנים.",
    },
    "גן רימון": {
        "address": "דרך חברון 45, תלפיות, ירושלים",
        "parking_info": "חניון עירוני צמוד לשער הגן (ללא עלות לצוות)",
        "staff_members": ["מירי כץ (גננת)", "אורית שמעוני (סייעת קבועה)"],
        "hourly_rate": 58.0,
        "special_notes": "כניסה מהשער האחורי ליד גינת המשחקים. ארוחת בוקר משותפת בשעה 09:00.",
    },
    "גן אלון": {
        "address": "שדרות הרצל 18, בית הכרם, ירושלים",
        "parking_info": "אין חניה צמודה; מומלץ להגיע בתחבורה ציבורית (תחנת רכבת קלה במרחק 4 דקות)",
        "staff_members": ["יעל מזרחי (גננת)", "תמר ביטון (סייעת קבועה)"],
        "hourly_rate": 52.0,
        "special_notes": "גן חובה (גילאי 5-6), חוג מוזיקה בימי שלישי.",
    },
}


DEFAULT_SHIFTS: List[Dict[str, Any]] = [
    {
        "garden_name": "גן שקד",
        "shift_date": "2026-11-22",
        "shift_hours": "08:00-14:00",
        "status": "OPEN",
        "assigned_candidate": None,
        "arrival_time": None,
    },
    {
        "garden_name": "גן שקד",
        "shift_date": "2026-11-23",
        "shift_hours": "08:00-14:00",
        "status": "OPEN",
        "assigned_candidate": None,
        "arrival_time": None,
    },
    {
        "garden_name": "גן שקד",
        "shift_date": "2026-12-01",
        "shift_hours": "08:00-14:00",
        "status": "OPEN",
        "assigned_candidate": None,
        "arrival_time": None,
    },
    {
        "garden_name": "גן רימון",
        "shift_date": "2026-11-22",
        "shift_hours": "07:30-13:30",
        "status": "ASSIGNED",
        "assigned_candidate": "מיכל לוי",
        "arrival_time": "07:30",
    },
    {
        "garden_name": "גן רימון",
        "shift_date": "2026-11-24",
        "shift_hours": "07:30-13:30",
        "status": "OPEN",
        "assigned_candidate": None,
        "arrival_time": None,
    },
    {
        "garden_name": "גן אלון",
        "shift_date": "2026-11-22",
        "shift_hours": "08:00-13:30",
        "status": "OPEN",
        "assigned_candidate": None,
        "arrival_time": None,
    },
]


class LiveDataStore:
    """In-memory and optional JSON-backed store for kindergartens, substitutes, distances, absences, shifts, outreach threads, and escalations."""

    def __init__(
        self,
        json_path: Optional[str] = None,
        auto_load: bool = True,
        db_path: Optional[str] = None,
    ) -> None:
        self.json_path: Optional[str] = json_path
        if db_path is not None:
            self.db_path: str = db_path
        elif json_path:
            self.db_path = os.path.join(
                os.path.dirname(os.path.abspath(json_path)), "substitutes.db"
            )
        else:
            self.db_path = ":memory:"

        if self.db_path != ":memory:":
            db_parent = os.path.dirname(os.path.abspath(self.db_path))
            if db_parent and not os.path.exists(db_parent):
                os.makedirs(db_parent, exist_ok=True)

        self.db = DatabaseGateway(self.db_path)
        self._last_mtime: Optional[float] = None
        self._kindergartens: Dict[str, Dict[str, Any]] = {}
        self._substitutes: List[Dict[str, Any]] = []
        self._garden_distances: List[Dict[str, Any]] = []
        self._shifts: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self._escalations: List[Dict[str, Any]] = []
        self._ticket_counter: int = 0
        self._absences: List[Dict[str, Any]] = []
        self._absence_counter: int = 0
        self._notifications: List[Dict[str, Any]] = []
        self._notification_counter: int = 0
        self._outreach_threads: List[Dict[str, Any]] = []
        self._outreach_counter: int = 0

        if json_path and auto_load and os.path.exists(json_path):
            self.load_from_json(json_path)
        else:
            self.reset()
        self._sync_reference_data_to_db()

    def reload_if_changed(self) -> None:
        """Reload state from JSON if another local process updated the file."""
        if not self.json_path or not os.path.exists(self.json_path):
            return
        try:
            mtime = os.path.getmtime(self.json_path)
            if self._last_mtime is None or mtime > self._last_mtime:
                self.load_from_json(self.json_path)
        except OSError:
            pass

    def reset(self) -> None:
        """Reset all kindergartens, substitutes, distances, absences, shifts, outreach threads, and escalations to defaults."""
        self._kindergartens = copy.deepcopy(DEFAULT_KINDERGARTENS)
        self._substitutes = copy.deepcopy(DEFAULT_SUBSTITUTES)
        self._garden_distances = copy.deepcopy(DEFAULT_GARDEN_DISTANCES)
        self._shifts = {}
        for shift in DEFAULT_SHIFTS:
            key = (shift["garden_name"], shift["shift_date"])
            self._shifts[key] = copy.deepcopy(shift)
        self._escalations = []
        self._ticket_counter = 0
        self._absences = []
        self._absence_counter = 0
        self._notifications = []
        self._notification_counter = 0
        self._outreach_threads = []
        self._outreach_counter = 0
        self._persist_if_configured()

    def _persist_if_configured(self) -> None:
        """Persist current state to disk if a JSON file path is configured."""
        if self.json_path:
            self.save_to_json(self.json_path)

    def _sync_reference_data_to_db(self) -> None:
        """Sync substitutes and garden distances into SQLite when substitutes table is empty."""
        conn = self.db.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM substitutes")
        count = cursor.fetchone()[0]
        if self.db.db_path != ":memory:":
            conn.close()

        if count > 0:
            return

        for sub in self._substitutes:
            sub_id = sub.get("substitute_id")
            self.db.save_substitute(
                Substitute(
                    id=int(sub_id) if sub_id is not None else None,
                    first_name=sub.get("first_name", ""),
                    last_name=sub.get("last_name", ""),
                    city=sub.get("city", ""),
                    neighborhood=sub.get("neighborhood", ""),
                    age=int(sub.get("age", 0) or 0),
                    experience_years=int(sub.get("experience_years", 0) or 0),
                    certifications=list(sub.get("certifications", [])),
                    phone_number=sub.get("phone_number", ""),
                    available_days=list(sub.get("available_days", [])),
                    available_start=sub.get("available_start") or "07:30",
                    available_end=sub.get("available_end") or "15:00",
                )
            )

        distances = [
            GardenDistance(
                substitute_id=int(dist["substitute_id"]),
                garden_name=dist["garden_name"],
                distance_km=float(dist["distance_km"]),
            )
            for dist in self._garden_distances
        ]
        if distances:
            self.db.save_distances(distances)

    def _mirror_assignment_to_db(
        self,
        garden_name: str,
        shift_date: str,
        shift_hours: str,
        candidate_name: str,
    ) -> None:
        """Mirror a shift assignment into the SQLite absences table."""
        sub = self.get_substitute(candidate_name)
        if not sub or sub.get("substitute_id") is None:
            return
        substitute_id = int(sub["substitute_id"])

        search_names = self.db.GARDEN_ALIASES.get(
            garden_name.strip().lower(), [garden_name]
        )
        placeholders = ",".join(["?"] * len(search_names))
        conn = self.db.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            f"""
            SELECT id FROM absences
            WHERE garden_name IN ({placeholders}) AND date = ? AND status != 'FILLED'
            ORDER BY id DESC LIMIT 1
            """,
            tuple(search_names) + (shift_date,),
        )
        row = cursor.fetchone()
        if self.db.db_path != ":memory:":
            conn.close()

        if row is not None:
            absence_id = int(row["id"])
        else:
            start_t, _, end_t = (shift_hours or "08:00-14:00").partition("-")
            absence_id = self.db.create_absence(
                AbsenceRequest(
                    garden_name=garden_name,
                    date=shift_date,
                    start_time=(start_t or "08:00").strip(),
                    end_time=(end_t or "14:00").strip(),
                    status="OPEN",
                )
            )
        self.db.update_assignment(absence_id, substitute_id, status="FILLED")

    def save_to_json(self, path: Optional[str] = None) -> None:
        """Serialize the current store state to a UTF-8 JSON file."""
        target_path = path or self.json_path
        if not target_path:
            raise ValueError("No JSON path specified for saving LiveDataStore.")

        parent_dir = os.path.dirname(os.path.abspath(target_path))
        if parent_dir and not os.path.exists(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)

        payload = {
            "kindergartens": self._kindergartens,
            "substitutes": self._substitutes,
            "garden_distances": self._garden_distances,
            "shifts": list(self._shifts.values()),
            "escalations": self._escalations,
            "ticket_counter": self._ticket_counter,
            "absences": self._absences,
            "absence_counter": self._absence_counter,
            "notifications": self._notifications,
            "notification_counter": self._notification_counter,
            "outreach_threads": self._outreach_threads,
            "outreach_counter": self._outreach_counter,
        }
        with open(target_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        try:
            self._last_mtime = os.path.getmtime(target_path)
        except OSError:
            pass

    def load_from_json(self, path: Optional[str] = None) -> None:
        """Load store state from a UTF-8 JSON file and migrate any legacy substitute fields."""
        target_path = path or self.json_path
        if not target_path:
            raise ValueError("No JSON path specified for loading LiveDataStore.")
        if not os.path.exists(target_path):
            raise FileNotFoundError(f"Data store JSON file not found: {target_path}")

        with open(target_path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)

        self._kindergartens = copy.deepcopy(payload.get("kindergartens", {}))

        raw_subs = payload.get("substitutes")
        needs_migration = False
        if not raw_subs:
            self._substitutes = copy.deepcopy(DEFAULT_SUBSTITUTES)
            needs_migration = True
        else:
            defaults_by_id = {int(s["substitute_id"]): s for s in DEFAULT_SUBSTITUTES}
            defaults_by_name = {s["full_name"]: s for s in DEFAULT_SUBSTITUTES}
            migrated_subs: List[Dict[str, Any]] = []
            for idx, sub in enumerate(raw_subs, start=1):
                item = copy.deepcopy(sub)
                sub_id = int(item.get("substitute_id") or idx)
                item["substitute_id"] = sub_id
                full_name = (
                    item.get("full_name")
                    or f"{item.get('first_name', '')} {item.get('last_name', '')}".strip()
                )
                item["full_name"] = full_name
                default_ref = defaults_by_id.get(sub_id) or defaults_by_name.get(full_name) or {}

                if "available_days" not in item:
                    item["available_days"] = copy.deepcopy(
                        default_ref.get(
                            "available_days",
                            ["ראשון", "שני", "שלישי", "רביעי", "חמישי"],
                        )
                    )
                    needs_migration = True
                if not item.get("available_start"):
                    item["available_start"] = default_ref.get("available_start", "07:30")
                    needs_migration = True
                if not item.get("available_end"):
                    item["available_end"] = default_ref.get("available_end", "15:00")
                    needs_migration = True
                if "age" not in item:
                    item["age"] = default_ref.get("age", 28)
                    needs_migration = True
                migrated_subs.append(item)
            self._substitutes = migrated_subs

        raw_dists = payload.get("garden_distances")
        if not raw_dists:
            self._garden_distances = copy.deepcopy(DEFAULT_GARDEN_DISTANCES)
            needs_migration = True
        else:
            self._garden_distances = copy.deepcopy(raw_dists)

        self._shifts = {}
        for shift in payload.get("shifts", []):
            key = (shift["garden_name"], shift["shift_date"])
            self._shifts[key] = copy.deepcopy(shift)
        self._escalations = copy.deepcopy(payload.get("escalations", []))
        self._absences = copy.deepcopy(payload.get("absences", []))
        self._notifications = copy.deepcopy(payload.get("notifications", []))
        self._outreach_threads = copy.deepcopy(payload.get("outreach_threads", []))

        max_seq = self._max_ticket_sequence(self._escalations)
        stored_counter = int(payload.get("ticket_counter", 0))
        self._ticket_counter = max(stored_counter, max_seq)

        max_abs = max([int(a.get("absence_id", 0)) for a in self._absences] + [0])
        self._absence_counter = max(int(payload.get("absence_counter", 0)), max_abs)

        max_notif = self._max_ticket_sequence(
            [{"ticket_id": n.get("notification_id", "")} for n in self._notifications]
        )
        self._notification_counter = max(int(payload.get("notification_counter", 0)), max_notif)

        max_out = self._max_ticket_sequence(
            [{"ticket_id": t.get("thread_id", "")} for t in self._outreach_threads]
        )
        self._outreach_counter = max(int(payload.get("outreach_counter", 0)), max_out)

        try:
            self._last_mtime = os.path.getmtime(target_path)
        except OSError:
            pass

        if needs_migration and self.json_path:
            self.save_to_json(self.json_path)

    @staticmethod
    def _max_ticket_sequence(escalations: List[Dict[str, Any]]) -> int:
        """Return the highest numeric ticket suffix among loaded records."""
        max_num = 0
        for item in escalations:
            ticket_id = str(item.get("ticket_id", ""))
            match = re.search(r"(\d+)$", ticket_id)
            if match:
                max_num = max(max_num, int(match.group(1)))
        return max_num

    def list_substitutes(self) -> List[Dict[str, Any]]:
        """Return copies of all registered substitute candidates."""
        return copy.deepcopy(self._substitutes)

    def update_substitute_availability(
        self,
        substitute_id: int,
        available_days: List[str],
        available_start: Optional[str] = None,
        available_end: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Update working days and hours for a substitute candidate."""
        self.reload_if_changed()
        valid_days = {"ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי"}
        cleaned_days = [d.strip() for d in available_days if d and d.strip() in valid_days]
        for sub in self._substitutes:
            if int(sub.get("substitute_id", -1)) == int(substitute_id):
                sub["available_days"] = cleaned_days
                if available_start:
                    sub["available_start"] = available_start.strip()
                if available_end:
                    sub["available_end"] = available_end.strip()
                self._persist_if_configured()
                self.db.update_substitute_schedule(
                    substitute_id=int(substitute_id),
                    available_days=cleaned_days,
                    available_start=sub.get("available_start"),
                    available_end=sub.get("available_end"),
                )
                return copy.deepcopy(sub)
        raise KeyError(f"לא נמצאה סייעת עם מזהה {substitute_id}.")

    def list_garden_distances(self) -> List[Dict[str, Any]]:
        """Return copies of all substitute-to-garden distance records."""
        return copy.deepcopy(self._garden_distances)

    def get_substitute(self, candidate_name: str) -> Optional[Dict[str, Any]]:
        """Retrieve a substitute record by full name, or None if not found."""
        cleaned = (candidate_name or "").strip()
        if not cleaned:
            return None
        for sub in self._substitutes:
            full = sub.get("full_name") or f"{sub.get('first_name', '')} {sub.get('last_name', '')}".strip()
            if full == cleaned:
                return copy.deepcopy(sub)
        return None

    def resolve_garden_name(self, garden_name: str) -> str:
        """Normalize garden names and map known aliases to canonical Hebrew names."""
        cleaned = (garden_name or "").strip()
        if not cleaned:
            return ""
        if cleaned in self._kindergartens:
            return cleaned
        alias = GARDEN_ALIASES.get(cleaned.lower())
        if alias and alias in self._kindergartens:
            return alias
        return cleaned

    def get_garden(self, garden_name: str) -> Optional[Dict[str, Any]]:
        """Retrieve a kindergarten record by name, or None if not found."""
        canonical = self.resolve_garden_name(garden_name)
        record = self._kindergartens.get(canonical)
        if record is None:
            return None
        result = copy.deepcopy(record)
        result["garden_name"] = canonical
        return result

    def list_gardens(self) -> List[str]:
        """Return all registered kindergarten names."""
        return list(self._kindergartens.keys())

    def get_shift(self, garden_name: str, shift_date: str) -> Optional[Dict[str, Any]]:
        """Retrieve a shift record by kindergarten name and date, or None if absent."""
        self.reload_if_changed()
        canonical_garden = self.resolve_garden_name(garden_name)
        clean_date = (shift_date or "").strip()
        record = self._shifts.get((canonical_garden, clean_date))
        if record is None:
            return None
        return copy.deepcopy(record)

    def list_shifts(self) -> List[Dict[str, Any]]:
        """Return copies of all shift records in the store."""
        self.reload_if_changed()
        return [copy.deepcopy(shift) for shift in self._shifts.values()]

    def add_shift(
        self,
        garden_name: str,
        shift_date: str,
        shift_hours: str,
        status: str = "OPEN",
        assigned_candidate: Optional[str] = None,
        arrival_time: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Add or replace a shift record in the store."""
        self.reload_if_changed()
        canonical_garden = self.resolve_garden_name(garden_name)
        clean_date = (shift_date or "").strip()
        if status not in ("OPEN", "ASSIGNED"):
            raise ValueError(f"Invalid shift status: {status!r}")
        record: Dict[str, Any] = {
            "garden_name": canonical_garden,
            "shift_date": clean_date,
            "shift_hours": shift_hours.strip(),
            "status": status,
            "assigned_candidate": assigned_candidate,
            "arrival_time": arrival_time,
        }
        self._shifts[(canonical_garden, clean_date)] = record
        self._persist_if_configured()
        return copy.deepcopy(record)

    def assign_shift(
        self,
        garden_name: str,
        shift_date: str,
        candidate_name: str,
        arrival_time: Optional[str] = None,
    ) -> Tuple[bool, Dict[str, Any]]:
        """Attempt to assign a candidate to an open shift without double-booking."""
        self.reload_if_changed()
        canonical_garden = self.resolve_garden_name(garden_name)
        clean_date = (shift_date or "").strip()
        key = (canonical_garden, clean_date)
        shift = self._shifts.get(key)
        if shift is None:
            raise KeyError(f"Shift not found for {canonical_garden} on {clean_date}")

        if shift["status"] == "ASSIGNED":
            return False, copy.deepcopy(shift)

        shift["status"] = "ASSIGNED"
        shift["assigned_candidate"] = candidate_name.strip()
        shift["arrival_time"] = arrival_time
        self._persist_if_configured()
        self._mirror_assignment_to_db(
            garden_name=canonical_garden,
            shift_date=clean_date,
            shift_hours=shift.get("shift_hours", "08:00-14:00"),
            candidate_name=candidate_name.strip(),
        )
        return True, copy.deepcopy(shift)

    # ------------------------------------------------------------------
    # Coordinator Absence Reporting, Auto-Ranking & Closure Notifications
    # ------------------------------------------------------------------

    def create_absence_request(
        self,
        garden_name: str,
        shift_date: str,
        start_time: str,
        end_time: str,
        absent_staff_member: str = "",
        notes: str = "",
        requirements: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Open a new sudden-absence call and ensure a matching OPEN shift exists."""
        self.reload_if_changed()
        canonical_garden = self.resolve_garden_name(garden_name)
        if self.get_garden(canonical_garden) is None:
            raise ValueError(f"הגן '{garden_name}' לא נמצא במערכת.")

        clean_date = (shift_date or "").strip()
        try:
            datetime.date.fromisoformat(clean_date)
        except ValueError as exc:
            raise ValueError("פורמט תאריך לא תקין. יש להזין תאריך בפורמט YYYY-MM-DD.") from exc

        clean_start = (start_time or "").strip()
        clean_end = (end_time or "").strip()
        time_re = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
        m_start = time_re.match(clean_start)
        m_end = time_re.match(clean_end)
        if not m_start or not m_end:
            raise ValueError("פורמט שעות לא תקין. יש להזין שעות בפורמט HH:MM.")

        norm_start = f"{int(m_start.group(1)):02d}:{m_start.group(2)}"
        norm_end = f"{int(m_end.group(1)):02d}:{m_end.group(2)}"
        if norm_start >= norm_end:
            raise ValueError("שעת הסיום חייבת להיות מאוחרת משעת ההתחלה.")

        for existing in self._absences:
            if (
                existing["garden_name"] == canonical_garden
                and existing["date"] == clean_date
                and existing["status"] in ("OPEN", "IN_PROGRESS")
            ):
                raise ValueError(
                    f"כבר קיימת קריאת היעדרות פתוחה ({existing['ticket_code']}) "
                    f"עבור {canonical_garden} בתאריך {clean_date}."
                )

        existing_shift = self._shifts.get((canonical_garden, clean_date))
        if existing_shift and existing_shift.get("status") == "ASSIGNED":
            holder = existing_shift.get("assigned_candidate") or "מחליפה"
            raise ValueError(
                f"המשמרת ב{canonical_garden} בתאריך {clean_date} כבר מאוישת על ידי {holder}."
            )

        self._absence_counter += 1
        absence_id = self._absence_counter
        ticket_code = f"ABS-{absence_id:04d}"
        shift_hours = f"{norm_start}-{norm_end}"

        self._shifts[(canonical_garden, clean_date)] = {
            "garden_name": canonical_garden,
            "shift_date": clean_date,
            "shift_hours": shift_hours,
            "status": "OPEN",
            "assigned_candidate": None,
            "arrival_time": None,
        }

        record: Dict[str, Any] = {
            "absence_id": absence_id,
            "ticket_code": ticket_code,
            "garden_name": canonical_garden,
            "date": clean_date,
            "start_time": norm_start,
            "end_time": norm_end,
            "shift_hours": shift_hours,
            "absent_staff_member": (absent_staff_member or "").strip(),
            "notes": (notes or "").strip(),
            "requirements": list(requirements or []),
            "status": "OPEN",
            "day_of_week": "",
            "ranked_candidates": [],
            "excluded_candidates": [],
            "contacted_candidates": [],
            "assigned_substitute_id": None,
            "assigned_candidate_name": None,
            "arrival_time": None,
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        self._absences.append(record)
        self._persist_if_configured()
        self.db.create_absence(
            AbsenceRequest(
                garden_name=canonical_garden,
                date=clean_date,
                start_time=norm_start,
                end_time=norm_end,
                status="OPEN",
                requirements=list(requirements or []),
                absent_staff_member=(absent_staff_member or "").strip(),
                notes=(notes or "").strip(),
            )
        )
        return copy.deepcopy(record)

    def save_absence_ranking(
        self,
        ticket_code: str,
        day_of_week: str,
        ranked_candidates: List[Dict[str, Any]],
        excluded_candidates: List[Dict[str, Any]],
        contacted_candidates: Optional[List[str]] = None,
        new_status: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Attach automatic Stage 3 ranking results and outreach status to an absence request."""
        self.reload_if_changed()
        for item in self._absences:
            if item["ticket_code"] == ticket_code:
                item["day_of_week"] = day_of_week
                item["ranked_candidates"] = copy.deepcopy(ranked_candidates)
                item["excluded_candidates"] = copy.deepcopy(excluded_candidates)
                if contacted_candidates is not None:
                    item["contacted_candidates"] = list(contacted_candidates)
                if new_status:
                    item["status"] = new_status
                self._persist_if_configured()
                return copy.deepcopy(item)
        return None

    def list_absence_requests(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return copies of all absence requests (newest first)."""
        self.reload_if_changed()
        items = self._absences
        if status:
            items = [a for a in items if a.get("status") == status]
        return [copy.deepcopy(a) for a in reversed(items)]

    def update_absence_status(
        self,
        garden_name: str,
        shift_date: str,
        status: str,
        assigned_candidate: Optional[str] = None,
        arrival_time: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Update the matching absence request status and emit a coordinator alert when filled."""
        self.reload_if_changed()
        canonical_garden = self.resolve_garden_name(garden_name)
        clean_date = (shift_date or "").strip()

        target: Optional[Dict[str, Any]] = None
        for item in reversed(self._absences):
            if (
                item["garden_name"] == canonical_garden
                and item["date"] == clean_date
                and item["status"] in ("OPEN", "IN_PROGRESS")
            ):
                target = item
                break

        if target is None:
            return None

        target["status"] = status
        if assigned_candidate:
            target["assigned_candidate_name"] = assigned_candidate.strip()
            sub = self.get_substitute(assigned_candidate)
            if sub and sub.get("substitute_id") is not None:
                target["assigned_substitute_id"] = int(sub["substitute_id"])
        if arrival_time is not None:
            target["arrival_time"] = arrival_time

        if status == "FILLED" and assigned_candidate:
            self._notification_counter += 1
            notif_id = f"NOTIF-{self._notification_counter:04d}"
            arr_text = f", שעת הגעה: {arrival_time}" if arrival_time else " (הגעה בזמן)"
            self._notifications.append(
                {
                    "notification_id": notif_id,
                    "absence_code": target["ticket_code"],
                    "title": f"השיבוץ נסגר ({target['ticket_code']}): {canonical_garden}",
                    "message": (
                        f"הסייעת {assigned_candidate.strip()} שובצה למשמרת ב{canonical_garden} "
                        f"בתאריך {clean_date} ({target['shift_hours']}){arr_text}."
                    ),
                    "garden_name": canonical_garden,
                    "shift_date": clean_date,
                    "candidate_name": assigned_candidate.strip(),
                    "arrival_time": arrival_time,
                    "is_read": False,
                    "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
                }
            )

        self._persist_if_configured()
        return copy.deepcopy(target)

    # ------------------------------------------------------------------
    # WhatsApp Outreach Threads (Stage 4 -> Stage 5 Auto-Assignment)
    # ------------------------------------------------------------------

    def create_outreach_thread(
        self,
        absence_code: str,
        garden_name: str,
        shift_date: str,
        shift_hours: str,
        rank: int,
        substitute_id: int,
        candidate_name: str,
        candidate_phone: str,
        score: float,
        initial_message: str,
    ) -> Dict[str, Any]:
        """Create and persist a WhatsApp outreach conversation thread for a ranked candidate."""
        self.reload_if_changed()
        self._outreach_counter += 1
        thread_id = f"WA-{self._outreach_counter:04d}"
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        record: Dict[str, Any] = {
            "thread_id": thread_id,
            "absence_code": absence_code,
            "garden_name": self.resolve_garden_name(garden_name),
            "shift_date": shift_date,
            "shift_hours": shift_hours,
            "rank": int(rank),
            "substitute_id": int(substitute_id),
            "candidate_name": candidate_name.strip(),
            "candidate_phone": candidate_phone.strip(),
            "score": float(score),
            "status": "SENT",  # SENT | PENDING | QUESTION_ANSWERED | CONFIRMED_ASSIGNED | DECLINED | CLOSED_FILLED | ESCALATED
            "extracted_status": "SENT",
            "arrival_time": None,
            "delay_minutes": 0,
            "confidence": None,
            "extraction_notes": "",
            "messages": [
                {
                    "sender": "bot",
                    "text": initial_message,
                    "timestamp": now_iso,
                }
            ],
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        self._outreach_threads.append(record)
        self._persist_if_configured()
        return copy.deepcopy(record)

    def get_outreach_thread(self, thread_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a single outreach thread by ID."""
        self.reload_if_changed()
        for t in self._outreach_threads:
            if t["thread_id"] == thread_id:
                return copy.deepcopy(t)
        return None

    def list_outreach_threads(self, absence_code: Optional[str] = None) -> List[Dict[str, Any]]:
        """Return all outreach threads (optionally filtered by absence_code, ordered by rank)."""
        self.reload_if_changed()
        items = self._outreach_threads
        if absence_code:
            items = [t for t in items if t.get("absence_code") == absence_code]
        return [copy.deepcopy(t) for t in sorted(items, key=lambda x: (x.get("absence_code", ""), x.get("rank", 99)))]

    def append_outreach_message(
        self,
        thread_id: str,
        sender: str,
        text: str,
        new_status: Optional[str] = None,
        extracted_constraints: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Append a message ('candidate' or 'bot') to an outreach thread and optionally update status/constraints."""
        self.reload_if_changed()
        now_iso = datetime.datetime.now().isoformat(timespec="seconds")
        for t in self._outreach_threads:
            if t["thread_id"] == thread_id:
                t["messages"].append(
                    {
                        "sender": sender,
                        "text": text,
                        "timestamp": now_iso,
                    }
                )
                if new_status:
                    t["status"] = new_status
                if extracted_constraints:
                    if "willingness" in extracted_constraints:
                        t["extracted_status"] = extracted_constraints["willingness"]
                    elif "extracted_status" in extracted_constraints:
                        t["extracted_status"] = extracted_constraints["extracted_status"]
                    if "arrival_time" in extracted_constraints:
                        t["arrival_time"] = extracted_constraints["arrival_time"]
                    if "delay_minutes" in extracted_constraints and extracted_constraints["delay_minutes"] is not None:
                        t["delay_minutes"] = int(extracted_constraints["delay_minutes"])
                    if "confidence" in extracted_constraints:
                        t["confidence"] = extracted_constraints["confidence"]
                    if "notes" in extracted_constraints:
                        t["extraction_notes"] = extracted_constraints["notes"] or ""
                    elif "extraction_notes" in extracted_constraints:
                        t["extraction_notes"] = extracted_constraints["extraction_notes"] or ""
                t["updated_at"] = now_iso
                self._persist_if_configured()
                return copy.deepcopy(t)
        return None

    def list_notifications(self, unread_only: bool = False) -> List[Dict[str, Any]]:
        """Return coordinator closure notifications (newest first)."""
        self.reload_if_changed()
        items = self._notifications
        if unread_only:
            items = [n for n in items if not n.get("is_read", False)]
        return [copy.deepcopy(n) for n in reversed(items)]

    def mark_notifications_read(self) -> None:
        """Mark all coordinator notifications as read."""
        self.reload_if_changed()
        for n in self._notifications:
            n["is_read"] = True
        self._persist_if_configured()

    def create_escalation(
        self,
        candidate_name: str,
        garden_name: str,
        shift_date: str,
        question: str,
    ) -> Dict[str, Any]:
        """Record a new coordinator escalation and return the created ticket."""
        self.reload_if_changed()
        self._ticket_counter += 1
        ticket_id = f"ESC-{self._ticket_counter:04d}"
        canonical_garden = self.resolve_garden_name(garden_name)
        record: Dict[str, Any] = {
            "ticket_id": ticket_id,
            "candidate_name": (candidate_name or "").strip(),
            "garden_name": canonical_garden,
            "shift_date": (shift_date or "").strip(),
            "question": (question or "").strip(),
            "status": "OPEN",
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        self._escalations.append(record)
        self._persist_if_configured()
        return copy.deepcopy(record)

    def list_escalations(self) -> List[Dict[str, Any]]:
        """Return copies of all logged coordinator escalations."""
        self.reload_if_changed()
        return [copy.deepcopy(item) for item in self._escalations]


_default_store: Optional[LiveDataStore] = None


def get_default_store() -> LiveDataStore:
    """Return the process-wide default LiveDataStore instance."""
    global _default_store
    if _default_store is None:
        _default_store = LiveDataStore()
    return _default_store


def set_default_store(store: LiveDataStore) -> None:
    """Replace the process-wide default LiveDataStore (useful for tests or JSON paths)."""
    global _default_store
    _default_store = store


def reset_default_store() -> LiveDataStore:
    """Reset the default LiveDataStore to initial sample data and return it."""
    store = get_default_store()
    store.reset()
    return store
```

## source/database.py

```python
"""Data Storage and Database Gateway Module.

This module provides data access and persistence abstraction for SQLite,
managing table creation, candidate filtering queries, and atomic status updates.
"""

import datetime
import json
import sqlite3
from typing import List, Optional

try:
    from source.models import (
        AbsenceRequest,
        CandidateMatch,
        GardenDistance,
        Substitute,
    )
except ImportError:
    from .models import (
        AbsenceRequest,
        CandidateMatch,
        GardenDistance,
        Substitute,
    )


class DatabaseGateway:
    """Gateway for executing SQL operations against the SQLite database."""

    GARDEN_ALIASES = {
        "gan shaked": ["Gan Shaked", "גן שקד"],
        "גן שקד": ["Gan Shaked", "גן שקד"],
        "gan rimon": ["Gan Rimon", "גן רימון"],
        "גן רימון": ["Gan Rimon", "גן רימון"],
        "gan alon": ["Gan Alon", "גן אלון"],
        "גן אלון": ["Gan Alon", "גן אלון"],
    }

    HEBREW_WEEKDAYS = {
        6: "ראשון",
        0: "שני",
        1: "שלישי",
        2: "רביעי",
        3: "חמישי",
        4: "שישי",
        5: "שבת",
    }

    def __init__(self, db_path: str = "substitutes.db") -> None:
        self.db_path = db_path
        self._memory_conn: Optional[sqlite3.Connection] = None
        self.initialize_schema()

    def get_connection(self) -> sqlite3.Connection:
        if self.db_path == ":memory:":
            if self._memory_conn is None:
                self._memory_conn = sqlite3.connect(":memory:")
                self._memory_conn.row_factory = sqlite3.Row
            return self._memory_conn
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize_schema(self) -> None:
        conn = self.get_connection()
        cursor = conn.cursor()

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS substitutes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            city TEXT,
            neighborhood TEXT,
            age INTEGER,
            experience_years INTEGER NOT NULL,
            certifications TEXT,
            phone_number TEXT DEFAULT '',
            available_days TEXT,
            available_start TEXT DEFAULT '07:30',
            available_end TEXT DEFAULT '15:00'
        )
        """)

        cursor.execute("PRAGMA table_info(substitutes)")
        existing_columns = {row[1] for row in cursor.fetchall()}
        if "available_start" not in existing_columns:
            cursor.execute(
                "ALTER TABLE substitutes ADD COLUMN available_start TEXT DEFAULT '07:30'"
            )
        if "available_end" not in existing_columns:
            cursor.execute(
                "ALTER TABLE substitutes ADD COLUMN available_end TEXT DEFAULT '15:00'"
            )

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS substitute_distances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            substitute_id INTEGER NOT NULL,
            garden_name TEXT NOT NULL,
            distance_km REAL NOT NULL,
            FOREIGN KEY (substitute_id) REFERENCES substitutes (id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS absences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            garden_name TEXT NOT NULL,
            date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            status TEXT DEFAULT 'OPEN',
            assigned_substitute_id INTEGER,
            requirements TEXT DEFAULT '',
            FOREIGN KEY (assigned_substitute_id) REFERENCES substitutes (id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS substitute_availability (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            substitute_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            is_available INTEGER DEFAULT 1,
            FOREIGN KEY (substitute_id) REFERENCES substitutes (id)
        )
        """)
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()

    def save_substitute(self, substitute: Substitute) -> int:
        conn = self.get_connection()
        cursor = conn.cursor()

        certs_json = json.dumps(substitute.certifications, ensure_ascii=False)
        days_json = json.dumps(substitute.available_days, ensure_ascii=False)
        avail_start = substitute.available_start or "07:30"
        avail_end = substitute.available_end or "15:00"

        columns = [
            "first_name",
            "last_name",
            "city",
            "neighborhood",
            "age",
            "experience_years",
            "certifications",
            "phone_number",
            "available_days",
            "available_start",
            "available_end",
        ]
        values = [
            substitute.first_name,
            substitute.last_name,
            substitute.city,
            substitute.neighborhood,
            substitute.age,
            substitute.experience_years,
            certs_json,
            substitute.phone_number,
            days_json,
            avail_start,
            avail_end,
        ]
        if substitute.id is not None:
            columns.insert(0, "id")
            values.insert(0, int(substitute.id))

        placeholders = ", ".join(["?"] * len(columns))
        cursor.execute(
            f"INSERT INTO substitutes ({', '.join(columns)}) VALUES ({placeholders})",
            tuple(values),
        )
        sub_id = int(substitute.id) if substitute.id is not None else cursor.lastrowid
        substitute.id = sub_id
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()
        return sub_id

    def update_substitute_schedule(
        self,
        substitute_id: int,
        available_days: List[str],
        available_start: Optional[str] = None,
        available_end: Optional[str] = None,
    ) -> None:
        """Update a substitute's working days and optional availability hours in SQLite."""
        set_clauses = ["available_days = ?"]
        params: list = [json.dumps(available_days, ensure_ascii=False)]
        if available_start and available_start.strip():
            set_clauses.append("available_start = ?")
            params.append(available_start.strip())
        if available_end and available_end.strip():
            set_clauses.append("available_end = ?")
            params.append(available_end.strip())
        params.append(int(substitute_id))

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            f"UPDATE substitutes SET {', '.join(set_clauses)} WHERE id = ?",
            tuple(params),
        )
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()

    def save_distances(self, distances: List[GardenDistance]) -> None:
        records = [
            (dist.substitute_id, dist.garden_name, dist.distance_km)
            for dist in distances
        ]
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.executemany(
            """
            INSERT INTO substitute_distances (substitute_id, garden_name, distance_km)
            VALUES (?, ?, ?)
            """,
            records,
        )
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()

    def set_availability(self, substitute_id: int, date: str, is_available: bool) -> None:
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO substitute_availability (substitute_id, date, is_available)
            VALUES (?, ?, ?)
            """,
            (substitute_id, date, 1 if is_available else 0),
        )
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()

    def create_absence(self, absence: AbsenceRequest) -> int:
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO absences (garden_name, date, start_time, end_time, status, requirements)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                absence.garden_name,
                absence.date,
                absence.start_time,
                absence.end_time,
                absence.status,
                ",".join(absence.requirements),
            ),
        )
        absence_id = cursor.lastrowid
        absence.absence_id = absence_id
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()
        return absence_id

    def get_candidates_for_garden(
        self,
        garden_name: str,
        target_date: str,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
    ) -> List[CandidateMatch]:
        normalized_name = garden_name.strip().lower()
        search_names = self.GARDEN_ALIASES.get(normalized_name, [garden_name])

        target_weekday = None
        try:
            parsed_date = datetime.date.fromisoformat(target_date)
            target_weekday = self.HEBREW_WEEKDAYS[parsed_date.weekday()]
        except ValueError:
            target_weekday = None

        time_filter_sql = ""
        params = list(search_names) + [target_date, target_date]
        if start_time and start_time.strip() and end_time and end_time.strip():
            time_filter_sql = "\n          AND s.available_start <= ? AND s.available_end >= ?"
            params.extend([start_time.strip(), end_time.strip()])

        query = f"""
        SELECT
            s.id, s.first_name, s.last_name, s.city, s.neighborhood,
            s.experience_years, s.certifications, s.phone_number, s.available_days,
            s.available_start, s.available_end,
            MIN(d.distance_km) AS distance_km
        FROM substitutes s
        JOIN substitute_distances d ON s.id = d.substitute_id
        WHERE d.garden_name IN ({','.join(['?'] * len(search_names))})
          AND s.id NOT IN (
              SELECT assigned_substitute_id FROM absences
              WHERE date = ? AND status = 'FILLED' AND assigned_substitute_id IS NOT NULL
          )
          AND s.id NOT IN (
              SELECT substitute_id FROM substitute_availability
              WHERE date = ? AND is_available = 0
          ){time_filter_sql}
        GROUP BY s.id
        """

        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(query, params)
        rows = cursor.fetchall()

        results = []
        for row in rows:
            days = []
            if row["available_days"]:
                try:
                    days = json.loads(row["available_days"])
                except json.JSONDecodeError:
                    days = []

            if target_weekday and days and target_weekday not in days:
                continue

            certs = []
            if row["certifications"]:
                try:
                    certs = json.loads(row["certifications"])
                except json.JSONDecodeError:
                    certs = []

            results.append(
                CandidateMatch(
                    substitute_id=row["id"],
                    first_name=row["first_name"],
                    last_name=row["last_name"],
                    city=row["city"] or "",
                    neighborhood=row["neighborhood"] or "",
                    experience_years=row["experience_years"],
                    certifications=certs,
                    distance_km=float(row["distance_km"]),
                    phone_number=row["phone_number"] or "",
                    available_start=row["available_start"] or "07:30",
                    available_end=row["available_end"] or "15:00",
                )
            )

        if self.db_path != ":memory:":
            conn.close()
        return results

    def update_assignment(
        self, absence_id: int, substitute_id: int, status: str = "FILLED"
    ) -> bool:
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE absences
            SET status = ?, assigned_substitute_id = ?
            WHERE id = ? AND status != 'FILLED'
            """,
            (status, substitute_id, absence_id),
        )
        affected = cursor.rowcount
        conn.commit()
        if self.db_path != ":memory:":
            conn.close()
        return affected > 0
```

## source/dialogue_agent.py

```python
"""Conversational Dialogue Agent Module.

Manages arrival confirmation conversations with substitute candidates over WhatsApp,
generates personalized outreach messages, and extracts schedule constraints using
the standard Chat Completions API (configured for local Ollama or OpenAI).
Applies Context Engineering best practices: role separation, structured JSON inputs,
unambiguous constraints, anti-alignment bias guards, and token-efficient few-shot examples.
Includes LLM economics tracking: token usage monitoring, prompt cache accounting,
and model tiering.
Supports Reliable Structured Outputs via Pydantic constrained decoding with graceful local fallbacks.
"""

import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from openai import OpenAI

# Ensure project root and source dir are in sys.path for direct script execution
_current_dir = Path(__file__).resolve().parent
_project_root = _current_dir.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))
if str(_current_dir) not in sys.path:
    sys.path.insert(0, str(_current_dir))

try:
    from source.models import (
        CandidateMatch,
        DialogueContext,
        ExtractedConstraints,
        ReplyExtractionSchema,
    )
except (ImportError, ModuleNotFoundError):
    try:
        from .models import (
            CandidateMatch,
            DialogueContext,
            ExtractedConstraints,
            ReplyExtractionSchema,
        )
    except (ImportError, ModuleNotFoundError):
        from models import (
            CandidateMatch,
            DialogueContext,
            ExtractedConstraints,
            ReplyExtractionSchema,
        )

load_dotenv()

MODEL = os.getenv("OPENAI_MODEL", "qwen3:4b")
OUTREACH_MODEL = os.getenv("OPENAI_OUTREACH_MODEL", MODEL)
CLASSIFIER_MODEL = os.getenv("OPENAI_CLASSIFIER_MODEL", MODEL)
BASE_URL = os.getenv("OPENAI_BASE_URL", "http://localhost:11434/v1/")
API_KEY = os.getenv("OPENAI_API_KEY", "ollama")


def _resolve_outreach_model(override: Optional[str] = None) -> str:
    """Resolve model for outreach messages with tiering fallback."""
    if override:
        return override
    base_model = os.getenv("OPENAI_MODEL", "qwen3:4b")
    return os.getenv("OPENAI_OUTREACH_MODEL", base_model)


def _resolve_classifier_model(override: Optional[str] = None) -> str:
    """Resolve model for reply classification with tiering fallback."""
    if override:
        return override
    base_model = os.getenv("OPENAI_MODEL", "qwen3:4b")
    return os.getenv("OPENAI_CLASSIFIER_MODEL", base_model)


def _get_llm_client() -> OpenAI:
    """Initialize and return the OpenAI-compatible Chat Completions client."""
    client = OpenAI(
        base_url=BASE_URL,
        api_key=API_KEY,
    )
    if not hasattr(client.chat.completions, "parse") and hasattr(client, "beta"):
        try:
            client.chat.completions.parse = client.beta.chat.completions.parse
        except Exception:
            pass
    return client


def _clean_model_output(text: Optional[str]) -> str:
    """Strip optional reasoning blocks (<think>...</think>) returned by local models."""
    if not text:
        return ""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    cleaned = re.sub(r"<think>.*", "", cleaned, flags=re.DOTALL)
    return cleaned.strip()


def _extract_token_usage(response: Any) -> Dict[str, int]:
    """Safely extract token usage metrics from an LLM completion response.

    Extracts prompt_tokens, completion_tokens, and cached_tokens (if reported
    via prompt_tokens_details.cached_tokens). Handles missing usage or missing
    cached token details gracefully for local Ollama and non-OpenAI endpoints.

    Returns:
        Dict with keys 'prompt_tokens', 'completion_tokens', 'cached_tokens', 'total_tokens'.
    """
    if response is None:
        return {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cached_tokens": 0,
            "total_tokens": 0,
        }

    usage = getattr(response, "usage", None)
    if usage is None and isinstance(response, dict):
        usage = response.get("usage")

    if usage is None:
        return {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cached_tokens": 0,
            "total_tokens": 0,
        }

    prompt_tokens = getattr(usage, "prompt_tokens", 0)
    if prompt_tokens is None and isinstance(usage, dict):
        prompt_tokens = usage.get("prompt_tokens", 0)
    prompt_tokens = int(prompt_tokens or 0)

    completion_tokens = getattr(usage, "completion_tokens", 0)
    if completion_tokens is None and isinstance(usage, dict):
        completion_tokens = usage.get("completion_tokens", 0)
    completion_tokens = int(completion_tokens or 0)

    cached_tokens = 0
    details = getattr(usage, "prompt_tokens_details", None)
    if details is None and isinstance(usage, dict):
        details = usage.get("prompt_tokens_details")

    if details is not None:
        cached = getattr(details, "cached_tokens", 0)
        if cached is None and isinstance(details, dict):
            cached = details.get("cached_tokens", 0)
        cached_tokens = int(cached or 0)

    total_tokens = prompt_tokens + completion_tokens

    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "cached_tokens": cached_tokens,
        "total_tokens": total_tokens,
    }


def _find_status_token_item(choice: Any) -> Optional[Any]:
    """Find the token logprob entry corresponding to the classification status decision.

    Inspects choice.logprobs.content to locate the token representing the status
    decision (CONFIRMED, DECLINED, or CONDITIONAL), accounting for plain-text (STATUS:)
    as well as JSON-wrapped ("status": "...") formats.
    """
    if choice is None:
        return None

    logprobs = getattr(choice, "logprobs", None)
    if logprobs is None and isinstance(choice, dict):
        logprobs = choice.get("logprobs")
    if logprobs is None:
        return None

    content = getattr(logprobs, "content", None)
    if content is None and isinstance(logprobs, dict):
        content = logprobs.get("content")
    if not content:
        return None

    status_values = ("CONFIRMED", "DECLINED", "CONDITIONAL")
    status_prefixes = ("CONF", "DECL", "COND")

    # Pass 1: Scan for the first token after the 'STATUS' key or header
    seen_status_keyword = False
    for item in content:
        raw_token = getattr(item, "token", None)
        if raw_token is None and isinstance(item, dict):
            raw_token = item.get("token", "")
        if not raw_token:
            continue

        raw_upper = raw_token.strip().upper()
        token_clean = raw_token.strip(' "\',:\r\n{}').upper()

        if "STATUS" in raw_upper:
            seen_status_keyword = True
            # Case where token contains both header/key and value (e.g. "STATUS: CONFIRMED" or '"status": "CONFIRMED"')
            for status in status_values:
                if status in raw_upper:
                    return item
            continue

        if seen_status_keyword:
            if token_clean in {":", "", "NONE"}:
                continue
            if any(token_clean.startswith(p) for p in status_prefixes) or any(
                s.startswith(token_clean) for s in status_values if len(token_clean) >= 3
            ):
                return item
            if token_clean in status_values:
                return item
            if "ARRIVAL" in raw_upper or "NOTES" in raw_upper:
                break

    # Pass 2: Fallback scan across all tokens for direct status matches or prefixes
    for item in content:
        raw_token = getattr(item, "token", None)
        if raw_token is None and isinstance(item, dict):
            raw_token = item.get("token", "")
        if not raw_token:
            continue
        token_clean = raw_token.strip(' "\',:\r\n{}').upper()
        if token_clean in status_values or any(token_clean == p for p in status_prefixes):
            return item

    return None


def _extract_status_confidence(choice: Any) -> Optional[float]:
    """Inspect choice.logprobs.content and compute linear probability (0.0 to 1.0) using math.exp.

    Returns None if choice.logprobs is None or if the status token is not found.
    """
    token_item = _find_status_token_item(choice)
    if token_item is None:
        return None

    logprob = getattr(token_item, "logprob", None)
    if logprob is None and isinstance(token_item, dict):
        logprob = token_item.get("logprob")

    if logprob is None:
        return None

    try:
        linear_prob = math.exp(float(logprob))
        return round(max(0.0, min(1.0, linear_prob)), 4)
    except (ValueError, OverflowError):
        return None


def _extract_status_alternatives(choice: Any) -> List[Tuple[str, float]]:
    """Inspect top_logprobs on the status token to get alternative candidates and linear probabilities."""
    token_item = _find_status_token_item(choice)
    if token_item is None:
        return []

    top_logprobs = getattr(token_item, "top_logprobs", None)
    if top_logprobs is None and isinstance(token_item, dict):
        top_logprobs = token_item.get("top_logprobs")

    if not top_logprobs:
        return []

    alternatives = []
    for item in top_logprobs:
        t_str = getattr(item, "token", None)
        if t_str is None and isinstance(item, dict):
            t_str = item.get("token", "")
        t_lp = getattr(item, "logprob", None)
        if t_lp is None and isinstance(item, dict):
            t_lp = item.get("logprob")

        if t_str is not None and t_lp is not None:
            try:
                prob = round(max(0.0, min(1.0, math.exp(float(t_lp)))), 4)
                clean_t = t_str.strip(' "\',:')
                alternatives.append((clean_t, prob))
            except (ValueError, OverflowError):
                continue

    return alternatives


def _parse_pydantic_from_raw(raw_text: str) -> ReplyExtractionSchema:
    """Parse raw text/JSON output into ReplyExtractionSchema with robust fallbacks."""
    # Attempt 1: Parse as JSON
    try:
        json_text = raw_text
        match = re.search(r"\{.*?\}", raw_text, re.DOTALL)
        if match:
            json_text = match.group(0)
        data = json.loads(json_text)
        return ReplyExtractionSchema.model_validate(data)
    except Exception:
        pass

    # Attempt 2: Parse as 3-line format (STATUS: / ARRIVAL: / NOTES:)
    status = "CONDITIONAL"
    arrival_time: Optional[str] = None
    notes = raw_text

    for line in raw_text.splitlines():
        clean_line = line.strip()
        if clean_line.startswith("STATUS:"):
            val = clean_line.replace("STATUS:", "").strip().upper()
            if val in {"CONFIRMED", "DECLINED", "CONDITIONAL"}:
                status = val
        elif clean_line.startswith("ARRIVAL:"):
            val = clean_line.replace("ARRIVAL:", "").strip()
            if val.upper() != "NONE" and val:
                arrival_time = val
        elif clean_line.startswith("NOTES:"):
            notes = clean_line.replace("NOTES:", "").strip()

    return ReplyExtractionSchema(
        status=status,  # type: ignore
        arrival_time=arrival_time,
        notes=notes or "תשובה התקבלה",
    )


def generate_outreach_message(
    candidate: CandidateMatch,
    garden_name: str,
    shift_date: str,
    shift_hours: str,
    stub_mode: bool = False,
    model: Optional[str] = None,
    usage_out: Optional[Dict[str, int]] = None,
) -> str:
    """Generate a personalized WhatsApp outreach message for the top candidate.

    Prompt Caching Design:
        Static persona instructions and one-shot examples are placed at the beginning
        (the prefix) of the messages list. Only the dynamic runtime JSON payload is placed
        at the end (the suffix). This maximizes cloud provider prompt caching efficiency
        and reduces time-to-first-token (TTFT).
    """
    if stub_mode:
        if usage_out is not None:
            usage_out.update({
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "total_tokens": 0,
            })
        return (
            f"היי {candidate.first_name}, התפנה שיבוץ ב{garden_name} "
            f"בתאריך {shift_date} ({shift_hours}). האם תוכלי להגיע?"
        )

    target_model = _resolve_outreach_model(model)

    system_prompt = (
        "אתה עוזר גיוס ושיבוץ של רשת גני ילדים.\n"
        "תפקידך לכתוב הודעת וואטסאפ קצרה, חמה ומקצועית בעברית לסייעת מחליפה מובילה עבור שיבוץ פנוי.\n"
        "כללים והנחיות:\n"
        "- פנה לסייעת בשמה הפרטי.\n"
        "- ציין את שם הגן, תאריך המשמרת ושעות המשמרת במדויק מתוך נתוני הקלט.\n"
        "- בקש ממנה לאשר הגעה או לעדכן אם יש לה אילוץ שעות.\n"
        "- שמור על נוסח תמציתי ומזמין (עד 3-4 משפטים, מותאם למגבלת 150 טוקנים).\n"
        "- הנחיה שלילית: אל תמציא פרטי משמרת, שכר או מידע שלא סופק בקלט.\n"
        "- פלוט אך ורק את נוסח הודעת הוואטסאפ עצמה, ללא הקדמות, מרכאות או פניות מערכת."
    )

    one_shot_input = {
        "candidate_name": "מיכל לוי",
        "experience_years": 4,
        "certifications": ["עזרה ראשונה"],
        "distance_km": 1.8,
        "garden_name": "גן תמר",
        "shift_date": "2026-11-23",
        "shift_hours": "08:00-14:00",
    }
    one_shot_output = (
        "היי מיכל, מה שלומך? התפנה לנו שיבוץ בגן תמר בתאריך 2026-11-23 בין השעות 08:00-14:00. "
        "נשמח מאוד אם תוכלי להגיע להחליף! האם את פנויה, או שיש לך אילוץ שעות כלשהו? תודה ויום מקסים!"
    )

    runtime_input = {
        "candidate_name": f"{candidate.first_name} {candidate.last_name}",
        "experience_years": candidate.experience_years,
        "certifications": candidate.certifications if candidate.certifications else [],
        "distance_km": candidate.distance_km,
        "garden_name": garden_name,
        "shift_date": shift_date,
        "shift_hours": shift_hours,
    }

    final_user_content = json.dumps(runtime_input, ensure_ascii=False) + "\n/no_think"

    # Invariant prefix (system + one-shot) followed by dynamic suffix for optimal prompt caching
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(one_shot_input, ensure_ascii=False)},
        {"role": "assistant", "content": one_shot_output},
        {"role": "user", "content": final_user_content},
    ]

    client = _get_llm_client()
    response = client.chat.completions.create(
        model=target_model,
        messages=messages,
        temperature=0.7,
        max_tokens=150,
    )
    if usage_out is not None:
        usage_out.update(_extract_token_usage(response))
    return _clean_model_output(response.choices[0].message.content)


def confirm_arrival_dialogue(
    context: DialogueContext,
    candidate_reply: str,
    stub_mode: bool = False,
    model: Optional[str] = None,
    usage_out: Optional[Dict[str, int]] = None,
) -> ExtractedConstraints:
    """Send candidate reply to the LLM and extract structured schedule constraints via Pydantic schema.

    Prompt Caching Design:
        Static system instructions, classification rules, negative constraints, and
        the 3 few-shot examples are placed as the invariant prefix of the message history.
        Only the dynamic candidate reply JSON payload is sent as the final user message.
        This allows cloud prompt caches to hit 100% of the instruction/example tokens.
    """
    if stub_mode:
        if usage_out is not None:
            usage_out.update({
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "total_tokens": 0,
            })
        return ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="Stub confirmation",
            confidence=None,
            top_alternatives=None,
        )

    target_model = _resolve_classifier_model(model)

    system_prompt = (
        "אתה עוזר לרכזת גני ילדים לניתוח תשובות וואטסאפ של סייעות מחליפות וחילוץ אילוצי שיבוץ.\n"
        "עליך לנתח את תוכן ההודעה ששלחה הסייעת ולהחזיר פלט JSON מובנה הכולל את השדות:\n"
        "- status: CONFIRMED או DECLINED או CONDITIONAL\n"
        "- arrival_time: שעת הגעה בפורמט HH:MM אם ציינה איחור/הגעה חלקית, אחרת null\n"
        "- notes: משפט קצר ותמציתי בעברית של עד 10 מילים המסכם את תשובת הסייעת\n\n"
        "כללי סיווג:\n"
        "- CONFIRMED: אישור הגעה מלא בזמן מתחילת המשמרת ללא שום תנאי או הסתייגות.\n"
        "- DECLINED: סירוב מפורש להגיע למשמרת (למשל מחלה, חוסר פניות, סירוב).\n"
        "- CONDITIONAL: כל מקרה של הגעה מאוחרת, הגעה חלקית, או תנאי לקיום המשמרת.\n\n"
        "הנחיה שלילית קריטית (מניעת הטיית ריצוי / Alignment Bias):\n"
        "Under no circumstances classify a reply as CONFIRMED if the candidate mentions arriving late, "
        "leaving early, or any condition/uncertainty (such as 'if', 'maybe', 'only at...'). "
        "Even if the candidate sounds enthusiastic, any time constraint or condition MUST be classified as CONDITIONAL."
    )

    # Few-shot 1: Clear confirmation
    ex1_input = {
        "candidate_name": "שרה לוי",
        "garden_name": "גן שקד",
        "shift_date": "2026-11-22",
        "shift_hours": "08:00-14:00",
        "candidate_reply": "בטח, מגיעה ב-08:00 בדיוק",
    }
    ex1_output = json.dumps(
        {
            "status": "CONFIRMED",
            "arrival_time": None,
            "notes": "הסייעת אישרה הגעה בזמן",
        },
        ensure_ascii=False,
    )

    # Few-shot 2: Enthusiastic reply with late arrival
    ex2_input = {
        "candidate_name": "רחל כהן",
        "garden_name": "גן שקד",
        "shift_date": "2026-11-22",
        "shift_hours": "08:00-14:00",
        "candidate_reply": "אשמח להגיע, רק אוכל להגיע ב-08:30",
    }
    ex2_output = json.dumps(
        {
            "status": "CONDITIONAL",
            "arrival_time": "08:30",
            "notes": "הסייעת תשמח להגיע אך באיחור ל-08:30",
        },
        ensure_ascii=False,
    )

    # Few-shot 3: Clear decline
    ex3_input = {
        "candidate_name": "נועה ישראלי",
        "garden_name": "גן שקד",
        "shift_date": "2026-11-22",
        "shift_hours": "08:00-14:00",
        "candidate_reply": "סליחה, אני חולה היום ולא אוכל להגיע",
    }
    ex3_output = json.dumps(
        {
            "status": "DECLINED",
            "arrival_time": None,
            "notes": "הסייעת חולה ולא תוכל להגיע למשמרת",
        },
        ensure_ascii=False,
    )

    runtime_input = {
        "candidate_name": context.candidate_name,
        "garden_name": context.garden_name,
        "shift_date": context.shift_date,
        "shift_hours": context.shift_hours,
        "candidate_reply": candidate_reply,
    }

    final_user_content = json.dumps(runtime_input, ensure_ascii=False) + "\n/no_think"

    # Invariant prefix (system + 3 few-shot turns) followed by dynamic user suffix for optimal prompt caching
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(ex1_input, ensure_ascii=False)},
        {"role": "assistant", "content": ex1_output},
        {"role": "user", "content": json.dumps(ex2_input, ensure_ascii=False)},
        {"role": "assistant", "content": ex2_output},
        {"role": "user", "content": json.dumps(ex3_input, ensure_ascii=False)},
        {"role": "assistant", "content": ex3_output},
        {"role": "user", "content": final_user_content},
    ]

    client = _get_llm_client()
    if not hasattr(client.chat.completions, "parse") and hasattr(client, "beta"):
        try:
            client.chat.completions.parse = client.beta.chat.completions.parse
        except Exception:
            pass

    parsed_schema: Optional[ReplyExtractionSchema] = None
    response = None

    # Primary path: Constrained decoding via client.chat.completions.parse
    try:
        if not hasattr(client.chat.completions, "parse"):
            raise AttributeError("Client has no 'parse' method on chat.completions")

        response = client.chat.completions.parse(
            model=target_model,
            messages=messages,
            response_format=ReplyExtractionSchema,
            temperature=0.0,
            seed=42,
            max_tokens=80,
            logprobs=True,
            top_logprobs=3,
        )
        choice = response.choices[0]
        parsed_schema = getattr(choice.message, "parsed", None)
        if parsed_schema is None:
            raw_text = _clean_model_output(getattr(choice.message, "content", "") or "")
            parsed_schema = _parse_pydantic_from_raw(raw_text)
    except Exception as primary_err:
        err_msg = str(primary_err).lower()
        unsupported_params = (
            getattr(primary_err, "status_code", None) == 400
            or any(
                p in err_msg
                for p in ("logprobs", "top_logprobs", "seed", "unknown name", "invalid_argument")
            )
        )

        if unsupported_params:
            # Gemini / OpenAI-compatible endpoints that reject seed/logprobs/top_logprobs
            try:
                response = client.chat.completions.parse(
                    model=target_model,
                    messages=messages,
                    response_format=ReplyExtractionSchema,
                    temperature=0.0,
                    max_tokens=512,
                )
                choice = response.choices[0]
                parsed_schema = getattr(choice.message, "parsed", None)
                if parsed_schema is None:
                    raw_text = _clean_model_output(getattr(choice.message, "content", "") or "")
                    parsed_schema = _parse_pydantic_from_raw(raw_text)
            except Exception:
                response = client.chat.completions.create(
                    model=target_model,
                    messages=messages,
                    temperature=0.0,
                    max_tokens=512,
                )
                choice = response.choices[0]
                raw_text = _clean_model_output(getattr(choice.message, "content", "") or "")
                parsed_schema = _parse_pydantic_from_raw(raw_text)
        else:
            # Safe Local Fallback: use client.chat.completions.create for Ollama/runners without .parse support
            try:
                response = client.chat.completions.create(
                    model=target_model,
                    messages=messages,
                    temperature=0.0,
                    seed=42,
                    max_tokens=80,
                    logprobs=True,
                    top_logprobs=3,
                )
            except Exception:
                response = client.chat.completions.create(
                    model=target_model,
                    messages=messages,
                    temperature=0.0,
                    max_tokens=512,
                )
            choice = response.choices[0]
            raw_text = _clean_model_output(getattr(choice.message, "content", "") or "")
            parsed_schema = _parse_pydantic_from_raw(raw_text)

    if usage_out is not None:
        usage_out.update(_extract_token_usage(response))

    choice = response.choices[0]
    confidence = _extract_status_confidence(choice)
    top_alternatives = _extract_status_alternatives(choice)

    willingness = parsed_schema.status if parsed_schema else "CONDITIONAL"
    arrival_time = parsed_schema.arrival_time if parsed_schema else None
    notes = parsed_schema.notes if parsed_schema else "תשובה התקבלה"

    if confidence is not None and confidence < 0.85:
        warning = "[דורש בדיקת רכזת - ביטחון סיווג נמוך]"
        if warning not in notes:
            notes = f"{notes} {warning}".strip()

    raw_constraints = ExtractedConstraints(
        willingness=willingness,
        arrival_time=arrival_time,
        notes=notes,
        confidence=confidence,
        top_alternatives=top_alternatives,
    )
    return _enforce_deterministic_constraints(raw_constraints)


def _enforce_deterministic_constraints(
    constraints: ExtractedConstraints,
) -> ExtractedConstraints:
    """Apply deterministic guardrails and validation rules to extracted constraints.

1. Validates arrival_time against regex r"^(\d{1,2}):(\d{2})$":
  - Normalizes single-digit hours (e.g. "8:30" -> "08:30").
  - Resets invalid/non-time strings (or out-of-range times) to None.
2. Enforces deterministic business rule:
  - If arrival_time is not None and willingness == "CONFIRMED",
         automatically overrides willingness = "CONDITIONAL" so the model
         cannot violate the late-arrival rule through instruction non-compliance.
    """
    if constraints is None:
        return constraints

    raw_time = constraints.arrival_time
    normalized_time: Optional[str] = None

    if raw_time is not None and isinstance(raw_time, str):
        clean_time = raw_time.strip()
        match = re.match(r"^(\d{1,2}):(\d{2})$", clean_time)
        if match:
            h_str, m_str = match.groups()
            h, m = int(h_str), int(m_str)
            if 0 <= h <= 23 and 0 <= m <= 59:
                normalized_time = f"{h:02d}:{m:02d}"
            else:
                normalized_time = None
        else:
            normalized_time = None

    constraints.arrival_time = normalized_time

    if constraints.arrival_time is not None and constraints.willingness == "CONFIRMED":
        constraints.willingness = "CONDITIONAL"

    return constraints


def _parse_llm_constraints(
    raw_output: str,
    confidence: Optional[float] = None,
    top_alternatives: Optional[List[Tuple[str, float]]] = None,
) -> ExtractedConstraints:
    """Parse raw LLM output into an ExtractedConstraints object using ReplyExtractionSchema."""
    parsed_schema = _parse_pydantic_from_raw(raw_output)
    notes = parsed_schema.notes

    if confidence is not None and confidence < 0.85:
        warning = "[דורש בדיקת רכזת - ביטחון סיווג נמוך]"
        if warning not in notes:
            notes = f"{notes} {warning}".strip()

    raw_constraints = ExtractedConstraints(
        willingness=parsed_schema.status,
        arrival_time=parsed_schema.arrival_time,
        notes=notes,
        confidence=confidence,
        top_alternatives=top_alternatives,
    )
    return _enforce_deterministic_constraints(raw_constraints)


def continue_conversation(
    context: DialogueContext,
    candidate_message: str,
    stub_mode: bool = False,
    model: Optional[str] = None,
    usage_out: Optional[Dict[str, int]] = None,
) -> str:
    """Generate a grounded conversational reply to candidate follow-up questions.

    Anti-Hallucination Grounding Constraint:
        Restricts replies strictly to known shift facts. When asked about missing
        details (parking, pay, entry codes), instructs the agent to politely state
        it will check with the coordinator.
    """
    if stub_mode:
        if usage_out is not None:
            usage_out.update({
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "total_tokens": 0,
            })
        return (
            f"היי {context.candidate_name}, המשמרת בגן '{context.garden_name}' "
            f"היא בתאריך {context.shift_date} בשעות {context.shift_hours}. "
            "לגבי שאלתך, אבדוק עם הרכזת ואחזור אלייך בהקדם."
        )

    target_model = _resolve_outreach_model(model)

    grounding_constraint = (
        "Answer ONLY using facts explicitly provided in the shift context. "
        "Never invent or guess missing details (such as parking, pay rates, or gate codes). "
        "If the substitute asks about something not in the context, politely state in Hebrew "
        "that you will check with the coordinator and get back to her."
    )

    system_prompt = (
        "אתה עוזר לרכזת גני ילדים המנהל שיחת וואטסאפ עם סייעת מחליפה.\n"
        "פרטי המשמרת המאושרים:\n"
        f"- שם הסייעת: {context.candidate_name}\n"
        f"- גן: {context.garden_name}\n"
        f"- תאריך: {context.shift_date}\n"
        f"- שעות משמרת: {context.shift_hours}\n\n"
        "הנחיית מניעת הזיות ודיוק עובדתי (Grounding Constraint):\n"
        f"{grounding_constraint}\n\n"
        "כללי שיחה:\n"
        "- כתוב הודעת וואטסאפ קצרה, חמה ומקצועית בעברית.\n"
        "- ענה בצורה עניינית לשאלת הסייעת.\n"
        "- פלוט אך ורק את נוסח ההודעה ללא הקדמות או מרכאות."
    )

    messages = [{"role": "system", "content": system_prompt}]

    history = getattr(context, "chat_history", None) or getattr(context, "history", None) or []
    for turn in history:
        role = turn.get("role", "user")
        content = turn.get("content", "")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})

    messages.append({
        "role": "user",
        "content": f"{candidate_message}\n/no_think",
    })

    client = _get_llm_client()
    response = client.chat.completions.create(
        model=target_model,
        messages=messages,
        temperature=0.7,
        max_tokens=150,
    )
    if usage_out is not None:
        usage_out.update(_extract_token_usage(response))
    return _clean_model_output(response.choices[0].message.content)


def generate_tool_aware_reply(
    context: DialogueContext,
    candidate_reply: str,
    stub_mode: bool = False,
    model: Optional[str] = None,
    usage_out: Optional[Dict[str, int]] = None,
    max_iterations: int = 5,
) -> str:
    """Run a bounded multi-step tool-calling loop to answer questions or enforce shift policies."""
    from source.special_classifier import is_unambiguous_confirmation
    from source.tools import TOOL_SCHEMAS, execute_tool_call

    if stub_mode:
        if usage_out is not None:
            usage_out.update({
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "total_tokens": 0,
            })
        return "תודה על פנייתך! נשמח לעדכן אותך בהקדם לגבי פרטי המשמרת."

    target_model = _resolve_outreach_model(model)
    client = _get_llm_client()

    system_prompt = (
        "אתה עוזר שיבוץ אוטונומי לגני ילדים המנהל שיחת וואטסאפ עם סייעת מחליפה.\n"
        f"פרטי ההקשר: מועמדת={context.candidate_name}, גן={context.garden_name}, "
        f"תאריך={context.shift_date}, שעות={context.shift_hours}.\n"
        "כללי עבודה מחייבים:\n"
        "1. לשאלות על פרטי הגן (כתובת, חניה, צוות, שכר, הערות) — קרא לכלי get_garden_info.\n"
        "2. אם המידע אינו מופיע בנתוני הגן — אל תמציא תשובה, והעבר לרכזת בעזרת escalate_question_to_coordinator.\n"
        "3. לבדיקת זכאות שיבוץ או שעת הגעה מאוחרת — חובה לקרוא לכלי check_shift_eligibility.\n"
        "4. אל תשבץ סייעת ללא אישור הגעה מפורש וחד-משמעי מצידה.\n"
        "5. ענה בעברית טבעית, אדיבה וקצרה."
    )

    messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    history = getattr(context, "chat_history", None) or []
    for turn in history:
        role = turn.get("role", "user")
        if role == "agent":
            role = "assistant"
        content = turn.get("content") if "content" in turn else turn.get("text", "")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": candidate_reply})

    agg_prompt = 0
    agg_completion = 0
    agg_cached = 0

    for _ in range(max_iterations):
        response = client.chat.completions.create(
            model=target_model,
            messages=messages,
            tools=TOOL_SCHEMAS,
        )
        step_usage = _extract_token_usage(response)
        agg_prompt += step_usage.get("prompt_tokens", 0)
        agg_completion += step_usage.get("completion_tokens", 0)
        agg_cached += step_usage.get("cached_tokens", 0)

        msg = response.choices[0].message
        tool_calls = getattr(msg, "tool_calls", None)
        if not tool_calls:
            if usage_out is not None:
                usage_out.update({
                    "prompt_tokens": agg_prompt,
                    "completion_tokens": agg_completion,
                    "cached_tokens": agg_cached,
                    "total_tokens": agg_prompt + agg_completion,
                })
            return _clean_model_output(getattr(msg, "content", "") or "")

        messages.append(msg)
        for tc in tool_calls:
            fn_name = tc.function.name
            fn_args = tc.function.arguments or "{}"

            if fn_name == "assign_substitute_to_shift":
                try:
                    parsed_args = json.loads(fn_args) if isinstance(fn_args, str) else {}
                except Exception:
                    parsed_args = {}
                has_arr = bool(parsed_args.get("arrival_time"))
                hesitation = any(
                    h in (candidate_reply or "")
                    for h in ("?", "לא יודע", "לא בטוח", "אולי", "אבדוק")
                )
                if hesitation or (not has_arr and not is_unambiguous_confirmation(candidate_reply)):
                    tool_result = (
                        "Error: Positive confirmation gate blocked assignment — "
                        "candidate has not provided an unambiguous confirmation."
                    )
                else:
                    tool_result = execute_tool_call(fn_name, fn_args)
            else:
                tool_result = execute_tool_call(fn_name, fn_args)

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": tool_result,
            })

    if usage_out is not None:
        usage_out.update({
            "prompt_tokens": agg_prompt,
            "completion_tokens": agg_completion,
            "cached_tokens": agg_cached,
            "total_tokens": agg_prompt + agg_completion,
        })
    return "תודה על פנייתך! העברתי את הפרטים לבדיקת הרכזת ונחזור אלייך בהקדם."


def classify_reply_with_tools(
    context: DialogueContext,
    candidate_reply: str,
    stub_mode: bool = False,
    model: Optional[str] = None,
    usage_out: Optional[Dict[str, int]] = None,
) -> ExtractedConstraints:
    """Classify candidate reply using single-tool forced function calling."""
    from source.special_classifier import is_unambiguous_confirmation
    from source.tools import INTENT_CLASSIFICATION_TOOLS

    clean = (candidate_reply or "").strip()
    norm = re.sub(r"[\.!,?\s]+$", "", clean)

    if stub_mode:
        if usage_out is not None:
            usage_out.update({
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "cached_tokens": 0,
                "total_tokens": 0,
            })
        if norm in {"לא", "ממש לא", "לא תודה", "לא, תודה", "אי אפשר"} or any(
            w in clean for w in ("לא יכולה", "לא אוכל", "תפוסה", "חולה", "לא אגיע", "לא מגיעה")
        ):
            return ExtractedConstraints(
                willingness="DECLINED",
                arrival_time=None,
                notes="סירוב למשמרת (סימולציה)",
            )
        m_time = re.search(r"(?:^|[^\d:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", clean)
        if m_time and "?" not in clean:
            return _enforce_deterministic_constraints(
                ExtractedConstraints(
                    willingness="CONDITIONAL",
                    arrival_time=f"{int(m_time.group(1)):02d}:{m_time.group(2)}",
                    notes="התניית הגעה (סימולציה)",
                )
            )
        if is_unambiguous_confirmation(clean):
            return ExtractedConstraints(
                willingness="CONFIRMED",
                arrival_time=None,
                notes="אישור הגעה חד-משמעי (סימולציה)",
            )
        return ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes="לא התקבל אישור חד-משמעי — ממתין לסגירה סופית",
        )

    target_model = _resolve_classifier_model(model)
    client = _get_llm_client()

    system_prompt = (
        "Classify the substitute teacher's WhatsApp reply by calling the single most appropriate intent tool."
    )
    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    history = getattr(context, "chat_history", None) or []
    for turn in history:
        role = turn.get("role", "user")
        if role == "agent":
            role = "assistant"
        content = turn.get("content") if "content" in turn else turn.get("text", "")
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content})

    user_payload = json.dumps(
        {
            "candidate_name": context.candidate_name,
            "garden_name": context.garden_name,
            "shift_date": context.shift_date,
            "shift_hours": context.shift_hours,
            "candidate_reply": candidate_reply,
        },
        ensure_ascii=False,
    )
    messages.append({"role": "user", "content": user_payload})

    base_kwargs: Dict[str, Any] = {
        "model": target_model,
        "messages": messages,
        "tools": INTENT_CLASSIFICATION_TOOLS,
        "tool_choice": "required",
        "parallel_tool_calls": False,
    }
    try:
        response = client.chat.completions.create(
            **base_kwargs,
            reasoning_effort="low",
        )
    except TypeError:
        response = client.chat.completions.create(**base_kwargs)
    except Exception as exc:
        if "reasoning_effort" in str(exc) or getattr(exc, "status_code", None) == 400:
            response = client.chat.completions.create(**base_kwargs)
        else:
            raise

    if usage_out is not None:
        usage_out.update(_extract_token_usage(response))

    tool_calls = getattr(response.choices[0].message, "tool_calls", None) or []
    if not tool_calls:
        return ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes="לא זוהה כלי סיווג — ממתין לבדיקה",
        )

    tc = tool_calls[0]
    fn_name = tc.function.name
    try:
        args = json.loads(tc.function.arguments or "{}")
    except Exception:
        args = {}

    if fn_name == "intent_confirm_shift":
        raw = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes=args.get("notes") or "אישור הגעה בזמן",
        )
    elif fn_name == "intent_conditional_arrival":
        raw = ExtractedConstraints(
            willingness="CONDITIONAL",
            arrival_time=args.get("arrival_time"),
            notes=args.get("notes") or "התניית שעת הגעה",
        )
    elif fn_name == "intent_decline_shift":
        raw = ExtractedConstraints(
            willingness="DECLINED",
            arrival_time=None,
            notes=args.get("reason") or "סירוב למשמרת",
        )
    elif fn_name == "intent_ask_question":
        raw = ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes=args.get("question_text") or "שאלה מהסייעת",
        )
    else:
        raw = ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes=args.get("notes") or "ממתין לאישור סופי",
        )

    enforced = _enforce_deterministic_constraints(raw)

    # Safety gates: standalone short refusal & false-positive confirmation guard
    if norm in {"לא", "ממש לא", "לא תודה", "לא, תודה", "אי אפשר"}:
        return ExtractedConstraints(
            willingness="DECLINED",
            arrival_time=None,
            notes="סירוב מפורש של הסייעת",
        )
    if enforced.willingness == "CONFIRMED":
        m_att = re.search(r"(?:^|[^\d:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", clean)
        if m_att and "?" not in clean:
            return ExtractedConstraints(
                willingness="CONDITIONAL",
                arrival_time=f"{int(m_att.group(1)):02d}:{m_att.group(2)}",
                notes=enforced.notes,
            )
        if not is_unambiguous_confirmation(clean):
            return ExtractedConstraints(
                willingness="PENDING",
                arrival_time=None,
                notes="לא התקבל אישור חד-משמעי — ממתין לסגירה סופית",
            )

    return enforced


class DialogueAgent:
    """Agent interface for managing conversations with substitutes and monitoring LLM token economics."""

    def __init__(
        self,
        stub_mode: bool = False,
        outreach_model: Optional[str] = None,
        classifier_model: Optional[str] = None,
        use_tool_classification: bool = False,
    ) -> None:
        self.stub_mode = stub_mode
        self.outreach_model = outreach_model
        self.classifier_model = classifier_model
        self.use_tool_classification = use_tool_classification
        self.total_prompt_tokens: int = 0
        self.total_completion_tokens: int = 0
        self.total_cached_tokens: int = 0
        self.total_calls: int = 0
        self.last_call_usage: Optional[Dict[str, int]] = None

    def _record_call_usage(self, usage: Dict[str, int]) -> None:
        """Internal helper to aggregate session token usage metrics."""
        self.total_calls += 1
        self.total_prompt_tokens += usage.get("prompt_tokens", 0)
        self.total_completion_tokens += usage.get("completion_tokens", 0)
        self.total_cached_tokens += usage.get("cached_tokens", 0)
        self.last_call_usage = usage

    def get_usage_summary(self) -> Dict[str, int]:
        """Return cumulative token usage and call metrics for the current session."""
        return {
            "total_calls": self.total_calls,
            "total_prompt_tokens": self.total_prompt_tokens,
            "total_completion_tokens": self.total_completion_tokens,
            "total_cached_tokens": self.total_cached_tokens,
            "total_tokens": self.total_prompt_tokens + self.total_completion_tokens,
        }

    def estimate_cost_usd(
        self,
        input_price_per_1m: float = 0.15,
        output_price_per_1m: float = 0.60,
        cached_input_price_per_1m: float = 0.075,
    ) -> float:
        """Compute estimated API cost in USD based on tracked token usage."""
        non_cached_prompt_tokens = max(0, self.total_prompt_tokens - self.total_cached_tokens)
        cost = (
            (non_cached_prompt_tokens / 1_000_000.0) * input_price_per_1m
            + (self.total_cached_tokens / 1_000_000.0) * cached_input_price_per_1m
            + (self.total_completion_tokens / 1_000_000.0) * output_price_per_1m
        )
        return round(cost, 6)

    def create_opening_message(
        self,
        candidate: CandidateMatch,
        garden_name: str,
        shift_date: str,
        shift_hours: str,
    ) -> str:
        """Generate the initial outreach message to a candidate and track usage."""
        call_usage: Dict[str, int] = {}
        msg = generate_outreach_message(
            candidate=candidate,
            garden_name=garden_name,
            shift_date=shift_date,
            shift_hours=shift_hours,
            stub_mode=self.stub_mode,
            model=self.outreach_model,
            usage_out=call_usage,
        )
        self._record_call_usage(call_usage)
        return msg

    def process_reply(
        self, context: DialogueContext, candidate_reply: str
    ) -> ExtractedConstraints:
        """Process candidate reply, extract constraints, and track usage."""
        if self.use_tool_classification:
            return self.process_reply_with_tools(context, candidate_reply)
        call_usage: Dict[str, int] = {}
        constraints = confirm_arrival_dialogue(
            context=context,
            candidate_reply=candidate_reply,
            stub_mode=self.stub_mode,
            model=self.classifier_model,
            usage_out=call_usage,
        )
        self._record_call_usage(call_usage)
        return constraints

    def process_reply_with_tools(
        self, context: DialogueContext, candidate_reply: str
    ) -> ExtractedConstraints:
        """Classify candidate reply via single-tool calling and track usage."""
        call_usage: Dict[str, int] = {}
        constraints = classify_reply_with_tools(
            context=context,
            candidate_reply=candidate_reply,
            stub_mode=self.stub_mode,
            model=self.classifier_model,
            usage_out=call_usage,
        )
        self._record_call_usage(call_usage)
        return constraints

    def continue_conversation(
        self, context: DialogueContext, candidate_message: str
    ) -> str:
        """Continue multi-turn conversation with anti-hallucination grounding and track usage."""
        call_usage: Dict[str, int] = {}
        reply = continue_conversation(
            context=context,
            candidate_message=candidate_message,
            stub_mode=self.stub_mode,
            model=self.outreach_model,
            usage_out=call_usage,
        )
        self._record_call_usage(call_usage)
        return reply

    def generate_tool_aware_reply(
        self,
        context: DialogueContext,
        candidate_reply: str,
        max_iterations: int = 5,
    ) -> str:
        """Execute bounded tool-calling loop and track aggregated token usage."""
        call_usage: Dict[str, int] = {}
        reply = generate_tool_aware_reply(
            context=context,
            candidate_reply=candidate_reply,
            stub_mode=self.stub_mode,
            model=self.outreach_model,
            usage_out=call_usage,
            max_iterations=max_iterations,
        )
        self._record_call_usage(call_usage)
        return reply


if __name__ == "__main__":
    sample_candidate = CandidateMatch(
        substitute_id=1,
        first_name="חן",
        last_name="כהן",
        city="ירושלים",
        neighborhood="רחביה",
        experience_years=5,
        certifications=["עזרה ראשונה", "חינוך מיוחד"],
        distance_km=2.5,
        phone_number="050-1111111",
    )

    garden_name = "Gan Shaked"
    shift_date = "2026-11-22"
    shift_hours = "08:00-14:00"
    ambiguous_reply = "אולי אצליח להגיע ב-08:30 אם אמצא סידור לילד"

    agent = DialogueAgent(stub_mode=False)

    print("==================================================")
    print("1. יצירת הודעת פתיחה (temperature=0.7, max_tokens=150)")
    print("==================================================")
    try:
        opening = agent.create_opening_message(
            sample_candidate, garden_name, shift_date, shift_hours
        )
        print("נוסח ההודעה שנשלחה:")
        print(opening)
    except Exception as exc:
        print(f"[שים לב: שרת ה-LLM המקומי אינו זמין כרגע: {exc}]")
        print("מדגים נוסח במצב stub_mode=True:")
        agent = DialogueAgent(stub_mode=True)
        opening = agent.create_opening_message(
            sample_candidate, garden_name, shift_date, shift_hours
        )
        print(opening)

    print("\n==================================================")
    print("2. ניתוח תשובה עמומה (Pydantic ReplyExtractionSchema, logprobs=True)")
    print("==================================================")
    ctx = DialogueContext(
        candidate_name="חן כהן",
        garden_name=garden_name,
        shift_date=shift_date,
        shift_hours=shift_hours,
    )
    print(f"תשובת המועמדת: \"{ambiguous_reply}\"\n")

    try:
        result = agent.process_reply(ctx, ambiguous_reply)
        print("תוצאת חילוץ אילוצים (ExtractedConstraints):")
        print(f"  - סטטוס זמינות (willingness): {result.willingness}")
        print(f"  - שעת הגעה (arrival_time):    {result.arrival_time}")
        print(f"  - הערות (notes):              {result.notes}")
        print(f"  - ציון ביטחון (confidence):   {result.confidence}")
        if result.top_alternatives:
            print("  - חלופות טוקנים מובילות (top token alternatives):")
            for token_str, prob in result.top_alternatives:
                print(f"      * '{token_str}': {prob:.4f} ({prob * 100:.2f}%)")
        elif result.confidence is None:
            print("  - לא הוחזרו logprobs מהמודל המקומי.")
    except Exception as exc:
        print(f"[שים לב: שרת ה-LLM המקומי אינו זמין כרגע: {exc}]")
        print("מדגים ניתוח במצב stub_mode=True:")
        result = agent.process_reply(ctx, ambiguous_reply)
        print(result)

        print("\n[הדגמת מנגנון חישוב ציון ביטחון (logprobs confidence) ודגל בדיקת רכזת]:")
        simulated_raw = (
            "STATUS: CONDITIONAL\n"
            "ARRIVAL: 08:30\n"
            "NOTES: הסייעת תגיע ב-08:30 אם תמצא סידור לילד"
        )
        simulated_confidence = 0.7241
        simulated_alternatives = [
            ("CONDITIONAL", 0.7241),
            ("CONFIRMED", 0.2346),
            ("DECLINED", 0.0408),
        ]
        simulated_result = _parse_llm_constraints(
            raw_output=simulated_raw,
            confidence=simulated_confidence,
            top_alternatives=simulated_alternatives,
        )
        print(f"  - סטטוס: {simulated_result.willingness}")
        print(f"  - שעת הגעה: {simulated_result.arrival_time}")
        print(f"  - הערות (עם דגל רכזת): {simulated_result.notes}")
        print(f"  - ציון ביטחון: {simulated_result.confidence}")
        print("  - חלופות טוקנים מובילות:")
        for t_name, t_p in simulated_result.top_alternatives:
            print(f"      * '{t_name}': {t_p:.4f} ({t_p * 100:.2f}%)")

    print("\n==================================================")
    print("3. מעקב שימוש בטוקנים ועלויות (Token Usage & Economics)")
    print("==================================================")
    summary = agent.get_usage_summary()
    print("סיכום שימוש מצטבר (Usage Summary):")
    for key, val in summary.items():
        print(f"  - {key}: {val}")

    estimated_cost = agent.estimate_cost_usd()
    print(f"\nעלות משוערכת בדולרים (Estimated Cost): ${estimated_cost:.6f}")
    if agent.last_call_usage:
        print(f"שימוש בקריאה האחרונה (Last Call Usage): {agent.last_call_usage}")

    if agent.stub_mode:
        print("\n[הדגמת חישוב עלויות עבור נתוני שימוש לדוגמה עם Prompt Caching]:")
        sim_agent = DialogueAgent()
        sim_agent.total_calls = 2
        sim_agent.total_prompt_tokens = 350
        sim_agent.total_cached_tokens = 220
        sim_agent.total_completion_tokens = 65
        print(f"  - מדדים מדומים: {sim_agent.get_usage_summary()}")
        print(f"  - עלות משוערכת: ${sim_agent.estimate_cost_usd():.6f}")
```

## source/evaluate_agent.py

```python
"""
Automated LLM Evaluation & Regression Runner (Module 3 Part H).

Evaluates classification accuracy against a labeled Hebrew WhatsApp dataset,
verifies zero prompt-to-eval data leakage, tracks regression failures, and
provides deterministic + optional LLM-as-a-judge scoring for free-text replies.
"""

import argparse
import dataclasses
import json
import os
import sys
from typing import Any, Dict, List, Optional

from source.dialogue_agent import DialogueAgent
from source.models import DialogueContext


REQUIRED_CATEGORIES = (
    "common",
    "hard",
    "edge",
    "misleading",
    "varied_style",
    "regression",
)


def load_eval_dataset(path: str = "evals/eval_dataset.json") -> Dict[str, Any]:
    """Load the evaluation dataset from JSON (supports UTF-8 with or without BOM)."""
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if "classification_cases" not in data or not isinstance(data["classification_cases"], list):
        raise ValueError("Evaluation dataset must contain a 'classification_cases' list.")
    return data


def validate_no_prompt_leakage(
    dataset: Dict[str, Any],
    dialogue_agent_source_path: str = "source/dialogue_agent.py",
) -> None:
    """
    Ensure evaluation inputs do not duplicate few-shot examples embedded in prompts.
    Raises ValueError if verbatim overlap is detected.
    """
    if not os.path.exists(dialogue_agent_source_path):
        return

    with open(dialogue_agent_source_path, "r", encoding="utf-8-sig") as f:
        source_text = f.read()

    for case in dataset.get("classification_cases", []):
        reply = (case.get("candidate_reply") or "").strip()
        if len(reply) >= 5 and reply in source_text:
            raise ValueError(
                f"Prompt leakage detected: eval case '{case.get('id')}' appears verbatim in {dialogue_agent_source_path}"
            )


def _build_eval_context(case: Dict[str, Any]) -> DialogueContext:
    """Safely construct a DialogueContext compatible with dataclass or Pydantic definitions."""
    defaults = {
        "candidate_id": case.get("id", "eval_cand"),
        "candidate_name": "סייעת לבדיקה",
        "garden_name": "גן שקד",
        "shift_date": "2026-11-24",
        "shift_hours": "08:00-14:00",
    }
    if dataclasses.is_dataclass(DialogueContext):
        valid_fields = {f.name for f in dataclasses.fields(DialogueContext)}
    elif hasattr(DialogueContext, "model_fields"):
        valid_fields = set(DialogueContext.model_fields.keys())
    elif hasattr(DialogueContext, "__fields__"):
        valid_fields = set(DialogueContext.__fields__.keys())
    else:
        valid_fields = {"candidate_name", "garden_name", "shift_date", "shift_hours"}

    filtered_kwargs = {k: v for k, v in defaults.items() if k in valid_fields}
    return DialogueContext(**filtered_kwargs)


def evaluate_classification(
    agent: DialogueAgent,
    cases: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Run deterministic classification evaluation over all cases in the eval set.
    """
    total_cases = len(cases)
    status_correct = 0
    arrival_correct = 0
    exact_match_count = 0
    low_confidence_count = 0
    per_category: Dict[str, Dict[str, Any]] = {}
    failures: List[Dict[str, Any]] = []

    for case in cases:
        case_id = case.get("id", "unknown")
        category = case.get("category", "uncategorized")
        reply = case["candidate_reply"]
        expected_status = case["expected_status"]
        expected_arrival = case.get("expected_arrival_time")

        if category not in per_category:
            per_category[category] = {
                "total": 0,
                "status_correct": 0,
                "exact_match": 0,
                "status_accuracy": 0.0,
                "exact_match_accuracy": 0.0,
            }

        ctx = _build_eval_context(case)
        result = agent.process_reply(ctx, reply)

        actual_status = getattr(result, "willingness", None)
        actual_arrival = getattr(result, "arrival_time", None)
        confidence = getattr(result, "confidence", None)

        if confidence is not None and confidence < 0.85:
            low_confidence_count += 1

        is_status_ok = actual_status == expected_status
        is_arrival_ok = actual_arrival == expected_arrival
        is_exact_ok = is_status_ok and is_arrival_ok

        per_category[category]["total"] += 1
        if is_status_ok:
            status_correct += 1
            per_category[category]["status_correct"] += 1
        if is_arrival_ok:
            arrival_correct += 1
        if is_exact_ok:
            exact_match_count += 1
            per_category[category]["exact_match"] += 1
        else:
            failures.append(
                {
                    "id": case_id,
                    "category": category,
                    "candidate_reply": reply,
                    "expected_status": expected_status,
                    "actual_status": actual_status,
                    "expected_arrival_time": expected_arrival,
                    "actual_arrival_time": actual_arrival,
                    "notes": case.get("notes", ""),
                }
            )

    for cat_stats in per_category.values():
        cat_total = cat_stats["total"]
        if cat_total > 0:
            cat_stats["status_accuracy"] = round(cat_stats["status_correct"] / cat_total, 4)
            cat_stats["exact_match_accuracy"] = round(cat_stats["exact_match"] / cat_total, 4)

    status_accuracy = round(status_correct / total_cases, 4) if total_cases > 0 else 0.0
    exact_match_accuracy = round(exact_match_count / total_cases, 4) if total_cases > 0 else 0.0

    usage_summary = agent.get_usage_summary() if hasattr(agent, "get_usage_summary") else {}
    estimated_cost = agent.estimate_cost_usd() if hasattr(agent, "estimate_cost_usd") else 0.0

    return {
        "total_cases": total_cases,
        "status_correct": status_correct,
        "arrival_correct": arrival_correct,
        "exact_match_count": exact_match_count,
        "status_accuracy": status_accuracy,
        "exact_match_accuracy": exact_match_accuracy,
        "low_confidence_count": low_confidence_count,
        "per_category": per_category,
        "failures": failures,
        "usage_summary": usage_summary,
        "estimated_cost_usd": estimated_cost,
    }


def evaluate_free_text_response(
    response_text: str,
    required_terms: List[str],
    forbidden_terms: Optional[List[str]] = None,
    max_chars: int = 350,
    use_llm_judge: bool = False,
    agent: Optional[DialogueAgent] = None,
) -> Dict[str, Any]:
    """
    Evaluate a free-text Hebrew WhatsApp message using deterministic rules,
    with optional probabilistic LLM-as-a-judge rubric scoring (1-5).
    """
    forbidden_terms = forbidden_terms or []
    cleaned = (response_text or "").strip()

    has_hebrew = any("\u0590" <= ch <= "\u05FF" for ch in cleaned)
    missing_terms = [term for term in required_terms if term not in cleaned]
    found_forbidden = [term for term in forbidden_terms if term in cleaned]
    within_length = 0 < len(cleaned) <= max_chars

    passed = (
        has_hebrew
        and len(missing_terms) == 0
        and len(found_forbidden) == 0
        and within_length
    )

    report: Dict[str, Any] = {
        "passed": passed,
        "has_hebrew": has_hebrew,
        "missing_required_terms": missing_terms,
        "found_forbidden_terms": found_forbidden,
        "char_length": len(cleaned),
        "within_length": within_length,
        "judge_score": None,
        "judge_reason": None,
    }

    if use_llm_judge and agent is not None and not getattr(agent, "stub_mode", True):
        client = getattr(agent, "client", None)
        if client is not None:
            judge_prompt = (
                "Rate this Hebrew WhatsApp message for a kindergarten substitute teacher from 1 to 5 "
                "on clarity, politeness, and conciseness. Reply with JSON: "
                '{"score": <int 1-5>, "reason": "<short English explanation>"}.\n\n'
                f"Message: {cleaned}"
            )
            resp = client.chat.completions.create(
                model=getattr(agent, "outreach_model", getattr(agent, "model", "qwen3:4b")),
                messages=[{"role": "user", "content": judge_prompt}],
                temperature=0.0,
                max_tokens=80,
            )
            raw_judge = (resp.choices[0].message.content or "").strip()
            try:
                parsed_judge = json.loads(raw_judge)
                report["judge_score"] = parsed_judge.get("score")
                report["judge_reason"] = parsed_judge.get("reason")
            except Exception:
                report["judge_reason"] = raw_judge

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Module 3 Part H LLM Evaluation Suite")
    parser.add_argument(
        "--stub",
        action="store_true",
        help="Run offline using DialogueAgent(stub_mode=True) without calling an LLM server",
    )
    parser.add_argument(
        "--dataset",
        default="evals/eval_dataset.json",
        help="Path to the evaluation JSON dataset",
    )
    args = parser.parse_args()

    dataset = load_eval_dataset(args.dataset)
    validate_no_prompt_leakage(dataset)

    agent = DialogueAgent(stub_mode=args.stub)
    results = evaluate_classification(agent, dataset["classification_cases"])

    mode_label = "STUB MODE (Offline)" if args.stub else "LIVE MODEL MODE"
    print(f"=== LLM Evaluation Report [{mode_label}] ===")
    print(f"Total Cases:          {results['total_cases']}")
    print(f"Status Accuracy:      {results['status_accuracy'] * 100:.1f}% ({results['status_correct']}/{results['total_cases']})")
    print(f"Exact Match Accuracy: {results['exact_match_accuracy'] * 100:.1f}% ({results['exact_match_count']}/{results['total_cases']})")
    print(f"Low Confidence (<0.85): {results['low_confidence_count']}")
    print(f"Usage Summary:        {results['usage_summary']}")
    print(f"Estimated Cost (USD): ${results['estimated_cost_usd']:.6f}")
    print("\n--- Breakdown by Category ---")
    for cat, stats in results["per_category"].items():
        print(
            f"  {cat:<14} | Status: {stats['status_accuracy'] * 100:5.1f}% "
            f"| Exact: {stats['exact_match_accuracy'] * 100:5.1f}% ({stats['exact_match']}/{stats['total']})"
        )

    if results["failures"]:
        print("\n--- Regression / Mismatch Failures ---")
        for fail in results["failures"]:
            print(
                f"  [{fail['id']} | {fail['category']}] Reply: {fail['candidate_reply']!r}\n"
                f"     Expected: ({fail['expected_status']}, {fail['expected_arrival_time']}) "
                f"!= Actual: ({fail['actual_status']}, {fail['actual_arrival_time']})"
            )


if __name__ == "__main__":
    main()
```

## source/exceptions.py

```python
"""Domain-specific exception hierarchy and provider error translation.

This module isolates callers from vendor-specific SDK, HTTP, and transport
exceptions (such as OpenAI, Ollama, httpx, or Pydantic validation errors) by
translating them into stable application-level exceptions with clear Hebrew
error messages.
"""

import json
import socket
from typing import Any, Optional, Tuple, Type

from pydantic import ValidationError

try:
    import openai as _openai
except ImportError:  # pragma: no cover
    _openai = None  # type: ignore

try:
    import httpx as _httpx
except ImportError:  # pragma: no cover
    _httpx = None  # type: ignore


class DialogueServiceError(Exception):
    """Base domain exception for all smart dialogue service failures."""


class DialogueConnectionError(DialogueServiceError):
    """Raised when the LLM server is unreachable, offline, or times out."""


class DialogueAuthenticationError(DialogueServiceError):
    """Raised when API credentials are missing, expired, or invalid (e.g., HTTP 401)."""


class DialogueRateLimitError(DialogueServiceError):
    """Raised when the LLM provider quota or rate limit is exceeded (e.g., HTTP 429)."""


class DialogueResponseError(DialogueServiceError):
    """Raised when the LLM returns empty, malformed, or schema-invalid output."""


def _collect_types(*candidates: Optional[Any]) -> Tuple[Type[BaseException], ...]:
    """Filter out unavailable optional exception types into a tuple for isinstance."""
    valid = []
    for item in candidates:
        if isinstance(item, type) and issubclass(item, BaseException):
            valid.append(item)
    return tuple(valid)


_AUTH_ERROR_TYPES = _collect_types(
    getattr(_openai, "AuthenticationError", None) if _openai else None,
    getattr(_openai, "PermissionDeniedError", None) if _openai else None,
)

_RATE_LIMIT_ERROR_TYPES = _collect_types(
    getattr(_openai, "RateLimitError", None) if _openai else None,
)

_CONNECTION_ERROR_TYPES = _collect_types(
    ConnectionError,
    TimeoutError,
    socket.timeout,
    getattr(_openai, "APIConnectionError", None) if _openai else None,
    getattr(_openai, "APITimeoutError", None) if _openai else None,
    getattr(_httpx, "ConnectError", None) if _httpx else None,
    getattr(_httpx, "TimeoutException", None) if _httpx else None,
    getattr(_httpx, "NetworkError", None) if _httpx else None,
    getattr(_httpx, "RemoteProtocolError", None) if _httpx else None,
)

_RESPONSE_ERROR_TYPES = _collect_types(
    ValidationError,
    json.JSONDecodeError,
    ValueError,
    getattr(_openai, "APIResponseValidationError", None) if _openai else None,
    getattr(_openai, "LengthFinishReasonError", None) if _openai else None,
    getattr(_openai, "ContentFilterFinishReasonError", None) if _openai else None,
)


def _extract_status_code(exc: Exception) -> Optional[int]:
    """Safely extract an HTTP status code from an exception or its response object."""
    status = getattr(exc, "status_code", None)
    if status is None:
        response = getattr(exc, "response", None)
        if response is not None:
            status = getattr(response, "status_code", None)
    try:
        return int(status) if status is not None else None
    except (TypeError, ValueError):
        return None


def translate_provider_error(exc: Exception) -> DialogueServiceError:
    """Translate any provider, SDK, or transport exception into a DialogueServiceError.

    If ``exc`` is already an instance of ``DialogueServiceError``, it is returned
    unchanged. Otherwise, inspects the exception type, HTTP status code, and
    message to return the closest domain exception with a clear Hebrew message.
    """
    if isinstance(exc, DialogueServiceError):
        return exc

    status_code = _extract_status_code(exc)
    exc_name = type(exc).__name__.lower()
    exc_msg = str(exc).lower()
    combined = f"{exc_name} {exc_msg}"

    # 1. Authentication / authorization errors
    if (
        isinstance(exc, _AUTH_ERROR_TYPES)
        or status_code in (401, 403)
        or any(
            kw in combined
            for kw in (
                "authentication",
                "unauthorized",
                "invalid_api_key",
                "invalid api key",
                "incorrect api key",
                "api key",
                "permission denied",
                "permissiondenied",
                "401",
                "403",
            )
        )
    ):
        return DialogueAuthenticationError(
            "שגיאת אימות מול שירות הבינה המלאכותית: פרטי ההתחברות חסרים או שגויים."
        )

    # 2. Quota / rate-limit errors
    if (
        isinstance(exc, _RATE_LIMIT_ERROR_TYPES)
        or status_code == 429
        or any(
            kw in combined
            for kw in (
                "ratelimit",
                "rate limit",
                "rate_limit",
                "too many requests",
                "quota",
                "429",
            )
        )
    ):
        return DialogueRateLimitError(
            "חריגה ממכסת הבקשות של שירות הבינה המלאכותית (Rate Limit). יש לנסות שוב מאוחר יותר."
        )

    # 3. Network / connection / timeout errors
    if (
        isinstance(exc, _CONNECTION_ERROR_TYPES)
        or status_code in (408, 502, 503, 504)
        or any(
            kw in combined
            for kw in (
                "connection",
                "connecterror",
                "timeout",
                "timed out",
                "unreachable",
                "offline",
                "network",
                "refused",
                "dns",
                "502",
                "503",
                "504",
            )
        )
    ):
        return DialogueConnectionError(
            "לא ניתן להתחבר לשרת הבינה המלאכותית או שהחיבור פג תוקף. אנא ודא שהשרת זמין ונסה שנית."
        )

    # 4. Empty, malformed, or schema-invalid LLM response errors
    if (
        isinstance(exc, _RESPONSE_ERROR_TYPES)
        or status_code == 422
        or any(
            kw in combined
            for kw in (
                "validation",
                "json",
                "schema",
                "malformed",
                "empty response",
                "invalid response",
                "parse",
            )
        )
    ):
        return DialogueResponseError(
            "התקבלה תשובה ריקה, פגומה או שאינה תואמת למבנה הנתונים הנדרש משירות הבינה המלאכותית."
        )

    # 5. Generic fallback
    return DialogueServiceError(
        "אירעה שגיאה כללית בשירות השיח החכם. אנא נסה שנית מאוחר יותר."
    )


__all__ = [
    "DialogueServiceError",
    "DialogueConnectionError",
    "DialogueAuthenticationError",
    "DialogueRateLimitError",
    "DialogueResponseError",
    "translate_provider_error",
]
```

## source/models.py

```python
"""Domain models and data transfer objects for the Kindergarten Staff Scheduling Assistant.

This module defines the core data contracts shared across modules. It includes
all data structures needed for Scenario 1 (filtering and ranking candidates),
while also defining the extensible fields required for future MVP phases
(such as candidate phone numbers for WhatsApp messaging, absence lifecycle
statuses for assignment closure, and dynamic constraint models for re-ranking).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

try:
    from typing import Literal
except ImportError:
    from typing_extensions import Literal

from pydantic import BaseModel, Field


@dataclass
class Substitute:
    """Represents a kindergarten assistant / substitute staff member."""

    first_name: str
    last_name: str
    city: str
    neighborhood: str
    age: int
    experience_years: int
    certifications: List[str]
    phone_number: str
    available_days: List[str]
    id: Optional[int] = None
    available_start: str = "07:30"
    available_end: str = "15:00"


@dataclass
class GardenDistance:
    """Represents the pre-calculated travel distance from a substitute to a kindergarten."""

    substitute_id: int
    garden_name: str
    distance_km: float


@dataclass
class AbsenceRequest:
    """Represents a coordinator's report of a sudden staff absence at a kindergarten."""

    garden_name: str
    date: str
    start_time: str
    end_time: str
    absence_id: Optional[int] = None
    status: str = "OPEN"
    assigned_substitute_id: Optional[int] = None
    requirements: List[str] = field(default_factory=list)
    absent_staff_member: str = ""
    notes: str = ""
    assigned_candidate_name: Optional[str] = None
    arrival_time: Optional[str] = None
    created_at: str = ""


@dataclass
class CandidateMatch:
    """Represents a substitute eligible for an absence, populated with garden metrics."""

    substitute_id: int
    first_name: str
    last_name: str
    city: str
    neighborhood: str
    experience_years: int
    certifications: List[str]
    distance_km: float
    phone_number: str = ""
    available_start: str = "07:30"
    available_end: str = "15:00"


@dataclass
class ScoringWeights:
    """Heuristic scoring parameters used to evaluate candidate suitability."""

    experience_weight: float = 10.0
    distance_penalty_weight: float = 2.0
    delay_penalty_per_minute: float = 0.5
    base_score: float = 0.0
    certification_match_bonus: float = 15.0


@dataclass
class CandidateConstraint:
    """Constraints and availability feedback extracted from candidate conversations."""

    substitute_id: int
    delay_minutes: int = 0
    is_available: bool = True
    notes: str = ""


@dataclass
class RankedCandidate:
    """A scored substitute candidate sorted for presentation or placement."""

    candidate: CandidateMatch
    score: float
    rank: int
    breakdown: Dict[str, float] = field(default_factory=dict)


@dataclass
class DialogueContext:
    """Context information for managing arrival confirmation dialogue."""

    candidate_name: str
    garden_name: str
    shift_date: str
    shift_hours: str
    candidate_phone: str = ""
    chat_history: List[Dict[str, str]] = field(default_factory=list)

    @property
    def history(self) -> List[Dict[str, str]]:
        """Alias for chat_history to support multi-turn history access."""
        return self.chat_history

    @history.setter
    def history(self, val: List[Dict[str, str]]) -> None:
        self.chat_history = val


class ReplyExtractionSchema(BaseModel):
    """Pydantic schema for structured constraint extraction from candidate WhatsApp replies."""

    status: Literal["CONFIRMED", "DECLINED", "CONDITIONAL", "PENDING"] = Field(
        ..., description="Classification of the candidate's shift availability"
    )
    arrival_time: Optional[str] = Field(
        default=None,
        description="Arrival time in HH:MM format if arriving late or partially, otherwise null",
    )
    notes: str = Field(
        ..., description="Concise Hebrew summary of the candidate's reply in up to 10 words"
    )


@dataclass
class ExtractedConstraints:
    """Structured availability status and constraints extracted from dialogue."""

    willingness: str = "CONFIRMED"
    arrival_time: Optional[str] = None
    notes: str = "Stub confirmation"
    confidence: Optional[float] = None
    top_alternatives: Optional[List[Tuple[str, float]]] = None
```

## source/orchestrator.py

```python
"""Workflow Orchestrator Module.

This module acts as the core application service, coordinating data flow between
storage, ranking, user interface, and external communication services.

Scenario 1 Role:
    Directs the workflow for an incoming absence: records the request, fetches
    candidates from database storage, invokes the heuristic engine for ranking,
    and returns the sorted candidate recommendations.
MVP Context:
    Serves as the central coordinator across the full MVP lifecycle, connecting
    initial absence intake to dialogue outreach and assignment closure.
"""

from typing import List, Optional

try:
    from source.data_ingestion import DataIngestionService
    from source.database import DatabaseGateway
    from source.models import AbsenceRequest, RankedCandidate
    from source.ranking_engine import HeuristicRankingEngine
except ImportError:
    from .data_ingestion import DataIngestionService
    from .database import DatabaseGateway
    from .models import AbsenceRequest, RankedCandidate
    from .ranking_engine import HeuristicRankingEngine


class AbsenceOrchestrator:
    """Coordinates business workflows across domain services for staff placements."""

    def __init__(
        self,
        db_gateway: Optional[DatabaseGateway] = None,
        ranking_engine: Optional[HeuristicRankingEngine] = None,
        ingestion_service: Optional[DataIngestionService] = None,
    ) -> None:
        """Initialize the orchestrator with required domain dependencies.

        Args:
            db_gateway: DatabaseGateway for database reads and writes.
            ranking_engine: HeuristicRankingEngine for scoring candidate matches.
            ingestion_service: Optional service for pre-prepared file bootstrapping.
        """
        self.db_gateway = db_gateway or DatabaseGateway()
        self.ranking_engine = ranking_engine or HeuristicRankingEngine()
        self.ingestion_service = ingestion_service or DataIngestionService(self.db_gateway)

    def bootstrap_system(
        self, substitutes_file: str = "", distances_file: str = ""
    ) -> None:
        """Initialize the database schema and seed initial pre-prepared data.

        Args:
            substitutes_file: Optional path to pre-prepared assistant profiles dataset.
            distances_file: Optional path to pre-prepared kindergarten distances dataset.
        """
        self.db_gateway.initialize_schema()
        if substitutes_file and distances_file:
            self.ingestion_service.seed_database(substitutes_file, distances_file)
        else:
            self.ingestion_service.seed_default_data()

    def handle_absence_report(
        self, request: AbsenceRequest
    ) -> List[RankedCandidate]:
        """Execute the Scenario 1 placement pipeline for a reported absence.

        Performs the following sequence:
        1. Records the absence request in persistent storage.
        2. Queries eligible substitute candidates for the specified kindergarten and date.
        3. Invokes the heuristic ranking engine to score and order the candidates.
        4. Returns the sorted list of ranked candidate recommendations.

        Args:
            request: AbsenceRequest containing kindergarten name, date, and hours.

        Returns:
            A list of RankedCandidate objects sorted by descending heuristic score.
        """
        # Ensure default data is seeded if database is fresh
        self.ingestion_service.seed_default_data()

        # 1. Record the absence request in storage
        self.db_gateway.create_absence(request)

        # 2. Query available candidate substitutes for the target garden and date
        candidates = self.db_gateway.get_candidates_for_garden(
            request.garden_name, request.date
        )

        # 3. Compute heuristic scores and order by suitability
        ranked_candidates = self.ranking_engine.rank_candidates(candidates, request)

        return ranked_candidates
```

## source/outreach_manager.py

```python
"""End-to-End Orchestrator connecting Absence Report -> Auto Stage 3 Ranking -> Top-3 WhatsApp Outreach -> Policy-Gated Assignment.

Pipeline flow:
1. Coordinator reports an absence -> ``dispatch_absence_pipeline`` immediately:
   a. Opens the absence request in LiveDataStore.
   b. Automatically runs Stage 3 SQL filtering + heuristic scoring & ranking.
   c. Selects the Top 3 ranked candidates and dispatches personalized WhatsApp
      confirmation messages to all 3 simultaneously.
2. When any candidate replies via ``process_candidate_whatsapp_reply``:
   a. Evaluates the reply (via LLM when enabled, or deterministic Hebrew NLU fallback).
   b. Runs a deterministic Policy Gate (``POLICY_CONFIG``) that separates language
      understanding from assignment decisions — preventing accidental assignment on
      late arrivals, early departures, caveats, or ambiguous replies.
   c. Supports a 2-step negotiation flow for partial availability:
      - Step 1: Asks whether the substitute can arrive on time / cover the full shift.
      - Step 2: If she confirms full shift -> auto-assigns & closes competing threads.
                If she insists on partial hours -> marks ``PARTIAL_OFFER``, keeps
                competing threads open, and surfaces coordinator approve/reject controls.
"""

import os
import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from source import data_store
    from source.dialogue_agent import generate_tool_aware_reply
    from source.special_classifier import is_unambiguous_confirmation
    from source.substitute_dialogue import (
        DialogueContext,
        DialogueServiceError,
        ExtractedConstraints,
        classify_substitute_reply,
        draft_shift_invitation,
        reply_to_substitute_question,
    )
    from source.tools import (
        assign_substitute_to_shift,
        check_shift_eligibility,
        escalate_question_to_coordinator,
        get_garden_info,
        rank_candidates_for_absence,
        report_staff_absence,
    )
except (ImportError, ModuleNotFoundError):  # pragma: no cover
    import data_store  # type: ignore
    from dialogue_agent import generate_tool_aware_reply  # type: ignore
    from special_classifier import is_unambiguous_confirmation  # type: ignore
    from substitute_dialogue import (  # type: ignore
        DialogueContext,
        DialogueServiceError,
        ExtractedConstraints,
        classify_substitute_reply,
        draft_shift_invitation,
        reply_to_substitute_question,
    )
    from tools import (  # type: ignore
        assign_substitute_to_shift,
        check_shift_eligibility,
        escalate_question_to_coordinator,
        get_garden_info,
        rank_candidates_for_absence,
        report_staff_absence,
    )


TOP_K_OUTREACH: int = 3

# Central policy configuration — tune operational guardrails in one place
POLICY_CONFIG: Dict[str, Any] = {
    "max_auto_late_minutes": 0,             # 0 = כל איחור עובר בירור הקדמה ואז אישור רכזת
    "max_auto_early_leave_minutes": 0,      # 0 = כל יציאה מוקדמת עוברת בירור ואז אישור רכזת
    "ask_before_escalating_partial": True,  # קודם לשאול אם תוכל להגיע בזמן, ורק אז להעביר לרכזת
    "close_others_on_partial": False,       # לא לסגור שיחות מתחרות בזמן הצעה חלקית
    "min_confidence": 0.85,                 # סף ביטחון מינימלי להחלטה אוטומטית
}

# Marker phrases stored in bot messages to track multi-turn negotiation stage reliably
_CLARIFY_TIME_MARKER = "באיזו שעה תוכלי להגיע"
_NEGOTIATE_ON_TIME_MARKER = "האם יש סיכוי שתוכלי להגיע בכל זאת בזמן"
_NEGOTIATE_FULL_END_MARKER = "האם יש סיכוי שתוכלי להישאר בכל זאת עד"


def compose_initial_outreach_message(
    candidate_first_name: str,
    garden_name: str,
    garden_address: str,
    day_of_week: str,
    shift_date: str,
    shift_hours: str,
    notes: str = "",
) -> str:
    """Build a friendly, clear Hebrew WhatsApp outreach message for a ranked substitute."""
    note_part = f"\nדגש למשמרת: {notes}" if notes else ""
    addr_part = f" ({garden_address})" if garden_address else ""
    return (
        f"היי {candidate_first_name}, כאן מוקד שיבוץ הסייעות 🌸\n"
        f"התפנתה קריאת החלפה דחופה ב{garden_name}{addr_part} "
        f"ליום {day_of_week} ({shift_date}) בשעות {shift_hours}.{note_part}\n"
        f"הפנייה נשלחה במקביל ל-3 סייעות מובילות — הראשונה שתאשר תשובץ למשמרת.\n"
        f"האם את מאשרת הגעה?"
    )


def _should_use_llm(use_llm: Optional[bool]) -> bool:
    """Resolve whether live LLM dialogue is enabled for outreach calls."""
    if use_llm is not None:
        return bool(use_llm)
    return os.getenv("OUTREACH_USE_LLM", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def _build_dialogue_context(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    shift_hours: str,
    candidate_phone: str = "",
    messages: Optional[List[Dict[str, Any]]] = None,
) -> DialogueContext:
    """Construct a multi-turn DialogueContext from an outreach thread record."""
    chat_history = [
        {
            "role": "assistant" if m.get("sender") == "bot" else "user",
            "content": m.get("text", ""),
        }
        for m in (messages or [])
        if m.get("text")
    ]
    return DialogueContext(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        shift_hours=shift_hours,
        candidate_phone=candidate_phone,
        chat_history=chat_history,
    )


def _constraints_payload(
    constraints: ExtractedConstraints, delay_minutes: int = 0
) -> Dict[str, Any]:
    """Convert ExtractedConstraints into a dict for LiveDataStore thread persistence."""
    return {
        "willingness": constraints.willingness,
        "arrival_time": constraints.arrival_time,
        "delay_minutes": int(delay_minutes),
        "confidence": constraints.confidence,
        "notes": constraints.notes,
    }


def _hhmm_to_minutes(hhmm: Optional[str]) -> Optional[int]:
    if not hhmm:
        return None
    m = re.match(r"^\s*([01]?\d|2[0-3]):([0-5]\d)\s*$", hhmm)
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def _minutes_to_hhmm(total_minutes: int) -> str:
    clamped = max(0, min(23 * 60 + 59, int(total_minutes)))
    return f"{clamped // 60:02d}:{clamped % 60:02d}"


def _parse_shift_hours(shift_hours: str) -> Tuple[Optional[str], Optional[str]]:
    """Parse '07:30-14:00' / '07:30 - 14:00' / '07:30–14:00' into (start, end)."""
    matches = re.findall(r"([01]?\d|2[0-3]):([0-5]\d)", shift_hours or "")
    if len(matches) >= 2:
        start = f"{int(matches[0][0]):02d}:{matches[0][1]}"
        end = f"{int(matches[1][0]):02d}:{matches[1][1]}"
        return start, end
    if len(matches) == 1:
        start = f"{int(matches[0][0]):02d}:{matches[0][1]}"
        return start, None
    return None, None


def _normalize_hour_for_kindergarten(hour: int, minute: int = 0) -> str:
    """Normalize shorthand Israeli spoken hours (e.g. 1..4 -> 13..16 in daytime shifts)."""
    if 1 <= hour <= 4:
        hour += 12
    return f"{hour:02d}:{minute:02d}"


def _extract_time_signals(
    reply_text: str,
    shift_start: Optional[str],
    shift_end: Optional[str],
) -> Dict[str, Any]:
    """Deterministic extractor for arrival times, early departures, late phrases, and caveats."""
    clean = (reply_text or "").strip()
    start_min = _hhmm_to_minutes(shift_start)
    end_min = _hhmm_to_minutes(shift_end)

    departure_time: Optional[str] = None
    departure_spans: List[Tuple[int, int]] = []

    # 1. Explicit early-departure patterns (e.g. "עד 12:00", "רק עד 13", "חייבת לצאת ב-12:30")
    dep_patterns = (
        r"(?:רק\s+)?עד\s+(?:ה?שעה\s+)?([01]?\d|2[0-3]):([0-5]\d)",
        r"(?:לצאת|יוצאת|אצא|לעזוב)\s+(?:ב-?\s*|בשעה\s+)?([01]?\d|2[0-3]):([0-5]\d)",
    )
    for pat in dep_patterns:
        m = re.search(pat, clean)
        if m:
            departure_time = f"{int(m.group(1)):02d}:{m.group(2)}"
            departure_spans.append(m.span())
            break

    if not departure_time:
        dep_short_patterns = (
            r"(?:רק\s+)?עד\s+(?:ה?שעה\s+)?([01]?\d|2[0-3])(\s+וחצי)?(?=$|[\s,\.!\?])",
            r"(?:לצאת|יוצאת|אצא|לעזוב)\s+(?:ב-?\s*|בשעה\s+)?([01]?\d|2[0-3])(\s+וחצי)?(?=$|[\s,\.!\?])",
        )
        for pat in dep_short_patterns:
            m = re.search(pat, clean)
            if m:
                minute = 30 if m.group(2) else 0
                departure_time = _normalize_hour_for_kindergarten(int(m.group(1)), minute)
                departure_spans.append(m.span())
                break

    # Mask departure spans so arrival regex won't re-read departure hour as arrival hour
    arrival_search_text = clean
    for s_idx, e_idx in sorted(departure_spans, reverse=True):
        arrival_search_text = arrival_search_text[:s_idx] + " " + arrival_search_text[e_idx:]

    # 2. Explicit arrival time: HH:MM
    arrival_time: Optional[str] = None
    hm = re.search(r"(?:^|[^\d:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", arrival_search_text)
    if hm:
        arrival_time = f"{int(hm.group(1)):02d}:{hm.group(2)}"

    # 3. Shorthand numeric arrival hour (e.g. "ב-9", "ב9", "מ-8 וחצי", "בשעה 9", "בסביבות 9")
    if not arrival_time:
        sm = re.search(
            r"(?:ב-?|מ-?|בשעה\s+|בסביבות\s+|סביב\s+|בערך\s+ב-?)\s*([01]?\d|2[0-3])(\s+וחצי|\s+ורבע)?(?=$|[\s,\.!\?])",
            arrival_search_text,
        )
        if sm:
            extra = (sm.group(2) or "").strip()
            minute = 30 if "חצי" in extra else (15 if "רבע" in extra else 0)
            arrival_time = _normalize_hour_for_kindergarten(int(sm.group(1)), minute)

    # 4. Spoken Hebrew hours
    if not arrival_time:
        spoken_times = (
            ("שבע וחצי", "07:30"),
            ("שבע ורבע", "07:15"),
            ("רבע לשמונה", "07:45"),
            ("שמונה וחצי", "08:30"),
            ("שמונה ורבע", "08:15"),
            ("רבע לתשע", "08:45"),
            ("תשע וחצי", "09:30"),
            ("תשע ורבע", "09:15"),
            ("רבע לעשר", "09:45"),
            ("עשר וחצי", "10:30"),
            ("בשבע", "07:00"),
            ("בשמונה", "08:00"),
            ("בתשע", "09:00"),
            ("בעשר", "10:00"),
            ("באחת עשרה", "11:00"),
            ("בשתיים עשרה", "12:00"),
            ("בשתים עשרה", "12:00"),
        )
        for phrase, mapped_hhmm in spoken_times:
            if phrase in arrival_search_text:
                arrival_time = mapped_hhmm
                break

    # 5. Relative delay expressions (e.g. "איחור של 20 דקות", "באיחור של חצי שעה", "אאחר ברבע שעה")
    relative_delay_min: Optional[int] = None
    if not arrival_time:
        rel_num = re.search(
            r"(?:איחור\s+של|אאחר\s+ב-?|מאחרת\s+ב-?|לאחר\s+ב-?)\s*(\d{1,3})\s*דק",
            clean,
        )
        if rel_num:
            relative_delay_min = int(rel_num.group(1))
        elif re.search(r"(?:איחור|אאחר|מאחרת|לאחר).*?חצי\s+שעה|חצי\s+שעה\s+איחור", clean):
            relative_delay_min = 30
        elif re.search(r"(?:איחור|אאחר|מאחרת|לאחר).*?רבע\s+שעה|רבע\s+שעה\s+איחור", clean):
            relative_delay_min = 15
        elif re.search(r"(?:איחור|אאחר|מאחרת|לאחר).*?שעה(?:\s|$|[\.,!\?])|שעה\s+איחור", clean):
            relative_delay_min = 60

        if relative_delay_min is not None and start_min is not None:
            arrival_time = _minutes_to_hhmm(start_min + relative_delay_min)

    # 6. Compute delay / early-leave minutes against shift schedule
    delay_minutes = 0
    if arrival_time and start_min is not None:
        arr_min = _hhmm_to_minutes(arrival_time)
        if arr_min is not None:
            delay_minutes = max(0, arr_min - start_min)
    elif relative_delay_min is not None:
        delay_minutes = relative_delay_min

    early_leave_minutes = 0
    if departure_time and end_min is not None:
        dep_min = _hhmm_to_minutes(departure_time)
        if dep_min is not None:
            early_leave_minutes = max(0, end_min - dep_min)

    # 7. Unspecified late / early-leave / caveat markers
    late_markers = (
        "באיחור",
        "איחור",
        "אאחר",
        "מאחרת",
        "לאחר",
        "מאוחר יותר",
        "קצת מאוחר",
        "אגיע מאוחר",
        "לא אספיק בזמן",
        "לא אצליח להגיע בזמן",
        "לא אוכל בזמן",
        "אחרי ההתחלה",
    )
    early_leave_markers = (
        "לצאת מוקדם",
        "אצא מוקדם",
        "חייבת לצאת",
        "צריכה לצאת",
        "רק חצי יום",
        "חצי משמרת",
        "חלק מהמשמרת",
        "חלק מהיום",
    )
    caveat_markers = (
        "אבל",
        "רק אם",
        "בתנאי",
        "רק מ",
        "רק ב",
        "רק עד",
        "מלבד",
        "חוץ מ",
    )

    unspecified_late = (not arrival_time) and any(m in clean for m in late_markers)
    unspecified_early_leave = (not departure_time) and any(m in clean for m in early_leave_markers)
    has_caveat = any(m in clean for m in caveat_markers)

    return {
        "arrival_time": arrival_time,
        "delay_minutes": delay_minutes,
        "departure_time": departure_time,
        "early_leave_minutes": early_leave_minutes,
        "unspecified_late": unspecified_late,
        "unspecified_early_leave": unspecified_early_leave,
        "has_caveat": has_caveat,
    }


def _detect_negotiation_stage(thread: Dict[str, Any]) -> str:
    """Inspect prior bot messages in the thread to determine current multi-turn stage."""
    bot_msgs = [
        m.get("text", "")
        for m in (thread.get("messages") or [])
        if m.get("sender") == "bot"
    ]
    if not bot_msgs:
        return "NORMAL"
    last_bot = bot_msgs[-1]
    if _NEGOTIATE_ON_TIME_MARKER in last_bot or _NEGOTIATE_FULL_END_MARKER in last_bot:
        return "AWAITING_FULL_SHIFT_CONFIRM"
    if _CLARIFY_TIME_MARKER in last_bot:
        return "AWAITING_TIME_CLARIFICATION"
    if thread.get("status") == "PARTIAL_OFFER":
        return "PARTIAL_OFFER"
    return "NORMAL"


def _is_full_shift_decline(clean_reply: str) -> bool:
    """Return True only when the substitute declines the ENTIRE shift (not just coming on time)."""
    full_decline_markers = (
        "אוותר",
        "מוותרת",
        "תבטלי",
        "תמשיכו הלאה",
        "לא יכולה בכלל",
        "לא אוכל בכלל",
        "לא רלוונטי",
        "חולה",
        "תפוסה",
        "לא פנויה",
        "לא מתאים",
    )
    return any(m in clean_reply for m in full_decline_markers)


def _is_on_time_agreement(clean_reply: str) -> bool:
    """Return True when the substitute agrees to cover the full shift on time in Step 2."""
    on_time_phrases = (
        "בזמן",
        "אסתדר",
        "אתארגן",
        "אקדים",
        "טוב בסדר",
        "בסדר גמור",
        "בסדר, אגיע",
        "בסדר אגיע",
        "אשאר עד הסוף",
        "אוכל להישאר",
        "מאשרת",
        "אגיע",
        "סגור",
        "כן",
    )
    negation_markers = (
        "לא אוכל",
        "לא יכולה",
        "לא אצליח",
        "לא אספיק",
        "אי אפשר",
        "לצערי לא",
        "רק מ",
        "רק ב",
        "רק עד",
        "באיחור",
    )
    if any(n in clean_reply for n in negation_markers):
        return False
    return is_unambiguous_confirmation(clean_reply) or any(
        p in clean_reply for p in on_time_phrases
    )


def dispatch_absence_pipeline(
    garden_name: str,
    shift_date: str,
    start_time: str,
    end_time: str,
    absent_staff_member: str = "",
    notes: str = "",
    requirements: Optional[List[str]] = None,
    top_k: int = TOP_K_OUTREACH,
    use_llm: Optional[bool] = None,
) -> Dict[str, Any]:
    """Execute the full automated pipeline upon coordinator absence reporting."""
    store = data_store.get_default_store()
    llm_enabled = _should_use_llm(use_llm)

    # Step 1: Open the absence request
    created = report_staff_absence(
        garden_name=garden_name,
        shift_date=shift_date,
        start_time=start_time,
        end_time=end_time,
        absent_staff_member=absent_staff_member,
        notes=notes,
        requirements=requirements,
    )
    absence = created["absence"]
    ticket_code = absence["ticket_code"]
    canonical_garden = absence["garden_name"]

    # Step 2: Automatically run Stage 3 SQL filtering & heuristic ranking
    ranking = rank_candidates_for_absence(
        garden_name=canonical_garden,
        shift_date=absence["date"],
        start_time=absence["start_time"],
        end_time=absence["end_time"],
        requirements=absence["requirements"],
    )
    ranked_candidates: List[Dict[str, Any]] = ranking["ranked_candidates"]
    excluded_candidates: List[Dict[str, Any]] = ranking["excluded_candidates"]
    day_of_week: str = ranking["day_of_week"]

    # Step 3: Automatically message Top K (default 3) highest-ranked candidates
    garden_record = store.get_garden(canonical_garden) or {}
    garden_address = garden_record.get("address", "")

    top_candidates = ranked_candidates[: max(1, int(top_k))]
    created_threads: List[Dict[str, Any]] = []
    contacted_names: List[str] = []

    for cand in top_candidates:
        first_name = cand["full_name"].split()[0]
        msg = compose_initial_outreach_message(
            candidate_first_name=first_name,
            garden_name=canonical_garden,
            garden_address=garden_address,
            day_of_week=day_of_week,
            shift_date=absence["date"],
            shift_hours=absence["shift_hours"],
            notes=absence.get("notes", ""),
        )
        if llm_enabled:
            ctx = _build_dialogue_context(
                candidate_name=cand["full_name"],
                garden_name=canonical_garden,
                shift_date=absence["date"],
                shift_hours=absence["shift_hours"],
                candidate_phone=cand["phone_number"],
            )
            try:
                msg = draft_shift_invitation(ctx, stub_mode=False)
            except DialogueServiceError:
                pass

        thread = store.create_outreach_thread(
            absence_code=ticket_code,
            garden_name=canonical_garden,
            shift_date=absence["date"],
            shift_hours=absence["shift_hours"],
            rank=cand["rank"],
            substitute_id=cand["substitute_id"],
            candidate_name=cand["full_name"],
            candidate_phone=cand["phone_number"],
            score=cand["score"],
            initial_message=msg,
        )
        created_threads.append(thread)
        contacted_names.append(cand["full_name"])

    new_status = "IN_PROGRESS" if created_threads else "OPEN"
    updated_absence = store.save_absence_ranking(
        ticket_code=ticket_code,
        day_of_week=day_of_week,
        ranked_candidates=ranked_candidates,
        excluded_candidates=excluded_candidates,
        contacted_candidates=contacted_names,
        new_status=new_status,
    )

    return {
        "absence": updated_absence or absence,
        "ranking": ranking,
        "outreach_threads": created_threads,
    }


def _fallback_classify_reply(
    reply_text: str,
    shift_start: Optional[str] = None,
    shift_end: Optional[str] = None,
) -> ExtractedConstraints:
    """Deterministic Hebrew NLU fallback supporting negations, hesitations, and partial hours."""
    clean = (reply_text or "").strip()
    norm = re.sub(r"[\.!,\?\s]+$", "", clean)

    signals = _extract_time_signals(clean, shift_start, shift_end)

    exact_declines = {
        "לא",
        "ממש לא",
        "לא תודה",
        "לא, תודה",
        "שלילי",
        "אוותר",
        "מוותרת",
    }
    decline_markers = (
        "לא יכולה",
        "לא יכול",
        "לא אוכל",
        "לא פנויה",
        "לא פנוי",
        "לא מתאים",
        "לא מסתדר",
        "לצערי לא",
        "אי אפשר",
        "מוותרת",
        "אוותר",
        "תפוסה",
        "חולה",
        "לא מגיעה",
        "לא מגיע",
        "לא אגיע",
        "לא רלוונטי",
    )
    negation_before_time = re.search(
        r"(?:^|\s)לא\s+(?:ב-?\s*\d|אגיע|מגיעה|אספיק|אוכל)", clean
    )

    has_partial_offer = bool(
        signals["arrival_time"]
        or signals["departure_time"]
        or signals["unspecified_late"]
        or signals["unspecified_early_leave"]
    )

    if (
        norm in exact_declines
        or (not has_partial_offer and (any(m in clean for m in decline_markers) or negation_before_time))
    ):
        return ExtractedConstraints(
            willingness="DECLINED",
            arrival_time=None,
            notes="סירוב מפורש של הסייעת",
            confidence=0.97,
        )

    hesitation_markers = (
        "לא יודע",
        "לא בטוח",
        "אולי",
        "אבדוק",
        "לבדוק",
        "נראה לי",
        "תלוי",
        "אנסה",
        "מנסה",
    )
    if has_partial_offer and not any(h in clean for h in hesitation_markers):
        note_parts: List[str] = []
        if signals["arrival_time"]:
            note_parts.append(f"הגעה בשעה {signals['arrival_time']}")
        elif signals["unspecified_late"]:
            note_parts.append("הגעה באיחור (ללא שעה)")
        if signals["departure_time"]:
            note_parts.append(f"יציאה בשעה {signals['departure_time']}")
        elif signals["unspecified_early_leave"]:
            note_parts.append("יציאה מוקדמת (ללא שעה)")
        return ExtractedConstraints(
            willingness="CONDITIONAL",
            arrival_time=signals["arrival_time"],
            notes=", ".join(note_parts) or "התניית שעות",
            confidence=0.95,
        )

    if (
        is_unambiguous_confirmation(clean)
        and not signals["has_caveat"]
        and not any(h in clean for h in hesitation_markers)
        and "?" not in clean
    ):
        return ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="אישור הגעה חד-משמעי בזמן",
            confidence=0.98,
        )

    return ExtractedConstraints(
        willingness="PENDING",
        arrival_time=None,
        notes="ממתין לאישור סופי",
        confidence=0.92,
    )


def _is_question_or_inquiry(reply_text: str) -> bool:
    """Return True if the message is a question or operational inquiry about the kindergarten."""
    question_markers = (
        "?",
        "איפה",
        "חניה",
        "חנייה",
        "כתובת",
        "שכר",
        "תעריף",
        "מי הגננת",
        "גננת",
        "צוות",
        "איזה גן",
        "כמה משלמים",
        "כמה",
        "האם",
        "אלרגי",
        "בוטנים",
        "הערות",
        "פרטים",
        "שעות",
        "מיקרוגל",
        "נסיעות",
        "מתי",
    )
    return any(marker in reply_text for marker in question_markers)


def _handle_question_deterministically(
    candidate_name: str,
    first_name: str,
    garden_name: str,
    shift_date: str,
    clean_reply: str,
) -> Tuple[str, str, str]:
    """Answer known garden questions via get_garden_info or escalate unknown questions."""
    lower_q = clean_reply.lower()
    known_topics = (
        "חניה",
        "חנייה",
        "כתובת",
        "איפה",
        "שכר",
        "תעריף",
        "גננת",
        "צוות",
        "אלרגי",
        "בוטנים",
        "הערות",
        "פרטים",
        "שעות",
    )
    if any(k in lower_q for k in known_topics):
        garden_details = get_garden_info(garden_name)
        reply = (
            f"בשמחה {first_name}! הנה הפרטים הרלוונטיים:\n{garden_details}\n\n"
            f"האם תרצי לאשר הגעה למשמרת?"
        )
        return reply, "QUESTION_ANSWERED", "QUESTION_ANSWERED"

    esc_summary = escalate_question_to_coordinator(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        question=clean_reply,
    )
    esc_reply = (
        f"העברתי את השאלה שלך לרכזת השיבוץ לבדיקה מהירה ({esc_summary.splitlines()[0]}). "
        f"נחזור אלייך בהקדם!"
    )
    return esc_reply, "ESCALATED", "ESCALATED"


def _close_competing_threads(
    store: data_store.LiveDataStore,
    absence_code: str,
    winning_thread_id: str,
    garden_name: str,
    shift_date: str,
) -> List[Dict[str, Any]]:
    """Notify all other contacted candidates for the same absence that the shift was filled."""
    closed: List[Dict[str, Any]] = []
    open_statuses = (
        "SENT",
        "PENDING",
        "QUESTION_ANSWERED",
        "PARTIAL_OFFER",
        "ESCALATED",
    )
    for thread in store.list_outreach_threads(absence_code=absence_code):
        if thread["thread_id"] == winning_thread_id:
            continue
        if thread["status"] in open_statuses:
            first_name = thread["candidate_name"].split()[0]
            cancel_msg = (
                f"היי {first_name}, תודה רבה על הזמינות! 🙏 "
                f"המשמרת ב{garden_name} בתאריך {shift_date} כבר אוישה על ידי מחליפה אחרת שאישרה ראשונה. "
                f"נשמח לפנות אלייך בקריאה הבאה!"
            )
            updated = store.append_outreach_message(
                thread_id=thread["thread_id"],
                sender="bot",
                text=cancel_msg,
                new_status="CLOSED_FILLED",
            )
            if updated:
                closed.append(updated)
    return closed


def _escalate_partial_offer(
    store: data_store.LiveDataStore,
    thread_id: str,
    candidate_name: str,
    first_name: str,
    garden_name: str,
    shift_date: str,
    shift_hours: str,
    arrival_time: Optional[str],
    delay_minutes: int,
    departure_time: Optional[str],
    early_leave_minutes: int,
    raw_reply: str,
    constraints: ExtractedConstraints,
) -> Dict[str, Any]:
    """Escalate a confirmed partial-availability offer to the coordinator without closing other threads."""
    parts: List[str] = []
    if arrival_time and delay_minutes > 0:
        parts.append(f"הגעה בשעה {arrival_time} (איחור של {delay_minutes} דקות)")
    elif arrival_time:
        parts.append(f"הגעה בשעה {arrival_time}")
    if departure_time and early_leave_minutes > 0:
        parts.append(f"יציאה בשעה {departure_time} (מוקדם ב-{early_leave_minutes} דקות)")
    elif departure_time:
        parts.append(f"יציאה בשעה {departure_time}")
    if not parts:
        parts.append(f"זמינות חלקית ({raw_reply})")
    desc = " ו".join(parts)

    escalate_question_to_coordinator(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        question=f"הצעת הגעה חלקית למשמרת ({shift_hours}): {desc}",
    )

    partial_constraints = ExtractedConstraints(
        willingness="PARTIAL_OFFER",
        arrival_time=arrival_time or constraints.arrival_time,
        notes=desc,
        confidence=max(constraints.confidence or 0.92, 0.92),
    )
    ext_payload = _constraints_payload(partial_constraints, delay_minutes=delay_minutes)

    wait_reply = (
        f"תודה על העדכון {first_name}! 🙏\n"
        f"העברתי את ההצעה שלך ({desc}) לאישור רכזת השיבוץ.\n"
        f"בינתיים הפנייה נשארת פתוחה לבדיקת זמינות מלאה לשעות {shift_hours}, "
        f"ונעדכן אותך ברגע שתתקבל החלטה."
    )
    updated_thread = store.append_outreach_message(
        thread_id=thread_id,
        sender="bot",
        text=wait_reply,
        new_status="PARTIAL_OFFER",
        extracted_constraints=ext_payload,
    )
    return {
        "action": "PARTIAL_OFFER",
        "thread": updated_thread,
        "bot_reply": wait_reply,
    }


def _complete_assignment(
    store: data_store.LiveDataStore,
    thread: Dict[str, Any],
    arrival_time: Optional[str],
    ext_payload: Dict[str, Any],
    coordinator_approved: bool = False,
) -> Dict[str, Any]:
    """Assign candidate atomically, notify her on WhatsApp, and close competing threads."""
    thread_id = thread["thread_id"]
    candidate_name = thread["candidate_name"]
    first_name = candidate_name.split()[0]
    garden_name = thread["garden_name"]
    shift_date = thread["shift_date"]
    absence_code = thread["absence_code"]

    assign_result = assign_substitute_to_shift(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        arrival_time=arrival_time,
    )

    # Coordinator override: if rejected only due to the 30-min auto-policy inside tools.py,
    # complete the atomic assignment while preserving the approved arrival time in the message.
    if (
        coordinator_approved
        and "לא ניתן לשבץ" in assign_result
        and "כבר" not in assign_result
        and "משובצת" not in assign_result
    ):
        assign_result = assign_substitute_to_shift(
            candidate_name=candidate_name,
            garden_name=garden_name,
            shift_date=shift_date,
            arrival_time=None,
        )

    if "לא ניתן לשבץ" in assign_result:
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=assign_result,
            new_status="CLOSED_FILLED",
            extracted_constraints=ext_payload,
        )
        return {
            "action": "ALREADY_FILLED",
            "thread": updated_thread,
            "bot_reply": assign_result,
        }

    garden_record = store.get_garden(garden_name) or {}
    arr_note = f" (שעת הגעה מאושרת: {arrival_time})" if arrival_time else ""
    prefix = (
        f"חדשות טובות {first_name}! רכזת השיבוץ אישרה את ההגעה שלך 🎉\n"
        if coordinator_approved
        else f"איזה יופי {first_name}, "
    )
    confirm_reply = (
        f"{prefix}שובצת בהצלחה למשמרת ב{garden_name} "
        f"בתאריך {shift_date} ({thread.get('shift_hours', '')}){arr_note}!\n"
        f"כתובת הגן: {garden_record.get('address', '')}\n"
        f"חניה: {garden_record.get('parking_info', '')}\n"
        f"עדכנו גם את רכזת השיבוץ. בהצלחה!"
    )
    updated_thread = store.append_outreach_message(
        thread_id=thread_id,
        sender="bot",
        text=confirm_reply,
        new_status="CONFIRMED_ASSIGNED",
        extracted_constraints=ext_payload,
    )
    closed_others = _close_competing_threads(
        store=store,
        absence_code=absence_code,
        winning_thread_id=thread_id,
        garden_name=garden_name,
        shift_date=shift_date,
    )
    return {
        "action": "ASSIGNED",
        "thread": updated_thread,
        "closed_threads": closed_others,
        "bot_reply": confirm_reply,
    }


def approve_partial_offer_by_coordinator(thread_id: str) -> Dict[str, Any]:
    """Allow the coordinator to manually approve a PARTIAL_OFFER or ESCALATED candidate."""
    store = data_store.get_default_store()
    thread = store.get_outreach_thread(thread_id)
    if thread is None:
        raise ValueError(f"שרשור שיחה '{thread_id}' לא נמצא במערכת.")

    current_shift = store.get_shift(thread["garden_name"], thread["shift_date"])
    if thread["status"] in ("CLOSED_FILLED", "CONFIRMED_ASSIGNED") or (
        current_shift is not None and current_shift.get("status") == "ASSIGNED"
    ):
        return {
            "action": "ALREADY_FILLED",
            "thread": thread,
            "bot_reply": "המשמרת כבר אוישה.",
        }

    arrival_time = thread.get("arrival_time")
    shift_start, _ = _parse_shift_hours(thread.get("shift_hours", ""))
    delay_minutes = 0
    if arrival_time and shift_start:
        a_m = _hhmm_to_minutes(arrival_time)
        s_m = _hhmm_to_minutes(shift_start)
        if a_m is not None and s_m is not None:
            delay_minutes = max(0, a_m - s_m)

    approved_constraints = ExtractedConstraints(
        willingness="CONFIRMED",
        arrival_time=arrival_time,
        notes="אושר ידנית על ידי רכזת השיבוץ",
        confidence=1.0,
    )
    ext_payload = _constraints_payload(approved_constraints, delay_minutes=delay_minutes)
    return _complete_assignment(
        store=store,
        thread=thread,
        arrival_time=arrival_time,
        ext_payload=ext_payload,
        coordinator_approved=True,
    )


def reject_partial_offer_by_coordinator(thread_id: str) -> Dict[str, Any]:
    """Allow the coordinator to decline a partial offer while keeping other candidates open."""
    store = data_store.get_default_store()
    thread = store.get_outreach_thread(thread_id)
    if thread is None:
        raise ValueError(f"שרשור שיחה '{thread_id}' לא נמצא במערכת.")

    first_name = thread["candidate_name"].split()[0]
    shift_hours = thread.get("shift_hours", "")
    reject_msg = (
        f"תודה רבה {first_name} על הרצון לעזור 🙏 "
        f"למשמרת הזו הרכזת חייבת כיסוי מלא לשעות {shift_hours}, "
        f"ולכן נמשיך מול מועמדות אחרות. נשמח לפנות אלייך בקריאה הבאה!"
    )
    updated_thread = store.append_outreach_message(
        thread_id=thread_id,
        sender="bot",
        text=reject_msg,
        new_status="DECLINED",
    )
    return {
        "action": "DECLINED",
        "thread": updated_thread,
        "bot_reply": reject_msg,
    }


def process_candidate_whatsapp_reply(
    thread_id: str,
    reply_text: str,
    use_llm: Optional[bool] = None,
) -> Dict[str, Any]:
    """Process an incoming WhatsApp reply from one of the contacted substitutes."""
    store = data_store.get_default_store()
    thread = store.get_outreach_thread(thread_id)
    if thread is None:
        raise ValueError(f"שרשור שיחה '{thread_id}' לא נמצא במערכת.")

    clean_reply = (reply_text or "").strip()
    if not clean_reply:
        raise ValueError("יש להזין תוכן הודעה מהסייעת.")

    llm_enabled = _should_use_llm(use_llm)
    candidate_name = thread["candidate_name"]
    first_name = candidate_name.split()[0]
    garden_name = thread["garden_name"]
    shift_date = thread["shift_date"]
    shift_hours = thread.get("shift_hours", "")
    shift_start, shift_end = _parse_shift_hours(shift_hours)

    # Detect multi-turn negotiation stage BEFORE appending the new candidate message
    stage = _detect_negotiation_stage(thread)
    prev_arrival_time = thread.get("arrival_time")

    ctx = _build_dialogue_context(
        candidate_name=candidate_name,
        garden_name=garden_name,
        shift_date=shift_date,
        shift_hours=shift_hours,
        candidate_phone=thread.get("candidate_phone", ""),
        messages=thread.get("messages", []),
    )

    # Record the candidate's incoming message
    store.append_outreach_message(thread_id=thread_id, sender="candidate", text=clean_reply)

    # Guard against race condition if the shift was already filled by another candidate
    current_shift = store.get_shift(garden_name, shift_date)
    if thread["status"] in ("CLOSED_FILLED", "CONFIRMED_ASSIGNED") or (
        current_shift is not None and current_shift.get("status") == "ASSIGNED"
    ):
        already_msg = (
            f"היי {first_name}, המשמרת ב{garden_name} בתאריך {shift_date} כבר נסגרה ואוישה. "
            f"תודה רבה ונעדכן בהזדמנות הבאה!"
        )
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=already_msg,
            new_status="CLOSED_FILLED",
        )
        return {
            "action": "ALREADY_FILLED",
            "thread": updated_thread,
            "bot_reply": already_msg,
        }

    # --- STEP 1: Language Understanding (LLM or Deterministic Fallback) ---
    if llm_enabled:
        try:
            constraints = classify_substitute_reply(
                ctx,
                clean_reply,
                stub_mode=False,
                use_special_classifier=True,
            )
        except DialogueServiceError:
            constraints = _fallback_classify_reply(clean_reply, shift_start, shift_end)
    else:
        constraints = _fallback_classify_reply(clean_reply, shift_start, shift_end)

    # --- STEP 2: Deterministic Policy & Time-Constraint Gate ---
    signals = _extract_time_signals(clean_reply, shift_start, shift_end)
    max_late = int(POLICY_CONFIG.get("max_auto_late_minutes", 0))
    max_early = int(POLICY_CONFIG.get("max_auto_early_leave_minutes", 0))
    ask_first = bool(POLICY_CONFIG.get("ask_before_escalating_partial", True))

    # Merge arrival time extracted by LLM and deterministic extractor (prefer explicit text signal)
    effective_arrival = signals["arrival_time"] or constraints.arrival_time
    effective_delay = signals["delay_minutes"]
    if effective_arrival and shift_start and effective_delay == 0:
        a_m = _hhmm_to_minutes(effective_arrival)
        s_m = _hhmm_to_minutes(shift_start)
        if a_m is not None and s_m is not None:
            effective_delay = max(0, a_m - s_m)

    effective_departure = signals["departure_time"]
    effective_early = signals["early_leave_minutes"]

    is_late_beyond_policy = (effective_delay > max_late) or signals["unspecified_late"]
    is_early_beyond_policy = (effective_early > max_early) or signals["unspecified_early_leave"]
    is_partial = is_late_beyond_policy or is_early_beyond_policy

    # --- MULTI-TURN HANDLER: Follow-up after we asked if she can cover the full shift ---
    if stage == "AWAITING_FULL_SHIFT_CONFIRM":
        if _is_full_shift_decline(clean_reply):
            decline_reply = f"תודה שעדכנת אותנו {first_name}! 🙏 נמשיך מול המועמדות הבאות, יום טוב."
            updated_thread = store.append_outreach_message(
                thread_id=thread_id,
                sender="bot",
                text=decline_reply,
                new_status="DECLINED",
                extracted_constraints=_constraints_payload(
                    ExtractedConstraints("DECLINED", None, "ויתרה לאחר בירור זמנים", 0.98)
                ),
            )
            return {
                "action": "DECLINED",
                "thread": updated_thread,
                "bot_reply": decline_reply,
            }

        # She agreed to arrive on time / cover the full shift!
        if not is_partial and not signals["has_caveat"] and _is_on_time_agreement(clean_reply):
            constraints = ExtractedConstraints(
                willingness="CONFIRMED",
                arrival_time=None,
                notes="אישרה הגעה בזמן לאחר בירור",
                confidence=0.98,
            )
            effective_arrival = None
            effective_delay = 0
        else:
            # She insisted she can only come late / leave early -> Escalate as PARTIAL_OFFER
            final_arrival = effective_arrival or prev_arrival_time
            final_delay = effective_delay
            if final_arrival and shift_start and final_delay == 0:
                a_m = _hhmm_to_minutes(final_arrival)
                s_m = _hhmm_to_minutes(shift_start)
                if a_m is not None and s_m is not None:
                    final_delay = max(0, a_m - s_m)
            return _escalate_partial_offer(
                store=store,
                thread_id=thread_id,
                candidate_name=candidate_name,
                first_name=first_name,
                garden_name=garden_name,
                shift_date=shift_date,
                shift_hours=shift_hours,
                arrival_time=final_arrival,
                delay_minutes=final_delay,
                departure_time=effective_departure,
                early_leave_minutes=effective_early,
                raw_reply=clean_reply,
                constraints=constraints,
            )

    # --- MULTI-TURN HANDLER: Follow-up after we asked what time she can arrive ---
    if stage == "AWAITING_TIME_CLARIFICATION":
        if _is_full_shift_decline(clean_reply):
            decline_reply = f"תודה שעדכנת אותנו {first_name}! 🙏 נמשיך מול המועמדות הבאות, יום טוב."
            updated_thread = store.append_outreach_message(
                thread_id=thread_id,
                sender="bot",
                text=decline_reply,
                new_status="DECLINED",
                extracted_constraints=_constraints_payload(
                    ExtractedConstraints("DECLINED", None, "סירוב לאחר בירור שעה", 0.97)
                ),
            )
            return {
                "action": "DECLINED",
                "thread": updated_thread,
                "bot_reply": decline_reply,
            }
        if not is_partial and not signals["has_caveat"] and _is_on_time_agreement(clean_reply):
            constraints = ExtractedConstraints(
                willingness="CONFIRMED",
                arrival_time=None,
                notes="אישרה הגעה בזמן",
                confidence=0.98,
            )
            effective_arrival = None
            effective_delay = 0
        elif effective_arrival and is_late_beyond_policy:
            return _escalate_partial_offer(
                store=store,
                thread_id=thread_id,
                candidate_name=candidate_name,
                first_name=first_name,
                garden_name=garden_name,
                shift_date=shift_date,
                shift_hours=shift_hours,
                arrival_time=effective_arrival,
                delay_minutes=effective_delay,
                departure_time=effective_departure,
                early_leave_minutes=effective_early,
                raw_reply=clean_reply,
                constraints=constraints,
            )

    # --- PARTIAL AVAILABILITY POLICY GATE (Late arrival / Early leave) ---
    if is_partial:
        # Case A: Mentioned lateness or early leave WITHOUT specifying an exact hour
        if signals["unspecified_late"] and not effective_arrival:
            start_lbl = shift_start or "תחילת המשמרת"
            ask_time_reply = (
                f"תודה {first_name}! המשמרת ב{garden_name} מתחילה ב-{start_lbl}. "
                f"{_CLARIFY_TIME_MARKER}? אם תצליחי בכל זאת להגיע בזמן נוכל לשבץ אותך מיד, "
                f"ובינתיים הפנייה נשארת פתוחה לסייעות נוספות."
            )
            partial_c = ExtractedConstraints(
                willingness="PENDING",
                arrival_time=None,
                notes="ציינה איחור ללא שעה — ממתין להבהרה",
                confidence=0.95,
            )
            updated_thread = store.append_outreach_message(
                thread_id=thread_id,
                sender="bot",
                text=ask_time_reply,
                new_status="PENDING",
                extracted_constraints=_constraints_payload(partial_c),
            )
            return {
                "action": "CLARIFY_ARRIVAL_TIME",
                "thread": updated_thread,
                "bot_reply": ask_time_reply,
            }

        # Case B: Specific late time or early departure beyond threshold
        if ask_first and stage == "NORMAL":
            if is_late_beyond_policy and effective_arrival:
                start_lbl = shift_start or "תחילת המשמרת"
                delay_text = f"איחור של {effective_delay} דקות" if effective_delay > 0 else "איחור"
                neg_reply = (
                    f"תודה {first_name}! המשמרת ב{garden_name} היא בשעות {shift_hours}, "
                    f"כך שהגעה ב-{effective_arrival} כוללת {delay_text}.\n"
                    f"{_NEGOTIATE_ON_TIME_MARKER} ב-{start_lbl}? "
                    f"אם לא, כתבי לי ואעביר את ההצעה שלך לאישור הרכזת (ובינתיים נמשיך לבדוק זמינות מלאה)."
                )
            else:
                end_lbl = shift_end or "סיום המשמרת"
                dep_part = f"יציאה ב-{effective_departure}" if effective_departure else "יציאה מוקדמת"
                neg_reply = (
                    f"תודה {first_name}! המשמרת ב{garden_name} היא בשעות {shift_hours}, "
                    f"ואנחנו מחפשים קודם כל כיסוי מלא עד {end_lbl} (ללא {dep_part}).\n"
                    f"{_NEGOTIATE_FULL_END_MARKER} {end_lbl}? "
                    f"אם לא, עדכני אותי ואעביר את ההצעה שלך לאישור הרכזת."
                )

            neg_c = ExtractedConstraints(
                willingness="CONDITIONAL",
                arrival_time=effective_arrival,
                notes=f"בירור הקדמה/כיסוי מלא (הוצע: {effective_arrival or effective_departure or 'חלקי'})",
                confidence=0.96,
            )
            updated_thread = store.append_outreach_message(
                thread_id=thread_id,
                sender="bot",
                text=neg_reply,
                new_status="PENDING",
                extracted_constraints=_constraints_payload(neg_c, delay_minutes=effective_delay),
            )
            return {
                "action": "NEGOTIATE_FULL_SHIFT",
                "thread": updated_thread,
                "bot_reply": neg_reply,
            }

        # Policy configured to escalate immediately (or repeat partial offer)
        return _escalate_partial_offer(
            store=store,
            thread_id=thread_id,
            candidate_name=candidate_name,
            first_name=first_name,
            garden_name=garden_name,
            shift_date=shift_date,
            shift_hours=shift_hours,
            arrival_time=effective_arrival,
            delay_minutes=effective_delay,
            departure_time=effective_departure,
            early_leave_minutes=effective_early,
            raw_reply=clean_reply,
            constraints=constraints,
        )

    # --- GENERAL SAFETY GATE AGAINST FALSE CONFIRMATIONS ---
    if constraints.willingness == "CONDITIONAL" and not effective_arrival:
        constraints.willingness = "PENDING"
    elif constraints.willingness == "CONDITIONAL" and effective_arrival and effective_delay <= max_late:
        # Mentioned a time that is ON TIME or EARLY (e.g. "כן, אגיע ב-07:30")
        if "?" not in clean_reply and not signals["has_caveat"]:
            constraints.willingness = "CONFIRMED"
            constraints.arrival_time = effective_arrival
        else:
            constraints.willingness = "PENDING"
    elif constraints.willingness == "CONFIRMED":
        if (
            signals["has_caveat"]
            or "?" in clean_reply
            or (
                stage == "NORMAL"
                and not is_unambiguous_confirmation(clean_reply)
                and not (effective_arrival and effective_delay <= max_late)
            )
        ):
            constraints.willingness = "PENDING"

    ext_payload = _constraints_payload(constraints, delay_minutes=effective_delay)

    # Safety gate: low classification confidence escalates to coordinator instead of auto-assigning
    min_conf = float(POLICY_CONFIG.get("min_confidence", 0.85))
    if constraints.confidence is not None and constraints.confidence < min_conf:
        esc_summary = escalate_question_to_coordinator(
            candidate_name=candidate_name,
            garden_name=garden_name,
            shift_date=shift_date,
            question=f"רמת ביטחון נמוכה בסיווג תשובה ({constraints.confidence:.2f}): {clean_reply}",
        )
        esc_reply = (
            f"תודה {first_name}, העברתי את הודעתך לבדיקה מהירה של רכזת השיבוץ "
            f"({esc_summary.splitlines()[0]}) ונחזור אלייך בהקדם!"
        )
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=esc_reply,
            new_status="ESCALATED",
            extracted_constraints=ext_payload,
        )
        return {
            "action": "ESCALATED",
            "thread": updated_thread,
            "bot_reply": esc_reply,
        }

    intent = constraints.willingness
    arrival_time = constraints.arrival_time

    # 1. Candidate declines
    if intent == "DECLINED":
        decline_reply = f"תודה שעדכנת אותנו {first_name}! 🙏 נמשיך מול המועמדות הבאות, יום טוב."
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=decline_reply,
            new_status="DECLINED",
            extracted_constraints=ext_payload,
        )
        return {
            "action": "DECLINED",
            "thread": updated_thread,
            "bot_reply": decline_reply,
        }

    # 2. Positive full-shift confirmation (on-time or within policy threshold)
    if intent in ("CONFIRMED", "CONDITIONAL"):
        eligibility = check_shift_eligibility(
            candidate_name=candidate_name,
            garden_name=garden_name,
            shift_date=shift_date,
            arrival_time=arrival_time,
        )
        delay_minutes = int(eligibility.get("delay_minutes") or effective_delay or 0)
        ext_payload = _constraints_payload(constraints, delay_minutes=delay_minutes)

        if not eligibility["eligible"]:
            if eligibility.get("requires_coordinator_approval"):
                return _escalate_partial_offer(
                    store=store,
                    thread_id=thread_id,
                    candidate_name=candidate_name,
                    first_name=first_name,
                    garden_name=garden_name,
                    shift_date=shift_date,
                    shift_hours=shift_hours,
                    arrival_time=arrival_time,
                    delay_minutes=delay_minutes,
                    departure_time=effective_departure,
                    early_leave_minutes=effective_early,
                    raw_reply=clean_reply,
                    constraints=constraints,
                )

            reject_reply = f"לצערנו לא ניתן לשבץ: {eligibility['reason']}."
            updated_thread = store.append_outreach_message(
                thread_id=thread_id,
                sender="bot",
                text=reject_reply,
                new_status="DECLINED",
                extracted_constraints=ext_payload,
            )
            return {
                "action": "INELIGIBLE",
                "thread": updated_thread,
                "bot_reply": reject_reply,
            }

        return _complete_assignment(
            store=store,
            thread=thread,
            arrival_time=arrival_time,
            ext_payload=ext_payload,
            coordinator_approved=False,
        )

    # 3. Pending: operational question vs hesitation/unclear response
    if _is_question_or_inquiry(clean_reply):
        if llm_enabled:
            esc_before = len(store.list_escalations())
            try:
                ai_reply = generate_tool_aware_reply(ctx, clean_reply, stub_mode=False)
                if ai_reply and ai_reply.strip():
                    was_escalated = len(store.list_escalations()) > esc_before
                    status = "ESCALATED" if was_escalated else "QUESTION_ANSWERED"
                    updated_thread = store.append_outreach_message(
                        thread_id=thread_id,
                        sender="bot",
                        text=ai_reply,
                        new_status=status,
                        extracted_constraints=ext_payload,
                    )
                    return {
                        "action": status,
                        "thread": updated_thread,
                        "bot_reply": ai_reply,
                    }
            except Exception:
                pass

        q_reply, new_status, action = _handle_question_deterministically(
            candidate_name=candidate_name,
            first_name=first_name,
            garden_name=garden_name,
            shift_date=shift_date,
            clean_reply=clean_reply,
        )
        updated_thread = store.append_outreach_message(
            thread_id=thread_id,
            sender="bot",
            text=q_reply,
            new_status=new_status,
            extracted_constraints=ext_payload,
        )
        return {
            "action": action,
            "thread": updated_thread,
            "bot_reply": q_reply,
        }

    pending_reply = (
        f"הבנתי {first_name} 👍 קחי בחשבון שההצעה נשלחה ל-3 סייעות במקביל והראשונה שתאשר הגעה מלאה בזמן תשובץ. "
        f"אם תוכלי להגיע בזמן ({shift_hours}), כתבי לי 'כן אני מאשרת'."
    )
    if llm_enabled:
        try:
            pending_reply = reply_to_substitute_question(ctx, clean_reply, stub_mode=False)
        except DialogueServiceError:
            pass

    updated_thread = store.append_outreach_message(
        thread_id=thread_id,
        sender="bot",
        text=pending_reply,
        new_status="PENDING",
        extracted_constraints=ext_payload,
    )
    return {
        "action": "PENDING",
        "thread": updated_thread,
        "bot_reply": pending_reply,
    }


__all__ = [
    "POLICY_CONFIG",
    "TOP_K_OUTREACH",
    "approve_partial_offer_by_coordinator",
    "compose_initial_outreach_message",
    "dispatch_absence_pipeline",
    "process_candidate_whatsapp_reply",
    "reject_partial_offer_by_coordinator",
]
```

## source/ranking_engine.py

```python
"""Heuristic Ranking and Dynamic Re-sorting Engine Module.

This module encapsulates the business rules and mathematical heuristics for scoring
and sorting candidate substitutes based on distance, experience, and operational constraints.

Scenario 1 Role:
    Evaluates candidate distance and experience, producing an initial sorted list
    of top matches (e.g., Sarah: 92, Leah: 65).
MVP Context:
    Fulfills feature 3 ("Initial availability filtering and heuristic ranking") and
    feature 5 ("Re-sorting heuristically based on dialogue-extracted constraints").
"""

from typing import Dict, List, Optional

try:
    from source.models import (
        AbsenceRequest,
        CandidateConstraint,
        CandidateMatch,
        RankedCandidate,
        ScoringWeights,
    )
except ImportError:
    from .models import (
        AbsenceRequest,
        CandidateConstraint,
        CandidateMatch,
        RankedCandidate,
        ScoringWeights,
    )


class HeuristicRankingEngine:
    """Computes heuristic suitability scores and orders candidates for placement."""

    def __init__(self, weights: Optional[ScoringWeights] = None) -> None:
        """Initialize the ranking engine with customizable scoring weights.

        Args:
            weights: ScoringWeights instance defining coefficients for experience,
                distance penalty, and delay penalty. If None, default weights from setup_db.py
                (experience * 10 - distance * 2) are used.
        """
        self.weights = weights or ScoringWeights()

    @staticmethod
    def _count_matching_certifications(
        candidate: CandidateMatch, requirements: Optional[List[str]]
    ) -> int:
        """Count how many required certifications match the candidate's certifications."""
        if not requirements:
            return 0
        cand_certs = {
            c.strip() for c in (candidate.certifications or []) if c and c.strip()
        }
        return sum(1 for req in requirements if req and req.strip() in cand_certs)

    def calculate_score(
        self,
        candidate: CandidateMatch,
        constraint: Optional[CandidateConstraint] = None,
        requirements: Optional[List[str]] = None,
    ) -> float:
        """Calculate the numerical heuristic score for a single candidate.

        Combines positive contributions from experience and certification matches
        with penalties for commute distance and any operational delays extracted
        during dialogue.

        Formula:
            Score = (experience * W_exp) - (distance_km * W_dist)
                    - (delay_min * W_delay) + (matched_certs * W_cert)

        Args:
            candidate: CandidateMatch containing experience, certifications, and distance.
            constraint: Optional CandidateConstraint extracted from WhatsApp dialogue.
            requirements: Optional list of required certifications for the absence.

        Returns:
            Computed numerical score (higher is better).
        """
        exp_points = candidate.experience_years * self.weights.experience_weight
        dist_penalty = candidate.distance_km * self.weights.distance_penalty_weight
        delay_penalty = 0.0

        if constraint and constraint.delay_minutes > 0:
            delay_penalty = constraint.delay_minutes * self.weights.delay_penalty_per_minute

        matched_certs = self._count_matching_certifications(candidate, requirements)
        cert_bonus = matched_certs * self.weights.certification_match_bonus

        raw_score = (exp_points - dist_penalty - delay_penalty + cert_bonus) + self.weights.base_score
        return round(raw_score, 2)

    def rank_candidates(
        self,
        candidates: List[CandidateMatch],
        request: AbsenceRequest,
        constraints: Optional[Dict[int, CandidateConstraint]] = None,
    ) -> List[RankedCandidate]:
        """Filter and rank candidate substitutes in descending order of suitability.

        Applies hard filters (e.g. checking requirements or hard unavailability),
        computes heuristic scores for all eligible candidates, and returns them
        sorted from highest to lowest score with rank indices assigned.

        Args:
            candidates: Unsorted list of candidates retrieved from storage.
            request: The specific AbsenceRequest containing garden and shift parameters.
            constraints: Optional mapping of substitute_id to CandidateConstraint
                used when performing dynamic re-sorting after dialogue confirmation.

        Returns:
            Sorted list of RankedCandidate objects with assigned rank numbers (1 = top match).
        """
        scored_candidates = []
        constraints_map = constraints or {}

        for candidate in candidates:
            # Check if candidate has reported hard unavailability in dialogue
            cand_constraint = constraints_map.get(candidate.substitute_id)
            if cand_constraint and not cand_constraint.is_available:
                continue

            score = self.calculate_score(
                candidate, cand_constraint, requirements=request.requirements
            )
            matched_certs = self._count_matching_certifications(
                candidate, request.requirements
            )
            breakdown = {
                "experience_points": candidate.experience_years * self.weights.experience_weight,
                "distance_penalty": candidate.distance_km * self.weights.distance_penalty_weight,
                "delay_penalty": (
                    cand_constraint.delay_minutes * self.weights.delay_penalty_per_minute
                    if cand_constraint and cand_constraint.delay_minutes > 0
                    else 0.0
                ),
                "certification_bonus": matched_certs * self.weights.certification_match_bonus,
            }
            scored_candidates.append((candidate, score, breakdown))

        # Sort descending by score; tie-breaker: closer distance, then higher experience
        scored_candidates.sort(
            key=lambda item: (item[1], -item[0].distance_km, item[0].experience_years),
            reverse=True,
        )

        ranked = []
        for rank_idx, (candidate, score, breakdown) in enumerate(scored_candidates, start=1):
            ranked.append(
                RankedCandidate(
                    candidate=candidate,
                    score=score,
                    rank=rank_idx,
                    breakdown=breakdown,
                )
            )

        return ranked
```

## source/special_classifier.py

```python
"""Special-purpose Hugging Face NLI pre-classifier for fast reply routing.

Provides an optional, zero-prompt fast path using a lightweight multilingual
NLI model (via ``huggingface_hub.InferenceClient``) to classify unambiguous
Hebrew confirmations and declines without invoking the general-purpose LLM.
Includes a deterministic hybrid safety guard so replies containing times,
digits, or conditional markers always route to the general-purpose LLM.
"""

import os
import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None  # type: ignore

try:
    from huggingface_hub import InferenceClient
except ImportError:  # pragma: no cover
    InferenceClient = None  # type: ignore

try:
    from source.models import ExtractedConstraints
except (ImportError, ModuleNotFoundError):  # pragma: no cover
    from models import ExtractedConstraints  # type: ignore


if load_dotenv is not None:
    load_dotenv()

DEFAULT_HF_CLASSIFIER_MODEL = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
CANDIDATE_LABELS: List[str] = [
    "confirmed availability",
    "declined availability",
]
_CONDITIONAL_HEBREW_MARKERS: Tuple[str, ...] = (
    "אבל",
    "רק",
    "אולי",
    "באיחור",
    "מוקדם",
)
_TIME_OR_DIGIT_PATTERN = re.compile(r"[:0-9]")


def _has_hybrid_safety_trigger(reply_text: str) -> bool:
    """Return True unless reply contains an explicit arrival/decline stem without questions or conditions."""
    if "?" in reply_text or _TIME_OR_DIGIT_PATTERN.search(reply_text):
        return True
    if any(marker in reply_text for marker in _CONDITIONAL_HEBREW_MARKERS):
        return True
    explicit_stems = ("מאשר", "מגיע", "אגיע", "יכול", "אוכל", "פנוי", "בטח", "בשמחה", "מסרב", "תפוס", "חולה", "לצערי לא")
    return not any(stem in reply_text for stem in explicit_stems)


def _extract_top_label_and_score(raw_result: Any) -> Optional[Tuple[str, float]]:
    """Normalize InferenceClient zero_shot_classification output into (label, score)."""
    if raw_result is None:
        return None

    pairs: List[Tuple[str, float]] = []

    # Shape 1: object with .labels and .scores
    labels_attr = getattr(raw_result, "labels", None)
    scores_attr = getattr(raw_result, "scores", None)
    if labels_attr is not None and scores_attr is not None:
        for lbl, scr in zip(labels_attr, scores_attr):
            pairs.append((str(lbl), float(scr)))

    # Shape 2: dict with "labels"/"scores" or single {"label": ..., "score": ...}
    elif isinstance(raw_result, dict):
        if "labels" in raw_result and "scores" in raw_result:
            for lbl, scr in zip(raw_result["labels"], raw_result["scores"]):
                pairs.append((str(lbl), float(scr)))
        elif "label" in raw_result and "score" in raw_result:
            pairs.append((str(raw_result["label"]), float(raw_result["score"])))

    # Shape 3: sequence of elements with .label/.score or dict{"label", "score"}
    elif isinstance(raw_result, (list, tuple)):
        for item in raw_result:
            if isinstance(item, dict) and "label" in item and "score" in item:
                pairs.append((str(item["label"]), float(item["score"])))
            else:
                lbl = getattr(item, "label", None)
                scr = getattr(item, "score", None)
                if lbl is not None and scr is not None:
                    pairs.append((str(lbl), float(scr)))

    # Shape 4: single object with .label and .score
    else:
        lbl = getattr(raw_result, "label", None)
        scr = getattr(raw_result, "score", None)
        if lbl is not None and scr is not None:
            pairs.append((str(lbl), float(scr)))

    if not pairs:
        return None

    top_label, top_score = max(pairs, key=lambda pair: pair[1])
    return top_label, top_score


class SpecialPurposeReplyClassifier:
    """Optional NLI pre-classifier for unambiguous substitute WhatsApp replies."""

    def __init__(
        self,
        model: Optional[str] = None,
        confidence_threshold: float = 0.90,
        client: Optional[Any] = None,
    ) -> None:
        """Initialize the special-purpose classifier.

        Args:
            model: Optional Hugging Face model ID override. Defaults to
                ``HF_CLASSIFIER_MODEL`` or ``MoritzLaurer/mDeBERTa-v3-base-mnli-xnli``.
            confidence_threshold: Minimum score required to accept fast-path classification.
            client: Optional pre-configured inference client (useful for testing).
        """
        env_model = (os.getenv("HF_CLASSIFIER_MODEL") or "").strip()
        self.model: str = model or env_model or DEFAULT_HF_CLASSIFIER_MODEL
        self.confidence_threshold: float = confidence_threshold

        if client is not None:
            self.client: Optional[Any] = client
        else:
            hf_token = (os.getenv("HF_TOKEN") or "").strip()
            if hf_token and InferenceClient is not None:
                try:
                    self.client = InferenceClient(token=hf_token)
                except Exception:
                    self.client = None
            else:
                self.client = None

    def try_fast_classify(self, reply_text: str) -> Optional[ExtractedConstraints]:
        """Attempt fast NLI classification for unambiguous confirmations or declines.

        Returns ``None`` when disabled, when the hybrid safety guard triggers on
        times/digits/conditional markers, when confidence is below threshold, or on
        any inference/API error so callers fall back cleanly to the general LLM.
        """
        if self.client is None or not isinstance(reply_text, str):
            return None

        cleaned = reply_text.strip()
        if not cleaned:
            return None

        if _has_hybrid_safety_trigger(cleaned):
            return None

        try:
            raw_result = self.client.zero_shot_classification(
                cleaned,
                candidate_labels=list(CANDIDATE_LABELS),
                model=self.model,
            )
            top = _extract_top_label_and_score(raw_result)
        except Exception:
            return None

        if top is None:
            return None

        top_label, top_score = top
        if top_score < self.confidence_threshold:
            return None

        label_map: Dict[str, str] = {
            "confirmed availability": "CONFIRMED",
            "declined availability": "DECLINED",
        }
        willingness = label_map.get(top_label.strip().lower())
        if willingness is None:
            return None

        return ExtractedConstraints(
            willingness=willingness,
            arrival_time=None,
            notes="סווג אוטומטית (מודל ייעודי)",
            confidence=round(float(top_score), 4),
        )


__all__ = [
    "DEFAULT_HF_CLASSIFIER_MODEL",
    "SpecialPurposeReplyClassifier",
]



def is_unambiguous_confirmation(reply_text: str, awaiting_coordinator: bool = False) -> bool:
    """Return True ONLY if reply is an explicit, unambiguous commitment with zero doubt/negation/questions."""
    clean = (reply_text or "").strip()
    if not clean or "?" in clean:
        return False
    if re.search(r"(?:^|[^\d:])([01]?\d|2[0-3]):([0-5]\d)(?!\d)", clean):
        return False

    # Block negation (allowing "אין בעיה")
    if re.search(r"(?:^|[\s,!\.\-\u05d5])\u05dc\u05d0(?:$|[\s,!\.\-])", clean):
        return False
    without_no_problem = clean.replace("\u05d0\u05d9\u05df \u05d1\u05e2\u05d9\u05d4", "")
    if re.search(r"(?:^|[\s,!\.\-\u05d5])\u05d0\u05d9\u05df(?:$|[\s,!\.\-])", without_no_problem):
        return False

    # Block any uncertainty, condition, hesitation, or inquiry markers
    doubt_markers = (
        "\u05d0\u05d5\u05dc\u05d9", "\u05d0\u05d1\u05d3\u05d5\u05e7", "\u05dc\u05d1\u05d3\u05d5\u05e7",
        "\u05ea\u05dc\u05d5\u05d9", "\u05e0\u05e8\u05d0\u05d4 \u05dc\u05d9", "\u05d0\u05e0\u05e1\u05d4",
        "\u05de\u05e0\u05e1\u05d4", "\u05de\u05e7\u05d5\u05d5\u05d4", "\u05d7\u05d5\u05e9\u05d1\u05ea",
        "\u05d7\u05d5\u05e9\u05d1", "\u05d0\u05d1\u05dc", "\u05e8\u05e7 \u05d0\u05dd",
        "\u05d1\u05ea\u05e0\u05d0\u05d9", "\u05dc\u05d3\u05e2\u05ea", "\u05dc\u05e9\u05d0\u05d5\u05dc",
        "\u05dc\u05d1\u05e8\u05e8", "\u05d4\u05d0\u05dd", "\u05de\u05ea\u05d9",
        "\u05d0\u05d9\u05e4\u05d4", "\u05db\u05de\u05d4", "\u05dc\u05de\u05d4",
        "\u05d0\u05d9\u05da", "\u05d0\u05e4\u05e9\u05e8", "\u05d9\u05db\u05d5\u05dc \u05dc\u05d4\u05d9\u05d5\u05ea",
        "\u05db\u05e8\u05d2\u05e2", "\u05e2\u05d3\u05d9\u05d9\u05df", "\u05d1\u05d4\u05de\u05e9\u05da",
        "\u05d0\u05e2\u05d3\u05db\u05df", "\u05d0\u05dd", "\u05d1\u05d8\u05d5\u05d7",
        "\u05d9\u05d5\u05d3\u05e2",
    )
    if any(marker in clean for marker in doubt_markers):
        return False

    # Explicit commitment verbs (including standalone "יכולה" / "יכול" when zero doubt/negation exists)
    explicit_commitment = re.search(
        r"(?:^|[\s,!\.\-])(?:\u05d0\u05e0\u05d9\s+)?\u05e9?(\u05de\u05d2\u05d9\u05e2\u05d4|\u05de\u05d2\u05d9\u05e2|\u05d0\u05d2\u05d9\u05e2|\u05de\u05d0\u05e9\u05e8\u05ea|\u05de\u05d0\u05e9\u05e8|\u05d0\u05d1\u05d5\u05d0|\u05e4\u05e0\u05d5\u05d9\u05d4|\u05e4\u05e0\u05d5\u05d9|\u05de\u05d5\u05db\u05e0\u05d4|\u05de\u05d5\u05db\u05df|\u05de\u05e1\u05db\u05d9\u05de\u05d4|\u05de\u05e1\u05db\u05d9\u05dd|\u05dc\u05d5\u05e7\u05d7\u05ea|\u05dc\u05d5\u05e7\u05d7|\u05d9\u05db\u05d5\u05dc\u05d4|\u05d9\u05db\u05d5\u05dc)(?:$|[\s,!\.\-])",
        clean,
    )
    if explicit_commitment:
        return True

    if awaiting_coordinator:
        return False

    # Short standalone affirmative replies ("כן", "בטח", "בוודאי", "בשמחה", "סגור", "מתאים", etc.)
    standalone_yes = re.match(
        r"^(\u05db\u05df|\u05d1\u05d8\u05d7|\u05d1\u05d5\u05d5\u05d3\u05d0\u05d9|\u05d1\u05e9\u05de\u05d7\u05d4|\u05e1\u05d2\u05d5\u05e8|\u05de\u05ea\u05d0\u05d9\u05dd|\u05d1\u05e8\u05d5\u05e8|\u05d1\u05db\u05d9\u05e3|\u05d1\u05e1\u05d3\u05e8 \u05d2\u05de\u05d5\u05e8)(?:\s+(?:\u05d0\u05e0\u05d9\s+)?(?:\u05de\u05d2\u05d9\u05e2\u05d4|\u05de\u05d2\u05d9\u05e2|\u05d0\u05d2\u05d9\u05e2|\u05de\u05d0\u05e9\u05e8\u05ea|\u05de\u05d0\u05e9\u05e8|\u05d0\u05d1\u05d5\u05d0|\u05e4\u05e0\u05d5\u05d9\u05d4|\u05e4\u05e0\u05d5\u05d9|\u05d1\u05e9\u05de\u05d7\u05d4|\u05d1\u05d8\u05d7|\u05d1\u05d5\u05d5\u05d3\u05d0\u05d9|\u05e1\u05d2\u05d5\u05e8|\u05de\u05ea\u05d0\u05d9\u05dd|\u05ea\u05d5\u05d3\u05d4|\u05e8\u05d1\u05d4))?[!\.\s]*$",
        clean,
    )
    return bool(standalone_yes)
```

## source/substitute_dialogue.py

```python
"""Black-box domain facade for substitute scheduling dialogue operations.

Provides a clean, domain-centric API for drafting shift invitations, answering
substitute follow-up questions, and classifying substitute replies into
structured scheduling constraints. All LLM implementation details (such as
``DialogueAgent``, prompt templates, few-shot examples, model names, ``openai``
clients, and token tracking) are encapsulated behind this boundary, and all
provider or transport failures are translated into domain exceptions.
"""

import os as _os

try:
    from source import data_store as _data_store
    from source import dialogue_agent as _dialogue_agent
    from source import special_classifier as _special_classifier
    from source.exceptions import (
        DialogueAuthenticationError,
        DialogueConnectionError,
        DialogueRateLimitError,
        DialogueResponseError,
        DialogueServiceError,
        translate_provider_error as _translate_provider_error,
    )
    from source.models import (
        CandidateMatch as _CandidateMatch,
        DialogueContext,
        ExtractedConstraints,
    )
except (ImportError, ModuleNotFoundError):  # pragma: no cover
    import data_store as _data_store  # type: ignore
    import dialogue_agent as _dialogue_agent  # type: ignore
    import special_classifier as _special_classifier  # type: ignore
    from exceptions import (  # type: ignore
        DialogueAuthenticationError,
        DialogueConnectionError,
        DialogueRateLimitError,
        DialogueResponseError,
        DialogueServiceError,
        translate_provider_error as _translate_provider_error,
    )
    from models import (  # type: ignore
        CandidateMatch as _CandidateMatch,
        DialogueContext,
        ExtractedConstraints,
    )


def _context_to_candidate_match(shift: DialogueContext) -> _CandidateMatch:
    """Adapt a DialogueContext into a CandidateMatch for opening outreach."""
    full_name = (shift.candidate_name or "").strip()
    parts = full_name.split(None, 1)
    first_name = parts[0] if parts else ""
    last_name = parts[1] if len(parts) > 1 else ""

    stored = None
    try:
        stored = _data_store.get_default_store().get_substitute(full_name)
    except Exception:
        stored = None

    if stored:
        return _CandidateMatch(
            substitute_id=int(stored.get("substitute_id", 0)),
            first_name=stored.get("first_name", first_name),
            last_name=stored.get("last_name", last_name),
            city=stored.get("city", ""),
            neighborhood=stored.get("neighborhood", ""),
            experience_years=int(stored.get("experience_years", 0)),
            certifications=list(stored.get("certifications", [])),
            distance_km=0.0,
            phone_number=shift.candidate_phone or stored.get("phone_number", ""),
        )

    return _CandidateMatch(
        substitute_id=0,
        first_name=first_name,
        last_name=last_name,
        city="",
        neighborhood="",
        experience_years=0,
        certifications=[],
        distance_km=0.0,
        phone_number=shift.candidate_phone or "",
    )


def draft_shift_invitation(
    shift: DialogueContext,
    *,
    stub_mode: bool = False,
) -> str:
    """Draft a Hebrew WhatsApp shift invitation message for a substitute."""
    try:
        agent = _dialogue_agent.DialogueAgent(stub_mode=stub_mode)
        candidate = _context_to_candidate_match(shift)
        message = agent.create_opening_message(
            candidate=candidate,
            garden_name=shift.garden_name,
            shift_date=shift.shift_date,
            shift_hours=shift.shift_hours,
        )
        if not isinstance(message, str) or not message.strip():
            raise DialogueResponseError(
                "התקבלה הודעת הזמנה ריקה משירות הבינה המלאכותית."
            )
        return message
    except Exception as exc:
        translated = _translate_provider_error(exc)
        if translated is exc:
            raise
        raise translated from exc


def reply_to_substitute_question(
    shift: DialogueContext,
    message_text: str,
    *,
    stub_mode: bool = False,
) -> str:
    """Generate a grounded Hebrew reply to a substitute's follow-up question."""
    try:
        agent = _dialogue_agent.DialogueAgent(stub_mode=stub_mode)
        reply = agent.continue_conversation(
            context=shift,
            candidate_message=message_text,
        )
        if not isinstance(reply, str) or not reply.strip():
            raise DialogueResponseError(
                "התקבלה תשובה ריקה משירות הבינה המלאכותית."
            )
        return reply
    except Exception as exc:
        translated = _translate_provider_error(exc)
        if translated is exc:
            raise
        raise translated from exc


def classify_substitute_reply(
    shift: DialogueContext,
    reply_text: str,
    *,
    stub_mode: bool = False,
    use_special_classifier: bool = False,
) -> ExtractedConstraints:
    """Classify a substitute's reply and extract scheduling constraints."""
    try:
        env_enabled = _os.getenv("USE_HF_PRECLASSIFIER", "").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        if (use_special_classifier or env_enabled) and not stub_mode:
            fast_result = _special_classifier.SpecialPurposeReplyClassifier().try_fast_classify(
                reply_text
            )
            if isinstance(fast_result, ExtractedConstraints):
                return fast_result

        agent = _dialogue_agent.DialogueAgent(stub_mode=stub_mode)
        constraints = agent.process_reply(
            context=shift,
            candidate_reply=reply_text,
        )
        if constraints is None:
            raise DialogueResponseError(
                "התקבלה תוצאה ריקה בעת סיווג תשובת הסייעת."
            )
        return constraints
    except Exception as exc:
        translated = _translate_provider_error(exc)
        if translated is exc:
            raise
        raise translated from exc


__all__ = [
    "DialogueContext",
    "ExtractedConstraints",
    "DialogueServiceError",
    "DialogueConnectionError",
    "DialogueAuthenticationError",
    "DialogueRateLimitError",
    "DialogueResponseError",
    "draft_shift_invitation",
    "reply_to_substitute_question",
    "classify_substitute_reply",
]
```

## source/tools.py

```python
"""Deterministic application-layer tools and OpenAI tool-calling schemas (Module 4).

Provides pure Python read and action functions backed by ``source.data_store``
with full Python 3.8-compatible type hints, OpenAI-compatible strict JSON
schemas (``TOOL_SCHEMAS``), dictionary dispatch (``NAME_TO_FUNC``), and safe
tool execution (``execute_tool_call``).
"""

import datetime
import json
import re
from typing import Any, Callable, Dict, List, Optional

try:
    from source import data_store
    from source.database import DatabaseGateway
    from source.models import AbsenceRequest, CandidateConstraint, CandidateMatch
    from source.ranking_engine import HeuristicRankingEngine
except (ImportError, ModuleNotFoundError):  # pragma: no cover
    import data_store  # type: ignore
    from database import DatabaseGateway  # type: ignore
    from models import AbsenceRequest, CandidateConstraint, CandidateMatch  # type: ignore
    from ranking_engine import HeuristicRankingEngine  # type: ignore


_TIME_PATTERN = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")

MAX_AUTO_APPROVE_DELAY_MINUTES: int = 30


def _format_rate(rate: float) -> str:
    """Format an hourly rate without unnecessary trailing decimal zeros."""
    if float(rate).is_integer():
        return str(int(rate))
    return f"{rate:.2f}".rstrip("0").rstrip(".")


def _normalize_arrival_time(arrival_time: Optional[str]) -> Optional[str]:
    """Validate and normalize an optional HH:MM arrival time string."""
    if arrival_time is None:
        return None
    cleaned = arrival_time.strip()
    if not cleaned:
        return None
    match = _TIME_PATTERN.match(cleaned)
    if not match:
        raise ValueError(
            f"פורמט שעת ההגעה '{cleaned}' אינו תקין. יש להזין שעה בפורמט HH:MM (למשל 08:30)."
        )
    hour = int(match.group(1))
    minute = int(match.group(2))
    return f"{hour:02d}:{minute:02d}"


def report_staff_absence(
    garden_name: str,
    shift_date: str,
    start_time: str,
    end_time: str,
    absent_staff_member: str = "",
    notes: str = "",
    requirements: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Open a sudden-absence call for a kindergarten coordinator (MVP Stage 2).

    Registers the absence request as OPEN awaiting Stage 3 candidate ranking.
    """
    store = data_store.get_default_store()
    record = store.create_absence_request(
        garden_name=garden_name,
        shift_date=shift_date,
        start_time=start_time,
        end_time=end_time,
        absent_staff_member=absent_staff_member,
        notes=notes,
        requirements=requirements,
    )
    domain_obj = AbsenceRequest(
        garden_name=record["garden_name"],
        date=record["date"],
        start_time=record["start_time"],
        end_time=record["end_time"],
        absence_id=record["absence_id"],
        status=record["status"],
        requirements=record["requirements"],
        absent_staff_member=record["absent_staff_member"],
        notes=record["notes"],
        created_at=record["created_at"],
    )
    return {
        "absence": record,
        "model": domain_obj,
    }


def _sync_store_availability_to_db(store: Any) -> None:
    """Ensure store.db reflects current working days and hours in LiveDataStore."""
    if not hasattr(store, "db"):
        return
    for sub in store.list_substitutes():
        sub_id = sub.get("substitute_id")
        if sub_id is None:
            continue
        store.db.update_substitute_schedule(
            substitute_id=int(sub_id),
            available_days=list(sub.get("available_days", [])),
            available_start=sub.get("available_start") or "07:30",
            available_end=sub.get("available_end") or "15:00",
        )


def _explain_exclusion_reason(
    sub: Dict[str, Any],
    canonical_garden: str,
    clean_date: str,
    day_of_week: str,
    norm_start: str,
    norm_end: str,
    assigned_on_date: Dict[str, str],
    subs_with_distance: set,
) -> str:
    """Return a clear Hebrew reason explaining why a substitute was filtered out."""
    sub_id = int(sub["substitute_id"])
    full_name = (
        sub.get("full_name")
        or f"{sub.get('first_name', '')} {sub.get('last_name', '')}".strip()
    )
    if full_name in assigned_on_date:
        return f"כבר משובצת ביום זה ב{assigned_on_date[full_name]}"

    avail_days = sub.get("available_days") or []
    if day_of_week not in avail_days:
        return f"אינה עובדת ביום {day_of_week}"

    avail_start = (sub.get("available_start") or "07:30").strip()
    avail_end = (sub.get("available_end") or "15:00").strip()
    if avail_start > norm_start or avail_end < norm_end:
        return (
            f"שעות המשמרת ({norm_start}-{norm_end}) חורגות משעות הזמינות "
            f"({avail_start}-{avail_end})"
        )

    if sub_id not in subs_with_distance:
        return f"אין נתוני מרחק עבור {canonical_garden}"

    return f"אינה זמינה בתאריך {clean_date}"


def rank_candidates_for_absence(
    garden_name: str,
    shift_date: str,
    start_time: str = "08:00",
    end_time: str = "14:00",
    requirements: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Run Stage 3 SQL availability filtering and heuristic ranking for an absence."""
    store = data_store.get_default_store()
    store.reload_if_changed()

    canonical_garden = store.resolve_garden_name(garden_name)
    if not canonical_garden or store.get_garden(canonical_garden) is None:
        raise ValueError(f"הגן '{garden_name}' לא נמצא במערכת.")

    clean_date = (shift_date or "").strip()
    try:
        parsed_date = datetime.date.fromisoformat(clean_date)
    except ValueError as exc:
        raise ValueError(
            "פורמט תאריך לא תקין. יש להזין תאריך בפורמט YYYY-MM-DD."
        ) from exc

    day_of_week = DatabaseGateway.HEBREW_WEEKDAYS[parsed_date.weekday()]

    norm_start = _normalize_arrival_time(start_time)
    norm_end = _normalize_arrival_time(end_time)
    if not norm_start or not norm_end:
        raise ValueError("יש להזין שעת התחלה ושעת סיום בפורמט HH:MM.")
    if norm_start >= norm_end:
        raise ValueError("שעת הסיום חייבת להיות מאוחרת משעת ההתחלה.")

    _sync_store_availability_to_db(store)

    assigned_on_date: Dict[str, str] = {}
    for shift in store.list_shifts():
        if (
            shift.get("shift_date") == clean_date
            and shift.get("status") == "ASSIGNED"
            and shift.get("assigned_candidate")
        ):
            assigned_on_date[str(shift["assigned_candidate"]).strip()] = str(
                shift.get("garden_name", "")
            )

    sql_candidates = store.db.get_candidates_for_garden(
        canonical_garden,
        clean_date,
        start_time=norm_start,
        end_time=norm_end,
    )
    eligible_matches = [
        cand
        for cand in sql_candidates
        if f"{cand.first_name} {cand.last_name}".strip() not in assigned_on_date
    ]
    eligible_ids = {cand.substitute_id for cand in eligible_matches}

    garden_aliases = set(
        DatabaseGateway.GARDEN_ALIASES.get(
            canonical_garden.strip().lower(), [canonical_garden]
        )
    )
    subs_with_distance = {
        int(dist["substitute_id"])
        for dist in store.list_garden_distances()
        if dist.get("garden_name") in garden_aliases
    }

    excluded_candidates: List[Dict[str, Any]] = []
    for sub in store.list_substitutes():
        sub_id = sub.get("substitute_id")
        if sub_id is None or int(sub_id) in eligible_ids:
            continue
        full_name = (
            sub.get("full_name")
            or f"{sub.get('first_name', '')} {sub.get('last_name', '')}".strip()
        )
        reason = _explain_exclusion_reason(
            sub=sub,
            canonical_garden=canonical_garden,
            clean_date=clean_date,
            day_of_week=day_of_week,
            norm_start=norm_start,
            norm_end=norm_end,
            assigned_on_date=assigned_on_date,
            subs_with_distance=subs_with_distance,
        )
        excluded_candidates.append(
            {"candidate_name": full_name, "reason": reason}
        )

    req_list = [r.strip() for r in (requirements or []) if r and r.strip()]
    absence_req = AbsenceRequest(
        garden_name=canonical_garden,
        date=clean_date,
        start_time=norm_start,
        end_time=norm_end,
        requirements=req_list,
    )
    ranked_objs = HeuristicRankingEngine().rank_candidates(
        eligible_matches, absence_req
    )

    ranked_candidates: List[Dict[str, Any]] = []
    for ranked in ranked_objs:
        cand = ranked.candidate
        full_name = f"{cand.first_name} {cand.last_name}".strip()
        exp_score = round(float(ranked.breakdown.get("experience_points", 0.0)), 2)
        dist_pen = round(float(ranked.breakdown.get("distance_penalty", 0.0)), 2)
        cert_bonus = round(float(ranked.breakdown.get("certification_bonus", 0.0)), 2)
        ranked_candidates.append(
            {
                "rank": ranked.rank,
                "substitute_id": cand.substitute_id,
                "full_name": full_name,
                "phone_number": cand.phone_number,
                "neighborhood": cand.neighborhood,
                "distance_km": round(float(cand.distance_km), 2),
                "experience_years": cand.experience_years,
                "certifications": list(cand.certifications),
                "score": round(float(ranked.score), 2),
                "breakdown": {
                    "experience_score": exp_score,
                    "distance_penalty": -dist_pen if dist_pen > 0 else 0.0,
                    "certification_bonus": cert_bonus,
                },
            }
        )

    return {
        "garden_name": canonical_garden,
        "shift_date": clean_date,
        "shift_hours": f"{norm_start}-{norm_end}",
        "day_of_week": day_of_week,
        "requirements": req_list,
        "ranked_candidates": ranked_candidates,
        "excluded_candidates": excluded_candidates,
    }


def rerank_confirmed_candidates(absence_code: str) -> Dict[str, Any]:
    """Re-rank confirmed/conditional candidates for an absence accounting for delay penalties (MVP Stage 5)."""
    clean_code = (absence_code or "").strip()
    if not clean_code:
        raise ValueError("נא לציין קוד קריאת היעדרות (absence_code).")

    store = data_store.get_default_store()
    store.reload_if_changed()

    absence = next(
        (
            a
            for a in store.list_absence_requests()
            if str(a.get("ticket_code", "")).strip() == clean_code
        ),
        None,
    )
    if absence is None:
        raise ValueError(f"קריאת היעדרות '{clean_code}' לא נמצאה במערכת.")

    canonical_garden = store.resolve_garden_name(absence["garden_name"])
    threads = store.list_outreach_threads(absence_code=clean_code)

    subs_by_id: Dict[int, Dict[str, Any]] = {
        int(sub["substitute_id"]): sub
        for sub in store.list_substitutes()
        if sub.get("substitute_id") is not None
    }
    garden_aliases = set(
        DatabaseGateway.GARDEN_ALIASES.get(
            canonical_garden.strip().lower(), [canonical_garden]
        )
    )
    dist_by_sub_id: Dict[int, float] = {}
    for dist in store.list_garden_distances():
        if dist.get("garden_name") in garden_aliases and dist.get("substitute_id") is not None:
            sid = int(dist["substitute_id"])
            km = float(dist["distance_km"])
            if sid not in dist_by_sub_id or km < dist_by_sub_id[sid]:
                dist_by_sub_id[sid] = km

    eligible_matches: List[CandidateMatch] = []
    constraints: Dict[int, CandidateConstraint] = {}
    thread_by_sub_id: Dict[int, Dict[str, Any]] = {}

    for thread in threads:
        t_status = thread.get("status")
        ext_status = thread.get("extracted_status")
        is_confirming = t_status == "CONFIRMED_ASSIGNED" or (
            t_status in ("CONFIRMED_ASSIGNED", "SENT", "PENDING", "QUESTION_ANSWERED")
            and ext_status in ("CONFIRMED", "CONDITIONAL")
        )
        if not is_confirming:
            continue

        sub_id = int(thread["substitute_id"])
        if sub_id in thread_by_sub_id:
            continue

        sub = subs_by_id.get(sub_id)
        if sub:
            match = CandidateMatch(
                substitute_id=sub_id,
                first_name=sub.get("first_name", ""),
                last_name=sub.get("last_name", ""),
                city=sub.get("city", ""),
                neighborhood=sub.get("neighborhood", ""),
                experience_years=int(sub.get("experience_years", 0) or 0),
                certifications=list(sub.get("certifications", [])),
                distance_km=dist_by_sub_id.get(sub_id, 0.0),
                phone_number=sub.get("phone_number", thread.get("candidate_phone", "")),
                available_start=sub.get("available_start") or "07:30",
                available_end=sub.get("available_end") or "15:00",
            )
        else:
            parts = str(thread.get("candidate_name", "")).strip().split(None, 1)
            match = CandidateMatch(
                substitute_id=sub_id,
                first_name=parts[0] if parts else "",
                last_name=parts[1] if len(parts) > 1 else "",
                city="",
                neighborhood="",
                experience_years=0,
                certifications=[],
                distance_km=dist_by_sub_id.get(sub_id, 0.0),
                phone_number=str(thread.get("candidate_phone", "")),
            )

        delay_minutes = int(thread.get("delay_minutes") or 0)
        eligible_matches.append(match)
        constraints[sub_id] = CandidateConstraint(
            substitute_id=sub_id,
            delay_minutes=delay_minutes,
            is_available=True,
            notes=str(thread.get("extraction_notes") or ""),
        )
        thread_by_sub_id[sub_id] = thread

    absence_req = AbsenceRequest(
        garden_name=canonical_garden,
        date=absence["date"],
        start_time=absence["start_time"],
        end_time=absence["end_time"],
        absence_id=absence.get("absence_id"),
        requirements=list(absence.get("requirements") or []),
    )
    ranked_objs = HeuristicRankingEngine().rank_candidates(
        eligible_matches, absence_req, constraints=constraints
    )

    reranked_candidates: List[Dict[str, Any]] = []
    for ranked in ranked_objs:
        cand = ranked.candidate
        t_rec = thread_by_sub_id[cand.substitute_id]
        exp_score = round(float(ranked.breakdown.get("experience_points", 0.0)), 2)
        dist_pen = round(float(ranked.breakdown.get("distance_penalty", 0.0)), 2)
        delay_pen = round(float(ranked.breakdown.get("delay_penalty", 0.0)), 2)
        cert_bonus = round(float(ranked.breakdown.get("certification_bonus", 0.0)), 2)
        reranked_candidates.append(
            {
                "rank": ranked.rank,
                "substitute_id": cand.substitute_id,
                "full_name": f"{cand.first_name} {cand.last_name}".strip(),
                "arrival_time": t_rec.get("arrival_time"),
                "delay_minutes": int(t_rec.get("delay_minutes") or 0),
                "score": round(float(ranked.score), 2),
                "breakdown": {
                    "experience_score": exp_score,
                    "distance_penalty": -dist_pen if dist_pen > 0 else 0.0,
                    "delay_penalty": -delay_pen if delay_pen > 0 else 0.0,
                    "certification_bonus": cert_bonus,
                },
            }
        )

    return {
        "absence_code": clean_code,
        "garden_name": canonical_garden,
        "shift_date": absence["date"],
        "reranked_candidates": reranked_candidates,
    }


def get_garden_info(garden_name: str) -> str:
    """Fetch kindergarten operational details from the live data store."""
    clean_name = (garden_name or "").strip()
    if not clean_name:
        return "נא לציין את שם הגן כדי לקבל פרטים."

    store = data_store.get_default_store()
    garden = store.get_garden(clean_name)
    if garden is None:
        return f"לא נמצא מידע עבור הגן '{clean_name}' במערכת."

    staff_list = ", ".join(garden.get("staff_members", [])) or "לא צוין"
    rate_str = _format_rate(float(garden["hourly_rate"]))
    notes = garden.get("special_notes") or "אין הערות מיוחדות"

    return (
        f"פרטי {garden['garden_name']}:\n"
        f"- כתובת: {garden['address']}\n"
        f"- חניה: {garden['parking_info']}\n"
        f"- צוות קבוע: {staff_list}\n"
        f"- תעריף שעתי: {rate_str} ש\"ח לשעה\n"
        f"- הערות מיוחדות: {notes}"
    )


def get_shift_status(garden_name: str, shift_date: str) -> str:
    """Check whether a kindergarten shift on a given date is open or assigned."""
    clean_garden = (garden_name or "").strip()
    clean_date = (shift_date or "").strip()
    if not clean_garden or not clean_date:
        return "נא לציין שם גן ותאריך משמרת כדי לבדוק סטטוס."

    store = data_store.get_default_store()
    garden = store.get_garden(clean_garden)
    if garden is None:
        return f"לא נמצא גן בשם '{clean_garden}' במערכת."

    canonical_garden = garden["garden_name"]
    shift = store.get_shift(canonical_garden, clean_date)
    if shift is None:
        return f"לא נמצאה משמרת רשומה עבור {canonical_garden} בתאריך {clean_date}."

    hours = shift["shift_hours"]
    if shift["status"] == "OPEN":
        return (
            f"סטטוס משמרת ב{canonical_garden} בתאריך {clean_date} "
            f"(שעות {hours}): פתוחה ופנויה לשיבוץ (OPEN)."
        )

    candidate = shift.get("assigned_candidate") or "מועמדת משובצת"
    arrival = shift.get("arrival_time")
    arrival_note = f", שעת הגעה מתוכננת: {arrival}" if arrival else ""
    return (
        f"סטטוס משמרת ב{canonical_garden} בתאריך {clean_date} "
        f"(שעות {hours}): כבר מאוישת (ASSIGNED) על ידי {candidate}{arrival_note}."
    )


def check_shift_eligibility(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    arrival_time: Optional[str] = None,
) -> Dict[str, Any]:
    """Evaluate deterministic business policies for assigning a candidate to a shift."""
    clean_candidate = (candidate_name or "").strip()
    clean_garden = (garden_name or "").strip()
    clean_date = (shift_date or "").strip()

    if not clean_candidate or not clean_garden or not clean_date:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": "חסרים שם מועמדת, שם גן או תאריך משמרת",
        }

    try:
        normalized_arrival = _normalize_arrival_time(arrival_time)
    except ValueError as exc:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": str(exc),
        }

    store = data_store.get_default_store()
    garden = store.get_garden(clean_garden)
    if garden is None:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": f"הגן '{clean_garden}' לא נמצא במערכת",
        }

    canonical_garden = garden["garden_name"]
    shift = store.get_shift(canonical_garden, clean_date)
    if shift is None:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": f"לא נמצאה משמרת עבור {canonical_garden} בתאריך {clean_date}",
        }

    # 1. Shift Availability
    if shift["status"] != "OPEN":
        holder = shift.get("assigned_candidate") or "מועמדת אחרת"
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": (
                f"המשמרת ב{canonical_garden} בתאריך {clean_date} "
                f"כבר מאוישת על ידי {holder}"
            ),
        }

    # 2. Cross-Garden Conflict Check
    for other_shift in store.list_shifts():
        if (
            other_shift.get("shift_date") == clean_date
            and other_shift.get("status") == "ASSIGNED"
            and (other_shift.get("assigned_candidate") or "").strip() == clean_candidate
            and other_shift.get("garden_name") != canonical_garden
        ):
            return {
                "eligible": False,
                "requires_coordinator_approval": False,
                "delay_minutes": None,
                "reason": (
                    f"{clean_candidate} כבר משובצת בתאריך {clean_date} "
                    f"ב{other_shift['garden_name']} (מניעת כפל שיבוץ בין גנים)"
                ),
            }

    # 3. Arrival Delay Policy
    if normalized_arrival is None:
        return {
            "eligible": True,
            "requires_coordinator_approval": False,
            "delay_minutes": 0,
            "reason": "המועמדת זמינה להגעה בזמן בתחילת המשמרת",
        }

    try:
        date_obj = datetime.date.fromisoformat(clean_date)
        start_str, end_str = [part.strip() for part in shift["shift_hours"].split("-", 1)]
        shift_start = datetime.datetime.combine(
            date_obj, datetime.datetime.strptime(start_str, "%H:%M").time()
        )
        shift_end = datetime.datetime.combine(
            date_obj, datetime.datetime.strptime(end_str, "%H:%M").time()
        )
        arrival_dt = datetime.datetime.combine(
            date_obj, datetime.datetime.strptime(normalized_arrival, "%H:%M").time()
        )
    except ValueError:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": "לא ניתן לפענח את תאריך או שעות המשמרת",
        }

    if arrival_dt < shift_start or arrival_dt >= shift_end:
        return {
            "eligible": False,
            "requires_coordinator_approval": False,
            "delay_minutes": None,
            "reason": "שעת ההגעה המבוקשת אינה בטווח שעות המשמרת",
        }

    delay_minutes = int((arrival_dt - shift_start).total_seconds() // 60)
    if delay_minutes <= MAX_AUTO_APPROVE_DELAY_MINUTES:
        return {
            "eligible": True,
            "requires_coordinator_approval": False,
            "delay_minutes": delay_minutes,
            "reason": "האיחור עומד במדיניות המאושרת אוטומטית",
        }

    return {
        "eligible": False,
        "requires_coordinator_approval": True,
        "delay_minutes": delay_minutes,
        "reason": f"איחור של {delay_minutes} דקות חורג מהמותר ומחייב אישור רכזת",
    }


def assign_substitute_to_shift(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    arrival_time: Optional[str] = None,
) -> str:
    """Assign a substitute candidate to an open shift and close any matching absence request."""
    clean_candidate = (candidate_name or "").strip()
    clean_garden = (garden_name or "").strip()
    clean_date = (shift_date or "").strip()

    if not clean_candidate or not clean_garden or not clean_date:
        return "לא ניתן לבצע שיבוץ: חסרים שם מועמדת, שם גן או תאריך משמרת."

    try:
        normalized_arrival = _normalize_arrival_time(arrival_time)
    except ValueError as exc:
        return str(exc)

    store = data_store.get_default_store()
    garden = store.get_garden(clean_garden)
    if garden is None:
        return f"לא ניתן לבצע שיבוץ: הגן '{clean_garden}' לא נמצא במערכת."

    canonical_garden = garden["garden_name"]
    existing_shift = store.get_shift(canonical_garden, clean_date)
    if existing_shift is None:
        return (
            f"לא ניתן לבצע שיבוץ: לא נמצאה משמרת עבור {canonical_garden} "
            f"בתאריך {clean_date}."
        )

    if (
        existing_shift["status"] == "ASSIGNED"
        and existing_shift.get("assigned_candidate") == clean_candidate
    ):
        existing_arrival = existing_shift.get("arrival_time")
        arrival_suffix = (
            f" (שעת הגעה רשומה: {existing_arrival})" if existing_arrival else ""
        )
        return (
            f"{clean_candidate} כבר משובצת למשמרת ב{canonical_garden} "
            f"בתאריך {clean_date} ({existing_shift['shift_hours']}){arrival_suffix}."
        )

    eligibility = check_shift_eligibility(
        candidate_name=clean_candidate,
        garden_name=canonical_garden,
        shift_date=clean_date,
        arrival_time=normalized_arrival,
    )
    if not eligibility["eligible"]:
        return f"לא ניתן לשבץ את {clean_candidate}: {eligibility['reason']}."

    assigned, updated_shift = store.assign_shift(
        garden_name=canonical_garden,
        shift_date=clean_date,
        candidate_name=clean_candidate,
        arrival_time=normalized_arrival,
    )

    hours = updated_shift["shift_hours"]
    if not assigned:
        current_holder = updated_shift.get("assigned_candidate") or "מועמדת אחרת"
        return (
            f"לא ניתן לשבץ את {clean_candidate} (מניעת כפל שיבוץ): "
            f"המשמרת ב{canonical_garden} בתאריך {clean_date} ({hours}) "
            f"כבר מאוישת על ידי {current_holder}."
        )

    if hasattr(store, "update_absence_status"):
        store.update_absence_status(
            garden_name=canonical_garden,
            shift_date=clean_date,
            status="FILLED",
            assigned_candidate=clean_candidate,
            arrival_time=normalized_arrival,
        )

    arrival_summary = (
        f"שעת הגעה מעודכנת: {normalized_arrival}"
        if normalized_arrival
        else "הגעה בתחילת המשמרת"
    )
    return (
        f"השיבוץ אושר ונרשם במערכת:\n"
        f"- מועמדת: {clean_candidate}\n"
        f"- גן: {canonical_garden}\n"
        f"- תאריך: {clean_date}\n"
        f"- שעות משמרת: {hours}\n"
        f"- סטטוס: ASSIGNED\n"
        f"- הגעה: {arrival_summary}"
    )


def escalate_question_to_coordinator(
    candidate_name: str,
    garden_name: str,
    shift_date: str,
    question: str,
) -> str:
    """Log an open inquiry for the kindergarten coordinator and return a ticket ID."""
    clean_candidate = (candidate_name or "").strip()
    clean_question = (question or "").strip()
    if not clean_candidate or not clean_question:
        return "לא ניתן לפתוח פנייה לרכזת ללא שם מועמדת ותוכן השאלה."

    clean_garden = (garden_name or "").strip() or "לא צוין"
    clean_date = (shift_date or "").strip() or "לא צוין"

    store = data_store.get_default_store()
    ticket = store.create_escalation(
        candidate_name=clean_candidate,
        garden_name=clean_garden,
        shift_date=clean_date,
        question=clean_question,
    )

    return (
        f"הפנייה הועברה לרכזת לבדיקה. מספר פנייה: {ticket['ticket_id']}\n"
        f"- מועמדת: {ticket['candidate_name']}\n"
        f"- גן: {ticket['garden_name']}\n"
        f"- תאריך: {ticket['shift_date']}\n"
        f"- שאלה: {ticket['question']}"
    )


TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_garden_info",
            "description": (
                "Fetch operational details for a kindergarten from the live data store, "
                "including address, parking instructions, permanent staff, hourly pay rate, "
                "and special notes."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "garden_name": {
                        "type": "string",
                        "description": "Name of the kindergarten (e.g., 'גן שקד').",
                    },
                },
                "required": ["garden_name"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_shift_status",
            "description": (
                "Check whether a shift at a kindergarten on a specific date is OPEN or "
                "already ASSIGNED, returning shift hours and current assignment details."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "garden_name": {
                        "type": "string",
                        "description": "Name of the kindergarten (e.g., 'גן שקד').",
                    },
                    "shift_date": {
                        "type": "string",
                        "description": "Shift date in YYYY-MM-DD format.",
                    },
                },
                "required": ["garden_name", "shift_date"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_shift_eligibility",
            "description": (
                "Evaluate deterministic business policies for assigning a substitute "
                "candidate to a shift, including shift availability, cross-garden "
                "conflict detection on the same date, and arrival delay approval rules."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "candidate_name": {
                        "type": "string",
                        "description": "Full name of the substitute candidate.",
                    },
                    "garden_name": {
                        "type": "string",
                        "description": "Name of the target kindergarten (e.g., 'גן שקד').",
                    },
                    "shift_date": {
                        "type": "string",
                        "description": "Shift date in YYYY-MM-DD format.",
                    },
                    "arrival_time": {
                        "type": ["string", "null"],
                        "description": (
                            "Optional expected arrival time in HH:MM format, or null if "
                            "arriving on time at shift start."
                        ),
                    },
                },
                "required": [
                    "candidate_name",
                    "garden_name",
                    "shift_date",
                    "arrival_time",
                ],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "assign_substitute_to_shift",
            "description": (
                "Assign a substitute candidate to an open shift in the live data store "
                "and prevent double-booking. ONLY call this tool after the candidate has "
                "given an explicit, unambiguous confirmation."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "candidate_name": {
                        "type": "string",
                        "description": "Full name of the substitute candidate.",
                    },
                    "garden_name": {
                        "type": "string",
                        "description": "Name of the kindergarten for the shift.",
                    },
                    "shift_date": {
                        "type": "string",
                        "description": "Shift date in YYYY-MM-DD format.",
                    },
                    "arrival_time": {
                        "type": ["string", "null"],
                        "description": (
                            "Optional expected arrival time in HH:MM format, or null if "
                            "arriving on time at shift start."
                        ),
                    },
                },
                "required": [
                    "candidate_name",
                    "garden_name",
                    "shift_date",
                    "arrival_time",
                ],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escalate_question_to_coordinator",
            "description": (
                "Log an open inquiry for the human coordinator and return a unique ticket ID. "
                "Use ONLY when the candidate asks a question that cannot be answered from "
                "the live data store."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "candidate_name": {
                        "type": "string",
                        "description": "Full name of the substitute raising the question.",
                    },
                    "garden_name": {
                        "type": "string",
                        "description": "Name of the relevant kindergarten.",
                    },
                    "shift_date": {
                        "type": "string",
                        "description": "Relevant shift date in YYYY-MM-DD format.",
                    },
                    "question": {
                        "type": "string",
                        "description": "The unanswered question or request to forward to the coordinator.",
                    },
                },
                "required": [
                    "candidate_name",
                    "garden_name",
                    "shift_date",
                    "question",
                ],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
]


NAME_TO_FUNC: Dict[str, Callable[..., Any]] = {
    "get_garden_info": get_garden_info,
    "get_shift_status": get_shift_status,
    "check_shift_eligibility": check_shift_eligibility,
    "assign_substitute_to_shift": assign_substitute_to_shift,
    "escalate_question_to_coordinator": escalate_question_to_coordinator,
}


def execute_tool_call(tool_name: str, raw_arguments: str) -> str:
    """Parse JSON arguments, dispatch a tool by name, and serialize the output."""
    try:
        if tool_name not in NAME_TO_FUNC:
            raise KeyError(f"Unknown tool '{tool_name}'.")

        parsed_args = json.loads(raw_arguments)
        if not isinstance(parsed_args, dict):
            raise TypeError(
                f"Tool arguments for '{tool_name}' must decode to a JSON object."
            )

        func = NAME_TO_FUNC[tool_name]
        result = func(**parsed_args)
    except (ValueError, KeyError, TypeError) as exc:
        return f"Error: {exc}"

    if isinstance(result, (dict, list)):
        return json.dumps(result, ensure_ascii=False)
    return str(result)


INTENT_CLASSIFICATION_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "intent_confirm_shift",
            "description": (
                "Candidate explicitly and unambiguously confirms full on-time attendance "
                "for the shift with no conditions, questions, or hesitation."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "notes": {
                        "type": "string",
                        "description": "Concise Hebrew summary of the confirmation.",
                    },
                },
                "required": ["notes"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "intent_conditional_arrival",
            "description": (
                "Candidate agrees to attend the shift with a time constraint or slight "
                "delay (for example, arriving late at 08:30 or leaving early)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "arrival_time": {
                        "type": "string",
                        "description": "Expected arrival time in HH:MM 24-hour format.",
                    },
                    "notes": {
                        "type": "string",
                        "description": "Concise Hebrew summary of the time constraint.",
                    },
                },
                "required": ["arrival_time", "notes"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "intent_decline_shift",
            "description": (
                "Candidate explicitly declines or states they are unavailable to take the shift."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {
                        "type": "string",
                        "description": "Concise Hebrew summary of the candidate's reason for declining.",
                    },
                },
                "required": ["reason"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "intent_ask_question",
            "description": (
                "Candidate asks a question about the kindergarten or shift (e.g., parking, "
                "address, permanent staff, pay rate, hours) before deciding."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "question_text": {
                        "type": "string",
                        "description": "The question asked by the candidate.",
                    },
                },
                "required": ["question_text"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
    {
        "type": "function",
        "function": {
            "name": "intent_pending_or_polite",
            "description": (
                "Candidate hesitates, needs time to check, or sends a polite acknowledgment "
                "(such as 'תודה', 'סבבה', 'אוקיי') without committing to the shift yet."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "notes": {
                        "type": "string",
                        "description": "Concise Hebrew summary of why confirmation is still pending.",
                    },
                },
                "required": ["notes"],
                "additionalProperties": False,
            },
            "strict": True,
        },
    },
]


__all__ = [
    "MAX_AUTO_APPROVE_DELAY_MINUTES",
    "report_staff_absence",
    "rank_candidates_for_absence",
    "rerank_confirmed_candidates",
    "get_garden_info",
    "get_shift_status",
    "check_shift_eligibility",
    "assign_substitute_to_shift",
    "escalate_question_to_coordinator",
    "TOOL_SCHEMAS",
    "INTENT_CLASSIFICATION_TOOLS",
    "NAME_TO_FUNC",
    "execute_tool_call",
]
```

## source/whatsapp_portal.py

```python
"""
Dedicated WhatsApp Substitute Simulator Portal (/whatsapp).
Connects to the shared LiveDataStore via /api/state and /api/whatsapp/reply.
"""

WHATSAPP_HTML = r"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>וואטסאפ סייעות — שיבוצית</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: #dfe5e7;
      color: #111b21;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 14px;
    }
    .top-nav {
      width: 100%;
      max-width: 520px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      margin-bottom: 10px;
      background: #ffffff;
      padding: 8px 14px;
      border-radius: 12px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.08);
      font-size: 13px;
    }
    .top-nav a {
      color: #008069;
      text-decoration: none;
      font-weight: 600;
    }
    .top-nav a:hover { text-decoration: underline; }
    .mode-box {
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .mode-box select {
      border: 1px solid #d1d7db;
      border-radius: 8px;
      padding: 4px 8px;
      font-size: 12px;
      background: #f8fafc;
      color: #111b21;
    }

    .phone-frame {
      width: 100%;
      max-width: 520px;
      height: calc(100vh - 82px);
      min-height: 580px;
      background: #efeae2;
      border-radius: 20px;
      box-shadow: 0 12px 32px rgba(11, 20, 26, 0.22);
      display: flex;
      flex-direction: column;
      overflow: hidden;
      border: 1px solid #cbd5e1;
    }

    .wa-header {
      background: #008069;
      color: #ffffff;
      padding: 12px 16px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .wa-profile {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .wa-avatar {
      width: 40px;
      height: 40px;
      border-radius: 50%;
      background: #25d366;
      color: #075e54;
      font-weight: 800;
      font-size: 17px;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .wa-title { font-weight: 700; font-size: 15px; }
    .wa-subtitle { font-size: 12px; opacity: 0.9; margin-top: 2px; }
    .live-dot {
      font-size: 11px;
      background: rgba(255,255,255,0.18);
      padding: 4px 9px;
      border-radius: 999px;
      white-space: nowrap;
    }

    .sub-selector-bar {
      background: #f0f2f5;
      padding: 10px 14px;
      border-bottom: 1px solid #d1d7db;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .selector-row {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .selector-row label {
      font-size: 12px;
      font-weight: 700;
      color: #54656f;
      white-space: nowrap;
    }
    .selector-row select {
      flex: 1;
      padding: 7px 10px;
      border-radius: 10px;
      border: 1px solid #cbd5e1;
      background: #ffffff;
      font-size: 14px;
      font-weight: 600;
      color: #111b21;
    }
    .active-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }
    .pill-btn {
      border: 1px solid #cbd5e1;
      background: #ffffff;
      color: #3b4a54;
      border-radius: 999px;
      padding: 4px 10px;
      font-size: 12px;
      cursor: pointer;
      transition: all 0.15s;
    }
    .pill-btn:hover { background: #e7fce3; border-color: #25d366; }
    .pill-btn.active {
      background: #008069;
      color: #ffffff;
      border-color: #008069;
      font-weight: 600;
    }

    .thread-tabs {
      background: #ffffff;
      padding: 8px 12px;
      border-bottom: 1px solid #e2e8f0;
      display: flex;
      gap: 6px;
      overflow-x: auto;
    }
    .thread-tab {
      border: 1px solid #e2e8f0;
      background: #f8fafc;
      border-radius: 10px;
      padding: 6px 10px;
      font-size: 12px;
      cursor: pointer;
      white-space: nowrap;
      color: #334155;
    }
    .thread-tab.active {
      background: #e7fce3;
      border-color: #008069;
      color: #075e54;
      font-weight: 700;
    }

    .status-banner {
      padding: 8px 14px;
      font-size: 12.5px;
      font-weight: 600;
      text-align: center;
      border-bottom: 1px solid rgba(0,0,0,0.06);
    }
    .banner-sent { background: #e0f2fe; color: #075985; }
    .banner-pending { background: #fef3c7; color: #92400e; }
    .banner-assigned { background: #dcfce7; color: #166534; }
    .banner-closed { background: #f1f5f9; color: #475569; }
    .banner-escalated { background: #ffedd5; color: #9a3412; }

    .chat-messages {
      flex: 1;
      padding: 14px 16px;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 10px;
      background-image: radial-gradient(#d4cdc3 0.75px, transparent 0.75px);
      background-size: 16px 16px;
    }
    .msg-row {
      display: flex;
      flex-direction: column;
      max-width: 84%;
    }
    .msg-row.bot { align-self: flex-start; }
    .msg-row.candidate { align-self: flex-end; }
    .msg-bubble {
      padding: 9px 12px;
      border-radius: 12px;
      font-size: 14px;
      line-height: 1.45;
      white-space: pre-wrap;
      box-shadow: 0 1px 2px rgba(11, 20, 26, 0.12);
    }
    .msg-row.bot .msg-bubble {
      background: #ffffff;
      border-top-right-radius: 2px;
    }
    .msg-row.candidate .msg-bubble {
      background: #d9fdd3;
      border-top-left-radius: 2px;
    }
    .msg-meta {
      font-size: 10.5px;
      color: #667781;
      margin-top: 3px;
      display: flex;
      justify-content: flex-end;
      gap: 4px;
    }
    .empty-state {
      margin: auto;
      text-align: center;
      background: rgba(255,255,255,0.92);
      padding: 20px;
      border-radius: 14px;
      color: #54656f;
      font-size: 14px;
      max-width: 340px;
      line-height: 1.5;
      box-shadow: 0 2px 8px rgba(0,0,0,0.06);
    }

    .quick-replies {
      background: #f0f2f5;
      padding: 8px 10px 4px;
      display: flex;
      gap: 6px;
      overflow-x: auto;
      border-top: 1px solid #d1d7db;
    }
    .qr-chip {
      background: #ffffff;
      border: 1px solid #cbd5e1;
      color: #008069;
      border-radius: 999px;
      padding: 5px 11px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      flex-shrink: 0;
    }
    .qr-chip:hover { background: #e7fce3; border-color: #008069; }

    .chat-input-bar {
      background: #f0f2f5;
      padding: 8px 10px 10px;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .chat-input-bar input {
      flex: 1;
      border: none;
      border-radius: 22px;
      padding: 10px 15px;
      font-size: 14px;
      background: #ffffff;
      color: #111b21;
      outline: none;
    }
    .send-btn {
      width: 42px;
      height: 42px;
      border-radius: 50%;
      border: none;
      background: #008069;
      color: #ffffff;
      font-size: 17px;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .send-btn:disabled { background: #94a3b8; cursor: not-allowed; }
  </style>
</head>
<body>

  <div class="top-nav">
    <a href="/">← חזרה למסך הרכזת</a>
    <div class="mode-box">
      <label for="waUseLlm">מנוע תגובה:</label>
      <select id="waUseLlm">
        <option value="false">הדמיה חכמה</option>
        <option value="true">מודל AI אמיתי</option>
      </select>
    </div>
  </div>

  <div class="phone-frame">
    <div class="wa-header">
      <div class="wa-profile">
        <div class="wa-avatar" id="headerAvatar">ס</div>
        <div>
          <div class="wa-title" id="headerName">וואטסאפ סייעות — שיבוצית</div>
          <div class="wa-subtitle" id="headerSub">בחרי סייעת לצפייה בהודעות שנשלחו אליה</div>
        </div>
      </div>
      <div class="live-dot">🟢 מחובר</div>
    </div>

    <div class="sub-selector-bar">
      <div class="selector-row">
        <label for="subSelect">מחוברת בתור:</label>
        <select id="subSelect"></select>
      </div>
      <div class="active-pills" id="activeSubPills"></div>
    </div>

    <div class="thread-tabs" id="threadTabs" style="display:none;"></div>
    <div class="status-banner banner-sent" id="statusBanner" style="display:none;"></div>

    <div class="chat-messages" id="chatMessages">
      <div class="empty-state">טוען הודעות...</div>
    </div>

    <div class="quick-replies" id="quickReplies">
      <button type="button" class="qr-chip" data-text="כן, מאשרת הגעה בזמן!">✅ מאשרת הגעה בזמן</button>
      <button type="button" class="qr-chip" data-text="אגיע באיחור ב-08:15">⏰ אגיע ב-08:15</button>
      <button type="button" class="qr-chip" data-text="אני לא בטוחה">🤔 אני לא בטוחה</button>
      <button type="button" class="qr-chip" data-text="איפה יש חניה ליד הגן?">🅿️ שאלה על חניה</button>
      <button type="button" class="qr-chip" data-text="לצערי לא פנויה היום">❌ לא פנויה היום</button>
    </div>

    <form class="chat-input-bar" id="chatForm">
      <input type="text" id="replyInput" placeholder="הקלידי תשובה בשם הסייעת..." autocomplete="off" />
      <button type="submit" class="send-btn" id="sendBtn" title="שליחה">➤</button>
    </form>
  </div>

  <script>
    const params = new URLSearchParams(window.location.search);
    let selectedCandidate = params.get("candidate") || "";
    let selectedThreadId = params.get("thread") || "";
    let cachedState = null;
    let lastFingerprint = "";
    let isSending = false;

    const modeSelect = document.getElementById("waUseLlm");
    const savedMode = localStorage.getItem("shibutzit_use_llm");
    if (savedMode === "true" || savedMode === "false") {
      modeSelect.value = savedMode;
    }
    modeSelect.addEventListener("change", () => {
      localStorage.setItem("shibutzit_use_llm", modeSelect.value);
    });

    function statusMeta(status) {
      const map = {
        "SENT": { text: "התקבלה הצעת שיבוץ חדשה — ממתינה לתשובתך", cls: "banner-sent" },
        "PENDING": { text: "ממתינה לאישור סופי שלך", cls: "banner-pending" },
        "QUESTION_ANSWERED": { text: "השאלה נענתה — ממתינה לאישור שלך", cls: "banner-pending" },
        "CONFIRMED_ASSIGNED": { text: "✅ שובצת בהצלחה למשמרת זו!", cls: "banner-assigned" },
        "CLOSED_FILLED": { text: "המשמרת אוישה על ידי מחליפה אחרת", cls: "banner-closed" },
        "DECLINED": { text: "סימנת שאינך פנויה למשמרת זו", cls: "banner-closed" },
        "ESCALATED": { text: "הפנייה הועברה לרכזת לבדיקה ותחזור אלייך", cls: "banner-escalated" }
      };
      return map[status] || { text: "סטטוס שיחה: " + (status || "פעיל"), cls: "banner-sent" };
    }

    function getCandidateName(t) {
      return t.candidate_name || t.substitute_name || "";
    }

    function renderAll(forceScroll) {
      if (!cachedState) return;
      const subs = cachedState.substitutes || [];
      const threads = cachedState.outreach_threads || [];

      if (selectedThreadId && !selectedCandidate) {
        const found = threads.find(t => t.thread_id === selectedThreadId);
        if (found) selectedCandidate = getCandidateName(found);
      }

      const activeNames = [...new Set(threads.map(getCandidateName).filter(Boolean))];
      if (!selectedCandidate) {
        selectedCandidate = activeNames[0] || (subs[0] ? subs[0].full_name : "");
      }

      const subSelect = document.getElementById("subSelect");
      const allNames = [...new Set([...activeNames, ...subs.map(s => s.full_name)])];
      subSelect.innerHTML = allNames.map(name => {
        const hasMsg = activeNames.includes(name);
        const label = hasMsg ? `${name} (יש הודעות)` : name;
        const sel = name === selectedCandidate ? "selected" : "";
        return `<option value="${name.replace(/"/g, "&quot;")}" ${sel}>${label}</option>`;
      }).join("");

      const pillsEl = document.getElementById("activeSubPills");
      if (activeNames.length > 0) {
        pillsEl.innerHTML = activeNames.map(name => {
          const activeCls = name === selectedCandidate ? "active" : "";
          return `<button type="button" class="pill-btn ${activeCls}" data-name="${name.replace(/"/g, "&quot;")}">${name}</button>`;
        }).join("");
        pillsEl.querySelectorAll(".pill-btn").forEach(btn => {
          btn.addEventListener("click", () => {
            selectedCandidate = btn.getAttribute("data-name");
            selectedThreadId = "";
            renderAll(true);
          });
        });
      } else {
        pillsEl.innerHTML = "";
      }

      const subObj = subs.find(s => s.full_name === selectedCandidate);
      document.getElementById("headerAvatar").textContent = selectedCandidate ? selectedCandidate.trim()[0] : "ס";
      document.getElementById("headerName").textContent = selectedCandidate || "וואטסאפ סייעות";
      document.getElementById("headerSub").textContent = subObj
        ? `${subObj.phone_number || ""} • ${subObj.neighborhood || ""}`
        : "מחוברת למערכת שיבוצית";

      const myThreads = threads.filter(t => getCandidateName(t) === selectedCandidate);
      const tabsEl = document.getElementById("threadTabs");
      const bannerEl = document.getElementById("statusBanner");
      const chatEl = document.getElementById("chatMessages");
      const inputEl = document.getElementById("replyInput");
      const sendBtn = document.getElementById("sendBtn");

      if (myThreads.length === 0) {
        tabsEl.style.display = "none";
        bannerEl.style.display = "none";
        chatEl.innerHTML = `
          <div class="empty-state">
            אין כרגע הודעות שיבוץ עבור <strong>${selectedCandidate || "הסייעת שנבחרה"}</strong>.<br><br>
            ברגע שהרכזת תפתח קריאת היעדרות שמתאימה לה, ההודעה תופיע כאן אוטומטית.
          </div>`;
        inputEl.disabled = true;
        sendBtn.disabled = true;
        return;
      }

      let currentThread = myThreads.find(t => t.thread_id === selectedThreadId) || myThreads[myThreads.length - 1];
      selectedThreadId = currentThread.thread_id;

      if (myThreads.length > 1) {
        tabsEl.style.display = "flex";
        tabsEl.innerHTML = myThreads.map(t => {
          const isAct = t.thread_id === currentThread.thread_id ? "active" : "";
          return `<button type="button" class="thread-tab ${isAct}" data-tid="${t.thread_id}">${t.garden_name} (${t.shift_date})</button>`;
        }).join("");
        tabsEl.querySelectorAll(".thread-tab").forEach(btn => {
          btn.addEventListener("click", () => {
            selectedThreadId = btn.getAttribute("data-tid");
            renderAll(true);
          });
        });
      } else {
        tabsEl.style.display = "none";
      }

      const meta = statusMeta(currentThread.status);
      bannerEl.style.display = "block";
      bannerEl.className = "status-banner " + meta.cls;
      bannerEl.textContent = meta.text;

      const messages = currentThread.messages || [];
      chatEl.innerHTML = messages.map(m => {
        const isBot = m.sender === "bot";
        const rowCls = isBot ? "bot" : "candidate";
        const senderTag = isBot ? "שיבוצית • מערכת שיבוץ" : selectedCandidate;
        const timeStr = m.timestamp ? String(m.timestamp).slice(11, 16) : "";
        const ticks = isBot ? "" : " ✓✓";
        const safeText = String(m.text || "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;");
        return `
          <div class="msg-row ${rowCls}">
            <div class="msg-bubble">${safeText}</div>
            <div class="msg-meta">${senderTag}${timeStr ? " • " + timeStr : ""}${ticks}</div>
          </div>`;
      }).join("");

      if (forceScroll) {
        chatEl.scrollTop = chatEl.scrollHeight;
      }

      const isClosed = currentThread.status === "CLOSED_FILLED";
      inputEl.disabled = isClosed || isSending;
      sendBtn.disabled = isClosed || isSending;
      inputEl.placeholder = isClosed
        ? "השיחה נסגרה — המשמרת אוישה על ידי מחליפה אחרת"
        : `הקלידי תשובה בשם ${selectedCandidate}...`;
    }

    document.getElementById("subSelect").addEventListener("change", (e) => {
      selectedCandidate = e.target.value;
      selectedThreadId = "";
      renderAll(true);
    });

    async function sendReply(text) {
      const clean = String(text || "").trim();
      if (!clean || !selectedThreadId || isSending) return;
      isSending = true;
      const inputEl = document.getElementById("replyInput");
      const sendBtn = document.getElementById("sendBtn");
      inputEl.disabled = true;
      sendBtn.disabled = true;

      try {
        const res = await fetch("/api/whatsapp/reply", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            thread_id: selectedThreadId,
            reply_text: clean,
            use_llm: modeSelect.value === "true"
          })
        });
        inputEl.value = "";
        await fetchState(true);
      } catch (err) {
        alert("שגיאה בשליחת ההודעה: " + err);
      } finally {
        isSending = false;
        renderAll(true);
        inputEl.focus();
      }
    }

    document.getElementById("chatForm").addEventListener("submit", (e) => {
      e.preventDefault();
      sendReply(document.getElementById("replyInput").value);
    });

    document.querySelectorAll(".qr-chip").forEach(chip => {
      chip.addEventListener("click", () => {
        sendReply(chip.getAttribute("data-text"));
      });
    });

    async function fetchState(forceScroll = false) {
      try {
        const res = await fetch("/api/state");
        if (!res.ok) return;
        const data = await res.json();
        const fp = JSON.stringify({
          a: (data.absences || []).map(x => [x.absence_code, x.status, x.assigned_substitute_name]),
          t: (data.outreach_threads || []).map(x => [x.thread_id, x.status, (x.messages || []).length])
        });
        if (fp !== lastFingerprint || forceScroll) {
          const isFirst = lastFingerprint === "";
          lastFingerprint = fp;
          cachedState = data;
          renderAll(forceScroll || isFirst);
        }
      } catch (_) {}
    }

    fetchState(true);
    setInterval(() => fetchState(false), 2000);
  </script>
</body>
</html>
"""


def build_whatsapp_html() -> str:
    return WHATSAPP_HTML
```

## tests/test_business_policies.py

```python
"""Unit tests for Module 4 Part D: deterministic business policies & tool enforcement."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from source import data_store, tools
from source.dashboard import _compose_bot_reply
from source.data_store import LiveDataStore
from source.dialogue_agent import generate_tool_aware_reply
from source.models import DialogueContext, ExtractedConstraints
from source.tools import (
    MAX_AUTO_APPROVE_DELAY_MINUTES,
    assign_substitute_to_shift,
    check_shift_eligibility,
    execute_tool_call,
)


class TestBusinessPolicies(unittest.TestCase):
    """Test deterministic policy checks and enforcement in source.tools and dashboard."""

    def setUp(self) -> None:
        self._previous_store = data_store.get_default_store()
        self.store = LiveDataStore()
        data_store.set_default_store(self.store)

    def tearDown(self) -> None:
        data_store.set_default_store(self._previous_store)

    def test_ontime_and_within_30_min_delay_eligible_and_assigns(self):
        self.assertEqual(MAX_AUTO_APPROVE_DELAY_MINUTES, 30)

        # On-time (arrival_time=None)
        ontime = check_shift_eligibility("חן כהן", "גן שקד", "2026-11-22")
        self.assertTrue(ontime["eligible"])
        self.assertFalse(ontime["requires_coordinator_approval"])
        self.assertEqual(ontime["delay_minutes"], 0)

        # 20-minute delay (08:20 on 08:00-14:00)
        delay_20 = check_shift_eligibility("חן כהן", "גן שקד", "2026-11-22", "08:20")
        self.assertTrue(delay_20["eligible"])
        self.assertFalse(delay_20["requires_coordinator_approval"])
        self.assertEqual(delay_20["delay_minutes"], 20)

        # Boundary 30-minute delay (08:30 on 08:00-14:00)
        delay_30 = check_shift_eligibility("חן כהן", "גן שקד", "2026-11-22", "08:30")
        self.assertTrue(delay_30["eligible"])
        self.assertFalse(delay_30["requires_coordinator_approval"])
        self.assertEqual(delay_30["delay_minutes"], 30)

        # Assignment with 08:20 succeeds
        res = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22", "08:20")
        self.assertIn("ASSIGNED", res)
        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], "חן כהן")
        self.assertEqual(shift["arrival_time"], "08:20")

    def test_over_30_min_delay_requires_coordinator_and_blocks_assignment(self):
        eligibility = check_shift_eligibility("חן כהן", "גן שקד", "2026-11-22", "08:45")
        self.assertFalse(eligibility["eligible"])
        self.assertTrue(eligibility["requires_coordinator_approval"])
        self.assertEqual(eligibility["delay_minutes"], 45)
        self.assertIn("45", eligibility["reason"])

        assign_res = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22", "08:45")
        self.assertIn("לא ניתן לשבץ", assign_res)
        self.assertIn("אישור רכזת", assign_res)

        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["status"], "OPEN")
        self.assertIsNone(shift["assigned_candidate"])

    def test_outside_shift_hours_rejected(self):
        for bad_time in ("07:30", "14:00", "15:00"):
            with self.subTest(arrival_time=bad_time):
                eligibility = check_shift_eligibility(
                    "חן כהן", "גן שקד", "2026-11-22", bad_time
                )
                self.assertFalse(eligibility["eligible"])
                self.assertFalse(eligibility["requires_coordinator_approval"])
                self.assertIsNone(eligibility["delay_minutes"])
                self.assertEqual(
                    eligibility["reason"],
                    "שעת ההגעה המבוקשת אינה בטווח שעות המשמרת",
                )

                res = assign_substitute_to_shift(
                    "חן כהן", "גן שקד", "2026-11-22", bad_time
                )
                self.assertIn("לא ניתן לשבץ", res)
                self.assertEqual(
                    self.store.get_shift("גן שקד", "2026-11-22")["status"], "OPEN"
                )

    def test_dynamic_policy_threshold_change_without_prompt_changes(self):
        with patch.object(tools, "MAX_AUTO_APPROVE_DELAY_MINUTES", 50):
            eligibility = check_shift_eligibility(
                "חן כהן", "גן שקד", "2026-11-22", "08:45"
            )
            self.assertTrue(eligibility["eligible"])
            self.assertFalse(eligibility["requires_coordinator_approval"])
            self.assertEqual(eligibility["delay_minutes"], 45)

            assign_res = assign_substitute_to_shift(
                "חן כהן", "גן שקד", "2026-11-22", "08:45"
            )
            self.assertIn("ASSIGNED", assign_res)
            self.assertEqual(
                self.store.get_shift("גן שקד", "2026-11-22")["status"], "ASSIGNED"
            )

    def test_cross_garden_double_booking_prevented(self):
        first_res = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22")
        self.assertIn("ASSIGNED", first_res)

        eligibility = check_shift_eligibility("חן כהן", "גן אלון", "2026-11-22")
        self.assertFalse(eligibility["eligible"])
        self.assertFalse(eligibility["requires_coordinator_approval"])
        self.assertIn("גן שקד", eligibility["reason"])

        second_res = assign_substitute_to_shift("חן כהן", "גן אלון", "2026-11-22")
        self.assertIn("לא ניתן לשבץ", second_res)
        self.assertIn("גן שקד", second_res)

        alon_shift = self.store.get_shift("גן אלון", "2026-11-22")
        self.assertEqual(alon_shift["status"], "OPEN")
        self.assertIsNone(alon_shift["assigned_candidate"])

    def test_execute_tool_call_check_shift_eligibility_returns_json(self):
        raw_out = execute_tool_call(
            "check_shift_eligibility",
            json.dumps(
                {
                    "candidate_name": "חן כהן",
                    "garden_name": "גן שקד",
                    "shift_date": "2026-11-22",
                    "arrival_time": "08:45",
                },
                ensure_ascii=False,
            ),
        )
        parsed = json.loads(raw_out)
        self.assertFalse(parsed["eligible"])
        self.assertTrue(parsed["requires_coordinator_approval"])
        self.assertEqual(parsed["delay_minutes"], 45)

    @patch("source.dialogue_agent._get_llm_client")
    def test_system_prompt_references_eligibility_tool_without_hardcoded_threshold(self, mock_get_client):
        mock_resp = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        role="assistant",
                        content="תודה, אבדוק זכאות.",
                        tool_calls=None,
                    )
                )
            ],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_resp
        mock_get_client.return_value = mock_client

        ctx = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )
        generate_tool_aware_reply(ctx, "אוכל להגיע ב-08:45", stub_mode=False)

        messages = mock_client.chat.completions.create.call_args[1]["messages"]
        sys_prompt = messages[0]["content"]
        self.assertIn("check_shift_eligibility", sys_prompt)
        self.assertNotIn("30", sys_prompt)

    def test_dashboard_conditional_arrival_policy_enforcement(self):
        ctx = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

        # >30m delay (08:45) must NOT auto-assign and must inform coordinator approval required
        extracted_late = ExtractedConstraints(
            willingness="CONDITIONAL",
            arrival_time="08:45",
            notes="תגיע ב-08:45",
        )
        reply_late = _compose_bot_reply(
            ctx, "אגיע ב-08:45", extracted_late, stub_mode=True
        )
        self.assertIn("אישור רכזת", reply_late)
        self.assertEqual(
            self.store.get_shift("גן שקד", "2026-11-22")["status"], "OPEN"
        )

        # <=30m delay (08:20) passes deterministic policy and auto-assigns
        extracted_ok = ExtractedConstraints(
            willingness="CONDITIONAL",
            arrival_time="08:20",
            notes="תגיע ב-08:20",
        )
        reply_ok = _compose_bot_reply(
            ctx, "אגיע ב-08:20", extracted_ok, stub_mode=True
        )
        self.assertIn("שיבצתי", reply_ok)
        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["arrival_time"], "08:20")


if __name__ == "__main__":
    unittest.main()
```

## tests/test_dialogue_agent.py

```python
"""Unit tests for dialogue_agent, logprobs confidence scoring, context engineering, and LLM economics."""

import json
import math
import os
import unittest
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import MagicMock, patch

from pydantic import ValidationError

from source.models import (
    CandidateMatch,
    DialogueContext,
    ExtractedConstraints,
    ReplyExtractionSchema,
)
from source.dialogue_agent import (
    DialogueAgent,
    _clean_model_output,
    _enforce_deterministic_constraints,
    _extract_status_alternatives,
    _extract_status_confidence,
    _extract_token_usage,
    _parse_llm_constraints,
    _parse_pydantic_from_raw,
    _resolve_classifier_model,
    _resolve_outreach_model,
    confirm_arrival_dialogue,
    continue_conversation,
    generate_outreach_message,
)


class TestDialogueAgent(unittest.TestCase):
    """Test suite for dialogue agent LLM parameters, logprobs, constraints extraction, and economics."""

    def setUp(self):
        self.candidate = CandidateMatch(
            substitute_id=1,
            first_name="חן",
            last_name="כהן",
            city="ירושלים",
            neighborhood="רחביה",
            experience_years=5,
            certifications=["עזרה ראשונה"],
            distance_km=2.5,
            phone_number="050-1111111",
        )
        self.context = DialogueContext(
            candidate_name="חן כהן",
            garden_name="Gan Shaked",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

    def test_stub_mode_generate_outreach(self):
        """Test outreach message generation in stub mode."""
        msg = generate_outreach_message(
            candidate=self.candidate,
            garden_name="Gan Shaked",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
            stub_mode=True,
        )
        self.assertIn("חן", msg)
        self.assertIn("Gan Shaked", msg)
        self.assertIn("2026-11-22", msg)

    def test_stub_mode_confirm_arrival(self):
        """Test structured arrival confirmation in stub mode."""
        res = confirm_arrival_dialogue(
            context=self.context,
            candidate_reply="אני אגיע בזמן",
            stub_mode=True,
        )
        self.assertEqual(res.willingness, "CONFIRMED")
        self.assertIsNone(res.arrival_time)
        self.assertIsNone(res.confidence)
        self.assertIsNone(res.top_alternatives)

    def test_clean_model_output(self):
        """Test stripping of <think>...</think> blocks."""
        raw = "<think>Analyzing candidate reply...\nShe is asking for late arrival.</think>STATUS: CONDITIONAL\nARRIVAL: 08:30"
        cleaned = _clean_model_output(raw)
        self.assertNotIn("<think>", cleaned)
        self.assertNotIn("Analyzing", cleaned)
        self.assertTrue(cleaned.startswith("STATUS: CONDITIONAL"))

    def test_extract_status_confidence_none_cases(self):
        """Test graceful handling when logprobs or choice is None."""
        self.assertIsNone(_extract_status_confidence(None))

        choice_no_logprobs = SimpleNamespace(logprobs=None)
        self.assertIsNone(_extract_status_confidence(choice_no_logprobs))

        choice_empty_content = SimpleNamespace(
            logprobs=SimpleNamespace(content=[])
        )
        self.assertIsNone(_extract_status_confidence(choice_empty_content))

    def test_extract_status_confidence_high(self):
        """Test high confidence extraction (>= 0.85)."""
        # logprob -0.05 -> exp(-0.05) ~= 0.9512
        token_items = [
            SimpleNamespace(token="STATUS", logprob=-0.01),
            SimpleNamespace(token=":", logprob=-0.001),
            SimpleNamespace(token=" ", logprob=-0.001),
            SimpleNamespace(
                token="CONFIRMED",
                logprob=-0.0513,
                top_logprobs=[
                    SimpleNamespace(token="CONFIRMED", logprob=-0.0513),
                    SimpleNamespace(token="CONDITIONAL", logprob=-3.0),
                ],
            ),
            SimpleNamespace(token="\n", logprob=-0.001),
        ]
        choice = SimpleNamespace(
            logprobs=SimpleNamespace(content=token_items)
        )
        conf = _extract_status_confidence(choice)
        self.assertIsNotNone(conf)
        self.assertAlmostEqual(conf, 0.9500, places=3)
        self.assertGreaterEqual(conf, 0.85)

        alts = _extract_status_alternatives(choice)
        self.assertEqual(len(alts), 2)
        self.assertEqual(alts[0][0], "CONFIRMED")

    def test_extract_status_confidence_low_with_warning(self):
        """Test low confidence extraction (< 0.85) triggers coordinator warning note."""
        # logprob -0.3228 -> exp(-0.3228) ~= 0.7241
        token_items = [
            SimpleNamespace(token="STATUS", logprob=-0.01),
            SimpleNamespace(token=": ", logprob=-0.001),
            SimpleNamespace(
                token=" COND",
                logprob=-0.3228,
                top_logprobs=[
                    SimpleNamespace(token=" COND", logprob=-0.3228),
                    SimpleNamespace(token=" CONF", logprob=-1.45),
                    SimpleNamespace(token=" DECL", logprob=-3.20),
                ],
            ),
            SimpleNamespace(token="ITIONAL", logprob=-0.001),
        ]
        choice = SimpleNamespace(
            logprobs=SimpleNamespace(content=token_items)
        )
        conf = _extract_status_confidence(choice)
        self.assertIsNotNone(conf)
        self.assertAlmostEqual(conf, 0.7241, places=3)
        self.assertLess(conf, 0.85)

        alts = _extract_status_alternatives(choice)
        self.assertEqual(len(alts), 3)

        raw_output = "STATUS: CONDITIONAL\nARRIVAL: 08:30\nNOTES: אגיע ב-08:30"
        parsed = _parse_llm_constraints(
            raw_output=raw_output,
            confidence=conf,
            top_alternatives=alts,
        )
        self.assertEqual(parsed.willingness, "CONDITIONAL")
        self.assertEqual(parsed.arrival_time, "08:30")
        self.assertIn("[דורש בדיקת רכזת - ביטחון סיווג נמוך]", parsed.notes)
        self.assertEqual(parsed.confidence, conf)
        self.assertEqual(parsed.top_alternatives, alts)

    def test_high_confidence_no_warning(self):
        """Verify that high confidence (>= 0.85) does NOT append coordinator warning."""
        raw_output = "STATUS: CONFIRMED\nARRIVAL: NONE\nNOTES: מגיעה בזמן"
        parsed = _parse_llm_constraints(
            raw_output=raw_output,
            confidence=0.96,
        )
        self.assertEqual(parsed.willingness, "CONFIRMED")
        self.assertNotIn("[דורש בדיקת רכזת - ביטחון סיווג נמוך]", parsed.notes)

    def test_none_confidence_no_warning(self):
        """Verify that when confidence is None, warning is not appended."""
        raw_output = "STATUS: CONFIRMED\nARRIVAL: NONE\nNOTES: מגיעה בזמן"
        parsed = _parse_llm_constraints(
            raw_output=raw_output,
            confidence=None,
        )
        self.assertNotIn("[דורש בדיקת רכזת - ביטחון סיווג נמוך]", parsed.notes)

    def test_extracted_constraints_backward_compatibility(self):
        """Verify ExtractedConstraints default initialization without confidence."""
        ec = ExtractedConstraints()
        self.assertEqual(ec.willingness, "CONFIRMED")
        self.assertIsNone(ec.arrival_time)
        self.assertEqual(ec.notes, "Stub confirmation")
        self.assertIsNone(ec.confidence)
        self.assertIsNone(ec.top_alternatives)

    def test_dialogue_agent_class(self):
        """Test DialogueAgent interface with stub_mode."""
        agent = DialogueAgent(stub_mode=True)
        opening = agent.create_opening_message(
            self.candidate, "Gan Shaked", "2026-11-22", "08:00-14:00"
        )
        self.assertIn("Gan Shaked", opening)

        reply_res = agent.process_reply(self.context, "אגיע")
        self.assertEqual(reply_res.willingness, "CONFIRMED")

    @patch("source.dialogue_agent._get_llm_client")
    def test_context_engineering_outreach_message(self, mock_get_client):
        """Verify generate_outreach_message applies role separation, one-shot example, and JSON input."""
        mock_response = MagicMock()
        mock_response.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    content="היי חן, התפנה שיבוץ בגן שקד. נשמח לעזרתך!"
                )
            )
        ]
        mock_response.usage = SimpleNamespace(
            prompt_tokens=120,
            completion_tokens=35,
            prompt_tokens_details=SimpleNamespace(cached_tokens=50),
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response
        mock_get_client.return_value = mock_client

        result = generate_outreach_message(
            candidate=self.candidate,
            garden_name="Gan Shaked",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
            stub_mode=False,
        )

        mock_client.chat.completions.create.assert_called_once()
        call_kwargs = mock_client.chat.completions.create.call_args[1]

        self.assertEqual(call_kwargs["temperature"], 0.7)
        self.assertEqual(call_kwargs["max_tokens"], 150)

        messages = call_kwargs["messages"]
        self.assertEqual(len(messages), 4)

        # 1. System message
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("וואטסאפ", messages[0]["content"])
        self.assertIn("אל תמציא", messages[0]["content"])

        # 2. One-shot user example
        self.assertEqual(messages[1]["role"], "user")
        example_input = json.loads(messages[1]["content"])
        self.assertEqual(example_input["candidate_name"], "מיכל לוי")

        # 3. One-shot assistant example
        self.assertEqual(messages[2]["role"], "assistant")
        self.assertIn("מיכל", messages[2]["content"])

        # 4. Final user input with structured JSON and /no_think
        self.assertEqual(messages[3]["role"], "user")
        self.assertTrue(messages[3]["content"].endswith("/no_think"))
        json_payload = messages[3]["content"].replace("/no_think", "").strip()
        parsed_input = json.loads(json_payload)
        self.assertEqual(parsed_input["candidate_name"], "חן כהן")
        self.assertEqual(parsed_input["garden_name"], "Gan Shaked")
        self.assertEqual(parsed_input["shift_date"], "2026-11-22")
        self.assertEqual(parsed_input["shift_hours"], "08:00-14:00")

        self.assertEqual(result, "היי חן, התפנה שיבוץ בגן שקד. נשמח לעזרתך!")

    @patch("source.dialogue_agent._get_llm_client")
    def test_context_engineering_confirm_arrival(self, mock_get_client):
        """Verify confirm_arrival_dialogue uses client.chat.completions.parse with ReplyExtractionSchema."""
        mock_response = MagicMock()
        mock_response.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    parsed=ReplyExtractionSchema(
                        status="CONDITIONAL",
                        arrival_time="08:30",
                        notes="תגיע ב-08:30",
                    ),
                    content='{"status": "CONDITIONAL", "arrival_time": "08:30", "notes": "תגיע ב-08:30"}',
                ),
                logprobs=None,
            )
        ]
        mock_response.usage = SimpleNamespace(
            prompt_tokens=85,
            completion_tokens=22,
            prompt_tokens_details=SimpleNamespace(cached_tokens=40),
        )
        mock_client = MagicMock()
        mock_client.chat.completions.parse.return_value = mock_response
        mock_get_client.return_value = mock_client

        candidate_reply = "אולי אצליח להגיע ב-08:30 אם אמצא סידור לילד"
        result = confirm_arrival_dialogue(
            context=self.context,
            candidate_reply=candidate_reply,
            stub_mode=False,
        )

        mock_client.chat.completions.parse.assert_called_once()
        call_kwargs = mock_client.chat.completions.parse.call_args[1]

        self.assertEqual(call_kwargs["response_format"], ReplyExtractionSchema)
        self.assertEqual(call_kwargs["temperature"], 0.0)
        self.assertEqual(call_kwargs["seed"], 42)
        self.assertEqual(call_kwargs["max_tokens"], 80)
        self.assertTrue(call_kwargs["logprobs"])
        self.assertEqual(call_kwargs["top_logprobs"], 3)

        messages = call_kwargs["messages"]
        # System + 3 few-shot pairs (6 messages) + 1 runtime user message = 8 messages
        self.assertEqual(len(messages), 8)

        # 1. System message checks
        self.assertEqual(messages[0]["role"], "system")
        system_content = messages[0]["content"]
        expected_negative_constraint = (
            "Under no circumstances classify a reply as CONFIRMED if the candidate mentions arriving late, "
            "leaving early, or any condition/uncertainty (such as 'if', 'maybe', 'only at...'). "
            "Even if the candidate sounds enthusiastic, any time constraint or condition MUST be classified as CONDITIONAL."
        )
        self.assertIn(expected_negative_constraint, system_content)
        self.assertIn("עד 10 מילים", system_content)

        # 2. Few-shot pairs check (assistant replies must match ReplyExtractionSchema JSON)
        ex1_parsed = ReplyExtractionSchema.model_validate_json(messages[2]["content"])
        self.assertEqual(ex1_parsed.status, "CONFIRMED")
        self.assertIsNone(ex1_parsed.arrival_time)

        ex2_parsed = ReplyExtractionSchema.model_validate_json(messages[4]["content"])
        self.assertEqual(ex2_parsed.status, "CONDITIONAL")
        self.assertEqual(ex2_parsed.arrival_time, "08:30")

        ex3_parsed = ReplyExtractionSchema.model_validate_json(messages[6]["content"])
        self.assertEqual(ex3_parsed.status, "DECLINED")
        self.assertIsNone(ex3_parsed.arrival_time)

        # 3. Final runtime user prompt check
        self.assertEqual(messages[7]["role"], "user")
        self.assertTrue(messages[7]["content"].endswith("/no_think"))
        json_payload = messages[7]["content"].replace("/no_think", "").strip()
        runtime_data = json.loads(json_payload)
        self.assertEqual(runtime_data["candidate_name"], "חן כהן")
        self.assertEqual(runtime_data["garden_name"], "Gan Shaked")
        self.assertEqual(runtime_data["shift_date"], "2026-11-22")
        self.assertEqual(runtime_data["shift_hours"], "08:00-14:00")
        self.assertEqual(runtime_data["candidate_reply"], candidate_reply)

        self.assertEqual(result.willingness, "CONDITIONAL")
        self.assertEqual(result.arrival_time, "08:30")

    def test_extract_token_usage_full(self):
        """Test token usage extraction including cached tokens."""
        mock_resp = SimpleNamespace(
            usage=SimpleNamespace(
                prompt_tokens=150,
                completion_tokens=40,
                prompt_tokens_details=SimpleNamespace(cached_tokens=50),
            )
        )
        usage = _extract_token_usage(mock_resp)
        self.assertEqual(usage["prompt_tokens"], 150)
        self.assertEqual(usage["completion_tokens"], 40)
        self.assertEqual(usage["cached_tokens"], 50)
        self.assertEqual(usage["total_tokens"], 190)

    def test_extract_token_usage_none_and_missing_details(self):
        """Test token usage extraction handles missing usage or details gracefully."""
        # 1. response is None
        self.assertEqual(_extract_token_usage(None)["prompt_tokens"], 0)

        # 2. usage is None
        resp_no_usage = SimpleNamespace(usage=None)
        self.assertEqual(_extract_token_usage(resp_no_usage)["total_tokens"], 0)

        # 3. prompt_tokens_details is None (typical for local Ollama)
        resp_ollama = SimpleNamespace(
            usage=SimpleNamespace(
                prompt_tokens=100,
                completion_tokens=25,
                prompt_tokens_details=None,
            )
        )
        usage = _extract_token_usage(resp_ollama)
        self.assertEqual(usage["prompt_tokens"], 100)
        self.assertEqual(usage["completion_tokens"], 25)
        self.assertEqual(usage["cached_tokens"], 0)
        self.assertEqual(usage["total_tokens"], 125)

    @patch("source.dialogue_agent._get_llm_client")
    def test_dialogue_agent_usage_tracking_and_cost(self, mock_get_client):
        """Verify DialogueAgent tracks cumulative tokens, calls, and calculates estimated cost."""
        # First call: outreach
        resp1 = MagicMock()
        resp1.choices = [SimpleNamespace(message=SimpleNamespace(content="הודעה 1"))]
        resp1.usage = SimpleNamespace(
            prompt_tokens=140,
            completion_tokens=30,
            prompt_tokens_details=SimpleNamespace(cached_tokens=60),
        )

        # Second call: classification via parse
        resp2 = MagicMock()
        resp2.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    parsed=ReplyExtractionSchema(
                        status="CONFIRMED",
                        arrival_time=None,
                        notes="מגיעה בזמן",
                    ),
                    content='{"status": "CONFIRMED", "arrival_time": null, "notes": "מגיעה בזמן"}',
                ),
                logprobs=None,
            )
        ]
        resp2.usage = SimpleNamespace(
            prompt_tokens=100,
            completion_tokens=20,
            prompt_tokens_details=SimpleNamespace(cached_tokens=40),
        )

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = resp1
        mock_client.chat.completions.parse.return_value = resp2
        mock_get_client.return_value = mock_client

        agent = DialogueAgent(stub_mode=False)
        self.assertEqual(agent.total_calls, 0)
        self.assertEqual(agent.estimate_cost_usd(), 0.0)

        # Call 1
        agent.create_opening_message(self.candidate, "גן שקד", "2026-11-22", "08:00-14:00")
        self.assertEqual(agent.total_calls, 1)
        self.assertEqual(agent.total_prompt_tokens, 140)
        self.assertEqual(agent.total_completion_tokens, 30)
        self.assertEqual(agent.total_cached_tokens, 60)
        self.assertEqual(agent.last_call_usage["prompt_tokens"], 140)

        # Call 2
        agent.process_reply(self.context, "אגיע בזמן")
        self.assertEqual(agent.total_calls, 2)
        self.assertEqual(agent.total_prompt_tokens, 240)
        self.assertEqual(agent.total_completion_tokens, 50)
        self.assertEqual(agent.total_cached_tokens, 100)
        self.assertEqual(agent.last_call_usage["prompt_tokens"], 100)

        summary = agent.get_usage_summary()
        self.assertEqual(summary["total_calls"], 2)
        self.assertEqual(summary["total_prompt_tokens"], 240)
        self.assertEqual(summary["total_completion_tokens"], 50)
        self.assertEqual(summary["total_cached_tokens"], 100)
        self.assertEqual(summary["total_tokens"], 290)

        # Cost calculation check:
        # non_cached_prompt = 240 - 100 = 140
        # input_cost = (140 / 1e6) * 0.15 = 0.000021
        # cached_cost = (100 / 1e6) * 0.075 = 0.0000075
        # output_cost = (50 / 1e6) * 0.60 = 0.000030
        expected_cost = round(
            (140 / 1e6) * 0.15 + (100 / 1e6) * 0.075 + (50 / 1e6) * 0.60, 6
        )
        self.assertEqual(agent.estimate_cost_usd(), expected_cost)

    def test_dialogue_agent_stub_mode_usage(self):
        """Verify that stub_mode tracks calls and zero tokens without cost."""
        agent = DialogueAgent(stub_mode=True)
        agent.create_opening_message(self.candidate, "גן שקד", "2026-11-22", "08:00-14:00")
        agent.process_reply(self.context, "אגיע")

        summary = agent.get_usage_summary()
        self.assertEqual(summary["total_calls"], 2)
        self.assertEqual(summary["total_prompt_tokens"], 0)
        self.assertEqual(summary["total_completion_tokens"], 0)
        self.assertEqual(summary["total_cached_tokens"], 0)
        self.assertEqual(agent.estimate_cost_usd(), 0.0)

    @patch("source.dialogue_agent._get_llm_client")
    def test_task_specific_model_tiering(self, mock_get_client):
        """Verify model tiering environment variables and fallbacks."""
        mock_response = MagicMock()
        mock_response.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    parsed=ReplyExtractionSchema(status="CONFIRMED", arrival_time=None, notes="אישור"),
                    content='{"status": "CONFIRMED", "arrival_time": null, "notes": "אישור"}',
                ),
                logprobs=None,
            )
        ]
        mock_response.usage = None
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response
        mock_client.chat.completions.parse.return_value = mock_response
        mock_get_client.return_value = mock_client

        # 1. Fallback to base model when tiering env vars are not set
        with patch.dict(os.environ, {"OPENAI_MODEL": "base-model-test"}, clear=False):
            if "OPENAI_OUTREACH_MODEL" in os.environ:
                del os.environ["OPENAI_OUTREACH_MODEL"]
            if "OPENAI_CLASSIFIER_MODEL" in os.environ:
                del os.environ["OPENAI_CLASSIFIER_MODEL"]

            self.assertEqual(_resolve_outreach_model(), "base-model-test")
            self.assertEqual(_resolve_classifier_model(), "base-model-test")

            generate_outreach_message(self.candidate, "גן שקד", "2026-11-22", "08:00-14:00")
            call1_model = mock_client.chat.completions.create.call_args[1]["model"]
            self.assertEqual(call1_model, "base-model-test")

        # 2. Distinct model tiering for outreach vs classification
        with patch.dict(
            os.environ,
            {
                "OPENAI_MODEL": "base-model-test",
                "OPENAI_OUTREACH_MODEL": "strong-outreach-model",
                "OPENAI_CLASSIFIER_MODEL": "fast-classifier-model",
            },
            clear=False,
        ):
            self.assertEqual(_resolve_outreach_model(), "strong-outreach-model")
            self.assertEqual(_resolve_classifier_model(), "fast-classifier-model")

            generate_outreach_message(self.candidate, "גן שקד", "2026-11-22", "08:00-14:00")
            call2_model = mock_client.chat.completions.create.call_args[1]["model"]
            self.assertEqual(call2_model, "strong-outreach-model")

            confirm_arrival_dialogue(self.context, "אגיע בזמן")
            call3_model = mock_client.chat.completions.parse.call_args[1]["model"]
            self.assertEqual(call3_model, "fast-classifier-model")

    def test_pydantic_schema_validation(self):
        """Verify ReplyExtractionSchema validates allowed categories and rejects invalid ones."""
        # Allowed statuses
        for valid_status in ("CONFIRMED", "DECLINED", "CONDITIONAL"):
            schema = ReplyExtractionSchema(
                status=valid_status,
                arrival_time="08:30" if valid_status == "CONDITIONAL" else None,
                notes="תשובה תקינה",
            )
            self.assertEqual(schema.status, valid_status)

        # Invalid status should raise ValidationError
        with self.assertRaises(ValidationError):
            ReplyExtractionSchema(
                status="MAYBE",  # Not in Literal
                arrival_time=None,
                notes="אולי אגיע",
            )

    def test_logprobs_confidence_in_json(self):
        """Verify _extract_status_confidence and _extract_status_alternatives handle JSON-wrapped tokens."""
        # Tokens as generated in JSON structured output
        token_items = [
            SimpleNamespace(token='{\n  "status": "', logprob=-0.01),
            SimpleNamespace(
                token='CONFIRMED',
                logprob=-0.08,
                top_logprobs=[
                    SimpleNamespace(token='"CONFIRMED"', logprob=-0.08),
                    SimpleNamespace(token='"CONDITIONAL"', logprob=-2.7),
                    SimpleNamespace(token='"DECLINED"', logprob=-4.5),
                ],
            ),
            SimpleNamespace(token='",\n  "arrival_time": null\n}', logprob=-0.001),
        ]
        choice = SimpleNamespace(logprobs=SimpleNamespace(content=token_items))

        conf = _extract_status_confidence(choice)
        self.assertIsNotNone(conf)
        self.assertAlmostEqual(conf, round(math.exp(-0.08), 4), places=4)

        alts = _extract_status_alternatives(choice)
        self.assertEqual(len(alts), 3)
        self.assertEqual(alts[0][0], "CONFIRMED")
        self.assertEqual(alts[1][0], "CONDITIONAL")
        self.assertEqual(alts[2][0], "DECLINED")

    @patch("source.dialogue_agent._get_llm_client")
    def test_confirm_arrival_fallback_to_create(self, mock_get_client):
        """Verify graceful fallback to client.chat.completions.create if .parse raises an error."""
        mock_response = MagicMock()
        mock_response.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    content='{"status": "CONDITIONAL", "arrival_time": "08:30", "notes": "הסייעת תגיע ב-08:30"}'
                ),
                logprobs=None,
            )
        ]
        mock_response.usage = SimpleNamespace(
            prompt_tokens=90,
            completion_tokens=25,
            prompt_tokens_details=None,
        )

        mock_client = MagicMock()
        # Simulate local Ollama or unsupported server raising on parse
        mock_client.chat.completions.parse.side_effect = Exception("Ollama endpoint does not support structured outputs")
        mock_client.chat.completions.create.return_value = mock_response
        mock_get_client.return_value = mock_client

        result = confirm_arrival_dialogue(
            context=self.context,
            candidate_reply="אגיע ב-08:30",
            stub_mode=False,
        )

        # Both parse and create should have been invoked (attempted parse, fell back to create)
        mock_client.chat.completions.parse.assert_called_once()
        mock_client.chat.completions.create.assert_called_once()

        self.assertEqual(result.willingness, "CONDITIONAL")
        self.assertEqual(result.arrival_time, "08:30")
        self.assertIn("08:30", result.notes)

    def test_enforce_deterministic_constraints_override_confirmed_with_arrival_time(self):
        """Verify _enforce_deterministic_constraints overrides CONFIRMED + '8:30' into CONDITIONAL + '08:30'."""
        # Case 1: CONFIRMED with late arrival time "8:30" must be overridden to CONDITIONAL and "08:30"
        c1 = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time="8:30",
            notes="הסייעת אישרה אך מגיעה ב-8:30",
        )
        res1 = _enforce_deterministic_constraints(c1)
        self.assertEqual(res1.willingness, "CONDITIONAL")
        self.assertEqual(res1.arrival_time, "08:30")

        # Case 2: CONFIRMED with normalized late arrival time "09:15"
        c2 = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time="09:15",
            notes="מגיעה ב-09:15",
        )
        res2 = _enforce_deterministic_constraints(c2)
        self.assertEqual(res2.willingness, "CONDITIONAL")
        self.assertEqual(res2.arrival_time, "09:15")

        # Case 3: CONFIRMED without arrival_time remains CONFIRMED
        c3 = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="אישרה הגעה מלאה",
        )
        res3 = _enforce_deterministic_constraints(c3)
        self.assertEqual(res3.willingness, "CONFIRMED")
        self.assertIsNone(res3.arrival_time)

    def test_enforce_deterministic_constraints_sanitize_invalid_arrival_time(self):
        """Verify invalid/out-of-range arrival_time strings are sanitized to None."""
        invalid_cases = ["NONE", "invalid", "25:00", "08:65", "noon", "8-30", ""]
        for bad_time in invalid_cases:
            c = ExtractedConstraints(
                willingness="CONFIRMED",
                arrival_time=bad_time,
                notes="תשובה עם שעה לא תקינה",
            )
            res = _enforce_deterministic_constraints(c)
            self.assertIsNone(
                res.arrival_time,
                f"Expected arrival_time to be None for input '{bad_time}'",
            )
            # Since arrival_time is None, CONFIRMED is preserved
            self.assertEqual(res.willingness, "CONFIRMED")

    @patch("source.dialogue_agent._get_llm_client")
    def test_continue_conversation_grounding_constraint(self, mock_get_client):
        """Verify continue_conversation injects anti-hallucination grounding constraint in system prompt."""
        mock_response = MagicMock()
        mock_response.choices = [
            SimpleNamespace(
                message=SimpleNamespace(
                    content="היי חן, לגבי חניה אבדוק מול הרכזת ואחזור אלייך."
                )
            )
        ]
        mock_response.usage = SimpleNamespace(
            prompt_tokens=110,
            completion_tokens=20,
            prompt_tokens_details=None,
        )

        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = mock_response
        mock_get_client.return_value = mock_client

        reply = continue_conversation(
            context=self.context,
            candidate_message="יש חניה צמודה לגן?",
            stub_mode=False,
        )

        self.assertIn("חניה", reply)
        mock_client.chat.completions.create.assert_called_once()
        call_kwargs = mock_client.chat.completions.create.call_args[1]
        messages = call_kwargs["messages"]

        system_message = messages[0]
        self.assertEqual(system_message["role"], "system")
        system_content = system_message["content"]

        expected_grounding = (
            "Answer ONLY using facts explicitly provided in the shift context. "
            "Never invent or guess missing details (such as parking, pay rates, or gate codes). "
            "If the substitute asks about something not in the context, politely state in Hebrew "
            "that you will check with the coordinator and get back to her."
        )
        self.assertIn(expected_grounding, system_content)

    def test_dialogue_agent_continue_conversation_stub_mode(self):
        """Verify DialogueAgent.continue_conversation in stub mode operates deterministically and records usage."""
        agent = DialogueAgent(stub_mode=True)
        self.assertEqual(agent.total_calls, 0)

        reply = agent.continue_conversation(
            context=self.context,
            candidate_message="מה הכתובת המדויקת של הגן?",
        )

        self.assertIn("חן כהן", reply)
        self.assertIn("Gan Shaked", reply)
        self.assertIn("אבדוק עם הרכזת", reply)
        self.assertEqual(agent.total_calls, 1)
        self.assertEqual(agent.get_usage_summary()["total_calls"], 1)


if __name__ == "__main__":
    unittest.main()
```

## tests/test_e2e_dashboard.py

```python
# -*- coding: utf-8 -*-
"""Comprehensive End-to-End & Policy Regression Suite for the Kindergarten Substitute Agent."""

import importlib
import pathlib
import unittest

import source.dashboard as db
import source.data_store as ds
from source.dialogue_agent import DialogueContext


class TestKindergartenDashboardE2E(unittest.TestCase):
    def setUp(self):
        importlib.reload(ds)
        importlib.reload(db)
        self.candidate = "חן כהן"
        self.garden = "גן שקד"
        self.date = "2026-12-01"
        self.hours = "08:00-14:00"
        db._ensure_dashboard_shift_open(self.garden, self.date, self.hours)
        self.ctx = DialogueContext(
            candidate_name=self.candidate,
            garden_name=self.garden,
            shift_date=self.date,
            shift_hours=self.hours,
        )

    def _send_turn(self, message, ctx=None):
        active_ctx = ctx or self.ctx
        extracted = db._simulate_stub_classification(message)
        reply = db._compose_bot_reply(active_ctx, message, extracted, stub_mode=True)
        return extracted, reply

    # ------------------------------------------------------------------
    # 1. Real-Time Tool Calling & Topic-Aware Escalation
    # ------------------------------------------------------------------
    def test_topic_aware_address_and_parking(self):
        ext, reply = self._send_turn("איפה הגן נמצא ויש חניה?")
        self.assertEqual(ext.willingness, "PENDING")
        self.assertIn("כתובת:", reply)
        self.assertIn("חניה:", reply)
        self.assertNotIn("תעריף", reply)
        self.assertNotIn("ASSIGNED", reply)

    def test_topic_aware_staff_and_wage(self):
        ext, reply = self._send_turn("מי הצוות הקבוע בגן ומה השכר?")
        self.assertEqual(ext.willingness, "PENDING")
        self.assertIn("צוות קבוע:", reply)
        self.assertIn("תעריף שעתי:", reply)

    def test_missing_info_escalates_cleanly(self):
        ext, reply = self._send_turn("יש מיקרוגל לחמם אוכל בצוות?")
        self.assertEqual(ext.willingness, "PENDING")
        self.assertIn("לא מופיע", reply)
        self.assertIn("ESC-", reply)
        self.assertNotIn("רחוב הזית", reply)

    # ------------------------------------------------------------------
    # 2. Deterministic Business Policies & Boundary Values
    # ------------------------------------------------------------------
    def test_delay_within_30_minutes_auto_assigns(self):
        ext, reply = self._send_turn("יכולה להגיע ב-08:20")
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "08:20")
        self.assertIn("שיבצתי", reply)

    def test_boundary_exact_30_minutes_auto_assigns(self):
        ext, reply = self._send_turn("אוכל להגיע ב-08:30")
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "08:30")
        self.assertIn("שיבצתי", reply)

    def test_boundary_31_minutes_blocks_auto_assign(self):
        ext, reply = self._send_turn("אגיע ב-08:31")
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "08:31")
        self.assertNotIn("שיבצתי", reply)
        self.assertIn("אישור רכזת", reply)

    def test_attached_preposition_delay_45_minutes_blocks(self):
        ext, reply = self._send_turn("יכולה להגיע ב08:45")
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "08:45")
        self.assertNotIn("שיבצתי", reply)
        self.assertIn("אישור רכזת", reply)

    def test_on_time_exact_conditional_auto_assigns(self):
        ext, reply = self._send_turn("אגיע ב-08:00")
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "08:00")
        self.assertIn("שיבצתי", reply)

    def test_outside_shift_hours_prompts_for_earlier(self):
        db._ensure_dashboard_shift_open("גן רימון", self.date, self.hours)
        rimon_ctx = DialogueContext(
            candidate_name=self.candidate,
            garden_name="גן רימון",
            shift_date=self.date,
            shift_hours=self.hours,
        )
        ext, reply = self._send_turn("אגיע ב-15:00", ctx=rimon_ctx)
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "15:00")
        self.assertNotIn("שיבצתי", reply)
        self.assertIn("מוקדם יותר", reply)

    # ------------------------------------------------------------------
    # 3. Safety Gates & Hebrew NLP Edge Cases
    # ------------------------------------------------------------------
    def test_unambiguous_confirmations_assign(self):
        for idx, phrase in enumerate(["מאשרת", "יכולה", "מעדכנת שאגיע"]):
            with self.subTest(phrase=phrase):
                importlib.reload(ds)
                db._ensure_dashboard_shift_open(self.garden, self.date, self.hours)
                cand = f"סייעת בדיקה {idx}"
                c_ctx = DialogueContext(
                    candidate_name=cand,
                    garden_name=self.garden,
                    shift_date=self.date,
                    shift_hours=self.hours,
                )
                ext, reply = self._send_turn(phrase, ctx=c_ctx)
                self.assertEqual(ext.willingness, "CONFIRMED")
                self.assertIn("שיבצתי", reply)

    def test_polite_fillers_stay_pending(self):
        for phrase in ["תודה", "סבבה"]:
            with self.subTest(phrase=phrase):
                ext, reply = self._send_turn(phrase)
                self.assertEqual(ext.willingness, "PENDING")
                self.assertIn("בשמחה", reply)
                self.assertNotIn("שיבצתי", reply)

    def test_hesitation_safety_gates_block_assignment(self):
        hesitations = [
            "היי אני עוד לא יודעת אם יכולה",
            "לא בטוחה שאגיע בזמן",
            "אולי אגיע ב-08:15",
            "אבדוק אם אספיק ל-08:20",
        ]
        for phrase in hesitations:
            with self.subTest(phrase=phrase):
                ext, reply = self._send_turn(phrase)
                self.assertEqual(ext.willingness, "PENDING")
                self.assertNotIn("שיבצתי", reply)

    def test_question_with_time_answers_question_first(self):
        ext, reply = self._send_turn("יש חניה? כי אם כן אוכל להגיע ב-08:15")
        self.assertEqual(ext.willingness, "PENDING")
        self.assertIn("חניה:", reply)
        self.assertNotIn("שיבצתי", reply)

    def test_explicit_and_short_declines(self):
        for phrase in ["לצערי לא אוכל מחר", "לא", "ממש לא", "אוותר הפעם"]:
            with self.subTest(phrase=phrase):
                ext, reply = self._send_turn(phrase)
                self.assertEqual(ext.willingness, "DECLINED")
                self.assertNotIn("שיבצתי", reply)

    def test_spoken_hebrew_clock_phrases(self):
        ext_half, reply_half = self._send_turn("אוכל להגיע בשמונה וחצי")
        self.assertEqual(ext_half.willingness, "CONDITIONAL")
        self.assertEqual(ext_half.arrival_time, "08:30")
        self.assertIn("שיבצתי", reply_half)

        importlib.reload(ds)
        db._ensure_dashboard_shift_open(self.garden, self.date, self.hours)
        ext_q, reply_q = self._send_turn("אגיע ברבע לתשע")
        self.assertEqual(ext_q.willingness, "CONDITIONAL")
        self.assertEqual(ext_q.arrival_time, "08:45")
        self.assertNotIn("שיבצתי", reply_q)
        self.assertIn("אישור רכזת", reply_q)

    # ------------------------------------------------------------------
    # 4. Multi-Turn Flows, Double-Booking & Dynamic State
    # ------------------------------------------------------------------
    def test_multiturn_info_then_confirm(self):
        ext1, rep1 = self._send_turn("יש ילדים עם אלרגיות בגן?")
        self.assertEqual(ext1.willingness, "PENDING")
        self.assertIn("הערות מיוחדות:", rep1)
        self.assertNotIn("שיבצתי", rep1)

        ext2, rep2 = self._send_turn("מעולה, תודה! מאשרת הגעה")
        self.assertEqual(ext2.willingness, "CONFIRMED")
        self.assertIn("שיבצתי", rep2)

    def test_multiturn_out_of_hours_then_valid_adjustment(self):
        ext1, rep1 = self._send_turn("אגיע ב-15:00")
        self.assertEqual(ext1.willingness, "CONDITIONAL")
        self.assertIn("מוקדם יותר", rep1)

        ext2, rep2 = self._send_turn("טוב, אסתדר להגיע ב-08:25")
        self.assertEqual(ext2.willingness, "CONDITIONAL")
        self.assertEqual(ext2.arrival_time, "08:25")
        self.assertIn("שיבצתי", rep2)

    def test_multiturn_out_of_hours_then_short_refusal(self):
        _, rep1 = self._send_turn("אוכל להגיע רק ב-15:00")
        self.assertIn("מוקדם יותר", rep1)

        ext2, rep2 = self._send_turn("לא")
        self.assertEqual(ext2.willingness, "DECLINED")
        self.assertNotIn("שיבצתי", rep2)

    def test_multiturn_known_wage_then_unknown_travel_escalation(self):
        ext1, rep1 = self._send_turn("כמה משלמים לשעה?")
        self.assertEqual(ext1.willingness, "PENDING")
        self.assertIn("תעריף שעתי:", rep1)

        ext2, rep2 = self._send_turn("ויש החזר נסיעות?")
        self.assertEqual(ext2.willingness, "PENDING")
        self.assertIn("ESC-", rep2)

    def test_double_booking_is_blocked(self):
        _, rep_first = self._send_turn("מאשרת")
        self.assertIn("שיבצתי", rep_first)

        second_ctx = DialogueContext(
            candidate_name="נועה לוי",
            garden_name=self.garden,
            shift_date=self.date,
            shift_hours=self.hours,
        )
        _, rep_second = self._send_turn("מאשרת", ctx=second_ctx)
        self.assertNotIn("שיבצתי", rep_second)

    def test_dynamic_custom_shift_hours(self):
        custom_hours = "10:00-16:00"
        db._ensure_dashboard_shift_open("גן רימון", "2026-12-05", custom_hours)
        custom_ctx = DialogueContext(
            candidate_name=self.candidate,
            garden_name="גן רימון",
            shift_date="2026-12-05",
            shift_hours=custom_hours,
        )
        ext, reply = self._send_turn("אגיע ב-10:20", ctx=custom_ctx)
        self.assertEqual(ext.willingness, "CONDITIONAL")
        self.assertEqual(ext.arrival_time, "10:20")
        self.assertIn("שיבצתי", reply)

    def test_ssot_garden_dropdown_in_dashboard_source(self):
        src = pathlib.Path("source/dashboard.py").read_text(encoding="utf-8")
        self.assertIn("<select", src)
        self.assertIn("גן שקד", src)
        self.assertIn("גן רימון", src)

    def test_empty_and_emoji_inputs_do_not_crash(self):
        for raw_msg in ["   ", "🤔"]:
            with self.subTest(raw_msg=raw_msg):
                ext, reply = self._send_turn(raw_msg)
                self.assertEqual(ext.willingness, "PENDING")
                self.assertTrue(len(reply) > 0)
                self.assertNotIn("שיבצתי", reply)


if __name__ == "__main__":
    unittest.main()
```

## tests/test_end_to_end_pipeline.py

```python
import unittest

from source.data_store import LiveDataStore, set_default_store
from source.outreach_manager import (
    dispatch_absence_pipeline,
    process_candidate_whatsapp_reply,
)


class TestEndToEndPipeline(unittest.TestCase):
    def setUp(self) -> None:
        self.store = LiveDataStore(json_path=None)
        set_default_store(self.store)

    def test_auto_rank_top3_outreach_and_first_confirm_wins(self) -> None:
        # 1. Coordinator reports absence -> auto-ranking + Top-3 WhatsApp outreach happen immediately
        pipeline_res = dispatch_absence_pipeline(
            garden_name="גן שקד",
            shift_date="2026-12-02",  # Wednesday (רביעי)
            start_time="08:00",
            end_time="14:00",
            absent_staff_member="דנה אברהם (סייעת קבועה)",
            requirements=["עזרה ראשונה", "חינוך מיוחד"],
        )

        absence = pipeline_res["absence"]
        threads = pipeline_res["outreach_threads"]

        self.assertEqual(absence["status"], "IN_PROGRESS")
        self.assertEqual(len(threads), 3)
        self.assertEqual([t["rank"] for t in threads], [1, 2, 3])

        # 2. Candidate #2 replies positively first ("כן, אני מאשרת הגעה בזמן!")
        second_thread = threads[1]
        reply_res = process_candidate_whatsapp_reply(
            thread_id=second_thread["thread_id"],
            reply_text="כן, אני מאשרת הגעה בזמן!",
        )

        self.assertEqual(reply_res["action"], "ASSIGNED")
        self.assertEqual(reply_res["thread"]["status"], "CONFIRMED_ASSIGNED")

        # 3. Verify shift & absence are FILLED with candidate #2
        shift = self.store.get_shift("גן שקד", "2026-12-02")
        self.assertIsNotNone(shift)
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], second_thread["candidate_name"])

        updated_absence = self.store.list_absence_requests()[0]
        self.assertEqual(updated_absence["status"], "FILLED")
        self.assertEqual(updated_absence["assigned_candidate_name"], second_thread["candidate_name"])

        # 4. Verify the other 2 contacted candidates were closed & double-booking is blocked
        all_threads = self.store.list_outreach_threads(absence["ticket_code"])
        closed_threads = [t for t in all_threads if t["thread_id"] != second_thread["thread_id"]]
        self.assertTrue(all(t["status"] == "CLOSED_FILLED" for t in closed_threads))

        # Even if candidate #1 tries to confirm afterwards, she cannot overwrite the assignment
        late_reply = process_candidate_whatsapp_reply(
            thread_id=threads[0]["thread_id"],
            reply_text="גם אני מאשרת!",
        )
        self.assertEqual(late_reply["action"], "ALREADY_FILLED")
        self.assertEqual(
            self.store.get_shift("גן שקד", "2026-12-02")["assigned_candidate"],
            second_thread["candidate_name"],
        )

        # 5. Verify coordinator notification was emitted
        notifications = self.store.list_notifications(unread_only=True)
        self.assertEqual(len(notifications), 1)
        self.assertIn(second_thread["candidate_name"], notifications[0]["message"])


if __name__ == "__main__":
    unittest.main()
```

## tests/test_evaluation.py

```python
import unittest
from unittest.mock import MagicMock

from source.evaluate_agent import (
    REQUIRED_CATEGORIES,
    evaluate_classification,
    evaluate_free_text_response,
    load_eval_dataset,
    validate_no_prompt_leakage,
)
from source.models import ExtractedConstraints


class TestEvaluationSuite(unittest.TestCase):
    def test_load_dataset_covers_all_categories(self):
        dataset = load_eval_dataset("evals/eval_dataset.json")
        cases = dataset["classification_cases"]
        self.assertGreaterEqual(len(cases), 12)

        present_categories = {c["category"] for c in cases}
        for required in REQUIRED_CATEGORIES:
            self.assertIn(required, present_categories)

    def test_no_prompt_leakage_passes_on_project_dataset(self):
        dataset = load_eval_dataset("evals/eval_dataset.json")
        validate_no_prompt_leakage(dataset, "source/dialogue_agent.py")

    def test_no_prompt_leakage_raises_on_overlap(self):
        with open("source/dialogue_agent.py", "r", encoding="utf-8-sig") as f:
            source_lines = [line.strip() for line in f if len(line.strip()) > 15]
        self.assertTrue(len(source_lines) > 0)

        leaked_dataset = {
            "classification_cases": [
                {
                    "id": "leak_test",
                    "category": "regression",
                    "candidate_reply": source_lines[0],
                    "expected_status": "CONFIRMED",
                    "expected_arrival_time": None,
                }
            ]
        }
        with self.assertRaises(ValueError):
            validate_no_prompt_leakage(leaked_dataset, "source/dialogue_agent.py")

    def test_evaluate_classification_metrics_and_failures(self):
        mock_agent = MagicMock()
        mock_agent.get_usage_summary.return_value = {"total_calls": 3, "total_tokens": 150}
        mock_agent.estimate_cost_usd.return_value = 0.00012

        mock_agent.process_reply.side_effect = [
            ExtractedConstraints(willingness="CONFIRMED", arrival_time=None, notes="מגיעה", confidence=0.95),
            ExtractedConstraints(willingness="CONFIRMED", arrival_time="08:30", notes="מאחרת", confidence=0.70),
            ExtractedConstraints(willingness="DECLINED", arrival_time=None, notes="לא יכולה", confidence=0.92),
        ]

        sample_cases = [
            {
                "id": "c1",
                "category": "common",
                "candidate_reply": "באה בזמן",
                "expected_status": "CONFIRMED",
                "expected_arrival_time": None,
            },
            {
                "id": "c2",
                "category": "misleading",
                "candidate_reply": "אבוא ב-08:30",
                "expected_status": "CONDITIONAL",
                "expected_arrival_time": "08:30",
            },
            {
                "id": "c3",
                "category": "common",
                "candidate_reply": "לא אוכל מחר",
                "expected_status": "DECLINED",
                "expected_arrival_time": None,
            },
        ]

        report = evaluate_classification(mock_agent, sample_cases)
        self.assertEqual(report["total_cases"], 3)
        self.assertEqual(report["status_correct"], 2)
        self.assertEqual(report["exact_match_count"], 2)
        self.assertAlmostEqual(report["status_accuracy"], 0.6667, places=4)
        self.assertEqual(report["low_confidence_count"], 1)
        self.assertEqual(len(report["failures"]), 1)
        self.assertEqual(report["failures"][0]["id"], "c2")

    def test_evaluate_free_text_response(self):
        good_msg = "היי חן! נשמח לעזרתך מחר בגן שקד בין השעות 08:00-14:00. תוכלי להגיע?"
        good_report = evaluate_free_text_response(
            good_msg,
            required_terms=["גן שקד", "08:00"],
            forbidden_terms=["חניה חינם", "בונוס"],
        )
        self.assertTrue(good_report["passed"])

        bad_msg = "היי! יש חניה חינם ליד הגן, נשמח לראותך."
        bad_report = evaluate_free_text_response(
            bad_msg,
            required_terms=["גן שקד", "08:00"],
            forbidden_terms=["חניה חינם"],
        )
        self.assertFalse(bad_report["passed"])
        self.assertIn("גן שקד", bad_report["missing_required_terms"])
        self.assertIn("חניה חינם", bad_report["found_forbidden_terms"])


if __name__ == "__main__":
    unittest.main()
```

## tests/test_mvp_infrastructure.py

```python
"""Permanent infrastructure test suite covering Steps 1-4 stabilization upgrades."""

import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from source import data_store, outreach_manager
from source.data_store import LiveDataStore, set_default_store
from source.database import DatabaseGateway
from source.models import AbsenceRequest, CandidateMatch, GardenDistance, Substitute
from source.ranking_engine import HeuristicRankingEngine
from source.substitute_dialogue import ExtractedConstraints
from source.tools import rank_candidates_for_absence, rerank_confirmed_candidates


class TestMVPInfrastructure(unittest.TestCase):
    """End-to-end tests for SQLite schema/filtering, certification ranking, AI outreach, and Stage 5 reranking."""

    def setUp(self) -> None:
        self._previous_store = data_store.get_default_store()
        self.store = LiveDataStore(json_path=None)
        set_default_store(self.store)

    def tearDown(self) -> None:
        set_default_store(self._previous_store)

    # ------------------------------------------------------------------
    # Test 1: SQLite schema columns, legacy migration & SQL hour filtering
    # ------------------------------------------------------------------
    def test_database_schema_has_hours_columns_and_filters_by_hours_in_sql(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "legacy_test.db")
            # Seed a legacy DB missing available_start/available_end to verify safe migration
            conn = sqlite3.connect(db_path)
            conn.execute(
                """
                CREATE TABLE substitutes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    first_name TEXT NOT NULL,
                    last_name TEXT NOT NULL,
                    city TEXT,
                    neighborhood TEXT,
                    age INTEGER,
                    experience_years INTEGER NOT NULL,
                    certifications TEXT,
                    phone_number TEXT DEFAULT '',
                    available_days TEXT
                )
                """
            )
            conn.commit()
            conn.close()

            gw = DatabaseGateway(db_path)
            conn = gw.get_connection()
            columns = {
                row[1] for row in conn.execute("PRAGMA table_info(substitutes)").fetchall()
            }
            conn.close()
            self.assertIn("available_start", columns)
            self.assertIn("available_end", columns)

            full_day_sub = Substitute(
                first_name="חן",
                last_name="כהן",
                city="ירושלים",
                neighborhood="רחביה",
                age=29,
                experience_years=5,
                certifications=["עזרה ראשונה"],
                phone_number="050-1111111",
                available_days=["ראשון"],
                available_start="07:30",
                available_end="15:00",
            )
            short_day_sub = Substitute(
                first_name="נועה",
                last_name="ישראלי",
                city="ירושלים",
                neighborhood="בקעה",
                age=24,
                experience_years=3,
                certifications=[],
                phone_number="050-5555555",
                available_days=["ראשון"],
                available_start="09:00",
                available_end="13:00",
            )
            gw.save_substitute(full_day_sub)
            gw.save_substitute(short_day_sub)
            gw.save_distances(
                [
                    GardenDistance(full_day_sub.id, "גן אלון", 2.0),
                    GardenDistance(short_day_sub.id, "גן אלון", 1.0),
                ]
            )

            unfiltered = gw.get_candidates_for_garden("Gan Alon", "2026-11-22")
            self.assertEqual(len(unfiltered), 2)

            filtered = gw.get_candidates_for_garden(
                "Gan Alon", "2026-11-22", start_time="08:00", end_time="14:00"
            )
            self.assertEqual(len(filtered), 1)
            self.assertEqual(filtered[0].substitute_id, full_day_sub.id)
            self.assertEqual(filtered[0].available_start, "07:30")
            self.assertEqual(filtered[0].available_end, "15:00")

    # ------------------------------------------------------------------
    # Test 2: Certification bonus & Hebrew exclusion reasons
    # ------------------------------------------------------------------
    def test_ranking_engine_certification_bonus_and_tools_exclusions(self) -> None:
        engine = HeuristicRankingEngine()
        cand_with_certs = CandidateMatch(
            substitute_id=1,
            first_name="חן",
            last_name="כהן",
            city="ירושלים",
            neighborhood="רחביה",
            experience_years=4,
            certifications=["עזרה ראשונה", "חינוך מיוחד"],
            distance_km=2.0,
        )
        cand_no_certs = CandidateMatch(
            substitute_id=2,
            first_name="מיכל",
            last_name="לוי",
            city="ירושלים",
            neighborhood="תלפיות",
            experience_years=5,
            certifications=[],
            distance_km=2.0,
        )

        # Without requirements: 5*10 - 4 = 46 > 4*10 - 4 = 36
        self.assertEqual(engine.calculate_score(cand_with_certs), 36.0)
        self.assertEqual(engine.calculate_score(cand_no_certs), 46.0)

        # With matching certifications (+15 each): 36 + 30 = 66 > 46
        req = AbsenceRequest(
            garden_name="גן שקד",
            date="2026-12-02",
            start_time="08:00",
            end_time="14:00",
            requirements=["עזרה ראשונה", "חינוך מיוחד"],
        )
        ranked = engine.rank_candidates([cand_no_certs, cand_with_certs], req)
        self.assertEqual(ranked[0].candidate.substitute_id, 1)
        self.assertEqual(ranked[0].score, 66.0)
        self.assertEqual(ranked[0].breakdown["certification_bonus"], 30.0)

        # Tools Stage 3 ranking includes certification_bonus and Hebrew exclusion reasons
        result = rank_candidates_for_absence(
            garden_name="גן שקד",
            shift_date="2026-11-22",  # Sunday: מיכל לוי already assigned at גן רימון; נועה off
            start_time="08:00",
            end_time="14:00",
            requirements=["עזרה ראשונה", "חינוך מיוחד"],
        )
        self.assertEqual(result["day_of_week"], "ראשון")
        self.assertGreaterEqual(len(result["ranked_candidates"]), 1)
        top = result["ranked_candidates"][0]
        self.assertGreater(top["breakdown"]["certification_bonus"], 0.0)

        excluded_by_name = {
            item["candidate_name"]: item["reason"]
            for item in result["excluded_candidates"]
        }
        self.assertIn("מיכל לוי", excluded_by_name)
        self.assertIn("גן רימון", excluded_by_name["מיכל לוי"])
        self.assertIn("נועה ישראלי", excluded_by_name)
        self.assertIn("ראשון", excluded_by_name["נועה ישראלי"])

    # ------------------------------------------------------------------
    # Test 3: Multi-turn DialogueContext & low-confidence safety gate
    # ------------------------------------------------------------------
    def test_outreach_uses_multiturn_context_and_escalates_low_confidence(self) -> None:
        with patch.object(
            outreach_manager,
            "draft_shift_invitation",
            return_value="הודעת פתיחה מותאמת מ-AI",
        ) as mock_draft:
            pipeline = outreach_manager.dispatch_absence_pipeline(
                garden_name="גן שקד",
                shift_date="2026-12-02",
                start_time="08:00",
                end_time="14:00",
                use_llm=True,
            )
            self.assertEqual(mock_draft.call_count, 3)

        thread = pipeline["outreach_threads"][0]
        thread_id = thread["thread_id"]

        # First turn: candidate asks a question -> recorded in chat_history
        pending_q = ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes="שאלה על חניה",
            confidence=0.95,
        )
        with patch.object(
            outreach_manager, "classify_substitute_reply", return_value=pending_q
        ), patch.object(
            outreach_manager,
            "generate_tool_aware_reply",
            return_value="יש חניה חינם ברחוב הסמוך. האם תרצי לאשר?",
        ):
            q_res = outreach_manager.process_candidate_whatsapp_reply(
                thread_id=thread_id,
                reply_text="יש חניה ליד הגן?",
                use_llm=True,
            )
            self.assertEqual(q_res["action"], "QUESTION_ANSWERED")

        # Second turn: low-confidence (< 0.85) confirmation -> must ESCALATE and NOT assign
        low_conf_confirm = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="תשובה עמומה",
            confidence=0.72,
        )
        with patch.object(
            outreach_manager,
            "classify_substitute_reply",
            return_value=low_conf_confirm,
        ) as mock_classify:
            esc_res = outreach_manager.process_candidate_whatsapp_reply(
                thread_id=thread_id,
                reply_text="אוקיי נראה לי שכן",
                use_llm=True,
            )
            self.assertEqual(esc_res["action"], "ESCALATED")
            self.assertEqual(esc_res["thread"]["status"], "ESCALATED")
            self.assertEqual(esc_res["thread"]["confidence"], 0.72)

            passed_ctx = mock_classify.call_args[0][0]
            self.assertGreaterEqual(len(passed_ctx.chat_history), 3)
            self.assertEqual(passed_ctx.chat_history[0]["role"], "assistant")
            self.assertEqual(passed_ctx.chat_history[1]["role"], "user")
            self.assertEqual(passed_ctx.chat_history[2]["role"], "assistant")

        # Shift must remain OPEN (no premature assignment on low confidence)
        shift = self.store.get_shift("גן שקד", "2026-12-02")
        self.assertEqual(shift["status"], "OPEN")
        self.assertGreaterEqual(len(self.store.list_escalations()), 1)

    # ------------------------------------------------------------------
    # Test 4: Conditional delay persistence & Stage 5 rerank_confirmed_candidates
    # ------------------------------------------------------------------
    def test_conditional_delay_persists_and_rerank_reorders_candidates(self) -> None:
        pipeline = outreach_manager.dispatch_absence_pipeline(
            garden_name="גן שקד",
            shift_date="2026-12-02",  # Wednesday: #1 יעל גולן (86.4), #2 חן כהן (77.8)
            start_time="08:00",
            end_time="14:00",
            requirements=["עזרה ראשונה", "חינוך מיוחד"],
            use_llm=False,
        )
        absence_code = pipeline["absence"]["ticket_code"]
        threads = pipeline["outreach_threads"]
        yael_thread = threads[0]  # rank #1 initially (86.4)
        chen_thread = threads[1]  # rank #2 initially (77.8)

        # Conditional arrival at 08:25 -> 25 minutes delay persisted on the thread
        reply_res = outreach_manager.process_candidate_whatsapp_reply(
            thread_id=yael_thread["thread_id"],
            reply_text="כן, אוכל להגיע ב-08:25",
            use_llm=False,
        )
        self.assertEqual(reply_res["action"], "ASSIGNED")
        self.assertEqual(reply_res["thread"]["delay_minutes"], 25)
        self.assertEqual(reply_res["thread"]["arrival_time"], "08:25")

        # Simulate candidate #2 confirming on time (0 delay) to verify Stage 5 re-ranking order
        self.store.append_outreach_message(
            thread_id=chen_thread["thread_id"],
            sender="candidate",
            text="מאשרת הגעה בזמן",
            new_status="PENDING",
            extracted_constraints={
                "willingness": "CONFIRMED",
                "arrival_time": None,
                "delay_minutes": 0,
                "confidence": 0.98,
                "notes": "הגעה בזמן",
            },
        )

        reranked = rerank_confirmed_candidates(absence_code)
        self.assertEqual(reranked["absence_code"], absence_code)
        self.assertEqual(reranked["garden_name"], "גן שקד")
        self.assertEqual(reranked["shift_date"], "2026-12-02")

        items = reranked["reranked_candidates"]
        self.assertEqual(len(items), 2)
        # חן כהן (77.8, 0 min delay) now outranks יעל גולן (86.4 - 25*0.5 = 73.9)
        self.assertEqual(items[0]["full_name"], "חן כהן")
        self.assertEqual(items[0]["rank"], 1)
        self.assertEqual(items[0]["score"], 77.8)
        self.assertEqual(items[0]["delay_minutes"], 0)

        self.assertEqual(items[1]["full_name"], "יעל גולן")
        self.assertEqual(items[1]["rank"], 2)
        self.assertEqual(items[1]["arrival_time"], "08:25")
        self.assertEqual(items[1]["delay_minutes"], 25)
        self.assertEqual(items[1]["score"], 73.9)
        self.assertEqual(items[1]["breakdown"]["delay_penalty"], -12.5)


if __name__ == "__main__":
    unittest.main()
```

## tests/test_special_classifier.py

```python
"""Unit tests for the special-purpose Hugging Face NLI pre-classifier and fast-path routing."""

import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from source.models import DialogueContext, ExtractedConstraints
from source.special_classifier import (
    DEFAULT_HF_CLASSIFIER_MODEL,
    SpecialPurposeReplyClassifier,
)
from source.substitute_dialogue import classify_substitute_reply


class TestSpecialPurposeReplyClassifier(unittest.TestCase):
    """Test suite for SpecialPurposeReplyClassifier behavior and safety guards."""

    def test_missing_hf_token_disables_client_and_returns_none(self):
        with patch.dict(os.environ, {}, clear=True):
            classifier = SpecialPurposeReplyClassifier()
            self.assertIsNone(classifier.client)
            self.assertEqual(classifier.model, DEFAULT_HF_CLASSIFIER_MODEL)
            self.assertIsNone(classifier.try_fast_classify("בטח, אני מגיעה"))

    def test_empty_reply_returns_none_without_calling_client(self):
        mock_client = MagicMock()
        classifier = SpecialPurposeReplyClassifier(client=mock_client)
        self.assertIsNone(classifier.try_fast_classify(""))
        self.assertIsNone(classifier.try_fast_classify("   "))
        mock_client.zero_shot_classification.assert_not_called()

    def test_hybrid_safety_guard_routes_times_and_conditionals_to_none(self):
        mock_client = MagicMock()
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        guarded_replies = [
            "אגיע ב-08:30",
            "יכולה להגיע ב 9",
            "אולי מחר",
            "אשמח להגיע אבל צריך לבדוק",
            "רק אם זה לא מאוחר",
            "אגיע באיחור קל",
            "צריכה לצאת מוקדם",
        ]
        for reply in guarded_replies:
            result = classifier.try_fast_classify(reply)
            self.assertIsNone(result, f"Expected None for guarded reply: {reply!r}")

        mock_client.zero_shot_classification.assert_not_called()

    def test_high_confidence_confirmed_object_result(self):
        mock_client = MagicMock()
        mock_client.zero_shot_classification.return_value = SimpleNamespace(
            labels=["confirmed availability", "declined availability"],
            scores=[0.9624, 0.0376],
        )
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        result = classifier.try_fast_classify("בטח, מגיעה בשמחה!")
        self.assertIsNotNone(result)
        self.assertEqual(result.willingness, "CONFIRMED")
        self.assertIsNone(result.arrival_time)
        self.assertEqual(result.notes, "סווג אוטומטית (מודל ייעודי)")
        self.assertAlmostEqual(result.confidence, 0.9624, places=4)

        mock_client.zero_shot_classification.assert_called_once_with(
            "בטח, מגיעה בשמחה!",
            candidate_labels=["confirmed availability", "declined availability"],
            model=DEFAULT_HF_CLASSIFIER_MODEL,
        )

    def test_high_confidence_declined_list_of_items_result(self):
        mock_client = MagicMock()
        mock_client.zero_shot_classification.return_value = [
            SimpleNamespace(label="declined availability", score=0.96),
            SimpleNamespace(label="confirmed availability", score=0.04),
        ]
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        result = classifier.try_fast_classify("סליחה, אני חולה ולא אוכל להגיע")
        self.assertIsNotNone(result)
        self.assertEqual(result.willingness, "DECLINED")
        self.assertIsNone(result.arrival_time)
        self.assertEqual(result.notes, "סווג אוטומטית (מודל ייעודי)")
        self.assertAlmostEqual(result.confidence, 0.96, places=4)

    def test_high_confidence_dict_result(self):
        mock_client = MagicMock()
        mock_client.zero_shot_classification.return_value = {
            "labels": ["declined availability", "confirmed availability"],
            "scores": [0.93, 0.07],
        }
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        result = classifier.try_fast_classify("לא פנויה היום")
        self.assertIsNotNone(result)
        self.assertEqual(result.willingness, "DECLINED")
        self.assertAlmostEqual(result.confidence, 0.93, places=4)

    def test_low_confidence_returns_none(self):
        mock_client = MagicMock()
        mock_client.zero_shot_classification.return_value = SimpleNamespace(
            labels=["confirmed availability", "declined availability"],
            scores=[0.62, 0.38],
        )
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        result = classifier.try_fast_classify("נראה לי שכן")
        self.assertIsNone(result)

    def test_api_error_returns_none_gracefully(self):
        mock_client = MagicMock()
        mock_client.zero_shot_classification.side_effect = ConnectionError("HF offline")
        classifier = SpecialPurposeReplyClassifier(client=mock_client)

        self.assertIsNone(classifier.try_fast_classify("בטח שאגיע"))


class TestSpecialClassifierFacadeIntegration(unittest.TestCase):
    """Test fast-path routing and fallback inside substitute_dialogue.classify_substitute_reply."""

    def setUp(self) -> None:
        self.shift = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

    @patch("source.dialogue_agent.DialogueAgent")
    @patch("source.special_classifier.SpecialPurposeReplyClassifier")
    def test_fast_path_short_circuits_general_llm_when_enabled(
        self, mock_classifier_cls, mock_agent_cls
    ):
        expected = ExtractedConstraints(
            willingness="CONFIRMED",
            arrival_time=None,
            notes="סווג אוטומטית (מודל ייעודי)",
            confidence=0.96,
        )
        mock_classifier = MagicMock()
        mock_classifier.try_fast_classify.return_value = expected
        mock_classifier_cls.return_value = mock_classifier

        result = classify_substitute_reply(
            self.shift,
            "בטח, מגיעה בשמחה",
            stub_mode=False,
            use_special_classifier=True,
        )

        self.assertIs(result, expected)
        mock_classifier.try_fast_classify.assert_called_once_with("בטח, מגיעה בשמחה")
        mock_agent_cls.assert_not_called()

    @patch("source.dialogue_agent.DialogueAgent")
    @patch("source.special_classifier.SpecialPurposeReplyClassifier")
    def test_falls_back_to_dialogue_agent_when_special_classifier_returns_none(
        self, mock_classifier_cls, mock_agent_cls
    ):
        mock_classifier = MagicMock()
        mock_classifier.try_fast_classify.return_value = None
        mock_classifier_cls.return_value = mock_classifier

        fallback_constraints = ExtractedConstraints(
            willingness="CONDITIONAL",
            arrival_time="08:30",
            notes="תגיע באיחור ל-08:30",
            confidence=0.91,
        )
        mock_agent = MagicMock()
        mock_agent.process_reply.return_value = fallback_constraints
        mock_agent_cls.return_value = mock_agent

        result = classify_substitute_reply(
            self.shift,
            "אולי אגיע ב-08:30",
            stub_mode=False,
            use_special_classifier=True,
        )

        self.assertIs(result, fallback_constraints)
        mock_classifier.try_fast_classify.assert_called_once_with("אולי אגיע ב-08:30")
        mock_agent.process_reply.assert_called_once_with(
            context=self.shift,
            candidate_reply="אולי אגיע ב-08:30",
        )

    @patch("source.dialogue_agent.DialogueAgent")
    @patch("source.special_classifier.SpecialPurposeReplyClassifier")
    def test_default_flag_does_not_invoke_special_classifier(
        self, mock_classifier_cls, mock_agent_cls
    ):
        mock_agent = MagicMock()
        mock_agent.process_reply.return_value = ExtractedConstraints(willingness="CONFIRMED")
        mock_agent_cls.return_value = mock_agent

        with patch.dict(os.environ, {}, clear=True):
            classify_substitute_reply(self.shift, "מגיעה", stub_mode=False)

        mock_classifier_cls.assert_not_called()
        mock_agent.process_reply.assert_called_once()

    @patch("source.dialogue_agent.DialogueAgent")
    @patch("source.special_classifier.SpecialPurposeReplyClassifier")
    def test_env_var_enables_special_classifier(
        self, mock_classifier_cls, mock_agent_cls
    ):
        expected = ExtractedConstraints(
            willingness="DECLINED",
            arrival_time=None,
            notes="סווג אוטומטית (מודל ייעודי)",
            confidence=0.95,
        )
        mock_classifier = MagicMock()
        mock_classifier.try_fast_classify.return_value = expected
        mock_classifier_cls.return_value = mock_classifier

        with patch.dict(os.environ, {"USE_HF_PRECLASSIFIER": "true"}, clear=False):
            result = classify_substitute_reply(
                self.shift, "לא אוכל להגיע", stub_mode=False
            )

        self.assertIs(result, expected)
        mock_agent_cls.assert_not_called()


if __name__ == "__main__":
    unittest.main()
```

## tests/test_substitute_dialogue.py

```python
"""Unit tests for the black-box substitute dialogue facade and domain exceptions."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import openai
from pydantic import ValidationError

from source import substitute_dialogue
from source.exceptions import (
    DialogueAuthenticationError,
    DialogueConnectionError,
    DialogueRateLimitError,
    DialogueResponseError,
    DialogueServiceError,
    translate_provider_error,
)
from source.models import DialogueContext, ExtractedConstraints, ReplyExtractionSchema
from source.substitute_dialogue import (
    classify_substitute_reply,
    draft_shift_invitation,
    reply_to_substitute_question,
)


def _has_hebrew(text: str) -> bool:
    """Return True if the string contains at least one Hebrew character."""
    return any("\u0590" <= ch <= "\u05FF" for ch in text)


class _StatusError(Exception):
    """Helper exception carrying an HTTP status_code attribute for tests."""

    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


class TestSubstituteDialogueEncapsulation(unittest.TestCase):
    """Verify black-box module boundaries and __all__ exports."""

    def test_all_exports_only_domain_interface_and_hides_internals(self):
        expected_exports = {
            "DialogueContext",
            "ExtractedConstraints",
            "DialogueServiceError",
            "DialogueConnectionError",
            "DialogueAuthenticationError",
            "DialogueRateLimitError",
            "DialogueResponseError",
            "draft_shift_invitation",
            "reply_to_substitute_question",
            "classify_substitute_reply",
        }
        self.assertEqual(set(substitute_dialogue.__all__), expected_exports)

        for hidden_name in (
            "DialogueAgent",
            "openai",
            "generate_outreach_message",
            "confirm_arrival_dialogue",
            "continue_conversation",
            "translate_provider_error",
        ):
            self.assertNotIn(hidden_name, substitute_dialogue.__all__)
            self.assertFalse(hasattr(substitute_dialogue, hidden_name))


class TestSubstituteDialogueStubMode(unittest.TestCase):
    """Verify end-to-end facade behavior in deterministic stub_mode=True."""

    def setUp(self) -> None:
        self.shift = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
            candidate_phone="050-1111111",
        )

    def test_draft_shift_invitation_stub_mode(self):
        invitation = draft_shift_invitation(self.shift, stub_mode=True)
        self.assertIsInstance(invitation, str)
        self.assertTrue(_has_hebrew(invitation))
        self.assertIn("חן", invitation)
        self.assertIn("גן שקד", invitation)
        self.assertIn("2026-11-22", invitation)
        self.assertIn("08:00-14:00", invitation)

    def test_reply_to_substitute_question_stub_mode(self):
        reply = reply_to_substitute_question(
            self.shift, "האם יש חניה קרובה לגן?", stub_mode=True
        )
        self.assertIsInstance(reply, str)
        self.assertTrue(_has_hebrew(reply))
        self.assertIn("חן כהן", reply)
        self.assertIn("גן שקד", reply)
        self.assertIn("2026-11-22", reply)
        self.assertIn("08:00-14:00", reply)

    def test_classify_substitute_reply_stub_mode(self):
        result = classify_substitute_reply(
            self.shift, "בטח, אגיע בזמן", stub_mode=True
        )
        self.assertIsInstance(result, ExtractedConstraints)
        self.assertEqual(result.willingness, "CONFIRMED")
        self.assertIsNone(result.arrival_time)


class TestTranslateProviderError(unittest.TestCase):
    """Verify provider/transport exception translation into domain exceptions."""

    def test_returns_existing_dialogue_service_error_unchanged(self):
        original = DialogueRateLimitError("שגיאה קיימת")
        translated = translate_provider_error(original)
        self.assertIs(translated, original)

    def test_maps_connection_and_timeout_errors(self):
        cases = [
            ConnectionError("Connection refused"),
            TimeoutError("Request timed out"),
            _StatusError("Bad Gateway", status_code=503),
            openai.APIConnectionError(request=MagicMock()),
        ]
        for raw_exc in cases:
            translated = translate_provider_error(raw_exc)
            self.assertIsInstance(translated, DialogueConnectionError)
            self.assertIsInstance(translated, DialogueServiceError)
            self.assertTrue(_has_hebrew(str(translated)))

    def test_maps_authentication_errors(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        cases = [
            _StatusError("Unauthorized", status_code=401),
            RuntimeError("Invalid API key provided"),
            openai.AuthenticationError(
                message="Incorrect API key",
                response=mock_resp,
                body=None,
            ),
        ]
        for raw_exc in cases:
            translated = translate_provider_error(raw_exc)
            self.assertIsInstance(translated, DialogueAuthenticationError)
            self.assertIsInstance(translated, DialogueServiceError)
            self.assertTrue(_has_hebrew(str(translated)))

    def test_maps_rate_limit_errors(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        cases = [
            _StatusError("Too many requests", status_code=429),
            RuntimeError("Rate limit exceeded for quota"),
            openai.RateLimitError(
                message="Rate limit reached",
                response=mock_resp,
                body=None,
            ),
        ]
        for raw_exc in cases:
            translated = translate_provider_error(raw_exc)
            self.assertIsInstance(translated, DialogueRateLimitError)
            self.assertIsInstance(translated, DialogueServiceError)
            self.assertTrue(_has_hebrew(str(translated)))

    def test_maps_validation_and_malformed_response_errors(self):
        try:
            ReplyExtractionSchema(status="INVALID_STATUS", notes="test")
        except ValidationError as val_err:
            pydantic_err = val_err

        cases = [
            pydantic_err,
            json.JSONDecodeError("Expecting value", "", 0),
            ValueError("Malformed schema payload"),
        ]
        for raw_exc in cases:
            translated = translate_provider_error(raw_exc)
            self.assertIsInstance(translated, DialogueResponseError)
            self.assertIsInstance(translated, DialogueServiceError)
            self.assertTrue(_has_hebrew(str(translated)))

    def test_maps_generic_error_to_base_dialogue_service_error(self):
        translated = translate_provider_error(RuntimeError("Unexpected internal crash"))
        self.assertIs(type(translated), DialogueServiceError)
        self.assertTrue(_has_hebrew(str(translated)))


class TestFacadeErrorIsolation(unittest.TestCase):
    """Verify facade functions translate underlying agent errors without leaking vendor exceptions."""

    def setUp(self) -> None:
        self.shift = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

    @patch("source.dialogue_agent.DialogueAgent")
    def test_classify_substitute_reply_translates_network_error(self, mock_agent_cls):
        mock_agent = MagicMock()
        mock_agent.process_reply.side_effect = ConnectionError(
            "HTTPConnectionPool(host='localhost', port=11434): Connection refused"
        )
        mock_agent_cls.return_value = mock_agent

        with self.assertRaises(DialogueConnectionError) as ctx:
            classify_substitute_reply(self.shift, "אגיע בזמן", stub_mode=False)

        raised = ctx.exception
        self.assertIsInstance(raised, DialogueServiceError)
        self.assertTrue(_has_hebrew(str(raised)))
        self.assertNotIn("11434", str(raised))
        self.assertNotIn("HTTPConnectionPool", str(raised))

    @patch("source.dialogue_agent._get_llm_client")
    def test_classify_substitute_reply_translates_openai_connection_error(self, mock_get_client):
        mock_client = MagicMock()
        network_err = openai.APIConnectionError(request=MagicMock())
        mock_client.chat.completions.parse.side_effect = network_err
        mock_client.chat.completions.create.side_effect = network_err
        mock_get_client.return_value = mock_client

        with self.assertRaises(DialogueConnectionError) as ctx:
            classify_substitute_reply(self.shift, "אגיע בזמן", stub_mode=False)

        self.assertIsInstance(ctx.exception, DialogueServiceError)
        self.assertTrue(_has_hebrew(str(ctx.exception)))

    @patch("source.dialogue_agent.DialogueAgent")
    def test_draft_shift_invitation_translates_auth_error(self, mock_agent_cls):
        mock_agent = MagicMock()
        mock_agent.create_opening_message.side_effect = _StatusError(
            "Invalid API key", status_code=401
        )
        mock_agent_cls.return_value = mock_agent

        with self.assertRaises(DialogueAuthenticationError) as ctx:
            draft_shift_invitation(self.shift, stub_mode=False)

        self.assertIsInstance(ctx.exception, DialogueServiceError)
        self.assertTrue(_has_hebrew(str(ctx.exception)))

    @patch("source.dialogue_agent.DialogueAgent")
    def test_reply_to_substitute_question_rejects_empty_response(self, mock_agent_cls):
        mock_agent = MagicMock()
        mock_agent.continue_conversation.return_value = "   "
        mock_agent_cls.return_value = mock_agent

        with self.assertRaises(DialogueResponseError) as ctx:
            reply_to_substitute_question(self.shift, "יש חניה?", stub_mode=False)

        self.assertIsInstance(ctx.exception, DialogueServiceError)
        self.assertTrue(_has_hebrew(str(ctx.exception)))

    @patch("source.dialogue_agent.DialogueAgent")
    def test_draft_shift_invitation_success_with_mocked_agent(self, mock_agent_cls):
        mock_agent = MagicMock()
        mock_agent.create_opening_message.return_value = "היי חן, נשמח לראותך בגן שקד!"
        mock_agent_cls.return_value = mock_agent

        msg = draft_shift_invitation(self.shift, stub_mode=False)
        self.assertEqual(msg, "היי חן, נשמח לראותך בגן שקד!")
        mock_agent.create_opening_message.assert_called_once()


if __name__ == "__main__":
    unittest.main()
```

## tests/test_tool_calling.py

```python
"""Unit tests for Module 4 Part B: tool schemas, dispatch, and 4-step tool-calling loop."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from source import data_store
from source.dashboard import _compose_bot_reply
from source.data_store import LiveDataStore
from source.dialogue_agent import DialogueAgent, generate_tool_aware_reply
from source.models import DialogueContext, ExtractedConstraints
from source.tools import NAME_TO_FUNC, TOOL_SCHEMAS, execute_tool_call


def _has_hebrew(text: str) -> bool:
    """Return True if the string contains at least one Hebrew character."""
    return any("\u0590" <= ch <= "\u05FF" for ch in text)


def _make_llm_response(
    content: str = "",
    tool_calls=None,
    prompt_tokens: int = 20,
    completion_tokens: int = 10,
):
    """Build a minimal OpenAI ChatCompletion-like response object."""
    message = SimpleNamespace(
        role="assistant",
        content=content,
        tool_calls=tool_calls,
    )
    usage = SimpleNamespace(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=usage,
    )


class TestToolSchemasAndDispatch(unittest.TestCase):
    """Validate TOOL_SCHEMAS, NAME_TO_FUNC, and execute_tool_call."""

    def setUp(self) -> None:
        self._previous_store = data_store.get_default_store()
        self.store = LiveDataStore()
        data_store.set_default_store(self.store)

    def tearDown(self) -> None:
        data_store.set_default_store(self._previous_store)

    def test_tool_schemas_strict_format_and_dispatch_completeness(self):
        expected_names = {
            "get_garden_info",
            "get_shift_status",
            "check_shift_eligibility",
            "assign_substitute_to_shift",
            "escalate_question_to_coordinator",
        }
        schema_names = set()

        for entry in TOOL_SCHEMAS:
            self.assertEqual(entry.get("type"), "function")
            fn_spec = entry.get("function")
            self.assertIsInstance(fn_spec, dict)
            name = fn_spec.get("name")
            schema_names.add(name)
            self.assertTrue(fn_spec.get("description"))
            self.assertTrue(fn_spec.get("strict"))

            params = fn_spec.get("parameters")
            self.assertIsInstance(params, dict)
            self.assertEqual(params.get("type"), "object")
            self.assertIs(params.get("additionalProperties"), False)

            props = params.get("properties", {})
            required = params.get("required", [])
            self.assertEqual(set(required), set(props.keys()))

            if name == "assign_substitute_to_shift":
                self.assertEqual(props["arrival_time"]["type"], ["string", "null"])
                self.assertIn("arrival_time", required)

        self.assertEqual(schema_names, expected_names)
        self.assertEqual(set(NAME_TO_FUNC.keys()), expected_names)
        for fn in NAME_TO_FUNC.values():
            self.assertTrue(callable(fn))

    def test_execute_tool_call_valid_json_arguments(self):
        garden_out = execute_tool_call(
            "get_garden_info",
            json.dumps({"garden_name": "גן שקד"}, ensure_ascii=False),
        )
        self.assertIn("גן שקד", garden_out)
        self.assertIn("חניה חינם", garden_out)

        shift_out = execute_tool_call(
            "assign_substitute_to_shift",
            json.dumps(
                {
                    "candidate_name": "חן כהן",
                    "garden_name": "גן שקד",
                    "shift_date": "2026-11-22",
                    "arrival_time": None,
                },
                ensure_ascii=False,
            ),
        )
        self.assertIn("ASSIGNED", shift_out)
        self.assertEqual(
            self.store.get_shift("גן שקד", "2026-11-22")["assigned_candidate"],
            "חן כהן",
        )

    def test_execute_tool_call_serializes_structured_dict_and_list(self):
        def _fake_dict_tool(garden_name: str):
            return {"garden": garden_name, "spots": 3}

        def _fake_list_tool():
            return ["גן שקד", "גן רימון"]

        with patch.dict(
            NAME_TO_FUNC,
            {"fake_dict": _fake_dict_tool, "fake_list": _fake_list_tool},
        ):
            dict_out = execute_tool_call("fake_dict", '{"garden_name": "גן שקד"}')
            self.assertEqual(json.loads(dict_out), {"garden": "גן שקד", "spots": 3})
            self.assertIn("גן שקד", dict_out)

            list_out = execute_tool_call("fake_list", "{}")
            self.assertEqual(json.loads(list_out), ["גן שקד", "גן רימון"])

    def test_execute_tool_call_recoverable_errors_return_error_string(self):
        bad_json = execute_tool_call("get_garden_info", "{not valid json")
        self.assertTrue(bad_json.startswith("Error:"))

        non_dict_json = execute_tool_call("get_garden_info", '["גן שקד"]')
        self.assertTrue(non_dict_json.startswith("Error:"))

        unknown_tool = execute_tool_call("non_existent_tool", "{}")
        self.assertTrue(unknown_tool.startswith("Error:"))

        missing_arg = execute_tool_call("get_shift_status", '{"garden_name": "גן שקד"}')
        self.assertTrue(missing_arg.startswith("Error:"))

    def test_execute_tool_call_propagates_unexpected_infrastructure_error(self):
        def _broken_tool():
            raise RuntimeError("Database connection lost")

        with patch.dict(NAME_TO_FUNC, {"broken_tool": _broken_tool}):
            with self.assertRaises(RuntimeError):
                execute_tool_call("broken_tool", "{}")


class TestToolCallingLoop(unittest.TestCase):
    """Tests for the 4-step tool-calling loop in dialogue_agent and dashboard wiring."""

    def setUp(self) -> None:
        self._previous_store = data_store.get_default_store()
        self.store = LiveDataStore()
        data_store.set_default_store(self.store)
        self.context = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

    def tearDown(self) -> None:
        data_store.set_default_store(self._previous_store)

    @patch("source.dialogue_agent._get_llm_client")
    def test_four_step_tool_calling_loop_for_parking_question(self, mock_get_client):
        tool_call = SimpleNamespace(
            id="call_parking_1",
            type="function",
            function=SimpleNamespace(
                name="get_garden_info",
                arguments='{"garden_name": "גן שקד"}',
            ),
        )
        first_resp = _make_llm_response(content="", tool_calls=[tool_call], prompt_tokens=50, completion_tokens=15)
        second_resp = _make_llm_response(
            content="היי חן! יש חניה חינם ברחוב הסמוך לגן שקד וגם חניון ציבורי במרחק 3 דקות הליכה.",
            tool_calls=None,
            prompt_tokens=110,
            completion_tokens=25,
        )

        captured_calls = []

        def _fake_create(**kwargs):
            captured_calls.append(
                {
                    "model": kwargs.get("model"),
                    "tools": kwargs.get("tools"),
                    "messages": list(kwargs.get("messages", [])),
                }
            )
            return first_resp if len(captured_calls) == 1 else second_resp

        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = _fake_create
        mock_get_client.return_value = mock_client

        usage = {}
        reply = generate_tool_aware_reply(
            context=self.context,
            candidate_reply="יש חניה ליד הגן?",
            stub_mode=False,
            usage_out=usage,
        )

        self.assertEqual(len(captured_calls), 2)
        self.assertEqual(captured_calls[0]["tools"], TOOL_SCHEMAS)
        self.assertEqual(captured_calls[1]["tools"], TOOL_SCHEMAS)

        # Verify step 3 ordering in second LLM call: [..., assistant(tool_calls), tool_result]
        msgs_second = captured_calls[1]["messages"]
        self.assertEqual(msgs_second[0]["role"], "system")
        self.assertEqual(msgs_second[1]["role"], "user")
        self.assertEqual(msgs_second[1]["content"], "יש חניה ליד הגן?")
        self.assertIs(msgs_second[2], first_resp.choices[0].message)
        self.assertEqual(msgs_second[3]["role"], "tool")
        self.assertEqual(msgs_second[3]["tool_call_id"], "call_parking_1")
        self.assertIn("חניה חינם", msgs_second[3]["content"])

        self.assertTrue(_has_hebrew(reply))
        self.assertIn("חניה חינם", reply)
        self.assertEqual(usage["prompt_tokens"], 160)
        self.assertEqual(usage["completion_tokens"], 40)
        self.assertEqual(usage["total_tokens"], 200)

    @patch("source.dialogue_agent._get_llm_client")
    def test_positive_confirmation_gate_blocks_premature_assignment(self, mock_get_client):
        for unsafe_reply in ("תודה", "אני לא בטוחה"):
            with self.subTest(reply=unsafe_reply):
                bad_tool_call = SimpleNamespace(
                    id="call_assign_unsafe",
                    type="function",
                    function=SimpleNamespace(
                        name="assign_substitute_to_shift",
                        arguments=json.dumps(
                            {
                                "candidate_name": "חן כהן",
                                "garden_name": "גן שקד",
                                "shift_date": "2026-11-22",
                                "arrival_time": None,
                            },
                            ensure_ascii=False,
                        ),
                    ),
                )
                first_resp = _make_llm_response(content="", tool_calls=[bad_tool_call])
                second_resp = _make_llm_response(
                    content="קחי את הזמן! ברגע שתהיי בטוחה כתבי לי ואשבץ אותך.",
                    tool_calls=None,
                )

                captured_messages = []

                def _fake_create(**kwargs):
                    captured_messages.append(list(kwargs.get("messages", [])))
                    return first_resp if len(captured_messages) == 1 else second_resp

                mock_client = MagicMock()
                mock_client.chat.completions.create.side_effect = _fake_create
                mock_get_client.return_value = mock_client

                reply = generate_tool_aware_reply(
                    context=self.context,
                    candidate_reply=unsafe_reply,
                    stub_mode=False,
                )

                self.assertIn("קחי את הזמן", reply)
                tool_msg = captured_messages[1][-1]
                self.assertEqual(tool_msg["role"], "tool")
                self.assertTrue(tool_msg["content"].startswith("Error:"))
                # Shift in data_store must remain OPEN
                self.assertEqual(
                    self.store.get_shift("גן שקד", "2026-11-22")["status"],
                    "OPEN",
                )

    @patch("source.dialogue_agent._get_llm_client")
    def test_unambiguous_confirmation_allows_assignment_tool(self, mock_get_client):
        assign_call = SimpleNamespace(
            id="call_assign_ok",
            type="function",
            function=SimpleNamespace(
                name="assign_substitute_to_shift",
                arguments=json.dumps(
                    {
                        "candidate_name": "חן כהן",
                        "garden_name": "גן שקד",
                        "shift_date": "2026-11-22",
                        "arrival_time": None,
                    },
                    ensure_ascii=False,
                ),
            ),
        )
        first_resp = _make_llm_response(content="", tool_calls=[assign_call])
        second_resp = _make_llm_response(
            content="מעולה חן! שיבצתי אותך למשמרת בגן שקד בתאריך 2026-11-22.",
            tool_calls=None,
        )

        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = [first_resp, second_resp]
        mock_get_client.return_value = mock_client

        agent = DialogueAgent(stub_mode=False)
        reply = agent.generate_tool_aware_reply(
            context=self.context,
            candidate_reply="בטח, אני מגיעה בזמן",
        )

        self.assertIn("שיבצתי אותך", reply)
        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], "חן כהן")
        self.assertEqual(agent.total_calls, 1)

    @patch("source.dialogue_agent._get_llm_client")
    def test_max_iterations_prevents_infinite_tool_loop(self, mock_get_client):
        loop_call = SimpleNamespace(
            id="call_loop",
            type="function",
            function=SimpleNamespace(
                name="get_garden_info",
                arguments='{"garden_name": "גן שקד"}',
            ),
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = _make_llm_response(
            content="", tool_calls=[loop_call]
        )
        mock_get_client.return_value = mock_client

        reply = generate_tool_aware_reply(
            context=self.context,
            candidate_reply="יש חניה?",
            stub_mode=False,
            max_iterations=3,
        )
        self.assertEqual(mock_client.chat.completions.create.call_count, 3)
        self.assertTrue(_has_hebrew(reply))

    @patch("source.dialogue_agent._get_llm_client")
    def test_dashboard_live_mode_uses_tool_aware_reply_for_questions(self, mock_get_client):
        tool_call = SimpleNamespace(
            id="call_dash_1",
            type="function",
            function=SimpleNamespace(
                name="get_garden_info",
                arguments='{"garden_name": "גן שקד"}',
            ),
        )
        first_resp = _make_llm_response(content="", tool_calls=[tool_call])
        second_resp = _make_llm_response(
            content="יש חניה חינם ברחוב הסמוך לגן שקד ובחניון הציבורי.",
            tool_calls=None,
        )
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = [first_resp, second_resp]
        mock_get_client.return_value = mock_client

        extracted = ExtractedConstraints(
            willingness="PENDING",
            arrival_time=None,
            notes="שאלה על חניה",
        )
        reply = _compose_bot_reply(
            self.context,
            "יש חניה ליד הגן?",
            extracted,
            stub_mode=False,
        )
        self.assertIn("חניה חינם", reply)
        self.assertEqual(mock_client.chat.completions.create.call_count, 2)


if __name__ == "__main__":
    unittest.main()
```

## tests/test_tool_classification.py

```python
"""Unit tests for Module 4 Part C: single-tool intent classification."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from source.dialogue_agent import DialogueAgent, classify_reply_with_tools
from source.models import DialogueContext, ExtractedConstraints
from source.tools import INTENT_CLASSIFICATION_TOOLS


def _make_tool_classification_response(
    tool_name: str,
    arguments: dict,
    prompt_tokens: int = 45,
    completion_tokens: int = 12,
):
    """Build a mock ChatCompletion response with a single tool call."""
    tool_call = SimpleNamespace(
        id="call_intent_1",
        type="function",
        function=SimpleNamespace(
            name=tool_name,
            arguments=json.dumps(arguments, ensure_ascii=False),
        ),
    )
    message = SimpleNamespace(
        role="assistant",
        content=None,
        tool_calls=[tool_call],
    )
    usage = SimpleNamespace(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
    )
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=usage,
    )


class TestIntentClassificationToolsSchema(unittest.TestCase):
    """Validate INTENT_CLASSIFICATION_TOOLS schema structure."""

    def test_intent_classification_tools_strict_schema_validity(self):
        expected_params = {
            "intent_confirm_shift": {"notes"},
            "intent_conditional_arrival": {"arrival_time", "notes"},
            "intent_decline_shift": {"reason"},
            "intent_ask_question": {"question_text"},
            "intent_pending_or_polite": {"notes"},
        }

        self.assertEqual(len(INTENT_CLASSIFICATION_TOOLS), 5)
        seen_names = set()

        for tool in INTENT_CLASSIFICATION_TOOLS:
            self.assertEqual(tool.get("type"), "function")
            fn = tool.get("function")
            self.assertIsInstance(fn, dict)

            name = fn.get("name")
            seen_names.add(name)
            self.assertIn(name, expected_params)
            self.assertTrue(fn.get("description"))
            self.assertIs(fn.get("strict"), True)

            params = fn.get("parameters")
            self.assertIsInstance(params, dict)
            self.assertEqual(params.get("type"), "object")
            self.assertIs(params.get("additionalProperties"), False)

            props = params.get("properties", {})
            required = params.get("required", [])
            self.assertEqual(set(props.keys()), expected_params[name])
            self.assertEqual(set(required), expected_params[name])

        self.assertEqual(seen_names, set(expected_params.keys()))


class TestClassifyReplyWithTools(unittest.TestCase):
    """Tests for classify_reply_with_tools and DialogueAgent integration."""

    def setUp(self) -> None:
        self.context = DialogueContext(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            shift_hours="08:00-14:00",
        )

    @patch("source.dialogue_agent._get_llm_client")
    def test_passes_required_tool_choice_and_disables_parallel_calls(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = _make_tool_classification_response(
            "intent_confirm_shift", {"notes": "אישור הגעה בזמן"}
        )
        mock_get_client.return_value = mock_client

        usage = {}
        result = classify_reply_with_tools(
            context=self.context,
            candidate_reply="בטח, אני מגיעה בזמן",
            stub_mode=False,
            usage_out=usage,
        )

        mock_client.chat.completions.create.assert_called_once()
        call_kwargs = mock_client.chat.completions.create.call_args[1]
        self.assertEqual(call_kwargs["tools"], INTENT_CLASSIFICATION_TOOLS)
        self.assertEqual(call_kwargs["tool_choice"], "required")
        self.assertIs(call_kwargs["parallel_tool_calls"], False)
        self.assertEqual(result.willingness, "CONFIRMED")
        self.assertEqual(usage["total_tokens"], 57)

    @patch("source.dialogue_agent._get_llm_client")
    def test_reasoning_effort_fallback_on_type_error_and_gemini_param_error(self, mock_get_client):
        ok_response = _make_tool_classification_response(
            "intent_decline_shift", {"reason": "הסייעת חולה"}
        )

        # Case 1: TypeError when endpoint/client rejects reasoning_effort kwarg
        def strict_create_no_reasoning(model, messages, tools, tool_choice, parallel_tool_calls):
            return ok_response

        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = strict_create_no_reasoning
        mock_get_client.return_value = mock_client

        res1 = classify_reply_with_tools(self.context, "אני חולה היום", stub_mode=False)
        self.assertEqual(res1.willingness, "DECLINED")

        # Case 2: 400 API error mentioning reasoning_effort
        param_err = ValueError("Unknown field 'reasoning_effort' on Gemini endpoint")
        param_err.status_code = 400
        mock_client2 = MagicMock()
        mock_client2.chat.completions.create.side_effect = [param_err, ok_response]
        mock_get_client.return_value = mock_client2

        res2 = classify_reply_with_tools(self.context, "אני חולה היום", stub_mode=False)
        self.assertEqual(res2.willingness, "DECLINED")
        self.assertEqual(mock_client2.chat.completions.create.call_count, 2)
        second_kwargs = mock_client2.chat.completions.create.call_args_list[1][1]
        self.assertNotIn("reasoning_effort", second_kwargs)
        self.assertEqual(second_kwargs["tool_choice"], "required")
        self.assertIs(second_kwargs["parallel_tool_calls"], False)

    @patch("source.dialogue_agent._get_llm_client")
    def test_all_five_tool_mappings_to_extracted_constraints(self, mock_get_client):
        cases = [
            (
                "בטח, אני מגיעה בזמן",
                "intent_confirm_shift",
                {"notes": "הסייעת אישרה הגעה בזמן"},
                "CONFIRMED",
                None,
            ),
            (
                "אוכל להגיע ב-8:30",
                "intent_conditional_arrival",
                {"arrival_time": "8:30", "notes": "תגיע ב-08:30"},
                "CONDITIONAL",
                "08:30",
            ),
            (
                "לצערי אני תפוסה מחר",
                "intent_decline_shift",
                {"reason": "תפוסה במשמרת אחרת"},
                "DECLINED",
                None,
            ),
            (
                "יש חניה ליד הגן?",
                "intent_ask_question",
                {"question_text": "יש חניה ליד הגן?"},
                "PENDING",
                None,
            ),
            (
                "תודה, אבדוק ואעדכן",
                "intent_pending_or_polite",
                {"notes": "בודקת ותעדכן בהמשך"},
                "PENDING",
                None,
            ),
        ]

        for reply_text, tool_name, args, exp_status, exp_arrival in cases:
            with self.subTest(tool_name=tool_name):
                mock_client = MagicMock()
                mock_client.chat.completions.create.return_value = (
                    _make_tool_classification_response(tool_name, args)
                )
                mock_get_client.return_value = mock_client

                result = classify_reply_with_tools(
                    context=self.context,
                    candidate_reply=reply_text,
                    stub_mode=False,
                )
                self.assertIsInstance(result, ExtractedConstraints)
                self.assertEqual(result.willingness, exp_status)
                self.assertEqual(result.arrival_time, exp_arrival)

    @patch("source.dialogue_agent._get_llm_client")
    def test_safety_gate_downgrades_false_positive_confirm_to_pending(self, mock_get_client):
        for ambiguous_reply in ("תודה", "אני לא בטוחה"):
            with self.subTest(reply=ambiguous_reply):
                mock_client = MagicMock()
                mock_client.chat.completions.create.return_value = (
                    _make_tool_classification_response(
                        "intent_confirm_shift",
                        {"notes": "המודל זיהה אישור בטעות"},
                    )
                )
                mock_get_client.return_value = mock_client

                result = classify_reply_with_tools(
                    context=self.context,
                    candidate_reply=ambiguous_reply,
                    stub_mode=False,
                )
                self.assertEqual(result.willingness, "PENDING")
                self.assertIsNone(result.arrival_time)

    @patch("source.dialogue_agent._get_llm_client")
    def test_dialogue_agent_process_reply_with_tools_tracks_usage(self, mock_get_client):
        mock_client = MagicMock()
        mock_client.chat.completions.create.return_value = _make_tool_classification_response(
            "intent_confirm_shift",
            {"notes": "מגיעה בזמן"},
            prompt_tokens=60,
            completion_tokens=15,
        )
        mock_get_client.return_value = mock_client

        agent = DialogueAgent(stub_mode=False, use_tool_classification=True)
        result = agent.process_reply(self.context, "בטח, אני מגיעה")

        self.assertEqual(result.willingness, "CONFIRMED")
        self.assertEqual(agent.total_calls, 1)
        self.assertEqual(agent.total_prompt_tokens, 60)
        self.assertEqual(agent.total_completion_tokens, 15)

        stub_agent = DialogueAgent(stub_mode=True)
        stub_res = stub_agent.process_reply_with_tools(self.context, "תודה")
        self.assertEqual(stub_res.willingness, "PENDING")
        self.assertEqual(stub_agent.total_calls, 1)


if __name__ == "__main__":
    unittest.main()
```

## tests/test_tools.py

```python
"""Unit tests for Module 4 Part A: live data store and deterministic tools."""

import os
import re
import tempfile
import unittest

from source import data_store
from source.data_store import LiveDataStore
from source.tools import (
    assign_substitute_to_shift,
    escalate_question_to_coordinator,
    get_garden_info,
    get_shift_status,
)


def _has_hebrew(text: str) -> bool:
    """Return True if the string contains at least one Hebrew character."""
    return any("\u0590" <= ch <= "\u05FF" for ch in text)


class TestLiveDataStore(unittest.TestCase):
    """Tests for LiveDataStore seeding and JSON persistence."""

    def test_prepopulated_kindergartens_and_fields(self):
        store = LiveDataStore()
        gardens = store.list_gardens()
        self.assertGreaterEqual(len(gardens), 3)
        self.assertIn("גן שקד", gardens)

        required_fields = {
            "address",
            "parking_info",
            "staff_members",
            "hourly_rate",
            "special_notes",
        }
        for name in gardens:
            record = store.get_garden(name)
            self.assertIsNotNone(record)
            for field_name in required_fields:
                self.assertIn(field_name, record)

    def test_prepopulated_shifts_and_fields(self):
        store = LiveDataStore()
        shifts = store.list_shifts()
        self.assertGreaterEqual(len(shifts), 3)

        required_fields = {
            "garden_name",
            "shift_date",
            "shift_hours",
            "status",
            "assigned_candidate",
            "arrival_time",
        }
        for shift in shifts:
            for field_name in required_fields:
                self.assertIn(field_name, shift)
            self.assertIn(shift["status"], ("OPEN", "ASSIGNED"))

    def test_json_persistence_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = os.path.join(tmpdir, "live_store.json")
            store1 = LiveDataStore(json_path=json_path)
            assigned, _ = store1.assign_shift(
                garden_name="גן שקד",
                shift_date="2026-11-22",
                candidate_name="חן כהן",
                arrival_time="08:15",
            )
            self.assertTrue(assigned)
            esc1 = store1.create_escalation(
                candidate_name="חן כהן",
                garden_name="גן שקד",
                shift_date="2026-11-22",
                question="האם אפשר להביא רכב?",
            )

            store2 = LiveDataStore(json_path=json_path)
            loaded_shift = store2.get_shift("גן שקד", "2026-11-22")
            self.assertIsNotNone(loaded_shift)
            self.assertEqual(loaded_shift["status"], "ASSIGNED")
            self.assertEqual(loaded_shift["assigned_candidate"], "חן כהן")
            self.assertEqual(loaded_shift["arrival_time"], "08:15")

            esc2 = store2.create_escalation(
                candidate_name="שרה ישראלי",
                garden_name="גן אלון",
                shift_date="2026-11-22",
                question="מה קוד השער?",
            )
            self.assertNotEqual(esc1["ticket_id"], esc2["ticket_id"])
            self.assertEqual(len(store2.list_escalations()), 2)


class TestKindergartenTools(unittest.TestCase):
    """Tests for read and action tools in source.tools."""

    def setUp(self) -> None:
        self._previous_store = data_store.get_default_store()
        self.store = LiveDataStore()
        data_store.set_default_store(self.store)

    def tearDown(self) -> None:
        data_store.set_default_store(self._previous_store)

    def test_get_garden_info_valid_lookup(self):
        result = get_garden_info("גן שקד")
        self.assertTrue(_has_hebrew(result))
        self.assertIn("גן שקד", result)
        self.assertIn("רחוב הזית 12", result)
        self.assertIn("חניה", result)
        self.assertIn("רונית לוי", result)
        self.assertIn("55", result)
        self.assertIn("בוטנים", result)

    def test_get_garden_info_other_kindergartens_and_alias(self):
        rimon = get_garden_info("גן רימון")
        self.assertIn("גן רימון", rimon)
        self.assertIn("דרך חברון 45", rimon)

        alon = get_garden_info("גן אלון")
        self.assertIn("גן אלון", alon)
        self.assertIn("שדרות הרצל 18", alon)

        alias_result = get_garden_info("Gan Shaked")
        self.assertIn("גן שקד", alias_result)
        self.assertIn("רחוב הזית 12", alias_result)

    def test_get_garden_info_unknown_and_empty(self):
        unknown = get_garden_info("גן צבעוני")
        self.assertTrue(_has_hebrew(unknown))
        self.assertIn("לא נמצא", unknown)
        self.assertIn("גן צבעוני", unknown)

        empty = get_garden_info("   ")
        self.assertTrue(_has_hebrew(empty))
        self.assertIn("שם הגן", empty)

    def test_get_shift_status_open_and_assigned(self):
        open_status = get_shift_status("גן שקד", "2026-11-22")
        self.assertTrue(_has_hebrew(open_status))
        self.assertIn("גן שקד", open_status)
        self.assertIn("2026-11-22", open_status)
        self.assertIn("08:00-14:00", open_status)
        self.assertIn("OPEN", open_status)

        assigned_status = get_shift_status("גן רימון", "2026-11-22")
        self.assertTrue(_has_hebrew(assigned_status))
        self.assertIn("07:30-13:30", assigned_status)
        self.assertIn("ASSIGNED", assigned_status)
        self.assertIn("מיכל לוי", assigned_status)
        self.assertIn("07:30", assigned_status)

    def test_get_shift_status_unknown_garden_or_date(self):
        unknown_garden = get_shift_status("גן לא קיים", "2026-11-22")
        self.assertTrue(_has_hebrew(unknown_garden))
        self.assertIn("לא נמצא", unknown_garden)

        unknown_date = get_shift_status("גן שקד", "2026-12-31")
        self.assertTrue(_has_hebrew(unknown_date))
        self.assertIn("לא נמצאה משמרת", unknown_date)

    def test_assign_substitute_to_shift_success_without_arrival_time(self):
        response = assign_substitute_to_shift(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
        )
        self.assertTrue(_has_hebrew(response))
        self.assertIn("חן כהן", response)
        self.assertIn("גן שקד", response)
        self.assertIn("2026-11-22", response)
        self.assertIn("08:00-14:00", response)
        self.assertIn("ASSIGNED", response)

        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], "חן כהן")
        self.assertIsNone(shift["arrival_time"])

        status_after = get_shift_status("גן שקד", "2026-11-22")
        self.assertIn("ASSIGNED", status_after)
        self.assertIn("חן כהן", status_after)

    def test_assign_substitute_to_shift_with_arrival_time_normalization(self):
        response = assign_substitute_to_shift(
            candidate_name="שרה ישראלי",
            garden_name="גן שקד",
            shift_date="2026-11-23",
            arrival_time="8:30",
        )
        self.assertIn("08:30", response)
        self.assertIn("שרה ישראלי", response)

        shift = self.store.get_shift("גן שקד", "2026-11-23")
        self.assertEqual(shift["status"], "ASSIGNED")
        self.assertEqual(shift["assigned_candidate"], "שרה ישראלי")
        self.assertEqual(shift["arrival_time"], "08:30")

    def test_assign_substitute_prevents_double_booking(self):
        first = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22")
        self.assertIn("ASSIGNED", first)

        second = assign_substitute_to_shift(
            candidate_name="שרה ישראלי",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            arrival_time="08:15",
        )
        self.assertTrue(_has_hebrew(second))
        self.assertIn("לא ניתן", second)
        self.assertIn("חן כהן", second)

        # Ensure original assignment was not overwritten
        shift = self.store.get_shift("גן שקד", "2026-11-22")
        self.assertEqual(shift["assigned_candidate"], "חן כהן")
        self.assertIsNone(shift["arrival_time"])

    def test_assign_substitute_idempotent_same_candidate_and_invalid_inputs(self):
        assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22")
        repeat = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-11-22")
        self.assertIn("כבר משובצת", repeat)

        bad_time = assign_substitute_to_shift(
            "שרה ישראלי", "גן אלון", "2026-11-22", arrival_time="25:99"
        )
        self.assertIn("אינו תקין", bad_time)
        self.assertEqual(self.store.get_shift("גן אלון", "2026-11-22")["status"], "OPEN")

        missing_garden = assign_substitute_to_shift("חן כהן", "גן דמיוני", "2026-11-22")
        self.assertIn("לא נמצא", missing_garden)

        missing_shift = assign_substitute_to_shift("חן כהן", "גן שקד", "2026-12-30")
        self.assertIn("לא נמצאה משמרת", missing_shift)

        missing_fields = assign_substitute_to_shift("", "גן שקד", "2026-11-22")
        self.assertIn("לא ניתן לבצע שיבוץ", missing_fields)

    def test_escalate_question_to_coordinator_creates_unique_tickets(self):
        res1 = escalate_question_to_coordinator(
            candidate_name="חן כהן",
            garden_name="גן שקד",
            shift_date="2026-11-22",
            question="האם מותר לצאת חצי שעה מוקדם יותר?",
        )
        res2 = escalate_question_to_coordinator(
            candidate_name="מיכל לוי",
            garden_name="גן רימון",
            shift_date="2026-11-24",
            question="האם יש החזר נסיעות מעבר לתעריף הרגיל?",
        )

        self.assertTrue(_has_hebrew(res1))
        self.assertTrue(_has_hebrew(res2))

        match1 = re.search(r"(ESC-\d+)", res1)
        match2 = re.search(r"(ESC-\d+)", res2)
        self.assertIsNotNone(match1)
        self.assertIsNotNone(match2)
        self.assertNotEqual(match1.group(1), match2.group(1))

        escalations = self.store.list_escalations()
        self.assertEqual(len(escalations), 2)
        self.assertEqual(escalations[0]["ticket_id"], match1.group(1))
        self.assertEqual(escalations[0]["status"], "OPEN")
        self.assertEqual(escalations[0]["candidate_name"], "חן כהן")
        self.assertEqual(escalations[1]["ticket_id"], match2.group(1))

    def test_escalate_question_empty_input_rejected(self):
        res = escalate_question_to_coordinator("חן כהן", "גן שקד", "2026-11-22", "  ")
        self.assertIn("לא ניתן", res)
        self.assertEqual(len(self.store.list_escalations()), 0)


if __name__ == "__main__":
    unittest.main()
```
