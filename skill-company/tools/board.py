#!/usr/bin/env python3
"""The company task board and the publish gate. Standard library only.

A skill moves: new -> drafting -> waiting (for the supervisor) -> approved -> published.
The approval is tied to a fingerprint of the draft, so a draft edited after
approval cannot be published until it is approved again.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# the fields claude.ai accepts on upload, so a published skill works everywhere
FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
SECRET = re.compile(r"(sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_\w{30,}|AKIA[0-9A-Z]{16}"
                    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
AR = {"new": "جديدة", "drafting": "قيد العمل", "waiting": "تنتظر موافقتك",
      "approved": "موافق عليها", "published": "منشورة"}


class Refused(Exception):
    pass


def path(*parts):
    return os.path.join(ROOT, *parts)


def load():
    try:
        with open(path("board", "tasks.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}


def save(tasks):
    os.makedirs(path("board"), exist_ok=True)
    with open(path("board", "tasks.json"), "w", encoding="utf-8") as fh:
        json.dump(tasks, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    with open(path("board", "BOARD.md"), "w", encoding="utf-8") as fh:
        fh.write(render(tasks))


def render(tasks):
    lines = ["# لوحة المهام", "", "| المهارة | المطلوب | الحالة | ملاحظتك الأخيرة |", "| --- | --- | --- | --- |"]
    for name, t in tasks.items():
        cells = [name, t["goal"], AR[t["state"]], t.get("note", "")]
        lines.append("| %s |" % " | ".join(c.replace("|", "/").replace("\n", " ") for c in cells))
    return "\n".join(lines) + "\n"


def files(folder):
    out = []
    for base, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for n in dirs + names:
            if os.path.islink(os.path.join(base, n)):
                raise Refused("links are not allowed in a skill: %s" % n)
        out += [os.path.join(base, n) for n in names]
    return sorted(out, key=lambda p: os.path.relpath(p, folder))


def fingerprint(folder):
    h = hashlib.sha256()
    for p in files(folder):
        with open(p, "rb") as fh:
            data = fh.read()
        h.update(("%s\0%d\0" % (os.path.relpath(p, folder), len(data))).encode("utf-8"))
        h.update(data)
    return h.hexdigest()


def check(name):
    """Every problem with a draft, as a list. Empty means it passes."""
    folder = path("drafts", name)
    skill = os.path.join(folder, "SKILL.md")
    if not os.path.isfile(skill):
        return ["drafts/%s/SKILL.md is missing" % name]
    problems = []
    with open(skill, encoding="utf-8") as fh:
        text = fh.read()
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        return ["SKILL.md must start with --- frontmatter ---"]
    head, body = m.groups()
    fields, key = {}, None
    for line in head.splitlines():
        top = re.match(r"^([A-Za-z-]+):\s*(.*)$", line)
        if top:
            key = top.group(1)
            fields[key] = "" if top.group(2) in (">", ">-", "|", "|-") else top.group(2).strip("\"'")
        elif key and line.startswith(" "):
            fields[key] = (fields[key] + " " + line.strip()).strip()
    if fields.get("name") != name:
        problems.append("name must be %s" % name)
    desc = fields.get("description", "")
    if not 40 <= len(desc) <= 1024:
        problems.append("description must be 40 to 1024 characters, it is %d" % len(desc))
    if "<" in desc or ">" in desc:
        problems.append("description cannot contain angle brackets")
    for extra in sorted(set(fields) - FIELDS):
        problems.append("frontmatter field not accepted by claude.ai: %s" % extra)
    if not body.strip():
        problems.append("SKILL.md has no instructions")
    if len(text.splitlines()) > 500:
        problems.append("SKILL.md is over 500 lines")
    for p in files(folder):
        with open(p, encoding="utf-8", errors="replace") as fh:
            if SECRET.search(fh.read()):
                problems.append("looks like a secret key in %s" % os.path.relpath(p, folder))
    return problems


def get(tasks, name, *states):
    if name not in tasks:
        raise Refused("no task named %s" % name)
    if states and tasks[name]["state"] not in states:
        raise Refused("%s is %s, this needs: %s" % (name, tasks[name]["state"], " or ".join(states)))
    return tasks[name]


def add(tasks, name, goal):
    if not NAME.match(name) or len(name) > 64:
        raise Refused("name must be lowercase words joined by hyphens, up to 64 characters")
    if name in tasks:
        raise Refused("%s already exists" % name)
    tasks[name] = {"goal": goal, "state": "new"}


def start(tasks, name):
    # also reopens an approved or published skill for a new version
    get(tasks, name)["state"] = "drafting"
    tasks[name].pop("approved", None)


def submit(tasks, name):
    task = get(tasks, name, "drafting")
    problems = check(name)
    if problems:
        raise Refused("; ".join(problems))
    report = path("reports", name + ".md")
    if not os.path.isfile(report):
        raise Refused("the tester has not written reports/%s.md" % name)
    task.update(state="waiting", submitted=fingerprint(path("drafts", name)))


def approve(tasks, name):
    task = get(tasks, name, "waiting")
    if fingerprint(path("drafts", name)) != task["submitted"]:
        raise Refused("the draft changed after it was submitted: run start, then submit again")
    task.update(state="approved", approved=task["submitted"], approved_on=datetime.date.today().isoformat())


def reject(tasks, name, note):
    task = get(tasks, name, "waiting", "approved")
    task.update(state="drafting", note=note)
    task.pop("approved", None)


def publish(tasks, name):
    task = get(tasks, name, "approved")
    source, target = path("drafts", name), path("skills", name)
    if fingerprint(source) != task["approved"]:
        raise Refused("the draft changed after you approved it: it must be approved again")
    if os.path.isdir(target):
        shutil.rmtree(target)
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
    task["state"] = "published"


def main(argv=None):
    ap = argparse.ArgumentParser(description="company task board")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("add")
    p.add_argument("name")
    p.add_argument("goal")
    for cmd in ("start", "check", "submit", "approve", "publish"):
        sub.add_parser(cmd).add_argument("name")
    p = sub.add_parser("reject")
    p.add_argument("name")
    p.add_argument("note")
    a = ap.parse_args(argv)
    tasks = load()
    try:
        if a.cmd == "list":
            print(render(tasks), end="")
            return 0
        if a.cmd == "check":
            if not NAME.match(a.name):
                raise Refused("bad name")
            problems = check(a.name)
            print("\n".join(problems) or "PASS")
            return 1 if problems else 0
        if a.cmd == "add":
            add(tasks, a.name, a.goal)
        elif a.cmd == "reject":
            reject(tasks, a.name, a.note)
        else:
            {"start": start, "submit": submit, "approve": approve, "publish": publish}[a.cmd](tasks, a.name)
    except Refused as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return 1
    save(tasks)
    print("%s: %s" % (a.name, tasks[a.name]["state"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
