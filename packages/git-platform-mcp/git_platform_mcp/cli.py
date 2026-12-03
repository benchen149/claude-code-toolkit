import sys

USAGE = "usage: git-platform-mcp [doctor]\n  (no argument) run the MCP server over stdio\n  doctor        check prerequisites\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args:
        from .server import build_server

        build_server().run()
        return 0
    if args == ["doctor"]:
        from .doctor import format_report, run_checks

        checks = run_checks()
        print(format_report(checks))
        return 0 if all(c.ok or c.optional for c in checks) else 1
    sys.stderr.write(USAGE)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
