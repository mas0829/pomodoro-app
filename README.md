# FocusAgent（PyQt6 + DeepSeek 番茄钟与每日事项智能体）

基于 [SDD_PyQt_DeepSeek_番茄钟与事项智能体_spec.md](../SDD_PyQt_DeepSeek_番茄钟与事项智能体_spec.md) 升级改造的桌面端专注与智能体应用：在保留自绘番茄表盘、合成提示音、每日一句与系统托盘的基础上，引入 **SQLite WAL 持久化**、**DeepSeek 双档智能体**（`deepseek-chat` / `deepseek-reasoner`）与 **3 条零成本本地守门监测规则**。

## 核心能力

- **确定性本地核心（断网完全可用）**：
  - 番茄钟倒计时（专注 / 短休 / 长休）、暂停恢复与**中断原因归因**（走神 / 被打断 / 太难 / 疲劳 / 其他）
  - 每日事项看板：优先级、预计/已完成番茄数、父子任务拆解、顺延次数追踪（`postpone_count`）
  - SQLite WAL 本地持久化（`~/.workbuddy/focus_agent.db`），首次启动自动平滑迁移旧版 `~/.workbuddy/pomodoro-data.json`
- **DeepSeek 智能体助手（右侧可折叠面板）**：
  - 支持 7 个业务级工具：查询今日概览、近 N 天番茄统计、拖延任务检索、新建/拆解子任务、批量调整排期（≥2 条弹窗确认）、空闲时启动番茄钟、写入长期复盘记忆
  - 严格静态前缀结构最大化命中 DeepSeek 自动上下文缓存
  - 支持「深度思考（`deepseek-reasoner`）」与可折叠推理过程区
- **主动监测引擎（本地守门 + 按需唤醒）**：
  - `R1` 连续中断干预（120 分钟冷却）
  - `R2` 午后进度轻提醒（默认 `15:30`）
  - `R3` 晚间自动复盘（默认 `21:00`，周日自动切换 `deepseek-reasoner` 做周度复盘）
  - **免打扰铁律**：番茄钟 `RUNNING` 期间严禁弹窗打扰，待本轮结束后再推送

## 安装与运行

```sh
pip install -r requirements.txt
python main.py
```

### 配置 DeepSeek API Key（二选一，均不入库）
1. **环境变量**：设置 `DEEPSEEK_API_KEY="sk-..."` 后直接启动；
2. **界面设置**：点击主窗口右上角「设置 → DeepSeek 模型」填入 Key 并测试连通性（保存在独立本机文件 `~/.workbuddy/pomodoro-secrets.json`）。

## 运行单元测试

```sh
pytest tests -v
```
