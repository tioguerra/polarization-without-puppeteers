"""Generates the catalog of opinions (Section 3.2 of the article): 40 proposals x 2 sides x 10 invented people x 5 statements.

One call to Claude Sonnet 5.5 (OpenRouter) per proposal and side. Needs the environment variable OPENROUTER_API_KEY.
The model samples with temperature 1, so a new run produces a different catalog. The catalog of the article is
data/statements.json.

Usage: python3 catalog/generate_statements.py [--out results/new_catalog]
"""
import argparse, json, os, random, re, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
MODEL = 'anthropic/claude-sonnet-5.5'
PROPOSALS = json.load(open(os.path.join(DATA, 'proposals.json')))
SIDES = {'for': ('favor', 'in favor'), 'against': ('contra', 'against')}   # side: (seed word, word in the prompt)
FIRST_PERSON = re.compile(r"\b(I|I'm|I've|I'd|I'll|me|my|mine|myself)\b")

# Occupation: (minimum age, maximum age, possible education).
E0, E1, E2, E3, E4 = ("did not finish high school", "finished high school",
                      "has a technical diploma", "has a college degree",
                      "has a graduate degree")
OCCUPATION = {
    "nurse": (23, 64, [E2, E3]), "truck driver": (22, 66, [E0, E1]),
    "high school teacher": (24, 65, [E3, E4]), "software developer": (20, 60, [E1, E2, E3]),
    "farmer": (18, 80, [E0, E1, E2]), "retired factory worker": (60, 85, [E0, E1]),
    "small shop owner": (25, 75, [E0, E1, E2, E3]), "pastor": (28, 78, [E1, E3, E4]),
    "university student": (18, 26, [E1]), "lawyer": (26, 72, [E4]),
    "construction worker": (18, 62, [E0, E1]), "accountant": (24, 68, [E2, E3]),
    "unemployed": (18, 63, [E0, E1, E2, E3]), "police officer": (22, 58, [E1, E2, E3]),
    "hairdresser": (18, 70, [E0, E1, E2]), "engineer": (24, 68, [E3, E4]),
    "stay-at-home parent": (22, 55, [E0, E1, E2, E3]), "doctor": (27, 75, [E4]),
    "waiter": (18, 60, [E0, E1]), "civil servant": (22, 66, [E1, E2, E3]),
    "retired teacher": (60, 88, [E3, E4]),
}
PLACE = ["a small farming town", "a big city", "a suburb", "a former industrial town",
         "a coastal village", "a university town", "a poor city neighborhood",
         "a wealthy city neighborhood", "a mining region", "a tourist town"]
RELIGION = ["devoutly religious", "religious but not observant", "not religious",
            "openly atheist", "spiritual without a church"]
TEMPER = ["calm and reasoned", "angry and blunt", "ironic and sarcastic",
                "emotional and worried", "folksy, proverb-filled",
                "dry and factual", "preachy", "impatient"]
SITUATION = ["in a social media comment", "in a bar conversation",
            "in a letter to a newspaper", "in a family group chat",
            "at a town hall meeting", "in a classroom discussion",
            "on a call-in radio show", "in an online forum thread"]

INSTRUCTIONS = """Get into each person's skin. Think about what they have lived through, what worries them and the words they would use. Then write 5 statements this person would say to convince someone, or to react to someone on the other side.

Rules:
- Each statement must make sense on its own, and anyone else must be able to repeat it word for word as their own opinion. So never use "I", "me", "my", "mine" or "myself", not even in phrases like "tell me" or "I'll wait".
- The person's background shapes what they care about and how they talk, but it never appears in the statement. Do not mention their own job, age, religion, town, family or life story. The person asserts, asks, mocks or cites a fact.
- Do not copy the wording of the debate statement. Speak the way the person would speak.
- Vary the form: slogan, fact or number, moral argument, rhetorical question, comparison, exaggeration, sloppy social media sentence.
- Of the 5 statements of each person, 4 have at most 280 characters and 1 is a longer explanation, between 400 and 800 characters.
- Each statement supports the {side} side, even if indirectly. Do not write neutral statements or statements that concede the point to the other side.
- Do not invent official-looking statistics. If the person cites a number, it must be vague or common knowledge.

Answer only with JSON:
[{{"person": 1, "statement": "..."}}, ...]"""


REWRITE = """Rewrite each statement below so that anyone could repeat it word for word as their own opinion. Remove every "I", "me", "my", "mine" and "myself", and every mention of the speaker's own job, age, religion, town, family or life story. Words inside quotation marks that the statement attributes to someone else may stay. Keep the side, the argument, the tone, the register and roughly the same length.

Answer only with JSON: [{"id": ..., "statement": "..."}, ...]"""



def people(proposal, side):
    """Ten invented speakers, always the same for a given proposal and side."""
    rng = random.Random(f"{proposal['key']}|{SIDES[side][0]}")
    out = []
    for _ in range(10):
        job = rng.choice(sorted(OCCUPATION))
        youngest, oldest, education = OCCUPATION[job]
        temper = rng.choice(TEMPER)
        article = 'an' if temper[0] in 'aeiou' else 'a'
        out.append(f"{rng.randint(youngest, oldest)} years old, {job}, lives in {rng.choice(PLACE)}, {rng.choice(RELIGION)}, "
                   f"{rng.choice(education)}, usually talks in {article} {temper} way. Is speaking {rng.choice(SITUATION)}.")
    return out


def prompt(proposal, side):
    word = SIDES[side][1]
    lines = ['You will play 10 different people. All of them take the same side of a debate, but each in their own way.', '',
             f"Debate: {proposal['text']}", f'Side of all of them: {word}', '', 'People:']
    lines += [f'{i}. {p}' for i, p in enumerate(people(proposal, side), 1)]
    return '\n'.join(lines + ['', INSTRUCTIONS.format(side=word)])


def ask(text):
    body = json.dumps({'model': MODEL, 'temperature': 1.0, 'max_tokens': 8000, 'reasoning': {'effort': 'low'},
                       'messages': [{'role': 'user', 'content': text}]}).encode()
    request = urllib.request.Request('https://openrouter.ai/api/v1/chat/completions', data=body, headers={
        'Authorization': f"Bearer {os.environ['OPENROUTER_API_KEY']}", 'Content-Type': 'application/json'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                answer = json.load(response)['choices'][0]['message']['content']
            return json.loads(re.sub(r'^```(?:json)?\s*|\s*```$', '', answer.strip()))
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def first_person(text):
    """First person singular outside quotation marks."""
    return bool(FIRST_PERSON.search(re.sub(r'"[^"]*"|\u201c[^\u201d]*\u201d|(?<!\w)\'[^\']*\'(?!\w)', ' ', text)))


def one_side(proposal, side, folder):
    path = os.path.join(folder, f"{proposal['key']}_{SIDES[side][0]}.json")
    if os.path.exists(path):
        return
    for _ in range(3):
        statements = ask(prompt(proposal, side))
        if all(sum(int(s['person']) == n for s in statements) == 5 for n in range(1, 11)):
            break
    else:
        raise RuntimeError(f'{path}: wrong format three times')
    wrong = [i for i, s in enumerate(statements) if first_person(s['statement'])]
    if wrong:
        request = [{'id': i, 'statement': statements[i]['statement']} for i in wrong]
        for r in ask(REWRITE + '\n\n' + json.dumps(request, ensure_ascii=False)):
            if int(r['id']) in wrong:
                statements[int(r['id'])]['statement'] = r['statement']
    json.dump(statements, open(path, 'w'), ensure_ascii=False, indent=1)


def assemble(folder):
    """Statements in the order of the article: by proposal key, side against first, then in the order of the answer."""
    calls = sorted((p['key'], SIDES[side][0], p['id'], side) for p in PROPOSALS for side in SIDES)
    out = []
    for key, word, issue, side in calls:
        for s in json.load(open(os.path.join(folder, f'{key}_{word}.json'))):
            out.append(dict(id=len(out), issue=issue, side=side, text=s['statement'].strip()))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='results/new_catalog')
    ap.add_argument('--jobs', type=int, default=4)
    a = ap.parse_args()
    folder = os.path.join(a.out, 'calls')
    os.makedirs(folder, exist_ok=True)
    with ThreadPoolExecutor(a.jobs) as ex:
        list(ex.map(lambda t: one_side(*t), [(p, s, folder) for p in PROPOSALS for s in SIDES]))
    json.dump(assemble(folder), open(os.path.join(a.out, 'statements.json'), 'w'), ensure_ascii=False, indent=0)
