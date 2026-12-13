# Context

## Installation Module

The installation module applies harness-managed setup to one or more install targets.

## Install Target

`yuta install` accepts `claude` and `codex`. Either target installs shared skills and the `yuta` executable before setting up the selected agent. `all` sets up both agents. `shared` installs the executable and skills.

## Shared Phase

The shared phase links the shared skills and the `yuta` executable.

## Target Adapter

A target adapter applies managed setup for one tool without changing another target's files.

## Managed Content

Managed content is harness-owned configuration that the installer may replace on later runs.

## Ownership Marker

An ownership marker identifies managed content. Content without a marker remains user-owned.

## User-Owned Collision

A user-owned collision is an existing path or configuration entry that conflicts with harness content. The installer preserves it, except a conflicting non-symlink skill path stops installation.
