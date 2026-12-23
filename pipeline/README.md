# Anatomy 3D Pro 数据构建管线 (`pipeline/`)

本目录包含用于生成和校对三维解剖模型、三语医学知识库及临床地标的 Python / Blender 离线构建脚本。所有路径统一由 [`paths.py`](./paths.py) 解析，无需在代码中修改本机绝对路径。

## 脚本一览

| 脚本 | 运行环境 | 作用说明 |
| :--- | :--- | :--- |
| `paths.py` | Python 3.8+（仅标准库） | 统一解析模型输出目录与外部原始素材路径 |
| `build_trilingual_kb.py` | Python 3.8+ | 构建中英拉（TA2）三语医学知识库 `medical-kb.json` |
| `build_female_kb.py` | Python + NumPy | 构建女性解剖中文本地化、知识库与女性地标 |
| `build_complete_female_atlas.py` | Python + NumPy | 组装无重叠全身女性模型（`atlas-female.json` / `female-native.bin(.gz)`） |
| `upgrade_pharynx_larynx.py` | Python + NumPy | 升级咽喉/耳鼻咽喉术语、知识卡与临床地标 |
| `build_landmarks_and_supplements.py` | Blender (`bpy`) + NumPy | 从 Z-Anatomy 提取基础补充网格 `supplemental-zanatomy.glb` 与地标 |
| `build_extra_zanatomy_pack.py` | Blender (`bpy`) + NumPy | 提取扩展补充网格 `supplemental-extra.glb` 并合并元数据 |
| `fix_bony_snapping.py` | Blender (`bpy`) + NumPy | 基于 `.j` 指针端点与真实网格顶点将骨性标志贴面校准 |
| `extra_supplements_data.py` | Python | 扩展补充结构与精选地标静态定义表 |
| `test_paths.py` | Python 3.8+（仅标准库） | 路径解析、跨布局兼容性、无残留硬编码与语法自检测试 |

## 目录布局约定

脚本会自动基于自身位置定位仓库根目录（`REPO_ROOT`），无需任何环境变量即可开箱兼容以下两种目录结构：

1. **标准克隆布局（推荐外部贡献者使用）**
   ```text
   anatomy-3d-pro/
   ├── public/models/         # 仓库内模型产物
   ├── pipeline/              # 本目录脚本
   └── assets/raw/            # 未入库的外部原始素材（可选放置在此）
       ├── human-atlas-en-atlas.json
       ├── female/
       │   ├── atlas-female-en.json
       │   └── chunks/
       └── z-anatomy/
           ├── TA2.csv
           └── extracted/Z-Anatomy/Startup.blend
   ```

2. **工作区平级布局（兼容仓库与原始素材分开存放）**
   ```text
   Workspace/
   ├── anatomy-3d-pro/        # 或 web/，内含 public/models/ 与 pipeline/
   └── assets/raw/            # 脚本会自动向上探测 ../assets/raw
   ```

## 环境变量覆盖

在自定义素材目录、多机器运行或通过 `blender --background --python` 调用时，可直接通过环境变量覆盖任意路径：

| 环境变量 | 含义 | 未设置时的默认回退 |
| :--- | :--- | :--- |
| `ANATOMY_REPO_ROOT` | 仓库根目录 | 自动取 `pipeline/` 的上级目录 |
| `ANATOMY_ROOT` | 外层工作区根目录（兼容 `<root>/public` 与 `<root>/web/public`） | 不启用 |
| `ANATOMY_PUBLIC_DIR` | `public/` 目录 | `<ANATOMY_ROOT>/(web/)public` 或 `<REPO_ROOT>/public` |
| `ANATOMY_MODELS_DIR` | 模型产物目录 `public/models/` | `<PUBLIC_DIR>/models` |
| `ANATOMY_RAW_DIR` | 原始素材目录 `assets/raw/` | 自动探测 `<REPO_ROOT>/assets/raw` → `<REPO_ROOT>/../assets/raw` |
| `ANATOMY_BLEND_PATH` | Z-Anatomy `Startup.blend` 路径 | `<RAW_DIR>/z-anatomy/extracted/Z-Anatomy/Startup.blend` |
| `ANATOMY_TA2_CSV` | `TA2.csv` 路径 | `<RAW_DIR>/z-anatomy/TA2.csv` |
| `ANATOMY_EN_ATLAS` | 英文 `human-atlas-en-atlas.json` 路径 | `<RAW_DIR>/human-atlas-en-atlas.json` |
| `ANATOMY_RAW_FEMALE_ATLAS` | 原始女性 `atlas-female-en.json` 路径 | `<RAW_DIR>/female/atlas-female-en.json` |
| `ANATOMY_RAW_FEMALE_CHUNKS` | 原始女性分片目录 | `<RAW_DIR>/female/chunks` |

### 运行示例

**Linux / macOS (Bash)：**
```sh
ANATOMY_RAW_DIR=/data/anatomy-raw python3 pipeline/build_trilingual_kb.py
ANATOMY_RAW_DIR=/data/anatomy-raw blender --background --python pipeline/fix_bony_snapping.py
```

**Windows (PowerShell)：**
```powershell
$env:ANATOMY_RAW_DIR = "D:\data\anatomy-raw"
python pipeline\build_trilingual_kb.py
```

## 路径自检测试

不依赖 Blender、NumPy 或原始素材文件，直接在仓库根目录运行：

```sh
python -B -m unittest discover -s pipeline -p "test_*.py" -v
```
