import subprocess
import unittest
from unittest.mock import patch

from omarchy_cast import discovery, receiver


def record(proto, address):
    return f'=;eth0;{proto};Room;_omarchycast._tcp;local;room.local;{address};4713;"name=Room"\n'


class DiscoveryTests(unittest.TestCase):
    @patch.object(discovery, "_local", return_value=False)
    def test_address_family_is_independent_of_transport(self, local):
        data = record("IPv4", "2001:db8::1") + record("IPv6", "192.0.2.1")
        hosts = discovery._parse_hosts(data + data)
        self.assertEqual([h["address"] for h in hosts], ["192.0.2.1"])
        self.assertEqual(hosts[0]["proto"], "IPv4")

    @patch.object(discovery, "_local", return_value=True)
    def test_hide_self(self, local):
        self.assertFalse(discovery._parse_hosts(record("IPv4", "192.0.2.2")))

    @patch.object(discovery, "_local", return_value=False)
    @patch.object(subprocess, "run")
    def test_timeout_keeps_complete_records(self, run, local):
        data = record("IPv4", "192.0.2.3") + "=;partial"
        run.side_effect = subprocess.TimeoutExpired("browse", 6, output=data.encode())
        self.assertEqual(discovery.discover()[0]["address"], "192.0.2.3")

    @patch.object(subprocess, "Popen")
    def test_bound_address_and_service_share_hostname(self, popen):
        r = receiver.Receiver()
        r.listen = "192.0.2.4"
        popen.return_value.poll.return_value = None
        r.start_publisher()
        address, service = [call.args[0] for call in popen.call_args_list]
        self.assertEqual(address[-1], r.listen)
        self.assertEqual(service[service.index("-H") + 1], address[-2])
        r.stop_publisher()
        self.assertEqual(popen.return_value.terminate.call_count, 2)

    @patch.object(subprocess, "Popen")
    def test_wildcard_uses_default_hostname(self, popen):
        r = receiver.Receiver()
        r.listen = "0.0.0.0"
        r.start_publisher()
        popen.assert_called_once()
        self.assertNotIn("-H", popen.call_args.args[0])
