# CLIHamClock
# Copyright (c) 2026 Chris Pawelko (VE6TNO)
# GreyBeard Ham Radio
#
# Licensed under the CLIHamClock Personal Use License.
# See LICENSE.txt for details.
#
# Repository:
# https://github.com/greybeardhamradio/clihamclock

from clihamclock.services.location import maidenhead_grid


def test_calgary_grid():
    assert maidenhead_grid(51.0447, -114.0719).startswith("DO21")


def test_toronto_grid():
    assert maidenhead_grid(43.6532, -79.3832).startswith("FN03")


def test_london_grid():
    assert maidenhead_grid(51.5074, -0.1278).startswith("IO91")
