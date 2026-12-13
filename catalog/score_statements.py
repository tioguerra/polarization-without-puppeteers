"""Scores each statement on the 23 orientations (Section 3.2 of the article), in three passes.

The statements go in shuffled batches of 50, with text and id only. Each pass asks Claude Sonnet 5.5, through
`claude -p` (Claude Code command line, no tools), for 21 fields with the rubric rubric_scores.md and for the two
freedom fields with rubric_freedom.md. The rubrics and the request are in Portuguese, as used for the article.
The model is not deterministic, so a new run gives slightly different scores. The scores of the article are
data/score_passes.json.

Usage: python3 catalog/score_statements.py [--statements catalog/data/statements.json] [--out results/new_scores]
"""
import argparse, json, os, random, re, subprocess
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = 'claude-sonnet-5-5'
EN = json.load(open(os.path.join(HERE, 'data', 'score_passes.json')))['fields']
# Field names in the request, in the order of EN. The first rubric also had a single field "liberdade",
# later replaced by the two freedom fields.
PT = ['secular', 'autoexpressao', 'religiao', 'autoridade', 'familia', 'vida', 'nacao', 'seguranca', 'ordem', 'ambiente',
      'tolerancia', 'genero', 'participacao', 'confianca', 'bemestar', 'igualdade', 'estatal', 'governo', 'ambiente_antes',
      'ciencia', 'religiao_publica', 'liberdade_pessoal', 'liberdade_economica']
REQUESTS = [('rubric_scores.md', '', PT[:20] + ['liberdade', 'religiao_publica']),
            ('rubric_freedom.md', '\nNesta tarefa, responda só os campos `liberdade_pessoal` e `liberdade_economica`.', PT[21:])]


def ask(prompt):
    r = subprocess.run(['claude', '-p', '--model', MODEL, '--system-prompt',
                        'You are a careful annotator. Answer only with the JSON that is asked for.', '--tools', '',
                        '--no-session-persistence', '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}',
                        '--setting-sources', '', '--disable-slash-commands', '--output-format', 'json'],
                       input=prompt, capture_output=True, text=True, timeout=900)
    answer = json.loads(r.stdout)
    if answer.get('is_error'):
        raise RuntimeError(answer.get('result', 'claude -p failed')[:300])
    return json.loads(re.sub(r'^```(?:json)?\s*|\s*```$', '', answer['result'].strip()))


def score(rubric, extra, fields, batch):
    """Notes for a batch; statements left out of an answer are asked again."""
    text = open(os.path.join(HERE, rubric)).read() + extra
    done = {}
    for _ in range(12):
        missing = [s for s in batch if s['id'] not in done]
        if not missing:
            return done
        request = [{'id': k, 'text': s['text']} for k, s in enumerate(missing)]
        try:
            answer = ask(text + '\n\n## Tarefa\n\nDê as notas de cada frase abaixo, em todos os campos. Responda só com '
                         'JSON, uma lista com um objeto por frase, na forma {"id": ..., '
                         + ', '.join(f'"{c}": ...' for c in fields) + '}.\n\n' + json.dumps(request, ensure_ascii=False))
        except (json.JSONDecodeError, RuntimeError, subprocess.TimeoutExpired):
            continue
        for x in answer:
            if isinstance(x.get('id'), int) and 0 <= x['id'] < len(missing) and all(c in x for c in fields):
                done[missing[x['id']]['id']] = x
    raise RuntimeError('incomplete batch')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--statements', default=os.path.join(HERE, 'data', 'statements.json'))
    ap.add_argument('--out', default='results/new_scores')
    ap.add_argument('--jobs', type=int, default=4)
    a = ap.parse_args()
    statements = json.load(open(a.statements))
    passes = {p: [[0] * len(PT) for _ in statements] for p in 'ABC'}
    with ThreadPoolExecutor(a.jobs) as ex:
        jobs = []
        for p in 'ABC':
            order = list(range(len(statements)))
            random.Random(f'notas|{p}').shuffle(order)
            for j in range(0, len(order), 50):
                batch = [statements[i] for i in order[j:j + 50]]
                jobs += [(p, ex.submit(score, *request, batch)) for request in REQUESTS]
        for p, job in jobs:
            for i, x in job.result().items():
                for k, field in enumerate(PT):
                    if field in x:
                        passes[p][i][k] = x[field]
    os.makedirs(a.out, exist_ok=True)
    json.dump(dict(fields=EN, passes=passes), open(os.path.join(a.out, 'score_passes.json'), 'w'), separators=(',', ':'))
