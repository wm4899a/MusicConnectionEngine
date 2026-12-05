from pathlib import Path
from types import SimpleNamespace

from jinja2 import Environment, FileSystemLoader


def render(name, **context):
    templates = Path(__file__).resolve().parents[2] / 'templates'
    env = Environment(loader=FileSystemLoader(templates), autoescape=True)
    env.globals['url_for'] = lambda endpoint, **kw: '/' + endpoint
    return env.get_template(name).render(**context)


def test_album_discovery_uses_one_main_section():
    html = render('partials/album_connections.html', album=SimpleNamespace(album_id=1))
    assert html.count('id="sonic-catalog"') == 1
    assert html.count('id="snapshot-discovery"') == 1
    assert html.count('id="sonic-results"') == 1
    assert 'data-snapshot-comparison hidden' in html
    assert 'Go beyond related records' in html
    assert 'Find another sound' not in html


def test_recording_keeps_independent_audio_discovery():
    html = render('partials/snapshot_discovery.html', discovery_kind='recording', discovery_id=1)
    assert 'Find another sound' in html
    assert 'data-snapshot-comparison' not in html
    assert 'data-snapshot-mode' not in html
    assert 'Explore similar recordings' in html
