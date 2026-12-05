import json
from pathlib import Path

import pytest
from app.discovery_config import configured_run_dir


def test_missing_config(tmp_path):
    assert configured_run_dir({}, environ={}, local_file=tmp_path / 'missing') is None


def test_local_file(tmp_path):
    config = tmp_path / 'discovery.json'
    config.write_text(json.dumps({'run_dir': str(tmp_path / 'run')}))
    assert configured_run_dir({}, environ={}, local_file=config) == str(tmp_path / 'run')


def test_environment_overrides_file(tmp_path):
    config = tmp_path / 'discovery.json'
    config.write_text('invalid JSON')
    assert configured_run_dir({}, environ={'MCE_DISCOVERY_RUN_DIR': str(tmp_path)}, local_file=config) == str(tmp_path)


def test_flask_config_overrides_environment(tmp_path):
    assert configured_run_dir({'MCE_DISCOVERY_RUN_DIR': tmp_path}, environ={'MCE_DISCOVERY_RUN_DIR': '/other'}) == str(tmp_path)


@pytest.mark.parametrize('content', ['[]', '{}', '{"run_dir": 1}', '{"run_dir": " "}', '{"run_dir": "/run", "other": true}', '{'])
def test_invalid_local_file(tmp_path, content):
    path = tmp_path / 'discovery.json'
    path.write_text(content)
    with pytest.raises(ValueError):
        configured_run_dir({}, environ={}, local_file=path)
