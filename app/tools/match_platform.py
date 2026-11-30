"""URL → platform_info 最长域名匹配。"""
from urllib.parse import urlparse


def host_of(url_or_domain):
    raw = (url_or_domain or '').strip()
    if not raw:
        return ''
    if '://' not in raw:
        raw = 'https://' + raw
    host = urlparse(raw).netloc.lower()
    return host[4:] if host.startswith('www.') else host


def match_platform(url, platforms):
    """platforms: iterable of dicts / objects with platform_id/web_name/domain."""
    host = host_of(url)
    if not host:
        return None
    best = None
    best_len = -1
    for row in platforms:
        if hasattr(row, 'domain'):
            domain = row.domain
            platform_id = row.platform_id
            web_name = row.web_name
        else:
            domain = row.get('domain') or ''
            platform_id = row.get('platform_id')
            web_name = row.get('web_name')
        domain_host = host_of(domain)
        if not domain_host:
            continue
        if host == domain_host or host.endswith('.' + domain_host):
            if len(domain_host) > best_len:
                best = {
                    'platform_id': platform_id,
                    'web_name': web_name,
                    'domain': domain,
                }
                best_len = len(domain_host)
    return best
