# go-eCharger – compatibility fork 0.27.2 (candidate)

Based on [cathiele/homeassistant-goecharger](https://github.com/cathiele/homeassistant-goecharger), version 0.27.0, commit 1d28e0f582e0a99354b520d26e1d867948e5d58c. With sincere thanks to Carsten Thiele and all upstream contributors for sharing their work. The original MIT license and copyright notice (2019–2022, Carsten Thiele) are retained in LICENSE. This independent fork is neither an official go-e integration nor endorsed by the upstream maintainers. Please use the fork’s own issue tracker for issues introduced by these modifications.

## Changes

- Generate Home Assistant-compatible entity IDs for all 49 sensors and the switch with Home Assistant's slugify, including YAML discovery ([upstream issue #118](https://github.com/cathiele/homeassistant-goecharger/issues/118)). Example: sensor.goecharger_go_e_charger_wifi_ssid.
- Preserve the integration domain, unique IDs, names, device identifiers, API dependency and charging control behavior.
- Await both platform setups during config-entry setup; unload both platforms before removing their API object.
- Iterate over a stable API snapshot during asynchronous polling, skip removed charger objects and drop stale removed entries ([upstream issue #117](https://github.com/cathiele/homeassistant-goecharger/issues/117)).
- Use UnitOfPower.KILO_WATT for the power unit; displayed unit remains kW.

### Version 0.27.2 – settings dialog

- Implement Home Assistant's options flow using `OptionsFlowWithReload`.
  The previous flow referenced a missing class, so opening the settings failed.
- Prefill the polling interval and energy correction factor from the existing
  options or original configuration. Validate both and reload the existing
  entry when saving. The charger name, host, device and entity identities
  are not changed by this dialog.
- Respect the configured polling interval (10–86400 seconds). All chargers
  use one coordinator; it uses the shortest configured interval, including
  legacy YAML chargers. The default remains 20 seconds.
- Apply the saved correction factor only to corrected energy readings;
  changing it can affect the continuity of those energy statistics.
- Provide English and German settings labels and validation messages.

## Tests

Run `python -m unittest discover -s tests -v` and `python -m compileall -q custom_components tests`.
Fifteen offline regression tests passed locally. They execute the relevant source definitions against mock HA dependencies and a stand-in slugification function if HA is not installed. They are not end-to-end Home Assistant or live charger tests; compatibility with future HA releases cannot be guaranteed.

## Deployment checklist

1. Create a fresh Home Assistant backup and ensure it completes.
2. Record current integration version, entity IDs, registry associations, charging state and power/energy sensor values.
3. Add https://github.com/nvormund/homeassistant-goecharger as an Integration custom repository in HACS or Marketplace. Select 0.27.2 (enable pre-release versions if needed). Verify that HACS is managing only one repository for the goecharger domain. Alternatively, test replacement of the custom_components/goecharger directory in a separate HA test instance.
4. Keep the existing integration configuration entry; do not delete/re-add it. Make sure a subsequent HACS update cannot silently restore old code.
5. Restart; check setup and logs, look for invalid entity IDs, compare entity registry and dashboard/automation references, check availability and plausible power/energy/charger status values. Registry migration, name collisions, and actual API calls require real HA testing. Check switching only with explicit permission in a safe charging situation.
6. If errors or missing entities occur, restore the original integration files (or backup) and restart.

7. Open the integration settings dialog, check the shown values without changing the existing connection, correction factor or polling interval, and verify entity IDs and automation references.

Version 0.27.1 was tested on a single live Home Assistant 2026.12 installation. The settings changes in 0.27.2 still need live verification.
