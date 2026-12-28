"""Lets a newer scikit-learn read the models pickled on Kaggle, where one compiled module is recorded under its short name."""
import sys
try:
    import sklearn._loss._loss as _m
    sys.modules.setdefault("_loss", _m)
except ImportError:
    pass
