# App Store artwork and screenshots

Images for the App Store Connect product page (BITB-534). They are uploaded by hand and are not part
of the app.

## Header and search results images

| File | App Store Connect tab | Apple's rule |
|---|---|---|
| `header_3840x1646.png` | Header | exactly 3840 x 1646, PNG |
| `search_results_3072x2048.png` | Search Results | 3:2, 1920 x 1280 to 3840 x 2560, PNG or JPEG |

Both are optional and shown on iOS and iPadOS 27 and later. The text is English only. The look and text
follow the live Google Play feature graphic (`frontend/public/app-hero.png`), with two changes: no "web and
Android" (Apple does not allow other platforms) and no "private" (the App Privacy answers in
`docs/ios/app-store-compliance.md` declare collected data).

To change them, edit `scripts/render_app_store_artwork.js` and follow the commands in its header
(render, shrink, test). `--guides DIR` also writes copies with Apple's art safe area outlined.

## Screenshots

App Store Connect rejects any other size with "File dimensions are invalid". Portrait sizes:

| Device | Accepted size |
|---|---|
| iPhone | 1206 x 2622 or 1179 x 2556 |
| iPad 13" (the app supports iPad, so required) | 2064 x 2752 or 2048 x 2732 |

Take them from the iOS app: in the Simulator (iPhone 17 Pro, iPad Pro 13-inch) with Cmd+S, or on a
device. Move them to the Mac with AirDrop or a cable. Messengers such as Signal shrink pictures.

Sources: [creative assets](https://developer.apple.com/help/app-store-connect/reference/app-information/creative-assets-specifications),
[screenshots](https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications/).
