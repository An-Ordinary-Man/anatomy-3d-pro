# AI 3D 解剖助教 Worker 部署说明

该 Worker 为「人体图谱 PRO」提供安全的服务端大模型代理与每日限额控制，默认对接 **阿里云百炼（OpenAI 兼容接口）**，也可通过修改环境变量无缝切换硅基流动 / StepFun。

## 核心特点
- **API Key 永不进前端代码**：仅保存在 Cloudflare Worker Secret（`BAILIAN_API_KEY`）
- **三层限额**：单设备/IP 每日 `10` 次 + 全站每日 `200` 次熔断（按北京时间每日 0 点重置，KV 48h 自动过期）
- **超额引导**：提示用户如需教学或更多调用额度可发邮件至 `senki@dotmail.com`
- **FMA 结构 ID 约束**：仅返回白名单动作，前端严格校验 ID 有效性

## 部署步骤（约 3 分钟）

1. 创建 KV 命名空间并把返回的 `id` 填入 `wrangler.jsonc` 的 `QUOTA_KV.id`：
   ```sh
   cd worker/ai-tutor
   npx wrangler kv namespace create QUOTA_KV
   ```
2. 设置你的阿里云百炼 API Key（**不要写进任何文件**）：
   ```sh
   npx wrangler secret put BAILIAN_API_KEY
   ```
3. 部署 Worker：
   ```sh
   npx wrangler deploy
   ```
4. 将部署得到的地址（如 `https://anatomy-ai-tutor.<你的子域>.workers.dev/api/ai-tutor`）配置到前端构建环境变量：
   ```sh
   VITE_AI_TUTOR_ENDPOINT=https://anatomy-ai-tutor.<你的子域>.workers.dev/api/ai-tutor npm run build
   ```

## 后续切换其他模型平台
只需修改 `wrangler.jsonc` 中的 `AI_BASE_URL` 和 `AI_MODEL`，并用 `npx wrangler secret put BAILIAN_API_KEY` 更新对应 Key。
