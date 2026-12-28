#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Populate only previewfortesting with fictional MagiCP fixtures.

Run on an empty, initialized preview database, or use --extend for the
original five-contest demo. ReportLab is only needed to generate the PDFs.
When absent in the container, build them on the host with --build-statements
demo.zip, then pass --statements demo.zip inside the container.
"""

import argparse
from collections import Counter
from datetime import datetime, timedelta
from io import BytesIO
from itertools import pairwise
from random import Random
from zipfile import ZIP_DEFLATED, ZipFile


FIXTURES = [
    ("winter2027", "Winter Challenge 2027", "2027-01-16 13:30", 180, 24,
     "neve pista fiocchi rifugio vetta"),
    ("natale2026", "MagiCP Natale 2026", "2026-12-19 13:00", 150, 42,
     "regali auguri slitta doppioni albero"),
    ("halloween2026", "Halloween Contest 2026", "2026-10-30 13:00", 120, 35,
     "zucche pozioni gatti castello"),
    ("primavera2026", "Spring Challenge 2026", "2026-04-18 12:00", 180, 31,
     "sole fiori tulipani acqua vasi terra"),
    ("natale2025", "MagiCP Natale 2025", "2025-12-20 13:00", 150, 28,
     "stelle renne luci alberi presepe"),
]
LIVE = ("sprint", "MagiCP Speed Round", None, 225, 28, "scatto impulsi torri staffetta")
NAMES = """PixelPanda neonbyte Runa42 Algorico KaiZero tama_cpp lumina VoidWolf
nico_dev Maple SaraLoop cloud9 quietcode Gnomo zephyr Silvio_G Kora shadeLeo codeFox
amber_0 twen78 LiFeTech Nova Simo_23 Matt_oi Greta01 Marty22 AlphaBeta Delta99 binaryMoon
LupoBlu Ali_75 CodeNeko AtomHex f_light Skyler noctua andreaDev BubbleSort kiri RedPixel
SaraBlue""".split()
TRAINING = {
    "regali": ("array", "somma"),
    "zucche": ("array", "massimo"),
    "sole": ("minimo", "massimo"),
    "auguri": ("insiemi", "frequenze"),
    "slitta": ("array", "finestra scorrevole"),
    "doppioni": ("insiemi", "frequenze"),
    "castello": ("ricerca", "array"),
    "tulipani": ("ordinamento", "mediana"),
    "fiori": ("frequenze", "insiemi"),
    "pozioni": ("combinatoria", "frequenze"),
    "albero": ("programmazione dinamica",),
    "acqua": ("prefissi", "due puntatori"),
}
EXAMPLE = [4, 1, 6, 4, 2, 1, 3]


def non_adjacent(values):
    a = b = 0
    for x in values:
        a, b = b, max(b, a + x)
    return b


def water(values):
    from itertools import accumulate

    left = accumulate(values, max)
    right = reversed(list(accumulate(reversed(values), max)))
    return sum(min(l, r) - v for l, r, v in zip(left, right, values))


def above_average(values):
    total = sum(values)
    return sum(x * len(values) > total for x in values)


# Every demo exercise accepts the same vector format. Its reference function
# supplies both example outputs and the corresponding CMS Batch test answers.
EXERCISES = {
    "regali": (
        "Gli elfi hanno preparato N sacchi. Ogni numero indica quanti regali contiene un "
        "sacco. Quanti regali dovrà consegnare la squadra in tutto?",
        sum),
    "auguri": (
        "Ogni biglietto porta il codice del destinatario. Quante persone diverse hanno "
        "ricevuto almeno un biglietto?",
        lambda v: len(set(v))),
    "slitta": (
        "La slitta può caricare due pacchi consecutivi dalla fila. Qual è la massima somma "
        "dei pesi di due pacchi vicini?",
        lambda v: max(a + b for a, b in pairwise(v))),
    "doppioni": (
        "Una raccolta contiene N figurine, ciascuna con il proprio codice. Quante figurine "
        "puoi scambiare se vuoi conservare un solo esemplare per codice?",
        lambda v: len(v) - len(set(v))),
    "albero": (
        "N rami sono disposti in fila. Ogni valore è il numero di luci su un ramo. Non puoi "
        "accendere due rami consecutivi. Calcola il massimo numero di luci che puoi "
        "accendere.",
        non_adjacent),
    "zucche": (
        "Ogni lanterna è illuminata da alcune candele. Quante candele contiene la lanterna "
        "che ne ha di più?",
        max),
    "pozioni": (
        "Le fiale con lo stesso codice si possono mescolare. Quante coppie di fiale distinte "
        "hanno codice uguale? Conta ogni coppia una sola volta.",
        lambda v: sum(x * (x - 1) // 2 for x in Counter(v).values())),
    "gatti": (
        "Il custode conta i gatti a ogni rintocco. Quante volte ne conta meno che al "
        "rintocco precedente?",
        lambda v: sum(a > b for a, b in pairwise(v))),
    "castello": (
        "Le torri del castello sono numerate da 1 a N. Trova il numero della torre più alta. "
        "A parità di altezza scegli il numero più piccolo.",
        lambda v: v.index(max(v)) + 1),
    "sole": (
        "I sensori registrano N intensità luminose. Qual è la differenza tra la misura "
        "maggiore e la minore?",
        lambda v: max(v) - min(v)),
    "fiori": (
        "Ogni fiore ha un colore rappresentato da un numero. Quanti colori sono presenti "
        "esattamente una volta nel prato?",
        lambda v: sum(x == 1 for x in Counter(v).values())),
    "tulipani": (
        "Ordina le altezze dei tulipani in ordine crescente e restituisci il valore "
        "centrale. Se i valori centrali sono due, scegli il minore.",
        lambda v: sorted(v)[(len(v) - 1) // 2]),
    "acqua": (
        "N colonne larghe una unità formano un profilo. La pioggia riempie gli avvallamenti "
        "e trabocca dai bordi. Quante unità di acqua restano? Sopra ogni colonna il livello "
        "raggiunge il minore dei massimi a sinistra e a destra, includendo la colonna "
        "stessa.",
        water),
    "vasi": (
        "I vasi sono disposti in fila. Quanto vale la più piccola differenza assoluta tra le "
        "altezze di due vasi consecutivi?",
        lambda v: min(abs(a - b) for a, b in pairwise(v))),
    "terra": (
        "Il sentiero attraversa N quote. Calcola la somma di tutti i dislivelli in salita "
        "tra tappe consecutive. Ignora le discese.",
        lambda v: sum(max(b - a, 0) for a, b in pairwise(v))),
    "stelle": (
        "Il telescopio misura la luminosità di N stelle. Quante stelle sono più luminose "
        "della media?",
        above_average),
    "renne": (
        "Ogni renna ha una velocità. La squadra procede alla velocità della più lenta. "
        "Calcola la velocità della squadra.",
        min),
    "luci": (
        "Le lampadine hanno codici numerici. Quante lampadine hanno codice pari? Anche zero "
        "è pari.",
        lambda v: sum(x % 2 == 0 for x in v)),
    "alberi": (
        "Gli alberi sono numerati da 1 a N. Trova il numero dell'ultimo albero con altezza "
        "massima.",
        lambda v: len(v) - v[::-1].index(max(v))),
    "presepe": (
        "Le statuine sono divise per tipo. Quante statuine appartengono al tipo più comune?",
        lambda v: max(Counter(v).values())),
    "neve": (
        "In N giorni sono cadute diverse quantità di neve. Quanta neve è caduta in totale?",
        sum),
    "pista": (
        "Le piste hanno lunghezze diverse. Calcola la somma delle due lunghezze maggiori.",
        lambda v: sum(sorted(v)[-2:])),
    "fiocchi": (
        "Una foto contiene N fiocchi di neve. Quante dimensioni diverse compaiono nella "
        "foto?",
        lambda v: len(set(v))),
    "rifugio": (
        "I rifugi hanno quote diverse. Calcola la differenza tra la quota massima e la quota "
        "minima.",
        lambda v: max(v) - min(v)),
    "vetta": (
        "Un punto interno del sentiero è una vetta se è più alto di entrambi i punti vicini. "
        "Quante vette incontri?",
        lambda v: sum(a < b > c for a, b, c in zip(v, v[1:], v[2:]))),
    "scatto": (
        "Ogni tempo è espresso in millisecondi. Quanto dura lo scatto più veloce?",
        min),
    "impulsi": (
        "Un sensore invia N impulsi. Quante volte due impulsi consecutivi hanno la stessa "
        "intensità?",
        lambda v: sum(a == b for a, b in pairwise(v))),
    "torri": (
        "Le torri hanno N altezze. Quante torri superano l'altezza media?",
        above_average),
    "staffetta": (
        "Ogni atleta può guadagnare i punti indicati, ma due vicini in fila non possono "
        "correre entrambi. Trova il punteggio massimo.",
        non_adjacent),
}


def statement(name):
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfgen.canvas import Canvas

    prompt, solve = EXERCISES[name]
    stream = BytesIO()
    pdf = Canvas(stream, pagesize=(595, 842), invariant=True)
    pdf.setTitle("MagiCP | " + name.title())
    ink, violet, muted = "#201831", "#6933BC", "#645B76"

    def text(x, y, value, size=13, color=ink, font="Helvetica"):
        pdf.setFillColor(color)
        pdf.setFont(font, size)
        pdf.drawString(x, y, value)

    def heading(y, value):
        text(45, y, value, 15, violet, "Helvetica-Bold")

    pdf.setFillColor("#1B152E")
    pdf.rect(0, 705, 595, 137, fill=1, stroke=0)
    text(45, 796, "MagiCP", 18, "#CCB4FF", "Helvetica-Bold")
    text(401, 797, "PROBLEMA DEMO", 11, "#DED1FA", "Helvetica-Bold")
    text(45, 741, name.title(), 33, "#FFFFFF", "Helvetica-Bold")
    text(45, 672, "Tempo  2 s          Memoria  256 MB          Punteggio  100 punti", 12, muted)
    for i, line in enumerate(simpleSplit(prompt, "Helvetica", 14, 505)):
        text(45, 622 - 20 * i, line, 14)
    heading(488, "Dati in ingresso")
    text(45, 459, "La prima riga contiene il numero N, compreso tra 2 e 10 000.")
    text(45, 438, "La seconda riga contiene N interi da 0 a 1 000 000, separati da spazi.")
    heading(390, "Risultato")
    text(45, 362, "Scrivi un solo intero su standard output. Usa interi a 64 bit se necessario.")
    for x, label, lines in [(45, "Input", [str(len(EXAMPLE)), " ".join(map(str, EXAMPLE))]),
                            (307, "Output", [str(solve(EXAMPLE))])]:
        pdf.setFillColor("#F2EDFC")
        pdf.roundRect(x, 203, 243, 110, 9, fill=1, stroke=0)
        text(x + 16, 286, label, 13, violet, "Helvetica-Bold")
        for i, line in enumerate(lines):
            text(x + 16, 257 - 21 * i, line, 14, ink, "Courier")
    heading(155, "Valutazione")
    text(45, 127, "Ogni caso di prova superato vale 5 punti. Ci sono 20 casi indipendenti.")
    text(45, 50, "MagiCP    /    Magistri Competitive Programming", 11, muted)
    text(525, 50, "1 / 1", 11, muted)
    pdf.save()
    return stream.getvalue()


def vectors():
    rng = Random(1977)
    yield EXAMPLE
    yield [0, 0]
    yield [10**6, 0, 10**6]
    yield list(range(1, 21))
    yield list(range(100, 0, -1))
    yield [10**6] * 10000
    for size in (2, 3, 5, 7, 9, 20, 33, 100, 250, 500, 1000, 3000, 5000, 10000):
        yield [rng.randrange(11 if size < 500 else 1000001) for _ in range(size)]


def add_text(task, name, store):
    """Make demo statements readable in mobile and embedded browsers too."""
    from cms.db import Attachment

    if "statement.txt" not in task.attachments:
        prompt, solve = EXERCISES[name]
        text = (
            f"{prompt}\n\n"
            "## Dati in ingresso\nLa prima riga contiene il numero N, compreso tra 2 e 10 000. "
            "La seconda riga contiene N interi da 0 a 1 000 000, separati da spazi.\n\n"
            "## Risultato\nScrivi un solo intero su standard output. "
            "Usa interi a 64 bit se necessario.\n\n"
            f"## Esempio di input\n    {len(EXAMPLE)}\n    {' '.join(map(str, EXAMPLE))}\n\n"
            f"## Esempio di output\n    {solve(EXAMPLE)}"
        )
        task.attachments["statement.txt"] = Attachment(
            filename="statement.txt", digest=store(text.encode()))


def prepare_task(task, store, documents, public):
    from cms.db import Statement, Testcase

    add_text(task, task.name, store)
    if "it" not in task.statements:
        pdf = documents[task.name] if documents else statement(task.name)
        task.statements["it"] = Statement(language="it", digest=store(pdf))
        task.primary_statements = ["it"]
    dataset = task.active_dataset
    if not dataset.testcases:
        dataset.score_type_parameters = 5
        solve = EXERCISES[task.name][1]
        for i, vector in enumerate(vectors()):
            code = f"{i:02}"
            data = f"{len(vector)}\n" + " ".join(map(str, vector)) + "\n"
            dataset.testcases[code] = Testcase(
                codename=code, public=public, input=store(data.encode()),
                output=store(f"{solve(vector)}\n".encode()))


def submit(session, person, task, number, when, points, public=True):
    from cms.db import Submission, SubmissionResult

    attempt = Submission(
        opaque_id=number, participation=person, task=task, language="C++20 / g++",
        timestamp=when, comment="Risultato simulato per la demo")
    details = []
    if task.active_dataset.score_type == "GroupMin":
        # Four independently scored groups, five tests each.
        points = points // 25 * 25
    for i in range(20):
        outcome = "Correct" if i * 5 < points else "Not correct"
        details.append({"idx": f"{i:02}", "outcome": outcome, "text": [outcome]})
    if task.active_dataset.score_type == "GroupMin":
        details = [{
            "idx": group + 1, "score": 25 if group * 25 < points else 0,
            "max_score": 25, "score_fraction": int(group * 25 < points),
            "testcases": details[group * 5:(group + 1) * 5],
        } for group in range(4)]
    session.add(SubmissionResult(
        submission=attempt, dataset=task.active_dataset, compilation_outcome="ok",
        evaluation_outcome="ok", score=float(points), score_details=details,
        public_score=float(points) if public else 0., public_score_details=details if public else [],
        ranking_score_details=[]))


def create_event(session, fixture, index, users, now, rng):
    from cms.db import Contest, Dataset, Group, Participation, Task

    name, title, dt, duration, count, tasks = fixture
    start = datetime.fromisoformat(dt) if dt else now - timedelta(minutes=45)
    if index == 0 and start <= now:
        start = (now + timedelta(days=14)).replace(hour=13, minute=30, second=0, microsecond=0)
        title = f"Winter Challenge {start.year}"
    group = Group(name="Magistri", start=start, stop=start + timedelta(minutes=duration))
    contest = Contest(
        name=name, description=title, groups=[group], main_group=group,
        timezone="Europe/Rome", allow_registration=index == 0 or dt is None,
        languages=["C++20 / g++", "Python 3 / CPython", "Java / JDK"])
    session.add(contest)
    for code in tasks.split():
        task = Task(name=code, title=code.title(), contest=contest,
                    submission_format=[code + ".%l"], score_mode="max")
        task.active_dataset = Dataset(
            task=task, description="Ufficiale", time_limit=2., memory_limit=256 * 1024**2,
            task_type="Batch", task_type_parameters=["alone", ["", ""], "diff"],
            score_type="Sum", score_type_parameters=5)
    for n, user in enumerate(users[:count]):
        person = Participation(user=user, group=group, contest=contest)
        if index == 0:
            continue
        for j, task in enumerate(contest.tasks):
            minutes = (j + 1) * (16 if dt else 9)
            skill = (count - (n + index * 7) % count) / count
            raw = 120 * skill + 30 - j * 20 + rng.randrange(-35, 36)
            points = max(0, min(100, 5 * round(raw / 5)))
            submit(session, person, task, j + 1, start + timedelta(minutes=minutes),
                   points, public=dt is None)
    return contest


def practice(session, users, tasks, now):
    from cms import FEEDBACK_LEVEL_FULL
    from cms.db import Participation, Task
    from cms.db.user import training_tags
    from cms.server.contest.handlers.training_contest import publish_problem

    rng = Random(1212)
    participants = {}
    for j, (code, tags) in enumerate(TRAINING.items()):
        source = tasks[code]
        name, created = publish_problem(session, source.id, now)
        if not created:
            continue
        task = session.query(Task).filter_by(name=name).one()
        if code == "acqua":
            task.feedback_level = FEEDBACK_LEVEL_FULL
            task.active_dataset.score_type = "GroupMin"
            task.active_dataset.score_type_parameters = [[25, 5] for _ in range(4)]
        session.execute(training_tags.insert(), [{"task_id": task.id, "tag": t} for t in tags])
        for n, user in enumerate(users):
            # Increasingly challenging tasks attract fewer full solves.
            if n and rng.random() < 0.06 + n / 120:
                continue
            if user.id not in participants:
                person = session.query(Participation).filter_by(
                    user_id=user.id, contest_id=task.contest_id).one_or_none()
                participants[user.id] = person or Participation(
                    user=user, contest=task.contest, group=task.contest.main_group)
            full = n + rng.randrange(-7, 7) < 41 - 3.6 * j
            points = 100 if full else rng.randrange(0, 16) * 5
            when = max(source.contest.main_group.stop + timedelta(seconds=1),
                       now - timedelta(hours=rng.randrange(1, 100), minutes=n))
            submit(session, participants[user.id], task, 1_000_000 + task.id, when, points)


def seed(session, now, extend, documents):
    from functools import lru_cache
    from secrets import token_hex
    from sqlalchemy.dialects.postgresql import insert
    from cms.db import Contest, User
    from cms.db.filecacher import FileCacher
    from cms.db.user import user_avatars
    from cms.server.contest.handlers.portal_account import _preset_avatar
    from cmscommon.crypto import hash_password

    events = {c.name: c for c in session.query(Contest)}
    by_name = {u.username: u for u in session.query(User)}
    rng = Random(749815)
    if extend:
        for name, _, _, _, _, codes in FIXTURES:
            if name not in events or [t.name for t in events[name].tasks] != codes.split():
                raise SystemExit("La demo di partenza non corrisponde alle cinque gare previste.")
        if any(n not in by_name or by_name[n].last_name != "Demo" for n in NAMES):
            raise SystemExit("Account della demo mancanti o modificati.")
        users = [by_name[n] for n in NAMES]
    else:
        if events or by_name:
            raise SystemExit("Database già popolato. Usa --extend solo sulla demo esistente.")
        password = hash_password("MagiCP-Test-2026")
        users = [User(first_name=n, last_name="Demo", username=n, password=password)
                 for n in NAMES]
        session.add_all(users)
        session.flush()
        for index, fixture in enumerate(FIXTURES):
            events[fixture[0]] = create_event(session, fixture, index, users, now, rng)

    if LIVE[0] not in events:
        events[LIVE[0]] = create_event(session, LIVE, len(FIXTURES), users, now, Random(45))
    session.flush()
    files = FileCacher()

    @lru_cache(maxsize=None)
    def store(content):
        return files.put_file_content(content, "MagiCP demo")

    tasks = {}
    for fixture in [*FIXTURES, LIVE]:
        for task in events[fixture[0]].tasks:
            prepare_task(task, store, documents, public=fixture == LIVE)
            tasks[task.name] = task
    for index, user in enumerate(users):
        session.execute(insert(user_avatars).values(
            user_id=user.id, token=token_hex(16), image=_preset_avatar(index % 12)
        ).on_conflict_do_nothing(index_elements=["user_id"]))
    session.flush()
    practice(session, users, tasks, now)
    if extend and "magicp_training" in events:
        for task in events["magicp_training"].tasks:
            name = task.name.removesuffix("_training")
            if name in EXERCISES:
                add_text(task, name, store)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extend", action="store_true")
    files = parser.add_mutually_exclusive_group()
    files.add_argument("--build-statements", metavar="ZIP")
    files.add_argument("--statements", metavar="ZIP")
    args = parser.parse_args()
    if args.build_statements:
        with ZipFile(args.build_statements, "w", ZIP_DEFLATED) as archive:
            for name in EXERCISES:
                archive.writestr(name + ".pdf", statement(name))
        return

    from cms.db import SessionGen, engine
    from cmscommon.datetime import make_datetime

    if engine.url.database != "previewfortesting":
        raise SystemExit("Database non autorizzato. La demo richiede previewfortesting.")
    documents = {}
    if args.statements:
        with ZipFile(args.statements) as archive:
            documents = {n: archive.read(n + ".pdf") for n in EXERCISES}
    with SessionGen() as session:
        seed(session, make_datetime(), args.extend, documents)
        session.commit()
    print("MagiCP demo pronta. Sei gare e dodici problemi di allenamento.")


if __name__ == "__main__":
    main()
