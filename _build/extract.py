"""Phase 1: extract every section, concept, link and pathway from the seven source files into _build/inventory.json."""
import json
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / '_build'

FILES = {
    'begins': 'rite of passage begins.html',
    'field': 'Rite_of_Passage_Mobile.html',
    'atlas': 'The Rite of Passage — Pocket Intellectual Atlas.html',
    'm1': 'rite-of-passage-mobile (1).html',
    'm2': 'rite-of-passage-mobile (2).html',
    'core': 'rite-of-passage-mobile-1.html',
    'exp': 'rite-of-passage-mobile.html',
}


def read(key):
    return (ROOT / FILES[key]).read_text(encoding='utf-8')


def script_json(text, sid):
    m = re.search(r'<script[^>]*id="%s"[^>]*>(.*?)</script>' % re.escape(sid), text, re.S)
    return json.loads(m.group(1))


def js_const(text, name):
    i = text.index('const %s' % name)
    i = text.index('{', i)
    return json.JSONDecoder().raw_decode(text[i:])[0]


def clean(s):
    return re.sub(r'\s+', ' ', (s or '')).strip()


def link(url, title, author='', kind='', year='', note=''):
    return {'u': clean(url), 't': clean(title), 'a': clean(author), 'k': clean(kind),
            'y': clean(str(year or '')), 'n': clean(note)}


class Src:
    def __init__(self, key):
        self.key = key
        self.sections = []
        self.concepts = []
        self.pathways = []
        self.loose = []  # resources defined but never referenced

    def section(self, sid, chapter, title, desc='', chno='', links=None, chdesc=''):
        self.sections.append({'id': sid, 'chapter': clean(chapter), 'chno': str(chno), 'chdesc': clean(chdesc),
                              'title': clean(title), 'desc': clean(desc), 'links': links or []})

    def concept(self, cid, sid, title, desc='', text='', aliases=None, links=None, rel=None):
        self.concepts.append({'id': cid, 'section': sid, 'title': clean(title), 'desc': clean(desc),
                              'text': clean(text), 'aliases': [clean(a) for a in (aliases or []) if clean(a)],
                              'links': links or [], 'rel': rel or []})

    def dump(self):
        return {'file': FILES[self.key], 'sections': self.sections, 'concepts': self.concepts,
                'pathways': self.pathways, 'loose': self.loose}


def add_loose(src, res, used, label):
    for rid, ln in res.items():
        if rid not in used:
            ln = dict(ln)
            ln['from'] = label
            src.loose.append(ln)


def ex_begins():
    d = script_json(read('begins'), 'data')
    s = Src('begins')
    res = {k: link(v[2], v[0], v[1], v[3], v[4], v[5]) for k, v in d['res'].items()}
    used = set()
    for ch in d['chapters']:
        for sec in ch['s']:
            sid = sec['id']
            s.section(sid, ch['t'], sec['t'], sec.get('d', ''), ch['id'], chdesc=ch.get('d', ''))
            for c in sec['c']:
                used.update(c.get('r', []))
                s.concept(c['id'], sid, c['t'], c.get('e', ''), c.get('w', ''), links=[res[r] for r in c.get('r', [])],
                          rel=[x[1] for x in c.get('rel', [])] + list(c.get('pre', [])))
    add_loose(s, res, used, 'begins')
    return s


def ex_atlas():
    d = script_json(read('atlas'), 'rite-of-passage-corpus')
    s = Src('atlas')
    chs = {c['id']: c for c in d['chapters']}
    for sc in d['subchapters']:
        ch = chs[sc['chapter_id']]
        s.section(sc['id'], ch['title'], sc['title'], sc.get('description', ''), ch.get('roman', ''),
                  chdesc=ch.get('subtitle', ''))
    for c in d['concepts']:
        links = [link(r['url'], r['title'], r.get('author'), r.get('type'), '', r.get('annotation')) for r in c['resources']]
        text = ' '.join(c.get(k, '') for k in ('mechanism', 'why_it_matters'))
        s.concept(c['id'], c['subchapter_id'], c['title'], c.get('essential_idea', ''), text, c.get('aliases'), links,
                  [r['target_id'] for r in c.get('relationships', [])] + list(c.get('prerequisites', [])))
    for p in d['pathways']:
        s.pathways.append({'title': p['title'], 'desc': p.get('description', ''),
                           'steps': [{'c': x, 'n': ''} for x in p['concept_ids']]})
    return s


def ex_m1():
    d = script_json(read('m1'), 'corpus')
    s = Src('m1')
    chs = {c['id']: c for c in d['chapters']}
    res = {r['id']: link(r['url'], r['title'], r.get('author'), r.get('type'), '', r.get('annotation')) for r in d['resources']}
    for sc in d['subchapters']:
        ch = chs[sc['chapter_id']]
        s.section(sc['id'], ch['title'], sc['title'], sc.get('description', ''), ch.get('number', ''), chdesc=ch.get('dek', ''))
    used = set()
    for c in d['concepts']:
        used.update(c['resources'])
        rel = re.findall(r'\bc-[a-z0-9-]+', c.get('relationships', '') or '')
        s.concept(c['id'], c['subchapter_id'], c['title'], c.get('description', ''),
                  ' '.join([c.get('mechanism', ''), c.get('significance', ''), c.get('applications', '')]),
                  c.get('aliases'), [res[r] for r in c['resources']], rel + list(c.get('prerequisites', [])))
    for p in d['pathways']:
        s.pathways.append({'title': p['title'], 'desc': p.get('description', ''),
                           'steps': [{'c': x, 'n': ''} for x in p['concept_ids']]})
    add_loose(s, res, used, 'm1')
    return s


def ex_m2():
    d = script_json(read('m2'), 'rop-corpus')
    s = Src('m2')
    chs = {c['id']: c for c in d['chapters']}
    res = {r['id']: link(r['url'], r['title'], r.get('author'), r.get('type'), r.get('year'), r.get('annotation')) for r in d['resources']}
    for sc in d['subchapters']:
        ch = chs[sc['chapter_id']]
        s.section(sc['id'], ch['title'] + (' — ' + ch['subtitle'] if ch.get('subtitle') else ''), sc['title'],
                  sc.get('description', ''), ch.get('num', ''), chdesc=ch.get('description', ''))
    used = set()
    for c in d['concepts']:
        links = []
        for r in c['resources']:
            used.add(r['id'])
            ln = dict(res[r['id']])
            if r.get('note'):
                ln['n2'] = clean(r['note'])
            links.append(ln)
        s.concept(c['id'], c['subchapter_id'], c['title'], c.get('essence', ''),
                  ' '.join([c.get('mechanism', ''), c.get('matters', '')]), c.get('aliases'), links,
                  [r['target'] for r in c.get('relationships', [])] + list(c.get('prerequisites', [])))
    for p in d['pathways']:
        s.pathways.append({'title': p['title'], 'desc': p.get('purpose', ''),
                           'steps': [{'c': x['concept'], 'n': x.get('note', '')} for x in p['steps']]})
    for b in d.get('bridges', []):
        s.pathways.append({'title': b['title'], 'desc': b.get('text', ''), 'kind': 'bridge',
                           'steps': [{'c': x, 'n': ''} for x in b['concepts']]})
    add_loose(s, res, used, 'm2')
    return s


def ex_core():
    d = js_const(read('core'), 'CORPUS')
    s = Src('core')
    chs = {c['id']: c for c in d['chapters']}
    for sc in d['subchapters']:
        ch = chs[sc['chapter_id']]
        s.section(sc['id'], ch['title'], sc['title'], sc.get('description', ''), ch.get('order', ''), chdesc=ch.get('description', ''))
    for c in d['concepts']:
        links = [link(r['url'], r['title'], r.get('author'), r.get('type'), '', r.get('annotation')) for r in c['resources']]
        s.concept(c['id'], c['subchapter_id'], c['title'], c.get('description', ''), c.get('significance', ''),
                  c.get('aliases'), links, [r['target'] for r in c.get('relationships', [])] + list(c.get('prerequisites', [])))
    for p in d['pathways']:
        s.pathways.append({'title': p['title'], 'desc': p.get('description', ''),
                           'steps': [{'c': x, 'n': ''} for x in p['concept_ids']]})
    return s


def ex_exp():
    d = js_const(read('exp'), 'CORPUS')
    s = Src('exp')
    res = {r['id']: link(r['url'], r['title'], r.get('author'), r.get('type'), '', r.get('annotation')) for r in d['resources']}
    used = set()
    for i, ch in enumerate(d['chapters'], 1):
        for sc in ch['subchapters']:
            s.section(sc['id'], ch['title'], sc['title'], sc.get('description', ''), i, chdesc=ch.get('description', ''))
            for c in sc['concepts']:
                used.update(c['resources'])
                s.concept(c['id'], sc['id'], c['title'], c.get('description', ''), c.get('significance', ''),
                          c.get('aliases'), [res[r] for r in c['resources']],
                          [r['to'] for r in c.get('relationships', [])] + list(c.get('prerequisites', [])))
    for p in d['pathways']:
        s.pathways.append({'title': p['title'], 'desc': p.get('description', ''),
                           'steps': [{'c': x, 'n': ''} for x in p['concept_ids']]})
    add_loose(s, res, used, 'exp')
    return s


# ---- static HTML edition (Rite_of_Passage_Mobile.html) ----
VOID = {'br', 'img', 'input', 'meta', 'link', 'hr', 'source', 'col', 'wbr', 'area', 'base', 'embed', 'param', 'track'}


class Node:
    __slots__ = ('tag', 'attrs', 'kids', 'parent')

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.kids, self.parent = tag, dict(attrs), [], parent

    def cls(self):
        return (self.attrs.get('class') or '').split()

    def text(self):
        out = []
        for k in self.kids:
            out.append(k if isinstance(k, str) else k.text())
        return ''.join(out)

    def find_all(self, pred):
        for k in self.kids:
            if isinstance(k, Node):
                if pred(k):
                    yield k
                yield from k.find_all(pred)

    def find(self, pred):
        return next(self.find_all(pred), None)


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node('root', {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs, self.cur)
        self.cur.kids.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.kids.append(data)


def has(cls):
    return lambda n: cls in n.cls()


def ref_link(li):
    a = li.find(has('reference-title'))
    tag = li.find(has('tag'))
    credit = li.find(has('reference-credit'))
    desc = li.find(has('reference-description'))
    author, year = '', ''
    if credit:
        parts = clean(credit.text()).rsplit(' · ', 1)
        author = parts[0]
        year = parts[1] if len(parts) > 1 and parts[1] != 'n.d.' else ''
    return link(a.attrs['href'], a.text().replace('↗', ''), author, tag.text() if tag else '', year,
                desc.text() if desc else '')


def owner(n, stop):
    p = n.parent
    while p is not None and p is not stop:
        c = p.cls()
        if p.tag == 'details' and 'concept' in c:
            return p
        if 'field-card' in c:
            return None
        p = p.parent
    return None


def ex_field():
    t = Tree()
    t.feed(read('field'))
    s = Src('field')
    stage_title = {}
    for page in t.root.find_all(lambda n: n.tag == 'section' and 'page' in n.cls()):
        kind = page.attrs.get('data-page')
        if kind in ('home', 'tool-page'):
            continue
        pid = page.attrs['id']
        label = page.attrs.get('data-label', '')
        stage = page.attrs.get('data-stage', '')
        if kind == 'stage-page':
            stage_title[stage] = label
        if kind == 'appendix-page':
            chapter, chno = 'Reference desk', ''
        else:
            chapter, chno = stage_title.get(stage, ''), stage
        sf = page.find(has('standfirst'))
        sec_links, concepts = [], []
        for li in page.find_all(lambda n: 'reference' in n.cls() and n.find(has('reference-title')) is not None):
            o = owner(li, page)
            if o is None:
                sec_links.append(ref_link(li))
        title = 'Stage orientation' if kind == 'stage-page' else label
        s.section(pid, chapter, title, sf.text() if sf else '', chno, sec_links)
        for d in page.find_all(lambda n: n.tag == 'details' and 'concept' in n.cls()):
            if 'orientation-card' in d.cls():
                # orientation readings belong to the section, not to a concept
                s.sections[-1]['links'].extend(ref_link(li) for li in d.find_all(has('reference')))
                continue
            ttl = d.find(has('card-title'))
            terms = d.find(has('terms'))
            note = d.find(has('note-text'))
            links = [ref_link(li) for li in d.find_all(lambda n: 'reference' in n.cls() and n.tag == 'li')]
            s.concept(d.attrs['id'], pid, ttl.text(), note.text() if note else '',
                      terms.text() if terms else '', [], links)
    return s


EXTRACTORS = {'begins': ex_begins, 'field': ex_field, 'atlas': ex_atlas, 'm1': ex_m1, 'm2': ex_m2,
              'core': ex_core, 'exp': ex_exp}

URL_RE = re.compile(r'https?://[^\s"\'<>\\]+')
NOISE = ('w3.org/2000/svg', 'w3.org/1999/xhtml', 'w3.org/1998/Math', 'fonts.googleapis', 'fonts.gstatic', 'w3.org/1999/xlink')


def raw_urls(key):
    text = read(key)
    urls = set()
    for u in URL_RE.findall(text):
        u = u.rstrip('.,;)]}')
        if not any(x in u for x in NOISE):
            urls.add(u)
    return urls


def main():
    inv = {}
    for key, fn in EXTRACTORS.items():
        s = fn()
        inv[key] = s.dump()
        got = {l['u'] for c in s.concepts for l in c['links']} | {l['u'] for x in s.sections for l in x['links']} | {l['u'] for l in s.loose}
        raw = raw_urls(key)
        missing = sorted(raw - got)
        inv[key]['raw_missing'] = missing
        print('%-7s sections=%4d concepts=%4d links=%5d distinct=%4d loose=%3d pathways=%2d raw=%4d raw-not-extracted=%d'
              % (key, len(s.sections), len(s.concepts),
                 sum(len(c['links']) for c in s.concepts) + sum(len(x['links']) for x in s.sections),
                 len(got), len(s.loose), len(s.pathways), len(raw), len(missing)))
        for u in missing[:8]:
            print('    raw only:', u)
    (BUILD / 'inventory.json').write_text(json.dumps(inv, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
