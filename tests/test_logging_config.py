import logging

from src.logging_config import configure_logging


def test_configure_logging_writes_to_file(tmp_path):
    log_file = tmp_path / "app.log"
    configure_logging(verbose=False, log_file=log_file)
    logger = logging.getLogger("test.logging")
    logger.info("hello from test")

    content = log_file.read_text(encoding="utf-8")
    assert "hello from test" in content
    assert "INFO test.logging" in content
