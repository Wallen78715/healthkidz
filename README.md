# HealthKidz

A guided health companion for children, built around one idea: make asking for help
early the easiest thing in the interface, then hand the child to an adult.

The app does not give a child medical advice. It helps them say that something is wrong
and routes that to a responsible adult.

## Run the demo

```
open demo/healthkidz.html
```

No install, no server, no account. Every asset is inlined, so the file runs offline from a
local copy.

## What the demo is, and is not

The demo is the real React interface running real client logic, with the backend absent
by design. A preview shim loaded before the app replaces `fetch`, `XMLHttpRequest`,
`WebSocket` and `sendBeacon` with refusing stubs that record each attempt, and strips
`mediaDevices`, speech synthesis and speech recognition from the page. File pickers are
intercepted. Nothing entered in the demo can be transmitted.

## Architecture

| Layer | Location | Notes |
|---|---|---|
| Interface | `demo/healthkidz.html` | Single-file React build |
| Interface source | `app/source/*.jsx` | Unbundled component source |
| Gateway | `app/gateway/` | Python service: accounts, sessions, parent views |
| Trust server | `app/trust-server/` | Provider boundary, budgets, metrics |
| Acceptance tests | `app/tests/` | End-to-end acceptance suite |
| Probes | `app/tools/` | Safeguarding and parent-view probes, held-out evals |

### Trust boundary

The provider path in `app/trust-server/server.py` is constrained in three ways before a
request is made:

1. **No provider, no call.** `configured()` requires both a known provider and a key
   present in the environment. There is no key in this repository.
2. **Per-family token budget.** `ai_usage_today(family_id)` is checked against a daily
   limit and raises `BudgetExhausted` before the request body is built, so a single
   family cannot consume the estate's budget.
3. **Safeguarding probes are part of the suite.** `app/tools/probe_trust_safeguarding.py`
   and the held-out evaluations in `app/tools/heldout/` exercise the boundary directly
   rather than trusting it.

Every credential in the test tooling is an obvious fixture (`Probe-Password-123`,
`Eval-Password-123`), and every address is an `example.test` or `.local` placeholder.

## Documentation

`docs/` carries the external-reviewer documentation: orientation, onboarding,
architecture overview, installation and the capability register.

## Status

The interface and the service logic are built and runnable. The project has **not** been
clinically validated, peer-reviewed, certified or approved for clinical use, and must not
be used to make care decisions. No such claim is made anywhere in this repository.

## Rights

Copyright © 2026. All rights reserved.

This repository is published for review. It does not grant a licence to use, copy, modify
or distribute the software.
