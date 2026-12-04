# Migration Card

Return this card directly in the terminal or chat. Omit raw configurations and sensitive
values. Use `None` only for a checked empty section; use `Unknown` when evidence is missing.

```markdown
# Legacy Agent to Genie Migration Card

**Assessed:** <timestamp and runtime>
**Workspace/profile:** <workspace and explicit profile, or Workspace Genie Code>
**Legacy:** <type, display name, immutable ID, stable saved revision or configuration hash>
**Inventory observed:** <timestamp; permissions, endpoint/callers, dependencies, and unavailable evidence>
**Strategy:** Native KA migration | KA controlled rebuild | SA topology rebuild
**Target:** <title, immutable ID if created, workspace path, complete envelope hash and serialized-space hash>
**Phase:** Planned | Build blocked | Created | Validation blocked | Validated | Partially cut over | Cut over | Retired
**Verdict:** Ready to build | Ready with conditions | Not representable by one replacement root | Ready to cut over | Cutover incomplete | Complete

## Capability Mapping
| Capability | Legacy source/tool | Target representation | Status | Evidence or blocker |
|---|---|---|---|---|

## Target Design
<Root Agent, warehouse, tables/Metric Views, volumes, existing sub-agents and guidance, MCP connections, structured context, global behavior, and current limit checks.>

## Validation
| Case | Persona | Capability | Legacy result | Target result | Citations/SQL | Outcome |
|---|---|---|---|---|---|---|

## Permissions
| Persona/principal | Agent | Data/volume/tool | Warehouse | State |
|---|---|---|---|---|

## Caller Cutover
| Caller | Owner | Old contract | New contract | State | Rollback |
|---|---|---|---|---|---|

## External Retention
| Artifact | Owner | Location | Access/retention evidence | Retirement state |
|---|---|---|---|---|

## Approvals
| Gate | Scope | State | Evidence |
|---|---|---|---|

## Blockers and Unknowns
<Capability gaps, missing permissions, unavailable checks, undiscovered callers, or validation failures.>

## Rollback State
<Legacy availability, caller rollback readiness, accepted target envelope hash, target cleanup status, and irreversible actions.>

## Next Action
<One smallest action, its owner, required approval/evidence, and verification.>
```

## Verdict rules

- `Ready to build`: all required behavior is `direct` or satisfied `conditional`, creation
  scope is complete, and no mutation has begun. Pending `external-retention` work is named
  but does not block creation.
- `Ready with conditions`: the replacement-root design is viable, but named prerequisites
  remain.
- `Not representable by one replacement root`: at least one required behavior is a `gap`.
- `Ready to cut over`: the complete target envelope matches the approved hash and every
  required validation case, sub-agent route, caller mode, and persona passed or has
  explicit human acceptance.
- `Cutover incomplete`: at least one approved permission or caller change is unverified,
  failed, or rolled back.
- `Complete`: target is validated, all in-scope callers and permissions are verified,
  every external-retention requirement is verified or explicitly waived, and the
  separately approved retirement state is accurately reported.

Never use `Complete` merely because the Agent was created or answered one probe.

