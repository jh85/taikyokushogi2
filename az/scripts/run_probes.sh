#!/bin/sh
# The probe runs of Phase 0 (design, section 8, step 5): size S, equal training time each, one after
# the other on one GPU. Results: az/data/runs/NAME/result.json; table: az/scripts/summarize_probes.py.
# Usage: az/scripts/run_probes.sh [MINUTES] [RUN ...]      (default: 20 minutes, all runs)
set -eu
cd "$(dirname "$0")/../.."
export CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0
MIN=${1:-20}
[ $# -gt 0 ] && shift
RUNS=${*:-"R H_offset H_embed H_none T R_noplanes R_nophi H_noplanes H_nophi"}
PY=.venv/bin/python
for run in $RUNS; do
  case $run in
    R)          opts="--trunk R" ;;
    H_offset)   opts="--trunk H --attn-pos offset" ;;
    H_embed)    opts="--trunk H --attn-pos embed" ;;
    H_none)     opts="--trunk H --attn-pos none" ;;
    T)          opts="--trunk T --t-layers 6" ;;
    R_noplanes) opts="--trunk R --no-planes" ;;
    R_nophi)    opts="--trunk R --no-phi" ;;
    H_noplanes) opts="--trunk H --attn-pos offset --no-planes" ;;
    H_nophi)    opts="--trunk H --attn-pos offset --no-phi" ;;
    *) echo "unknown run $run"; exit 2 ;;
  esac
  echo "=== $run ($MIN minutes) ==="
  $PY az/python/train_probe.py --name $run $opts --minutes $MIN --eval-every 5 2>&1 | grep -v "^step" || true
done
