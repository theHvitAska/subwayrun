# -*- coding: utf-8 -*-
"""命令行与自检模块测试。"""

import io
import logging
import os
import sys
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402,F401

from subwayrun import __version__, cli, log, selfcheck  # noqa: E402


class ParserTest(unittest.TestCase):
    def test_defaults(self):
        args = cli.build_parser().parse_args([])
        self.assertFalse(args.version)
        self.assertFalse(args.check)
        self.assertIsNone(args.log_level)

    def test_flags(self):
        args = cli.build_parser().parse_args(["--check", "--log-level", "DEBUG"])
        self.assertTrue(args.check)
        self.assertEqual(args.log_level, "DEBUG")

    def test_unknown_argument(self):
        with self.assertRaises(SystemExit) as ctx:
            cli.build_parser().parse_args(["--nope"])
        self.assertEqual(ctx.exception.code, 2)

    def test_bad_log_level(self):
        with self.assertRaises(SystemExit):
            cli.build_parser().parse_args(["--log-level", "TRACE"])


class MainTest(unittest.TestCase):
    def test_version(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["--version"])
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn(__version__, buf.getvalue())

    def test_log_level_applies(self):
        logger = logging.getLogger("subwayrun")
        old = logger.level
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                cli.main(["--log-level", "ERROR", "--version"])
            self.assertEqual(logger.level, logging.ERROR)
        finally:
            logger.setLevel(old)

    def test_check_runs_and_reports(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["--check"])
        out = buf.getvalue()
        self.assertIn("结论", out)
        self.assertIn(code, (cli.EXIT_OK, cli.EXIT_CHECK_FAILED))


class SelfCheckTest(unittest.TestCase):
    def test_checks_have_no_failure(self):
        checks = selfcheck.run_checks()
        self.assertTrue(checks)
        failed = [c for c in checks if c.status == selfcheck.FAIL]
        self.assertEqual([(c.name, c.detail) for c in failed], [])

    def test_check_names_cover_environment_and_invariants(self):
        names = [name for name, _ in selfcheck.CHECKS]
        for expected in ("Python 版本", "配置不变量", "地形连续性", "车道保底",
                         "坡道与车顶支撑", "存档往返与容错"):
            self.assertIn(expected, names)

    def test_report_format(self):
        checks = [selfcheck.Check("演示项", selfcheck.OK, "细节"),
                  selfcheck.Check("警告项", selfcheck.WARN, "")]
        report = selfcheck.format_report(checks)
        self.assertIn("演示项", report)
        self.assertIn("结论：1 项通过，1 项警告，0 项失败", report)

    def test_run_returns_zero_when_no_failure(self):
        buf = io.StringIO()
        code = selfcheck.run(stream=buf)
        self.assertEqual(code, 0)
        self.assertIn("结论", buf.getvalue())

    def test_failure_is_reported_not_raised(self):
        def boom():
            raise RuntimeError("故意失败")

        check = selfcheck._run("会抛异常的项目", boom)
        self.assertEqual(check.status, selfcheck.FAIL)
        self.assertIn("故意失败", check.detail)

    def test_logger_is_namespaced(self):
        self.assertEqual(log.get_logger("subwayrun.models").name, "subwayrun.models")
        self.assertEqual(log.get_logger().name, "subwayrun")


if __name__ == "__main__":
    unittest.main()
