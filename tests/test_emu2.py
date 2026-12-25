import unittest
from pathlib import Path
from unittest import mock

from sega2500ad import emu2


class TestEmu2(unittest.TestCase):
    def test_build_env(self) -> None:
        env = emu2.build_env(
            drives={"h:": Path("/tmp")},
            default_drive="c",
            dos_cwd="\\SRC",
            base_env={"KEEP": "1"},
        )
        self.assertEqual(env["KEEP"], "1")
        self.assertEqual(env["EMU2_DRIVE_H"], str(Path("/tmp").resolve()))
        self.assertEqual(env["EMU2_DEFAULT_DRIVE"], "C")
        self.assertEqual(env["EMU2_CWD"], "\\SRC")

        with self.assertRaises(ValueError):
            emu2.build_env(drives={"c": Path("/tmp"), "C:": Path("/tmp")})
        with self.assertRaises(ValueError):
            emu2.build_env(default_drive="BAD")

    def test_run_invokes_emu2_and_checks_rc(self) -> None:
        ok = mock.Mock(returncode=0, stdout="ok", stderr="")
        with mock.patch("sega2500ad.emu2.find_emu2", return_value="/bin/emu2"), mock.patch(
            "sega2500ad.emu2.subprocess.run", return_value=ok
        ) as mrun:
            proc = emu2.run("X68K.EXE", ["-q", "MAIN"], drives={"H": Path("/tmp")})
            self.assertEqual(proc.returncode, 0)
            self.assertEqual(mrun.call_args.args[0], ["/bin/emu2", "X68K.EXE", "-q", "MAIN"])

        fail = mock.Mock(returncode=1, stdout="err", stderr="")
        with mock.patch("sega2500ad.emu2.find_emu2", return_value="/bin/emu2"), mock.patch(
            "sega2500ad.emu2.subprocess.run", return_value=fail
        ):
            with self.assertRaises(RuntimeError):
                emu2.run("X68K.EXE", ["-q", "MAIN"])

        with mock.patch("sega2500ad.emu2.find_emu2", return_value=None):
            with self.assertRaises(RuntimeError):
                emu2.run("X68K.EXE")


if __name__ == "__main__":
    unittest.main()
