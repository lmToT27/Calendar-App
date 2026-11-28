from cal.core.logsetup import setup_logging


def main() -> None:
    setup_logging()
    from cal.ui.app import run
    run()


if __name__ == "__main__":
    main()