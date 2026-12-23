---
id: BITB-425
status: done
priority: P2
kind: nfr
size: XS
milestone: R2
created: 2026-12-16
prs: [1483]
depends_on: [BITB-087]
---

# BITB-425: Backend Finalize Request Must Accept the "ios" Platform Value

Found by the BITB-087 slice 2 verifier. `POST /api/v1/chat/finalize` declares
`platform: Literal["web", "android"]` (`api/chat/service.py`) and forbids extra values, so an iOS
client that sends `"ios"` gets a 422 and its finalize recovery silently fails. The slice 2 app
therefore sends `"web"` through one constant, `FinalizeRequest.serverPlatform` in
`ios/App/VoxQuieta/Data/Remote/APIModels.swift`, so finalize metrics are currently attributed to web.

## Work

- Backend: extend the finalize request model (and the metric attributes that use it) to accept
  `"ios"`, with a test that `"ios"` is accepted and an unknown value is still rejected.
- iOS: change `FinalizeRequest.serverPlatform` to `"ios"` and update the two tests that assert it
  (`APIClientTests`, `ChatViewModelTests`) once the backend change is deployed.

## Acceptance Criteria

- [x] The backend accepts `platform: "ios"` on finalize and still rejects unknown values.
- [x] The iOS client sends `"ios"` and its tests assert it.
