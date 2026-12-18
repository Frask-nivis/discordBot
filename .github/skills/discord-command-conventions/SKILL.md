---
name: discord-command-conventions
description: Use whenever creating, modifying, reviewing, or testing Discord slash commands or cogs in this repository. Covers guilds, DMs, private channels, user installs when the bot is not installed in a server, and the project's established command patterns.
---

# Discord command conventions

Apply these conventions by default to every new or changed slash command in this
repository. Read the closest existing cog first; `cogs/pat.py`, `cogs/boop.py`,
and `cogs/glanze.py` are examples of commands that create image/GIF responses.

## Contexts and installs

- Unless the feature genuinely requires a narrower scope, decorate every
  application command with both:

  ```python
  @app_commands.allowed_contexts(
      guilds=True,
      dms=True,
      private_channels=True,
  )
  @app_commands.allowed_installs(guilds=True, users=True)
  ```

- `allowed_contexts` enables where a command can run; `allowed_installs`
  separately enables guild installs and user installs. Keep both: user installs
  are what let a person invoke the command in a server where the bot itself is
  not installed.
- Do not assume `interaction.guild` exists, that a target is a `discord.Member`,
  or that guild member lists, bot permissions, or server-only resources are
  available in DMs and user-installed contexts. If a feature needs those
  capabilities, guard the context explicitly and explain the limitation rather
  than implying it works everywhere.
- Add a focused test that checks all three allowed contexts and both install
  types, following `tests/test_pat.py` or `tests/test_boop.py`.

## Repository patterns

- Put each feature in its own cog under `cogs/`, expose an app command, and
  register the extension in `DiscordBot.setup_hook` in `main.py`.
- Use `discord.User` for targets that must also work outside guilds. Follow
  neighboring command names, descriptions, Indonesian user-facing messages,
  validation, and error-reporting patterns.
- Defer interactions before slow network or image work. Await Discord I/O;
  offload CPU-bound image/GIF generation with `asyncio.to_thread`.
- Resolve bundled assets relative to `Path(__file__).resolve()`, check that
  required files exist, and return a clear user-facing error if an asset or
  avatar cannot be read. Log generation failures; do not silently substitute a
  success-shaped response.
- For avatar compositions, use `target.display_avatar.read()`, preserve
  transparency, and keep the avatar at a sensible size comparable to the
  existing 100-pixel avatar treatments. Use `BytesIO` for generated uploads.
- When sending an attachment in an embed, make the embed image URL match the
  exact attachment filename (`attachment://<filename>`). Restrict
  `allowed_mentions` to the intended users and disable role/everyone mentions.
- Add behavior-focused tests with temporary assets where practical, and update
  `README.md` for user-visible commands or new required media assets.

## Before finishing

Verify the command is loaded by `main.py`, test its context/install metadata and
the behavior changed, and run syntax/type diagnostics or the smallest existing
test command that covers the change. Do not remove or overwrite user-provided
assets or unrelated worktree changes.
