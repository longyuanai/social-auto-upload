"""pytest 引导。

新克隆的仓库直接跑 pytest 会在 collect 阶段就失败：

    tests/test_sau_bilibili_cli.py:9: in <module>
        import sau_cli
    sau_cli.py:11: in <module>
        from conf import BASE_DIR
    E   ModuleNotFoundError: No module named 'conf'

因为 conf.py 在 .gitignore 里，需要先手动 `cp conf.example.py conf.py`。
这里自动完成这一步，让"克隆下来就能跑测试"成立。conf.py 本身被 git 忽略，
生成它不会污染工作区。
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).parent.resolve()

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_conf = ROOT / "conf.py"
if not _conf.exists():
    shutil.copyfile(ROOT / "conf.example.py", _conf)
    print(f"[conftest] 已从 conf.example.py 生成 {_conf}")
