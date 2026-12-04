"""Tests for the heating status of the room thermostat and the permanent connection.

The heating status is not broadcast. The thermostat sends it as a notification
(object 0065, property F8: 01 = heating, 00 = not heating) over an open GATT
connection, so the integration keeps one open.
"""
import asyncio
import types
import unittest

from tests import _stubs
from tests.test_coordinator import make_coordinator

gira_ble = _stubs.load("gira_ble")


def make_client(thermostat=True):
    """A client whose hass runs callbacks at once instead of through an event loop."""
    hass = types.SimpleNamespace(
        loop=types.SimpleNamespace(call_soon_threadsafe=lambda func, *args: func(*args))
    )
    return gira_ble.GiraBLEClient(hass, "AA:BB:CC:DD:EE:FF", "Thermostat", thermostat)


class ParsePayloadTest(unittest.TestCase):
    def test_heating_status(self):
        # Notifications as logged when the target temperature was raised / lowered
        self.assertEqual(
            gira_ble.parse_thermostat_payload(bytes.fromhex("f7006501f8100101")),
            {"heating": True},
        )
        self.assertEqual(
            gira_ble.parse_thermostat_payload(bytes.fromhex("f7006501f8100100")),
            {"heating": False},
        )

    def test_status_without_value_is_ignored(self):
        self.assertEqual(
            gira_ble.parse_thermostat_payload(bytes.fromhex("f7006501f81001")), {}
        )

    def test_temperatures(self):
        self.assertEqual(
            gira_ble.parse_thermostat_payload(bytes.fromhex("f7014101fe10010c05")),
            {"temperature": 20.58},
        )
        self.assertEqual(
            gira_ble.parse_thermostat_payload(bytes.fromhex("f7006501ff100105dc")),
            {"setpoint": 15.0},
        )

    def test_confirmation_of_a_written_setpoint(self):
        # The thermostat answers a write with F5 and then reports the new value
        self.assertEqual(
            gira_ble.parse_thermostat_payload(bytes.fromhex("f5006501f51001")), {}
        )
        self.assertEqual(
            gira_ble.parse_thermostat_payload(bytes.fromhex("f7006501f510010c4c")),
            {"setpoint": 22.0},
        )

    def test_invalid_temperature_is_ignored(self):
        self.assertEqual(
            gira_ble.parse_thermostat_payload(bytes.fromhex("f7014101fe10017fff")), {}
        )

    def test_broadcast_with_device_bytes(self):
        self.assertEqual(
            gira_ble.parse_thermostat_payload(bytes.fromhex("4a090115f7014101fe10010c05")),
            {"temperature": 20.58},
        )

    def test_other_frames_give_nothing(self):
        for frame in ("f7032001f61001ff", "fb03f4019c10020001", ""):
            self.assertEqual(
                gira_ble.parse_thermostat_payload(bytes.fromhex(frame)), {}, frame
            )


class CoordinatorUpdateTest(unittest.TestCase):
    def setUp(self):
        self.coordinator = make_coordinator()
        self.coordinator.async_update_listeners = self._listeners_called
        self.listener_calls = 0

    def _listeners_called(self):
        self.listener_calls += 1

    def test_values_are_merged(self):
        self.coordinator.data = {"temperature": 20.5, "setpoint": 15.0}
        self.coordinator.async_apply_thermostat_update({"heating": True})
        self.assertEqual(
            self.coordinator.data,
            {"temperature": 20.5, "setpoint": 15.0, "heating": True},
        )
        self.assertEqual(self.listener_calls, 1)

    def test_works_before_the_first_broadcast(self):
        self.coordinator.async_apply_thermostat_update({"heating": False})
        self.assertEqual(self.coordinator.data, {"heating": False})
        self.assertEqual(self.listener_calls, 1)

    def test_unchanged_values_do_not_notify(self):
        self.coordinator.async_apply_thermostat_update({"heating": True})
        self.coordinator.async_apply_thermostat_update({"heating": True})
        self.assertEqual(self.listener_calls, 1)
        self.coordinator.async_apply_thermostat_update({"heating": False})
        self.assertEqual(self.listener_calls, 2)


class NotificationTest(unittest.TestCase):
    def setUp(self):
        self.client = make_client()
        self.updates = []
        self.client.set_update_callback(self.updates.append)

    def test_heating_status_is_passed_on(self):
        self.client._on_notification(None, bytearray.fromhex("f7006501f8100101"))
        self.client._on_notification(None, bytearray.fromhex("f7006501f8100100"))
        self.assertEqual(self.updates, [{"heating": True}, {"heating": False}])

    def test_temperatures_are_passed_on(self):
        # The device does not broadcast while a connection is open, so the
        # notifications have to carry the temperatures
        self.client._on_notification(None, bytearray.fromhex("f7014101fe10010c05"))
        self.client._on_notification(None, bytearray.fromhex("f7006501ff100105dc"))
        self.assertEqual(
            self.updates, [{"temperature": 20.58}, {"setpoint": 15.0}]
        )

    def test_other_notifications_are_not_passed_on(self):
        self.client._on_notification(None, bytearray.fromhex("f5006501f51001"))
        self.assertEqual(self.updates, [])

    def test_without_callback_nothing_happens(self):
        client = make_client()
        client._on_notification(None, bytearray.fromhex("f7006501f8100101"))


class PersistentConnectionTest(unittest.TestCase):
    def setUp(self):
        self.original = (
            gira_ble.establish_connection,
            getattr(gira_ble.bluetooth, "async_ble_device_from_address", None),
        )
        self.connections = []
        gira_ble.bluetooth.async_ble_device_from_address = lambda hass, address: object()

        async def establish_connection(
            client_class, device, name, disconnected_callback=None, **kwargs
        ):
            fake = FakeBleakClient(disconnected_callback)
            self.connections.append(fake)
            return fake

        gira_ble.establish_connection = establish_connection

    def tearDown(self):
        gira_ble.establish_connection = self.original[0]
        if self.original[1] is None:
            del gira_ble.bluetooth.async_ble_device_from_address
        else:
            gira_ble.bluetooth.async_ble_device_from_address = self.original[1]

    def test_connect_enables_notifications_and_keeps_the_connection(self):
        client = make_client()
        asyncio.run(client._async_connect_persistent())
        fake = self.connections[0]
        self.assertIs(client._client, fake)
        self.assertIs(client._notify_client, fake)
        self.assertEqual(fake.notify[0], gira_ble.GIRA_NOTIFY_CHARACTERISTIC_UUID)
        self.assertTrue(fake.is_connected)

    def test_failing_notification_setup_closes_the_connection(self):
        client = make_client()

        async def failing_start_notify(*args):
            raise gira_ble.BleakError("no notifications")

        async def connect():
            await client._async_connect_persistent()

        async def establish_connection(client_class, device, name, **kwargs):
            fake = FakeBleakClient(kwargs.get("disconnected_callback"))
            fake.start_notify = failing_start_notify
            self.connections.append(fake)
            return fake

        gira_ble.establish_connection = establish_connection
        with self.assertRaises(gira_ble.BleakError):
            asyncio.run(connect())
        self.assertFalse(self.connections[0].is_connected)
        self.assertIsNone(client._client)

    def test_dropped_connection_wakes_the_keepalive_loop(self):
        client = make_client()
        asyncio.run(client._async_connect_persistent())
        self.assertFalse(client._disconnected.is_set())
        fake = self.connections[0]
        fake.is_connected = False
        client._on_disconnected(fake)
        self.assertIsNone(client._client)
        self.assertTrue(client._disconnected.is_set())

    def test_no_idle_disconnect_while_persistent(self):
        client = make_client()
        client._persistent = True
        timers_before = len(_stubs.timers)
        client._schedule_idle_disconnect()
        self.assertEqual(len(_stubs.timers), timers_before)

    def test_idle_disconnect_without_persistent_connection(self):
        client = make_client()
        timers_before = len(_stubs.timers)
        client._schedule_idle_disconnect()
        self.assertEqual(len(_stubs.timers), timers_before + 1)

    def test_only_the_thermostat_keeps_a_connection(self):
        # hass has no async_create_background_task here: starting a task would fail
        shutter = make_client(thermostat=False)
        shutter.async_start_persistent()
        self.assertFalse(shutter._persistent)
        self.assertIsNone(shutter._keepalive_task)

    def test_persistent_connection_can_be_switched_off(self):
        gira_ble.THERMOSTAT_PERSISTENT_CONNECTION = False
        try:
            client = make_client()
            client.async_start_persistent()
            self.assertFalse(client._persistent)
            self.assertIsNone(client._keepalive_task)
        finally:
            gira_ble.THERMOSTAT_PERSISTENT_CONNECTION = True


class FakeBleakClient:
    def __init__(self, disconnected_callback=None):
        self.is_connected = True
        self.disconnected_callback = disconnected_callback
        self.notify = None

    async def start_notify(self, uuid, callback):
        self.notify = (uuid, callback)

    async def disconnect(self):
        self.is_connected = False


if __name__ == "__main__":
    unittest.main()
