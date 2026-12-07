# Ontology APIs

Use these APIs to collect structured evidence about Domains and Pages and, only after the
readiness assessment and explicit approval, to remediate one finding. Product availability
and API availability are separate: Genie Ontology and Pages can be generally available
while a related API remains preview. Recheck the current API reference before mutation.

In `Genie Code CLI`, load `databricks-python-sdk` and authenticate an SDK client with the
explicitly selected profile. Prefer a current typed SDK method when available; otherwise
use the authenticated client's direct REST method. Never embed or print credentials. In
`Workspace Genie Code`, use native Page or Domain tools when available and otherwise give
a bounded UI handoff rather than assuming local API access.

Official references:

- [Domains API](https://docs.databricks.com/api/domains/v1/domain)
- [Pages API](https://docs.databricks.com/api/knowledge/v1/get-page)
- [Page asset links API](https://docs.databricks.com/api/knowledge/v1/create-asset-link)
- [Domains and subdomains](https://docs.databricks.com/aws/en/uc-semantics/domains)
- [Pages](https://docs.databricks.com/aws/en/uc-semantics/pages)
- [Unity Catalog entity-tag assignments](https://docs.databricks.com/api/uc-entity-tag-assignments/v1/entity-tag-assignment)

## Read-only evidence

### Domains and subdomains

Use `GET /api/2.0/domains` and `GET /api/2.0/{name=domains/*}` to inspect the hierarchy,
governed `tag_key`, `effective_draft`, subtitle, description, business and technical
owners, and timestamps. `parent_domain_id` identifies a subdomain; list with that filter
returns direct children, not recursive descendants. Paginate through `next_page_token`.

Domain list and get operations can require `MANAGE DISCOVER` for external callers and
return only authorized resources. A missing or inaccessible result is `unknown`, not
proof that a Domain is absent. Record API preview status separately from domain-readiness.

### Pages

Use `GET /api/2.0/knowledge/pages` and
`GET /api/2.0/knowledge/{name=pages/*}` to inspect each relevant Page's immutable name,
Domain, display name, description, Markdown body, synonyms, state, owner, and timestamps.
Filter lists by `domain` and optionally `state`; paginate with `next_page_token`.

A Domain-filtered list requires administration of that Domain, and an account-wide list
requires broader Discover administration. When the intended consumer can read a published
Page but the assessor cannot list it through the API, use a known Page identity or native
Discover evidence and record the limitation. Draft visibility is not evidence that pilot
users can retrieve the Page; validate published visibility with an intended persona.

### Sources and related assets

Page asset links distinguish `SOURCE` from `RELATED_ASSETS`. Inspect links needed to prove
the Page's authority and relationship to tables, dashboards, Genie Agents, notebooks,
apps, DBSQL queries, other Pages, users, or external URLs. A source is provenance for the
Page content; a related asset supplies a logical relationship. The same asset can serve
both roles when justified.

Asset links are immutable. Do not infer a complete link inventory from an inaccessible or
unsupported listing surface. Verify that linked assets resolve and that the intended
persona can access them; a Page link does not grant access to its target.

### Domain membership

The Domains API manages Domain resources, not asset membership. Unity Catalog assets join
a Domain through its governed tag, using Unity Catalog tag operations or the entity-tag
assignments API. Catalog- or schema-level assignment can be inherited by contained assets;
an inherited assignment cannot be removed from one child. A subdomain tag is independent
of its parent's tag even though subdomain assets appear in parent browsing.

Inspect both the Domain's `tag_key` and effective assignments before claiming that a
critical asset belongs to the modeled Domain. Use `databricks-unity-catalog` for governed
tag permissions and assignment evidence.

## Mutation gates

Each gate requires separate explicit in-chat approval naming the target resources. Before
approval, show the current read-back, exact structural diff or complete create payload,
permissions, visibility or inheritance impact, verification, and recovery. After mutation,
read back the complete affected resource and compare it with the approved payload.

1. **Domain create or update:** Show hierarchy, `tag_key`, draft state, owners, and
   descriptions. `tag_key` and `parent_domain_id` are immutable; do not imply that an
   update can move or retag a Domain.
2. **Asset assignment:** Show the exact governed tag assignment and all catalog/schema
   inheritance effects. This is a Unity Catalog mutation, not part of Domain creation.
3. **Page draft create:** Default to `DRAFT`. Use a stable `request_id` for idempotent
   retries and omit server-generated fields. Creating a published Page or assigning a
   different owner requires additional authority and must not be folded into draft creation.
4. **Page update:** Show the nonempty `update_mask`. Page `body` and `synonyms` are full
   replacements when selected; an empty synonyms list clears them. Moving `domain` changes
   retrieval scope and requires that visibility impact be named explicitly.
5. **Asset-link change:** Show category, type, scope, and target. Because links are
   immutable, correction is a separately approved delete-and-create sequence.
6. **Publish or unpublish:** Change only `state` between `DRAFT` and `PUBLISHED`. Treat
   publication as a visibility change distinct from content approval, and validate it as
   an intended persona.
7. **Delete Page or Domain:** Destructive and never implied by remediation approval. Do
   not use forced Domain deletion by default; it can delete contained Pages. Require an
   inventory, retention decision, exact IDs, impact statement, and explicit destructive
   approval.

## Permissions and verification

- Domain administration: `MANAGE DISCOVER` account-wide or applicable scoped Domain
  authority according to the current API and product permission model.
- Page management: `MANAGE PAGES` for publishing and management in scope; `MANAGE DOMAIN`
  or `MANAGE DISCOVER` supplies curator authority in its scope.
- Governed-tag assignment: required object privileges such as `APPLY TAG`, `USE SCHEMA`,
  and `USE CATALOG`, plus `ASSIGN` or `MANAGE` on the governed tag.

For Page creation, retain the approved `request_id` until verification completes. For
updates, compare only approved mutable fields while recording server timestamps separately.
Verify Page title uniqueness within the Domain before publication. Never treat successful
API mutation as readiness: rerun the affected evidence checks and representative Genie One
questions, including citations and persona visibility.
