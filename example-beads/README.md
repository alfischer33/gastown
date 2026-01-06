# Example Beads for Orchestration

This directory contains example beads showing how Gas Town uses an issue tracker (beads) for agent orchestration.

## Key Insight

**Instead of building custom infrastructure, Gas Town uses an issue tracker as:**
- **Message bus** (messages are issues with `type=message`)
- **Work queue** (tasks are issues with `assignee` field)
- **Agent registry** (agents are issues with `type=agent`)
- **Configuration store** (roles are issues with `type=role`)

## Bead Types

### 1. Agent Beads (`type=agent`)

Represent running agents. Key fields:

- **`hook_bead`**: What work this agent is currently executing (empty if idle)
- **`agent_state`**: `idle`, `running`, `working`, `stuck`, `dead`
- **`role_bead`**: Link to configuration (e.g., `role-polecat`)
- **`cleanup_status`**: For polecats - `clean`, `has_uncommitted`, `has_stash`, etc.

**Examples:**
- `agent-bead-polecat.json` - Ephemeral worker actively working on gt-gastown-123
- `agent-bead-witness.json` - Persistent monitoring agent

**How orchestration uses them:**
- Daemon checks `updated_at` to detect stale agents (15min timeout)
- GUPP violation detection: agent has `hook_bead` but no progress (30min)
- Orphaned work: dead agents with `hook_bead` still set

### 2. Message Beads (`type=message`)

Inter-agent communication. Key fields:

- **`assignee`**: Recipient identity (e.g., `gastown/Toast`, `deacon/`)
- **`labels`**: `from:<sender>`, `thread:<id>`, `cc:<identity>`
- **`ephemeral`**: Wisp messages auto-delete after reading
- **`priority`**: 0-3 (low to urgent)

**Examples:**
- `message-bead-task.json` - Work assignment from witness to polecat
- `message-bead-lifecycle.json` - Restart request to daemon (ephemeral)
- `message-bead-notification.json` - Status update between agents

**How orchestration uses them:**
- Agents check inbox: `bd list --type=message --assignee=<identity> --status=open`
- Router fans out to groups: `@witnesses` → query all witness agents
- Lifecycle messages control agent restart/shutdown

### 3. Work Item Beads (`type=issue`)

Actual tasks agents perform. Key fields:

- **`assignee`**: Who's working on this (links to agent identity)
- **`status`**: `open`, `in_progress`, `done`
- **`priority`**: Task urgency

**Example:**
- `work-item-bead.json` - Bug fix issue assigned to polecat

**How orchestration uses them:**
- Witness assigns work by setting `assignee` field
- Agent's `hook_bead` points to this (creates bidirectional link)
- Polecat updates status as work progresses

### 4. Role Beads (`type=role`)

Configuration for agent types. Key fields:

- **`config.session_pattern`**: How to name tmux session
- **`config.work_dir_pattern`**: Where agent runs
- **`config.start_command`**: How to launch agent
- **`config.env_vars`**: Environment to set

**Examples:**
- `role-bead-polecat.json` - Config for ephemeral workers
- `role-bead-witness.json` - Config for monitoring agents

**How orchestration uses them:**
- Daemon reads role bead when restarting agents
- Pattern expansion: `{rig}`, `{name}`, `{town_root}` substituted
- Dynamic behavior without code changes

## Orchestration Patterns

### Work Assignment Flow

```
1. Witness creates work item:
   bd create "Fix auth bug" --assignee=gastown/Toast

2. Witness sends task message:
   bd create "TASK: Fix auth bug" --type=message --assignee=gastown/Toast

3. Polecat reads inbox:
   bd list --type=message --assignee=gastown/Toast --status=open

4. Polecat updates its agent bead:
   bd update gt-gastown-polecat-Toast --agent-state=working --hook-bead=gt-gastown-123

5. Daemon monitors progress:
   bd show gt-gastown-polecat-Toast --json | jq .updated_at
```

### Message Routing

```
1. Send to individual:
   To: gastown/witness
   → Creates message with assignee=gastown/witness

2. Send to group:
   To: @witnesses
   → Queries all witness agents
   → Creates separate message for each

3. Send to queue:
   To: queue:merge-requests
   → Single message, workers claim with --claimed-by

4. Send to list:
   To: list:team
   → Expands from config, fans out to members
```

### Lifecycle Management

```
1. Agent wants restart:
   Send message to deacon:
     Subject: LIFECYCLE: restart
     Body: {"action": "restart"}

2. Daemon processes:
   - Reads deacon inbox
   - Parses lifecycle request
   - Deletes message (claim it)
   - Kills tmux session
   - Pre-syncs git workspace
   - Restarts with role config

3. Agent reports state:
   Updates its agent bead:
     agent_state: running
     updated_at: <now>
```

## Why This Works

### Advantages:
1. **No custom infrastructure** - Just an issue tracker
2. **Queryable** - Can inspect any part of the system via `bd list`
3. **Persistent** - Messages/state survive restarts
4. **Atomic** - Database guarantees consistency
5. **Auditable** - Everything has timestamps and history

### Limitations:
1. **Polling required** - Agents must check inbox periodically
2. **Query performance** - Scales with database performance
3. **Field semantics** - Must agree on what fields mean (e.g., `hook_bead`)

## For Your Greenfield Project

You could replicate this with:

**PostgreSQL:**
```sql
CREATE TABLE agents (
  id TEXT PRIMARY KEY,
  role_type TEXT,
  state TEXT,
  hook_bead TEXT,
  updated_at TIMESTAMP
);

CREATE TABLE messages (
  id TEXT PRIMARY KEY,
  assignee TEXT,
  subject TEXT,
  body TEXT,
  status TEXT,
  ephemeral BOOLEAN
);
```

**Or even SQLite:**
```javascript
// Agent checks inbox
const messages = db.query(
  "SELECT * FROM messages WHERE assignee = ? AND status = 'open'",
  [agent.identity]
);

// Agent updates state
db.exec(
  "UPDATE agents SET state = 'working', hook_bead = ?, updated_at = NOW() WHERE id = ?",
  [workItem.id, agent.id]
);
```

The pattern is simple: **Use an issue tracker as your orchestration backbone**.
