"""Build rite-of-passage.html from the seven source editions.

Run: python _build/build_rite.py
"""
import fnmatch
import json
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path
from urllib.parse import urlsplit, parse_qsl, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract  # noqa: E402

BUILD = extract.BUILD
ROOT = extract.ROOT
OUT = ROOT / 'rite-of-passage.html'
PRIORITY = ['m2', 'atlas', 'exp', 'm1', 'core', 'begins', 'field']
LINK_RANK = {s: i for i, s in enumerate(['m2', 'atlas', 'm1', 'core', 'begins', 'field', 'exp'])}
SOURCE_NAMES = {
    'm2': 'Definitive mobile edition', 'atlas': 'Pocket Intellectual Atlas', 'exp': 'Intellectual Expedition',
    'm1': 'First coherent edition', 'core': 'Core edition', 'begins': 'Rite of Passage begins', 'field': 'Field Guide',
}


def norm_url(u):
    p = urlsplit(u.strip())
    host = p.netloc.lower()
    if host.startswith('www.'):
        host = host[4:]
    q = urlencode([(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not k.lower().startswith('utm_')])
    path = p.path.rstrip('/')
    return host + path + ('?' + q if q else '') + ('#' + p.fragment if p.fragment else '')


STOP = {'the', 'a', 'an'}


def norm_title(t):
    t = t.lower().replace('&', ' and ').replace('–', '-').replace('—', '-')
    t = re.sub(r"[’']s\b", '', t)
    t = re.sub(r'[^a-z0-9+]+', ' ', t)
    words = []
    for w in t.split():
        if w in STOP:
            continue
        if len(w) > 3 and w.endswith('s') and not w.endswith(('ss', 'is', 'us')):
            w = w[:-1]
        words.append(w)
    return ' '.join(words)


def first_sentence(s, limit=210):
    s = (s or '').strip()
    if not s:
        return ''
    m = re.match(r'(.+?[.!?])(\s+[A-Z(“"]|$)', s)
    out = m.group(1) if m else s
    if len(out) > limit:
        cut = out[:limit].rsplit(' ', 1)[0].rstrip(',;:—–- ')
        out = cut + '…'
    return out


def slug(t):
    return re.sub(r'[^a-z0-9]+', '-', t.lower()).strip('-')[:60]


def main():
    print('Phase 1: extracting')
    extract.main()
    inv = json.loads((BUILD / 'inventory.json').read_text(encoding='utf-8'))
    tax = json.loads((BUILD / 'taxonomy.json').read_text(encoding='utf-8'))
    overrides = tax.get('move', {})
    canon = {}
    for group in tax.get('same', []):
        for t in group[1:]:
            canon[norm_title(t)] = norm_title(group[0])
    problems = []

    # ---- Phase 2: section mapping ----
    where = {}
    chapters = []
    for pi, part in enumerate(tax['parts']):
        for ch in part['chapters']:
            ch['part'] = pi
            chapters.append(ch)
            for sec in ch['sections']:
                for key in sec['from']:
                    if key in where:
                        problems.append('mapped twice: ' + key)
                    where[key] = (ch['id'], sec['id'])
    known = {(c['id'], s['id']) for c in chapters for s in c['sections']}
    for k, v in overrides.items():
        if tuple(v.split('/')) not in known:
            problems.append('override target unknown: %s -> %s' % (k, v))
    all_keys = set()
    for src, d in inv.items():
        for sec in d['sections']:
            key = src + ':' + sec['id']
            all_keys.add(key)
            if key in where:
                continue
            if any(fnmatch.fnmatch(key, pat) for pat in tax['skip']):
                n_c = sum(1 for c in d['concepts'] if c['section'] == sec['id'])
                if sec['links'] or n_c:
                    problems.append('skipped section has content: ' + key)
                continue
            problems.append('unmapped source section: %s (%s / %s)' % (key, sec['chapter'], sec['title']))
    for key in where:
        if key.startswith('loose:'):
            continue
        if key not in all_keys:
            problems.append('taxonomy refers to unknown section: ' + key)
    if problems:
        print('\n'.join(problems))
        sys.exit(1)

    # ---- Phase 3: merge ----
    links = []          # merged link table
    link_ix = {}        # norm url -> index
    url_sources = {}    # norm url -> set of source keys

    def add_link(ln, src):
        k = norm_url(ln['u'])
        url_sources.setdefault(k, set()).add(src)
        if k not in link_ix:
            meta = ' · '.join(x for x in (ln.get('a', ''), ln.get('y', '')) if x)
            note = ln.get('n2') or ln.get('n') or ''
            link_ix[k] = len(links)
            links.append({'u': ln['u'], 't': ln['t'] or ln['u'], 'm': meta, 'n': first_sentence(note, 240)})
        else:
            cur = links[link_ix[k]]
            if not cur['m']:
                cur['m'] = ' · '.join(x for x in (ln.get('a', ''), ln.get('y', '')) if x)
            if not cur['n']:
                cur['n'] = first_sentence(ln.get('n2') or ln.get('n') or '', 240)
        return link_ix[k]

    sec_links = {k: [] for k in known}
    concepts = []                # merged concepts
    by_title = {}                # (chapter, norm) -> concept index
    by_alias = {}
    origin = {}                  # (src, concept id) -> merged index
    placed_records = 0
    used_overrides = set()
    canon_hits = set()

    for src in PRIORITY:
        d = inv[src]
        sec_of = {s['id']: s for s in d['sections']}
        for sec in d['sections']:
            key = src + ':' + sec['id']
            if key in where and sec['links']:
                sec_links[where[key]].extend(add_link(l, src) for l in sec['links'])
        for c in d['concepts']:
            ov_key = src + ':' + c['id'] if src + ':' + c['id'] in overrides else src + ':' + c['title']
            ov = overrides.get(ov_key)
            if ov:
                used_overrides.add(ov_key)
            chs = tuple(ov.split('/')) if ov else where[src + ':' + sec_of[c['section']]['id']]
            ch_id = chs[0]
            tk = norm_title(c['title'])
            if tk in canon:
                canon_hits.add(tk)
            tk = canon.get(tk, tk)
            ix = by_title.get((ch_id, tk))
            if ix is None:
                ix = by_alias.get((ch_id, tk))
            if ix is None:
                for a in c['aliases']:
                    ak = norm_title(a)
                    if len(ak) >= 4 and (ch_id, ak) in by_title:
                        ix = by_title[(ch_id, ak)]
                        break
            if ix is None:
                ix = len(concepts)
                concepts.append({'ch': ch_id, 'sec': chs[1], 'title': c['title'], 'descs': [], 'alias': OrderedDict(),
                                 'links': [], 'srcs': []})
                by_title[(ch_id, tk)] = ix
            m = concepts[ix]
            m['srcs'].append(src)
            if c['desc']:
                m['descs'].append(c['desc'])
            for a in [c['title']] + c['aliases']:
                if norm_title(a) != norm_title(m['title']):
                    m['alias'][a] = 1
                ak = norm_title(a)
                if len(ak) >= 4:
                    by_alias.setdefault((ch_id, ak), ix)
            m['links'].extend((add_link(l, src), LINK_RANK[src]) for l in c['links'])
            origin[(src, c['id'])] = ix
            placed_records += 1

    for src in ('begins', 'm1'):
        for l in inv[src]['loose']:
            sec_links[where['loose:' + src]].append(add_link(l, src))
    problems.extend('unused override: ' + k for k in overrides if k not in used_overrides)
    problems.extend('unused synonym: ' + k for k in canon if k not in canon_hits)

    # cross-chapter merge; systems-curriculum repeats stay where each stage expects them
    keep_apart = set(norm_title(t) for t in tax.get('keep_apart', []))
    systems = {'begins', 'field'}
    redirect = {}
    groups = {}
    for i, c in enumerate(concepts):
        groups.setdefault(norm_title(c['title']), []).append(i)
    for tk, ixs in groups.items():
        if len(ixs) < 2 or tk in keep_apart:
            continue
        target = ixs[0]
        for i in ixs[1:]:
            t, o = concepts[target], concepts[i]
            if set(t['srcs']) <= systems and set(o['srcs']) <= systems:
                continue
            t['srcs'] += o['srcs']
            t['descs'] += o['descs']
            t['alias'].update(o['alias'])
            t['links'] += o['links']
            redirect[i] = target
    for k, v in list(origin.items()):
        origin[k] = redirect.get(v, v)

    def uniq(seq):
        seen = set()
        return [x for x in seq if not (x in seen or seen.add(x))]

    # editions are merged in PRIORITY order; Expedition reuses 30 generic readings, so it goes last
    def order_links(pairs):
        return uniq(i for i, _ in sorted(pairs, key=lambda p: p[1]))

    def pick_desc(descs):
        cands = [first_sentence(x) for x in descs if x]
        good = [x for x in cands if 40 <= len(x) <= 210]
        return (good or cands or [''])[0]

    # ---- pathways ----
    pathways = []
    unresolved = []
    for src in PRIORITY:
        for p in inv[src]['pathways']:
            steps = []
            for st in p['steps']:
                ix = origin.get((src, st['c']))
                if ix is None:
                    unresolved.append('%s / %s / %s' % (src, p['title'], st['c']))
                    continue
                steps.append([ix, st.get('n', '')])
            if steps:
                pathways.append({'t': p['title'], 'd': first_sentence(p.get('desc', ''), 260),
                                 'k': p.get('kind', 'path'), 'src': SOURCE_NAMES[src], 's': steps})

    # ---- assemble output, renumbering concepts in reading order ----
    out_ch, out_c, new_ix = [], [], {}
    used_ids = set()
    for ch in chapters:
        secs = []
        for sec in ch['sections']:
            members = [i for i, c in enumerate(concepts)
                       if c['ch'] == ch['id'] and c['sec'] == sec['id'] and i not in redirect]
            cix = []
            for i in members:
                c = concepts[i]
                cid = ch['id'] + '/' + slug(c['title'])
                base, n = cid, 2
                while cid in used_ids:
                    cid, n = '%s-%d' % (base, n), n + 1
                used_ids.add(cid)
                new_ix[i] = len(out_c)
                cix.append(len(out_c))
                out_c.append({'id': cid, 't': c['title'], 'd': pick_desc(c['descs']),
                              'a': list(c['alias'])[:8], 'l': order_links(c['links'])})
            sl = uniq(sec_links[(ch['id'], sec['id'])])
            if not cix and not sl:
                problems.append('empty section: %s/%s' % (ch['id'], sec['id']))
            secs.append({'id': sec['id'], 't': sec['title'], 'l': sl, 'c': cix})
        out_ch.append({'id': ch['id'], 't': ch['title'], 'd': ch.get('dek', ''), 'p': ch['part'], 's': secs})
    for p in pathways:
        p['s'] = [[new_ix[i], n] for i, n in p['s']]

    outline = []
    for ch in out_ch:
        outline.append('== %s' % ch['t'])
        for s in ch['s']:
            outline.append('  -- %s [%dL]' % (s['t'], len(s['l'])))
            for ci in s['c']:
                outline.append('     %s  (%d)' % (out_c[ci]['t'], len(out_c[ci]['l'])))
    (BUILD / 'outline.txt').write_text('\n'.join(outline), encoding='utf-8')
    dup = Counter(norm_title(c['t']) for c in out_c)
    (BUILD / 'dups.txt').write_text('\n'.join('%s\t%s' % (k, ', '.join(c['id'] for c in out_c if norm_title(c['t']) == k))
                                              for k, v in dup.most_common() if v > 1), encoding='utf-8')

    data = {'parts': [p['title'] for p in tax['parts']], 'ch': out_ch, 'c': out_c,
            'L': [[l['u'], l['t'], l['m'], l['n']] for l in links], 'p': pathways,
            'built': __import__('datetime').date.today().isoformat()}

    # ---- Phase 5: audit ----
    audit = []
    src_urls = set()
    for src, d in inv.items():
        for c in d['concepts']:
            src_urls.update(norm_url(l['u']) for l in c['links'])
        for s in d['sections']:
            if any(fnmatch.fnmatch(src + ':' + s['id'], pat) for pat in tax['skip']):
                continue
            src_urls.update(norm_url(l['u']) for l in s['links'])
        src_urls.update(norm_url(l['u']) for l in d['loose'])
    placed = set()
    for c in out_c:
        placed.update(norm_url(links[i]['u']) for i in c['l'])
    for ch in out_ch:
        for s in ch['s']:
            placed.update(norm_url(links[i]['u']) for i in s['l'])
    missing = sorted(src_urls - placed)
    raw_total = set()
    for src, d in inv.items():
        raw_total.update(norm_url(u) for u in extract.raw_urls(src))
    raw_missing = sorted(raw_total - placed)
    n_src_concepts = sum(len(d['concepts']) for d in inv.values())
    audit.append('source concepts: %d  -> merged concepts: %d  (all mapped: %s)' % (
        n_src_concepts, len(out_c), placed_records == n_src_concepts))
    audit.append('distinct links in sources: %d  placed in encyclopedia: %d  missing: %d' % (
        len(src_urls), len(placed), len(missing)))
    audit.append('raw URL strings found in source files but not placed (prose mentions, not links): %d' % len(raw_missing))
    audit.extend('  ' + u for u in raw_missing)
    audit.append('pathways: %d  unresolved steps: %d' % (len(pathways), len(unresolved)))
    audit.extend('  ' + u for u in unresolved)
    audit.append('chapters: %d  sections: %d' % (len(out_ch), sum(len(c['s']) for c in out_ch)))
    for ch in out_ch:
        audit.append('  %-16s %4d concepts  %4d links' % (
            ch['id'], sum(len(s['c']) for s in ch['s']),
            len({i for s in ch['s'] for ci in s['c'] for i in out_c[ci]['l']} | {i for s in ch['s'] for i in s['l']})))
    audit.extend(problems)
    (BUILD / 'audit.txt').write_text('\n'.join(audit) + '\n', encoding='utf-8')
    print('\n'.join(audit[:4]))
    print('\n'.join(a for a in audit if a.startswith('pathways') or a.startswith('chapters')))
    if missing or problems:
        print('FAILED: missing links or problems', missing[:20], problems[:20])
        sys.exit(1)

    # ---- Phase 4: render ----
    tpl = (BUILD / 'template.html').read_text(encoding='utf-8')
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    OUT.write_text(tpl.replace('/*__DATA__*/', payload), encoding='utf-8', newline='\n')
    print('wrote', OUT.name, OUT.stat().st_size, 'bytes')


if __name__ == '__main__':
    main()
