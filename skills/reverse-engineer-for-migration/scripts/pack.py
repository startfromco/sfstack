#!/usr/bin/env python3
"""Mechanical checks for a reverse-engineering pack. Output is short on purpose:
the manager agent reads it, so long lists are capped.

  pack.py inventory --repo R                 write .work/inventory.tsv, print totals
  pack.py slices    --repo R [--show NAME]   validate .work/slices.tsv, or list one slice
  pack.py check     --repo R --stage spec|final
"""
import argparse
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from fnmatch import fnmatchcase
from pathlib import Path

PACK = "docs/reverse-engineering"
LIMIT = 60_000  # estimated tokens of source per slice
SHOWN = 8       # examples printed per problem; `check` saves the full list
FULL = []

# Only names that are never hand-written code. `build/`, `vendor/` and the like can be real
# source, so they are listed and the scout decides.
SKIP_DIRS = {"node_modules", ".git", ".venv", "__pycache__", ".next", "Pods", "DerivedData"}
LOCKS = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "Cargo.lock",
         "poetry.lock", "uv.lock", "Gemfile.lock", "composer.lock", "go.sum", "Package.resolved"}
CITE = re.compile(r"(?<![\w/:.@-])((?:[\w.@()\[\]$+-]+/)*(?:[\w.@()\[\]$+-]*\.[A-Za-z]\w*|"
                  r"\w*(?:Dockerfile|Makefile|Justfile|Procfile|Gemfile|Rakefile|Jenkinsfile))):(\d+)(?:[-–](\d+))?")
SECRETS = re.compile(r"eyJ[\w-]{10,}\.[\w-]{10,}\.|AKIA[0-9A-Z]{16}|\b[sr]k_live_\w{10,}|"
                     r"\bgh[pousr]_\w{30,}|\$2[aby]\$\d\d\$[./\w]{40,}|-----BEGIN [A-Z ]*PRIVATE KEY")


def read(path):
    return path.read_text(encoding="utf-8", errors="replace")


def repo_files(repo):
    git = subprocess.run(["git", "-C", str(repo), "ls-files", "-z", "--cached", "--others",
                          "--exclude-standard"], capture_output=True, text=True)
    if git.returncode == 0:
        names = git.stdout.split("\0")
    else:
        names = [p.relative_to(repo).as_posix() for p in repo.rglob("*")]
    for name in sorted(set(filter(None, names))):
        if (repo / name).is_file() and not name.startswith(PACK + "/"):
            yield name


def kind_of(path, name):
    parts = name.split("/")
    if SKIP_DIRS & set(parts[:-1]) or parts[-1] in LOCKS or ".min." in parts[-1]:
        return "skip"
    with path.open("rb") as fh:
        if b"\0" in fh.read(8192):
            return "skip"
    return "doc" if name.lower().endswith((".md", ".mdx", ".rst", ".txt")) else "source"


def inventory(repo, work):
    work.mkdir(parents=True, exist_ok=True)
    rows = [(n, (repo / n).stat().st_size // 4, kind_of(repo / n, n)) for n in repo_files(repo)]
    (work / "inventory.tsv").write_text("".join(f"{n}\t{t}\t{k}\n" for n, t, k in rows), encoding="utf-8")
    for kind in ("source", "doc", "skip"):
        sel = [t for _, t, k in rows if k == kind]
        print(f"{kind}: {len(sel)} files, ~{sum(sel):,} tokens")
    dirs = Counter()
    for n, t, k in rows:
        if k == "source":
            dirs["/".join(n.split("/")[:-1][:3]) or "."] += t
    print("Largest source directories (first 3 levels):")
    for d, t in dirs.most_common(40):
        print(f"  {t:>9,}  {d}")
    return 0


def load_slices(work):
    inv = [line.split("\t") for line in read(work / "inventory.tsv").splitlines()]
    rules = []
    for i, line in enumerate(read(work / "slices.tsv").splitlines(), 1):
        if line.strip() and not line.startswith("#"):
            if line.count("\t") != 1:
                sys.exit(f"slices.tsv line {i}: expected slice<TAB>pattern")
            rules.append([x.strip() for x in line.split("\t")])
    slices, orphans = defaultdict(list), []
    for name, tokens, kind in inv:
        if kind == "skip":
            continue
        # Brackets are literal: route folders are often named [id].
        hit = next((s for s, pat in rules if fnmatchcase(name, pat.replace("[", "[[]"))), None)
        if hit:
            slices[hit].append((name, int(tokens)))
        else:
            orphans.append(name)
    return rules, slices, orphans


def problem(title, items):
    items = list(items)
    if items:
        FULL.extend([f"## {title}", *(f"- {item}" for item in items), ""])
        print(f"FAIL {title}: {len(items)}")
        for item in items[:SHOWN]:
            print(f"  - {item}")
        if len(items) > SHOWN:
            print(f"  ... {len(items) - SHOWN} more")
    return len(items)


def slices_cmd(work, show):
    rules, slices, orphans = load_slices(work)
    if show:
        if show not in slices:
            sys.exit(f"no files in slice {show!r}")
        for name, tokens in slices[show]:
            print(f"{tokens}\t{name}")
        return 0
    oversized = []
    for name, files in sorted(slices.items()):
        total = sum(t for _, t in files)
        print(f"{name}: {len(files)} files, ~{total:,} tokens")
        if name != "skip" and total > LIMIT and len(files) > 1:
            oversized.append(f"{name} ~{total:,} (limit {LIMIT:,})")
    work_slices = [n for n in slices if n != "skip"]
    fewest = -(-sum(t for n in work_slices for _, t in slices[n]) // LIMIT)
    print(f"{len(work_slices)} slices (at the size limit, {fewest} would hold everything)")
    if len(work_slices) > max(3, 2 * fewest):
        print("NOTE slices are small: merge neighbours, each one costs a worker")
    bad = problem("slice names (use a-z, 0-9 and hyphens; not readme)",
                  sorted({s for s, _ in rules if s == "readme" or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", s)}))
    bad += problem("oversized slices", oversized)
    bad += problem("files in no slice", orphans)
    bad += problem("slices that match no files", sorted({s for s, _ in rules} - set(slices)))
    print("Slices OK" if not bad else "Slices need work")
    return 1 if bad else 0


def check(repo, pack, work, stage):
    bad = 0
    fsd = pack / "01-functional-spec"
    need = ["01-functional-spec/README.md", "02-software-spec.md", "03-architecture.md",
            "04-existing-stack.md", "05-tech-specs/README.md", "06-state-machines.md"]
    if stage == "final":
        need += ["07-target-architecture-and-stack.md", "08-migration-and-parity-plan.md", "INDEX.md"]
    bad += problem("missing or empty documents",
                   [n for n in need if not (pack / n).is_file() or not read(pack / n).strip()])

    _, slices, _ = load_slices(work)
    bad += problem("slices with no tech spec",
                   [s for s in slices if s != "skip" and not (pack / "05-tech-specs" / f"{s}.md").is_file()])

    table = work / "features.tsv"
    rows = [[c.strip() for c in r.split("\t")] for r in read(table).splitlines()[1:] if r.strip()] if table.is_file() else []
    bad += problem("features.tsv rows without 5 columns", ["\t".join(r) for r in rows if len(r) != 5])
    rows = [r for r in rows if len(r) == 5]
    ids = [r[0] for r in rows]
    bad += problem("features.tsv", [] if ids else ["missing or has no features"])
    bad += problem("duplicate feature IDs", [i for i, n in Counter(ids).items() if n > 1])
    written = {p.name for p in fsd.glob("F-*.md")}
    planned = {r[4] for r in rows}
    bad += problem("feature spec files not written", sorted(planned - written))
    bad += problem("feature files not in features.tsv", sorted(written - planned))
    bad += problem("feature files with no link to a tech spec", [
        n for n in sorted(planned & written) if "05-tech-specs/" not in read(fsd / n)])

    docs = [p for p in sorted(pack.rglob("*.md")) if ".work" not in p.relative_to(pack).parts]
    broken, links = [], []
    lengths = {}
    names = list(repo_files(repo))
    suffixes = {Path(n).suffix for n in names}
    spaced = {n.replace(" ", "+"): n for n in names if " " in n}
    for doc in docs:
        rel = doc.relative_to(pack).as_posix()
        text = read(doc)
        citable = text
        for alias, name in spaced.items():
            citable = citable.replace(name, alias)
        for m in CITE.finditer(citable):
            path, last = m.group(1), int(m.group(3) or m.group(2))
            path = spaced.get(path, path)
            if path[0] in "([" and not (repo / path).is_file():
                path = path[1:]  # "(src/a.ts:4)"; a real "(group)/a.ts" is kept above
            if "/" not in path and "." in path and Path(path).suffix not in suffixes:
                continue  # host:port, not a citation
            if path not in lengths:
                target = repo / path
                # Rejects /tmp/a.md and ../a.md. Compares the written path: a tracked symlink may point outside.
                inside = Path(os.path.normpath(target)).is_relative_to(repo)
                lengths[path] = len(read(target).splitlines()) if inside and target.is_file() else None
            if lengths[path] is None:
                broken.append(f"{rel}: {m.group(0)} (no such file)")
            elif last > lengths[path] or int(m.group(2)) < 1:
                broken.append(f"{rel}: {m.group(0)} (file has {lengths[path]} lines)")
        prose = re.sub(r"```.*?```|`[^`\n]*`", "", text, flags=re.S)
        for target in re.findall(r"\]\(([^)\s]+)\)", prose):
            target = target.split("#")[0]
            if target and not re.match(r"[a-z][a-z0-9+.-]*:", target) and not (doc.parent / target).exists():
                links.append(f"{rel}: {target}")
    bad += problem("citations that do not resolve", broken)
    bad += problem("broken links", links)

    terms_file = work / "tech-terms.txt"
    terms = [t.strip() for t in read(terms_file).splitlines() if t.strip()] if terms_file.is_file() else []
    bad += problem("tech-terms.txt", [] if terms else ["missing or empty, so the leak scan cannot run"])
    if terms:
        leak = re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, terms)) + r")(?![\w-])", re.I)
        # Links into 05-tech-specs are evidence pointers and may carry a slice name.
        bad += problem("tech leaks in 01-functional-spec", [
            f"{p.name}:{n}: {m.group(0)}" for p in sorted(fsd.glob("*.md"))
            for n, line in enumerate(read(p).splitlines(), 1)
            for m in leak.finditer(re.sub(r"\]\([^)]*\)|\S*05-tech-specs/\S*", "", line))])

    bad += problem("possible secrets (redact)", [
        p.relative_to(pack).as_posix() for p in sorted(pack.rglob("*"))
        if p.is_file() and p.stat().st_size < 5_000_000 and SECRETS.search(read(p))])

    if stage == "final":
        plan = pack / "08-migration-and-parity-plan.md"
        section = re.search(r"^#+ .*parity.*matrix.*\n((?:(?!#+ ).*\n?)*)", read(plan) if plan.is_file() else "", re.I | re.M)
        matrix = {x.strip().strip("|").split("|")[0].strip(" `*") for x in section.group(1).splitlines()
                  if x.lstrip().startswith("|")} if section else set()
        bad += problem("features with no parity-matrix row",
                       [i for i in ids if i not in matrix])
        bad += problem("target fields still pending", [
            f"{p.name}:{n}" for p in docs if p.parent == pack
            for n, line in enumerate(read(p).splitlines(), 1) if "TBD (after sign-off)" in line])

    labels = Counter()
    for name in planned & written:
        line = next((x for x in read(fsd / name).splitlines() if "Evidence" in x), "")
        label = re.search(r"verified \(runtime\)|inferred \(static\)|unknown", line)
        labels[label.group(0) if label else "no label"] += 1
    print("Feature evidence: " + ", ".join(f"{k} {n}" for k, n in labels.items()))
    (work / "checks").mkdir(exist_ok=True)
    (work / "checks" / "pack-check.md").write_text("\n".join(FULL) or "No problems.\n", encoding="utf-8")
    print(f"{stage} check: {'PASS' if not bad else str(bad) + ' problems'} ({len(ids)} features, {len(docs)} documents)")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["inventory", "slices", "check"])
    ap.add_argument("--repo", required=True, type=Path)
    ap.add_argument("--show", metavar="SLICE")
    ap.add_argument("--stage", choices=["spec", "final"], default="spec")
    args = ap.parse_args()
    repo = args.repo.resolve()
    pack = repo / PACK
    work = pack / ".work"
    if args.command == "inventory":
        return inventory(repo, work)
    for name in ("inventory.tsv", "slices.tsv"):
        if not (work / name).is_file():
            sys.exit(f"missing {work / name}")
    if args.command == "slices":
        return slices_cmd(work, args.show)
    return check(repo, pack, work, args.stage)


if __name__ == "__main__":
    sys.exit(main())
