# settings of the runs on the H200 server (30 December 2026)
R=$HOME/AASTHA
export RX_DIR=$(dirname "$(find $R/data/rxhandbd -name Train_Label.csv | head -1)") DHP_DIR=$R/data/dhp_kaggle MED_CSV=$R/data/bd_medicines/medicine.csv.gz COPIES=$R/code/sota_v8/copies.json
export FONT_DIR=$R/data/fonts CACHE_DIR=$R/data/cache HF_HOME=$R/checkpoints/hf USE_HUB_KERNELS=NO TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=2
PY=$R/.venv/bin/python; OUT=$R/results/gpu; mkdir -p $OUT $R/logs $FONT_DIR $CACHE_DIR
