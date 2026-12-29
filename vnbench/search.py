"""Search backends for the tool-use track. A backend is any callable query -> [{'title', 'url', 'snippet'}] (top 10).
The official runs used an in-house Google search service; these adapters let you run the same track with a search API
you have access to (results differ by provider, so state the backend with your results).
  brave    Brave Search API (env BRAVE_API_KEY)
  searxng  a SearXNG instance with the JSON format enabled (env SEARXNG_URL, e.g. http://localhost:8888)
"""
import os


def brave(query, count=10):
    import httpx
    r = httpx.get('https://api.search.brave.com/res/v1/web/search', params={'q': query, 'count': count},
                  headers={'Accept': 'application/json', 'X-Subscription-Token': os.environ['BRAVE_API_KEY']}, timeout=60)
    r.raise_for_status()
    return [{'title': x.get('title') or '', 'url': x.get('url') or '', 'snippet': x.get('description') or ''}
            for x in (r.json().get('web') or {}).get('results') or [] if x.get('url')][:count]


def searxng(query, count=10):
    import httpx
    r = httpx.get(os.environ['SEARXNG_URL'].rstrip('/') + '/search', params={'q': query, 'format': 'json'}, timeout=60)
    r.raise_for_status()
    return [{'title': x.get('title') or '', 'url': x.get('url') or '', 'snippet': x.get('content') or ''}
            for x in r.json().get('results') or [] if x.get('url')][:count]


BACKENDS = {'brave': brave, 'searxng': searxng}
