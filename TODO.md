# Todo
This document describes what need to be changed or added due to the changes made by [matrix-synapse](https://github.com/matrix-org/synapse/releases). Only major release of Synapse (x.y.0) will be included here.

## Regular
1. More tests for CI

## Synapse
All documented Admin APIs up to Synapse 1.167.1 are implemented.

### Completed
- **1.49.0**: Federation status admin APIs ([#11407](https://github.com/matrix-org/synapse/issues/11407)) (live integration test pending)
- **1.61.0**: Update a user's password without logging out devices ([#12952](https://github.com/matrix-org/synapse/issues/12952))
- **1.64.0**: `room_type` field in room list/details responses ([#13208](https://github.com/matrix-org/synapse/issues/13208))
- **1.66.0**: `forgotten` status in room details response ([#13503](https://github.com/matrix-org/synapse/issues/13503))
- **1.68.0**: `Room.messages()` ([#13672](https://github.com/matrix-org/synapse/issues/13672)) and `User.find_by_external_id()` ([#13810](https://github.com/matrix-org/synapse/issues/13810))
- **1.72.0**: `User.find_by_threepid()` ([#14405](https://github.com/matrix-org/synapse/issues/14405))
- **Through 1.167.1**: Synced user (v3 list, suspend, memberships, invite/join counts, cross-signing replacement, redact/status, device create, registration token null/zero handling), room (filters, state type filter, messages, timestamp_to_event, hierarchy; removed `delete_old`/`purge_room`/`shutdown_room`), media/stats (`query_media`, `quarantine_changes`, `largest_rooms`, `keep_profiles`/timestamp fixes), management (version v1.94 response, event report filter/delete, scheduled tasks, server announcements, fetch event, experimental features, background updates `enabled`/`event_resign`, server notices `type`/`state_key`/txn; removed `delete_group`), and client API v3 paths.

