import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from check_workspace_compatibility import (
    check_contract, compare_snapshot, snapshot, FIELDS, REPOS, RELEASE_ARTIFACTS, SCHEMA_VERSION, SOURCE_HASH_FORMAT,
)


class ManifestTests(unittest.TestCase):
    def test_all_26_fields_are_required_in_each_payload_endpoint(self):
        self.assertEqual(len(set(FIELDS)), 26)
        self.assertTrue({'USV_LOOP', 'USV_LTOT', 'USV_ADS', 'USV_PROTO'} <= set(FIELDS))
        tokens = FIELDS + ['USVPayload::', 'usv_payload.fresh', 'send_usv_payload',
                          'CAP=WATCHDOG1', 'WATCHDOG:ARM', 'WATCHDOG:KEEPALIVE', 'STOPALL',
                          'SPECTRO_STATUS_TEST', '0x10', 'fcu_sampling.MESSAGE_TYPE', '_measurement_timeout',
                          'MESSAGE_TYPE = 31021', '<BBQHHH', 'sampling_message_type = 31021',
                          'owner_timeout_ms', 'ModeReason::FAILSAFE', 'transaction_only', "action == 'automation_start'",
                          'PUMP:STATUS', 'PUMP_STATUS:', 'PIDSTOP', 'PID_STOP:ALL', 'PUMP:OFF', 'PUMP_OK:OFF',
                          'mission_injection_start', 'mission_injection_stop',
                          'mission_injection_session_id', '_is_mission_injection_keep_running_valid',
                          'fcu_disarmed', '_survey_gate_status', 'monotonic_ms', 'anchor_mission_clock',
                          'keep_running_check', '"Mission Complete"',
                          'mission complete', 'mission_complete', 'mission_restarted', 'survey_completed',
                          'cleanup_failed', 'nextSurveyAttempt']
        with patch.object(Path, 'read_text', return_value=' '.join(tokens)):
            self.assertEqual(check_contract(), [])
        with patch.object(Path, 'read_text', return_value=' '.join(t for t in tokens if t != 'USV_ADS')):
            errors = check_contract()
            self.assertEqual(len(errors), 3)
            self.assertTrue(all('missing USV_ADS' in error for error in errors))
        with patch.object(Path, 'read_text', return_value=' '.join(t for t in tokens if t != 'PUMP:STATUS')):
            errors = check_contract()
            self.assertEqual(len(errors), 2)
            self.assertTrue(all('missing PUMP:STATUS' in error for error in errors))
        with patch.object(Path, 'read_text', return_value=' '.join(t for t in tokens if t != 'mission_complete')):
            errors = check_contract()
            self.assertEqual(len(errors), 2)
            self.assertTrue(all('missing mission_complete' in error for error in errors))
        with patch.object(Path, 'read_text', return_value=' '.join(t for t in tokens if t != 'mission_injection_session_id')):
            errors = check_contract()
            self.assertEqual(len(errors), 2)
            self.assertTrue(all('missing mission_injection_session_id' in error for error in errors))
        with patch.object(Path, 'read_text', return_value=' '.join(t for t in tokens if t != 'cleanup_failed')):
            errors = check_contract()
            self.assertEqual(len(errors), 1)
            self.assertTrue(all('missing cleanup_failed' in error for error in errors))

    def test_contract_hashes_are_independent_of_checkout_line_endings(self):
        with tempfile.TemporaryDirectory() as temporary:
            roots = [Path(temporary) / name for name in ('windows', 'linux')]
            for root, data in zip(roots, (b'line1\r\nline2\r\n', b'line1\nline2\n')):
                for relative, files in REPOS.values():
                    for name in files:
                        path = root / relative / name
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(data)
            with patch('check_workspace_compatibility.git', side_effect=lambda directory, *args: 'a' * 40 if args[0] == 'rev-parse' else ''), \
                    patch('check_workspace_compatibility.subprocess.check_output', return_value=b''):
                self.assertEqual(snapshot(roots[0]), snapshot(roots[1]))

    def test_candidate_is_not_a_release(self):
        snapshot = {'schema_version': SCHEMA_VERSION, 'source_hash_format': SOURCE_HASH_FORMAT,
                    'contract': 'usv-safety1', 'field_verified': False,
                    'repositories': {'ros': {'commit': 'abc', 'dirty': True, 'contract_files': {'a': 'hash'}}}}
        self.assertEqual(compare_snapshot(snapshot, snapshot), [])
        self.assertTrue(compare_snapshot(snapshot, snapshot, require_release=True))

    def test_mixed_commit_and_modified_sources_are_rejected(self):
        snapshot = {'schema_version': SCHEMA_VERSION, 'source_hash_format': SOURCE_HASH_FORMAT,
                    'contract': 'usv-safety1', 'repositories': {
            'ros': {'commit': 'abc', 'dirty': False, 'contract_files': {'a': 'hash'}}}}
        for field, value in [('commit', 'def'), ('contract_files', {'a': 'changed'})]:
            other = copy.deepcopy(snapshot)
            other['repositories']['ros'][field] = value
            self.assertTrue(compare_snapshot(snapshot, other))

    def test_sitl_binary_is_not_a_hardware_release_artifact(self):
        snapshot = {'schema_version': SCHEMA_VERSION, 'source_hash_format': SOURCE_HASH_FORMAT,
                    'contract': 'usv-safety1', 'field_verified': True,
                    'evidence_ref': 'bench-evidence',
                    'repositories': {name: {'dirty': False} for name in REPOS},
                    'artifacts': {'fcu_sitl': 'a' * 64}}
        self.assertTrue(compare_snapshot(snapshot, snapshot, require_release=True))
        snapshot['artifacts'] = {name: 'a' * 64 for name in RELEASE_ARTIFACTS}
        self.assertEqual(compare_snapshot(snapshot, snapshot, require_release=True), [])

    def test_malformed_manifest_fails_closed(self):
        current = {'contract': 'usv-safety1', 'repositories': {}}
        for expected in (None, [], {'repositories': []}, {'schema_version': 1}):
            self.assertTrue(compare_snapshot(current, expected, require_release=True))


if __name__ == '__main__':
    unittest.main()
