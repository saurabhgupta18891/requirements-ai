# Frontend Design Specification

## Visual Identity

RequirementsAI is a **precision document tool for engineering teams** — not a marketing site, not a dashboarding tool. The visual language reflects this: cold-white, structured, information-dense, with a single assertive cobalt that marks every AI action. It should feel like a blueprint or a CAD drawing: exactly as much decoration as needed, nothing more.

---

## Color System

| Token | Hex | Use |
|-------|-----|-----|
| `base` | `#F7F8FA` | Page background |
| `surface` | `#ECEEF2` | Card / panel background |
| `border` | `#DDE1E9` | Dividers, input outlines |
| `muted` | `#9099A8` | Secondary text, metadata |
| `ink` | `#1A1F2E` | Primary text |
| `cobalt` | `#1B4FD8` | CTA, AI actions, active links |
| `cobalt-light` | `#E8EFFE` | AI-generated item highlight background |
| `cobalt-dark` | `#0F3A9E` | Hover on cobalt buttons |
| `approved` | `#15803D` | Approved status text + border |
| `rejected` | `#DC2626` | Rejected status text + border |
| `pending` | `#B45309` | Awaiting review (amber) |
| `existing` | `#6B21A8` | Already-exists-in-corpus (purple) |

---

## Typography

| Role | Family | Weight | Size |
|------|--------|--------|------|
| Page heading | Sora | 700 | 24px |
| Stage title | Sora | 600 | 18px |
| Section label | Sora | 500 | 14px |
| Body / description | IBM Plex Sans | 400 | 15px |
| Form input | IBM Plex Sans | 400 | 14px |
| Requirement ID | IBM Plex Mono | 400 | 12px |
| Metadata chip | IBM Plex Mono | 400 | 11px |

**Rules:**
- No all-caps text anywhere in the UI
- Line length max 80 characters for description text
- Sentence case for all labels and buttons
- IDs (FR-001, US-003) always in IBM Plex Mono

---

## Key Screens

### Screen 1 — Dashboard

```
┌─────────────────────────────────────────────────────────┐
│ RequirementsAI            [New run]        Saurabh ▾    │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  Your runs                               filter ▾       │
│                                                         │
│  ┌──────────────────────────────────────────────────┐   │
│  │ MyApp — Auth Feature      3 stories  2h ago  ●   │   │
│  │                                           done   │   │
│  ├──────────────────────────────────────────────────┤   │
│  │ Dashboard Redesign        in review  5h ago  ●   │   │
│  │                                        paused    │   │
│  ├──────────────────────────────────────────────────┤   │
│  │ Notification System       —           1d ago  ○  │   │
│  │                                          draft   │   │
│  └──────────────────────────────────────────────────┘   │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

### Screen 2 — New Run Setup

```
┌──────────────────────────────────────────────────────────┐
│  New run                                                  │
│                                                           │
│  Product context                                          │
│  ┌──────────────────────────────────────────────────┐    │
│  │ Product name   [MyApp SaaS Platform            ] │    │
│  │ Tech stack     [React, FastAPI, PostgreSQL      ] │    │
│  │ Primary users  [B2B SaaS teams, 5-50 engineers  ] │    │
│  │ Repositories   [github.com/org/api, .../frontend] │    │
│  │ Overview       [2-3 sentence overview...        ] │    │
│  └──────────────────────────────────────────────────┘    │
│                                                           │
│  Feature requests                   [import from JIRA]   │
│  ┌──────────────────────────────────────────────────┐    │
│  │ + Add feature request                            │    │
│  │                                                  │    │
│  │  FR-001  User authentication with SSO            │    │
│  │  FR-002  Real-time notifications                 │    │
│  └──────────────────────────────────────────────────┘    │
│                                                           │
│  Options:  [✓] Human review after each stage             │
│            [✓] Impact analysis (affected services/tests) │
│  Model:    [gpt-4.1 ▾]                                   │
│                                                           │
│                           [Generate requirements →]       │
└──────────────────────────────────────────────────────────┘
```

### Screen 3 — Pipeline View (main workspace)

```
┌──────────────────────────────────────────────────────────────┐
│  MyApp — Auth Feature                    [Export ▾]  [⚙]    │
├──────────────┬───────────────────────────────────────────────┤
│  Pipeline    │  User Stories           3 items  [Generate ↻] │
│              │                                               │
│  ● FR (2)    │  ┌─────────────────────────────────────────┐  │
│  ○ Stories 3 │  │ US-001                       ● pending  │  │
│  ○ Tasks   — │  │ As a user, I can log in with            │  │
│  ○ ACs     — │  │ my work email via SSO                   │  │
│              │  │                                          │  │
│  ─ ─ ─ ─ ─   │  │  MUST  ·  auth-service  ·  FR-001      │  │
│  Impact      │  │                             [Review →]  │  │
│  3 affected  │  └─────────────────────────────────────────┘  │
│  2 proposed  │                                               │
│              │  ┌─────────────────────────────────────────┐  │
│              │  │ US-002                      ✓ approved  │  │
│              │  │ As a user, I can reset my               │  │
│              │  │ password via email                      │  │
│              │  │  MUST  ·  auth-service  ·  FR-001      │  │
│              │  └─────────────────────────────────────────┘  │
└──────────────┴───────────────────────────────────────────────┘
```

Left border color on each card encodes status:
- Blue left border = AI-generated, not yet reviewed
- Green left border = approved
- Red left border = rejected
- Amber left border = approved with edits

### Screen 4 — Review Modal

```
┌──────────────────────────────────────────────────────────┐
│  Review US-001                                     ✕     │
├──────────────────────────────────────────────────────────┤
│  Title                                                    │
│  [SSO login via work email                            ]   │
│                                                           │
│  Description                                              │
│  [As a user, I can log in with my work email via          │
│   SSO (Google Workspace / Okta), so that I don't         │
│   need to manage a separate password              ]       │
│                                                           │
│  Acceptance criteria                                      │
│  [- Login button redirects to IdP                         │
│   - On success, user lands on dashboard                   │
│   - Failed auth shows an inline error message      ]      │
│                                                           │
│  Priority   [MUST ▾]    Service   [auth-service ▾]       │
│                                                           │
│  Comment (required when rejecting)                        │
│  [                                                     ]  │
│                                                           │
│           [Reject]        [Approve with changes →]        │
└──────────────────────────────────────────────────────────┘
```

### Screen 5 — Export

```
┌────────────────────────────────────┐
│  Export run                   ✕   │
├────────────────────────────────────┤
│  Include                          │
│  [✓] User Stories                 │
│  [✓] Tasks                        │
│  [✓] Acceptance criteria          │
│  [ ] Rejected items               │
│                                   │
│  Format                           │
│  (•) Excel (one sheet per stage)  │
│  ( ) JIRA CSV                     │
│  ( ) Markdown                     │
│  ( ) JSON                         │
│                                   │
│            [Download →]           │
└────────────────────────────────────┘
```

---

## Component Architecture

```
frontend/src/
├── components/
│   ├── layout/
│   │   ├── AppShell.tsx           # top nav + left sidebar shell
│   │   └── PipelineSidebar.tsx    # stage navigator + impact summary
│   ├── pipeline/
│   │   ├── RequirementCard.tsx    # single item: title, desc, status, actions
│   │   ├── StagePanel.tsx         # list of RequirementCards for one stage
│   │   ├── ReviewModal.tsx        # full edit + approve / reject
│   │   └── GenerateButton.tsx     # CTA with streaming/loading state
│   ├── setup/
│   │   ├── ProductContextForm.tsx # 5-field product context
│   │   └── FeatureRequestInput.tsx # add / edit / import feature requests
│   ├── impact/
│   │   └── ImpactPanel.tsx        # affected services, proposed tests, risks
│   └── shared/
│       ├── StatusBadge.tsx        # pending | approved | rejected | existing
│       ├── RequirementId.tsx      # monospace ID chip  FR-001
│       └── EmptyState.tsx         # empty stage with CTA
├── hooks/
│   ├── useRun.ts                  # start / resume / poll run state
│   ├── useReview.ts               # collect + submit review decisions
│   └── useSession.ts             # save / restore session
├── pages/
│   ├── Dashboard.tsx
│   ├── NewRun.tsx
│   └── PipelineView.tsx
└── utils/
    ├── api.ts                     # typed fetch wrappers for all endpoints
    └── serialization.ts           # requirement objects ↔ API shapes
```

---

## Motion and Interaction Rules

- No auto-triggered animations (no fade-in-on-scroll, no card hover lifts)
- Approve/reject: card left-border transitions color in 150ms (shows what changed)
- Generate button: spinner during LLM call, then stage counts update
- Review modal: standard open/close transition (200ms ease-out)
- Reduced motion: all transitions respect `prefers-reduced-motion`

---

## Responsive Breakpoints

| Width | Layout |
|-------|--------|
| ≥ 1280px | Sidebar + pipeline content + impact panel (3 columns) |
| 1024–1279px | Sidebar + pipeline content (2 columns), impact panel collapsible |
| < 1024px | Single column, sidebar as drawer |
