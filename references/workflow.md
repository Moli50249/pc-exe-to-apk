# Detailed workflow and troubleshooting

## 1. Identifying the real game binary

A Windows PC game folder often has a small launcher at the root and the real Electron binary under `data` or `resources`. Check file sizes before assuming which EXE matters.

Example layout:

```text
Game/
├── FemdomChess.exe          # small launcher, ~146 KB
└── data/
    ├── FemdomChess.exe      # real Electron binary, ~239 MB
    └── resources/
        ├── app/
        │   ├── package.json
        │   ├── icon.ico
        │   └── payload/
        └── app.asar
```

`detect_electron.py` scans up to five directory levels and reports Electron markers, payload directories, `CHESS001` files, icons, web indexes, and native engine markers.

## 2. CHESS001 container format

Observed header layout:

```text
offset 0..7   ASCII "CHESS001"
offset 8..23  16-byte IV
offset 24..   AES-256-CTR ciphertext
```

Key derivation used by the observed game:

```js
const enc = Buffer.from([...]);   // from material.js
const xor = Buffer.from([...]);   // from material.js
const seed = Buffer.from(enc.map((v, i) => v ^ xor[i]));
const key = crypto.createHash("sha256")
  .update("Chess desktop asset store v1\0")
  .update(seed)
  .digest();
```

The manifest is `payload/index`, itself encrypted with the same key. After decryption it parses as JSON:

```json
{
  "index.html": { "blob": "abc123.blob" },
  "styles/game.css": { "blob": "def456.blob" }
}
```

Iterate entries, decrypt each blob, and write to the manifest key path.

`decrypt_chess001.js` supports:

- `--key-hex <64 hex chars>`: use a known AES key directly.
- `--seed-hex <hex>`: derive key from seed and label.
- `--enc-hex` + `--xor-hex`: XOR-decode the seed first, then derive the key.
- `--label`: override the key-derivation label. Use `\\u0000` on the command line to represent a NUL byte.
- `--manifest`: manifest filename inside payload, default `index`.
- `--blob-field`: manifest field containing the blob filename, default `blob`.

## 3. Validate before packaging

Search the decrypted web directory for Electron-only dependencies:

```bash
grep -R "app://\|require(['\"]electron\|window.require" -n .
```

Any hit means the page expects an Electron main process. Either patch the JS or stop and report that WebView packaging is not safe.

Confirm the manifest count matches the number of written files. In the reference case: 351 entries, 351 files, about 106 MB.

## 4. Android toolchain setup

Use mirrors when official sources are slow:

```bash
# JDK 21
https://mirrors.huaweicloud.com/openjdk/21.0.2/openjdk-21.0.2_windows-x64_bin.zip

# Gradle 8.9
https://mirrors.huaweicloud.com/gradle/gradle-8.9-bin.zip
```

Install Android SDK components with cmdline-tools:

```bash
sdkmanager "platforms;android-34" "build-tools;34.0.0" "platform-tools"
```

`local.properties` on Windows needs an escaped drive colon:

```properties
sdk.dir=D\:\\50249\\HGame\\buildenv\\android-sdk
```

## 5. Signing

The scaffolded `app/build.gradle` expects `app/debug.keystore`:

```bash
keytool -genkeypair -v -keystore app/debug.keystore \
  -alias androiddebugkey -storepass android -keypass android \
  -keyalg RSA -keysize 2048 -validity 10000 \
  -dname "CN=Android Debug,O=Android,C=US"
```

This produces a self-signed APK. Users may need to allow “install unknown apps”. State this clearly.

## 6. Build

Run Gradle from the exact project root containing `settings.gradle`. A common failure is having configuration files in a different directory:

```text
Directory '...' does not contain a Gradle build.
```

Fix by copying `settings.gradle`, `build.gradle`, `gradle.properties`, `local.properties`, `app/build.gradle`, manifest, Java source, and resources into the build directory.

```bash
export JAVA_HOME="<jdk>"
export ANDROID_HOME="<android-sdk>"
gradle assembleRelease --no-daemon
```

## 7. Verification

Package metadata:

```bash
aapt dump badging app/build/outputs/apk/release/app-release.apk
```

Signature:

```bash
apksigner verify --verbose app/build/outputs/apk/release/app-release.apk
```

Archive inspection:

```python
import zipfile
z = zipfile.ZipFile("app-release.apk")
names = z.namelist()
assert "assets/game/index.html" in names
print(sum(1 for n in names if n.startswith("assets/game/")))
```

Device install, if available:

```bash
adb devices
adb install -r app-release.apk
```

Without a connected device, say explicitly that only static verification was performed.

## 8. Landscape side-by-side layout

Many web games detect compact layout by `innerWidth <= 960`. A landscape phone has a CSS width around 640–960 px, so the game enters a stacked mobile layout instead of the PC left/right layout.

Fix by forcing a 1440 px design viewport:

```html
<meta name="viewport" content="width=1440, user-scalable=no">
```

When `runtime/layout-scale.js` runs, it sets `body.dataset.layoutDesktop = "1"` and scales the 1440×900 design space to fit the screen.

Then apply `assets/android-landscape.css` to tune proportions:

```css
body[data-layout-desktop="1"] .app {
  width: min(1180px, 100%);
  grid-template-columns: minmax(400px, 38%) minmax(0, 1fr);
  gap: 18px;
  margin-inline: auto;
}
```

Verify with headless Chrome at 1440×900:

```bash
chrome --headless=new --disable-gpu --no-sandbox \
  --allow-file-access-from-files \
  --window-size=1440,900 \
  --virtual-time-budget=60000 \
  --dump-dom "file:///path/to/game/index.html" | grep data-layout-desktop
```

Expected: `data-layout-desktop="1"`.

## 9. Common pitfalls

- `WebView` must enable `setJavaScriptEnabled`, `setDomStorageEnabled`, `setAllowFileAccess`, `setAllowFileAccessFromFileURLs`, and `setAllowUniversalAccessFromFileURLs`.
- Audio autoplay needs `setMediaPlaybackRequiresUserGesture(false)`.
- `localStorage` is used for saves; do not disable DOM storage.
- Clicking pieces requires `setUseWideViewPort(true)` plus the fixed viewport meta.
- If the game is a native Unity/Unreal title, stop: WebView cannot run it. Use a Wine-based emulator workflow instead.
- Always keep the original encrypted payload and the original PC game folder until the APK is verified.
