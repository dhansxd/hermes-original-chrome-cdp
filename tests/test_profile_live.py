"""G2: use the session's captured binding even after the admission hook returned."""

from unittest.mock import patch

from test_profiles import ChromeFixture

import plugin
import profiles


class LiveProfile(ChromeFixture):
    def make(self, *, native=False, settings=None, profile=None):
        self.provider = plugin.ChromeProvider((settings or {}).get, data=self.data)
        self.addCleanup(self.provider.unload)
        choice = plugin.SessionProfile(
            ('task', 'chat'),
            profile or profiles.get_profile('Default', self.data),
            browser_name='work',
            device=self.provider.default_device(),
            writer='browser_exec' if native else plugin.TOOL,
        )
        if native:
            session = self.provider._allocate('browser', 'work', choice.device, choice)
            self.addCleanup(session.close)
        else:
            session = self.provider.allocate_independent(choice)
        session.check_device()
        return session

    def test_recreated_profile_rejected_in_both_writers(self):
        for native in (False, True):
            with self.subTest(native=native):
                session = self.make(native=native)
                actual = self.data / 'Default'
                actual.rename(self.data / ('previous' + str(native)))
                actual.mkdir()
                with self.assertRaisesRegex(RuntimeError, 'profile'):
                    session.check_device()

    def test_disappeared_folder_and_link_back_to_same_inode_do_not_match(self):
        session = self.make()
        folder = self.data / 'Default'
        original = self.data / 'saved'
        folder.rename(original)
        with self.assertRaises(RuntimeError):
            session.check_device()
        folder.symlink_to(original, target_is_directory=True)
        with self.assertRaises(RuntimeError):
            session.check_device()
        folder.unlink()
        original.rename(folder)
        session.check_device()

    def test_atomic_replacement_detects_lock_deletion_and_ephemeral_flag(self):
        session = self.make()
        for row in (None, {'is_ephemeral': True}, {'force_signin_profile_locked': True}):
            with self.subTest(row=row):
                previous = self.data / 'Local State'
                previous.rename(self.data / 'previous')
                if row is None:
                    self.rows.pop('Default')
                else:
                    self.rows['Default'] = row
                self.save_metadata()
                with self.assertRaisesRegex(RuntimeError, 'profile'):
                    session.check_device()
                self.rows['Default'] = {'name': 'Renamed'}
                self.save_metadata()
                session.check_device()

    def test_unchanged_state_does_not_parse_inventory_per_browser_call(self):
        session = self.make()
        with patch('profiles.json.load', wraps=profiles.json.load) as read:
            for _ in range(20):
                session.check_device()
            self.assertEqual(read.call_count, 0)
            self.rows['Default']['name'] = 'Changed label'
            self.save_metadata()
            session.check_device()
            session.check_device()
            self.assertEqual(read.call_count, 1)

    def test_metadata_link_and_malformed_state_never_reach_transport(self):
        session = self.make()
        metadata = self.data / 'Local State'
        metadata.rename(self.data / 'old-state')
        metadata.symlink_to(self.data / 'old-state')
        with patch.object(session, '_open_seed', side_effect=AssertionError('unexpected launch')) as seed:
            with self.assertRaisesRegex(RuntimeError, 'profile'):
                session._start()
            metadata.unlink()
            metadata.write_text('private-invalid-json')
            with self.assertRaises(RuntimeError) as stopped:
                session.check_device()
            self.assertNotIn('private-invalid', str(stopped.exception))
            self.assertNotIn(str(self.data), str(stopped.exception))
            seed.assert_not_called()

    def test_changed_remote_endpoint_under_same_alias_denied_without_redial(self):
        settings = {'default_device': 'pc', 'windows_devices': {'pc': {'ssh_host': 'device-a'}}}
        remote = plugin.ChromeProfile('Default', 'Test', (21, None, None))
        with patch('plugin.WindowsChrome') as build:
            build.return_value.profile.return_value = remote
            session = self.make(settings=settings, profile=remote)
            settings['windows_devices']['pc']['ssh_host'] = 'device-b'
            with self.assertRaisesRegex(RuntimeError, 'device'):
                session.check_device()
            build.assert_called_once()
            build.return_value.connect.assert_not_called()
