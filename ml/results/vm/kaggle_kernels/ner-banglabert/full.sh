
export AASTHA_MODE=full AASTHA_WORK=/home/suza/AASTHA/checkpoints/ner_banglabert_full AASTHA_DATA=/home/suza/AASTHA/data/external AASTHA_BERT=/home/suza/AASTHA/checkpoints/hf/banglabert HF_HUB_OFFLINE=1 AASTHA_BS=16
export AASTHA_BLUGE_NAMES='["O","B-PER","I-PER","B-ORG","I-ORG","B-LOC","I-LOC","B-OBJ","I-OBJ"]'
.venv/bin/python kaggle_kernels/ner-banglabert/run.py > logs/ner_banglabert_full.log 2>&1
