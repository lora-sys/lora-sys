"""Verify the exact published asset set, provenance, README links and motion."""
import base64
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from playwright.sync_api import sync_playwright
from build_assets import CARDS, HEROES, PALETTES, SIZES, ROOT, endpoint


def validate_files(root: Path, readme: str):
    expected_sources = {f'{kind}-{theme}' for kind in CARDS for theme in PALETTES}
    source = json.loads((root / 'sources.json').read_text())
    expected_heroes = set(HEROES)
    actual_heroes = {p.name for p in (ROOT / 'assets/readme').glob('*.webp')}
    assert actual_heroes == expected_heroes, f'Hero asset mismatch: {actual_heroes ^ expected_heroes}'
    assert 'raw.githubusercontent.com' not in readme, 'README must not hotlink raw.githubusercontent.com'
    hero_refs = set(re.findall(r'https://cdn\.jsdelivr\.net/gh/lora-sys/lora-sys@main/assets/readme/([\w-]+\.webp)', readme))
    assert hero_refs == expected_heroes, f'README hero mismatch: {hero_refs ^ expected_heroes}'
    picture = re.search(r'<p align="center"><picture>(.*?)</picture></p>', readme, re.S)
    assert picture, 'Hero picture missing'
    hero_sources = re.findall(r'<source media="([^"]+)" srcset="https://cdn\.jsdelivr\.net/gh/lora-sys/lora-sys@main/assets/readme/(hero-[\w-]+\.webp)">', picture.group(1))
    assert hero_sources == [
        ('(max-width: 680px) and (prefers-color-scheme: dark)', 'hero-mobile-dark.webp'),
        ('(max-width: 680px)', 'hero-mobile-light.webp'),
        ('(prefers-color-scheme: dark)', 'hero-desktop-dark.webp'),
    ], f'Unexpected hero responsive mapping: {hero_sources}'
    assert re.search(r'<img src="https://cdn\.jsdelivr\.net/gh/lora-sys/lora-sys@main/assets/readme/hero-desktop-light\.webp" width="100%" alt="[^"]*Lora[^"]*">', picture.group(1)), 'Hero light desktop fallback missing'
    assert set(source['artwork']) == expected_heroes, 'Unexpected artwork records'
    for name, expected in HEROES.items():
        actual = hashlib.sha256((ROOT / 'assets/readme' / name).read_bytes()).hexdigest()
        assert actual == expected, f'Approved hero changed: {name}'
        assert source['artwork'][name]['sha256'] == actual, f'Hero checksum mismatch: {name}'
    assert set(source['statistics']) == expected_sources, 'Unexpected statistics sources'
    for key, item in source['statistics'].items():
        kind, theme = key.rsplit('-', 1)
        assert item['url'] == endpoint(kind, theme), f'Palette mismatch: {key}'
        assert item['status'] in ('fresh', 'retained_previous'), key
        assert item.get('fetched_at'), key
        actual_hash = hashlib.sha256((root / 'data' / f'{key}.svg').read_bytes()).hexdigest()
        assert item['sha256'] == actual_hash, f'Source checksum mismatch: {key}'

    expected_assets = {
        f'{kind}-{theme}-{mode}{suffix}.svg'
        for kind in (*CARDS, 'snake')
        for theme in PALETTES
        for mode in SIZES
        for suffix in (('', '-static') if kind == 'snake' else ('',))
    }
    actual_assets = {p.name for p in root.glob('*.svg')}
    assert actual_assets == expected_assets, f'Asset mismatch: {actual_assets ^ expected_assets}'
    referenced = set(re.findall(r'https://cdn\.jsdelivr\.net/gh/lora-sys/lora-sys@output/v5/([\w-]+\.svg)', readme))
    assert referenced == expected_assets, f'README asset mismatch: {referenced ^ expected_assets}'
    for path in root.rglob('*.svg'):
        data = path.read_text()
        ET.fromstring(data)
        assert not re.search(r'<(?:\w+:)?(?:script|foreignObject)\b', data), path
        assert '@font-face' not in data and 'font/woff' not in data, path
        if path.name.startswith(('overview-', 'languages-')):
            assert '<image' not in data and 'data:image/' not in data, f'Stats card must stay vector: {path}'
            assert '<text' in data, f'Stats card text missing: {path}'
    return source


def main():
    root = ROOT / 'dist/v5'
    source = validate_files(root, (ROOT / 'README.md').read_text())
    motion = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 980, 'height': 700})
        for theme in PALETTES:
            for mode in SIZES:
                for suffix in ('', '-static'):
                    name = f'snake-{theme}-{mode}{suffix}'
                    data = base64.b64encode((root / f'{name}.svg').read_bytes()).decode()
                    page.set_content(f'<img src="data:image/svg+xml;base64,{data}">')
                    page.wait_for_function('document.images[0].complete && document.images[0].naturalWidth > 0')
                    page.wait_for_timeout(150)
                    first = page.screenshot()
                    page.wait_for_timeout(1500)
                    different = first != page.screenshot()
                    motion[name] = {'frames_differ': different}
                    assert different == (suffix == ''), f'Unexpected motion: {name}'
        browser.close()
    (ROOT / 'qa/motion.json').write_text(json.dumps(motion, indent=2))
    retained = [key for key, item in source['statistics'].items() if item['status'] == 'retained_previous']
    print(f'Verified assets, source checksums, README references and {len(motion)} motion variants')
    if retained:
        print('::warning::Statistics refresh failed; retained verified snapshots: ' + ', '.join(retained))


if __name__ == '__main__':
    main()
