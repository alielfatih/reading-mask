# Microsoft Store Publishing Guide — Reading Mask

This guide covers the remaining steps to build, test, and publish **Reading Mask** to the Microsoft Store using your existing **MSIX Hero** (`MSIXHeroCLI.exe`) setup (no full Windows SDK download required).

---

## Step 1: Register & Reserve the App in Partner Center

1. Sign in to [Microsoft Partner Center](https://partner.microsoft.com/dashboard) with a **Windows & Xbox** developer account.
2. Go to **Apps and games → New product → MSIX or PWA app**.
3. Reserve your app name (for example: `Reading Mask`).
4. Open **Product management → Product Identity** and copy these exact values:
   - **Package/Identity/Name** (e.g. `12345YourAccount.ReadingMask`)
   - **Package/Identity/Publisher** (e.g. `CN=XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX`)
   - **Package/Properties/PublisherDisplayName**

---

## Step 2: Update `msix/msix_identity.json`

Edit [msix/msix_identity.json](msix/msix_identity.json) and replace the placeholder values with the exact values from Partner Center:

```json
{
  "package_name": "12345YourAccount.ReadingMask",
  "publisher": "CN=XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX",
  "publisher_display_name": "Your Publisher Display Name",
  "display_name": "Reading Mask",
  "description": "Desktop reading mask overlay with follow/sticky modes, customizable mask colors, blur, and keyboard shortcuts.",
  "version": "1.1.0.0",
  "architecture": "x64",
  "min_version": "10.0.17763.0",
  "max_version_tested": "10.0.26100.0"
}
```

> **Important:** `publisher` must match your Partner Center Publisher ID character-for-character, and `version` must use 4-part `Major.Minor.Build.Revision` format (for example `1.1.0.0`).

---

## Step 3: Build & Locally Sideload-Test the MSIX

### 3.1 Build a self-signed MSIX for local testing
Run:
```powershell
.\build_msix.ps1 -SelfSign
```
This script will:
1. Ensure Store PNG assets exist in `msix\Assets\`.
2. Build the `--onedir` PyInstaller bundle (`reading_mask_msix.spec`).
3. Stage `build\msix_staging\` with your rendered `AppxManifest.xml`.
4. Pack `dist\ReadingMask_1.1.0.0_x64.msix` using `MSIXHeroCLI.exe` (or `makeappx.exe` if present).
5. Create and apply a local self-signed certificate matching `publisher`.

### 3.2 Trust the self-signed cert & install locally
To test the packaged app on your own PC before uploading:
1. Trust the package certificate (via **MSIX Hero GUI** → *Tools / Trust*, or PowerShell as Administrator):
   ```powershell
   MSIXHeroCLI.exe trust "dist\ReadingMask_1.1.0.0_x64.msix"
   ```
2. Install the package:
   ```powershell
   Add-AppxPackage ".\dist\ReadingMask_1.1.0.0_x64.msix"
   ```
3. Launch **Reading Mask** from the Start Menu and verify:
   - Overlay dimming, Follow Cursor mode, and Sticky mode (drag handle, arrow keys, manual coordinates, saved positions) all work.
   - Changing mask color, opacity, blur, and shortcuts saves cleanly across restarts.
   - Closing the app exits cleanly.
4. Uninstall your local test install when done:
   ```powershell
   Get-AppxPackage "*ReadingMask*" | Remove-AppxPackage
   ```

### 3.3 Build the clean package for Microsoft Store upload
Run without `-SelfSign` so the `.msix` is ready for Partner Center (Microsoft signs the package with the Store certificate upon ingestion):
```powershell
.\build_msix.ps1
```
Output file to upload: `dist\ReadingMask_1.1.0.0_x64.msix`.

---

## Step 4: Prepare Required Store Listing Materials

Prepare the following items before creating your submission in Partner Center:

1. **App Icon (300×300 PNG)**:
   - Already generated at `msix\Assets\StoreListingIcon_300x300.png`.
2. **Screenshots** (at least 1 desktop screenshot, `1366×768` or `1920×1080` PNG/JPG):
   - Capture the Reading Mask overlay active over a document/browser along with the Controller UI (Style tab & Sticky Position tab).
3. **Description & Features**:
   - Summarize Follow Cursor mode, Sticky mode (on-screen drag handle, arrow nudging, manual X/Y & saved spots), custom mask color/opacity/blur, and customizable local/global shortcuts.
4. **Privacy Policy URL**:
   - Required by Microsoft Store even for offline apps. Host a short page (e.g., on GitHub Pages or your website) stating that **Reading Mask** collects no personal data, sends no telemetry, and stores all settings locally on the user's device.
5. **Support Contact**:
   - A valid support email address or support webpage URL.

---

## Step 5: Complete the Partner Center Submission

1. Start a new submission for **Reading Mask** in Partner Center.
2. **Pricing and availability**: Set free/paid pricing, markets, and release schedule.
3. **Properties**:
   - Category: **Productivity** or **Utilities & tools**
   - Declare system requirements (Windows 10 version 1809 / build 17763 or later, x64).
4. **Age ratings**: Complete the IARC questionnaire (no violence, online interaction, or user-generated content → typically **Everyone / 3+**).
5. **Packages**:
   - Upload `dist\ReadingMask_1.1.0.0_x64.msix`.
   - Under **Capability justification** (required because `AppxManifest.xml` declares `runFullTrust`), provide an explanation such as:
     > *Reading Mask is a desktop accessibility and focus overlay utility. It requires `runFullTrust` to create click-through, always-on-top translucent mask windows around the reading slit (`WS_EX_TRANSPARENT`, `WS_EX_TOPMOST`), apply Windows DWM blur/acrylic tint (`SetWindowCompositionAttribute`), track cursor position (`GetCursorPos`), and optionally register user-configured global hotkeys (`RegisterHotKey`). No data leaves the device.*
6. **Store listings**: Upload `StoreListingIcon_300x300.png`, screenshots, description, and Privacy Policy URL.
7. Click **Submit to the Store**.

---

## Step 6: Certification & Publishing Updates

- Microsoft automated & manual certification typically takes **1–3 business days** (slightly longer on first submission due to `runFullTrust` review).
- For future updates:
  1. Increment the version in `msix\msix_identity.json` (e.g. `1.1.0.0` → `1.2.0.0`), plus `pyproject.toml`, `reading_mask\__init__.py`, and `version_info.txt`.
  2. Re-run `.\build_msix.ps1`.
  3. Create a new submission in Partner Center and upload the new `.msix`.
