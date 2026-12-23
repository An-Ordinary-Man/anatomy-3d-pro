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

## 兼容 v1.3.1 的构建顺序

构建脚本会写入模型目录。建议先把现有的 `public/models` 复制到临时目录，将 `ANATOMY_MODELS_DIR` 指向副本，保留原有补充包和几何分片。只检查路径或关联时无需重新导出几何。

1. 用 `build_trilingual_kb.py` 更新男性三语知识库。
2. 如需重导 Z-Anatomy，依次运行 `build_landmarks_and_supplements.py`、`fix_bony_snapping.py` 和 `build_extra_zanatomy_pack.py`。这些脚本需要 Blender 的 Python 环境。基础导出会保留其他包的记录，不能凭空生成缺失的扩展包。
3. 用 `build_complete_female_atlas.py` 生成完整女性模型。它直接复用共享地标和补充网格，并替换盆腔专属地标。**不要在这一步之后运行 `build_female_kb.py`**，后者只生成独立的 HuBMAP 参考模型，会覆盖同名的完整女性文件。需要单独参考版时请使用另一份目录副本。
4. 最后运行 `upgrade_pharynx_larynx.py` 更新男女耳鼻咽喉卡片和地标。发布前用下方测试及仓库根目录的 `npm run test:relations` 核对待发布数据。

两个女性脚本优先读取 `ANATOMY_RAW_FEMALE_CHUNKS` 下的原始分片，同一目录优先使用未压缩的 `.bin`，其次是 `.bin.gz`，找不到再检查旧版模型输出目录。完整模型脚本仍保留自动下载缺失分片的行为。若原始清单声明了字节数，读取后会核对解压长度。

### 维护独立记录

- 运行时供血和支配关系由 [app/relations](../app/relations/) 管理，详见 [RELATIONS.md](../RELATIONS.md)。本目录不再用名称推断关联或生成旧的 `links`。
- `clinical_cards.json` 按性别和概念 ID 绑定临床文字。只在概念确实共享说明时共用一条卡片。术语和补充模型的本地校正分别保存在 `term_overrides.json` 与 `supplement_overrides.json`。
- `landmark_neighbors.json` 按性别和地标 ID 记录精确网格 ID。只输出当前模型实际存在的目标，缺少某个包时不会改用同名结构。`female_pelvic_landmarks.json` 保存完整女性模型的专属地标描述，位置由构建脚本计算。

## 路径和关联测试

在仓库根目录运行以下命令。测试使用仓库自带的模型元数据，无需 Blender 或外部原始素材。未安装 NumPy 时，真实顶点读取测试会跳过。

```sh
python -B -m unittest discover -s pipeline -p "test_*.py" -v
```
