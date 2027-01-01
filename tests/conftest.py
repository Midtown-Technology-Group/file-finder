def pytest_addoption(parser):
    parser.addoption(
        "--require-pwsh",
        action="store_true",
        help="Fail the offline preview test if PowerShell 7.5+ is unavailable.",
    )
