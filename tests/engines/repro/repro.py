"""The Python SDK in offline local evaluation, on the same environment document as repro.mjs: "segment" for every
line, as Flagsmith's API serves.

    pip install flagsmith && python repro.py
"""
import pathlib

from flagsmith import Flagsmith
from flagsmith.offline_handlers import LocalFileHandler

doc = pathlib.Path(__file__).with_name("in-operator.environment-document.json")
flagsmith = Flagsmith(offline_mode=True, offline_handler=LocalFileHandler(str(doc)))
for feature, level in [("banner_csv", 0), ("banner_json", 2), ("banner_json", "2"), ("banner_empty", "")]:
    print(feature, repr(level), "->", flagsmith.get_identity_flags("user_1", traits={"level": level}).get_feature_value(feature))
