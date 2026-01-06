#!/usr/bin/env python3
"""
Minimal Agent Orchestration Implementation

This shows how simple the beads pattern is - you can implement
basic orchestration in ~200 lines with just a database.
"""

import sqlite3
import json
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any


class BeadsOrchestrator:
    """Minimal orchestration using SQLite as the backing store."""

    def __init__(self, db_path: str = ":memory:"):
        self.db = sqlite3.connect(db_path)
        self.db.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        """Create tables mimicking beads structure."""
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS beads (
                id TEXT PRIMARY KEY,
                issue_type TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                status TEXT DEFAULT 'open',
                assignee TEXT,
                priority INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

                -- Agent-specific fields
                agent_state TEXT,
                hook_bead TEXT,
                role_bead TEXT,
                cleanup_status TEXT,

                -- Message-specific fields
                ephemeral BOOLEAN DEFAULT 0,

                -- Generic metadata
                labels TEXT DEFAULT '[]'
            )
        """)
        self.db.execute("""
            CREATE INDEX IF NOT EXISTS idx_type_assignee_status
            ON beads(issue_type, assignee, status)
        """)
        self.db.execute("""
            CREATE INDEX IF NOT EXISTS idx_agent_state
            ON beads(issue_type, agent_state, updated_at)
        """)
        self.db.commit()

    # ========== MESSAGE OPERATIONS ==========

    def send_message(self, from_id: str, to_id: str, subject: str,
                     body: str, priority: int = 1, ephemeral: bool = False) -> str:
        """Send a message (create message bead)."""
        msg_id = f"msg-{datetime.now().timestamp()}"
        labels = json.dumps([f"from:{from_id}"])

        self.db.execute("""
            INSERT INTO beads (id, issue_type, title, description, assignee,
                               priority, ephemeral, labels)
            VALUES (?, 'message', ?, ?, ?, ?, ?, ?)
        """, (msg_id, subject, body, to_id, priority, ephemeral, labels))
        self.db.commit()
        return msg_id

    def get_inbox(self, identity: str) -> List[Dict[str, Any]]:
        """Get unread messages for an agent."""
        cursor = self.db.execute("""
            SELECT * FROM beads
            WHERE issue_type = 'message'
              AND assignee = ?
              AND status = 'open'
            ORDER BY priority DESC, created_at ASC
        """, (identity,))
        return [dict(row) for row in cursor.fetchall()]

    def mark_read(self, msg_id: str):
        """Mark message as read (close it)."""
        self.db.execute("""
            UPDATE beads SET status = 'closed', updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (msg_id,))
        self.db.commit()

    # ========== AGENT OPERATIONS ==========

    def register_agent(self, agent_id: str, role_type: str,
                       identity: str) -> str:
        """Register a new agent (create agent bead)."""
        self.db.execute("""
            INSERT INTO beads (id, issue_type, title, assignee, agent_state,
                               description)
            VALUES (?, 'agent', ?, ?, 'idle', ?)
        """, (agent_id, f"{role_type} Agent", identity,
              f"role_type: {role_type}\nagent_state: idle"))
        self.db.commit()
        return agent_id

    def update_agent_state(self, agent_id: str, state: str,
                           hook_bead: Optional[str] = None):
        """Update agent state and optionally hook work."""
        if hook_bead is not None:
            self.db.execute("""
                UPDATE beads
                SET agent_state = ?, hook_bead = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (state, hook_bead, agent_id))
        else:
            self.db.execute("""
                UPDATE beads
                SET agent_state = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (state, agent_id))
        self.db.commit()

    def get_agent_state(self, agent_id: str) -> Optional[Dict[str, Any]]:
        """Get current agent state."""
        cursor = self.db.execute("""
            SELECT * FROM beads WHERE id = ? AND issue_type = 'agent'
        """, (agent_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

    # ========== WORK ITEM OPERATIONS ==========

    def create_work_item(self, title: str, description: str) -> str:
        """Create a work item (issue bead)."""
        work_id = f"work-{datetime.now().timestamp()}"
        self.db.execute("""
            INSERT INTO beads (id, issue_type, title, description)
            VALUES (?, 'issue', ?, ?)
        """, (work_id, title, description))
        self.db.commit()
        return work_id

    def assign_work(self, work_id: str, assignee: str):
        """Assign work to an agent."""
        self.db.execute("""
            UPDATE beads
            SET assignee = ?, status = 'in_progress', updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (assignee, work_id))
        self.db.commit()

    # ========== MONITORING OPERATIONS ==========

    def find_stale_agents(self, timeout_minutes: int = 15) -> List[Dict[str, Any]]:
        """Find agents that haven't updated recently."""
        cutoff = (datetime.now() - timedelta(minutes=timeout_minutes)).isoformat()
        cursor = self.db.execute("""
            SELECT * FROM beads
            WHERE issue_type = 'agent'
              AND agent_state IN ('running', 'working')
              AND updated_at < ?
        """, (cutoff,))
        return [dict(row) for row in cursor.fetchall()]

    def find_gupp_violations(self, timeout_minutes: int = 30) -> List[Dict[str, Any]]:
        """Find agents with work on hook but no progress (GUPP violations)."""
        cutoff = (datetime.now() - timedelta(minutes=timeout_minutes)).isoformat()
        cursor = self.db.execute("""
            SELECT * FROM beads
            WHERE issue_type = 'agent'
              AND hook_bead IS NOT NULL
              AND hook_bead != ''
              AND agent_state IN ('running', 'working')
              AND updated_at < ?
        """, (cutoff,))
        return [dict(row) for row in cursor.fetchall()]

    def find_orphaned_work(self) -> List[Dict[str, Any]]:
        """Find dead agents with work still hooked."""
        cursor = self.db.execute("""
            SELECT * FROM beads
            WHERE issue_type = 'agent'
              AND agent_state = 'dead'
              AND hook_bead IS NOT NULL
              AND hook_bead != ''
        """)
        return [dict(row) for row in cursor.fetchall()]

    def mark_agent_dead(self, agent_id: str):
        """Mark an agent as dead."""
        self.update_agent_state(agent_id, 'dead')


# ========== EXAMPLE USAGE ==========

def example_workflow():
    """Demonstrate a complete workflow."""

    orch = BeadsOrchestrator()

    print("=== Setting up agents ===")

    # Register witness agent
    witness_id = orch.register_agent("agent-witness", "witness", "gastown/witness")
    print(f"Registered witness: {witness_id}")

    # Register polecat agent
    polecat_id = orch.register_agent("agent-polecat-Toast", "polecat", "gastown/Toast")
    print(f"Registered polecat: {polecat_id}")

    print("\n=== Creating work ===")

    # Create work item
    work_id = orch.create_work_item(
        "Fix authentication bug",
        "JWT validation is failing on expired tokens"
    )
    print(f"Created work item: {work_id}")

    # Witness assigns work to polecat
    orch.assign_work(work_id, "gastown/Toast")
    print(f"Assigned {work_id} to gastown/Toast")

    # Send task message
    msg_id = orch.send_message(
        from_id="gastown/witness",
        to_id="gastown/Toast",
        subject="TASK: Fix authentication bug",
        body="Please fix the JWT validation issue in the login handler",
        priority=2
    )
    print(f"Sent task message: {msg_id}")

    print("\n=== Polecat checks inbox ===")

    # Polecat reads inbox
    inbox = orch.get_inbox("gastown/Toast")
    print(f"Polecat inbox has {len(inbox)} messages:")
    for msg in inbox:
        print(f"  - {msg['title']}")

    # Polecat starts working
    orch.update_agent_state(polecat_id, "working", hook_bead=work_id)
    orch.mark_read(msg_id)
    print(f"Polecat started working on {work_id}")

    print("\n=== Checking agent health ===")

    # Check agent state
    state = orch.get_agent_state(polecat_id)
    print(f"Polecat state: {state['agent_state']}")
    print(f"Hooked work: {state['hook_bead']}")
    print(f"Last update: {state['updated_at']}")

    # Simulate agent finishing work
    print("\n=== Work completed ===")
    orch.update_agent_state(polecat_id, "idle", hook_bead="")
    orch.send_message(
        from_id="gastown/Toast",
        to_id="gastown/witness",
        subject="Work completed: " + work_id,
        body="Auth bug has been fixed and tested"
    )
    print("Polecat finished work and notified witness")

    print("\n=== Final state ===")
    state = orch.get_agent_state(polecat_id)
    print(f"Polecat state: {state['agent_state']} (no work hooked)")

    witness_inbox = orch.get_inbox("gastown/witness")
    print(f"Witness has {len(witness_inbox)} messages")


def example_monitoring():
    """Demonstrate monitoring capabilities."""

    orch = BeadsOrchestrator()

    print("=== Monitoring Example ===\n")

    # Create some agents in various states
    agent1 = orch.register_agent("agent-stuck", "polecat", "gastown/Stuck")
    agent2 = orch.register_agent("agent-dead", "polecat", "gastown/Dead")
    agent3 = orch.register_agent("agent-healthy", "polecat", "gastown/Healthy")

    # Simulate different scenarios
    work1 = orch.create_work_item("Task 1", "Some work")
    work2 = orch.create_work_item("Task 2", "Other work")

    # Stuck agent (has work but old timestamp)
    orch.update_agent_state(agent1, "working", hook_bead=work1)
    orch.db.execute(
        "UPDATE beads SET updated_at = ? WHERE id = ?",
        ((datetime.now() - timedelta(minutes=45)).isoformat(), agent1)
    )
    orch.db.commit()

    # Dead agent with orphaned work
    orch.update_agent_state(agent2, "dead", hook_bead=work2)

    # Healthy agent (recent update)
    orch.update_agent_state(agent3, "working", hook_bead=None)

    print("Checking for issues...\n")

    # Find stale agents
    stale = orch.find_stale_agents(timeout_minutes=15)
    print(f"Stale agents (no update in 15min): {len(stale)}")
    for agent in stale:
        print(f"  - {agent['id']}: last update {agent['updated_at']}")

    # Find GUPP violations
    gupp = orch.find_gupp_violations(timeout_minutes=30)
    print(f"\nGUPP violations (work hooked, no progress): {len(gupp)}")
    for agent in gupp:
        print(f"  - {agent['id']}: hooked to {agent['hook_bead']}")

    # Find orphaned work
    orphaned = orch.find_orphaned_work()
    print(f"\nOrphaned work (dead agents with work): {len(orphaned)}")
    for agent in orphaned:
        print(f"  - {agent['id']}: orphaned work {agent['hook_bead']}")


if __name__ == "__main__":
    print("=" * 60)
    print("MINIMAL AGENT ORCHESTRATION")
    print("=" * 60)
    print()

    example_workflow()
    print("\n" + "=" * 60 + "\n")
    example_monitoring()

    print("\n" + "=" * 60)
    print("This is the entire orchestration pattern!")
    print("- Messages are database rows")
    print("- State is a timestamp + fields")
    print("- Monitoring is just SQL queries")
    print("=" * 60)
