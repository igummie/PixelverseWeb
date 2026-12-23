# Pixelverse Web

multiplayer 2D build/break game using a custom canvas engine and a Python backend.

## Features

- Build and break blocks in a 2D tile world
- Multi-page flow: Main page → Login/Register page → World Selection page → Game page
- Join any world by name from the world selection screen
- Real-time multiplayer (players in same world see each other + tile updates)
- Custom client-side rendering/loop (no game framework)
- **Atlas texture variants** – blocks can specify multiple atlas rectangles and the engine
  picks one deterministically per‑tile, reducing visual repetition.  Variants can be
  edited in the atlas editor alongside the existing animation frame support.
- **Weather editor** – define multi‑layered world weather with parallax,
  scrolling and looping effects using a new web UI (`/weather-editor.html`).
  The editor now supports a global background color and layers that can be
  hidden individually, or be simple solid fills or basic shapes
  (rectangles/circles) in addition to atlas textures. Web and s&box clients
  share the same color and camera-relative parallax behavior. Backgrounds are
  identified by their own `BACKGROUND_ID` field.
- **World editor** – edit foreground blocks and wallpaper tiles in saved worlds,
  resize worlds, toggle layer or block-type visibility, and add or erase trees,
  dropped items, and gems. Drag entity tools across the canvas, set a random gem
  amount range, use a square paint/erase brush or connected-area paint bucket,
  and keep edits staged until explicitly saving the world.
- **User editor** – manage registered accounts, guest profiles, and s&box-linked
  profiles. Admins and Owners can edit inventories, gems, slots, name colors, and
  permission levels and view each profile's last successful login; Mods can kick,
  ban, and unban lower-ranked profiles. Bans last
  until an authorized user unbans the profile. Owners can delete non-Owner accounts
  and profiles with a separate PIN; current and Owner profiles are protected. Owners
  can preview and purge offline regular guests by days since their last server connection;
  s&box-linked and Owner profiles are excluded.
- Permission levels are Player, Mod, Admin, and Owner. Admin-only game commands
  and developer editors require an Admin or Owner account; the developer PIN
  remains an Owner-level bootstrap override.
- Persistent world and user data in SQLite (`data/db/game.db`)
- s&box sign-in through verified Facepunch auth tokens, with platform profiles and inventories saved by the existing backend
- If a world does not exist, it is created automatically when entered
- Admin and Owner chat commands can set the current world's weather with
  `/weather <id>`; the value is saved per-world and survives restarts.

## Run

1. Install dependencies:

   ```bash
   py -m pip install -r requirements.txt
   ```

2. Start server:

   ```bash
   py app.py
   ```

   Or on Windows:

   ```bat
   install.bat
   start.bat
   ```

3. Open:

   ```
   http://localhost:8080
   ```

4. Open the URL in multiple tabs/devices and join the same world name.

Developer tools are protected by the PIN `2468` by default. To change it, add
`PIXELVERSE_DEV_PIN=your-pin` to a local `.env` file in the project root, or set
the `PIXELVERSE_DEV_PIN` environment variable before starting the server. A
successful unlock is remembered by that browser for one hour.
The PIN grants full Owner-level editor access for bootstrapping role assignments.
After signing in, Admin and Owner accounts can access the developer editors; Mods
can access the User Editor's moderation controls.

Deleting a User Editor account or profile requires the separate PIN `0000` by
default. Set `PIXELVERSE_USER_DELETE_PIN` to change it. Deletion disconnects active
sessions and removes linked s&box profile records. The same PIN is required for
guest purges. Since older guest profiles did not record server connections, they begin
tracking when this update first initializes the database.
Last-login timestamps are recorded on successful registered, guest, and s&box sign-ins.
Existing profiles may show "not recorded" until their next sign-in because historical
login times were not retained.

## Database

- World and account data are saved in `data/db/game.db`.
- Worlds persist after server restart.
- Users can register/login and then enter worlds.
- s&box clients authenticate with `POST /api/auth/sbox`; the backend validates the short-lived token with Facepunch and issues the same session token used by world and inventory APIs.
- s&box accounts are stored in `sbox_profiles`; device-based guests remain in `guest_profiles`. Existing password accounts and guest profiles are not automatically linked to s&box accounts.

## Next steps you can add

- Collision and gravity/jumping
- Inventory and block types
- Per-user inventory slot limit (debug-adjustable and purchasable with gems, stored in DB)
- World persistence to a database
- Authentication and anti-cheat server validation
- Private/public world permissions
