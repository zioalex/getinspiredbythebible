---
id: BITB-450
status: cancelled
priority: P3
kind: feature
milestone: R3
size: M
created: 2026-12-19
prs: []
follow_ups: []
depends_on: [BITB-439]
---

# BITB-450: iPhone church finder: Use my location

Cancelled 2026-12-20: the owner decided the location stays typed by hand, so no device location is added.

Follow-up of BITB-439. The iPhone church finder takes a typed city or place only, like Android and the web. Add a "Use my location" button that reads the device location once and fills the search.

## Requirements

- Core Location when-in-use permission with a usage string in all 11 languages (`NSLocationWhenInUseUsageDescription` via InfoPlist strings), asked only when the button is tapped.
- Reverse-geocode on the device to a city name (the search endpoint takes a place name, not coordinates); no coordinates leave the phone.
- Denied or unavailable: the typed field keeps working with a clear message.
- App Privacy answers (BITB-088) and `PrivacyInfo.xcprivacy` updated for coarse location if it is sent; decide with the owner whether Android and the web get the same button.

## Acceptance criteria

- [ ] Decision recorded: iPhone-only or all clients.
- [ ] Permission flow, denial and offline states tested; every new string in 11 languages.
