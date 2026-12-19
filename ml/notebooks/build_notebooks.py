"""Generator for the Colab notebooks in this folder (01_train_detector, 02_evaluate_detector, 03_finetune_ocr).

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

# ------------------------------------------------------------------ 03
ocr_cells = [
    ("markdown", r'''
# 03 — OCR tanıma modeli ince ayarı (Colab, karar 75 ve 83)

PP-OCRv6 small tanıma modeli, edge'in okuduğu biçimdeki **satır görüntüleriyle** ince ayarlanır (karar 72: kırpma → 7.3 iyileştirmesi → sabit bantlar). Son deneme (`RUN = 'v2'`, karar 83): RodoSol motosiklet satırları + sentetik Türk plakaları (iki satırlı ve tek satırlı), 4 epoch. TR250 eğitimde kullanılmaz; model kararı yerelde karar 82 kuralıyla verilir.

**Colab'da GPU çalışma zamanı** ile çalıştırın.

Ön koşul (Drive, `MyDrive/kask_ihlal/datasets/`): `ocr_rec_v1.zip` ve `ocr_rec_v2_add.zip`. Önceden eğitilmiş ağırlık ilk çalıştırmada Drive'a indirilir.

Kullanım:
1. Ayarları değiştirmeyin: `TRIAL = False`, `RUN = 'v2'`.
2. **Tümünü çalıştır.** Oturum koparsa notebook'u yeniden açıp yine Tümünü çalıştırın: eğitim son biten epoch'tan devam eder, bittiyse atlanır.
3. Tahmin ve puanlama hücreleri temel model (`base`) ile ince ayarlı modeli aynı test satırlarında karşılaştırır. Sonuçlar `MyDrive/kask_ihlal/reports/ocr_*` altına yazılır.
'''),
    ("code", r'''
# --- Parameters ---
REPO_URL = 'https://github.com/Dogukan-klkn/kask-ihlal-tespit.git'
REPO_REF = 'main'                         # branch, tag or commit
CONFIG = 'ml/configs/finetune_ocr.yaml'
TRIAL = False                             # True: small subset, 1 epoch, end to end (done on 2026-12-18)
RUN = 'v2'                                # last fine-tune (decision 83); 'all' / 'no_car' are the earlier runs
RESUME = True                             # continue a dropped full run from its last finished epoch (new run: no effect)
'''),
    ("code", COMMON_SETUP),
    ("code", CLONE),
    ("code", r'''
# --- Paddle (GPU build of the edge version), PaddleOCR training code and inference package ---
import sys
PV, POV = cfg['paddle_version'], cfg['paddleocr_version']
!pip -q install paddlepaddle-gpu=={PV} -i {cfg['paddle_gpu_index']}
PADDLEOCR_DIR = '/content/PaddleOCR'
if not os.path.isdir(PADDLEOCR_DIR):
    subprocess.run(['git', 'clone', '--depth', '1', '--branch', cfg['paddleocr_ref'], cfg['paddleocr_repo'], PADDLEOCR_DIR], check=True)
!pip -q install -r {PADDLEOCR_DIR}/requirements.txt
!pip -q install paddleocr=={POV}
# Colab's PyTorch clashes with the NCCL library installed for Paddle (undefined symbol: ncclCommResume).
# Nothing here needs PyTorch (the local OCR environments do not have it), so it is removed for this session.
!pip -q uninstall -y torch torchvision torchaudio
# pip can leave an empty torch folder behind; modelscope then takes PyTorch as installed and fails.
import shutil, site
for d in site.getsitepackages():
    for name in ('torch', 'torchvision', 'torchaudio'):
        shutil.rmtree(os.path.join(d, name), ignore_errors=True)
# Check the prediction import now, not after the training.
chk = subprocess.run([sys.executable, '-c', 'from paddleocr import TextRecognition'], capture_output=True, text=True)
if chk.returncode != 0:
    raise RuntimeError(chk.stderr[-4000:])
print('paddleocr import ok')
import paddle
paddle.utils.run_check()
print('paddle', paddle.__version__, '| CUDA', paddle.device.is_compiled_with_cuda(), '| python', sys.version.split()[0])
'''),
    ("code", r'''
# --- Data: copy the zip to the local disk and unzip (small files are slow on Drive) ---
import json, shutil, zipfile, csv, time, random
from pathlib import Path

def require(path, what):
    if not os.path.exists(path):
        raise FileNotFoundError(f'{what} not found on Drive: {path}')
    return path

def unpack(rel, what):
    """Unzip a Drive package to the local disk (once) and return its folder."""
    src = require(f'{DRIVE}/{rel}', what)
    folder = f'/content/datasets/{Path(src).stem}'
    if not os.path.exists(f'{folder}/.unpacked'):
        os.makedirs('/content/datasets', exist_ok=True)
        local_zip = f'{folder}.zip'
        shutil.copy(src, local_zip)
        with zipfile.ZipFile(local_zip) as z:
            z.extractall('/content/datasets')
        os.remove(local_zip)
        Path(f'{folder}/.unpacked').touch()
    return folder

ADDON = cfg['runs'][RUN].get('addon', False)
ADD_DIR = unpack(cfg['addon_zip'], 'OCR add-on zip') if ADDON else None  # first: a missing upload shows at once
LOCAL = unpack(cfg['dataset_zip'], 'OCR dataset zip')

def run_shown(cmd, cwd=None):
    """Run a command and show its output in the cell (subprocess.run alone does not show it in Colab)."""
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
    for line in p.stdout:
        print(line, end='')
    return p.wait()

STATS = json.load(open(f'{ADD_DIR or LOCAL}/stats.json'))
print(json.dumps(STATS['counts'], indent=1))
'''),
    ("code", r'''
# --- Pretrained weights (once, kept on Drive) ---
PRE = f"{DRIVE}/{cfg['pretrained']}"
if not os.path.exists(PRE):
    os.makedirs(os.path.dirname(PRE), exist_ok=True)
    subprocess.run(['wget', '-q', '-O', PRE, cfg['pretrained_url']], check=True)
print(PRE, round(os.path.getsize(PRE) / 1e6), 'MB')
'''),
    ("code", r'''
# --- Training config: the official PP-OCRv6 small config with our data and fine-tune values ---
run = cfg['runs'][RUN]
tc = {**cfg['train'], **{k: run[k] for k in ('epochs', 'eval_every_steps') if k in run}}
LIST_DIR = ADD_DIR or LOCAL
DATA_ROOT = '/content/datasets' if ADDON else LOCAL   # add-on lists name the package folder in every path
RUN_NAME = run['name'] + ('_trial' if TRIAL else '')
RUN_DIR = f'{DRIVE}/runs/ocr/{RUN_NAME}'
os.makedirs(RUN_DIR, exist_ok=True)

def subset(src, dst, n, seed=0):
    rows = Path(src).read_text(encoding='utf-8').splitlines()
    rows = random.Random(seed).sample(rows, min(n, len(rows)))
    Path(dst).write_text('\n'.join(rows) + '\n', encoding='utf-8')
    return dst

train_list = f"{LIST_DIR}/{run['train_list']}"
val_list = f"{LIST_DIR}/{run.get('val_list', 'val.txt')}"
missing = [p for f in (train_list, val_list) for p in (x.split('\t')[0] for x in open(f, encoding='utf-8'))
           if not os.path.exists(f'{DATA_ROOT}/{p}')]
if missing:
    raise FileNotFoundError(f'{len(missing)} listed images are missing, e.g. {missing[0]}')
if TRIAL:
    train_list = subset(train_list, f'{LOCAL}/trial_train.txt', cfg['trial']['train_lines'])
    val_list = subset(val_list, f'{LOCAL}/trial_val.txt', cfg['trial']['val_lines'])
N_TRAIN = sum(1 for _ in open(train_list, encoding='utf-8'))
EPOCHS = 1 if TRIAL else tc['epochs']

oc = yaml.safe_load(open(f"{PADDLEOCR_DIR}/{cfg['base_config']}"))
g = oc['Global']
g.update(use_gpu=True, distributed=False, epoch_num=EPOCHS, save_model_dir=RUN_DIR, save_epoch_step=1000,  # latest + best only (360 MB each)
         print_batch_step=10 if TRIAL else 50, eval_batch_step=[0, tc['eval_every_steps']],
         pretrained_model=PRE[:-len('.pdparams')], checkpoints=None, use_visualdl=False,
         save_res_path=f'{RUN_DIR}/predicts.txt')
latest = f'{RUN_DIR}/latest.pdparams'
if RESUME and not TRIAL and os.path.exists(latest):
    g['checkpoints'] = latest[:-len('.pdparams')]
    print('resuming from', g['checkpoints'])
oc['Optimizer']['lr'].update(learning_rate=tc['learning_rate'], warmup_epoch=tc['warmup_epoch'])
tr = oc['Train']
tr['dataset']['data_dir'] = DATA_ROOT
tr['dataset']['label_file_list'] = [train_list]
tr['dataset']['transforms'] = [t for t in tr['dataset']['transforms'] if list(t)[0] not in tc['drop_transforms']]
tr['sampler']['first_bs'] = tc['batch_size']
tr['loader'].update(batch_size_per_card=tc['batch_size'], num_workers=tc['num_workers'])
ev = oc['Eval']
ev['dataset']['data_dir'] = DATA_ROOT
ev['dataset']['label_file_list'] = [val_list]
ev['loader']['num_workers'] = tc['num_workers']
CFG_PATH = f'{RUN_DIR}/config.yml'
yaml.safe_dump(oc, open(CFG_PATH, 'w'), sort_keys=False)
print('run:', RUN_DIR, '| train lines:', N_TRAIN, '| epochs:', EPOCHS)
'''),
    ("code", r'''
# --- Train (outputs straight to Drive). Time is measured for the trial estimate ---
# A finished training is not repeated when the notebook runs again (delete train_done.json to force it).
DONE = f'{RUN_DIR}/train_done.json'
done = json.load(open(DONE)) if os.path.exists(DONE) else {}
if done.get('train_lines') == N_TRAIN and done.get('epochs') == EPOCHS:
    TRAIN_S = done['seconds']
    print('training already finished, skipped')
else:
    t0 = time.time()
    code = run_shown([sys.executable, 'tools/train.py', '-c', CFG_PATH], cwd=PADDLEOCR_DIR)
    TRAIN_S = time.time() - t0
    if code != 0:
        raise RuntimeError(f'training failed (exit {code}); see the log above')
    json.dump({'train_lines': N_TRAIN, 'epochs': EPOCHS, 'seconds': TRAIN_S, 'resumed': bool(g['checkpoints'])}, open(DONE, 'w'))
if not TRIAL:  # the trial is shorter than one evaluation interval
    import re
    accs = re.findall(r'best metric, acc: ([0-9.]+)', open(f'{RUN_DIR}/train.log', encoding='utf-8', errors='replace').read())
    print('best validation line accuracy:', accs[-1] if accs else None)
    if not accs or float(accs[-1]) < tc['min_val_acc']:
        raise RuntimeError('validation accuracy is too low; do not use this model, send train.log to ML')
print(f'training: {TRAIN_S / 60:.1f} min for {N_TRAIN} lines x {EPOCHS} epoch(s)')
'''),
    ("code", r'''
# --- Export the best model for inference (the format the edge loads with model_dir) ---
best = f'{RUN_DIR}/best_accuracy'
if not os.path.exists(best + '.pdparams'):
    best = f'{RUN_DIR}/latest'
INFER_DIR = f'{RUN_DIR}/inference'
subprocess.run([sys.executable, 'tools/export_model.py', '-c', CFG_PATH, '-o',
                f'Global.pretrained_model={best}', f'Global.save_inference_dir={INFER_DIR}'],
               cwd=PADDLEOCR_DIR, check=True)
print(sorted(os.listdir(INFER_DIR)))
'''),
    ("code", r'''
# --- Predict every test line with the base and the fine-tuned model (same images, same GPU) ---
REPORTS = f'{DRIVE}/reports'
os.makedirs(REPORTS, exist_ok=True)
lines_csv = f'{LOCAL}/test_lines.csv'
test_rows = list(csv.DictReader(open(lines_csv, encoding='utf-8')))
if TRIAL:  # whole plates only, so every plate keeps both lines
    keep = set()
    for kind, n in cfg['trial']['test_plates'].items():
        ids = sorted({r['plate_id'] for r in test_rows if r['set'] == kind})[:n]
        keep |= {(kind, i) for i in ids}
    test_rows = [r for r in test_rows if (r['set'], r['plate_id']) in keep]
    lines_csv = f'{LOCAL}/trial_test_lines.csv'
    with open(lines_csv, 'w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(test_rows[0]))
        w.writeheader()
        w.writerows(test_rows)

def predict(tag, model_dir=None):
    out = f'{REPORTS}/preds_{RUN_NAME}_{tag}.jsonl'
    cmd = [sys.executable, f'{REPO_DIR}/ml/scripts/predict_ocr_lines.py', '--lines', lines_csv, '--root', LOCAL,
           '--model-name', cfg['model_name'], '--batch', str(cfg['predict_batch_size']), '--out', out]
    r = subprocess.run(cmd + (['--model-dir', model_dir] if model_dir else []), capture_output=True, text=True)
    print(f'{tag}:', r.stdout[-500:])
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-4000:])
    return out

PRED_BASE = predict('base')
PRED_FT = predict('ft', INFER_DIR)
'''),
    ("code", r'''
# --- Score per plate with the repo's edge code (line join, position correction) ---
for tag, pred in (('base', PRED_BASE), ('ft', PRED_FT)):
    print(f'===== {tag}')
    if run_shown([sys.executable, f'{REPO_DIR}/ml/evaluate/score_line_preds.py', '--lines', lines_csv,
                  '--preds', pred, '--out', f'{REPORTS}/ocr_{RUN_NAME}_{tag}']) != 0:
        raise RuntimeError(f'scoring failed for {tag}; see the log above')
'''),
    ("code", r'''
# --- Timing summary (send these numbers to ML) ---
full_lines = sum(1 for _ in open(f"{LIST_DIR}/{run['train_list']}", encoding='utf-8'))
timing = {'run': RUN_NAME, 'trial': TRIAL, 'gpu': subprocess.run(['nvidia-smi', '--query-gpu=name', '--format=csv,noheader'],
          capture_output=True, text=True).stdout.strip(), 'train_lines': N_TRAIN, 'epochs': EPOCHS,
          'train_minutes': round(TRAIN_S / 60, 2), 'seconds_per_1000_lines': round(TRAIN_S / (N_TRAIN * EPOCHS) * 1000, 2),
          'repo_commit': REPO_COMMIT}
if TRIAL:
    timing['estimate_full_minutes'] = round(TRAIN_S / N_TRAIN * full_lines * tc['epochs'] / 60)
    timing['estimate_note'] = (f"{full_lines} lines x {tc['epochs']} epochs; the trial includes start-up "
                               'but no evaluation, so this is a rough estimate')
json.dump(timing, open(f'{RUN_DIR}/timing.json', 'w'), indent=1)
print(json.dumps(timing, indent=1))
'''),
]

OUT.mkdir(parents=True, exist_ok=True)
for name, cells in (("01_train_detector.ipynb", train_cells), ("02_evaluate_detector.ipynb", eval_cells),
                    ("03_finetune_ocr.ipynb", ocr_cells)):
    (OUT / name).write_text(json.dumps(nb(cells), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("wrote", OUT / name)
