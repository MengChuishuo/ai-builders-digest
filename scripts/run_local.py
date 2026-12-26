"""Run with a local Strata API key. Never print/copy it into GitHub state."""
import json
import os
import sys
import ssl
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import digest


def load_strata_key():
    if os.environ.get('LOCAL_MODEL_API_KEY', '').strip():
        return
    expected = os.environ.get('LOCAL_MODEL_NAME') or 'qwen4-35b-a3b-compact'
    folder = Path.home() / '.strata/data/native-instances'
    matches = []
    for path in sorted(folder.glob('*.json')):
        config = json.loads(path.read_text())
        if config.get('model_name') == expected:
            matches.append(config)
    if len(matches) > 1:
        raise RuntimeError('Multiple Strata configs match; set LOCAL_MODEL_API_KEY explicitly')
    if matches:
        config = matches[0]
        base = (os.environ.get('LOCAL_MODEL_BASE_URL') or 'http://127.0.0.1:18500/v1').rstrip('/')
        # Reuse a key only for the exact loopback endpoint it belongs to.
        host = config.get('host') or '127.0.0.1'
        if base == f'http://{host}:{config.get("port")}/v1':
            key = config.get('api_key')
            if isinstance(key, str) and key.strip() and key.lower() != 'none':
                os.environ['LOCAL_MODEL_API_KEY'] = key


def configure_tls():
    # python.org macOS builds may have an absent certifi symlink. Keep verification on.
    system_ca = Path('/etc/ssl/cert.pem')
    paths = ssl.get_default_verify_paths()
    if (sys.platform == 'darwin' and not os.environ.get('SSL_CERT_FILE')
            and not paths.cafile and system_ca.is_file()):
        os.environ['SSL_CERT_FILE'] = str(system_ca)


if __name__ == '__main__':
    try:
        configure_tls()
        load_strata_key()
        digest.main()
    except Exception as exc:
        print(f'ERROR: {exc}')
        raise SystemExit(1) from None
