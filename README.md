# 智能分诊系统

基于 LangGraph 实现的智能医疗分诊系统，结合大语言模型和向量数据库，为用户提供智能化的医疗咨询和分诊建议。

## 功能特性

- 🤖 **智能对话**：基于大语言模型的多轮对话能力
- 📚 **知识检索**：集成向量数据库，支持健康档案查询
- 🔧 **多模型支持**：支持 OpenAI、通义千问、OneAPI、Ollama 等多种模型
- 🌐 **Web 界面**：提供友好的 Web 用户界面
- 📊 **流式输出**：支持实时流式响应，提升用户体验
- 💾 **持久化存储**：基于 PostgreSQL 的状态持久化和记忆存储
- 🔒 **安全认证**：用户注册登录功能

## 技术栈

### 核心框架
- **LangGraph**：构建智能对话流程
- **LangChain**：大语言模型应用框架
- **FastAPI**：高性能 Web 框架
- **Gradio**：Web 用户界面

### 数据存储
- **ChromaDB**：向量数据库
- **PostgreSQL**：关系型数据库（状态持久化）

### 大模型支持
- OpenAI (GPT-4o)
- 阿里通义千问
- OneAPI
- Ollama (本地模型)

## 安装步骤

### 1. 克隆项目

```bash
git clone https://github.com/你的用户名/你的仓库名.git
cd 智能分诊系统
```

### 2. 创建虚拟环境

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# Linux/Mac
source venv/bin/activate
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

### 4. 配置环境变量

复制 `.env.example` 文件为 `.env` 并填入真实的配置值：

```bash
cp .env.example .env
```

编辑 `.env` 文件，填入你的 API 密钥和配置：

```env
# OpenAI 配置
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=your_openai_api_key_here

# 阿里通义千问配置
DASHSCOPE_API_KEY=your_dashscope_api_key_here

# OneAPI 配置
ONEAPI_BASE_URL=http://139.224.72.218:3000/v1
ONEAPI_API_KEY=your_oneapi_api_key_here

# Ollama 配置
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_API_KEY=ollama

# 数据库配置
DB_URI=postgresql://user:your_password@localhost:5432/postgres?sslmode=disable
```

### 5. 初始化向量数据库

```bash
python vectorSave.py
```

### 6. 启动数据库

确保 PostgreSQL 数据库已启动，并创建相应的数据库。

### 7. 启动服务

```bash
# 启动 Web 界面
python webUI.py

# 或启动 API 服务
python main.py
```

## 使用方法

### Web 界面

1. 访问 `http://localhost:7860`（Gradio 界面）
2. 注册新用户或登录
3. 开始与智能分诊系统对话

### API 接口

**聊天完成接口**

```bash
POST /v1/chat/completions
Content-Type: application/json

{
  "messages": [
    {
      "role": "user",
      "content": "我头痛，应该挂什么科？"
    }
  ],
  "stream": false,
  "userId": "user123",
  "conversationId": "conv456"
}
```

**流式响应**

将 `stream` 参数设置为 `true` 即可启用流式输出。

## 项目结构

```
智能分诊系统/
├── main.py                 # FastAPI 主服务
├── webUI.py                # Gradio Web 界面
├── ragAgent.py             # LangGraph 智能体逻辑
├── vectorSave.py           # 向量数据库初始化
├── requirements.txt        # 项目依赖
├── .env.example           # 环境变量示例
├── .gitignore             # Git 忽略文件
├── docker-compose.yml     # Docker 配置
├── prompts/               # 提示词模板
│   ├── prompt_template_agent.txt
│   ├── prompt_template_generate.txt
│   ├── prompt_template_grade.txt
│   └── prompt_template_rewrite.txt
├── utils/                 # 工具模块
│   ├── config.py          # 配置管理
│   ├── llms.py            # LLM 初始化
│   ├── tools_config.py    # 工具配置
│   ├── pdfSplitTest_Ch.py # PDF 处理（中文）
│   └── pdfSplitTest_En.py # PDF 处理（英文）
└── input/                 # 输入文件
    └── 健康档案.pdf
```

## 配置说明

### LLM 类型选择

在 `utils/config.py` 中修改 `LLM_TYPE`：

```python
# 可选值: "openai", "qwen", "oneapi", "ollama"
LLM_TYPE = "qwen"
```

### 数据库配置

- **ChromaDB**：向量数据库，存储健康档案的向量表示
- **PostgreSQL**：状态持久化，存储对话历史和用户记忆

### 日志配置

日志文件位置：`output/app.log`

日志级别和轮转配置可在 `utils/config.py` 中修改。

## 注意事项

1. **安全性**：请勿将 `.env` 文件提交到 Git 仓库
2. **API 密钥**：妥善保管各类 API 密钥，避免泄露
3. **数据库**：确保 PostgreSQL 数据库正常运行
4. **模型选择**：根据需求选择合适的 LLM 模型
5. **向量数据库**：首次运行需要初始化向量数据库

## 常见问题

### Q: 如何切换不同的 LLM 模型？

A: 修改 `utils/config.py` 中的 `LLM_TYPE` 参数，并确保 `.env` 文件中配置了相应的 API 密钥。

### Q: 向量数据库如何更新？

A: 重新运行 `python vectorSave.py` 即可更新向量数据库。

### Q: 如何启用 LangChain 跟踪？

A: 取消 `main.py` 中的 LangSmith 环境变量注释，并填入你的 API 密钥。

## 许可证

MIT License

## 贡献

欢迎提交 Issue 和 Pull Request！

## 联系方式

如有问题，请通过 GitHub Issues 联系。