"""Worker 상태 동기화: 재시도, 원자적 저장, 덮어쓰기 위험 완화."""
import json
import os
import random
import sys
import time
import urllib.request
import urllib.parse
import urllib.error
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'site/data.json'
MAX_BYTES = 8_000_000
RETRIES = 3
RETRY_CODES = {408, 429, 500, 502, 503, 504, 522, 524}


def retry_delay(error, attempt):
    delay = min(2 ** (attempt + 1), 8) + random.uniform(0, 1)
    header = getattr(error, 'headers', None)
    value = header.get('Retry-After') if header else None
    if value:
        try:
            wait = float(value)
        except ValueError:
            try:
                wait = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
            except (ValueError, TypeError, OverflowError):
                wait = 0
        delay = max(delay, wait)
    # 긴 제한은 이번 실행을 중단하고 서버에 추가 요청하지 않는다.
    if delay > 30:
        raise RuntimeError('Retry-After exceeds 30 seconds; stopping this run')
    return delay


def validate(raw, publishing=False):
    if len(raw) > MAX_BYTES:
        raise ValueError('State exceeds 8 MB limit')
    state = json.loads(raw)
    if not isinstance(state, dict) or state.get('demo') or not isinstance(state.get('rows'), list):
        raise ValueError('Invalid live state')
    if publishing and not state.get('updated'):
        raise ValueError('No live data to publish')
    return state


def atomic_write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.sync.tmp')
    tmp.write_bytes(raw)
    tmp.replace(path)


def request(url, headers, method='GET', data=None):
    req = urllib.request.Request(url, headers=headers, method=method, data=data)
    with urllib.request.urlopen(req, timeout=25) as response:
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('Response exceeds 8 MB limit')
        return raw


def pull(url, headers):
    for attempt in range(RETRIES + 1):
        try:
            raw = request(url, headers)
            validate(raw)
            return raw
        except urllib.error.HTTPError as error:
            if error.code not in RETRY_CODES or attempt == RETRIES:
                raise
            reason = f'HTTP {error.code}'
            delay = retry_delay(error, attempt)
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as error:
            if attempt == RETRIES:
                raise
            reason = type(error).__name__
            delay = retry_delay(error, attempt)
        print(f'[PULL] {reason}; retry in {delay:.1f}s', flush=True)
        time.sleep(delay)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('pull', 'push'):
        raise ValueError('Use pull or push')
    base = os.environ['RADAR_URL'].rstrip('/')
    parsed = urllib.parse.urlparse(base)
    if parsed.scheme != 'https' or not parsed.hostname:
        raise ValueError('RADAR_URL must be HTTPS')
    headers = {'Authorization': 'Bearer ' + os.environ['RADAR_TOKEN'],
               'Content-Type': 'application/json', 'User-Agent': 'StockRadar publisher/3.1'}
    url = base + '/api/data'
    if sys.argv[1] == 'pull':
        raw = pull(url, headers)
        atomic_write(DATA, raw)
        print('[PULL] Success', flush=True)
    else:
        state = validate(DATA.read_bytes(), publishing=True)
        raw = json.dumps(state, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
        if len(raw) > MAX_BYTES:
            raise ValueError('Publish payload exceeds 8 MB limit')
        # PUT은 전체 상태를 덮어쓴다. 서버의 버전 제어와 실행 직렬화가
        # 확인되기 전에는 자동 재전송하지 않는다. 응답 유실 시 읽어서 확인한다.
        try:
            request(url, headers, 'PUT', raw)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            if isinstance(error, urllib.error.HTTPError) and error.code not in RETRY_CODES:
                raise
            # 429는 추가 요청 없이 중단한다.
            if isinstance(error, urllib.error.HTTPError) and error.code == 429:
                raise
            time.sleep(retry_delay(error, 0))
            if validate(pull(url, headers)) != state:
                raise RuntimeError('Publish not confirmed; no unsafe PUT retry') from None
            print('[PUSH] Confirmed by read-back', flush=True)
        else:
            print('[PUSH] Success', flush=True)


if __name__ == '__main__':
    try:
        main()
    except urllib.error.HTTPError as error:
        print(f'[SYNC] HTTP {error.code}', file=sys.stderr, flush=True)
        sys.exit(1)
    except Exception as error:
        print(f'[SYNC] {type(error).__name__}: {error}', file=sys.stderr, flush=True)
        sys.exit(1)
