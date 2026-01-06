# Complete Orchestration Workflow Example

This shows how beads interact in a real workflow, from issue creation to completion.

## Timeline: Bug Fix by Polecat Agent

### T+0min: Work Item Created
```json
// gt-gastown-123 (work-item-bead.json)
{
  "id": "gt-gastown-123",
  "type": "issue",
  "title": "Fix authentication bug",
  "status": "open",
  "assignee": null  // ← Not assigned yet
}
```

### T+1min: Witness Assigns Work

**Witness spawns polecat and assigns work:**

1. **Creates agent bead:**
```json
// gt-gastown-polecat-Toast
{
  "id": "gt-gastown-polecat-Toast",
  "type": "agent",
  "agent_state": "spawning",
  "hook_bead": "gt-gastown-123",  // ← Links to work
  "assignee": "gastown/Toast"
}
```

2. **Updates work item:**
```json
// gt-gastown-123
{
  "status": "in_progress",
  "assignee": "gastown/Toast"  // ← Now assigned
}
```

3. **Sends task message:**
```json
// msg-abc123 (message-bead-task.json)
{
  "type": "message",
  "title": "TASK: Fix authentication bug",
  "assignee": "gastown/Toast",  // ← In polecat's inbox
  "status": "open"
}
```

### T+2min: Polecat Starts

**Daemon launches tmux session, polecat checks inbox:**

```bash
# Polecat runs:
bd list --type=message --assignee=gastown/Toast --status=open

# Returns: msg-abc123 (the task message)
```

**Polecat updates its state:**
```json
// gt-gastown-polecat-Toast
{
  "agent_state": "working",  // ← Changed from "spawning"
  "updated_at": "2026-01-06T10:32:00Z"
}
```

### T+15min: Polecat Working

**Daemon heartbeat check:**
```bash
# Daemon runs:
bd show gt-gastown-polecat-Toast --json

# Checks:
# 1. agent_state = "working" ✓
# 2. hook_bead = "gt-gastown-123" ✓
# 3. updated_at = 13min ago ✓ (< 15min timeout)
```

**No alerts triggered - agent is healthy.**

### T+30min: Work Complete

**Polecat finishes, sends notification:**

```json
// msg-notify456 (message-bead-notification.json)
{
  "type": "message",
  "title": "Work completed: gt-gastown-123",
  "body": "Auth bug fixed. Ready for review.",
  "assignee": "gastown/witness",  // ← To witness
  "labels": ["from:gastown/Toast", "cc:gastown/witness"]
}
```

**Polecat updates work item:**
```json
// gt-gastown-123
{
  "status": "done",
  "assignee": "gastown/Toast"
}
```

**Polecat updates its agent bead:**
```json
// gt-gastown-polecat-Toast
{
  "agent_state": "idle",  // ← Work done
  "hook_bead": "",  // ← Unhooked
  "cleanup_status": "clean"  // ← Safe to remove
}
```

### T+31min: Witness Cleanup

**Witness reads notification, checks polecat:**

```bash
# Witness runs:
bd show gt-gastown-polecat-Toast --json

# Sees:
# - agent_state = "idle"
# - hook_bead = "" (no work)
# - cleanup_status = "clean" (no uncommitted changes)
```

**Witness removes polecat:**
```bash
# Deletes git worktree
gt polecat remove Toast

# Closes agent bead
bd close gt-gastown-polecat-Toast
```

## Failure Scenario: Agent Gets Stuck

### T+45min: Polecat Stops Responding

**Last state:**
```json
// gt-gastown-polecat-Toast
{
  "agent_state": "working",
  "hook_bead": "gt-gastown-456",
  "updated_at": "2026-01-06T11:00:00Z"
}
```

### T+90min: Daemon Detects Stale Agent

**Daemon heartbeat check:**
```bash
bd show gt-gastown-polecat-Toast --json

# Checks:
# - agent_state = "working"
# - updated_at = 45min ago (> 15min timeout) ⚠️
```

**Daemon marks agent as dead:**
```json
// gt-gastown-polecat-Toast
{
  "agent_state": "dead",  // ← Updated by daemon
  "hook_bead": "gt-gastown-456",  // ← Still set!
  "updated_at": "2026-01-06T12:45:00Z"
}
```

### T+91min: Daemon Detects Orphaned Work

**Daemon checks dead agents:**
```bash
bd list --type=agent --agent-state=dead --json

# Finds gt-gastown-polecat-Toast with hook_bead set
```

**Daemon sends alert to witness:**
```json
// msg-orphan789
{
  "type": "message",
  "title": "ORPHANED_WORK: gt-gastown-polecat-Toast",
  "body": "Agent is dead but has hook_bead=gt-gastown-456",
  "assignee": "gastown/witness"
}
```

### T+95min: Witness Remediates

**Witness reads alert, respawns work:**

1. **Unassigns dead polecat:**
```bash
bd update gt-gastown-456 --assignee=""
```

2. **Spawns new polecat:**
```bash
gt polecat spawn Crouton --issue=gt-gastown-456
```

3. **New agent bead created:**
```json
// gt-gastown-polecat-Crouton
{
  "agent_state": "spawning",
  "hook_bead": "gt-gastown-456",  // ← Same work
  "assignee": "gastown/Crouton"
}
```

## Message Routing Examples

### Direct Message
```
From: gastown/Toast
To: gastown/witness

Creates ONE bead:
  assignee: gastown/witness
```

### Group Message
```
From: mayor/
To: @witnesses

Router queries:
  bd list --type=agent --desc-contains="role_type: witness"

Returns: [gt-gastown-witness, gt-backend-witness]

Creates TWO beads:
  1. assignee: gastown/witness
  2. assignee: backend/witness
```

### Queue Message
```
From: gastown/witness
To: queue:merge-requests

Creates ONE bead:
  assignee: queue:merge-requests

Workers claim by:
  bd update <msg-id> --claimed-by=gastown/refinery
```

### List Message
```
From: mayor/
To: list:all-agents

Expands from config:
  lists.all-agents = ["mayor/", "deacon/", "@witnesses"]

Creates messages for:
  1. mayor/
  2. deacon/
  3. gastown/witness (from @witnesses expansion)
  4. backend/witness (from @witnesses expansion)
```

## Key Orchestration Queries

### Check Agent Health
```bash
# Get all agents and their last update time
bd list --type=agent --json | jq '.[] | {id, state: .agent_state, updated: .updated_at}'
```

### Find Agents With Work
```bash
# Agents with hook_bead set
bd list --type=agent --json | jq '.[] | select(.hook_bead != "")'
```

### Check Inbox
```bash
# Unread messages for an agent
bd list --type=message --assignee=gastown/Toast --status=open --json
```

### Find Stuck Agents (GUPP Violations)
```bash
# Agents with work but not updated recently
bd list --type=agent --json | jq '.[] |
  select(.hook_bead != "" and .updated_at < (now - 30*60))'
```

### Find Dead Agents With Work (Orphaned Work)
```bash
# Dead agents still assigned to work
bd list --type=agent --agent-state=dead --json | jq '.[] | select(.hook_bead != "")'
```

## Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                      BEADS DATABASE                          │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────┐      ┌──────────────┐      ┌──────────┐  │
│  │ Agent Beads  │      │   Messages   │      │  Issues  │  │
│  │              │      │              │      │          │  │
│  │ - Witness    │──┐   │ - Task       │      │ - Bugs   │  │
│  │ - Polecat    │  │   │ - Lifecycle  │      │ - Feat   │  │
│  │ - Refinery   │  │   │ - Notify     │      │          │  │
│  └──────────────┘  │   └──────────────┘      └──────────┘  │
│         │          │            │                   │       │
│         │          └────────────┼───────────────────┘       │
│         │                       │                           │
│    agent_state              assignee                        │
│    hook_bead ───────────────────┼───────────→ links to      │
│    updated_at                   │                           │
│                                 │                           │
└─────────────────────────────────┼───────────────────────────┘
                                  │
                   ┌──────────────┴─────────────┐
                   │                            │
            ┌──────▼──────┐            ┌───────▼──────┐
            │   WITNESS   │            │   POLECAT    │
            │             │            │              │
            │ Queries:    │            │ Queries:     │
            │ - Inbox     │◄───────────┤ - Inbox      │
            │ - Agents    │  sends msg │ - Work       │
            │ - Issues    │            │              │
            └─────────────┘            └──────────────┘
                   │                            │
                   │ monitors                   │ updates
                   ▼                            ▼
            ┌─────────────────────────────────────┐
            │         DAEMON (Heartbeat)          │
            │                                     │
            │ Every 5min:                         │
            │ - Check agent updated_at            │
            │ - Detect GUPP violations            │
            │ - Find orphaned work                │
            │ - Process lifecycle messages        │
            └─────────────────────────────────────┘
```

## Summary

**The brilliance of this design:**

1. **Everything is queryable** - `bd list` gives you complete visibility
2. **No message broker needed** - Database IS the message bus
3. **Atomic operations** - DB transactions ensure consistency
4. **State co-located with work** - Agent bead + work item linked via `hook_bead`
5. **Failure detection via staleness** - Just check `updated_at` timestamp
6. **Self-describing** - Agent beads declare their own state, not inferred

**For your greenfield:**
- Start with PostgreSQL/SQLite tables
- Use `assignee` for routing, `updated_at` for health
- Poll for messages instead of building pub/sub
- Add monitoring later when you see what breaks

The orchestration is just **clever use of an issue tracker**!
