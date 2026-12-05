"""CLI. Run from the repo root:  pipeline/.venv/Scripts/python -m manavein <command>  (with PYTHONPATH=pipeline),
or from pipeline/:  python -m manavein <command>."""

import argparse
from pathlib import Path


def xy(s):
    x, y = (float(v) for v in s.split(','))
    if not (0 <= x <= 1 and 0 <= y <= 1):
        raise argparse.ArgumentTypeError('tap must be "x,y" fractions in 0-1')
    return x, y


def main():
    ap = argparse.ArgumentParser(prog='manavein')
    sub = ap.add_subparsers(dest='cmd', required=True)

    c = sub.add_parser('cutout', help='arm-only cut-out of one photo (step 3B)')
    c.add_argument('photo')
    c.add_argument('--elbow', type=xy, required=True, help='elbow tap as x,y fractions of width,height')
    c.add_argument('--fist', type=xy, required=True, help='fist tap as x,y fractions')
    c.add_argument('--out', help='default: <photo dir>/upload/front.png')

    i = sub.add_parser('import', help='GLB -> vein map + sites -> site/models/<id>/ + catalog.json')
    i.add_argument('glb')
    i.add_argument('--id', help='e.g. arm-04 (default: next free number)')
    i.add_argument('--title')
    i.add_argument('--desc', default='')
    i.add_argument('--notes', default='')
    i.add_argument('--side', choices=['left', 'right', 'unknown'], default='unknown')
    i.add_argument('--difficulty', choices=['easy', 'medium', 'hard', 'unrated'], default='unrated')
    i.add_argument('--consent', default='', help='volunteer code, e.g. V-004 (never a name)')
    i.add_argument('--vein-signal', type=float, help='photo vein-signal score, if measured')

    sub.add_parser('rebuild-catalog', help='regenerate site/catalog.json from every meta.json')
    a = ap.parse_args()

    if a.cmd == 'cutout':
        from .cutout import cutout

        out = Path(a.out or Path(a.photo).parent / 'upload' / 'front.png')
        out.parent.mkdir(parents=True, exist_ok=True)
        frac = cutout(a.photo, a.elbow, str(out), fist_xy=a.fist)
        print(f'{out}  (arm covers {frac:.0%} of the photo)')
    elif a.cmd == 'import':
        from .importer import import_glb

        import_glb(a.glb, a.id, a.title, a.desc, a.side, a.difficulty, a.consent, a.notes, a.vein_signal)
    else:
        from .importer import rebuild_catalog

        print(f'{len(rebuild_catalog())} arms in catalog.json')


if __name__ == '__main__':
    main()
