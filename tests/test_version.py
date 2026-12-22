"""Tests for GhostBSD version parsing and upgrade classification."""

import sys
import unittest
from unittest.mock import MagicMock

# backend imports GTK and bectl at module level; neither is needed for the version logic.
for module_name in ('gi', 'gi.repository', 'bectl'):
    sys.modules.setdefault(module_name, MagicMock())

from update_station.backend import parse_version, classify_upgrade  # noqa: E402  pylint: disable=wrong-import-position


class ParseVersionTest(unittest.TestCase):
    """Tests for parse_version()."""

    def test_patch_level(self):
        self.assertEqual(parse_version('26.1-R15.0p13'), (26, 1, -1, 'R', 15, 0))

    def test_release_without_suffix(self):
        self.assertEqual(parse_version('26.2-R15.1'), (26, 2, -1, 'R', 15, 1))

    def test_prerelease_suffixes(self):
        self.assertEqual(parse_version('26.2-R15.1a1'), (26, 2, -1, 'R', 15, 1))
        self.assertEqual(parse_version('26.2-R15.1b1'), (26, 2, -1, 'R', 15, 1))
        self.assertEqual(parse_version('26.2-R15.1rc2'), (26, 2, -1, 'R', 15, 1))

    def test_legacy_month_release(self):
        self.assertEqual(parse_version('25.02-R14.3p8'), (25, 2, -1, 'R', 14, 3))

    def test_package_version_with_dot(self):
        self.assertEqual(parse_version('26.3.R15.1p6'), (26, 3, -1, 'R', 15, 1))
        self.assertEqual(parse_version('26.4.R15.1rc1'), (26, 4, -1, 'R', 15, 1))

    def test_three_number_version(self):
        self.assertEqual(parse_version('26.3.1.R15.1p6'), (26, 3, 1, 'R', 15, 1))
        self.assertEqual(parse_version('26.3.0.R15.1p8'), (26, 3, 0, 'R', 15, 1))
        self.assertEqual(parse_version('27.0.0.R15.2p0'), (27, 0, 0, 'R', 15, 2))
        self.assertEqual(parse_version('27.0.0.R15.2a1'), (27, 0, 0, 'R', 15, 2))
        self.assertEqual(parse_version('26.3.1-R15.1p6'), (26, 3, 1, 'R', 15, 1))

    def test_train_letters(self):
        self.assertEqual(parse_version('27.0.0.S15.1p6'), (27, 0, 0, 'S', 15, 1))
        self.assertEqual(parse_version('27.0.0.C16.0p0'), (27, 0, 0, 'C', 16, 0))
        self.assertEqual(parse_version('27.0.0.s15.1p6'), (27, 0, 0, 'S', 15, 1))

    def test_surrounding_whitespace(self):
        self.assertEqual(parse_version(' 26.1-R15.0p13\n'), (26, 1, -1, 'R', 15, 0))

    def test_invalid(self):
        self.assertEqual(parse_version(''), ())
        self.assertEqual(parse_version('26.1'), ())
        self.assertEqual(parse_version('R15.0p13'), ())
        self.assertEqual(parse_version('26.1-R15.0x1'), ())
        self.assertEqual(parse_version('26.1-R15.0p13 extra'), ())
        self.assertEqual(parse_version('26.3.1.X15.1p6'), ())
        self.assertEqual(parse_version('26.3.1.2.R15.1p6'), ())


class OldFormatTest(unittest.TestCase):
    """Two-number versions, in the dash and the dot form, keep their old results."""

    OLD_VERSIONS = (
        '25.02-R14.3p8', '26.1-R15.0p13', '26.2-R15.1', '26.2-R15.1a1', '26.2-R15.1b1', '26.2-R15.1rc2',
        '26.2-R15.1p2', '26.3-R15.1p5', '26.3.R15.1p6', '26.3.R15.1p8', '26.4.R15.1rc1', '27.1-R15.1p9',
        '27.1.R15.2a1',
    )

    def test_old_versions_still_parse(self):
        for version in self.OLD_VERSIONS:
            self.assertEqual(parse_version(version)[2:4], (-1, 'R'), version)

    def test_old_pairs_keep_their_order(self):
        for older, newer in zip(self.OLD_VERSIONS, self.OLD_VERSIONS[1:]):
            self.assertLessEqual(parse_version(older), parse_version(newer), f'{older} <= {newer}')


class VersionOrderTest(unittest.TestCase):
    """parse_version() must order versions the way pkg version -t does."""

    def assert_older(self, older, newer):
        self.assertLess(parse_version(older), parse_version(newer), f'{older} < {newer}')

    def test_pkg_examples(self):
        self.assert_older('26.2.R15.1p6', '26.3.1.R15.1p6')
        self.assertEqual(parse_version('26.3.1.R15.1p6'), (26, 3, 1, 'R', 15, 1))
        self.assertEqual(parse_version('26.3.1.R15.1p6'), parse_version('26.3.1-R15.1p6'))
        self.assert_older('26.3.R15.1p6', '26.3.1.R15.1p6')
        self.assert_older('26.3.2.R15.1p6', '26.3.12.R15.1p6')
        self.assert_older('26.3.2.R15.1p6', '26.12.12.R15.1p6')
        self.assert_older('27.0.0.R15.1p6', '27.0.0.R15.2p0')
        self.assert_older('27.0.0.R15.1p6', '27.0.0.S15.1p6')

    def test_missing_patch_sorts_below_zero(self):
        self.assert_older('26.3.R15.1p8', '26.3.0.R15.1p8')
        self.assert_older('26.3.0.R15.1p8', '26.3.1.R15.1p8')

    def test_train_before_freebsd_version(self):
        self.assert_older('27.0.0.C16.0p0', '27.0.0.R15.1p6')
        self.assert_older('27.0.0.C15.1p6', '27.0.0.R15.1p6')


class ClassifyUpgradeTest(unittest.TestCase):
    """Tests for classify_upgrade()."""

    def test_freebsd_minor_change(self):
        self.assertEqual(classify_upgrade('26.1-R15.0p13', '26.2-R15.1p2'), 'minor')

    def test_freebsd_minor_change_from_prerelease(self):
        self.assertEqual(classify_upgrade('26.1-R15.0p13', '26.2-R15.1b1'), 'minor')

    def test_ghostbsd_release_change(self):
        self.assertEqual(classify_upgrade('26.2-R15.1p2', '26.3-R15.1p5'), 'release')

    def test_ghostbsd_release_change_to_package_version(self):
        self.assertEqual(classify_upgrade('26.2-R15.1p6', '26.3.R15.1p6'), 'release')

    def test_ghostbsd_release_change_to_three_numbers(self):
        self.assertEqual(classify_upgrade('26.2.R15.1p6', '26.3.1.R15.1p6'), 'release')
        self.assertEqual(classify_upgrade('26.3.1.R15.1p6', '27.0.0.R15.1p6'), 'release')

    def test_ghostbsd_patch_only(self):
        self.assertEqual(classify_upgrade('26.3.R15.1p6', '26.3.1.R15.1p6'), 'none')
        self.assertEqual(classify_upgrade('26.3.R15.1p8', '26.3.0.R15.1p8'), 'none')
        self.assertEqual(classify_upgrade('26.3.1.R15.1p6', '26.3.2.R15.1p6'), 'none')
        self.assertEqual(classify_upgrade('26.3.1-R15.1p6', '26.3.2.R15.1p6'), 'none')

    def test_freebsd_minor_change_with_three_numbers(self):
        self.assertEqual(classify_upgrade('26.3.1.R15.1p9', '27.0.0.R15.2p0'), 'minor')

    def test_train_change(self):
        self.assertEqual(classify_upgrade('27.0.0.R15.1p6', '27.0.0.S15.1p6'), 'minor')

    def test_old_format_to_three_numbers(self):
        self.assertEqual(classify_upgrade('26.1-R15.0p13', '26.3.1.R15.1p6'), 'minor')
        self.assertEqual(classify_upgrade('26.2-R15.1p6', '26.3.1.R15.1p6'), 'release')
        self.assertEqual(classify_upgrade('26.3-R15.1p8', '26.3.1.R15.1p8'), 'none')
        self.assertEqual(classify_upgrade('25.02-R14.3p8', '26.3.1.R15.1p8'), 'minor')

    def test_ghostbsd_year_change(self):
        self.assertEqual(classify_upgrade('26.3-R15.1p9', '27.1-R15.1p9'), 'release')

    def test_patch_level_only(self):
        self.assertEqual(classify_upgrade('26.2-R15.1p2', '26.2-R15.1p3'), 'none')

    def test_suffix_only(self):
        self.assertEqual(classify_upgrade('26.2-R15.1b1', '26.2-R15.1'), 'none')
        self.assertEqual(classify_upgrade('26.2-R15.1', '26.2-R15.1p1'), 'none')

    def test_same_version(self):
        self.assertEqual(classify_upgrade('26.2-R15.1p2', '26.2-R15.1p2'), 'none')

    def test_remote_older(self):
        self.assertEqual(classify_upgrade('26.2-R15.1p2', '26.1-R15.0p13'), 'none')
        self.assertEqual(classify_upgrade('26.3-R15.1p5', '26.2-R15.1p2'), 'none')
        self.assertEqual(classify_upgrade('26.3.1.R15.1p6', '26.3.R15.1p6'), 'none')

    def test_unparsable(self):
        self.assertEqual(classify_upgrade('', '26.2-R15.1p2'), 'none')
        self.assertEqual(classify_upgrade('26.1-R15.0p13', ''), 'none')
        self.assertEqual(classify_upgrade('garbage', 'garbage'), 'none')


if __name__ == '__main__':
    unittest.main()
