#!/usr/bin/env python3
"""Local, dependency-free retrieval for clig.dev's Markdown guidelines.

No network calls occur except during explicit 'sync'.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'references'
SOURCE = DATA / 'upstream.md'
INDEX = DATA / 'index.json'
META = DATA / 'source.json'
UPSTREAM = 'https://raw.githubusercontent.com/cli-guidelines/cli-guidelines/main/content/_index.md'
WEB_BASE = 'https://clig.dev/'
WORD = re.compile(r'[a-z0-9]+(?:[-_][a-z0-9]+)*', re.I)
HEADER = re.compile(r'^(#{2,3})\s+(.*?)\s*(?:\{#([\w-]+)\})?\s*$')
RULE = re.compile(r'^\*\*(.{3,240}?)\*\*(?:\s|$)')
STOP = {'a','an','the','to','and','or','of','in','for','is','be','from','with','on','at','as','it','this','that','my','your','you','i','should','how','do','does','can','when','use','using','what','cli','command','commands','tool','tools'}
TOPICS = {
  'the-basics': 'exit code stdout stderr argument parser help',
  'future-proofing': 'backwards compatibility deprecation flags changes',
  'help': 'usage examples documentation discoverability subcommands --help -h',
  'output': 'stdout stderr piping logs messages json plain color terminal tty pager quiet',
  'errors': 'errors error failure exit codes diagnostics suggestions stderr',
  'arguments-and-flags': 'flags options arguments subcommands defaults parsing help dry-run',
  'interactivity': 'prompts tty noninteractive --no-input confirmations automation',
  'robustness': 'timeouts idempotency retry signals interrupt recoverable progress',
  'destructiveness': 'dangerous destructive delete confirm dry run force',
  'configuration': 'config preferences precedence environment files',
  'environment-variables': 'env secrets credentials variables NO_COLOR DEBUG',
  'naming': 'names command binary short memorable consistent',
  'distribution': 'install upgrades packaging completion',
  'analytics': 'telemetry tracking opt in privacy',
  'signals': 'sigint sigterm cancellation cleanup',
}
TOPIC_ANCHORS = {'robustness': 'robustness-guidelines', 'destructiveness': 'arguments-and-flags'}
ALIASES = {
  'pipes': 'stdout stderr output', 'piping': 'stdout stderr output',
  'log': 'stderr output', 'logs': 'stderr output',
  'json': 'output machine readable', 'structured': 'output json',
  'exit': 'errors exit codes failure', 'status': 'exit codes errors',
  'flags': 'arguments and flags', 'switches': 'arguments flags',
  'color': 'output tty NO_COLOR', 'colour': 'output tty NO_COLOR',
  'help': 'usage documentation examples', 'usage': 'help examples',
  'dangerous': 'destructiveness confirm dry run', 'delete': 'destructiveness confirm',
  'rm': 'destructiveness confirm', 'force': 'destructiveness confirm',
  'timeout': 'robustness time out', 'retry': 'robustness recoverable',
  'ctrl-c': 'signals interruption', 'interrupt': 'signals sigint',
  'env': 'environment variables configuration', 'secret': 'environment variables credentials',
  'password': 'environment variables secrets',
  'completion': 'distribution shell completion',
  'noninteractive': 'interactivity no input tty', 'automation': 'interactivity piping',
  'docs': 'documentation help',
}


def tokenize(text: str) -> list[str]:
    return [w for w in WORD.findall(text.lower().replace('–','-')) if w not in STOP and len(w) > 1]


def slug(text: str) -> str:
    value = re.sub(r'<[^>]+>', '', text)
    value = re.sub(r'\[[^\]]+\]\([^)]*\)', lambda m: m.group(0).split(']')[0][1:], value)
    value = re.sub(r'[`*_&;]', '', value)
    return re.sub(r'[^a-z0-9]+', '-', value.lower()).strip('-')[:75] or 'section'


def strip_markup(text: str) -> str:
    text = re.sub(r'\[([^]]+)\]\([^)]+\)', r'\1', text)
    return re.sub(r'[`*_<>]', '', text)


def split_source(source: str) -> list[dict]:
    """Extract individual bold recommendations while retaining complete markdown context.

    No regex splitting inside fenced examples or outside the Guidelines heading.
    Section intros become searchable chunks too.
    """
    lines = source.splitlines()
    chunks: list[dict] = []
    within = False
    section = None
    section_id = None
    heading_start = 0
    pending_start = None
    pending_title = None
    fenced = False
    fence_char = ''
    counts: Counter = Counter()

    def flush(end: int) -> None:
        nonlocal pending_start, pending_title
        if pending_start is None or section is None:
            return
        body = '\n'.join(lines[pending_start:end]).strip()
        if not body:
            pending_start, pending_title = None, None
            return
        name = pending_title or f'{section}: overview'
        base = section_id + ('--' + slug(name) if pending_title else '--overview')
        counts[base] += 1
        identifier = base if counts[base] == 1 else f'{base}-{counts[base]}'
        chunks.append({
            'id': identifier,
            'section': section,
            'anchor': section_id,
            'title': strip_markup(name).strip(),
            'kind': 'rule' if pending_title else 'overview',
            'start_line': pending_start + 1,
            'end_line': end,
            'text': body,
            'url': WEB_BASE + '#' + section_id,
        })
        pending_start, pending_title = None, None

    for index, line in enumerate(lines):
        marker = re.match(r'^\s*(`{3,}|~{3,})', line)
        if marker:
            ch = marker.group(1)[0]
            if not fenced:
                fenced, fence_char = True, ch
            elif ch == fence_char:
                fenced = False
        if not fenced and not marker:
            hm = HEADER.match(line)
            if hm:
                level, name, anchor = hm.groups()
                clean = strip_markup(name)
                if level == '##':
                    if within:
                        flush(index)
                    within = clean.lower() == 'guidelines'
                    section = None
                    continue
                if within and level == '###':
                    flush(index)
                    section = clean
                    section_id = anchor or slug(clean)
                    heading_start = index
                    pending_start, pending_title = index + 1, None
                    continue
            if within and section is not None:
                rm = RULE.match(line)
                if rm:
                    flush(index)
                    pending_start, pending_title = index, rm.group(1)
    flush(len(lines))
    return chunks


def build_index(source: str) -> dict:
    if '# Command Line Interface Guidelines' not in source or '## Guidelines' not in source:
        raise ValueError('Not the expected cli-guidelines Markdown source')
    chunks = split_source(source)
    if len(chunks) < 10:
        raise ValueError('Too few guideline chunks; upstream format may have changed')
    df: Counter = Counter()
    total_terms = 0
    for chunk in chunks:
        terms = tokenize(chunk['text'])
        chunk['tokens'] = len(terms)
        total_terms += len(terms)
        df.update(set(terms))
    return {
        'schema_version': 1,
        'source_sha256': hashlib.sha256(source.encode('utf-8')).hexdigest(),
        'source': 'https://github.com/cli-guidelines/cli-guidelines/blob/main/content/_index.md',
        'chunks': chunks,
        'df': dict(df),
        'average_length': total_terms / len(chunks),
    }


def write_atomic(path: Path, value: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f'.{path.name}.')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(value)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def sync(args: argparse.Namespace) -> None:
    if args.source:
        raw = Path(args.source).read_bytes()
        origin = str(Path(args.source).resolve())
    else:
        req = urllib.request.Request(UPSTREAM, headers={'User-Agent': 'cli-guidelines-agent-skill/1.0'})
        with urllib.request.urlopen(req, timeout=20) as response:
            raw = response.read(2_000_001)
        origin = UPSTREAM
    if len(raw) > 2_000_000:
        raise ValueError('Source exceeds 2 MB safety limit')
    content = raw.decode('utf-8')
    idx = build_index(content)
    # Validate before touching prior usable cache.
    write_atomic(SOURCE, content.encode('utf-8'))
    write_atomic(INDEX, (json.dumps(idx, ensure_ascii=False, separators=(',', ':')) + '\n').encode())
    meta = {'origin': origin, 'retrieved_at': datetime.now(timezone.utc).isoformat(), 'sha256': idx['source_sha256'], 'chunk_count': len(idx['chunks']), 'license': 'CC-BY-SA-4.0'}
    write_atomic(META, (json.dumps(meta, indent=2) + '\n').encode())
    print(json.dumps(meta)) if args.json else print(f"Indexed {len(idx['chunks'])} chunks; SHA-256 {meta['sha256'][:12]} (cached locally)")


def load_index() -> dict:
    if not INDEX.exists() or not SOURCE.exists():
        raise FileNotFoundError('No local guidelines cache. Run: python3 scripts/cli_guidelines.py sync')
    index = json.loads(INDEX.read_text(encoding='utf-8'))
    checksum = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    if checksum != index['source_sha256']:
        raise ValueError('Guideline source/index checksum mismatch. Run sync again.')
    return index


def rank(index: dict, query: str, topic: str | None = None) -> list[tuple[float, dict]]:
    terms = tokenize(query)
    # Expansion is deliberately limited; query terms count most.
    expanded = tokenize(' '.join(ALIASES.get(t, '') for t in terms))
    topic_words = tokenize(TOPICS.get(topic, '')) if topic else []
    weighted = Counter(terms)
    for token in expanded:
        weighted[token] += .40
    for token in topic_words:
        weighted[token] += .60
    if topic:
        weighted.update({topic: 2})
    doccount = len(index['chunks'])
    avglen = index['average_length'] or 1
    df = index['df']
    results = []
    for chunk in index['chunks']:
        counts = Counter(tokenize(chunk['text']))
        title = set(tokenize(chunk['title']))
        section = set(tokenize(chunk['section']))
        length = chunk['tokens'] or 1
        score = 0.
        for word, query_weight in weighted.items():
            tf = counts[word]
            if not tf and word not in title and word not in section:
                continue
            idf = math.log(1 + (doccount - df.get(word, 0) + .5) / (df.get(word, 0) + .5))
            bm25 = idf * tf * 2.2 / (tf + 1.2 * (.25 + .75 * length / avglen)) if tf else 0.
            score += query_weight * (bm25 + (1.6 if word in title else 0.) + (.65 if word in section else 0.))
        if topic and chunk['anchor'] == TOPIC_ANCHORS.get(topic, topic):
            score += 10
        if score > 0:
            results.append((score, chunk))
    return sorted(results, key=lambda pair: (-pair[0], pair[1]['id']))


def preview(text: str, query: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    # Prefer lead guideline statement, never silently return an empty string.
    # Avoid splicing examples out of context; longer details available through `get`.
    terms = tokenize(query)
    pos = min((m.start() for term in terms for m in re.finditer(r'\b'+re.escape(term)+r'\b', text, re.I)), default=0)
    if pos < 180 or not terms:
        return text[:max(0, limit-2)].rstrip() + ' …'
    head = text[:min(155, limit//3)].rstrip()
    remain = limit - len(head) - 8
    start = max(0, pos - 55)
    return head + '\n[…]\n' + text[start:start+max(0,remain)].rstrip() + ' …'


def search(args: argparse.Namespace) -> None:
    idx = load_index()
    if not args.query and not args.topic:
        raise ValueError('Provide a query and/or --topic')
    results = rank(idx, args.query or '', topic=args.topic)
    selected = []
    used = 0
    for score, chunk in results:
        if len(selected) >= args.limit:
            break
        if args.json:
            # Budget includes JSON encoding; confirmed with the serialized output below.
            candidate = {'id': chunk['id'], 'section': chunk['section'], 'title': chunk['title'], 'url': chunk['url'], 'line': chunk['start_line'], 'excerpt': preview(chunk['text'], args.query or '', args.excerpt_chars)}
            prospective = selected + [candidate]
            if len(json.dumps({'results': prospective}, ensure_ascii=False)) > args.max_chars:
                continue
            selected.append(candidate)
        else:
            heading = f"[{chunk['id']}] {chunk['title']}\nSource: {chunk['url']} (line {chunk['start_line']})\n"
            content = preview(chunk['text'], args.query or '', args.excerpt_chars)
            block = heading + content + '\n\n'
            if used + len(block) > args.max_chars:
                continue
            selected.append(block)
            used += len(block)
    if args.json:
        print(json.dumps({'results': selected}, ensure_ascii=False))
    else:
        if selected:
            sys.stdout.write(''.join(selected))
        else:
            print('No results within budget. Try a broader query, smaller --excerpt-chars, or larger --max-chars.')


def list_sections(args: argparse.Namespace) -> None:
    idx = load_index()
    sections: dict[str, dict] = {}
    for chunk in idx['chunks']:
        sec = sections.setdefault(chunk['anchor'], {'id': chunk['anchor'], 'title': chunk['section'], 'chunks': 0})
        sec['chunks'] += 1
    if args.json:
        print(json.dumps(list(sections.values()), ensure_ascii=False))
    else:
        for sec in sections.values():
            print(f"{sec['id']:<28} {sec['chunks']:>3}  {sec['title']}")


def get(args: argparse.Namespace) -> None:
    idx = load_index()
    matches = [c for c in idx['chunks'] if c['id'] == args.id]
    if not matches:
        matches = [c for c in idx['chunks'] if c['anchor'] == args.id]
    if not matches:
        raise ValueError(f'Unknown ID: {args.id}. Try the sections command or search.')
    text = '\n\n'.join(c['text'] for c in matches)
    if args.max_chars is not None and len(text) > args.max_chars:
        raise ValueError(f'Content is {len(text)} chars; increase --max-chars or choose one chunk ID')
    if args.json:
        print(json.dumps({'id': args.id, 'content': text, 'url': matches[0]['url'], 'start_line': matches[0]['start_line']}, ensure_ascii=False))
    else:
        print(f"Source: {matches[0]['url']}\n")
        print(text)


def guidelines_only(source: str) -> str:
    """Keep ALL concrete guidelines, omit editorial foreword/philosophy and appendix."""
    lines = source.splitlines(keepends=True)
    start = None
    end = len(lines)
    for i, line in enumerate(lines):
        heading = HEADER.match(line.strip())
        if heading and heading.group(1) == '##':
            if start is not None:
                end = i
                break
            if strip_markup(heading.group(2)).lower() == 'guidelines':
                start = i
    if start is None:
        raise ValueError('Missing Guidelines section')
    return ''.join(lines[start:end])


def full(args: argparse.Namespace) -> None:
    load_index()
    source = SOURCE.read_text(encoding='utf-8')
    text = source if args.all else guidelines_only(source)
    if args.max_chars is not None and len(text) > args.max_chars:
        raise ValueError(f'Full source has {len(text)} chars; --max-chars prevents output. Remove limit for reviewer only.')
    sys.stdout.write(text)


def stats(args: argparse.Namespace) -> None:
    idx = load_index()
    source = SOURCE.read_text(encoding='utf-8')
    output = {'sections': len({c['anchor'] for c in idx['chunks']}), 'chunks': len(idx['chunks']), 'reviewer_guidelines_chars': len(guidelines_only(source)), 'full_source_chars': len(source), 'full_source_tokens_estimated_chars_div_4': math.ceil(len(source)/4), 'sha256': idx['source_sha256']}
    print(json.dumps(output, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Search CLI guidelines locally; explicitly sync upstream once.')
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('sync', help='Fetch official Markdown and build a local index (network only here)')
    p.add_argument('--source', help='Local Markdown source instead of fetching over network')
    p.add_argument('--json', action='store_true')
    p.set_defaults(func=sync)
    p = sub.add_parser('search', help='Retrieve small, relevant guideline snippets')
    p.add_argument('query', nargs='?', default='')
    p.add_argument('--topic', choices=sorted(TOPICS))
    p.add_argument('--limit', type=int, default=3)
    p.add_argument('--excerpt-chars', type=int, default=650)
    p.add_argument('--max-chars', type=int, default=3000)
    p.add_argument('--json', action='store_true')
    p.set_defaults(func=search)
    p = sub.add_parser('sections', help='List section anchors and chunk counts')
    p.add_argument('--json', action='store_true')
    p.set_defaults(func=list_sections)
    p = sub.add_parser('get', help='Read one exact rule ID or a complete named section')
    p.add_argument('id')
    p.add_argument('--max-chars', type=int, default=None)
    p.add_argument('--json', action='store_true')
    p.set_defaults(func=get)
    p = sub.add_parser('full', help='Emit every guideline section (reviewer only); --all also includes foreword/philosophy')
    p.add_argument('--all', action='store_true', help='Also include introductory/editorial portions and further reading')
    p.add_argument('--max-chars', type=int, default=None)
    p.set_defaults(func=full)
    p = sub.add_parser('stats', help='Report full-text size to estimate cost')
    p.set_defaults(func=stats)
    args = parser.parse_args(argv)
    if hasattr(args, 'limit') and args.limit < 1:
        parser.error('--limit must be positive')
    if hasattr(args, 'max_chars') and args.max_chars is not None and args.max_chars < 100:
        parser.error('--max-chars must be at least 100')
    if hasattr(args, 'excerpt_chars') and args.excerpt_chars < 80:
        parser.error('--excerpt-chars must be at least 80')
    try:
        args.func(args)
        return 0
    except (FileNotFoundError, ValueError, OSError, UnicodeError) as exc:
        print(f'cli-guidelines: {exc}', file=sys.stderr)
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
