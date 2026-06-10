# CLIHamClock
# Copyright (c) 2026 Chris Pawelko (VE6TNO)
# GreyBeard Ham Radio
#
# Licensed under the CLIHamClock Personal Use License.
# See LICENSE.txt for details.
#
# Repository:
# https://github.com/greybeardhamradio/clihamclock

from __future__ import annotations

from clihamclock.app import CLIHamClockApp


def main() -> None:
    app = CLIHamClockApp()
    app.run()


if __name__ == "__main__":
    main()
