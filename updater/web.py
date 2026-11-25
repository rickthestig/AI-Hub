"""HTTPS requests to GitHub. Redirects are followed by hand so they stay on GitHub's own hosts,
the token (if any) goes only to the API host, and every response is size-capped."""
import hashlib
import json
import urllib.error
import urllib.request
from urllib.parse import urljoin, urlsplit

GITHUB_HOSTS = {'api.github.com', 'github.com', 'codeload.github.com', 'raw.githubusercontent.com',
                'objects.githubusercontent.com', 'release-assets.githubusercontent.com'}
LOOPBACK = {'localhost', '127.0.0.1', '::1'}
REDIRECTS = {301, 302, 303, 307, 308}
JSON = 'application/vnd.github+json'
RAW = 'application/vnd.github.raw'
BYTES = 'application/octet-stream'


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # urllib then raises HTTPError, and Client.open decides


class Client:
    def __init__(self, api, token=''):
        self.api = api.rstrip('/')
        self.api_host = urlsplit(self.api).hostname
        self.allowed = GITHUB_HOSTS | {self.api_host}
        self.token = token
        self.opener = urllib.request.build_opener(_NoRedirect)

    def _check(self, url):
        parts = urlsplit(url)
        if parts.hostname not in self.allowed:
            raise ValueError(f'Refusing to download from {parts.hostname}: not a GitHub address')
        if parts.scheme != 'https' and not (parts.scheme == 'http' and parts.hostname in LOOPBACK):
            raise ValueError('Refusing a download that is not HTTPS')

    def open(self, url, accept):
        """The response for `url`, after at most five redirects inside GitHub."""
        for _ in range(6):
            self._check(url)
            headers = {'Accept': accept, 'User-Agent': 'ai-workspace-hub-updater', 'X-GitHub-Api-Version': '2022-11-28'}
            if self.token and urlsplit(url).hostname == self.api_host:
                headers['Authorization'] = 'Bearer ' + self.token
            try:
                return self.opener.open(urllib.request.Request(url, headers=headers), timeout=60)
            except urllib.error.HTTPError as error:
                location = error.headers.get('Location') if error.code in REDIRECTS else None
                if not location:
                    raise
                url = urljoin(url, location)
        raise ValueError('Too many redirects')

    def json(self, path):
        """Parsed JSON from an API path such as /repos/o/r, or None when GitHub answers 404."""
        data = self.text(path, JSON, 5 * 1024 * 1024)
        return None if data is None else json.loads(data)

    def text(self, path, accept=RAW, limit=2 * 1024 * 1024):
        """The body of an API path (or full URL) as text, or None on 404."""
        url = path if '://' in path else self.api + path
        try:
            with self.open(url, accept) as response:
                body = response.read(limit + 1)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            raise ValueError(_explain(error)) from None
        if len(body) > limit:
            raise ValueError(f'Answer from {urlsplit(url).path} is larger than expected')
        return body.decode('utf-8')

    def download(self, url, dest, limit, accept=BYTES):
        """Save `url` to `dest` (at most `limit` bytes); returns the SHA-256 of what was saved."""
        digest, size = hashlib.sha256(), 0
        try:
            with self.open(url, accept) as response, open(dest, 'wb') as out:
                while block := response.read(1024 * 1024):
                    size += len(block)
                    if size > limit:
                        raise ValueError(f'Download is larger than the {limit // (1024 * 1024)} MB limit')
                    digest.update(block)
                    out.write(block)
        except urllib.error.HTTPError as error:
            raise ValueError(_explain(error)) from None
        return digest.hexdigest()


def _explain(error):
    if error.code in (401, 403):
        return f'GitHub refused the request ({error.code}): the repository may be private or the rate limit reached; set a token'
    return f'GitHub answered {error.code} for {urlsplit(error.url or "").path}'
