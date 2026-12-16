---
name: app-icon
description: Design, build and install a macOS app icon from an SVG — variants, SVG to .icns, Dock-size previews, installing the app to see it in the real Dock, and reverting. Use whenever the user wants a new or changed app icon, product icon, Dock icon, logo tile or .icns for a Mac app (Electron, Tauri, Swift), asks for icon variations, says an icon "doesn't look good in the Dock", or wants to go back to an earlier icon, even if they never say "icns".
---

# App icon

Icon work comes in bursts: many quick variants, a pick, an install to see it in the Dock, and often a revert. This skill holds the steps and the rules the user has already settled, so a session does not rebuild them.

## Rules the user has already decided

Check every variant against these before you show it. They come from rounds where the user rejected icons for breaking them.

- **It must read at Dock size.** The mark fills most of the tile: about 70% or more of its width, edge to edge where the idea allows. A thin or small mark that looks fine at 1024px disappears in the Dock. Judge every variant from the 64px and 128px previews, never from the 1024px render.
- **It sits on a 12px grid.** In the 1024 viewBox, every edge, stroke width, gap and corner of the artwork is a multiple of 12. Snapped edges stay sharp when macOS scales the icon down.
- **Flat, with no gradients.** One solid fill per shape, sharp lines, and no shading, sheen, glow, drop shadow, emboss or texture filter. If the user asks for a 3D or embossed look, do it as a variant and say that it breaks this rule.
- **High resolution.** The source is a vector SVG. The .icns is built from a 1024px render, never from an upscaled bitmap.
- **Keep the macOS tile.** Use the standard rounded square: `x=100 y=100 width=824 height=824 rx=185` in a 1024 viewBox, with a transparent outside. The Dock lines icons up by this tile.

## Steps

1. **Find the current icon.** Look for the source SVG and the .icns the build uses, e.g. `packaging/icon.svg` and `packaging/icon.icns`, and the line that points to them (Electron Forge: `packagerConfig.icon` in `forge.config.*`, without the extension). Note the commit that last changed them: that is the revert point. Done when you know both paths and that commit.
2. **Make variants.** Write each as its own SVG in a scratch folder, not over the real icon. Change one thing per variant (colour, weight, letterform, mark size) so the user can say which one they like. Keep text live in the SVG, but use a font that is on every Mac, or convert it to paths. Done when every variant passes the rules above.
3. **Preview at Dock size.** Run `scripts/svg-to-icns.sh <variant.svg> <scratch>/<name>.icns <scratch>/<name>-previews` for each variant. Show the user the 128px and 64px previews side by side, with the 1024px render for detail. Done when the user picks one or asks for changes.
4. **Make it the icon.** Copy the chosen SVG over the real source, and build the real .icns from it with the same script. Package the app, then check that the bundle has the new icon. In Electron, run `cmp <icns> <App>.app/Contents/Resources/electron.icns`. Done when `cmp` prints nothing.
5. **See it in the Dock.** Quit the running app first. Then:
   ```sh
   rm -rf /Applications/<App>.app && ditto <built>.app /Applications/<App>.app
   touch /Applications/<App>.app && killall Dock
   open /Applications/<App>.app
   ```
   macOS caches icons. `touch` and `killall Dock` make it reload them. Ask the user to look at the Dock, or take a screenshot with `screencapture -x` and crop the Dock. Only replace an app in /Applications if the user asked you to install it. Otherwise open the built app where it is.
6. **Commit, or revert.** If the user keeps it, commit the SVG and .icns together on a branch, and follow the repo's commit rules. If the user wants the old icon back ("revert", "looks ugly", "go back"), restore both files from the revert point: `git checkout <commit> -- <svg> <icns>`. Then repeat steps 4 and 5 so the Dock shows the old icon again.

## Notes

- `scripts/svg-to-icns.sh` renders with headless Chrome when it is installed. Chrome draws SVG text and filters as a browser does. Without Chrome the script falls back to Quick Look (`qlmanage`), which can draw fonts differently. It builds every iconset size from 16px to 512px@2x with `sips`, and packs them with `iconutil`.
- To check an existing .icns, run `iconutil -c iconset <file.icns> -o <dir>` and look at the PNGs.
- A Dock that still shows the old icon after install is a cache problem, not a build problem, if `cmp` passed. Run `touch` and `killall Dock` again.
