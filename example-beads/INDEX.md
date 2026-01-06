# Example Beads - Understanding Agent Orchestration

This directory contains examples showing how Gas Town orchestrates agents using "beads" (an issue tracker used as an orchestration backbone).

## Quick Start

1. **Read the examples:** Start with [README.md](./README.md) for an overview
2. **See it in action:** Run `python3 minimal-implementation.py` to see a working example
3. **Understand the flow:** Read [workflow-example.md](./workflow-example.md) for a complete timeline
4. **Compare approaches:** Check [COMPARISON.md](./COMPARISON.md) to see why this pattern works

## Files in This Directory

### Core Concepts
- **[README.md](./README.md)** - Overview of beads pattern and how it enables orchestration
  - What each bead type does
  - How orchestration works
  - Key patterns (work assignment, message routing, lifecycle)

### Example Beads (JSON)
- **[agent-bead-polecat.json](./agent-bead-polecat.json)** - Ephemeral worker agent
- **[agent-bead-witness.json](./agent-bead-witness.json)** - Persistent monitoring agent
- **[message-bead-task.json](./message-bead-task.json)** - Work assignment message
- **[message-bead-lifecycle.json](./message-bead-lifecycle.json)** - Agent restart request
- **[message-bead-notification.json](./message-bead-notification.json)** - Status update
- **[work-item-bead.json](./work-item-bead.json)** - Actual task to perform
- **[role-bead-polecat.json](./role-bead-polecat.json)** - Configuration for polecat role
- **[role-bead-witness.json](./role-bead-witness.json)** - Configuration for witness role

### Deep Dives
- **[workflow-example.md](./workflow-example.md)** - Complete timeline from bug creation to completion
  - Happy path workflow
  - Failure scenarios
  - Message routing examples
  - Monitoring queries
  - Data flow diagram

- **[minimal-implementation.py](./minimal-implementation.py)** - Working orchestration in ~200 lines
  - SQLite-backed implementation
  - All core operations (send, receive, assign, monitor)
  - Runnable examples

- **[COMPARISON.md](./COMPARISON.md)** - Why beads vs traditional approaches
  - Message queues (RabbitMQ, Kafka)
  - Task queues (Celery, Bull)
  - Workflow engines (Temporal, Conductor)
  - When to use each

## Key Takeaways

### 1. It's Just a Database
```
Messages = Rows in "beads" table where type='message'
Agents = Rows in "beads" table where type='agent'
Work Items = Rows in "beads" table where type='issue'
```

### 2. Routing is Field-Based
```
Send message:    INSERT with assignee='agent-1'
Check inbox:     SELECT WHERE assignee='agent-1' AND status='open'
Assign work:     UPDATE work_item SET assignee='agent-1'
```

### 3. State is a Timestamp + Fields
```
Agent alive:     updated_at < 15min ago
Agent stuck:     hook_bead SET but updated_at > 30min ago
Orphaned work:   agent_state='dead' AND hook_bead SET
```

### 4. Everything is Queryable
```sql
-- What's agent-1 doing?
SELECT agent_state, hook_bead FROM beads WHERE id='agent-1';

-- What work is pending?
SELECT * FROM beads WHERE type='issue' AND status='open';

-- Find stuck agents
SELECT * FROM beads
WHERE type='agent' AND hook_bead != ''
  AND updated_at < datetime('now', '-30 minutes');
```

## How This Differs From Traditional Systems

### Traditional Microservices
```
                  RabbitMQ (messages)
                      ↕
    Agent ←→ Redis (state) ←→ PostgreSQL (work)
                      ↕
              Prometheus (metrics)
```
**Problem:** State scattered across 4 systems

### Beads Pattern
```
    Agent ←→ PostgreSQL (messages + state + work)
```
**Benefit:** Everything in one queryable place

## Architecture Patterns Worth Stealing

### ✅ Copy These Patterns

1. **Messages as database rows** - No message broker needed
   ```python
   def send_message(to, subject, body):
       db.execute("INSERT INTO messages (assignee, title, body) VALUES (?, ?, ?)",
                  (to, subject, body))
   ```

2. **State via updated_at timestamps** - Simple health checking
   ```python
   def find_stale_agents():
       return db.execute("""
           SELECT * FROM agents
           WHERE state='running' AND updated_at < datetime('now', '-15 minutes')
       """)
   ```

3. **Work assignment via assignee field** - Bidirectional linking
   ```python
   # Assign work
   db.execute("UPDATE work SET assignee=?", (agent_id,))
   # Agent records what it's working on
   db.execute("UPDATE agents SET hook_bead=?", (work_id,))
   ```

4. **Pull-based inbox** - Agents poll for messages
   ```python
   def check_inbox(agent_id):
       return db.execute("""
           SELECT * FROM messages WHERE assignee=? AND status='open'
       """, (agent_id,))
   ```

### ⚠️ Don't Copy These (Unless You Need Them)

1. **Two-level beads architecture** - Only for multi-repo isolation
2. **Tmux session management** - Use processes/containers instead
3. **Git worktree isolation** - Only for code-editing agents
4. **Role bead configuration** - Start with code-based config

## For Your Greenfield Project

### Minimal Viable Orchestration

```python
# 1. Create schema (one table!)
CREATE TABLE orchestration (
    id TEXT PRIMARY KEY,
    type TEXT,                  -- 'agent', 'message', 'work'
    assignee TEXT,              -- who this is for
    status TEXT,                -- 'open', 'in_progress', 'done'
    data JSON,                  -- flexible payload
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

# 2. Send messages
INSERT INTO orchestration (type, assignee, data)
VALUES ('message', 'agent-1', '{"task": "Fix bug"}');

# 3. Check inbox
SELECT * FROM orchestration
WHERE type='message' AND assignee='agent-1' AND status='open';

# 4. Update agent state
INSERT INTO orchestration (type, assignee, data)
VALUES ('agent', 'agent-1', '{"state": "working", "work_id": "123"}')
ON CONFLICT (id) DO UPDATE SET data=EXCLUDED.data, updated_at=NOW();

# 5. Monitor health
SELECT * FROM orchestration
WHERE type='agent' AND updated_at < NOW() - INTERVAL '15 minutes';
```

**That's it.** You now have agent orchestration.

### When to Add Complexity

Start simple, add complexity only when you hit limits:

- **Database too slow?** Add Redis caching for hot paths
- **Need real-time updates?** Add WebSocket notifications (but keep database as source of truth)
- **100s of agents?** Add message broker (but keep state in database)
- **Complex workflows?** Add Temporal (but keep simple coordination in database)

**Measure first, optimize second.**

## Running the Examples

```bash
# See the minimal implementation in action
cd example-beads
python3 minimal-implementation.py

# Expected output:
# - Agent registration
# - Message sending/receiving
# - Work assignment
# - State updates
# - Health monitoring
# - All in ~200 lines of Python + SQLite
```

## Next Steps

1. **Explore the codebase** - See how Gas Town implements this:
   - `internal/mail/mailbox.go` - Message operations
   - `internal/mail/router.go` - Message routing
   - `internal/agent/state.go` - Generic state management (77 lines!)
   - `internal/daemon/lifecycle.go` - Monitoring and remediation

2. **Build a prototype** - Start with PostgreSQL/SQLite:
   - One table for everything
   - Agents poll every 5 seconds
   - Monitor via cron job every minute
   - Ship it!

3. **Iterate** - Add complexity only when needed:
   - Too slow? → Profile and optimize queries
   - Need webhooks? → Add notification layer
   - Complex workflows? → Add workflow engine
   - But keep the simple core

## The Core Insight

> **Agent orchestration doesn't need to be complex.**
>
> You can build a production-ready system with just:
> - A database (PostgreSQL, SQLite, anything)
> - Polling loops in agents
> - SQL queries for monitoring
>
> The beads pattern proves it works at scale.

---

**Built by analyzing the Gas Town codebase.**
**All patterns extracted from real production code.**
