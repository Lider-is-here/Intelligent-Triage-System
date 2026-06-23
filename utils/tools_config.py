from langchain_chroma import Chroma
from langchain_core.tools import tool
from utils.config import Config


def create_retriever_tool(retriever, name, description):
    """手动实现 create_retriever_tool（新版 langchain 已移除）"""
    from langchain_core.tools import StructuredTool
    import asyncio

    def _retriever_func(query: str) -> str:
        docs = retriever.invoke(query)
        return "\n\n".join([doc.page_content for doc in docs])

    async def _aretriever_func(query: str) -> str:
        docs = await retriever.ainvoke(query)
        return "\n\n".join([doc.page_content for doc in docs])

    return StructuredTool.from_function(
        func=_retriever_func,
        coroutine=_aretriever_func,
        name=name,
        description=description,
    )


def get_tools(llm_embedding):
    """
    创建并返回工具列表

    Args:
        llm_embedding: 嵌入模型实例，用于初始化向量存储

    Returns:
        list: 工具列表
    """

    # 创建 Chroma 向量存储实例
    vectorstore = Chroma(
        persist_directory=Config.CHROMADB_DIRECTORY,
        collection_name=Config.CHROMADB_COLLECTION_NAME,
        embedding_function=llm_embedding,
    )
    # 将向量存储转换为检索器
    retriever = vectorstore.as_retriever()
    # 创建检索工具
    retriever_tool = create_retriever_tool(
        retriever,
        name="retrieve",
        description="这是健康档案查询工具，搜索并返回有关用户的健康档案信息。"
    )


    # 自定义 multiply 工具
    @tool
    def multiply(a: float, b: float) -> float:
        """这是计算两个数的乘积的工具，返回最终的计算结果"""
        return a * b


    # 返回工具列表
    return [retriever_tool, multiply]
