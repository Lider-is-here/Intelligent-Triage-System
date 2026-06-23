# 导入 Gradio 库，用于构建交互式前端界面
import gradio as gr
import requests
import json
import logging
import re
import uuid
from datetime import datetime

# ---------------------- 日志配置 ----------------------
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
# 创建一个名为当前模块的日志记录器
logger = logging.getLogger(__name__)

# 定义后端服务接口的 URL 地址
url = "http://localhost:8012/v1/chat/completions"
# 定义 HTTP 请求头，指定内容类型为 JSON
headers = {"Content-Type": "application/json"}

# 是否流式输出
stream_flag = True  # 流式输出

# 初始化一个空字典，用于模拟用户数据库
users_db = {}
# 初始化一个空字典，用于存储用户名与用户 ID 的映射
user_id_map = {}

# 定义生成唯一用户 ID 的函数
def generate_unique_user_id(username):
    # 如果用户名不在映射表中，则生成一个新的 UUID
    if username not in user_id_map:
        user_id = str(uuid.uuid4())
        # 确保生成的 ID 未被使用，若重复则重新生成
        while user_id in user_id_map.values():
            user_id = str(uuid.uuid4())
        # 将用户名和生成的 ID 存入映射表
        user_id_map[username] = user_id
    # 返回该用户对应的唯一 ID
    return user_id_map[username]

# 定义生成唯一会话 ID 的函数
def generate_unique_conversation_id(username):
    # 返回由用户名和 UUID 拼接而成的会话 ID
    return f"{username}_{uuid.uuid4()}"

# 定义发送消息的函数，处理用户输入并获取后端回复
def _to_list_format(history):
    """将 Gradio 新版字典格式转为内部列表格式"""
    if not history:
        return []
    if history and isinstance(history[0], dict):
        return [[msg.get("role", ""), msg.get("content", "")] for msg in history]
    return history


def _to_dict_format(history):
    """将内部列表格式转为 Gradio 新版字典格式"""
    if not history:
        return []
    if history and isinstance(history[0], list):
        return [{"role": msg[0], "content": msg[1]} for msg in history]
    return history


def send_message(user_message, history, user_id, conversation_id, username):
    # 统一转换为内部列表格式处理
    history = _to_list_format(history)

    # 构造发送给后端的数据，包含用户消息、用户 ID 和会话 ID
    data = {
        "messages": [{"role": "user", "content": user_message}],
        "stream": stream_flag,
        "userId": user_id,
        "conversationId": conversation_id
    }

    # 更新聊天历史，添加用户消息和临时占位回复
    history = history + [["user", user_message], ["assistant", "正在生成回复..."]]
    # 第一次 yield，返回当前的聊天历史和标题（标题暂不更新）
    yield _to_dict_format(history), _to_dict_format(history), None

    # 如果是首次消息，设置会话标题为用户消息的前 20 个字符或完整消息
    if username and conversation_id:
        if not users_db[username]["conversations"][conversation_id].get("title_set", False):
            new_title = user_message[:20] if len(user_message) > 20 else user_message
            users_db[username]["conversations"][conversation_id]["title"] = new_title
            users_db[username]["conversations"][conversation_id]["title_set"] = True

    # 定义格式化回复内容的函数
    def format_response(full_text):
        # 将 <think> 标签替换为加粗的“思考过程”标题
        formatted_text = re.sub(r'<think>', '**思考过程**：\n', full_text)
        # 将 </think> 标签替换为加粗的“最终回复”标题
        formatted_text = re.sub(r'</think>', '\n\n**最终回复**：\n', full_text)
        # 返回去除前后空白的格式化文本
        return formatted_text.strip()

    # 流式输出
    if stream_flag:
        assistant_response = ""
        try:
            with requests.post(url, headers=headers, data=json.dumps(data), stream=True) as response:
                for line in response.iter_lines():
                    if line:
                        json_str = line.decode('utf-8').strip("data: ")
                        if not json_str:
                            logger.info(f"收到空字符串，跳过...")
                            continue
                        # logger.info(f"接收数据json_str:{json_str}")
                        if json_str.startswith('{') and json_str.endswith('}'):
                            try:
                                response_data = json.loads(json_str)
                                if 'choices' not in response_data or not response_data['choices']:
                                    logger.warning(f"响应缺少choices字段: {json_str[:200]}")
                                    continue
                                if 'delta' in response_data['choices'][0]:
                                    content = response_data['choices'][0]['delta'].get('content', '')
                                    # 实时格式化响应
                                    formatted_content = format_response(content)
                                    logger.info(f"接收数据:{formatted_content}")
                                    assistant_response += formatted_content
                                    updated_history = history[:-1] + [["assistant", assistant_response]]
                                    yield _to_dict_format(updated_history), _to_dict_format(updated_history), None
                                if response_data.get('choices', [{}])[0].get('finish_reason') == "stop":
                                    logger.info(f"接收JSON数据结束")
                                    break
                            except json.JSONDecodeError as e:
                                logger.error(f"JSON解析错误: {e}")
                                yield _to_dict_format(history[:-1] + [["assistant", "解析响应时出错，请稍后再试。"]]), None, None
                                break
                        else:
                            logger.info(f"无效JSON格式: {json_str}")
                    else:
                        logger.info(f"收到空行")
                else:
                    logger.info("流式响应结束但未明确结束")
                    yield _to_dict_format(history[:-1] + [["assistant", "未收到完整响应。"]]), None, None
        except requests.RequestException as e:
            logger.error(f"请求失败: {e}")
            yield _to_dict_format(history[:-1] + [["assistant", "请求失败，请稍后再试。"]]), None, None

    # 非流式输出
    else:
        # 向后端发送 POST 请求并获取响应
        response = requests.post(url, headers=headers, data=json.dumps(data))
        # 将响应解析为 JSON 格式
        response_json = response.json()
        # 提取助手的回复内容
        assistant_content = response_json['choices'][0]['message']['content']
        # 对助手回复进行格式化
        formatted_content = format_response(assistant_content)
        # 更新聊天历史，替换临时占位回复为格式化后的内容
        updated_history = history[:-1] + [["assistant", formatted_content]]
        # 第二次 yield，返回更新后的聊天历史和标题（标题仍不更新）
        yield _to_dict_format(updated_history), _to_dict_format(updated_history), None

# 定义注册用户的函数
def register(username, password):
    # 如果用户名已存在，返回错误提示
    if username in users_db:
        return "用户名已存在！"
    # 生成唯一用户 ID
    user_id = generate_unique_user_id(username)
    # 在用户数据库中添加新用户信息
    users_db[username] = {"password": password, "user_id": user_id, "conversations": {}}
    # 返回注册成功的提示
    return "注册成功！请关闭弹窗并登录。"

# 定义用户登录的函数
def login(username, password):
    # 检查用户名是否存在且密码匹配
    if username in users_db and users_db[username]["password"] == password:
        # 获取用户 ID
        user_id = users_db[username]["user_id"]
        # 生成新的会话 ID
        conversation_id = generate_unique_conversation_id(username)
        # 获取当前时间作为会话创建时间
        create_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # 在用户数据库中添加新会话记录
        users_db[username]["conversations"][conversation_id] = {
            "history": [],
            "title": "创建新的聊天",
            "create_time": create_time,
            "title_set": False
        }
        # 返回登录成功的结果及相关信息
        return True, username, user_id, conversation_id, "登录成功！"
    # 如果登录失败，返回错误提示
    return False, None, None, None, "用户名或密码错误！"

# 定义创建新会话的函数
def new_conversation(username):
    # 如果用户未登录，返回提示
    if username not in users_db:
        return "请先登录！", None
    # 生成新的会话 ID
    conversation_id = generate_unique_conversation_id(username)
    # 获取当前时间作为会话创建时间
    create_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # 在用户数据库中添加新会话记录
    users_db[username]["conversations"][conversation_id] = {
        "history": [],
        "title": "创建新的聊天",
        "create_time": create_time,
        "title_set": False
    }
    # 返回成功提示和新会话 ID
    return "新会话创建成功！", conversation_id

# 定义获取会话列表的函数
def get_conversation_list(username):
    # 如果用户未登录或无会话记录，返回默认选项
    if username not in users_db or not users_db[username]["conversations"]:
        return ["请选择历史会话"]
    # 初始化会话列表
    conv_list = []
    # 遍历用户的所有会话
    for conv_id, details in users_db[username]["conversations"].items():
        # 获取会话标题，默认为“未命名会话”
        title = details.get("title", "未命名会话")
        # 获取会话创建时间
        create_time = details.get("create_time", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        # 将标题和时间拼接后添加到列表
        conv_list.append(f"{title} - {create_time}")
    # 返回包含默认选项的会话列表
    return ["请选择历史会话"] + conv_list

# 定义从选项中提取会话 ID 的函数
def extract_conversation_id(selected_option, username):
    # 如果选择的是默认选项或用户未登录，返回 None
    if selected_option == "请选择历史会话" or not username in users_db:
        return None
    # 遍历用户的所有会话
    for conv_id, details in users_db[username]["conversations"].items():
        # 获取会话标题和创建时间
        title = details.get("title", "未命名会话")
        create_time = details.get("create_time", "")
        # 如果选项匹配，则返回对应的会话 ID
        if f"{title} - {create_time}" == selected_option:
            return conv_id
    # 如果未找到匹配项，返回 None
    return None

# 定义加载会话历史的函数
def load_conversation(username, selected_option):
    # 如果选择的是默认选项或用户未登录，返回空历史
    if selected_option == "请选择历史会话" or not username in users_db:
        return []
    # 从选项中提取会话 ID
    conversation_id = extract_conversation_id(selected_option, username)
    # 如果会话 ID 存在，返回对应的聊天历史
    if conversation_id in users_db[username]["conversations"]:
        return _to_dict_format(users_db[username]["conversations"][conversation_id]["history"])
    # 否则返回空历史
    return []

# 使用 Gradio Blocks 创建前端界面
with gr.Blocks(title="智能分诊助手", css="""
    /* 全局样式 */
    gradio-app {
        font-family: -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        min-height: 100vh;
    }

    /* 精准隐藏 Chatbot 的清空对话按钮（最安全 - 只有这个按钮有"清空对话"的 aria-label）
       "清空对话" 是这个按钮独一无二的 aria-label，登录页面按钮不可能有这个标识 */
    [aria-label="清空对话"],
    [aria-label*="清空对话"],
    [aria-label*="清空"],
    [aria-label*="clear"],
    [aria-label*="Clear"],
    [aria-label*="delete"],
    [aria-label*="Delete"] {
        display: none !important;
        visibility: hidden !important;
    }

    /* 同时通过 title 属性隐藏（有些浏览器用 title） */
    [title*="清空对话"],
    [title*="清空"],
    [title*="clear"],
    [title*="Clear"],
    [title*="delete"],
    [title*="Delete"] {
        display: none !important;
        visibility: hidden !important;
    }

    /* 也通过 class 中的关键词兜底（padded 是 F12 看到的独有 class） */
    button.padded[aria-label],
    [class*="padded"][aria-label*="清空"],
    [class*="padded"][aria-label*="clear"],
    [class*="padded"][aria-label*="delete"] {
        display: none !important;
        visibility: hidden !important;
    }

    /* 登录页面容器 - 整体卡片 */
    .login-container {
        max-width: 380px;
        margin: 8vh auto;
        background: rgba(255, 255, 255, 0.98);
        backdrop-filter: blur(20px);
        border-radius: 24px;
        padding: 28px 32px;
        box-shadow: 0 20px 60px rgba(102, 126, 234, 0.25), 0 0 0 1px rgba(255, 255, 255, 0.5);
    }

    .login-container > div {
        background: transparent !important;
        border-radius: 0 !important;
        padding: 0 !important;
        box-shadow: none !important;
    }

    /* 登录页 Logo 图标 */
    .login-logo {
        width: 60px;
        height: 60px;
        margin: 0 auto 14px;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 16px;
        display: flex;
        align-items: center;
        justify-content: center;
        box-shadow: 0 8px 24px rgba(1024, 126, 234, 0.4);
    }

    /* 登录页标题 */
    .login-title {
        text-align: center;
        margin-bottom: 20px;
    }

    .login-title h2 {
        text-align: center !important;
        color: #1a1a2e !important;
        font-size: 24px !important;
        font-weight: 700 !important;
        margin: 0 0 4px 0 !important;
        letter-spacing: -0.5px;
    }

    .login-title p {
        text-align: center !important;
        color: #64748b !important;
        font-size: 13px !important;
        margin: 4px 0 0 0 !important;
    }

    /* 输入框样式 */
    .login-container textarea,
    .login-container input[type="text"],
    .login-container input[type="password"] {
        border: 1.5px solid #e2e8f0 !important;
        border-radius: 10px !important;
        padding: 10px 14px !important;
        font-size: 14px !important;
        transition: all 0.2s ease !important;
        background: #f8fafc !important;
        height: 40px !important;
    }

    .login-container textarea:focus,
    .login-container input[type="text"]:focus,
    .login-container input[type="password"]:focus {
        border-color: #667eea !important;
        box-shadow: 0 0 0 3px rgba(1024, 126, 234, 0.12) !important;
        outline: none !important;
    }

    /* 输入框标签样式 */
    .login-container label {
        font-size: 13px !important;
        font-weight: 500 !important;
        color: #475569 !important;
        margin-bottom: 6px !important;
    }
    /* 按钮通用样式 */
    .login-container button,
    .header-btn {
        border-radius: 10px !important;
        padding: 10px 20px !important;
        font-size: 14px !important;
        font-weight: 600 !important;
        transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
        border: none !important;
        height: 42px !important;
    }

    /* 主按钮样式 */
    .login-container button.primary,
    button.primary {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%) !important;
        color: white !important;
        box-shadow: 0 4px 14px rgba(1024, 126, 234, 0.4) !important;
    }

    .login-container button.primary:hover,
    button.primary:hover {
        transform: translateY(-1px) !important;
        box-shadow: 0 6px 20px rgba(1024, 126, 234, 0.5) !important;
    }

    /* 次要按钮样式 */
    .login-container button.secondary,
    button.secondary,
    .header-btn {
        background: white !important;
        color: #667eea !important;
        border: 1.5px solid #e2e8f0 !important;
    }

    .login-container button.secondary:hover,
    button.secondary:hover,
    .header-btn:hover {
        border-color: #667eea !important;
        background: #f8fafc !important;
        transform: translateY(-1px) !important;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06) !important;
    }
    /* 聊天页面主容器 */
    .chat-page {
        max-width: 900px;
        margin: 0 auto;
        padding: 24px;
    }

    /* 头部区域 */
    .header {
        display: flex !important;
        justify-content: space-between !important;
        align-items: center !important;
        padding: 20px 28px !important;
        background: rgba(255, 255, 255, 0.95) !important;
        backdrop-filter: blur(20px) !important;
        border-radius: 20px !important;
        box-shadow: 0 8px 32px rgba(0, 0, 0, 0.1), 0 0 0 1px rgba(255, 255, 255, 0.2) !important;
        margin-bottom: 20px !important;
    }

    .header h3 {
        color: #1a1a2e !important;
        font-size: 22px !important;
        font-weight: 700 !important;
        margin: 0 !important;
        background: linear-gradient(135deg, #667eea, #764ba2) !important;
        -webkit-background-clip: text !important;
        -webkit-text-fill-color: transparent !important;
        background-clip: text !important;
    }

    /* 头部按钮组 */
    .header-btn {
        margin-left: 10px !important;
        padding: 10px 18px !important;
        font-size: 13px !important;
        border-radius: 10px !important;
        white-space: nowrap !important;
    }

    /* 聊天区域 */
    .chat-area {
        padding: 28px !important;
        height: 78vh !important;
        background: rgba(255, 255, 255, 0.95) !important;
        backdrop-filter: blur(20px) !important;
        border-radius: 20px !important;
        box-shadow: 0 8px 32px rgba(0, 0, 0, 0.1), 0 0 0 1px rgba(255, 255, 255, 0.2) !important;
        overflow: hidden;
    }

    /* 会话标题 */
    #title-display {
        text-align: center !important;
        color: #1a1a2e !important;
        font-size: 20px !important;
        font-weight: 700 !important;
        margin-bottom: 20px !important;
        padding-bottom: 16px !important;
        border-bottom: 2px solid #f0f0f0 !important;
    }

    /* 聊天框样式 */
    .chatbot-wrapper {
        border-radius: 16px !important;
        overflow: hidden !important;
        border: 2px solid #f0f0f0 !important;
    }

    .chatbot-message {
        padding: 14px 18px !important;
        border-radius: 12px !important;
        margin: 6px 0 !important;
    }

    /* 用户消息气泡 */
    .message.user {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%) !important;
        color: white !important;
        border-radius: 18px 18px 4px 18px !important;
        padding: 14px 20px !important;
        box-shadow: 0 4px 15px rgba(1024, 126, 234, 0.3) !important;
        position: relative !important;
    }

    /* 助手消息气泡 */
    .message.assistant {
        background: #f8fafc !important;
        color: #334155 !important;
        border-radius: 18px 18px 18px 4px !important;
        padding: 14px 20px !important;
        border: 1px solid #e8ecf1 !important;
    }

    /* 输入区域 */
    .chat-area .row {
        margin-top: 20px !important;
        padding-top: 20px !important;
        border-top: 2px solid #f0f0f0 !important;
    }

    .chat-area input[type="text"] {
        border: 2px solid #e8ecf1 !important;
        border-radius: 14px !important;
        padding: 14px 20px !important;
        font-size: 15px !important;
        background: #f8fafc !important;
        transition: all 0.3s ease !important;
    }

    .chat-area input[type="text"]:focus {
        border-color: #667eea !important;
        box-shadow: 0 0 0 4px rgba(102, 126, 234, 0.1) !important;
        outline: none !important;
    }

    .chat-area button:last-child {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%) !important;
        color: white !important;
        border: none !important;
        border-radius: 14px !important;
        padding: 14px 28px !important;
        font-size: 15px !important;
        font-weight: 600 !important;
        box-shadow: 0 4px 15px rgba(102, 126, 234, 0.4) !important;
        transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1) !important;
    }

    .chat-area button:last-child:hover {
        transform: translateY(-2px) !important;
        box-shadow: 0 8px 25px rgba(102, 126, 234, 0.5) !important;
    }

    /* 弹窗/模态框样式 */
    .modal {
        position: fixed !important;
        top: 50% !important;
        left: 50% !important;
        transform: translate(-50%, -50%) !important;
        background: rgba(255, 255, 255, 0.98) !important;
        backdrop-filter: blur(20px) !important;
        padding: 36px !important;
        max-width: 440px !important;
        width: 90% !important;
        box-shadow: 0 25px 80px rgba(0, 0, 0, 0.35), 0 0 0 1px rgba(255, 255, 255, 0.2) !important;
        border-radius: 24px !important;
        z-index: 1000 !important;
        border: none !important;
    }

    .modal h3 {
        color: #1a1a2e !important;
        font-size: 22px !important;
        font-weight: 700 !important;
        margin-bottom: 24px !important;
        text-align: center !important;
    }

    .modal input[type="text"],
    .modal input[type="password"],
    .modal select {
        border: 2px solid #e8ecf1 !important;
        border-radius: 12px !important;
        padding: 12px 16px !important;
        margin-bottom: 16px !important;
        background: #f8fafc !important;
        transition: all 0.3s ease !important;
    }

    .modal input[type="text"]:focus,
    .modal input[type="password"]:focus,
    .modal select:focus {
        border-color: #667eea !important;
        box-shadow: 0 0 0 4px rgba(102, 126, 234, 0.1) !important;
        outline: none !important;
    }

    .modal button {
        width: 100% !important;
        margin-bottom: 10px !important;
    }

    /* 结果输出框 */
    .login-container output,
    .modal output {
        background: #f0fdf4 !important;
        border: 2px solid #bbf7d0 !important;
        border-radius: 10px !important;
        padding: 12px 16px !important;
        color: #166534 !important;
        font-weight: 500 !important;
        margin-top: 12px !important;
    }

    /* 下拉选择框 */
    .modal select {
        appearance: none !important;
        background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath fill='%23667eea' d='M6 9L1 4h10z'/%3E%3C/svg%3E") !important;
        background-repeat: no-repeat !important;
        background-position: right 12px center !important;
        padding-right: 36px !important;
    }

    /* 动画效果 */
    @keyframes fadeIn {
        from { opacity: 0; transform: translateY(10px); }
        to { opacity: 1; transform: translateY(0); }
    }

    .login-container > div,
    .chat-area,
    .header,
    .modal {
        animation: fadeIn 0.5s ease-out !important;
    }

    /* 滚动条美化 */
    ::-webkit-scrollbar {
        width: 8px;
    }

    ::-webkit-scrollbar-track {
        background: #f1f1f1;
        border-radius: 10px;
    }

    ::-webkit-scrollbar-thumb {
        background: linear-gradient(135deg, #667eea, #764ba2);
        border-radius: 10px;
    }

    ::-webkit-scrollbar-thumb:hover {
        background: #5568d3;
    }

    /* 响应式调整 */
    @media (max-width: 768px) {
        .header {
            flex-direction: column !important;
            gap: 16px !important;
            padding: 16px !important;
        }

        .header-btn {
            font-size: 12px !important;
            padding: 8px 14px !important;
        }

        .chat-area {
            height: 70vh !important;
            padding: 16px !important;
        }

        .modal {
            padding: 24px !important;
            margin: 20px !important;
        }
    }
""", head="""
<script>
// 精准版：只隐藏 aria-label 含"清空对话"等操作关键词的按钮
// 安全：登录页面按钮不会有"清空对话"这样的 aria-label
(function() {
    // 只有操作按钮才会有的 aria-label 关键词
    const actionKeywords = ['清空对话', '清空', 'clear', 'Clear', 'delete', 'Delete', 'copy', 'Copy', '复制', 'share', '分享', 'like', 'dislike'];

    function hideActionButtons() {
        // 整页搜索带 aria-label 的按钮（安全：只有操作按钮才有"清空对话"等词）
        document.querySelectorAll('[aria-label]').forEach(function(el) {
            const label = el.getAttribute('aria-label') || '';
            if (actionKeywords.some(k => label.includes(k))) {
                el.style.display = 'none';
                el.style.visibility = 'hidden';
            }
        });

        // 整页搜索带 title 的按钮
        document.querySelectorAll('[title]').forEach(function(el) {
            const title = el.getAttribute('title') || '';
            if (actionKeywords.some(k => title.includes(k))) {
                el.style.display = 'none';
                el.style.visibility = 'hidden';
            }
        });

        // 精准：F12 看到的 class "icon-button" + 带 aria-label 的按钮
        document.querySelectorAll('button.icon-button, button.padded, [class*="padded"]').forEach(function(el) {
            const label = el.getAttribute('aria-label') || '';
            const title = el.getAttribute('title') || '';
            if (actionKeywords.some(k => label.includes(k) || title.includes(k))) {
                el.style.display = 'none';
                el.style.visibility = 'hidden';
            }
        });

        // 最终兜底：直接找 aria-label="清空对话" 的元素（F12 精准看到的）
        document.querySelectorAll('[aria-label="清空对话"]').forEach(function(el) {
            el.style.display = 'none';
            el.style.visibility = 'hidden';
        });
    }

    // 页面加载后多次扫描
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function() {
            setTimeout(hideActionButtons, 200);
            setTimeout(hideActionButtons, 800);
            setTimeout(hideActionButtons, 2000);
            setTimeout(hideActionButtons, 5000);
        });
    } else {
        setTimeout(hideActionButtons, 200);
        setTimeout(hideActionButtons, 800);
        setTimeout(hideActionButtons, 2000);
        setTimeout(hideActionButtons, 5000);
    }
})();
</script>
""") as demo:
    # 定义状态变量，用于追踪登录状态
    logged_in = gr.State(False)
    # 定义状态变量，用于存储当前用户名
    current_user = gr.State(None)
    # 定义状态变量，用于存储当前用户 ID
    current_user_id = gr.State(None)
    # 定义状态变量，用于存储当前会话 ID
    current_conversation = gr.State(None)
    # 定义状态变量，用于存储聊天历史
    chatbot_history = gr.State([])
    # 定义状态变量，用于存储会话标题
    conversation_title = gr.State("创建新的聊天")

    # 定义登录页面布局，初始可见
    with gr.Column(visible=True, elem_classes="login-container") as login_page:
        # 显示标题和图标
        gr.HTML("""
        <div class="login-logo">
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z" fill="white"/>
            </svg>
        </div>
        <div class="login-title">
            <h2 style="margin: 0;">智能分诊助手</h2>
            <p>基于 LangGraph 的智能医疗分诊系统</p>
        </div>
        """)
        # 定义用户名输入框
        login_username = gr.Textbox(label="用户名", placeholder="请输入用户名")
        # 定义密码输入框，隐藏输入内容
        login_password = gr.Textbox(label="密码", placeholder="请输入密码", type="password")
        # 创建一行布局放置登录和注册按钮
        with gr.Row():
            # 定义登录按钮
            login_button = gr.Button("登录", variant="primary")
            # 定义注册按钮
            register_button = gr.Button("注册", variant="secondary")
        # 定义登录结果输出框，不可编辑
        login_output = gr.Textbox(label="结果", interactive=False)

    # 定义聊天页面布局，初始不可见
    with gr.Column(visible=False) as chat_page:
        # 定义头部布局，包含欢迎文本和按钮
        with gr.Row(elem_classes="header"):
            # 显示欢迎文本，初始值为空
            welcome_text = gr.HTML("<div style='display: flex; align-items: center;'><div style='width: 36px; height: 36px; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); border-radius: 10px; display: flex; align-items: center; justify-content: center; margin-right: 12px;'><svg width='20' height='20' viewBox='0 0 24 24' fill='none' xmlns='http://www.w3.org/2000/svg'><path d='M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z' fill='white'/></svg></div><h3 style='margin: 0;'>欢迎使用</h3></div>")
            # 创建一行布局放置头部按钮
            with gr.Row():
                # 定义新建会话按钮
                new_conv_button = gr.Button("新建会话", elem_classes="header-btn", variant="secondary")
                # 定义历史会话按钮
                history_button = gr.Button("历史会话", elem_classes="header-btn", variant="secondary")
                # 定义退出登录按钮
                logout_button = gr.Button("退出登录", elem_classes="header-btn", variant="secondary")

        # 定义聊天区域布局
        with gr.Column(elem_classes="chat-area"):
            # 显示会话标题
            title_display = gr.Markdown("## 会话标题", elem_id="title-display")
            # 定义聊天对话框，高度为 450 像素
            chatbot = gr.Chatbot(label="聊天对话", height=450, buttons=[], like_user_message=False, feedback_options=None, allow_file_downloads=False)
            # 创建一行布局放置消息输入框和发送按钮
            with gr.Row():
                # 定义消息输入框
                message = gr.Textbox(label="消息", placeholder="输入消息并按 Enter 发送", scale=8, container=False)
                # 定义发送按钮
                send = gr.Button("发送", scale=2)

    # 定义注册弹窗布局，初始不可见
    with gr.Column(visible=False, elem_classes="modal") as register_modal:
        # 定义注册用户名输入框
        reg_username = gr.Textbox(label="用户名", placeholder="请输入用户名")
        # 定义注册密码输入框，隐藏输入内容
        reg_password = gr.Textbox(label="密码", placeholder="请输入密码", type="password")
        # 创建一行布局放置提交和关闭按钮
        with gr.Row():
            # 定义提交注册按钮
            reg_button = gr.Button("提交注册", variant="primary")
            # 定义关闭弹窗按钮
            close_button = gr.Button("关闭", variant="secondary")
        # 定义注册结果输出框，不可编辑
        reg_output = gr.Textbox(label="结果", interactive=False)

    # 定义历史会话弹窗布局，初始不可见
    with gr.Column(visible=False, elem_classes="modal") as history_modal:
        # 显示历史会话标题
        gr.Markdown("### 会话历史")
        # 定义会话下拉选择框，初始选项为“请选择历史会话”
        conv_dropdown = gr.Dropdown(label="选择历史会话", choices=["请选择历史会话"], value="请选择历史会话")
        # 定义加载会话按钮
        load_conv_button = gr.Button("加载会话", variant="primary")
        # 定义关闭历史弹窗按钮
        close_history_button = gr.Button("关闭", variant="secondary")

    # 定义显示注册弹窗的函数
    def show_register_modal(): return gr.update(visible=True)
    # 定义隐藏注册弹窗的函数
    def hide_register_modal(): return gr.update(visible=False)
    # 定义显示历史弹窗的函数，并更新会话列表
    def show_history_modal(username): return gr.update(visible=True), gr.update(choices=get_conversation_list(username), value="请选择历史会话")
    # 定义隐藏历史弹窗的函数
    def hide_history_modal(): return gr.update(visible=False)
    # 定义退出登录的函数，重置所有状态
    def logout(): return False, None, None, gr.update(visible=True), gr.update(visible=False), "已退出登录", [], None, [], "创建新的聊天"
    # 定义更新欢迎文本的函数
    def update_welcome_text(username):
        return gr.update(value=f"<div style='display: flex; align-items: center;'><div style='width: 36px; height: 36px; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); border-radius: 10px; display: flex; align-items: center; justify-content: center; margin-right: 12px;'><svg width='20' height='20' viewBox='0 0 24 24' fill='none' xmlns='http://www.w3.org/2000/svg'><path d='M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z' fill='white'/></svg></div><h3 style='margin: 0;'>欢迎使用，{username}</h3></div>")
    # 定义更新标题显示的函数
    def update_title_display(title): return gr.update(value=f"## {title}")

    # 绑定注册按钮点击事件，显示注册弹窗
    register_button.click(show_register_modal, None, register_modal)
    # 绑定关闭按钮点击事件，隐藏注册弹窗
    close_button.click(hide_register_modal, None, register_modal)
    # 绑定提交注册按钮点击事件，调用注册函数
    reg_button.click(register, [reg_username, reg_password], reg_output)

    # 绑定登录按钮点击事件，调用登录函数
    login_button.click(
        login, [login_username, login_password], [logged_in, current_user, current_user_id, current_conversation, login_output]
    ).then(
        # 根据登录状态切换页面显示
        lambda logged: (gr.update(visible=not logged), gr.update(visible=logged)), [logged_in], [login_page, chat_page]
    ).then(
        # 更新欢迎文本
        update_welcome_text, [current_user], welcome_text
    ).then(
        # 加载当前会话历史
        lambda username, conv_id: users_db[username]["conversations"][conv_id]["history"] if username and conv_id else [],
        [current_user, current_conversation], chatbot_history
    ).then(
        # 更新会话标题
        lambda username, conv_id: users_db[username]["conversations"][conv_id].get("title", "创建新的聊天") if username and conv_id else "创建新的聊天",
        [current_user, current_conversation], conversation_title
    ).then(
        # 更新标题显示
        update_title_display, [conversation_title], title_display)

    # 绑定退出登录按钮点击事件，调用退出函数
    logout_button.click(
        logout, None, [logged_in, current_user, current_user_id, login_page, chat_page, login_output, chatbot, current_conversation, chatbot_history, conversation_title]
    )

    # 绑定历史会话按钮点击事件，显示历史弹窗
    history_button.click(show_history_modal, [current_user], [history_modal, conv_dropdown])
    # 绑定关闭历史弹窗按钮点击事件，隐藏历史弹窗
    close_history_button.click(hide_history_modal, None, history_modal)

    # 绑定新建会话按钮点击事件，调用新建会话函数
    new_conv_button.click(new_conversation, [current_user], [login_output, current_conversation]
    ).then(
        # 清空聊天对话框
        lambda: [], None, chatbot
    ).then(
        # 清空聊天历史状态
        lambda: [], None, chatbot_history
    ).then(
        # 重置会话标题
        lambda: "创建新的聊天", None, conversation_title
    ).then(
        # 更新标题显示
        update_title_display, [conversation_title], title_display)

    # 绑定加载会话按钮点击事件，加载选中的会话历史
    load_conv_button.click(load_conversation, [current_user, conv_dropdown], chatbot
    ).then(
        # 更新当前会话 ID
        lambda user, conv: extract_conversation_id(conv, user), [current_user, conv_dropdown], current_conversation
    ).then(
        # 更新会话标题
        lambda username, conv: users_db[username]["conversations"][extract_conversation_id(conv, username)].get("title", "创建新的聊天") if username and conv else "创建新的聊天",
        [current_user, conv_dropdown], conversation_title
    ).then(
        # 更新标题显示
        update_title_display, [conversation_title], title_display
    ).then(
        # 隐藏历史弹窗
        hide_history_modal, None, history_modal)

    # 定义更新聊天历史的函数
    def update_history(chatbot_output, history, user, conv_id):
        # 如果用户和会话 ID 存在，更新数据库中的聊天历史
        if user and conv_id: users_db[user]["conversations"][conv_id]["history"] = chatbot_output
        return chatbot_output

    # 绑定发送按钮点击事件，发送消息并更新界面
    send.click(
        send_message, [message, chatbot_history, current_user_id, current_conversation, current_user], [chatbot, chatbot_history, conversation_title]
    ).then(
        # 更新聊天历史
        update_history, [chatbot, chatbot_history, current_user, current_conversation], chatbot_history
    ).then(
        # 更新会话标题
        lambda username, conv_id: users_db[username]["conversations"][conv_id].get("title", "创建新的聊天") if username and conv_id else "创建新的聊天",
        [current_user, current_conversation], conversation_title
    ).then(
        # 更新标题显示
        update_title_display, [conversation_title], title_display
    ).then(
        # 清空消息输入框
        lambda: "", None, message)

    # 绑定消息输入框的提交事件（Enter 键），发送消息并更新界面
    message.submit(
        send_message, [message, chatbot_history, current_user_id, current_conversation, current_user], [chatbot, chatbot_history, conversation_title]
    ).then(
        # 更新聊天历史
        update_history, [chatbot, chatbot_history, current_user, current_conversation], chatbot_history
    ).then(
        # 更新会话标题
        lambda username, conv_id: users_db[username]["conversations"][conv_id].get("title", "创建新的聊天") if username and conv_id else "创建新的聊天",
        [current_user, current_conversation], conversation_title
    ).then(
        # 更新标题显示
        update_title_display, [conversation_title], title_display
    ).then(
        # 清空消息输入框
        lambda: "", None, message)

# 如果当前脚本作为主程序运行，则启动 Gradio 应用
if __name__ == "__main__":
    # 启动 Gradio 应用，监听本地 7860 端口
    demo.launch(
        server_name="127.0.0.1",
        server_port=7861,
        theme=gr.themes.Soft(
            primary_hue="purple",
            secondary_hue="violet",
            neutral_hue="slate",
            font=gr.themes.GoogleFont("Inter"),
            font_mono=gr.themes.GoogleFont("JetBrains Mono")
        )
    )