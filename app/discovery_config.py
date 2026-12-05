"""Operator-selected research snapshot; never select a run implicitly."""
import json
import os
from pathlib import Path


def configured_run_dir(config, *, environ=None, local_file=None):
    """Resolve Flask config, then environment, then private local configuration."""
    environ = os.environ if environ is None else environ
    for value in (config.get('MCE_DISCOVERY_RUN_DIR'), environ.get('MCE_DISCOVERY_RUN_DIR')):
        if value:
            if not isinstance(value, (str, Path)):
                raise ValueError('Invalid discovery directory configuration')
            return str(Path(value).expanduser().resolve())

    path = (Path.home() / '.config/mce/discovery.json'
            if local_file is None else Path(local_file))
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    if not isinstance(data, dict) or set(data) != {'run_dir'}:
        raise ValueError('Invalid local discovery configuration')
    value = data['run_dir']
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Invalid discovery directory')
    return str(Path(value).expanduser().resolve())
