# 解剖关联数据维护 · v1.3.0

入口为 app/organ-relations.ts。先按当前性别载入 atlas 与补充网格，再用源网格 ID 或概念 ID 建图。图按模型隔离。名称只用于展示和搜索。未实现关键词或距离兜底。

- app/relations/curated.json 存放每个主网格或补充网格的记录。类型为独立键，to 是精确网格 ID 数组，note 是补充文字，ref 对应资料范围。region 仅区分手足。female.json 用相同的键替换女性特有条目，避免指向男性专用网格。
- fma.json 包含 FMA 5.1.0 的部分直接 OWL 关系。来源和协议见 public/ATTRIBUTION.md。数据取自 uw-sig/FMA 的 fma.owl，SHA-256 为 beb3dc47979ad5434ef70fd02af4307f147f2023f7d8c2c57103b995191194c3。抽取本地图谱概念的 rdfs:subClassOf / owl:Restriction / owl:onProperty + owl:someValuesFrom，不推理父类。按目标 FMA ID 解析直接对应的网格，未映射对象可保留英文标签和编号。非同类的支配、血管目标不作为网格显示。已排除 FMA9531、FMA9457 的心房壁连续关系，以免误读为两心房相通。
- pairs.json 记录可联合查询的成对或多片概念。大集合优先展示自己的本体关系，不把子网格的供血套给上位概念。概念没有记录时可选择成员单独查看。成员关系来自 atlas.concepts[].elements。
- 地标 neighbors 对应同模型下可用网格 ID。不要填入名称或概念 ID。新增记录应标明侧别、关系方向、可用目标和来源，并在适用的两个模型核对。
- 资料代码 M 肌肉表、E 眼外肌、N 神经表、T 甲状腺、V 脏器与血管、O 腹外斜肌、A 腹壁、L 淋巴、J 局部解剖、H HRA、B 脑血供。详见 public/relations.html。代码仅标记整理来源范围，不能当作医学审核签名。
- 动脉、运动、感觉、自主神经等的反向记录由显式关系反转。可视化采用三条颜色通道，其他关系共用绿色，但标签与目标按类型独立。数字表示网格数量。缺少精确末梢模型时应注明主干或用空数组与文字，切勿写入附近结构。

## 核验

Node 22.13+ 执行 npm run check、npm run test:relations、node scripts/validate-atlas.mjs、node scripts/validate-atlas.mjs atlas-female.json、npm run build。改动 JSON 后须重建网页和三端离线资源。图谱几何数据的版本校验值在 scripts/validate-atlas.mjs 中，新增网格后应重新核对实际数量。

测试覆盖男女模型、概念与地标，检查悬空目标、目标类型、左右误联、改名、坐标和顺序变动、腹外斜肌及眼外肌等回归案例。验证程序行为不等于医学审校。组合概念和标志点不计入网格总数。
