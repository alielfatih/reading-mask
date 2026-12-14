# Reading Mask

A lightweight Windows desktop reading mask overlay that highlights a clear reading slit across your screen while dimming and optionally blurring the surrounding area.

<a href="https://apps.microsoft.com/detail/9nq6qmk0kwr5?hl=en-US&gl=US">
  <img src="https://get.microsoft.com/images/en-us%20dark.svg" width="200" alt="Get Reading Mask from Microsoft Store" />
</a>

## Features

- **Follow Cursor & Sticky Position Modes**:
  - **Follow Cursor**: The reading slit smoothly tracks your cursor.
  - **Sticky Position**: Lock the slit in place and reposition it by:
    - Dragging the on-screen **`⠿ Move`** handle with your cursor
    - Clicking **Pick on Screen** for one-click placement
    - Nudging with **Arrow keys** or the controller D-pad (configurable step size)
    - Entering **X / Y coordinates manually**
    - Saving and jumping between **Saved Positions** bookmarks
- **Customizable Mask Color**: Choose any color via the color picker, hex input, or curated dark-mode swatches.
- **Adjustable Slit & Appearance**: Control slit height, slit width (or Full Width), opacity (`10%–95%`), and Windows DWM blur/acrylic tint (`OFF`, `1–5`).
- **Customizable Shortcuts**: Remap any action key in the **Shortcuts** tab and optionally mark any shortcut as **Global** to trigger it even while another app is focused.
- **Persistent Settings**: Preferences, saved positions, and custom shortcuts are automatically stored in `%APPDATA%\ReadingMask\settings.json`.

## Running from Source

Requires Python 3.10+ on Windows (uses standard library `tkinter` and `ctypes` only):

```powershell
python "reading mask.py"
# or
python -m reading_mask
```

## Building a Standalone Executable

1. Install build tools (PyInstaller):
   ```powershell
   pip install -r requirements-build.txt
   ```
2. Run the build script:
   ```powershell
   .\build.ps1
   ```
   (or double-click `build.bat`)
3. The standalone executable is output to `dist\ReadingMask.exe`.

## Building for Microsoft Store (MSIX)

1. Ensure either **MSIX Hero** (`MSIXHeroCLI.exe`) or the Windows 10/11 SDK (`makeappx.exe`) is installed.
2. Update `msix\msix_identity.json` with your Partner Center `package_name`, `publisher` (`CN=...`), and `publisher_display_name`.
3. Stage and pack the MSIX package (uses the `--onedir` spec `reading_mask_msix.spec` and Store assets in `msix\Assets\`):
   ```powershell
   .\build_msix.ps1
   ```
   Pass `-SelfSign` if you want to sign locally with a self-signed certificate for `Add-AppxPackage` testing before uploading to Partner Center.
4. Follow [MICROSOFT_STORE_GUIDE.md](MICROSOFT_STORE_GUIDE.md) for the complete Partner Center submission checklist.

## Default Shortcuts

| Action | Default Key |
| --- | --- |
| Show / Hide Mask | `Space` |
| Toggle Sticky / Follow Mode | `s` |
| Move Mask (Sticky) | `Up` / `Down` / `Left` / `Right` |
| Pick Position on Screen | `p` |
| Slit Height + / - | `+` / `-` |
| Slit Width + / - / Full | `]` / `[` / `0` |
| Opacity + / - | `.` / `,` |
| Blur + / - | `b` / `Shift+B` |
| Select Mask Color | `c` |
| Quit Application | `Ctrl+Q` |
