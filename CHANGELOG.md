# Changelog

## Unreleased

### Added
- Heating status of the room thermostat (`hvac_action`: heating / idle). The
  thermostat reports it only as a notification over an open Bluetooth connection
  (object 0065, property F8: 01 = heating, 00 = not heating), not in the
  broadcasts. The integration therefore keeps a connection to the thermostat open
  and opens it again after it dropped. While it is open the Gira app cannot
  connect and one connection slot of the Bluetooth proxy is used;
  `THERMOSTAT_PERSISTENT_CONNECTION` in `gira_ble.py` switches this off. The
  status is read once after connecting and then every minute; the device itself
  switches it only after a dead time of about 30 s after a change of the target
  temperature.
- The measured and target temperature are also taken from the notifications of
  the open connection, since the device does not broadcast while it is connected.

## Release 1.3.0

### Added
- Gira room thermostat (read only): measured and target temperature as sensors,
  taken from the Bluetooth broadcasts (no connection needed). Choose the device
  type "Room thermostat" when adding the device. The target temperature is
  confirmed by logs, the measured temperature is very likely, see
  `GIRA_SYSTEM_3000_BLUETOOTH.md`.
- Week schedule of the room thermostat, in the text format of the MAX! integration
  (`5,06:00,21,18:00,5`): a text entity per weekday, buttons to transfer, discard
  and read the schedule, and a switch "Wochenplan aktiv". The schedule is written
  to the time program of the thermostat ("Erweitert" mode, up to 40 switch
  points) and the clock of the thermostat is set when it is transferred.
- Dashboard card "Gira Wochenprofil" (`custom:gira-week-profile-card`) to view and
  edit the week schedule, in the look of the MAX! week profile card. The integration
  loads it automatically, no dashboard resource is needed.

## Release 1.2.0

### Added
- Opening / closing state. The cover now shows "opening" or "closing" right
  after a command, without waiting for the device. The end of the movement is
  taken from the movement status broadcast of the device, a reported target
  position, or an estimate from the travelled distance (about 0.65 s per percent).
  The estimated end position is corrected by the next position broadcast.
- Translations (English and German) for the config flow and for error messages.
- The config flow checks that the device can be reached and paired before the
  entry is created. MAC addresses are accepted in the usual spellings
  (`AA:BB:..`, `aa-bb-..`, `AABB..`). Errors are specific (device not found,
  cannot connect, invalid address).
- Unit tests and a CI workflow (ruff and unit tests) in addition to the existing
  hassfest and HACS validation.
- Debug logging of changed advertisements, to analyse what the device sends.

### Changed
- Entity and device identifiers are based on the MAC address instead of the
  config entry ID. Existing entries are migrated automatically on startup.
- The device is registered with manufacturer, model and the Bluetooth
  connection, so it is shown correctly in the device registry.
- The connection to the device is kept open for 10 s after a command, so that
  follow-up commands (stop, slider) do not have to connect again.
- The cover uses an assumed state, so the open and close buttons stay usable
  while the position is not yet known or still shows the old end position.
- README rewritten (installation, setup, Bluetooth proxy notes, limitations).

### Fixed
- Failed commands are now shown to the user as an error instead of being
  swallowed. Error messages are translated.
- A command now fails after at most 20 s if the device or Bluetooth proxy cannot
  be reached; before, it could hang for a minute or more.
- Fixed the deprecated `device_registry.async_get_device` lookup.
- The coordinator no longer fails before the first broadcast has been received.
- Removed unused imports and variables.

### Known limitations
- The position and movement status are only sent by the device every few
  seconds and can arrive with a delay (observed 15 s up to about 50 s, longer
  when the Bluetooth proxy is busy with other connections).
- The movement status value for "moving up" has not been observed yet. It is only
  used to detect that the shutter has stopped.
- The slat position (property 0xF5) is not evaluated.
