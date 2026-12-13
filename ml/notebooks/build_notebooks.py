"""Generator for the Colab notebooks in this folder (01_train_detector, 02_evaluate_detector).

Edit the cell sources here, then regenerate:  python ml/notebooks/build_notebooks.py
An optional argument overrides the output folder (default: this script's folder).
"""
import json
import sys
from pathlib import Path

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent


def nb(cells):
    out = []
    for kind, src in cells:
        src = src.strip("\n")
        lines = [l + "\n" for l in src.split("\n")]
        lines[-1] = lines[-1].rstrip("\n")
        c = {"cell_type": kind, "metadata": {}, "source": lines}
        if kind == "code":
            c.update(execution_count=None, outputs=[])
        out.append(c)
    return {
        "cells": out,
        "metadata": {
            "accelerator": "GPU",
            "colab": {"provenance": [], "gpuType": "T4"},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4, "nbformat_minor": 5,
    }


COMMON_SETUP = r'''
# --- Drive + GPU (PROJE.md 14.3 step 1) ---
from google.colab import drive
drive.mount('/content/drive')
!nvidia-smi
'''

CLONE = r'''
# --- Repo (configs are read from the repo: single source of truth) ---
import os, subprocess, yaml
REPO_DIR = '/content/repo'
if not os.path.isdir(REPO_DIR):
    subprocess.run(['git', 'clone', '--depth', '50', REPO_URL, REPO_DIR], check=True)
subprocess.run(['git', '-C', REPO_DIR, 'fetch', '--depth', '50', 'origin', REPO_REF], check=True)
subprocess.run(['git', '-C', REPO_DIR, 'checkout', '-q', 'FETCH_HEAD'], check=True)
REPO_COMMIT = subprocess.run(['git', '-C', REPO_DIR, 'rev-parse', '--short', 'HEAD'],
                             capture_output=True, text=True).stdout.strip()
cfg = yaml.safe_load(open(f'{REPO_DIR}/{CONFIG}'))
DRIVE = cfg['drive_root']
print('repo commit:', REPO_COMMIT)
print(yaml.safe_dump(cfg, sort_keys=False))
'''

PIP = r'''
# --- Dependencies: pinned Ultralytics version (same as edge requirements) (14.3 step 3) ---
ULTRA_VERSION = cfg['ultralytics_version']
!pip -q install ultralytics=={ULTRA_VERSION}
import ultralytics, torch
assert ultralytics.__version__ == ULTRA_VERSION, f'Expected ultralytics {ULTRA_VERSION}, got {ultralytics.__version__}'
print('ultralytics', ultralytics.__version__, '| torch', torch.__version__, '| CUDA', torch.cuda.is_available())
'''

DATA = r'''
# --- Copy the dataset zip to the local disk and unzip (14.3 steps 4-5) ---
# Reading thousands of small files from Drive is very slow, so training reads from /content.
import json, shutil, zipfile
from pathlib import Path

def require(path, what):
    if not os.path.exists(path):
        raise FileNotFoundError(f'{what} not found on Drive: {path}')
    return path

DATA_ZIP = require(f"{DRIVE}/{cfg['dataset_zip']}", 'Dataset zip')
DATA_NAME = Path(DATA_ZIP).stem
LOCAL = f'/content/datasets/{DATA_NAME}'
if not os.path.exists(f'{LOCAL}/data.yaml'):
    os.makedirs('/content/datasets', exist_ok=True)
    local_zip = f'/content/datasets/{DATA_NAME}.zip'
    if not os.path.exists(local_zip):
        shutil.copy(DATA_ZIP, local_zip)
    with zipfile.ZipFile(local_zip) as z:
        z.extractall(LOCAL)
    os.remove(local_zip)

data_cfg = yaml.safe_load(open(f'{LOCAL}/data.yaml'))
data_cfg['path'] = LOCAL
yaml.safe_dump(data_cfg, open(f'{LOCAL}/data.yaml', 'w'), sort_keys=False)
DATA_MANIFEST = json.load(open(f'{LOCAL}/manifest.json'))
print('dataset:', DATA_MANIFEST['name'], '| created:', DATA_MANIFEST['created_at'],
      '| commit:', DATA_MANIFEST.get('git_commit'))
for s, v in DATA_MANIFEST['stats']['per_split'].items():
    print(f"  {s:5s} images={v['images']:6d}  boxes={v['boxes']}")
'''

METRICS_HELPER = r'''
# --- Helper: metrics -> plain dict (overall + per class) ---
def metrics_to_dict(m):
    names = m.names
    out = {k: float(v) for k, v in m.results_dict.items()}
    per_class = {}
    for i, c in enumerate(m.box.ap_class_index):
        p, r, ap50, ap = m.box.class_result(i)
        per_class[names[int(c)]] = {'precision': float(p), 'recall': float(r),
                                     'mAP50': float(ap50), 'mAP50-95': float(ap)}
    out['per_class'] = per_class
    return out
'''

# ------------------------------------------------------------------ 01
train_cells = [
    ("markdown", r'''
# 01 — Kask + araç detektörü eğitimi (Colab)

PROJE.md 14.3'teki oturum akışı. **Colab'da GPU çalışma zamanı** ile çalıştırın (Çalışma zamanı → Çalışma zamanı türünü değiştir → GPU).

Ön koşullar (Drive, PROJE.md 14.2):
- `MyDrive/kask_ihlal/datasets/<paket>.zip` (örn. `helmet6_v2.zip`)
- `MyDrive/kask_ihlal/weights/pretrained/yolo26s.pt`

Kullanım:
1. Önce `QUICK_TEST = True` ile uçtan uca deneyin (`fraction=0.05`, `epochs=1`).
2. Sonra `QUICK_TEST = False` ile tam eğitim.
3. Oturum **eğitim sürerken** koparsa: `RESUME = True` yapıp Tümünü çalıştır. Eğitim kaldığı epoch'tan devam eder.
4. Eğitim **bittikten sonra** notebook'u yeniden çalıştırırsanız eğitim hücresi eğitimin bittiğini görür ve kendini atlar; test değerlendirmesi yine çalışır. Bitmiş bir eğitim için `RESUME` gerekmez.
5. Sonuçları inceledikten sonra modeli onaylamak için `APPROVE_FINAL = True` ile son hücreyi çalıştırın.
'''),
    ("code", r'''
# --- Parameters ---
REPO_URL = 'https://github.com/Dogukan-klkn/kask-ihlal-tespit.git'
REPO_REF = 'main'                              # branch, tag or commit
CONFIG = 'ml/configs/train_detector_v2.yaml'   # which training config to use (v1: train_detector.yaml)
QUICK_TEST = True                              # small subset + 1 epoch (PROJE.md 20.2)
RESUME = False                                 # continue from runs/detect/<run>/weights/last.pt
APPROVE_FINAL = False                          # copy best.pt to weights/final (last cell)
'''),
    ("code", COMMON_SETUP),
    ("code", CLONE),
    ("code", PIP),
    ("code", DATA),
    ("code", r'''
# --- Training: outputs go straight to Drive, so a dropped session loses nothing (14.3 step 6) ---
import torch
from ultralytics import YOLO

RUNS = f'{DRIVE}/runs/detect'
RUN_NAME = cfg['run_name'] + (cfg['quick_test']['run_suffix'] if QUICK_TEST else '')
RUN_DIR = f'{RUNS}/{RUN_NAME}'
train_args = dict(cfg['train'])
if QUICK_TEST:
    train_args.update(fraction=cfg['quick_test']['fraction'], epochs=cfg['quick_test']['epochs'])

LAST = f'{RUN_DIR}/weights/last.pt'

def checkpoint_state(path):
    """'missing' | 'in_progress' (resumable) | 'finished'.
    At the end of training Ultralytics strips the optimizer and sets epoch=-1 in last.pt."""
    if not os.path.exists(path):
        return 'missing'
    ckpt = torch.load(path, map_location='cpu', weights_only=False)
    if ckpt.get('optimizer') is not None and ckpt.get('epoch', -1) >= 0:
        return 'in_progress'
    return 'finished'

state = 'missing' if QUICK_TEST else checkpoint_state(LAST)
print('run state:', state)
if state == 'finished':
    # Never call train(resume=True) on a finished run: Ultralytics then silently starts a NEW
    # training with default settings (coco8.yaml, local /content folder) instead of failing.
    print('Training already finished; skipping to evaluation.')
elif state == 'in_progress':
    if not RESUME:
        raise RuntimeError(f'{RUN_DIR} has an unfinished run. Set RESUME=True to continue it.')
    model = YOLO(LAST)
    model.train(resume=True)
    if Path(model.trainer.save_dir).resolve() != Path(RUN_DIR).resolve():
        raise RuntimeError(f'Resume wrote to {model.trainer.save_dir}, expected {RUN_DIR}')
else:
    if RESUME:
        raise FileNotFoundError(f'Nothing to resume: {LAST} not found.')
    if os.path.exists(RUN_DIR) and not QUICK_TEST:
        raise RuntimeError(f'{RUN_DIR} exists but has no last.pt; change run_name for a new run.')
    model = YOLO(require(f"{DRIVE}/{cfg['pretrained']}", 'Pretrained weights'))
    model.train(data=f'{LOCAL}/data.yaml', project=RUNS, name=RUN_NAME,
                exist_ok=QUICK_TEST, **train_args)
print('run dir:', RUN_DIR)
'''),
    ("code", METRICS_HELPER),
    ("code", r'''
# --- Test split evaluation of best.pt; results are kept in the run folder on Drive ---
best = require(f'{RUN_DIR}/weights/best.pt', 'best.pt')
model = YOLO(best)
test_metrics = model.val(data=f'{LOCAL}/data.yaml', split='test', imgsz=cfg['train']['imgsz'],
                         project=RUNS, name=f'val_test_{RUN_NAME}', exist_ok=True)
TEST_RESULTS = metrics_to_dict(test_metrics)
json.dump(TEST_RESULTS, open(f'{RUN_DIR}/test_metrics.json', 'w'), indent=2)
print(json.dumps({k: v for k, v in TEST_RESULTS.items() if k != 'per_class'}, indent=2))
for c, v in TEST_RESULTS['per_class'].items():
    print(f"{c:12s} P={v['precision']:.3f} R={v['recall']:.3f} mAP50={v['mAP50']:.3f} mAP50-95={v['mAP50-95']:.3f}")
'''),
    ("code", r'''
# --- Approve: copy best.pt to weights/final + metadata json (14.2 naming, 14.3 rules) ---
import datetime, platform
if not APPROVE_FINAL:
    print('APPROVE_FINAL is False: nothing copied.')
elif QUICK_TEST:
    raise RuntimeError('Quick-test runs are never approved as final models.')
else:
    final_dir = f'{DRIVE}/weights/final'
    os.makedirs(final_dir, exist_ok=True)
    final_pt = f"{final_dir}/{cfg['final_name']}.pt"
    if os.path.exists(final_pt):
        raise RuntimeError(f'{final_pt} already exists; final models are not overwritten.')
    shutil.copy(best, final_pt)
    meta = {
        'model': cfg['final_name'],
        'approved_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'run_dir': RUN_DIR,
        'dataset': {'name': DATA_MANIFEST['name'], 'created_at': DATA_MANIFEST['created_at'],
                    'git_commit': DATA_MANIFEST.get('git_commit'), 'classes': DATA_MANIFEST['classes']},
        'train_config': cfg, 'repo_commit': REPO_COMMIT,
        'ultralytics_version': ultralytics.__version__, 'torch_version': torch.__version__,
        'gpu': torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        'python': platform.python_version(),
        'test_metrics': TEST_RESULTS,
        # Interface contract fields for DEV (CLAUDE.md 'Arayuz sozlesmesi'). recommended_conf is
        # filled later by the ML session from val-split analysis (decision 56), never from test.
        'interface': {
            'class_names': list(DATA_MANIFEST['classes']),
            'class_ids': {c: i for i, c in enumerate(DATA_MANIFEST['classes'])},
            'imgsz': cfg['train']['imgsz'],
            'dataset_version': DATA_MANIFEST['name'],
            'ultralytics_version': ultralytics.__version__,
            'recommended_conf': None,
        },
    }
    json.dump(meta, open(f"{final_dir}/{cfg['final_name']}.json", 'w'), indent=2)
    print('approved ->', final_pt)
'''),
]

# ------------------------------------------------------------------ 02
eval_cells = [
    ("markdown", r'''
# 02 — Detektör değerlendirmesi (Colab)

PROJE.md 15.1: sınıf bazında ve ortalama mAP@0.5, mAP@0.5:0.95, Precision ve Recall; karışıklık matrisi (özellikle `helmet` ↔ `no_helmet` ve `motorcycle` ↔ `bicycle`). Sonuçlar **tüm test kümesi** ve **arka açı (`rear`) alt kümesi** için ayrı ayrı `MyDrive/kask_ihlal/reports/` altına yazılır.

Arka açı alt kümesi, repodaki `ANGLES_CSV` dosyasından okunur (v2 paketi: `ridesafe_test_angles_v2.csv`). Açı sütunu doldurulmadıysa yalnızca tüm test kümesi raporlanır.

Not: ön-etiketlenmiş sınıflar (örn. `bicycle`) için ölçülen metrikler kesin doğruluk değildir (15.1).
'''),
    ("code", r'''
# --- Parameters ---
REPO_URL = 'https://github.com/Dogukan-klkn/kask-ihlal-tespit.git'
REPO_REF = 'main'
CONFIG = 'ml/configs/train_detector_v2.yaml'   # dataset_zip / final_name are read from here
MODEL = None                                   # default: weights/final/<final_name>.pt
ANGLES_CSV = 'ml/configs/ridesafe_test_angles_v2.csv'   # v1 package: ridesafe_test_angles.csv
'''),
    ("code", COMMON_SETUP),
    ("code", CLONE),
    ("code", PIP),
    ("code", DATA),
    ("code", METRICS_HELPER),
    ("code", r'''
# --- Evaluation helpers ---
import csv, re
import numpy as np
from ultralytics import YOLO

MODEL_PATH = require(MODEL or f"{DRIVE}/weights/final/{cfg['final_name']}.pt", 'Model weights')
MODEL_TAG = Path(MODEL_PATH).stem.replace('-', '_')
REPORTS = f'{DRIVE}/reports'
os.makedirs(REPORTS, exist_ok=True)
model = YOLO(MODEL_PATH)

PAIRS = [('helmet', 'no_helmet'), ('motorcycle', 'bicycle')]

def confusion_pairs(m):
    # Ultralytics confusion matrix is indexed [predicted, true]; last row/col = background.
    mat = m.confusion_matrix.matrix
    idx = {n: i for i, n in m.names.items()}
    out = {}
    for a, b in PAIRS:
        ia, ib = idx[a], idx[b]
        out[f'{a}<->{b}'] = {f'true_{a}_pred_{a}': int(mat[ia, ia]), f'true_{a}_pred_{b}': int(mat[ib, ia]),
                             f'true_{b}_pred_{b}': int(mat[ib, ib]), f'true_{b}_pred_{a}': int(mat[ia, ib])}
    return out, mat.astype(int).tolist()

def evaluate(data_yaml, tag):
    m = model.val(data=data_yaml, split='test', imgsz=cfg['train']['imgsz'], plots=True,
                  project=f'{DRIVE}/runs/detect', name=f'eval_{MODEL_TAG}_{tag}', exist_ok=True)
    res = metrics_to_dict(m)
    res['confusion_pairs'], res['confusion_matrix'] = confusion_pairs(m)
    res['confusion_matrix_orientation'] = '[predicted][true], last index = background'
    res.update(model=MODEL_PATH, dataset=DATA_MANIFEST['name'], subset=tag, repo_commit=REPO_COMMIT,
               ultralytics_version=ultralytics.__version__)
    out = f'{REPORTS}/eval_{MODEL_TAG}_{tag}.json'
    json.dump(res, open(out, 'w'), indent=2)
    print(f'--- {tag} -> {out}')
    for c, v in res['per_class'].items():
        print(f"{c:12s} P={v['precision']:.3f} R={v['recall']:.3f} mAP50={v['mAP50']:.3f} mAP50-95={v['mAP50-95']:.3f}")
    print(json.dumps(res['confusion_pairs'], indent=2))
    return res
'''),
    ("code", r'''
# --- Full test split ---
ALL = evaluate(f'{LOCAL}/data.yaml', 'test_all')
'''),
    ("code", r'''
# --- Rear-view subset (main result, PROJE.md 13.4) ---
rows = list(csv.DictReader(open(f'{REPO_DIR}/{ANGLES_CSV}', encoding='utf-8')))
rear = {r['video'] for r in rows if r['angle'].strip().lower() == 'rear'}
unlabeled = [r['video'] for r in rows if not r['angle'].strip()]
if unlabeled:
    print(f'WARNING: {len(unlabeled)} test videos have no angle label yet.')
if not rear:
    print('No rear-labelled test videos: rear subset skipped.')
else:
    pat = re.compile(r'^rs_(.+)_\d{6}$')
    test_imgs = sorted(Path(f'{LOCAL}/images/test').glob('*.jpg'))
    sel = [str(p) for p in test_imgs if (m := pat.match(p.stem)) and m.group(1) in rear]
    list_file = f'{LOCAL}/test_rear.txt'
    Path(list_file).write_text('\n'.join(sel) + '\n')
    rear_yaml = dict(data_cfg, test=list_file)
    yaml.safe_dump(rear_yaml, open(f'{LOCAL}/data_rear.yaml', 'w'), sort_keys=False)
    print(f'{len(rear)} rear videos, {len(sel)} images')
    REAR = evaluate(f'{LOCAL}/data_rear.yaml', 'test_rear')
'''),
]

OUT.mkdir(parents=True, exist_ok=True)
for name, cells in (("01_train_detector.ipynb", train_cells), ("02_evaluate_detector.ipynb", eval_cells)):
    (OUT / name).write_text(json.dumps(nb(cells), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wrote", OUT / name)
