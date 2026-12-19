"""Offline regression tests for the changed code.

Only Home Assistant's external dependencies are replaced; the relevant source
definitions are executed verbatim. If HA is installed, use its actual slugify.
These tests do not replace a real Home Assistant integration test.
"""
import ast
import logging
import math
import re
import unicodedata
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "goecharger"

try:
    from homeassistant.util import slugify
except ImportError:
    def slugify(value):
        value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
        return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def load_defs(file, names, context):
    path = ROOT / file
    tree = ast.parse(path.read_text())
    selected = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name in names:
                selected.append(node)
        elif isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id in names for t in node.targets):
                selected.append(node)
    code = ast.Module(body=selected, type_ignores=[])
    namespace = dict(context)
    exec(compile(code, str(path), "exec"), namespace)
    return namespace


class CoordinatorEntity:
    def __init__(self, coordinator):
        self.coordinator = coordinator


DOMAIN = "goecharger"
NAME = "go-e Charger"
BASE = dict(
    DOMAIN=DOMAIN, CONF_NAME="name", CONF_HOST="host",
    CONF_CHARGERS="chargers", CHARGER_API="charger_api",
    CONF_CORRECTION_FACTOR="correction_factor", CONF_SCAN_INTERVAL="scan_interval",
    _LOGGER=logging.getLogger(__name__),
    CoordinatorEntity=CoordinatorEntity, SensorEntity=type("SensorEntity", (), {}),
    SwitchEntity=type("SwitchEntity", (), {}),
    core=SimpleNamespace(HomeAssistant=object),
    config_entries=SimpleNamespace(ConfigEntry=object),
)
helper = load_defs("entity_ids.py", {"charger_entity_id"}, dict(DOMAIN=DOMAIN, slugify=slugify))
BASE["charger_entity_id"] = helper["charger_entity_id"]
sensor = load_defs("sensor.py", {
    "_sensorUnits", "_sensorStateClass", "_sensorDeviceClass", "_sensors",
    "_create_sensors_for_charger", "GoeChargerSensor", "async_setup_entry",
}, dict(BASE, UnitOfTemperature=SimpleNamespace(CELSIUS="°C"),
    UnitOfEnergy=SimpleNamespace(KILO_WATT_HOUR="kWh"),
    UnitOfPower=SimpleNamespace(KILO_WATT="kW"),
    SensorStateClass=SimpleNamespace(TOTAL_INCREASING="total_increasing"),
    SensorDeviceClass=SimpleNamespace(ENERGY="energy"),
    AMPERE="A", VOLT="V", CARD_ID="Card ID", PERCENT="%"))
switch = load_defs("switch.py", {
    "async_setup_entry", "async_setup_platform", "GoeChargerSwitch",
}, dict(BASE, GoeCharger=Mock()))
integration = load_defs("__init__.py", {
    "async_setup_entry", "async_unload_entry", "ChargerStateFetcher",
    "_update_poll_interval", "DEFAULT_UPDATE_INTERVAL", "MIN_UPDATE_INTERVAL",
}, dict(BASE, GoeCharger=Mock(), timedelta=timedelta))


class ConfigFlowStub:
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__()


class OptionsFlowStub:
    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}


class RequiredField:
    def __init__(self, key, *, default=None):
        self.key = key
        self.default = default


flow = load_defs("config_flow.py", {
    "ConfigFlowHandler", "OptionsFlowHandler", "DEFAULT_SCAN_INTERVAL",
    "MIN_SCAN_INTERVAL", "MAX_SCAN_INTERVAL",
}, dict(BASE, math=math, callback=lambda fn: fn,
        config_entries=SimpleNamespace(ConfigFlow=ConfigFlowStub,
                                       OptionsFlowWithReload=OptionsFlowStub),
        vol=SimpleNamespace(Required=RequiredField, Optional=RequiredField,
                            Schema=lambda x: x)))


class TestEntities(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.coordinator = SimpleNamespace(data={}, async_refresh=AsyncMock())
        self.hass = SimpleNamespace(data={DOMAIN: {"coordinator": self.coordinator, "api": {}}})

    def test_all_sensor_ids_and_identity(self):
        for name in (NAME, "Wallbox Garage 2", "Ladesäule Süd", "goecharger"):
            entities = sensor["_create_sensors_for_charger"](name, self.hass, 1.0)
            self.assertEqual(len(entities), 49)
            self.assertEqual(len({e.entity_id for e in entities}), 49)
            for e in entities:
                self.assertRegex(e.entity_id, r"^sensor\.[a-z0-9_]+$")
                self.assertEqual(e.unique_id, name + "_" + e._attribute)
                self.assertEqual(e.device_info["identifiers"], {(DOMAIN, name)})
            if name == NAME:
                self.assertIn("sensor.goecharger_go_e_charger_wifi_ssid", {e.entity_id for e in entities})
            for e in entities:
                if e._attribute in ("p_l1", "p_l2", "p_l3", "p_n", "p_all"):
                    self.assertEqual(e.unit_of_measurement, "kW")

    def test_existing_valid_id_unchanged(self):
        self.assertEqual(helper["charger_entity_id"]("sensor", "garage", "wifi_ssid"),
                         "sensor.goecharger_garage_wifi_ssid")

    async def test_saved_factor_is_used_without_changing_entity_identity(self):
        self.coordinator.data = {NAME: {"energy_total": 100, "current_session_charged_energy": 10}}
        entry = SimpleNamespace(data={"name": NAME, "correction_factor": "1.0"},
                                options={"correction_factor": "1.1"})
        add = Mock()
        await sensor["async_setup_entry"](self.hass, entry, add)
        entities = {e._attribute: e for e in add.call_args.args[0]}
        self.assertAlmostEqual(entities["energy_total_corrected"].state, 110)
        self.assertAlmostEqual(entities["current_session_charged_energy_corrected"].state, 11)
        self.assertEqual(entities["energy_total"].state, 100)
        self.assertEqual(entities["energy_total_corrected"].unique_id, NAME + "_energy_total_corrected")

    async def test_switch_config_entry(self):
        add = Mock()
        entry = SimpleNamespace(as_dict=lambda: {"data": {"name": NAME, "host": "example"}})
        await switch["async_setup_entry"](self.hass, entry, add)
        self.check_switch(add.call_args.args[0][0])

    async def test_switch_yaml(self):
        add = Mock()
        await switch["async_setup_platform"](self.hass, {}, add, {
            "chargers": [[{"name": NAME}]], "charger_api": {NAME: Mock()},
        })
        self.check_switch(add.call_args.args[0][0])

    def check_switch(self, entity):
        self.assertEqual(entity.entity_id, "switch.goecharger_go_e_charger_allow_charging")
        self.assertEqual(entity.unique_id, NAME + "_allow_charging")
        self.assertEqual(entity.device_info["identifiers"], {(DOMAIN, NAME)})


class TestLifecycle(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.api = {}
        self.coordinator = SimpleNamespace(data={}, async_refresh=AsyncMock())
        self.hass = SimpleNamespace(
            data={DOMAIN: {"coordinator": self.coordinator, "api": self.api,
                           "entry_scan_intervals": {}, "legacy_scan_interval": None}},
            config_entries=SimpleNamespace(
                async_forward_entry_setups=AsyncMock(),
                async_unload_platforms=AsyncMock(return_value=True),
            ),
        )
        self.entry = SimpleNamespace(data={"name": NAME, "host": "example"}, options={})

    async def test_setup_awaits_both_platforms(self):
        self.assertTrue(await integration["async_setup_entry"](self.hass, self.entry))
        self.coordinator.async_refresh.assert_awaited_once()
        self.hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(
            self.entry, ["sensor", "switch"])
        self.assertIn(NAME, self.api)

    async def test_unload_success(self):
        self.api[NAME] = Mock()
        self.assertTrue(await integration["async_unload_entry"](self.hass, self.entry))
        self.hass.config_entries.async_unload_platforms.assert_awaited_once_with(
            self.entry, ["sensor", "switch"])
        self.assertNotIn(NAME, self.api)

    async def test_unload_failure_preserves_api(self):
        charger = self.api[NAME] = Mock()
        self.hass.config_entries.async_unload_platforms.return_value = False
        self.assertFalse(await integration["async_unload_entry"](self.hass, self.entry))
        self.assertIs(self.api[NAME], charger)

    async def test_shared_poll_interval_recalculates_on_setup_and_unload(self):
        self.entry.data["scan_interval"] = 60
        self.entry.options["scan_interval"] = 30
        await integration["async_setup_entry"](self.hass, self.entry)
        self.assertEqual(self.coordinator.update_interval, timedelta(seconds=30))
        other = SimpleNamespace(data={"name": "second", "host": "example2", "scan_interval": 10}, options={})
        await integration["async_setup_entry"](self.hass, other)
        self.assertEqual(self.coordinator.update_interval, timedelta(seconds=10))
        await integration["async_unload_entry"](self.hass, other)
        self.assertEqual(self.coordinator.update_interval, timedelta(seconds=30))
        await integration["async_unload_entry"](self.hass, self.entry)
        self.assertEqual(self.coordinator.update_interval, timedelta(seconds=20))

    async def test_legacy_yaml_interval_is_preserved(self):
        self.hass.data[DOMAIN]["legacy_scan_interval"] = timedelta(seconds=15)
        self.entry.data["scan_interval"] = 60
        await integration["async_setup_entry"](self.hass, self.entry)
        self.assertEqual(self.coordinator.update_interval, timedelta(seconds=15))
        await integration["async_unload_entry"](self.hass, self.entry)
        self.assertEqual(self.coordinator.update_interval, timedelta(seconds=15))

    async def test_unload_while_fetching(self):
        self.api.update({NAME: Mock(), "other": Mock()})
        self.coordinator.data = {NAME: {"car_status": "old"}, "other": {"car_status": "old"}}
        fetcher = integration["ChargerStateFetcher"](self.hass)
        fetcher.coordinator = self.coordinator

        async def executor(job):
            self.api.pop(NAME, None)
            return {"car_status": "new"}

        self.hass.async_add_executor_job = executor
        result = await fetcher.fetch_states()
        self.assertEqual(result, {"other": {"car_status": "new"}})
        self.assertEqual(self.coordinator.data[NAME], {"car_status": "old"})


class TestOptionsFlow(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entry = SimpleNamespace(data={"name": NAME, "host": "example",
                                           "scan_interval": 20, "correction_factor": "1.0"},
                                     options={})
        self.options = flow["ConfigFlowHandler"].async_get_options_flow(self.entry)
        self.options.config_entry = self.entry

    async def test_sync_factory_and_original_settings_in_form(self):
        self.assertIsInstance(self.options, flow["OptionsFlowHandler"])
        result = await self.options.async_step_init()
        self.assertEqual(result["type"], "form")
        defaults = {f.key: f.default for f in result["data_schema"]}
        self.assertEqual(defaults, {"scan_interval": 20, "correction_factor": "1.0"})

    async def test_existing_options_have_priority(self):
        self.entry.options = {"scan_interval": 40, "correction_factor": "1.05"}
        result = await self.options.async_step_init()
        self.assertEqual({f.key: f.default for f in result["data_schema"]}, self.entry.options)

    async def test_valid_save_only_writes_options(self):
        self.entry.options = {"unrelated": True}
        data_before = dict(self.entry.data)
        result = await self.options.async_step_init({"scan_interval": 30, "correction_factor": "1.1"})
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"], {"unrelated": True, "scan_interval": 30, "correction_factor": "1.1"})
        self.assertEqual(self.entry.data, data_before)

    async def test_invalid_settings_are_rejected(self):
        for seconds, factor in ((9, "0"), (86401, "-1"), (0, "nan"), (9, "inf"), (9, "not-a-number")):
            with self.subTest(seconds=seconds, factor=factor):
                result = await self.options.async_step_init({"scan_interval": seconds, "correction_factor": factor})
                self.assertEqual(result["type"], "form")
                self.assertEqual(result["errors"], {"scan_interval": "invalid_scan_interval", "correction_factor": "invalid_correction_factor"})


if __name__ == "__main__":
    unittest.main()
