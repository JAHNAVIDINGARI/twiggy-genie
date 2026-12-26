"""Starts the server with the configured host and port: python -m app"""

import uvicorn

from app.config import Settings
from app.main import create_app


def main() -> None:
    settings = Settings()
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_config=None,  # create_app configures logging.
        # Finish before Docker's default 10-second limit, even if a stream is still open.
        timeout_graceful_shutdown=8,
    )


if __name__ == "__main__":
    main()
